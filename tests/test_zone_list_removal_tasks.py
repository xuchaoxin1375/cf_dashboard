# -*- coding: utf-8 -*-
"""按清单移除域名任务契约测试：解析、匹配、确认复核、删除、取消与重试。"""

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

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402
from webui.backend.zone_removals.list_contracts import (  # noqa: E402
    ListRemovalPreviewResponse,
    ListRemovalSnapshot,
)
from webui.backend.zone_removals.list_manager import ListRemovalManager  # noqa: E402

CONFIG_JSON = (
    '{"accounts":{'
    '"t1":{"cf_api_token":"secret-token-t1-1234567890"},'
    '"t2":{"cf_api_token":"secret-token-t2-1234567890"}'
    "}}"
)
TERMINAL = {"done", "partial", "failed", "cancelled"}
SCAN_DONE = TERMINAL | {"awaiting_confirm"}


def make_client() -> Any:
    tmp = tempfile.mkdtemp(prefix="cf_zone_list_removal_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app(""))


def assert_snapshot_invariants(test: unittest.TestCase, snap: dict[str, Any]) -> None:
    """断言快照满足设计文档与 API 契约声明的计数不变量。"""
    ListRemovalSnapshot.model_validate(snap)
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
    test.assertEqual(snap["unmatched_entries_total"] >= len(snap["unmatched_entries"]), True)
    test.assertLessEqual(len(snap["unmatched_entries"]), 200)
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
    if snap["status"] in {"awaiting_confirm", "deleting", "partial", "done"}:
        test.assertEqual(
            snap["total"],
            sum(int(row["matched_total"]) for row in account_scans),
        )
    test.assertLessEqual(
        sum(1 for row in account_scans if row["status"] == "scanning"),
        max(1, snap["params"]["scan_workers"]),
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
        response = client.get(f"/api/v1/zones/list-removal-tasks/{task_id}")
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
    def __init__(self) -> None:
        self.zones: dict[str, list[dict[str, Any]]] = {"t1": [], "t2": []}
        self.list_errors: dict[str, str] = {}
        self.list_calls: dict[str, int] = {"t1": 0, "t2": 0}
        self.delete_calls: dict[str, int] = {}
        self.delete_hooks: dict[
            str, Callable[["FakeRemovalClient", str, int], dict[str, Any]]
        ] = {}
        self.list_hooks: dict[str, Callable[["FakeRemovalClient"], None]] = {}
        self.delay = 0.01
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


class ListRemovalApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = make_client()

    def setUp(self) -> None:
        deps.reset_list_removal_manager()
        deps.set_proxy_pool(None)
        zones_service.invalidate()

    def tearDown(self) -> None:
        deps.reset_list_removal_manager()
        deps.set_proxy_pool(None)
        zones_service.invalidate()

    def _preview(self, text: str) -> Any:
        return self.client.post(
            "/api/v1/zones/list-removal-preview",
            content=text.encode("utf-8"),
        )

    def _create(self, text: str, **payload: Any) -> Any:
        body = {"text": text, **payload}
        return self.client.post("/api/v1/zones/list-removal-tasks", json=body)

    def test_preview_plain_text_csv_and_errors(self) -> None:
        text = (
            "\ufeff# comment\n"
            "\n"
            "https://www.One.Example.com/path\n"
            "*.Wild.Example.com\n"
            "[Markdown](https://www.md.example.com/a)\n"
            "one.example.com\n"
            "bad domain\n"
            "only.example.com\n"
        )
        response = self._preview(text)
        self.assertEqual(response.status_code, 200, response.text)
        parsed = ListRemovalPreviewResponse.model_validate(response.json())
        self.assertEqual(parsed.entries_total, 4)
        self.assertEqual(parsed.account_entries_total, 0)
        self.assertEqual(parsed.duplicate_total, 1)
        self.assertEqual(parsed.invalid_total, 1)
        self.assertEqual(parsed.invalid_items[0].line, 7)
        self.assertEqual(parsed.invalid_items[0].reason, "域名格式无效")
        self.assertEqual(
            [item.zone for item in parsed.preview_items],
            ["one.example.com", "wild.example.com", "md.example.com", "only.example.com"],
        )

        csv_text = (
            "Account,Zone,Note\n"
            "T1,List-A.Example.com,keep\n"
            "t1,list-a.example.com,dup\n"
            ",Blank.Example.com,\n"
            "t2,,missing\n"
            "t2,https://www.list-b.example.com/x,\n"
            ",,,\n"
        )
        response = self._preview(csv_text)
        self.assertEqual(response.status_code, 200, response.text)
        parsed = ListRemovalPreviewResponse.model_validate(response.json())
        self.assertEqual(parsed.entries_total, 3)
        self.assertEqual(parsed.account_entries_total, 2)
        self.assertEqual(parsed.duplicate_total, 1)
        self.assertEqual(parsed.invalid_total, 1)
        self.assertEqual(parsed.invalid_items[0].line, 5)
        self.assertEqual(parsed.invalid_items[0].reason, "缺少域名")
        self.assertEqual(
            [(item.account, item.zone) for item in parsed.preview_items],
            [
                ("T1", "list-a.example.com"),
                ("", "blank.example.com"),
                ("t2", "list-b.example.com"),
            ],
        )

        empty = self._preview("  \n\n")
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(empty.json()["detail"], "请提供域名清单")
        too_big = self._preview("a" * (2 * 1024 * 1024 + 1))
        self.assertEqual(too_big.status_code, 400)
        self.assertEqual(too_big.json()["detail"], "清单内容过大（上限 2MB）")
        bad_utf8 = self.client.post(
            "/api/v1/zones/list-removal-preview", content=b"\xff\xfe\xfd"
        )
        self.assertEqual(bad_utf8.status_code, 400)
        self.assertIn("清单解码失败", bad_utf8.json()["detail"])

    def test_create_validation_errors(self) -> None:
        cases = [
            ({"text": "   "}, "请提供域名清单"),
            ({"text": "bad domain"}, "清单中没有有效域名"),
            (
                {"text": "one.example.com", "scope": "account", "account": "  "},
                "请选择目标账号",
            ),
            (
                {"text": "one.example.com", "scope": "account", "account": "missing"},
                "未知账号: missing",
            ),
        ]
        for body, detail in cases:
            response = self.client.post(
                "/api/v1/zones/list-removal-tasks", json=body
            )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(response.json()["detail"], detail)
        with mock.patch("webui.backend.deps.get_accounts", return_value=[]):
            empty = self._create("one.example.com")
        self.assertEqual(empty.status_code, 400, empty.text)
        self.assertEqual(empty.json()["detail"], "当前没有可用账号")
        bad_scope = self.client.post(
            "/api/v1/zones/list-removal-tasks",
            json={"text": "one.example.com", "scope": "everything"},
        )
        self.assertEqual(bad_scope.status_code, 422)
        self.assertIsInstance(bad_scope.json()["detail"], str)

        missing_id = "zl-9999"
        for suffix in ("", "/confirm", "/cancel", "/retry"):
            if suffix == "/confirm":
                response = self.client.post(
                    f"/api/v1/zones/list-removal-tasks/{missing_id}{suffix}",
                    json={"targets": [{"account": "t1", "zone_id": "z1"}]},
                )
            elif suffix:
                response = self.client.post(
                    f"/api/v1/zones/list-removal-tasks/{missing_id}{suffix}"
                )
            else:
                response = self.client.get(
                    f"/api/v1/zones/list-removal-tasks/{missing_id}"
                )
            self.assertEqual(response.status_code, 404, response.text)
            self.assertEqual(
                response.json()["detail"], f"按清单移除任务不存在: {missing_id}"
            )

    def test_scan_confirm_revalidate_delete_retry_cache_audit(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("za1", "list-a.example.com", "active"),
                zone("z1", "keep.example.com", "active"),
                zone("z4", "flip.example.com", "pending"),
                zone("z5", "gone.example.com", "moved"),
                zone("z6", "rate.example.com", "active"),
                zone("z7", "perm.example.com", "pending"),
            ],
            "t2": [
                zone("za2", "list-a.example.com", "active"),
                zone("zb1", "list-b.example.com", "moved"),
                zone("z9", "unselected.example.org", "active"),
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
        csv_text = (
            "account,zone\n"
            ",list-a.example.com\n"
            ",keep.example.com\n"
            ",flip.example.com\n"
            ",gone.example.com\n"
            ",rate.example.com\n"
            ",perm.example.com\n"
            "t2,list-b.example.com\n"
            "t2,unselected.example.org\n"
            "t1,list-b.example.com\n"
            "ghost,unknown.example.com\n"
        )
        with (
            mock.patch(
                "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.list_runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.list_runner.zones_service.invalidate"
            ) as invalidate,
        ):
            created = self._create(csv_text)
            self.assertEqual(created.status_code, 200, created.text)
            initial = created.json()
            assert_snapshot_invariants(self, initial)
            task_id = initial["task_id"]
            self.assertTrue(task_id.startswith("zl-"))
            self.assertEqual(initial["entries_total"], 10)
            self.assertEqual(initial["entries_total"] + initial["unmatched_entries_total"], 10)
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["scope"], "all")
            self.assertEqual(scanned["entries_total"], 10)
            self.assertEqual(scanned["invalid_total"], 0)
            self.assertEqual(scanned["accounts_total"], 2)
            self.assertEqual(scanned["accounts_scanned"], 2)
            self.assertEqual(scanned["total"], 9)
            self.assertEqual(scanned["available"], 9)
            self.assertTrue(scanned["can_confirm"])
            self.assertEqual(scanned["run_seq"], 1)
            self.assertEqual(
                sorted(
                    (item["account"], item["zone"], item["zone_id"], item["zone_status"])
                    for item in scanned["items"]
                ),
                sorted(
                    [
                        ("t1", "list-a.example.com", "za1", "active"),
                        ("t1", "keep.example.com", "z1", "active"),
                        ("t1", "flip.example.com", "z4", "pending"),
                        ("t1", "gone.example.com", "z5", "moved"),
                        ("t1", "rate.example.com", "z6", "active"),
                        ("t1", "perm.example.com", "z7", "pending"),
                        ("t2", "list-a.example.com", "za2", "active"),
                        ("t2", "list-b.example.com", "zb1", "moved"),
                        ("t2", "unselected.example.org", "z9", "active"),
                    ]
                ),
            )
            scan_rows = {row["account"]: row for row in scanned["account_scans"]}
            self.assertEqual(scan_rows["t1"]["matched_total"], 6)
            self.assertEqual(scan_rows["t1"]["zones_total"], 6)
            self.assertEqual(scan_rows["t2"]["matched_total"], 3)
            self.assertEqual(scan_rows["t2"]["zones_total"], 3)
            self.assertEqual(
                scanned["unmatched_entries"],
                [
                    {"account": "t1", "zone": "list-b.example.com", "reason": "not_found"},
                    {
                        "account": "ghost",
                        "zone": "unknown.example.com",
                        "reason": "unknown_account",
                    },
                ],
            )
            self.assertEqual(scanned["unmatched_entries_total"], 2)
            self.assertTrue(all(item["status"] == "available" for item in scanned["items"]))
            self.assertTrue(
                all(row["kwargs"].get("proxy_pool") is proxy_pool for row in captured)
            )
            self.assertTrue(all(row["kwargs"].get("workers") == 4 for row in captured))
            self.assertEqual(state.list_calls, {"t1": 1, "t2": 1})
            self.assertFalse(audit.called)
            self.assertFalse(invalidate.called)

            state.zones["t1"] = [
                row for row in state.zones["t1"] if row["id"] != "z5"
            ]
            for row in state.zones["t1"]:
                if row["id"] == "z4":
                    row["name"] = "renamed.example.com"
            targets = [
                {"account": "t1", "zone_id": "za1"},
                {"account": "t1", "zone_id": "z1"},
                {"account": "t1", "zone_id": "z1"},
                {"account": "t1", "zone_id": "za1"},
                {"account": "t1", "zone_id": "z4"},
                {"account": "t1", "zone_id": "z5"},
                {"account": "t1", "zone_id": "z6"},
                {"account": "t1", "zone_id": "z7"},
                {"account": "t2", "zone_id": "za2"},
                {"account": "t2", "zone_id": "zb1"},
            ]
            confirmed = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={"targets": targets},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            assert_snapshot_invariants(self, confirmed.json())
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "partial", final)
            self.assertEqual(final["run_seq"], 2)
            self.assertEqual(final["removed"], 4)
            self.assertEqual(final["skipped"], 3)
            self.assertEqual(final["failed"], 2)
            self.assertEqual(final["retryable_failed"], 1)
            self.assertEqual(final["cancelled"], 0)
            self.assertTrue(final["can_retry"])
            self.assertFalse(final["can_confirm"])
            by_key = {
                (item["account"], item["zone"]): item for item in final["items"]
            }
            self.assertEqual(by_key[("t1", "list-a.example.com")]["status"], "removed")
            self.assertEqual(by_key[("t1", "keep.example.com")]["status"], "removed")
            self.assertEqual(by_key[("t2", "list-a.example.com")]["status"], "removed")
            self.assertEqual(by_key[("t2", "list-b.example.com")]["status"], "removed")
            self.assertEqual(by_key[("t1", "flip.example.com")]["status"], "skipped")
            self.assertIn(
                "域名信息已变化", by_key[("t1", "flip.example.com")]["message"]
            )
            self.assertEqual(by_key[("t1", "gone.example.com")]["status"], "skipped")
            self.assertEqual(
                by_key[("t1", "gone.example.com")]["message"],
                "zone 已不在账号中，未执行删除",
            )
            self.assertEqual(
                by_key[("t2", "unselected.example.org")]["status"], "skipped"
            )
            self.assertEqual(
                by_key[("t2", "unselected.example.org")]["message"],
                "未选择，不删除",
            )
            self.assertEqual(by_key[("t1", "rate.example.com")]["status"], "error")
            self.assertEqual(by_key[("t1", "rate.example.com")]["error_kind"], "rate_limit")
            self.assertTrue(by_key[("t1", "rate.example.com")]["retryable"])
            self.assertEqual(by_key[("t1", "rate.example.com")]["attempts"], 1)
            self.assertEqual(by_key[("t1", "perm.example.com")]["error_kind"], "manual")
            self.assertFalse(by_key[("t1", "perm.example.com")]["retryable"])
            self.assertEqual(state.delete_calls.get("z4", 0), 0)
            self.assertEqual(state.delete_calls.get("z5", 0), 0)
            self.assertEqual(state.delete_calls.get("z9", 0), 0)
            self.assertLessEqual(state.max_active, 4)
            self.assertEqual(
                sorted(call.args[0] for call in invalidate.call_args_list),
                ["t1", "t2"],
            )
            self.assertEqual(audit.call_count, 2)
            audit_rows = {
                call.kwargs.get("account"): call.kwargs.get("detail")
                for call in audit.call_args_list
            }
            for call in audit.call_args_list:
                self.assertEqual(call.args[0], "batch_delete")
                self.assertIn("list_removals", call.kwargs.get("detail", ""))
            self.assertIn(f"task={task_id}", audit_rows["t1"])

            audit.reset_mock()
            invalidate.reset_mock()
            retried = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retried.status_code, 200, retried.text)
            resumed = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, resumed)
            self.assertEqual(resumed["status"], "partial", resumed)
            self.assertEqual(resumed["run_seq"], 3)
            self.assertEqual(resumed["removed"], 5)
            self.assertEqual(resumed["skipped"], 3)
            self.assertEqual(resumed["failed"], 1)
            by_key = {
                (item["account"], item["zone"]): item for item in resumed["items"]
            }
            self.assertEqual(by_key[("t1", "rate.example.com")]["status"], "removed")
            self.assertEqual(state.delete_calls["z6"], 2)
            self.assertEqual(state.delete_calls["z7"], 1)
            self.assertEqual(state.list_calls, {"t1": 3, "t2": 2})
            self.assertEqual(invalidate.call_count, 1)
            self.assertEqual(invalidate.call_args.args, ("t1",))
            self.assertEqual(audit.call_count, 1)
            self.assertIn("list_removals", audit.call_args.kwargs.get("detail", ""))
            retry_empty = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retry_empty.status_code, 409)
            self.assertEqual(retry_empty.json()["detail"], "没有可重试的失败项")

    def test_account_scope_entries_and_unmatched_reasons(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "one.example.com", "active"),
                zone("z2", "two.example.com", "pending"),
            ],
            "t2": [zone("z3", "two.example.com", "moved")],
        }

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        csv_text = (
            "account,zone\n"
            ",one.example.com\n"
            "T2,two.example.com\n"
            "t1,two.example.com\n"
            "t1,missing.example.com\n"
            "ghost,one.example.com\n"
        )
        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ):
            created = self._create(csv_text, scope="account", account="t1")
            self.assertEqual(created.status_code, 200, created.text)
            task_id = created.json()["task_id"]
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["scope"], "account")
            self.assertEqual(scanned["account"], "t1")
            self.assertEqual(scanned["accounts_total"], 1)
            self.assertEqual(scanned["total"], 2)
            self.assertEqual(state.list_calls, {"t1": 1, "t2": 0})
            self.assertEqual(
                sorted((item["account"], item["zone"], item["zone_id"]) for item in scanned["items"]),
                [("t1", "one.example.com", "z1"), ("t1", "two.example.com", "z2")],
            )
            self.assertEqual(
                scanned["unmatched_entries"],
                [
                    {"account": "t2", "zone": "two.example.com", "reason": "out_of_scope"},
                    {"account": "t1", "zone": "missing.example.com", "reason": "not_found"},
                    {"account": "ghost", "zone": "one.example.com", "reason": "unknown_account"},
                ],
            )
            self.assertEqual(scanned["unmatched_entries_total"], 3)
            confirmed = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "done", final)
            self.assertEqual(final["removed"], 1)
            self.assertEqual(final["skipped"], 1)

    def test_scan_failures_and_no_match_terminal_states(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [zone("z1", "one.example.com", "active")],
            "t2": [zone("z2", "two.example.com", "active")],
        }
        state.list_errors = {"t1": "token invalid"}

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ):
            partial_create = self._create(
                "account,zone\n"
                ",one.example.com\n"
                ",notfound.example.com\n"
                "t2,two.example.com"
            )
            self.assertEqual(partial_create.status_code, 200, partial_create.text)
            task_id = partial_create.json()["task_id"]
            scanned = wait_task(self.client, task_id)
            assert_snapshot_invariants(self, scanned)
            self.assertEqual(scanned["status"], "awaiting_confirm", scanned)
            self.assertEqual(scanned["total"], 1)
            self.assertEqual(scanned["account_errors"], [{"account": "t1", "error": "token invalid"}])
            reasons = {
                (row["account"], row["zone"]): row["reason"]
                for row in scanned["unmatched_entries"]
            }
            self.assertEqual(reasons[("", "one.example.com")], "account_unverified")
            self.assertEqual(reasons[("", "notfound.example.com")], "account_unverified")

        state.list_errors = {"t1": "token invalid", "t2": "network down"}
        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ):
            failed_create = self._create("one.example.com")
            self.assertEqual(failed_create.status_code, 200, failed_create.text)
            failed_id = failed_create.json()["task_id"]
            failed = wait_task(self.client, failed_id)
            assert_snapshot_invariants(self, failed)
            self.assertEqual(failed["status"], "failed", failed)
            self.assertEqual(failed["error"], "所有账号读取失败")

        state.list_errors = {}
        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ):
            empty_create = self._create("missing.example.com")
            self.assertEqual(empty_create.status_code, 200, empty_create.text)
            empty_id = empty_create.json()["task_id"]
            empty = wait_task(self.client, empty_id)
            assert_snapshot_invariants(self, empty)
            self.assertEqual(empty["status"], "done", empty)
            self.assertEqual(empty["total"], 0)
            self.assertEqual(empty["unmatched_entries_total"], 1)
            self.assertEqual(empty["unmatched_entries"][0]["reason"], "not_found")
            self.assertFalse(empty["can_confirm"])

    def test_scan_cancel_and_awaiting_confirm_cancel(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "slow1.example.com", "active"),
                zone("z2", "slow2.example.com", "pending"),
            ],
            "t2": [],
        }
        gate = threading.Event()
        started = threading.Event()

        def hold(client: FakeRemovalClient) -> None:
            if client.state.scan_active >= 2:
                started.set()
            gate.wait(3.0)

        state.list_hooks = {"t1": hold, "t2": hold}

        def factory(account: dict[str, Any], **kwargs: Any) -> FakeRemovalClient:
            name = str(account.get("name") or account.get("email") or "unknown")
            return FakeRemovalClient(
                name, state, stop_event=kwargs.get("stop_event")
            )

        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ):
            created = self._create("slow1.example.com\nslow2.example.com")
            task_id = created.json()["task_id"]
            self.assertTrue(started.wait(3.0))
            cancelled = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            self.assertIn(cancelled.json()["status"], {"cancelling", "cancelled"})
            gate.set()
            final = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, final)
            self.assertEqual(final["status"], "cancelled", final)
            self.assertEqual(final["total"], 0)
            self.assertEqual(
                [row["status"] for row in final["account_scans"]],
                ["cancelled", "cancelled"],
            )

        state.list_hooks = {}
        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ), mock.patch("webui.backend.zone_removals.list_runner.db.audit") as audit:
            created = self._create("slow1.example.com\nslow2.example.com")
            task_id = created.json()["task_id"]
            waiting = wait_task(self.client, task_id)
            self.assertEqual(waiting["status"], "awaiting_confirm", waiting)
            retry_waiting = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/retry"
            )
            self.assertEqual(retry_waiting.status_code, 409)
            self.assertEqual(
                retry_waiting.json()["detail"], "任务当前状态不能重试"
            )
            cancel_wait = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel_wait.status_code, 200, cancel_wait.text)
            assert_snapshot_invariants(self, cancel_wait.json())
            self.assertEqual(cancel_wait.json()["status"], "cancelled")
            self.assertEqual(cancel_wait.json()["cancelled"], 2)
            cancel_again = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel_again.status_code, 409)
            self.assertEqual(cancel_again.json()["detail"], "任务已结束，不能取消")
            self.assertFalse(audit.called)

        with mock.patch(
            "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
            side_effect=factory,
        ), mock.patch("webui.backend.zone_removals.list_runner.db.audit"):
            created = self._create("slow1.example.com\nslow2.example.com")
            task_id = created.json()["task_id"]
            wait_task(self.client, task_id)
            bad_confirm = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={"targets": []},
            )
            self.assertEqual(bad_confirm.status_code, 400)
            self.assertEqual(bad_confirm.json()["detail"], "请选择要移除的域名")
            invalid_target = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t2", "zone_id": "z1"}]},
            )
            self.assertEqual(invalid_target.status_code, 400)
            self.assertIn("目标不在本次移除列表中", invalid_target.json()["detail"])

    def test_cancel_during_deletion_keeps_in_flight_results_and_audits(self) -> None:
        state = FakeRemovalState()
        state.zones = {
            "t1": [
                zone("z1", "slow1.example.com", "active"),
                zone("z2", "slow2.example.com", "pending"),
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
                "webui.backend.zone_removals.list_runner.gateway.create_removal_client",
                side_effect=factory,
            ),
            mock.patch("webui.backend.zone_removals.list_runner.db.audit") as audit,
            mock.patch(
                "webui.backend.zone_removals.list_runner.zones_service.invalidate"
            ),
        ):
            created = self._create("slow1.example.com\nslow2.example.com")
            task_id = created.json()["task_id"]
            waiting = wait_task(self.client, task_id)
            self.assertEqual(waiting["status"], "awaiting_confirm", waiting)
            confirmed = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={
                    "targets": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z2"},
                    ]
                },
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            in_flight = wait_task(
                self.client,
                task_id,
                lambda snap: len(snap["in_flight"]) == 2,
            )
            assert_snapshot_invariants(self, in_flight)
            self.assertEqual(in_flight["status"], "deleting")
            confirm_again = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/confirm",
                json={"targets": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(confirm_again.status_code, 409)
            self.assertEqual(
                confirm_again.json()["detail"], "任务当前状态不能确认删除"
            )
            cancel = self.client.post(
                f"/api/v1/zones/list-removal-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertIn(cancel.json()["status"], {"cancelling", "cancelled"})
            cancelled = wait_terminal(self.client, task_id)
            assert_snapshot_invariants(self, cancelled)
            self.assertEqual(cancelled["status"], "cancelled", cancelled)
            self.assertEqual(cancelled["removed"], 0)
            self.assertEqual(cancelled["cancelled"], 2)
            self.assertEqual(cancelled["queued"], 0)
            self.assertTrue(all(item["status"] == "cancelled" for item in cancelled["items"]))
            self.assertTrue(audit.called)
            self.assertIn(
                "list_removals", audit.call_args.kwargs.get("detail", "")
            )

    def test_manager_retains_recent_tasks_and_prunes_terminal(self) -> None:
        finished: list[str] = []

        def runner(task: Any, accounts: list[dict[str, Any]], _pool: Any, mode: str) -> None:
            task.start_scan()
            task.finish_scan()
            finished.append(task.id)

        manager = ListRemovalManager(max_retained_tasks=2, runner=runner)
        try:
            first = manager.start(
                [{"name": "t1"}],
                entries=[{"account": "", "zone": "one.example.com"}],
                configured_accounts=["t1"],
            )
            deadline = time.monotonic() + 2
            while not first.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(first.is_terminal())
            second = manager.start(
                [{"name": "t1"}],
                entries=[{"account": "", "zone": "one.example.com"}],
                configured_accounts=["t1"],
            )
            deadline = time.monotonic() + 2
            while not second.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            third = manager.start(
                [{"name": "t1"}],
                entries=[{"account": "", "zone": "one.example.com"}],
                configured_accounts=["t1"],
            )
            self.assertIsNone(manager.get(first.id))
            self.assertIsNotNone(manager.get(second.id))
            self.assertIsNotNone(manager.get(third.id))
            self.assertEqual(third.id, "zl-0003")
            deadline = time.monotonic() + 2
            while not third.is_terminal() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(finished, [first.id, second.id, third.id])
        finally:
            manager.shutdown()


if __name__ == "__main__":
    unittest.main()
