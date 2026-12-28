# -*- coding: utf-8 -*-
"""域名详细导出契约测试：在线导出任务、离线缓存导出、快照扩展字段。"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import db, deps, engine_adapter  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402
from webui.backend.zone_directory.contracts import (  # noqa: E402
    ZoneExportSnapshot,
)
from webui.backend.zone_directory.csv_export import (  # noqa: E402
    OFFLINE_EMAIL_NOTE,
    ZONE_DETAIL_CSV_FIELDNAMES,
)
from webui.backend.zone_directory.store import (  # noqa: E402
    account_fingerprint,
)

CONFIG_JSON = json.dumps(
    {
        "accounts": {
            "t1": {"cf_api_token": "secret-token-1111111111"},
            "t2": {"cf_api_token": "secret-token-2222222222"},
        }
    }
)
TERMINAL = {"done", "partial", "failed", "cancelled"}

CONFIG_ACCOUNTS = {
    "t1": {
        "name": "t1",
        "auth_method": "token",
        "token": "secret-token-1111111111",
        "email": None,
        "key": None,
    },
    "t2": {
        "name": "t2",
        "auth_method": "token",
        "token": "secret-token-2222222222",
        "email": None,
        "key": None,
    },
}


def config_account(name: str) -> dict[str, Any]:
    return dict(CONFIG_ACCOUNTS[name])


def make_client() -> tuple[Any, str]:
    tmp = tempfile.mkdtemp(prefix="cf_zone_export_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app("")), cfg


def now_iso(offset_seconds: float = 0.0) -> str:
    value = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return value.isoformat(timespec="milliseconds")


def cloud_zone(
    zone_id: str,
    name: str,
    status: str = "active",
    ns: Optional[list[str]] = None,
    *,
    cf_account_id: str = "acc-1",
    cf_account_name: str = "CF One",
    plan_name: str = "Free",
    zone_type: str = "full",
    paused: bool = False,
    development_mode: str = "off",
    created_on: str = "2024-01-01T00:00:00Z",
    activated_on: str = "2024-01-02T00:00:00Z",
    modified_on: str = "2024-01-03T00:00:00Z",
    original_ns: Optional[list[str]] = None,
) -> dict[str, Any]:
    return {
        "id": zone_id,
        "name": name,
        "status": status,
        "name_servers": (
            ns if ns is not None else ["ns1.example.com", "ns2.example.com"]
        ),
        "account": {"id": cf_account_id, "name": cf_account_name},
        "plan": {"id": "plan-free", "name": plan_name},
        "type": zone_type,
        "paused": paused,
        "development_mode": development_mode,
        "created_on": created_on,
        "activated_on": activated_on,
        "modified_on": modified_on,
        "original_name_servers": original_ns
        if original_ns is not None
        else ["orig1.example.com"],
    }


def assert_export_invariants(
    test: unittest.TestCase, snap: dict[str, Any]
) -> None:
    ZoneExportSnapshot.model_validate(snap)
    items = snap["items"]
    test.assertEqual(snap["total"], len(items))
    test.assertEqual(
        [item["index"] for item in items], list(range(len(items)))
    )
    test.assertEqual(
        snap["finished"],
        snap["done"] + snap["failed"] + snap["cancelled"],
    )
    test.assertEqual(
        snap["done"], sum(1 for i in items if i["status"] == "done")
    )
    test.assertEqual(
        snap["failed"], sum(1 for i in items if i["status"] == "error")
    )
    test.assertEqual(
        snap["cancelled"],
        sum(1 for i in items if i["status"] == "cancelled"),
    )
    test.assertEqual(
        snap["retryable_failed"],
        sum(
            1
            for i in items
            if i["status"] == "error" and i["retryable"]
        ),
    )
    discovering = [
        row["account"]
        for row in snap["accounts"]
        if row["status"] == "discovering"
    ]
    running = [
        f"{item['account']}/{item['zone_id']}"
        for item in items
        if item["status"] == "running"
    ]
    test.assertEqual(snap["in_flight"], discovering or running)
    test.assertEqual(
        snap["accounts_total"], len(snap["accounts"])
    )
    test.assertEqual(
        snap["accounts_failed"],
        sum(1 for row in snap["accounts"] if row["status"] == "error"),
    )
    terminal = snap["status"] in TERMINAL
    test.assertEqual(
        snap["can_cancel"],
        snap["status"] in {"pending", "discovering", "running"},
    )
    test.assertEqual(
        snap["can_retry"],
        terminal and snap["retryable_failed"] > 0,
    )
    if snap["status"] == "cancelled":
        test.assertFalse(snap["can_download"])
        test.assertEqual(snap["exported_at"], "")
        test.assertEqual(snap["filename"], "")


def wait_export(
    client: Any,
    task_id: str,
    predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/v1/zones/directory/export-tasks/{task_id}"
        )
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        assert_export_invariants(unittest.TestCase(), last)
        if predicate is None:
            if last["status"] in TERMINAL:
                return last
        elif predicate(last):
            return last
        time.sleep(0.01)
    raise AssertionError(f"导出任务未在 {timeout}s 内达到期望状态: {last}")


def parse_csv(response: Any) -> tuple[list[str], list[dict[str, str]]]:
    text = response.content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader.fieldnames or []), list(reader)


class FakeExportState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.zones_by_account: dict[str, list[dict[str, Any]]] = {}
        self.zone_details: dict[tuple[str, str], dict[str, Any]] = {}
        self.email_summaries: dict[tuple[str, str], Any] = {}
        self.list_hooks: dict[str, Callable[[Any, str, int], list[dict[str, Any]]]] = {}
        self.zone_hooks: dict[
            tuple[str, str],
            Callable[[Any, str, str, int], dict[str, Any]],
        ] = {}
        self.email_hooks: dict[
            tuple[str, str],
            Callable[[Any, str, str, int], dict[str, Any]],
        ] = {}
        self.list_calls: list[str] = []
        self.zone_calls: list[tuple[str, str]] = []
        self.email_calls: list[tuple[str, str]] = []
        self.list_attempts: dict[str, int] = {}
        self.zone_attempts: dict[tuple[str, str], int] = {}
        self.email_attempts: dict[tuple[str, str], int] = {}
        self.active = 0
        self.max_active = 0
        self.clients: list[tuple[str, dict[str, Any]]] = []

    def enter(self) -> None:
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)

    def leave(self) -> None:
        with self.lock:
            self.active -= 1


class FakeExportClient:
    def __init__(
        self,
        name: str,
        state: FakeExportState,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        self.name = name
        self.state = state
        self.stop_event = stop_event
        self.listener: Optional[Callable[[str], None]] = None

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        self.listener = listener

    def emit_log(self, text: str) -> None:
        if self.listener is not None:
            self.listener(text)

    def list_zones(self) -> list[dict[str, Any]]:
        with self.state.lock:
            self.state.list_calls.append(self.name)
            attempt = self.state.list_attempts.get(self.name, 0) + 1
            self.state.list_attempts[self.name] = attempt
        self.state.enter()
        try:
            hook = self.state.list_hooks.get(self.name)
            if hook is not None:
                return hook(self, self.name, attempt)
            with self.state.lock:
                zones = self.state.zones_by_account.get(self.name, [])
                return json.loads(json.dumps(zones))
        finally:
            self.state.leave()

    def get_zone(self, zone_id: str) -> dict[str, Any]:
        key = (self.name, zone_id)
        with self.state.lock:
            self.state.zone_calls.append(key)
            attempt = self.state.zone_attempts.get(key, 0) + 1
            self.state.zone_attempts[key] = attempt
        self.state.enter()
        try:
            hook = self.state.zone_hooks.get(key)
            if hook is not None:
                return hook(self, self.name, zone_id, attempt)
            with self.state.lock:
                data = self.state.zone_details.get(key)
            if data is None:
                raise RuntimeError(
                    f"HTTP 404, API 请求失败: zone {zone_id} not found"
                )
            return json.loads(json.dumps(data))
        finally:
            self.state.leave()

    def email_routing_summary(self, zone_id: str) -> dict[str, Any]:
        key = (self.name, zone_id)
        with self.state.lock:
            self.state.email_calls.append(key)
            attempt = self.state.email_attempts.get(key, 0) + 1
            self.state.email_attempts[key] = attempt
        self.state.enter()
        try:
            hook = self.state.email_hooks.get(key)
            if hook is not None:
                return hook(self, self.name, zone_id, attempt)
            with self.state.lock:
                value = self.state.email_summaries.get(key)
            if isinstance(value, Exception):
                raise value
            if isinstance(value, dict):
                return json.loads(json.dumps(value))
            return {
                "email_routing_enabled": False,
                "catch_all_enabled": False,
                "catch_all_forward_to": [],
                "email_routing_error": "",
            }
        finally:
            self.state.leave()


def fake_export_factory(state: FakeExportState):
    def factory(account: dict[str, Any], **kwargs: Any) -> FakeExportClient:
        name = str(
            account.get("name") or account.get("email") or "unknown"
        )
        state.clients.append((name, dict(kwargs)))
        return FakeExportClient(
            name, state, stop_event=kwargs.get("stop_event")
        )

    return factory


class ZoneExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client, cls.cfg = make_client()

    def setUp(self) -> None:
        deps.reset_zone_directory_manager()
        db.delete_zone_directory_accounts_except([])
        db.delete_zone_directory_settings()
        deps.set_proxy_pool(None)
        with open(self.cfg, "w", encoding="utf-8") as handle:
            handle.write(CONFIG_JSON)
        deps.configure(self.cfg)

    def tearDown(self) -> None:
        deps.reset_zone_directory_manager()

    def test_export_all_fields_email_and_csv_headers(self) -> None:
        state = FakeExportState()
        state.zones_by_account = {
            "t1": [
                cloud_zone(
                    "z1",
                    "one.example.com",
                    ns=["ns1.example.com", "ns2.example.com"],
                    paused=True,
                    development_mode="on",
                    original_ns=["orig1.example.com", "orig2.example.com"],
                )
            ],
            "t2": [
                cloud_zone(
                    "z2",
                    "two.example.net",
                    "pending",
                    ["ns3.example.net"],
                    cf_account_id="acc-2",
                    cf_account_name="CF Two",
                    plan_name="Pro",
                    zone_type="partial",
                    paused=False,
                    development_mode="off",
                    original_ns=[],
                )
            ],
        }
        state.email_summaries[("t1", "z1")] = {
            "email_routing_enabled": True,
            "catch_all_enabled": True,
            "catch_all_forward_to": ["owner@example.com", "ops@example.com"],
            "email_routing_error": "",
        }
        state.email_summaries[("t2", "z2")] = {
            "email_routing_error": "读取邮箱路由设置失败: HTTP 403",
        }
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/export-tasks", json={}
            )
            self.assertEqual(created.status_code, 200, created.text)
            body = created.json()
            self.assertEqual(body["scope"], "all")
            self.assertIn(body["status"], {"pending", "discovering", "running"})
            done = wait_export(self.client, body["task_id"])
            self.assertEqual(done["status"], "done", done)
            self.assertEqual(done["accounts_total"], 2)
            self.assertEqual(done["accounts_finished"], 2)
            self.assertEqual(done["accounts_failed"], 0)
            self.assertEqual(done["total"], 2)
            self.assertEqual(done["done"], 2)
            self.assertEqual(done["failed"], 0)
            self.assertTrue(done["can_download"])
            self.assertFalse(done["can_cancel"])
            self.assertFalse(done["can_retry"])
            self.assertRegex(done["filename"], r"^zones_detail_all_\d{8}-\d{6}\.csv$")
            self.assertTrue(done["exported_at"])
            self.assertEqual(
                [(i["index"], i["kind"], i["account"], i["zone_id"], i["zone"])
                 for i in done["items"]],
                [
                    (0, "zone", "t1", "z1", "one.example.com"),
                    (1, "zone", "t2", "z2", "two.example.net"),
                ],
            )
            self.assertTrue(all(i["status"] == "done" for i in done["items"]))
            self.assertTrue(all(i["synced_at"] for i in done["items"]))
            # 全部账号范围按账号读取列表获取详细字段，不逐域名请求详情。
            self.assertEqual(sorted(state.list_calls), ["t1", "t2"])
            self.assertEqual(state.zone_calls, [])
            self.assertEqual(
                sorted(state.email_calls),
                [("t1", "z1"), ("t2", "z2")],
            )
            self.assertTrue(
                any(
                    event["level"] == "warning"
                    and "邮箱转发读取失败" in event["message"]
                    and event["zone_id"] == "z2"
                    for event in done["events"]
                )
            )
            # 共享账号客户端参数与目录刷新一致。
            for _, kwargs in state.clients:
                self.assertEqual(kwargs["workers"], 4)
                self.assertEqual(kwargs["interval"], 0.5)
                self.assertEqual(kwargs["max_retries"], 5)
                self.assertIsNotNone(kwargs["stop_event"])

            response = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{body['task_id']}/download"
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
            self.assertIn("zones_detail_all_", response.headers["content-disposition"])
            self.assertEqual(response.headers["x-zone-export-rows"], "2")
            self.assertEqual(response.headers["x-zone-export-errors"], "0")
            self.assertEqual(
                response.headers["x-zone-export-exported-at"], done["exported_at"]
            )
            header, rows = parse_csv(response)
            self.assertEqual(header, ZONE_DETAIL_CSV_FIELDNAMES)
            self.assertEqual(len(rows), 2)
            first = rows[0]
            self.assertEqual(first["account"], "t1")
            self.assertEqual(first["account_email"], "")
            self.assertEqual(first["name"], "one.example.com")
            self.assertEqual(first["status"], "active")
            self.assertEqual(first["zone_id"], "z1")
            self.assertEqual(first["nameservers"], "ns1.example.com;ns2.example.com")
            self.assertEqual(first["cf_account_id"], "acc-1")
            self.assertEqual(first["cf_account_name"], "CF One")
            self.assertEqual(first["plan_name"], "Free")
            self.assertEqual(first["zone_type"], "full")
            self.assertEqual(first["paused"], "true")
            self.assertEqual(first["development_mode"], "on")
            self.assertEqual(first["created_on"], "2024-01-01T00:00:00Z")
            self.assertEqual(first["activated_on"], "2024-01-02T00:00:00Z")
            self.assertEqual(first["modified_on"], "2024-01-03T00:00:00Z")
            self.assertEqual(
                first["original_name_servers"],
                "orig1.example.com;orig2.example.com",
            )
            self.assertEqual(first["email_routing_enabled"], "true")
            self.assertEqual(first["catch_all_enabled"], "true")
            self.assertEqual(
                first["catch_all_forward_to"],
                "owner@example.com;ops@example.com",
            )
            self.assertEqual(first["email_routing_error"], "")
            self.assertEqual(first["source"], "online_live")
            self.assertEqual(first["synced_at"], done["items"][0]["synced_at"])
            self.assertEqual(first["exported_at"], done["exported_at"])
            self.assertEqual(first["error"], "")
            second = rows[1]
            self.assertEqual(second["name"], "two.example.net")
            self.assertEqual(second["cf_account_id"], "acc-2")
            self.assertEqual(second["plan_name"], "Pro")
            self.assertEqual(second["zone_type"], "partial")
            self.assertEqual(second["paused"], "false")
            self.assertEqual(second["original_name_servers"], "")
            self.assertEqual(second["email_routing_enabled"], "")
            self.assertEqual(second["catch_all_enabled"], "")
            self.assertEqual(second["catch_all_forward_to"], "")
            self.assertIn("HTTP 403", second["email_routing_error"])
            self.assertEqual(second["error"], "")
            # 在线导出不写目录快照。
            self.assertEqual(
                self.client.get("/api/v1/zones/directory").json()["total"], 0
            )

    def test_export_selected_partial_error_rows_and_retry(self) -> None:
        state = FakeExportState()
        state.zone_details[("t1", "z2")] = cloud_zone(
            "z2", "two.example.com", "active", ["ns2.example.com"]
        )
        state.zone_details[("t2", "z1")] = cloud_zone(
            "z1", "one.example.net", "pending", ["ns1.example.net"]
        )
        state.email_summaries[("t1", "z2")] = {
            "email_routing_enabled": True,
            "catch_all_enabled": False,
            "catch_all_forward_to": [],
            "email_routing_error": "",
        }

        def fail_first(
            client: FakeExportClient, _account: str, _zone_id: str, attempt: int
        ) -> dict[str, Any]:
            if attempt == 1:
                raise RuntimeError("HTTP 503 服务端临时错误")
            return json.loads(
                json.dumps(state.zone_details[("t2", "z1")])
            )

        state.zone_hooks[("t2", "z1")] = fail_first
        store = deps.get_zone_directory_manager().store
        revision_before = store.revision
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [
                        {"account": "t1", "zone_id": "z2"},
                        {"account": "t2", "zone_id": "z1"},
                    ],
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            task_id = created.json()["task_id"]
            partial = wait_export(self.client, task_id)
            self.assertEqual(partial["status"], "partial", partial)
            self.assertEqual(partial["run_seq"], 1)
            self.assertEqual(partial["total"], 2)
            self.assertEqual(partial["done"], 1)
            self.assertEqual(partial["failed"], 1)
            self.assertEqual(partial["retryable_failed"], 1)
            self.assertTrue(partial["can_retry"])
            self.assertTrue(partial["can_download"])
            by_index = partial["items"]
            self.assertEqual(by_index[0]["status"], "done")
            self.assertEqual(by_index[0]["zone"], "two.example.com")
            self.assertEqual(by_index[1]["status"], "error")
            self.assertEqual(by_index[1]["zone"], "")
            self.assertEqual(by_index[1]["error_kind"], "server_error")
            self.assertTrue(by_index[1]["retryable"])
            self.assertIn("HTTP 503", by_index[1]["message"])
            self.assertTrue(by_index[1]["synced_at"])

            response = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["x-zone-export-rows"], "2")
            self.assertEqual(response.headers["x-zone-export-errors"], "1")
            _, rows = parse_csv(response)
            self.assertEqual([row["zone_id"] for row in rows], ["z2", "z1"])
            self.assertEqual(rows[0]["source"], "online_live")
            self.assertEqual(rows[0]["error"], "")
            self.assertEqual(rows[0]["email_routing_enabled"], "true")
            self.assertEqual(rows[0]["catch_all_enabled"], "false")
            self.assertEqual(rows[1]["name"], "")
            self.assertEqual(rows[1]["source"], "online_live")
            self.assertIn("HTTP 503", rows[1]["error"])
            self.assertEqual(rows[1]["email_routing_enabled"], "")
            self.assertIn("HTTP 503", rows[1]["email_routing_error"] + rows[1]["error"])

            retried = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/retry"
            )
            self.assertEqual(retried.status_code, 200, retried.text)
            self.assertEqual(retried.json()["run_seq"], 2)
            done = wait_export(self.client, task_id)
            self.assertEqual(done["status"], "done", done)
            self.assertEqual(done["run_seq"], 2)
            self.assertEqual(done["done"], 2)
            self.assertEqual(done["failed"], 0)
            self.assertEqual(done["retryable_failed"], 0)
            self.assertFalse(done["can_retry"])
            self.assertEqual(
                [item["index"] for item in done["items"]], [0, 1]
            )
            self.assertEqual(done["items"][1]["status"], "done")
            self.assertEqual(done["items"][1]["zone"], "one.example.net")
            self.assertEqual(done["items"][1]["attempts"], 0)
            self.assertEqual(
                state.zone_calls.count(("t2", "z1")), 2
            )
            final_response = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(final_response.status_code, 200)
            self.assertEqual(
                final_response.headers["x-zone-export-errors"], "0"
            )
            _, final_rows = parse_csv(final_response)
            self.assertEqual(
                [(row["account"], row["zone_id"], row["error"]) for row in final_rows],
                [
                    ("t1", "z2", ""),
                    ("t2", "z1", ""),
                ],
            )
            self.assertEqual(
                final_rows[1]["synced_at"],
                done["items"][1]["synced_at"],
            )
            # 导出与重试不修改目录快照版本。
            self.assertEqual(store.revision, revision_before)

    def test_export_account_discovery_failure_retry_and_error_row(self) -> None:
        state = FakeExportState()
        state.zones_by_account["t1"] = [
            cloud_zone("z1", "one.example.com")
        ]

        def list_second(
            _client: FakeExportClient, _account: str, attempt: int
        ) -> list[dict[str, Any]]:
            if attempt == 1:
                raise RuntimeError("HTTP 503 服务端临时错误")
            return [cloud_zone("z9", "nine.example.net", "pending", ["ns9.example.net"])]

        state.list_hooks["t2"] = list_second
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={"scope": "all"},
            )
            task_id = created.json()["task_id"]
            partial = wait_export(self.client, task_id)
            self.assertEqual(partial["status"], "partial", partial)
            self.assertEqual(partial["accounts_total"], 2)
            self.assertEqual(partial["accounts_finished"], 2)
            self.assertEqual(partial["accounts_failed"], 1)
            self.assertEqual(partial["total"], 2)
            self.assertEqual(partial["done"], 1)
            self.assertEqual(partial["failed"], 1)
            self.assertEqual(partial["retryable_failed"], 1)
            self.assertTrue(partial["can_retry"])
            self.assertTrue(partial["can_download"])
            accounts = {row["account"]: row for row in partial["accounts"]}
            self.assertEqual(accounts["t1"]["status"], "done")
            self.assertEqual(accounts["t1"]["zones_total"], 1)
            self.assertEqual(accounts["t2"]["status"], "error")
            self.assertEqual(accounts["t2"]["zones_total"], 0)
            self.assertEqual(accounts["t2"]["error_kind"], "server_error")
            self.assertTrue(accounts["t2"]["retryable"])
            self.assertEqual(
                [
                    (item["index"], item["kind"], item["account"], item["zone_id"])
                    for item in partial["items"]
                ],
                [
                    (0, "zone", "t1", "z1"),
                    (1, "account", "t2", ""),
                ],
            )
            account_item = partial["items"][1]
            self.assertEqual(account_item["status"], "error")
            self.assertEqual(account_item["zone"], "")
            self.assertTrue(account_item["retryable"])
            self.assertIn("HTTP 503", account_item["message"])

            response = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["x-zone-export-rows"], "2")
            self.assertEqual(response.headers["x-zone-export-errors"], "1")
            _, rows = parse_csv(response)
            self.assertEqual(rows[0]["name"], "one.example.com")
            self.assertEqual(rows[0]["error"], "")
            self.assertEqual(rows[1]["account"], "t2")
            self.assertEqual(rows[1]["name"], "")
            self.assertEqual(rows[1]["zone_id"], "")
            self.assertEqual(rows[1]["source"], "online_live")
            self.assertTrue(rows[1]["synced_at"])
            self.assertIn("HTTP 503", rows[1]["error"])

            retried = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/retry"
            )
            self.assertEqual(retried.status_code, 200, retried.text)
            done = wait_export(self.client, task_id)
            self.assertEqual(done["status"], "done", done)
            self.assertEqual(done["accounts_failed"], 0)
            self.assertEqual(done["accounts_finished"], 2)
            self.assertEqual(done["total"], 3)
            self.assertEqual(done["done"], 3)
            self.assertEqual(done["failed"], 0)
            self.assertEqual(
                [
                    (item["index"], item["kind"], item["status"], item["account"], item["zone_id"])
                    for item in done["items"]
                ],
                [
                    (0, "zone", "done", "t1", "z1"),
                    (1, "account", "done", "t2", ""),
                    (2, "zone", "done", "t2", "z9"),
                ],
            )
            self.assertIn("已恢复", done["items"][1]["message"])
            self.assertTrue(done["items"][1]["retryable"] is False)
            final_response = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(final_response.status_code, 200)
            self.assertEqual(
                final_response.headers["x-zone-export-rows"], "2"
            )
            self.assertEqual(
                final_response.headers["x-zone-export-errors"], "0"
            )
            _, final_rows = parse_csv(final_response)
            self.assertEqual(
                [(row["account"], row["name"]) for row in final_rows],
                [("t1", "one.example.com"), ("t2", "nine.example.net")],
            )
            self.assertTrue(all(row["error"] == "" for row in final_rows))

    def test_export_cancel_conflict_download_guards_and_restart_404(self) -> None:
        state = FakeExportState()
        state.zones_by_account["t1"] = [cloud_zone("z1", "one.example.com")]
        state.zones_by_account["t2"] = []
        release = threading.Event()
        entered = threading.Event()

        def slow_email(
            _client: FakeExportClient, _account: str, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            entered.set()
            release.wait(3)
            return {
                "email_routing_enabled": False,
                "catch_all_enabled": False,
                "catch_all_forward_to": [],
                "email_routing_error": "",
            }

        state.email_hooks[("t1", "z1")] = slow_email
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={"scope": "all"},
            )
            self.assertEqual(created.status_code, 200, created.text)
            task_id = created.json()["task_id"]
            self.assertTrue(entered.wait(3))
            running = wait_export(
                self.client, task_id, lambda snap: len(snap["in_flight"]) > 0
            )
            self.assertEqual(running["status"], "running")
            self.assertEqual(running["in_flight"], ["t1/z1"])

            second = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={"scope": "all"},
            )
            self.assertEqual(second.status_code, 409, second.text)
            self.assertEqual(
                second.json()["detail"],
                "已有域名导出任务进行中，请等待完成或取消",
            )
            early = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(early.status_code, 409)
            self.assertEqual(early.json()["detail"], "导出任务尚未完成，暂不能下载")

            cancel = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertEqual(cancel.json()["status"], "cancelling")
            cancel_again = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel_again.status_code, 200, cancel_again.text)
            self.assertEqual(cancel_again.json()["status"], "cancelling")
            release.set()
            cancelled = wait_export(self.client, task_id)
            self.assertEqual(cancelled["status"], "cancelled", cancelled)
            self.assertEqual(cancelled["can_cancel"], False)
            self.assertFalse(cancelled["can_download"])
            self.assertFalse(cancelled["can_retry"])
            self.assertEqual(cancelled["cancelled"], 1)
            self.assertEqual(cancelled["exported_at"], "")
            self.assertEqual(cancelled["filename"], "")
            cancelled_download = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(cancelled_download.status_code, 409)
            self.assertEqual(
                cancelled_download.json()["detail"],
                "导出任务已取消，不能下载",
            )
            late_cancel = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/cancel"
            )
            self.assertEqual(late_cancel.status_code, 409)
            self.assertEqual(
                late_cancel.json()["detail"], "导出任务已结束，不能取消"
            )
            late_retry = self.client.post(
                f"/api/v1/zones/directory/export-tasks/{task_id}/retry"
            )
            self.assertEqual(late_retry.status_code, 409)
            self.assertEqual(
                late_retry.json()["detail"], "没有可重试的失败项"
            )
            deps.reset_zone_directory_manager()
            missing = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}"
            )
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(
                missing.json()["detail"],
                f"导出任务不存在或已失效: {task_id}",
            )
            missing_download = self.client.get(
                f"/api/v1/zones/directory/export-tasks/{task_id}/download"
            )
            self.assertEqual(missing_download.status_code, 404)

    def test_export_retry_log_mapping(self) -> None:
        state = FakeExportState()
        release = threading.Event()

        def retry_then_ok(
            client: FakeExportClient, _account: str, zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            client.emit_log(
                f"[RETRY] GET /zones/{zone_id} 触发 Cloudflare 限流 429，0.2s 后重试 (1/5)"
            )
            release.wait(3)
            return cloud_zone(zone_id, "one.example.com", "moved", ["ns-new.example.com"])

        state.zone_hooks[("t1", "z1")] = retry_then_ok
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [{"account": "t1", "zone_id": "z1"}],
                },
            )
            task_id = created.json()["task_id"]
            retrying = wait_export(
                self.client,
                task_id,
                lambda snap: snap["items"][0]["attempts"] >= 1,
            )
            item = retrying["items"][0]
            self.assertEqual(item["status"], "running")
            self.assertEqual(item["retry_kind"], "rate_limit")
            self.assertAlmostEqual(item["retry_delay"], 0.2)
            self.assertTrue(item["retry_until"])
            self.assertIn("重试", item["message"])
            self.assertTrue(
                any(
                    event["level"] == "warning"
                    and event["account"] == "t1"
                    and event["zone_id"] == "z1"
                    and "重试" in event["message"]
                    for event in retrying["events"]
                )
            )
            release.set()
            done = wait_export(self.client, task_id)
            self.assertEqual(done["status"], "done")
            self.assertEqual(done["items"][0]["attempts"], 1)
            self.assertEqual(done["items"][0]["retry_kind"], "")
            self.assertEqual(done["items"][0]["retry_delay"], 0.0)
            self.assertEqual(done["items"][0]["retry_until"], "")
            self.assertEqual(done["items"][0]["zone"], "one.example.com")

    def test_export_validation_and_limits(self) -> None:
        state = FakeExportState()
        with mock.patch(
            "webui.backend.zone_directory.export_runner.gateway."
            "create_directory_client",
            side_effect=fake_export_factory(state),
        ):
            empty = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={"scope": "selected", "items": []},
            )
            self.assertEqual(empty.status_code, 400)
            self.assertEqual(empty.json()["detail"], "至少选择一个要导出的域名")
            duplicate = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z1"},
                    ],
                },
            )
            self.assertEqual(duplicate.status_code, 400)
            self.assertEqual(
                duplicate.json()["detail"],
                "存在重复的导出目标: t1/z1",
            )
            unknown = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [{"account": "nope", "zone_id": "z1"}],
                },
            )
            self.assertEqual(unknown.status_code, 400)
            self.assertIn("未知账号", unknown.json()["detail"])
            missing = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [{"account": "t1", "zone_id": ""}],
                },
            )
            self.assertEqual(missing.status_code, 400)
            self.assertEqual(
                missing.json()["detail"], "第 1 项缺少账号或 Zone ID"
            )
            too_many = self.client.post(
                "/api/v1/zones/directory/export-tasks",
                json={
                    "scope": "selected",
                    "items": [
                        {"account": "t1", "zone_id": f"z{i}"}
                        for i in range(1001)
                    ],
                },
            )
            self.assertEqual(too_many.status_code, 400)
            self.assertEqual(
                too_many.json()["detail"],
                "单次最多在线导出 1000 个域名，请分批提交",
            )
            offline_too_many = self.client.post(
                "/api/v1/zones/directory/export-offline-selected.csv",
                json={
                    "items": [
                        {"account": "t1", "zone_id": f"z{i}"}
                        for i in range(5001)
                    ]
                },
            )
            self.assertEqual(offline_too_many.status_code, 400)
            self.assertEqual(
                offline_too_many.json()["detail"],
                "单次最多离线导出 5000 个域名，请分批提交",
            )
        self.assertEqual(state.list_calls, [])
        self.assertEqual(state.zone_calls, [])
        self.assertEqual(state.email_calls, [])

    def test_offline_export_all_account_filter_headers_and_old_snapshot(self) -> None:
        t1_synced = now_iso(-60)
        old_synced = now_iso(-7200)
        manager = deps.get_zone_directory_manager()
        store = manager.store
        store.commit_snapshot(
            config_account("t1"),
            [
                cloud_zone(
                    "z1",
                    "one.example.com",
                    "active",
                    ["ns1.example.com", "ns2.example.com"],
                    paused=True,
                    original_ns=["orig1.example.com"],
                )
            ],
            synced_at=t1_synced,
            last_attempt_at=t1_synced,
        )
        db.upsert_zone_directory_snapshot(
            {
                "account": "t2",
                "config_fingerprint": account_fingerprint(config_account("t2")),
                "zones_json": json.dumps(
                    [
                        {
                            "id": "z2",
                            "name": "two.example.net",
                            "status": "pending",
                            "name_servers": ["ns3.example.net"],
                        }
                    ],
                    ensure_ascii=False,
                ),
                "zone_count": 1,
                "synced_at": old_synced,
                "last_attempt_at": old_synced,
                "last_error": "",
            }
        )
        deps.reset_zone_directory_manager()

        directory = self.client.get("/api/v1/zones/directory").json()
        items = {(row["account"], row["id"]): row for row in directory["items"]}
        self.assertEqual(items[("t1", "z1")]["cf_account_id"], "acc-1")
        self.assertEqual(items[("t1", "z1")]["cf_account_name"], "CF One")
        self.assertEqual(items[("t1", "z1")]["plan_name"], "Free")
        self.assertEqual(items[("t1", "z1")]["zone_type"], "full")
        self.assertEqual(items[("t1", "z1")]["paused"], True)
        self.assertEqual(items[("t1", "z1")]["development_mode"], "off")
        self.assertEqual(items[("t1", "z1")]["created_on"], "2024-01-01T00:00:00Z")
        self.assertEqual(items[("t1", "z1")]["activated_on"], "2024-01-02T00:00:00Z")
        self.assertEqual(items[("t1", "z1")]["modified_on"], "2024-01-03T00:00:00Z")
        self.assertEqual(
            items[("t1", "z1")]["original_name_servers"],
            ["orig1.example.com"],
        )
        self.assertEqual(items[("t1", "z1")]["synced_at"], t1_synced)
        old = items[("t2", "z2")]
        self.assertEqual(old["synced_at"], old_synced)
        self.assertEqual(old["cf_account_id"], "")
        self.assertEqual(old["cf_account_name"], "")
        self.assertEqual(old["plan_name"], "")
        self.assertEqual(old["zone_type"], "")
        self.assertIsNone(old["paused"])
        self.assertEqual(old["development_mode"], "")
        self.assertEqual(old["original_name_servers"], [])
        revision_before = directory["revision"]

        with mock.patch(
            "webui.backend.engine_adapter.build_updater",
            side_effect=AssertionError("离线导出不应访问 Cloudflare"),
        ):
            response = self.client.get("/api/v1/zones/directory/export-offline.csv")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
            self.assertRegex(
                response.headers["content-disposition"],
                r"zones_detail_offline_all_\d{8}-\d{6}\.csv",
            )
            self.assertEqual(response.headers["x-zone-directory-covered-count"], "2")
            self.assertEqual(response.headers["x-zone-directory-missing-count"], "0")
            self.assertEqual(response.headers["x-zone-directory-stale-count"], "1")
            self.assertEqual(
                response.headers["x-zone-directory-revision"],
                str(revision_before),
            )
            self.assertEqual(response.headers["x-zone-export-rows"], "2")
            self.assertEqual(response.headers["x-zone-export-errors"], "0")
            header, rows = parse_csv(response)
            self.assertEqual(header, ZONE_DETAIL_CSV_FIELDNAMES)
            self.assertEqual(len(rows), 2)
            first, second = rows
            self.assertEqual(first["account"], "t1")
            self.assertEqual(first["name"], "one.example.com")
            self.assertEqual(first["nameservers"], "ns1.example.com;ns2.example.com")
            self.assertEqual(first["cf_account_id"], "acc-1")
            self.assertEqual(first["plan_name"], "Free")
            self.assertEqual(first["paused"], "true")
            self.assertEqual(first["original_name_servers"], "orig1.example.com")
            self.assertEqual(first["email_routing_enabled"], "")
            self.assertEqual(first["catch_all_enabled"], "")
            self.assertEqual(first["catch_all_forward_to"], "")
            self.assertEqual(first["email_routing_error"], OFFLINE_EMAIL_NOTE)
            self.assertEqual(first["source"], "offline_cache")
            self.assertEqual(first["synced_at"], t1_synced)
            self.assertTrue(first["exported_at"])
            self.assertEqual(first["error"], "")
            self.assertEqual(second["account"], "t2")
            self.assertEqual(second["name"], "two.example.net")
            self.assertEqual(second["nameservers"], "ns3.example.net")
            self.assertEqual(second["cf_account_id"], "")
            self.assertEqual(second["cf_account_name"], "")
            self.assertEqual(second["plan_name"], "")
            self.assertEqual(second["zone_type"], "")
            self.assertEqual(second["paused"], "")
            self.assertEqual(second["development_mode"], "")
            self.assertEqual(second["created_on"], "")
            self.assertEqual(second["original_name_servers"], "")
            self.assertEqual(second["email_routing_error"], OFFLINE_EMAIL_NOTE)
            self.assertEqual(second["source"], "offline_cache")
            self.assertEqual(second["synced_at"], old_synced)
            self.assertEqual(second["error"], "")

            filtered = self.client.get(
                "/api/v1/zones/directory/export-offline.csv",
                params={"filter": "TWO", "status": "pending"},
            )
            self.assertEqual(filtered.status_code, 200, filtered.text)
            self.assertEqual(filtered.headers["x-zone-export-rows"], "1")
            self.assertEqual(filtered.headers["x-zone-export-rows"], "1")
            _, filtered_rows = parse_csv(filtered)
            self.assertEqual([row["name"] for row in filtered_rows], ["two.example.net"])

            conditioned = self.client.get(
                "/api/v1/zones/directory/export-offline.csv",
                params=[
                    ("condition", "account:equals:t2"),
                    ("condition", "name:contains:two"),
                ],
            )
            self.assertEqual(conditioned.status_code, 200, conditioned.text)
            self.assertEqual(conditioned.headers["x-zone-export-rows"], "1")
            _, conditioned_rows = parse_csv(conditioned)
            self.assertEqual(
                [row["name"] for row in conditioned_rows], ["two.example.net"]
            )
            bad_condition = self.client.get(
                "/api/v1/zones/directory/export-offline.csv",
                params={"condition": "status:equals:unknown"},
            )
            self.assertEqual(bad_condition.status_code, 400)
            self.assertIsInstance(bad_condition.json()["detail"], str)

            single = self.client.get(
                "/api/v1/zones/directory/export-offline.csv",
                params={"account": "t1"},
            )
            self.assertEqual(single.status_code, 200, single.text)
            self.assertRegex(
                single.headers["content-disposition"],
                r"zones_detail_offline_t1_\d{8}-\d{6}\.csv",
            )
            self.assertEqual(single.headers["x-zone-directory-covered-count"], "1")
            self.assertEqual(single.headers["x-zone-directory-missing-count"], "0")
            self.assertEqual(single.headers["x-zone-directory-stale-count"], "0")
            _, single_rows = parse_csv(single)
            self.assertEqual([row["account"] for row in single_rows], ["t1"])

            unknown = self.client.get(
                "/api/v1/zones/directory/export-offline.csv",
                params={"account": "nope"},
            )
            self.assertEqual(unknown.status_code, 400)
            self.assertIn("未知账号", unknown.json()["detail"])

            selected = self.client.post(
                "/api/v1/zones/directory/export-offline-selected.csv",
                json={
                    "items": [
                        {"account": "t2", "zone_id": "z2"},
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "missing"},
                    ]
                },
            )
            self.assertEqual(selected.status_code, 200, selected.text)
            self.assertRegex(
                selected.headers["content-disposition"],
                r"zones_detail_offline_selected_\d{8}-\d{6}\.csv",
            )
            self.assertEqual(selected.headers["x-zone-export-rows"], "3")
            self.assertEqual(selected.headers["x-zone-export-errors"], "1")
            self.assertEqual(
                selected.headers["x-zone-directory-revision"],
                str(revision_before),
            )
            _, selected_rows = parse_csv(selected)
            self.assertEqual(
                [(row["account"], row["zone_id"]) for row in selected_rows],
                [("t2", "z2"), ("t1", "z1"), ("t1", "missing")],
            )
            self.assertEqual(selected_rows[0]["source"], "offline_cache")
            self.assertEqual(selected_rows[0]["synced_at"], old_synced)
            self.assertEqual(selected_rows[1]["plan_name"], "Free")
            self.assertEqual(selected_rows[2]["name"], "")
            self.assertEqual(selected_rows[2]["source"], "offline_cache")
            self.assertEqual(selected_rows[2]["synced_at"], t1_synced)
            self.assertEqual(
                selected_rows[2]["error"],
                "目录缓存中不存在该域名，请先同步或刷新",
            )
            self.assertEqual(
                selected_rows[2]["email_routing_error"], OFFLINE_EMAIL_NOTE
            )

            # 离线导出与所选导出均不改变 revision。
            after = self.client.get("/api/v1/zones/directory").json()
            self.assertEqual(after["revision"], revision_before)
            # 所选刷新会一并更新扩展字段并写穿 SQLite。
            refreshed = deps.get_zone_directory_manager().store.refresh_zone_in_snapshot(
                config_account("t1"),
                "z1",
                cloud_zone(
                    "z1",
                    "one-renamed.example.com",
                    "moved",
                    ["new-ns.example.com"],
                    plan_name="Pro",
                    paused=False,
                ),
            )
            self.assertTrue(refreshed["ok"])
            updated = self.client.get("/api/v1/zones/directory").json()
            updated_item = next(
                row for row in updated["items"] if row["account"] == "t1"
            )
            self.assertEqual(updated_item["name"], "one-renamed.example.com")
            self.assertEqual(updated_item["status"], "moved")
            self.assertEqual(updated_item["plan_name"], "Pro")
            self.assertEqual(updated_item["paused"], False)
            self.assertEqual(updated_item["synced_at"], refreshed["synced_at"])
            self.assertNotEqual(updated_item["synced_at"], t1_synced)
            updated_account = next(
                row for row in updated["accounts"] if row["account"] == "t1"
            )
            self.assertEqual(updated_account["synced_at"], t1_synced)
            rows_db = {row["account"]: row for row in db.load_zone_directory_rows()}
            stored = json.loads(rows_db["t1"]["zones_json"])
            self.assertEqual(stored[0]["plan_name"], "Pro")
            self.assertEqual(stored[0]["synced_at"], refreshed["synced_at"])
            after_refresh_export = self.client.get(
                "/api/v1/zones/directory/export-offline.csv"
            )
            self.assertEqual(after_refresh_export.status_code, 200)
            _, after_refresh_rows = parse_csv(after_refresh_export)
            refreshed_export_row = next(
                row
                for row in after_refresh_rows
                if row["name"] == "one-renamed.example.com"
            )
            self.assertEqual(
                refreshed_export_row["synced_at"], refreshed["synced_at"]
            )

            zones_service.invalidate()
            empty = self.client.get("/api/v1/zones/directory/export-offline.csv")
            self.assertEqual(empty.status_code, 409)
            self.assertEqual(
                empty.json()["detail"],
                "暂无可离线导出的域名快照，请先同步账号",
            )


class EmailRoutingSummaryAdapterTest(unittest.TestCase):
    def test_read_email_routing_summary_success_and_partial_error(self) -> None:
        class OkUpdater:
            def api_request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
                if path.endswith("/email/routing"):
                    return {"result": {"enabled": True}}
                return {
                    "result": {
                        "enabled": True,
                        "actions": [
                            {"type": "forward", "value": ["a@example.com", "b@example.com"]}
                        ],
                    }
                }

        summary = engine_adapter.read_email_routing_summary(OkUpdater(), "z1")
        self.assertIs(summary["email_routing_enabled"], True)
        self.assertIs(summary["catch_all_enabled"], True)
        self.assertEqual(
            summary["catch_all_forward_to"],
            ["a@example.com", "b@example.com"],
        )
        self.assertEqual(summary["email_routing_error"], "")

        class PartialUpdater:
            def api_request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
                if path.endswith("/email/routing"):
                    raise RuntimeError("HTTP 403 forbidden")
                return {
                    "result": {
                        "enabled": False,
                        "actions": [{"type": "forward", "value": "owner@example.com"}],
                    }
                }

        partial = engine_adapter.read_email_routing_summary(PartialUpdater(), "z1")
        self.assertIsNone(partial["email_routing_enabled"])
        self.assertIs(partial["catch_all_enabled"], False)
        self.assertEqual(partial["catch_all_forward_to"], ["owner@example.com"])
        self.assertIn("读取邮箱路由设置失败", partial["email_routing_error"])


if __name__ == "__main__":
    unittest.main()
