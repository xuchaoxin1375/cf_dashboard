# -*- coding: utf-8 -*-
"""批量建域任务契约测试：状态机、并发、取消/继续/重试与错误响应。"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from typing import Any, Callable
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps, engine_adapter  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.zone_batches import gateway  # noqa: E402
from webui.backend.zone_batches.contracts import (  # noqa: E402
    ZoneBatchSnapshot,
    ZoneBatchTaskCreate,
    prepare_batch_create,
)
from webui.backend.zone_batches.manager import ZoneBatchManager  # noqa: E402
from webui.backend.zone_batches.runner import parse_retry_log  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'
TERMINAL = {"done", "partial", "failed", "cancelled"}
ACCOUNT = {"name": "t1", "auth_method": "token", "token": "secret-token-1234567890"}


def make_client():
    tmp = tempfile.mkdtemp(prefix="cf_zone_batch_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app(""))


def assert_snapshot_invariants(test: unittest.TestCase, snap: dict[str, Any]) -> None:
    """断言快照满足 API_CONTRACT.md 声明的计数与排序不变量。"""
    ZoneBatchSnapshot.model_validate(snap)
    items = snap["items"]
    test.assertEqual(snap["total"], len(items))
    test.assertEqual(
        snap["processed"],
        snap["created"] + snap["skipped"] + snap["failed"] + snap["cancelled"],
    )
    test.assertEqual(
        snap["processed"] + snap["queued"] + len(snap["in_flight"]),
        snap["total"],
    )
    test.assertLessEqual(snap["retrying"], len(snap["in_flight"]))
    test.assertLessEqual(snap["retryable_failed"], snap["failed"])
    test.assertEqual([item["index"] for item in items], list(range(len(items))))
    in_flight = [
        item["domain"]
        for item in items
        if item["status"] in {"in_flight", "retrying"}
    ]
    test.assertEqual(snap["in_flight"], in_flight)
    test.assertEqual(
        snap["retrying"],
        sum(1 for item in items if item["status"] == "retrying"),
    )
    test.assertEqual(
        snap["retryable_failed"],
        sum(
            1
            for item in items
            if item["status"] == "error" and item.get("retryable")
        ),
    )


def wait_task(
    client: Any,
    batch_id: str,
    predicate: Callable[[dict[str, Any]], bool] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/zones/batch-tasks/{batch_id}")
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        if predicate is None:
            if last["status"] in TERMINAL:
                return last
        elif predicate(last):
            return last
        time.sleep(0.02)
    raise AssertionError(f"任务未在 {timeout}s 内达到期望状态: {last}")


class FakeZoneClient:
    """线程安全的假账号客户端，行为与 gateway.ZoneAccountClient 对齐。"""

    def __init__(
        self,
        *,
        zones: list[dict[str, Any]] | None = None,
        create_fn: Callable[["FakeZoneClient", str, int], dict[str, Any]] | None = None,
        list_fn: Callable[["FakeZoneClient"], list[dict[str, Any]]] | None = None,
        delay: float = 0.0,
        stop_event: threading.Event | None = None,
    ) -> None:
        self.zones: dict[str, dict[str, Any]] = {
            str(zone["name"]).lower(): dict(zone) for zone in (zones or [])
        }
        self.create_fn = create_fn
        self.list_fn = list_fn
        self.delay = delay
        self.stop_event = stop_event
        self.listener: Callable[[str], None] | None = None
        self.calls: dict[str, int] = {}
        self.created: list[str] = []
        self.list_calls = 0
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        self.listener = listener

    def log(self, text: str) -> None:
        if self.listener is not None:
            self.listener(text)

    def list_zones(self) -> list[dict[str, Any]]:
        with self._lock:
            self.list_calls += 1
            zones = list(self.zones.values())
        if self.list_fn is not None:
            return self.list_fn(self)
        return zones

    def default_create(self, domain: str) -> dict[str, Any]:
        zone = {
            "id": f"z-{domain}",
            "name": domain,
            "status": "pending",
            "name_servers": [f"ns1.{domain}", f"ns2.{domain}"],
        }
        with self._lock:
            self.zones[domain] = zone
            self.created.append(domain)
        return {"result": zone}

    def create_zone(self, domain: str) -> dict[str, Any]:
        with self._lock:
            attempt = self.calls.get(domain, 0) + 1
            self.calls[domain] = attempt
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.delay:
                time.sleep(self.delay)
            if self.create_fn is not None:
                return self.create_fn(self, domain, attempt)
            return self.default_create(domain)
        finally:
            with self._lock:
                self.active -= 1


class ZoneBatchApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = make_client()

    def setUp(self) -> None:
        deps.reset_zone_batch_manager()
        deps.set_proxy_pool(None)

    def tearDown(self) -> None:
        deps.reset_zone_batch_manager()
        deps.set_proxy_pool(None)

    def _start(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.client.post("/api/v1/zones/batch-tasks", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        snap = response.json()
        assert_snapshot_invariants(self, snap)
        return snap

    def test_progress_concurrency_retry_mapping_and_audit(self) -> None:
        proxy_pool = object()
        deps.set_proxy_pool(proxy_pool)
        captured: dict[str, Any] = {}

        def fake_create(client: FakeZoneClient, domain: str, attempt: int):
            if domain == "slow.example.org":
                client.log(
                    "[RETRY] POST /zones 触发 Cloudflare 限流 429，0.1s 后重试 (1/2)"
                )
            return client.default_create(domain)

        fake = FakeZoneClient(
            zones=[
                {
                    "id": "z-old",
                    "name": "example.com",
                    "status": "active",
                    "name_servers": ["ns1.example.com", "ns2.example.com"],
                }
            ],
            create_fn=fake_create,
            delay=0.06,
        )

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeZoneClient:
            captured["account"] = account
            captured.update(kwargs)
            fake.stop_event = kwargs.get("stop_event")
            return fake

        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            side_effect=factory,
        ), mock.patch("webui.backend.zone_batches.runner.db.audit") as audit:
            initial = self._start(
                {
                    "account": "t1",
                    "domains": [
                        "https://www.new1.example.org/path",
                        "example.com",
                        "new1.example.org",
                        "bad domain",
                        "slow.example.org",
                    ],
                    "skip_existing": True,
                    "workers": 2,
                    "interval": 0.25,
                    "max_retries": 2,
                }
            )
            final = wait_task(self.client, initial["batch_id"])
            # 等待后台线程在终态后完成审计写入。
            deadline = time.monotonic() + 2
            while not audit.called and time.monotonic() < deadline:
                time.sleep(0.01)

        self.assertEqual(initial["params"], {"workers": 2, "interval": 0.25, "max_retries": 2})
        self.assertEqual(len(initial["items"]), 5)
        self.assertEqual(captured["workers"], 2)
        self.assertEqual(captured["interval"], 0.25)
        self.assertEqual(captured["max_retries"], 2)
        self.assertIs(captured["proxy_pool"], proxy_pool)
        self.assertEqual(captured["account"].get("name"), "t1")

        self.assertEqual(final["status"], "partial", final)
        self.assertEqual(final["phase"], "finished")
        self.assertEqual(final["run_seq"], 1)
        self.assertEqual(final["created"], 2)
        self.assertEqual(final["skipped"], 2)
        self.assertEqual(final["failed"], 1)
        self.assertEqual(final["cancelled"], 0)
        self.assertEqual(final["retryable_failed"], 0)
        self.assertEqual(final["processed"], 5)
        self.assertEqual(final["queued"], 0)
        self.assertEqual(final["in_flight"], [])
        self.assertEqual(final["create_total"], 2)
        self.assertEqual(final["create_done"], 2)
        self.assertGreaterEqual(final["create_elapsed_ms"], 0)
        self.assertGreaterEqual(final["elapsed_ms"], 50)
        self.assertFalse(final["can_cancel"])
        self.assertFalse(final["can_continue"])
        self.assertFalse(final["can_retry"])
        self.assertEqual(fake.max_active, 2)
        self.assertEqual(fake.list_calls, 1)

        domains = [item["domain"] for item in final["items"]]
        self.assertEqual(
            domains,
            [
                "new1.example.org",
                "example.com",
                "new1.example.org",
                "bad domain",
                "slow.example.org",
            ],
        )
        new1, existing, duplicate, invalid, slow = final["items"]
        self.assertEqual(new1["status"], "created")
        self.assertEqual(new1["zone_id"], "z-new1.example.org")
        self.assertEqual(new1["nameservers"], ["ns1.new1.example.org", "ns2.new1.example.org"])
        self.assertEqual(existing["status"], "skipped")
        self.assertEqual(existing["zone_id"], "z-old")
        self.assertEqual(existing["message"], "域名已在该账号中，已跳过")
        self.assertEqual(duplicate["status"], "skipped")
        self.assertEqual(duplicate["message"], "列表内重复，已跳过")
        self.assertEqual(invalid["status"], "error")
        self.assertEqual(invalid["error_kind"], "invalid_domain")
        self.assertFalse(invalid["retryable"])
        self.assertEqual(slow["status"], "created")
        self.assertEqual(slow["attempts"], 1)
        self.assertIn("重试 1 次后成功", slow["message"])
        self.assertEqual(slow["retry_delay"], 0.0)
        self.assertEqual(slow["retry_kind"], "")

        retry_events = [
            event for event in final["events"] if event["level"] == "warning"
        ]
        self.assertTrue(
            any(
                event["domain"] == "slow.example.org"
                and "第 1/2 次" in event["message"]
                and "触发 Cloudflare 限流" in event["message"]
                for event in retry_events
            ),
            final["events"],
        )
        self.assertTrue(
            any(
                event["level"] == "success"
                and event["domain"] == "slow.example.org"
                for event in final["events"]
            )
        )
        self.assertTrue(audit.called, "任务终态未写入审计")
        detail = audit.call_args.kwargs.get("detail", "")
        self.assertIn(f"batch={initial['batch_id']}", detail)
        self.assertIn("created=2", detail)
        self.assertIn("skipped=2", detail)
        self.assertIn("failed=1", detail)

    def test_retry_state_cancel_and_continue(self) -> None:
        gate = threading.Event()
        cancel_release = threading.Event()

        def fake_create(client: FakeZoneClient, domain: str, attempt: int):
            if domain == "first.example.org":
                return client.default_create(domain)
            if domain == "second.example.org" and not gate.is_set():
                client.log(
                    "[RETRY] POST /zones 触发 Cloudflare 限流 429，2.0s 后重试 (1/5)"
                )
                assert client.stop_event is not None
                if client.stop_event.wait(2.0):
                    cancel_release.wait(2.0)
                    raise KeyboardInterrupt
                gate.wait(0.1)
            return client.default_create(domain)

        fake = FakeZoneClient(create_fn=fake_create)

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeZoneClient:
            fake.stop_event = kwargs.get("stop_event")
            return fake

        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            side_effect=factory,
        ):
            initial = self._start(
                {
                    "account": "t1",
                    "domains": [
                        "first.example.org",
                        "second.example.org",
                        "third.example.org",
                    ],
                    "workers": 1,
                    "interval": 0.0,
                    "max_retries": 2,
                }
            )
            batch_id = initial["batch_id"]
            retrying = wait_task(
                self.client,
                batch_id,
                lambda snap: any(
                    item["status"] == "retrying" for item in snap["items"]
                ),
            )
            second = retrying["items"][1]
            self.assertEqual(second["status"], "retrying")
            self.assertEqual(second["retry_kind"], "rate_limit")
            self.assertEqual(second["attempts"], 1)
            self.assertEqual(second["retry_delay"], 2.0)
            self.assertTrue(second["retry_until"])
            self.assertEqual(retrying["in_flight"], ["second.example.org"])
            self.assertEqual(retrying["retrying"], 1)
            self.assertEqual(retrying["created"], 1)
            self.assertEqual(retrying["queued"], 1)

            # 运行中不能继续或重试。
            cont_active = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/continue")
            self.assertEqual(cont_active.status_code, 409)
            self.assertEqual(cont_active.json()["detail"], "任务仍在运行，不能继续")
            retry_active = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/retry")
            self.assertEqual(retry_active.status_code, 409)
            self.assertEqual(retry_active.json()["detail"], "任务仍在运行，不能重试")

            cancel1 = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/cancel")
            self.assertEqual(cancel1.status_code, 200, cancel1.text)
            self.assertEqual(cancel1.json()["status"], "cancelling")
            self.assertFalse(cancel1.json()["can_cancel"])
            cancel_again = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/cancel")
            self.assertEqual(cancel_again.status_code, 200, cancel_again.text)
            cancel_release.set()

            cancelled = wait_task(self.client, batch_id)
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertEqual(cancelled["created"], 1)
            self.assertEqual(cancelled["cancelled"], 2)
            self.assertEqual(cancelled["failed"], 0)
            self.assertEqual(cancelled["processed"], 3)
            self.assertEqual(cancelled["queued"], 0)
            self.assertTrue(cancelled["can_continue"])
            self.assertFalse(cancelled["can_retry"])
            self.assertEqual(cancelled["items"][0]["status"], "created")
            self.assertEqual(cancelled["items"][1]["status"], "cancelled")
            self.assertEqual(cancelled["items"][2]["status"], "cancelled")
            self.assertEqual(cancelled["items"][2]["message"], "任务已取消，未执行")

            done_cancel = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/cancel")
            self.assertEqual(done_cancel.status_code, 409)
            self.assertEqual(done_cancel.json()["detail"], "任务已结束，不能取消")

            gate.set()
            resumed = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/continue")
            self.assertEqual(resumed.status_code, 200, resumed.text)
            self.assertIn(resumed.json()["status"], {"pending", "running", "done"})
            final = wait_task(self.client, batch_id)
            self.assertEqual(final["status"], "done", final)
            self.assertEqual(final["run_seq"], 2)
            self.assertEqual(final["created"], 3)
            self.assertEqual(final["cancelled"], 0)
            self.assertEqual(final["create_total"], 2)
            self.assertEqual(final["create_done"], 2)
            self.assertEqual(fake.calls["first.example.org"], 1, "已创建项不应重复创建")
            self.assertEqual(fake.calls["second.example.org"], 2)
            self.assertEqual(fake.calls["third.example.org"], 1)
            self.assertTrue(
                any(
                    "继续处理剩余 2 个域名" in event["message"]
                    for event in final["events"]
                )
            )
            # 继续完成后没有未处理项，也没有可重试失败项。
            cont_empty = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/continue")
            self.assertEqual(cont_empty.status_code, 409)
            self.assertEqual(cont_empty.json()["detail"], "没有未处理的域名")
            retry_empty = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/retry")
            self.assertEqual(retry_empty.status_code, 409)
            self.assertEqual(retry_empty.json()["detail"], "没有可重试的失败项")

    def test_retry_retryable_only_and_reconciles_existing_zone(self) -> None:
        created_during_timeout = {"done": False}

        def fake_create(client: FakeZoneClient, domain: str, attempt: int):
            if domain == "rate.example.org":
                client.log(
                    "[RETRY] POST /zones 触发 Cloudflare 限流 429，0.1s 后重试 (1/1)"
                )
                raise RuntimeError("HTTP 429: rate limit exceeded")
            if domain == "perm.example.org":
                raise RuntimeError("HTTP 400, API 请求失败: invalid domain request")
            return client.default_create(domain)

        fake = FakeZoneClient(create_fn=fake_create)

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeZoneClient:
            fake.stop_event = kwargs.get("stop_event")
            return fake

        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            side_effect=factory,
        ):
            initial = self._start(
                {
                    "account": "t1",
                    "domains": ["rate.example.org", "perm.example.org"],
                    "workers": 2,
                    "interval": 0.0,
                    "max_retries": 1,
                }
            )
            batch_id = initial["batch_id"]
            failed = wait_task(self.client, batch_id)
            self.assertEqual(failed["status"], "failed", failed)
            self.assertEqual(failed["failed"], 2)
            self.assertEqual(failed["retryable_failed"], 1)
            self.assertTrue(failed["can_retry"])
            self.assertFalse(failed["can_continue"])
            rate_item, perm_item = failed["items"]
            self.assertEqual(rate_item["status"], "error")
            self.assertEqual(rate_item["error_kind"], "rate_limit")
            self.assertTrue(rate_item["retryable"])
            self.assertEqual(rate_item["attempts"], 1)
            self.assertEqual(perm_item["status"], "error")
            self.assertEqual(perm_item["error_kind"], "manual")
            self.assertFalse(perm_item["retryable"])

            # 模拟“首次请求超时但 Cloudflare 已创建成功”：重试前预检应识别为已存在。
            created_during_timeout["done"] = True
            fake.zones["rate.example.org"] = {
                "id": "z-recovered",
                "name": "rate.example.org",
                "status": "pending",
                "name_servers": ["ns1.rate.example.org", "ns2.rate.example.org"],
            }
            retried = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/retry")
            self.assertEqual(retried.status_code, 200, retried.text)
            self.assertIn(retried.json()["status"], {"pending", "running", "partial"})
            final = wait_task(self.client, batch_id)
            self.assertEqual(final["status"], "partial", final)
            self.assertEqual(final["run_seq"], 2)
            self.assertEqual(final["created"], 0)
            self.assertEqual(final["skipped"], 1)
            self.assertEqual(final["failed"], 1)
            self.assertEqual(final["retryable_failed"], 0)
            self.assertFalse(final["can_retry"])
            self.assertFalse(final["can_continue"])
            rate_after, perm_after = final["items"]
            self.assertEqual(rate_after["status"], "skipped")
            self.assertEqual(rate_after["zone_id"], "z-recovered")
            self.assertEqual(
                rate_after["nameservers"],
                ["ns1.rate.example.org", "ns2.rate.example.org"],
            )
            self.assertEqual(rate_after["message"], "域名已在该账号中，已跳过")
            self.assertEqual(perm_after["status"], "error")
            self.assertEqual(perm_after["error_kind"], "manual")
            # 不可重试失败项未被再次请求；已存在项由预检拦下，也没有再次创建。
            self.assertEqual(fake.calls["perm.example.org"], 1)
            self.assertEqual(fake.calls["rate.example.org"], 1)
            self.assertEqual(fake.list_calls, 2)
            self.assertTrue(
                any("重试 1 个可重试失败项" in event["message"] for event in final["events"])
            )

    def test_preflight_fatal_error_and_continue(self) -> None:
        state = {"fail_list": True}

        def fake_list(client: FakeZoneClient):
            if state["fail_list"]:
                raise RuntimeError("token invalid")
            return list(client.zones.values())

        fake = FakeZoneClient(list_fn=fake_list)
        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            return_value=fake,
        ):
            initial = self._start(
                {"account": "t1", "domains": ["a.example.org", "b.example.org"]}
            )
            batch_id = initial["batch_id"]
            failed = wait_task(self.client, batch_id)
            self.assertEqual(failed["status"], "failed", failed)
            self.assertEqual(failed["phase"], "finished")
            self.assertIn("读取账号域名失败: token invalid", failed["error"])
            self.assertEqual(failed["processed"], 0)
            self.assertEqual(failed["queued"], 2)
            self.assertEqual(failed["created"], 0)
            self.assertTrue(failed["can_continue"])
            self.assertFalse(failed["can_retry"])
            self.assertFalse(failed["can_cancel"])
            self.assertTrue(all(item["status"] == "queued" for item in failed["items"]))
            self.assertEqual(fake.list_calls, 1)
            self.assertEqual(fake.created, [])

            state["fail_list"] = False
            continued = self.client.post(f"/api/v1/zones/batch-tasks/{batch_id}/continue")
            self.assertEqual(continued.status_code, 200, continued.text)
            done = wait_task(self.client, batch_id)
            self.assertEqual(done["status"], "done", done)
            self.assertEqual(done["created"], 2)
            self.assertEqual(done["error"], "")
            self.assertEqual(done["failed"], 0)
            self.assertEqual(fake.list_calls, 2)
            self.assertEqual(sorted(fake.created), ["a.example.org", "b.example.org"])

    def test_validation_and_error_responses(self) -> None:
        cases = [
            ({"account": "", "domains": ["example.org"]}, 400, "请选择目标账号"),
            ({"account": "t1", "domains": []}, 400, "至少填写一个域名"),
            ({"account": "t1", "domains": ["  "]}, 400, "至少填写一个域名"),
            (
                {"account": "t1", "domains": [f"d{i}.example.org" for i in range(51)]},
                400,
                "单次最多添加 50 个域名，请分批提交",
            ),
            ({"account": "missing", "domains": ["example.org"]}, 400, "未知账号: missing"),
            (
                {"account": "t1", "domains": ["example.org"], "workers": 0},
                400,
                "并发数需为 1~20 的整数",
            ),
            (
                {"account": "t1", "domains": ["example.org"], "workers": 21},
                400,
                "并发数需为 1~20 的整数",
            ),
            (
                {"account": "t1", "domains": ["example.org"], "interval": -0.1},
                400,
                "请求间隔需为 0~60 秒",
            ),
            (
                {"account": "t1", "domains": ["example.org"], "interval": 60.1},
                400,
                "请求间隔需为 0~60 秒",
            ),
            (
                {"account": "t1", "domains": ["example.org"], "max_retries": -1},
                400,
                "最大重试次数需为 0~10 的整数",
            ),
            (
                {"account": "t1", "domains": ["example.org"], "max_retries": 11},
                400,
                "最大重试次数需为 0~10 的整数",
            ),
        ]
        for payload, status, detail in cases:
            with self.subTest(payload=payload):
                response = self.client.post("/api/v1/zones/batch-tasks", json=payload)
                self.assertEqual(response.status_code, status, response.text)
                self.assertEqual(response.json()["detail"], detail)

        bad_type = self.client.post(
            "/api/v1/zones/batch-tasks",
            json={"account": "t1", "domains": "not-a-list"},
        )
        self.assertEqual(bad_type.status_code, 422, bad_type.text)
        self.assertIsInstance(bad_type.json()["detail"], str)
        self.assertIn("请求参数格式错误：", bad_type.json()["detail"])

        bad_number = self.client.post(
            "/api/v1/zones/batch-tasks",
            json={"account": "t1", "domains": ["example.org"], "workers": "abc"},
        )
        self.assertEqual(bad_number.status_code, 422, bad_number.text)
        self.assertIsInstance(bad_number.json()["detail"], str)

        missing = self.client.get("/api/v1/zones/batch-tasks/zb-9999")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["detail"], "批量建域任务不存在: zb-9999")
        for action in ("cancel", "continue", "retry"):
            response = self.client.post(f"/api/v1/zones/batch-tasks/zb-9999/{action}")
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json()["detail"], "批量建域任务不存在: zb-9999")

    def test_boundary_values_are_accepted(self) -> None:
        fake = FakeZoneClient()
        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            return_value=fake,
        ):
            for workers, interval, max_retries in ((1, 0, 0), (20, 60, 10)):
                snap = self._start(
                    {
                        "account": "t1",
                        "domains": ["example.org"],
                        "workers": workers,
                        "interval": interval,
                        "max_retries": max_retries,
                    }
                )
                self.assertEqual(
                    snap["params"],
                    {
                        "workers": workers,
                        "interval": float(interval),
                        "max_retries": max_retries,
                    },
                )
                final = wait_task(self.client, snap["batch_id"])
                self.assertEqual(final["status"], "done", final)

    def test_strict_existing_marks_non_retryable_error(self) -> None:
        fake = FakeZoneClient(
            zones=[
                {
                    "id": "z-old",
                    "name": "example.com",
                    "status": "active",
                    "name_servers": ["ns1.example.com"],
                }
            ]
        )
        with mock.patch(
            "webui.backend.zone_batches.runner.gateway.create_zone_client",
            return_value=fake,
        ):
            snap = self._start(
                {
                    "account": "t1",
                    "domains": ["example.com", "new.example.org"],
                    "skip_existing": False,
                }
            )
            final = wait_task(self.client, snap["batch_id"])
        self.assertEqual(final["status"], "partial", final)
        self.assertEqual(final["created"], 1)
        self.assertEqual(final["skipped"], 0)
        self.assertEqual(final["failed"], 1)
        self.assertEqual(final["retryable_failed"], 0)
        existing = final["items"][0]
        self.assertEqual(existing["status"], "error")
        self.assertEqual(existing["error_kind"], "already_exists")
        self.assertFalse(existing["retryable"])
        self.assertEqual(existing["message"], "域名已在该账号中")
        self.assertEqual(existing["zone_id"], "z-old")
        self.assertFalse(final["can_retry"])


class ZoneBatchUnitTest(unittest.TestCase):
    def test_prepare_batch_create_accepts_contract_defaults(self) -> None:
        prepared = prepare_batch_create(
            ZoneBatchTaskCreate(account=" t1 ", domains=[" Example.org ", ""])
        )
        self.assertEqual(prepared.account, "t1")
        self.assertEqual(prepared.domains, ("Example.org",))
        self.assertTrue(prepared.skip_existing)
        self.assertEqual(
            (prepared.workers, prepared.interval, prepared.max_retries),
            (2, 0.5, 5),
        )

    def test_parse_retry_log(self) -> None:
        http = parse_retry_log(
            "[RETRY] POST /zones 触发 Cloudflare 限流 429，4.0s 后重试 (1/5)"
        )
        self.assertEqual(
            http,
            {
                "method": "POST",
                "endpoint": "/zones",
                "kind": "rate_limit",
                "delay": 4.0,
                "attempt": 1,
                "max_attempts": 5,
            },
        )
        payload = parse_retry_log(
            "[RETRY] POST /zones 限流载荷，2.0s 后重试 (2/5)"
        )
        self.assertEqual(payload["kind"], "rate_limit")
        network = parse_retry_log(
            "[RETRY] GET /zones 网络错误，0.5s 后重试 (3/5)"
        )
        self.assertEqual(network["kind"], "network_error")
        self.assertEqual(network["method"], "GET")
        server = parse_retry_log(
            "[RETRY] POST /zones 服务端临时错误 520，8.0s 后重试 (1/5)"
        )
        self.assertEqual(server["kind"], "server_error")
        self.assertIsNone(parse_retry_log("普通日志"))

    def test_gateway_keeps_adaptive_limiter_when_interval_zero(self) -> None:
        captured: dict[str, Any] = {}

        class FakeLimiter:
            def __init__(self, min_interval: float, stop_event: Any) -> None:
                captured["limiter_interval"] = min_interval
                captured["limiter_stop"] = stop_event

        class FakeUpdater:
            def __init__(self, **kwargs: Any) -> None:
                captured["updater"] = kwargs

        fake_mod = SimpleNamespace(
            ApiRateLimiter=FakeLimiter,
            CloudflareDNSUpdater=FakeUpdater,
        )
        stop = threading.Event()
        proxy_pool = object()
        with mock.patch.object(engine_adapter, "engine", return_value=fake_mod):
            client = gateway.create_zone_client(
                ACCOUNT,
                workers=3,
                interval=0.0,
                max_retries=4,
                proxy_pool=proxy_pool,
                stop_event=stop,
            )
        self.assertIsInstance(client, gateway.ZoneAccountClient)
        self.assertEqual(captured["limiter_interval"], 0.0)
        self.assertIs(captured["limiter_stop"], stop)
        updater_kwargs = captured["updater"]
        self.assertIsInstance(updater_kwargs["rate_limiter"], FakeLimiter)
        self.assertEqual(updater_kwargs["max_workers"], 3)
        self.assertEqual(updater_kwargs["api_max_retries"], 4)
        self.assertIs(updater_kwargs["proxy_pool"], proxy_pool)
        self.assertIs(updater_kwargs["stop_event"], stop)

    def test_gateway_client_uses_public_output_listener(self) -> None:
        captured: dict[str, Any] = {}

        class FakeUpdater:
            def set_output_listener(self, listener: Any) -> None:
                captured["listener"] = listener

        client = gateway.ZoneAccountClient(FakeUpdater())
        listener = lambda text: captured.setdefault("text", text)
        client.set_log_listener(listener)
        self.assertIs(captured["listener"], listener)
        captured["listener"]("line")
        self.assertEqual(captured["text"], "line")

    def test_manager_prunes_finished_tasks_but_keeps_active(self) -> None:
        release = threading.Event()
        mode = {"block": True}

        def runner(task, account, proxy_pool, run_mode):
            task.start_run(run_mode)
            if mode["block"]:
                release.wait(2)
            task.finish()

        manager = ZoneBatchManager(
            max_parallel_batches=1, max_retained_tasks=2, runner=runner
        )
        self.addCleanup(manager.shutdown)
        domain = prepare_batch_create(
            ZoneBatchTaskCreate(account="t1", domains=["a.example.org"])
        )
        first = manager.start(ACCOUNT, domain)
        deadline = time.monotonic() + 2
        while first.run_seq < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        second = manager.start(ACCOUNT, domain)
        self.assertEqual(len(manager._tasks), 2)
        # 两个任务都活跃时即使超出保留上限也不淘汰。
        self.assertIsNotNone(manager.get(first.id))
        self.assertIsNotNone(manager.get(second.id))
        mode["block"] = False
        release.set()
        for task in (first, second):
            deadline = time.monotonic() + 2
            while not task.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(task.is_terminal())
        third = manager.start(ACCOUNT, domain)
        deadline = time.monotonic() + 2
        while not third.is_terminal() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertLessEqual(len(manager._tasks), 2)
        self.assertIsNotNone(manager.get(third.id))


if __name__ == "__main__":
    unittest.main()
