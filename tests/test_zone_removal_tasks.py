# -*- coding: utf-8 -*-
"""待迁移域名跨账号移除任务契约测试：扫描、确认复核、删除、取消与重试。"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from typing import Any, Callable
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps, engine_adapter  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402
from webui.backend.zone_removals.contracts import MovedRemovalSnapshot  # noqa: E402
from webui.backend.zone_removals.manager import MovedRemovalManager  # noqa: E402
from webui.backend.zone_removals.runner import parse_retry_log  # noqa: E402

CONFIG_JSON = (
    '{"accounts":{'
    '"t1":{"cf_api_token":"secret-token-t1-1234567890"},'
    '"t2":{"cf_api_token":"secret-token-t2-1234567890"}'
    "}}"
)
TERMINAL = {"done", "partial", "failed", "cancelled"}
SCAN_DONE = TERMINAL | {"awaiting_confirm"}


def make_client() -> Any:
    tmp = tempfile.mkdtemp(prefix="cf_zone_removal_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app(""))


def assert_snapshot_invariants(test: unittest.TestCase, snap: dict[str, Any]) -> None:
    """断言快照满足 API_CONTRACT.md 声明的计数与排序不变量。"""
    MovedRemovalSnapshot.model_validate(snap)
    items = snap["items"]
    test.assertEqual(snap["total"], len(items))
    test.assertEqual(
        snap["processed"],
        snap["removed"] + snap["skipped"] + snap["failed"] + snap["cancelled"],
    )
    test.assertEqual(
        snap["processed"] + snap["queued"] + len(snap["in_flight"]) + snap["available"],
        snap["total"],
    )
    test.assertLessEqual(snap["retrying"], len(snap["in_flight"]))
    test.assertLessEqual(snap["retryable_failed"], snap["failed"])
    test.assertEqual([item["index"] for item in items], list(range(len(items))))
    in_flight = [
        f"{item['account']}/{item['zone']}"
        for item in items
        if item["status"] in {"in_flight", "retrying"}
    ]
    test.assertEqual(snap["in_flight"], in_flight)
    test.assertEqual(
        snap["retrying"],
        sum(1 for item in items if item["status"] == "retrying"),
    )
    test.assertEqual(
        snap["available"], sum(1 for item in items if item["status"] == "available")
    )
    test.assertEqual(
        snap["retryable_failed"],
        sum(
            1
            for item in items
            if item["status"] == "error" and item.get("retryable")
        ),
    )
    test.assertEqual(
        snap["can_confirm"],
        snap["status"] == "awaiting_confirm" and snap["available"] > 0,
    )
    account_scans = snap["account_scans"]
    test.assertEqual(len(account_scans), snap["accounts_total"])
    test.assertEqual(
        len({row["account"] for row in account_scans}), len(account_scans)
    )
    test.assertEqual(
        snap["accounts_scanned"],
        sum(1 for row in account_scans if row["status"] in {"done", "error"}),
    )
    test.assertEqual(
        snap["total"],
        sum(int(row["moved_total"]) for row in account_scans),
    )
    test.assertLessEqual(
        sum(1 for row in account_scans if row["status"] == "scanning"),
        max(1, snap["params"]["scan_workers"]),
    )
    test.assertEqual(
        {
            row["account"]: row["error"]
            for row in account_scans
            if row["status"] == "error"
        },
        {row["account"]: row["error"] for row in snap["account_errors"]},
    )


def wait_task(
    client: Any,
    task_id: str,
    predicate: Callable[[dict[str, Any]], bool] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/zones/moved-removal-tasks/{task_id}")
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        if predicate is None:
            if last["status"] in SCAN_DONE:
                return last
        elif predicate(last):
            return last
        time.sleep(0.02)
    raise AssertionError(f"任务未在 {timeout}s 内达到期望状态: {last}")


def wait_terminal(client: Any, task_id: str, timeout: float = 5.0) -> dict[str, Any]:
    return wait_task(
        client,
        task_id,
        lambda snap: snap["status"] in TERMINAL,
        timeout=timeout,
    )


def zone(zone_id: str, name: str, status: str) -> dict[str, Any]:
    return {
        "id": zone_id,
        "name": name,
        "status": status,
        "name_servers": [f"ns1.{name}", f"ns2.{name}"],
    }


class FakeRemovalState:
    """跨扫描/删除轮次共享的假 Cloudflare zone 状态。"""

    def __init__(self) -> None:
        self.zones: dict[str, list[dict[str, Any]]] = {"t1": [], "t2": []}
        self.list_errors: dict[str, str] = {}
        self.list_calls: dict[str, int] = {"t1": 0, "t2": 0}
        self.delete_calls: dict[str, int] = {}
        self.delete_hooks: dict[
            str, Callable[["FakeRemovalClient", str, int], dict[str, Any]]
        ] = {}
        self.delay = 0.02
        self.list_hooks: dict[str, Callable[["FakeRemovalClient"], None]] = {}
        self.max_active = 0
        self._lock = threading.Lock()
        self._active = 0
        self.scan_active = 0
        self.scan_max_active = 0

    def default_delete(
        self, client: "FakeRemovalClient", zone_id: str, _attempt: int
    ) -> dict[str, Any]:
        with self._lock:
            rows = self.zones.get(client.account_name, [])
            self.zones[client.account_name] = [
                row for row in rows if str(row.get("id")) != zone_id
            ]
        return {"success": True}


class FakeRemovalClient:
    """线程安全的假账号客户端，行为与 gateway.ZoneRemovalClient 对齐。"""

    def __init__(
        self,
        account_name: str,
        state: FakeRemovalState,
        *,
        stop_event: threading.Event | None = None,
    ) -> None:
        self.account_name = account_name
        self.state = state
        self.stop_event = stop_event
        self.listener: Callable[[str], None] | None = None
        self.lock = threading.Lock()

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        self.listener = listener

    def log(self, text: str) -> None:
        if self.listener is not None:
            self.listener(text)

    def list_zones(self) -> list[dict[str, Any]]:
        with self.state._lock:
            self.state.list_calls[self.account_name] = (
                self.state.list_calls.get(self.account_name, 0) + 1
            )
            self.state.scan_active += 1
            self.state.scan_max_active = max(
                self.state.scan_max_active, self.state.scan_active
            )
        try:
            hook = self.state.list_hooks.get(self.account_name)
            if hook is not None:
                hook(self)
            error = self.state.list_errors.get(self.account_name)
            if error:
                raise RuntimeError(error)
            if self.state.delay:
                time.sleep(self.state.delay)
            with self.state._lock:
                return [
                    dict(item) for item in self.state.zones.get(self.account_name, [])
                ]
        finally:
            with self.state._lock:
                self.state.scan_active -= 1

    def delete_zone(self, zone_id: str) -> dict[str, Any]:
        with self.state._lock:
            attempt = self.state.delete_calls.get(zone_id, 0) + 1
            self.state.delete_calls[zone_id] = attempt
            self.state._active += 1
            self.state.max_active = max(self.state.max_active, self.state._active)
        try:
            if self.state.delay:
                time.sleep(self.state.delay)
            hook = self.state.delete_hooks.get(zone_id)
            if hook is not None:
                return hook(self, zone_id, attempt)
            return self.state.default_delete(self, zone_id, attempt)
        finally:
            with self.state._lock:
                self.state._active -= 1


class MovedRemovalApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = make_client()

    def setUp(self) -> None:
        deps.reset_moved_removal_manager()
        deps.set_proxy_pool(None)
        zones_service.invalidate()

    def tearDown(self) -> None:
        deps.reset_moved_removal_manager()
        deps.set_proxy_pool(None)
        zones_service.invalidate()

    def _start(self) -> dict[str, Any]:
        response = self.client.post("/api/v1/zones/moved-removal-tasks")
        self.assertEqual(response.status_code, 200, response.text)
        snap = response.json()
        assert_snapshot_invariants(self, snap)
        return snap

    def test_scan_confirm_revalidate_delete_retry_cache_audit(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "one.example.com", "moved"),
                zone("z2", "active.example.com", "active"),
                zone("z4", "flip.example.com", "moved"),
                zone("z5", "gone.example.com", "moved"),
                zone("z6", "rate.example.com", "moved"),
                zone("z7", "perm.example.com", "moved"),
            ],
            "t2": [
                zone("z3", "two.example.net", "moved"),
                zone("z8", "pending.example.net", "pending"),
                zone("z9", "unselected.example.org", "moved"),
            ],
        }
        proxy_pool = object()
        deps.set_proxy_pool(proxy_pool)
        captured: list[dict[str, Any]] = []

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            captured.append({"account": account, "kwargs": dict(kwargs)})
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        def rate_delete(
            client: FakeRemovalClient, zone_id: str, attempt: int
        ) -> dict[str, Any]:
            client.log(
                "[RETRY] DELETE /zones/z6 触发 Cloudflare 限流 429，0.1s 后重试 (1/1)"
            )
            if attempt == 1:
                raise RuntimeError("HTTP 429: rate limit exceeded")
            return state.default_delete(client, zone_id, attempt)

        def perm_delete(
            client: FakeRemovalClient, zone_id: str, attempt: int
        ) -> dict[str, Any]:
            raise RuntimeError("HTTP 400, API 请求失败: permission denied")

        state.delete_hooks["z6"] = rate_delete
        state.delete_hooks["z7"] = perm_delete

        with (
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.runner.zones_service.invalidate"
            ) as invalidate,
        ):
            initial = self._start()
            task_id = initial["task_id"]
            self.assertTrue(task_id.startswith("zr-"))
            scanned = wait_task(
                self.client,
                task_id,
                lambda snap: snap["status"] in SCAN_DONE,
            )
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["scope"], "all")
            self.assertEqual(scanned["account"], "")
            self.assertEqual(scanned["accounts_total"], 2)
            self.assertEqual(scanned["accounts_scanned"], 2)
            self.assertEqual(scanned["total"], 7)
            self.assertEqual(scanned["available"], 7)
            self.assertTrue(scanned["can_confirm"])
            self.assertTrue(scanned["can_cancel"])
            self.assertFalse(scanned["can_retry"])
            self.assertEqual(scanned["run_seq"], 1)
            self.assertTrue(all(row["kwargs"].get("stop_event") is not None for row in captured))
            self.assertTrue(all(row["kwargs"].get("workers") == 4 for row in captured))
            self.assertTrue(all(row["kwargs"].get("interval") == 0.5 for row in captured))
            self.assertTrue(all(row["kwargs"].get("max_retries") == 5 for row in captured))
            self.assertTrue(all(row["kwargs"].get("proxy_pool") is proxy_pool for row in captured))
            self.assertTrue(all(row["account"].get("name") in {"t1", "t2"} for row in captured))
            self.assertEqual(
                sorted(
                    (item["account"], item["zone"], item["zone_id"])
                    for item in scanned["items"]
                ),
                sorted(
                    [
                        ("t1", "one.example.com", "z1"),
                        ("t1", "flip.example.com", "z4"),
                        ("t1", "gone.example.com", "z5"),
                        ("t1", "rate.example.com", "z6"),
                        ("t1", "perm.example.com", "z7"),
                        ("t2", "two.example.net", "z3"),
                        ("t2", "unselected.example.org", "z9"),
                    ]
                ),
            )
            scan_rows = {row["account"]: row for row in scanned["account_scans"]}
            self.assertEqual(list(scan_rows), ["t1", "t2"])
            self.assertEqual(scan_rows["t1"]["status"], "done")
            self.assertEqual(scan_rows["t1"]["zones_total"], 6)
            self.assertEqual(scan_rows["t1"]["moved_total"], 5)
            self.assertEqual(scan_rows["t2"]["status"], "done")
            self.assertEqual(scan_rows["t2"]["zones_total"], 3)
            self.assertEqual(scan_rows["t2"]["moved_total"], 2)
            self.assertEqual(scanned["params"]["scan_workers"], 4)
            self.assertTrue(all(item["status"] == "available" for item in scanned["items"]))
            self.assertTrue(all(item["zone_status"] == "moved" for item in scanned["items"]))
            self.assertNotIn("active.example.com", str(scanned["items"]))
            self.assertNotIn("pending.example.net", str(scanned["items"]))
            self.assertEqual(state.list_calls, {"t1": 1, "t2": 1})
            self.assertEqual(state.delete_calls, {})
            self.assertFalse(audit.called)
            self.assertFalse(invalidate.called)

            # 扫描后状态变化：z4 变为 active，z5 已被删除，z9 不勾选。
            state.zones["t1"] = [
                row
                for row in state.zones["t1"]
                if row["id"] != "z5"
            ]
            for row in state.zones["t1"]:
                if row["id"] == "z4":
                    row["status"] = "active"
            targets = [
                {"account": "t1", "zone_id": "z1"},
                {"account": "t1", "zone_id": "z1"},
                {"account": "t1", "zone_id": "z4"},
                {"account": "t1", "zone_id": "z5"},
                {"account": "t1", "zone_id": "z6"},
                {"account": "t1", "zone_id": "z7"},
                {"account": "t2", "zone_id": "z3"},
            ]
            confirmed = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": targets},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            assert_snapshot_invariants(self, confirmed.json())
            self.assertIn(confirmed.json()["status"], {"deleting", "partial"})
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "partial", final)
            self.assertEqual(final["run_seq"], 2)
            self.assertEqual(final["removed"], 2)
            self.assertEqual(final["skipped"], 3)
            self.assertEqual(final["failed"], 2)
            self.assertEqual(final["cancelled"], 0)
            self.assertEqual(final["retryable_failed"], 1)
            self.assertEqual(final["available"], 0)
            self.assertEqual(final["queued"], 0)
            self.assertEqual(final["in_flight"], [])
            self.assertTrue(final["can_retry"])
            self.assertFalse(final["can_confirm"])
            self.assertFalse(final["can_cancel"])
            by_zone = {item["zone"]: item for item in final["items"]}
            self.assertEqual(by_zone["one.example.com"]["status"], "removed")
            self.assertEqual(by_zone["two.example.net"]["status"], "removed")
            self.assertEqual(by_zone["flip.example.com"]["status"], "skipped")
            self.assertIn("状态已变为 active", by_zone["flip.example.com"]["message"])
            self.assertEqual(by_zone["flip.example.com"]["zone_status"], "active")
            self.assertEqual(by_zone["gone.example.com"]["status"], "skipped")
            self.assertEqual(
                by_zone["gone.example.com"]["message"],
                "zone 已不在账号中，未执行删除",
            )
            self.assertEqual(by_zone["unselected.example.org"]["status"], "skipped")
            self.assertEqual(
                by_zone["unselected.example.org"]["message"], "未选择，不删除"
            )
            self.assertEqual(by_zone["rate.example.com"]["status"], "error")
            self.assertEqual(by_zone["rate.example.com"]["error_kind"], "rate_limit")
            self.assertTrue(by_zone["rate.example.com"]["retryable"])
            self.assertEqual(by_zone["rate.example.com"]["attempts"], 1)
            self.assertEqual(by_zone["perm.example.com"]["status"], "error")
            self.assertEqual(by_zone["perm.example.com"]["error_kind"], "manual")
            self.assertFalse(by_zone["perm.example.com"]["retryable"])
            self.assertEqual(state.list_calls, {"t1": 2, "t2": 2})
            self.assertEqual(state.delete_calls.get("z4", 0), 0)
            self.assertEqual(state.delete_calls.get("z5", 0), 0)
            self.assertEqual(state.delete_calls.get("z9", 0), 0)
            self.assertEqual(state.delete_calls.get("z6"), 1)
            self.assertEqual(state.delete_calls.get("z7"), 1)
            self.assertLessEqual(state.max_active, 4)
            self.assertTrue(
                any(
                    event["level"] == "warning"
                    and event["zone"] == "rate.example.com"
                    and "第 1/1 次" in event["message"]
                    for event in final["events"]
                ),
                final["events"],
            )
            self.assertEqual(
                sorted(call.args[0] for call in invalidate.call_args_list),
                ["t1", "t2"],
            )
            self.assertEqual(audit.call_count, 2)
            audit_rows = {
                call.kwargs.get("account"): call.kwargs.get("detail")
                for call in audit.call_args_list
            }
            self.assertEqual(sorted(audit_rows), ["t1", "t2"])
            for call in audit.call_args_list:
                self.assertEqual(call.args[0], "batch_delete")
            self.assertIn(f"task={task_id}", audit_rows["t1"])
            self.assertIn("removed=1", audit_rows["t1"])
            self.assertIn("skipped=2", audit_rows["t1"])
            self.assertIn("failed=2", audit_rows["t1"])
            self.assertIn("removed=1", audit_rows["t2"])
            self.assertIn("skipped=0", audit_rows["t2"])

            # 重试：只重试可重试失败项 z6，并重新读取 t1 复核状态。
            audit.reset_mock()
            invalidate.reset_mock()
            retried = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retried.status_code, 200, retried.text)
            assert_snapshot_invariants(self, retried.json())
            resumed = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, resumed)
            self.assertEqual(resumed["status"], "partial", resumed)
            self.assertEqual(resumed["run_seq"], 3)
            self.assertEqual(resumed["removed"], 3)
            self.assertEqual(resumed["skipped"], 3)
            self.assertEqual(resumed["failed"], 1)
            self.assertEqual(resumed["retryable_failed"], 0)
            self.assertFalse(resumed["can_retry"])
            by_zone = {item["zone"]: item for item in resumed["items"]}
            self.assertEqual(by_zone["rate.example.com"]["status"], "removed")
            self.assertEqual(by_zone["rate.example.com"]["attempts"], 1)
            self.assertIn("重试 1 次后成功", by_zone["rate.example.com"]["message"])
            self.assertEqual(by_zone["perm.example.com"]["status"], "error")
            self.assertEqual(state.delete_calls["z6"], 2)
            self.assertEqual(state.delete_calls["z7"], 1)
            self.assertEqual(state.list_calls, {"t1": 3, "t2": 2})
            self.assertEqual(invalidate.call_count, 1)
            self.assertEqual(invalidate.call_args.args, ("t1",))
            self.assertEqual(audit.call_count, 1)
            self.assertEqual(audit.call_args.kwargs.get("account"), "t1")
            self.assertIn(f"task={task_id}", audit.call_args.kwargs.get("detail", ""))

            retry_empty = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retry_empty.status_code, 409)
            self.assertEqual(retry_empty.json()["detail"], "没有可重试的失败项")

    def test_account_scan_failure_partial_and_all_failed(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [zone("z1", "one.example.com", "moved")],
            "t2": [zone("z2", "two.example.net", "moved")],
        }
        state.list_errors = {"t1": "token invalid"}

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with (
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.runner.zones_service.invalidate"
            ) as invalidate,
        ):
            initial = self._start()
            task_id = initial["task_id"]
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["accounts_scanned"], 2)
            self.assertEqual(
                scanned["account_errors"],
                [{"account": "t1", "error": "token invalid"}],
            )
            self.assertEqual(scanned["total"], 1)
            self.assertEqual(scanned["items"][0]["zone"], "two.example.net")

            invalid = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": []},
            )
            self.assertEqual(invalid.status_code, 400, invalid.text)
            self.assertEqual(invalid.json()["detail"], "请选择要移除的域名")
            blank = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": " ", "zone_id": " "}]},
            )
            self.assertEqual(blank.status_code, 400, blank.text)
            self.assertEqual(blank.json()["detail"], "请选择要移除的域名")
            missing = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(missing.status_code, 400, missing.text)
            self.assertIn("目标不在本次移除列表中", missing.json()["detail"])
            bad_type = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": "bad"},
            )
            self.assertEqual(bad_type.status_code, 422, bad_type.text)
            self.assertIsInstance(bad_type.json()["detail"], str)

            confirmed = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t2", "zone_id": "z2"}]},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "partial", final)
            self.assertEqual(final["removed"], 1)
            self.assertEqual(final["skipped"], 0)
            self.assertEqual(final["failed"], 0)
            self.assertEqual(
                final["account_errors"],
                [{"account": "t1", "error": "token invalid"}],
            )
            self.assertEqual(invalidate.call_args_list, [mock.call("t2")])
            self.assertEqual(audit.call_count, 1)
            self.assertEqual(audit.call_args.kwargs.get("account"), "t2")

            # 等待确认状态可立即取消，不执行删除。
            state.list_errors = {}
            state.zones["t1"] = []
            state.zones["t2"] = [zone("z3", "cancel.example.net", "moved")]
            snapshot = self._start()
            cancel_id = snapshot["task_id"]
            waiting = wait_task(self.client, cancel_id)
            self.assertEqual(waiting["status"], "awaiting_confirm")
            cancelled = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{cancel_id}/cancel"
            )
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            assert_snapshot_invariants(self, cancelled.json())
            self.assertEqual(cancelled.json()["status"], "cancelled")
            self.assertEqual(cancelled.json()["cancelled"], 1)
            self.assertEqual(
                cancelled.json()["items"][0]["message"], "任务已取消，未执行"
            )
            self.assertEqual(
                state.delete_calls.get("z3", 0),
                0,
            )
            cancel_again = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{cancel_id}/cancel"
            )
            self.assertEqual(cancel_again.status_code, 409)
            self.assertEqual(
                cancel_again.json()["detail"], "任务已结束，不能取消"
            )
            retry_after_cancel_wait = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{cancel_id}/retry"
            )
            self.assertEqual(retry_after_cancel_wait.status_code, 409)
            self.assertEqual(
                retry_after_cancel_wait.json()["detail"], "没有可重试的失败项"
            )
            confirm_terminal = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{cancel_id}/confirm",
                json={"targets": [{"account": "t2", "zone_id": "z3"}]},
            )
            self.assertEqual(confirm_terminal.status_code, 409)
            self.assertEqual(
                confirm_terminal.json()["detail"], "任务当前状态不能确认删除"
            )

            # 全部账号读取失败：终态 failed，不产生删除与审计。
            state.list_errors = {"t1": "bad token 1", "t2": "bad token 2"}
            snapshot = self._start()
            failed_id = snapshot["task_id"]
            failed = wait_terminal(self.client, failed_id)
            assert_snapshot_invariants(self, failed)
            self.assertEqual(failed["status"], "failed", failed)
            self.assertEqual(failed["error"], "所有账号读取失败")
            self.assertEqual(len(failed["account_errors"]), 2)
            self.assertEqual(failed["total"], 0)
            self.assertEqual(failed["accounts_scanned"], 2)
            self.assertFalse(failed["can_retry"])
            self.assertFalse(failed["can_confirm"])

    def test_scan_runs_accounts_in_parallel_and_reports_account_progress(self) -> None:
        accounts = [{"name": f"t{i}"} for i in range(1, 5)]
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "one.example.com", "moved"),
                zone("z2", "active.example.com", "active"),
                zone("z3", "three.example.com", "moved"),
            ],
            "t2": [
                zone("z4", "four.example.net", "moved"),
                zone("z5", "pending.example.net", "pending"),
            ],
            "t3": [zone("z6", "six.example.org", "active")],
            "t4": [zone("z7", "seven.example.org", "moved")],
        }
        state.list_errors = {"t4": "token invalid"}
        gate = threading.Event()
        everyone_scanning = threading.Event()

        def hold(client: FakeRemovalClient) -> None:
            with state._lock:
                active = state.scan_active
            if active >= len(accounts):
                everyone_scanning.set()
            if not gate.wait(3.0):
                raise RuntimeError("scan gate timeout")

        state.list_hooks = {str(account["name"]): hold for account in accounts}

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with (
            mock.patch(
                "webui.backend.deps.get_accounts",
                return_value=accounts,
            ),
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
        ):
            initial = self._start()
            task_id = initial["task_id"]
            self.assertEqual(initial["accounts_total"], 4)
            self.assertEqual(
                [row["status"] for row in initial["account_scans"]],
                ["pending", "pending", "pending", "pending"],
            )
            self.assertTrue(everyone_scanning.wait(3.0))
            scanning = wait_task(
                self.client,
                task_id,
                lambda snap: snap["status"] == "scanning"
                and sum(
                    1
                    for row in snap["account_scans"]
                    if row["status"] == "scanning"
                )
                == 4,
            )
            assert_snapshot_invariants(self, scanning)
            self.assertEqual(scanning["accounts_scanned"], 0)
            self.assertEqual(scanning["params"]["scan_workers"], 4)
            self.assertEqual(scanning["total"], 0)
            self.assertEqual(state.scan_max_active, 4)
            for row in scanning["account_scans"]:
                self.assertEqual(row["status"], "scanning")
                self.assertEqual(row["zones_total"], 0)
                self.assertEqual(row["moved_total"], 0)
                self.assertTrue(row["started_at"])
                self.assertTrue(any(
                    event["account"] == row["account"]
                    and event["message"] == f"开始扫描账号 {row['account']}"
                    for event in scanning["events"]
                ))
            self.assertTrue(any(
                "开始并行扫描4 个账号中的待迁移域名（并发 4）" in event["message"]
                for event in scanning["events"]
            ))

            gate.set()
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["accounts_scanned"], 4)
            rows = {row["account"]: row for row in scanned["account_scans"]}
            self.assertEqual(
                [row["account"] for row in scanned["account_scans"]],
                ["t1", "t2", "t3", "t4"],
            )
            self.assertEqual(rows["t1"]["status"], "done")
            self.assertEqual(rows["t1"]["zones_total"], 3)
            self.assertEqual(rows["t1"]["moved_total"], 2)
            self.assertEqual(rows["t2"]["status"], "done")
            self.assertEqual(rows["t2"]["zones_total"], 2)
            self.assertEqual(rows["t2"]["moved_total"], 1)
            self.assertEqual(rows["t3"]["status"], "done")
            self.assertEqual(rows["t3"]["zones_total"], 1)
            self.assertEqual(rows["t3"]["moved_total"], 0)
            self.assertEqual(rows["t4"]["status"], "error")
            self.assertEqual(rows["t4"]["error"], "token invalid")
            self.assertEqual(
                scanned["account_errors"],
                [{"account": "t4", "error": "token invalid"}],
            )
            self.assertEqual(scanned["total"], 3)
            discovery_events = [
                event
                for event in scanned["events"]
                if event["message"].startswith("发现待迁移域名：")
            ]
            self.assertEqual(len(discovery_events), 3)
            self.assertTrue(any(
                event["account"] == "t3"
                and "未发现待迁移域名（共 1 个 zone）" in event["message"]
                for event in scanned["events"]
            ))
            self.assertTrue(any(
                event["account"] == "t4"
                and event["level"] == "error"
                and "token invalid" in event["message"]
                for event in scanned["events"]
            ))

    def test_cancel_during_parallel_scan_cancels_unfinished_accounts(self) -> None:
        accounts = [{"name": "t1"}, {"name": "t2"}]
        state = FakeRemovalState()
        state.zones = {"t1": [zone("z1", "one.example.com", "moved")], "t2": []}
        gate = threading.Event()
        started = threading.Event()

        def hold(client: FakeRemovalClient) -> None:
            with state._lock:
                active = state.scan_active
            if active >= 2:
                started.set()
            gate.wait(3.0)

        state.list_hooks = {"t1": hold, "t2": hold}

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with (
            mock.patch(
                "webui.backend.deps.get_accounts",
                return_value=accounts,
            ),
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.runner.db.audit") as audit,
        ):
            initial = self._start()
            task_id = initial["task_id"]
            self.assertTrue(started.wait(3.0))
            cancelled = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            self.assertIn(cancelled.json()["status"], {"cancelling", "cancelled"})
            gate.set()
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "cancelled", final)
            self.assertEqual(final["total"], 0)
            self.assertEqual(final["accounts_scanned"], 0)
            self.assertEqual(
                [row["status"] for row in final["account_scans"]],
                ["cancelled", "cancelled"],
            )
            self.assertFalse(audit.called)

    def test_cancel_during_deletion_and_confirm_retry_state_conflicts(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "slow1.example.com", "moved"),
                zone("z2", "slow2.example.com", "moved"),
            ],
            "t2": [],
        }

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        def slow_delete(
            client: FakeRemovalClient, zone_id: str, attempt: int
        ) -> dict[str, Any]:
            assert client.stop_event is not None
            if client.stop_event.wait(2.0):
                raise KeyboardInterrupt
            return state.default_delete(client, zone_id, attempt)

        state.delete_hooks["z1"] = slow_delete
        state.delete_hooks["z2"] = slow_delete

        with (
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.runner.zones_service.invalidate"
            ),
        ):
            initial = self._start()
            task_id = initial["task_id"]
            waiting = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, waiting)
            self.assertEqual(waiting["status"], "awaiting_confirm")

            retry_waiting = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retry_waiting.status_code, 409)
            self.assertEqual(
                retry_waiting.json()["detail"], "任务当前状态不能重试"
            )

            confirmed = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={
                    "targets": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z2"},
                    ]
                },
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            assert_snapshot_invariants(self, confirmed.json())
            in_flight = wait_task(
                self.client,
                task_id,
                lambda snap: len(snap["in_flight"]) == 2,
            )
            assert_snapshot_invariants(self, in_flight)
            self.assertEqual(in_flight["status"], "deleting")
            self.assertFalse(in_flight["can_confirm"])
            self.assertFalse(in_flight["can_retry"])

            confirm_again = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(confirm_again.status_code, 409)
            self.assertEqual(
                confirm_again.json()["detail"], "任务当前状态不能确认删除"
            )

            cancel1 = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel1.status_code, 200, cancel1.text)
            self.assertIn(cancel1.json()["status"], {"cancelling", "cancelled"})
            self.assertFalse(cancel1.json()["can_cancel"])
            cancel2 = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/cancel"
            )
            if cancel2.status_code == 200:
                self.assertEqual(cancel2.json()["status"], "cancelling")
            cancelled = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, cancelled)
            self.assertEqual(cancelled["status"], "cancelled", cancelled)
            self.assertEqual(cancelled["removed"], 0)
            self.assertEqual(cancelled["cancelled"], 2)
            self.assertEqual(cancelled["failed"], 0)
            self.assertEqual(cancelled["queued"], 0)
            self.assertTrue(all(item["status"] == "cancelled" for item in cancelled["items"]))
            self.assertFalse(cancelled["can_retry"])
            self.assertEqual(state.delete_calls.get("z1"), 1)
            self.assertEqual(state.delete_calls.get("z2"), 1)
            self.assertTrue(audit.called)

    def test_account_scope_only_scans_selected_account(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "one.example.com", "moved"),
                zone("z2", "active.example.com", "active"),
            ],
            "t2": [zone("z3", "two.example.net", "moved")],
        }

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with (
            mock.patch(
                "webui.backend.zone_removals.runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.runner.zones_service.invalidate"
            ) as invalidate,
        ):
            response = self.client.post(
                "/api/v1/zones/moved-removal-tasks",
                json={"scope": "account", "account": "t1"},
            )
            self.assertEqual(response.status_code, 200, response.text)
            initial = response.json()
            assert_snapshot_invariants(self, initial)
            self.assertEqual(initial["scope"], "account")
            self.assertEqual(initial["account"], "t1")
            self.assertEqual(initial["accounts_total"], 1)
            task_id = initial["task_id"]
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["scope"], "account")
            self.assertEqual(scanned["account"], "t1")
            self.assertEqual(scanned["accounts_total"], 1)
            self.assertEqual(scanned["accounts_scanned"], 1)
            self.assertEqual(scanned["total"], 1)
            self.assertEqual(scanned["items"][0]["account"], "t1")
            self.assertEqual(scanned["items"][0]["zone"], "one.example.com")
            self.assertEqual(state.list_calls, {"t1": 1, "t2": 0})

            confirmed = self.client.post(
                f"/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "done", final)
            self.assertEqual(final["removed"], 1)
            self.assertEqual(final["skipped"], 0)
            self.assertEqual(state.list_calls, {"t1": 2, "t2": 0})
            self.assertEqual(state.delete_calls, {"z1": 1})
            self.assertEqual(invalidate.call_args_list, [mock.call("t1")])
            self.assertEqual(audit.call_count, 1)
            self.assertEqual(audit.call_args.kwargs.get("account"), "t1")

            blank = self.client.post(
                "/api/v1/zones/moved-removal-tasks",
                json={"scope": "account", "account": "  "},
            )
            self.assertEqual(blank.status_code, 400, blank.text)
            self.assertEqual(blank.json()["detail"], "请选择目标账号")
            unknown = self.client.post(
                "/api/v1/zones/moved-removal-tasks",
                json={"scope": "account", "account": "missing"},
            )
            self.assertEqual(unknown.status_code, 400, unknown.text)
            self.assertEqual(unknown.json()["detail"], "未知账号: missing")
            bad_scope = self.client.post(
                "/api/v1/zones/moved-removal-tasks",
                json={"scope": "everything", "account": "t1"},
            )
            self.assertEqual(bad_scope.status_code, 422, bad_scope.text)
            self.assertIsInstance(bad_scope.json()["detail"], str)
            self.assertIn("请求参数格式错误：", bad_scope.json()["detail"])

    def test_validation_errors_missing_tasks_and_empty_accounts(self) -> None:
        missing_id = "zr-9999"
        for suffix in ("", "/confirm", "/cancel", "/retry"):
            if suffix == "/confirm":
                response = self.client.post(
                    f"/api/v1/zones/moved-removal-tasks/{missing_id}{suffix}",
                    json={"targets": [{"account": "t1", "zone_id": "z1"}]},
                )
            elif suffix:
                response = self.client.post(
                    f"/api/v1/zones/moved-removal-tasks/{missing_id}{suffix}"
                )
            else:
                response = self.client.get(
                    f"/api/v1/zones/moved-removal-tasks/{missing_id}"
                )
            self.assertEqual(response.status_code, 404, response.text)
            self.assertEqual(
                response.json()["detail"],
                f"待迁移域名移除任务不存在: {missing_id}",
            )

        with mock.patch("webui.backend.deps.get_accounts", return_value=[]):
            empty = self.client.post("/api/v1/zones/moved-removal-tasks")
        self.assertEqual(empty.status_code, 400, empty.text)
        self.assertEqual(empty.json()["detail"], "当前没有可用账号")

        with mock.patch(
            "webui.backend.deps.get_accounts",
            side_effect=engine_adapter.EngineError("配置读取失败"),
        ):
            broken = self.client.post("/api/v1/zones/moved-removal-tasks")
        self.assertEqual(broken.status_code, 502, broken.text)
        self.assertIn("配置读取失败", broken.json()["detail"])

    def test_manager_retains_recent_tasks_and_prunes_terminal(self) -> None:
        finished: list[str] = []

        def runner(task: Any, accounts: list[dict[str, Any]], _pool: Any, mode: str) -> None:
            task.start_scan()
            task.finish_scan()
            finished.append(task.id)

        manager = MovedRemovalManager(max_retained_tasks=2, runner=runner)
        try:
            first = manager.start([{"name": "t1"}])
            deadline = time.monotonic() + 2
            while not first.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(first.is_terminal())
            second = manager.start([{"name": "t1"}])
            deadline = time.monotonic() + 2
            while not second.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            third = manager.start([{"name": "t1"}])
            self.assertIsNone(manager.get(first.id))
            self.assertIsNotNone(manager.get(second.id))
            self.assertIsNotNone(manager.get(third.id))
            deadline = time.monotonic() + 2
            while not third.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(finished, [first.id, second.id, third.id])
        finally:
            manager.shutdown()

    def test_retry_log_parser(self) -> None:
        parsed = parse_retry_log(
            "[RETRY] DELETE /zones/z1 触发 Cloudflare 限流 429，0.5s 后重试 (2/5)"
        )
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["kind"], "rate_limit")
        self.assertEqual(parsed["delay"], 0.5)
        self.assertEqual(parsed["attempt"], 2)
        self.assertEqual(parsed["max_attempts"], 5)
        self.assertIsNone(parse_retry_log("普通日志"))


if __name__ == "__main__":
    unittest.main()
