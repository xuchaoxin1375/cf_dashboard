# -*- coding: utf-8 -*-
"""域名目录自动拉取设置、严格手动模式与所选域名刷新任务测试（无外网依赖）。"""

from __future__ import annotations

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
from webui.backend.errors import StateConflictError  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402
from webui.backend.zone_directory.contracts import (  # noqa: E402
    ZoneDirectorySettings,
    ZoneRefreshSnapshot,
)
from webui.backend.zone_directory.refresh_manager import (  # noqa: E402
    ZoneRefreshManager,
)
from webui.backend.zone_directory.store import ZoneSnapshotStore  # noqa: E402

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
    tmp = tempfile.mkdtemp(prefix="cf_zone_refresh_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app("")), cfg


def zone(
    zone_id: str,
    name: str,
    status: str = "active",
    ns: Optional[list[str]] = None,
) -> dict[str, Any]:
    return {
        "id": zone_id,
        "name": name,
        "status": status,
        "name_servers": (
            ns if ns is not None else ["ns1.example.com", "ns2.example.com"]
        ),
    }


def now_iso(offset_seconds: float = 0.0) -> str:
    value = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return value.isoformat(timespec="milliseconds")


def assert_refresh_invariants(
    test: unittest.TestCase, snap: dict[str, Any]
) -> None:
    ZoneRefreshSnapshot.model_validate(snap)
    items = snap["items"]
    test.assertEqual(snap["total"], len(items))
    test.assertEqual(
        [item["index"] for item in items], list(range(len(items)))
    )
    test.assertEqual(
        snap["finished"],
        snap["done"]
        + snap["removed"]
        + snap["failed"]
        + snap["cancelled"],
    )
    test.assertEqual(
        snap["done"], sum(1 for i in items if i["status"] == "done")
    )
    test.assertEqual(
        snap["removed"],
        sum(1 for i in items if i["status"] == "removed"),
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
    in_flight = [
        f"{item['account']}/{item['zone_id']}"
        for item in items
        if item["status"] == "refreshing"
    ]
    test.assertEqual(snap["in_flight"], in_flight)
    pending = sum(1 for i in items if i["status"] == "pending")
    test.assertEqual(
        len(in_flight) + pending + snap["finished"], snap["total"]
    )
    test.assertLessEqual(len(in_flight), snap["params"]["workers"])
    test.assertEqual(
        snap["can_cancel"], snap["status"] in {"pending", "running"}
    )
    terminal = snap["status"] in TERMINAL
    test.assertEqual(
        snap["can_retry"],
        terminal and snap["retryable_failed"] > 0,
    )


def wait_refresh(
    client: Any,
    task_id: str,
    predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/v1/zones/directory/refresh-tasks/{task_id}"
        )
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        if predicate is None:
            if last["status"] in TERMINAL:
                return last
        elif predicate(last):
            return last
        time.sleep(0.01)
    raise AssertionError(f"刷新任务未在 {timeout}s 内达到期望状态: {last}")


class FakeRefreshState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.zones: dict[tuple[str, str], dict[str, Any]] = {}
        self.hooks: dict[
            tuple[str, str],
            Callable[[Any, str, int], dict[str, Any]],
        ] = {}
        self.calls: list[tuple[str, str]] = []
        self.attempts: dict[tuple[str, str], int] = {}
        self.active = 0
        self.max_active = 0
        self.clients: list[tuple[str, dict[str, Any]]] = []


class FakeRefreshClient:
    def __init__(
        self,
        name: str,
        state: FakeRefreshState,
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

    def get_zone(self, zone_id: str) -> dict[str, Any]:
        key = (self.name, zone_id)
        with self.state.lock:
            self.state.calls.append(key)
            attempt = self.state.attempts.get(key, 0) + 1
            self.state.attempts[key] = attempt
            self.state.active += 1
            self.state.max_active = max(
                self.state.max_active, self.state.active
            )
        try:
            hook = self.state.hooks.get(key)
            if hook is not None:
                return hook(self, zone_id, attempt)
            with self.state.lock:
                data = self.state.zones.get(key)
            if data is None:
                raise RuntimeError(
                    f"HTTP 404, API 请求失败: zone {zone_id} not found"
                )
            return dict(data)
        finally:
            with self.state.lock:
                self.state.active -= 1


def fake_refresh_factory(state: FakeRefreshState):
    def factory(account: dict[str, Any], **kwargs: Any) -> FakeRefreshClient:
        name = str(
            account.get("name") or account.get("email") or "unknown"
        )
        state.clients.append((name, dict(kwargs)))
        return FakeRefreshClient(
            name, state, stop_event=kwargs.get("stop_event")
        )

    return factory


class ZoneDirectoryRefreshTest(unittest.TestCase):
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
        deps.set_proxy_pool(None)

    def store(self) -> ZoneSnapshotStore:
        return deps.get_zone_directory_store()

    def seed_snapshot(
        self,
        name: str,
        zones: list[dict[str, Any]],
        *,
        synced_at: str = "",
        last_attempt_at: str = "",
        last_error: str = "",
    ) -> None:
        synced = synced_at or now_iso()
        self.store().commit_snapshot(
            config_account(name),
            zones,
            synced_at=synced,
            last_attempt_at=last_attempt_at or synced,
            last_error=last_error,
        )

    # ---- 设置接口与持久化 ----

    def test_settings_defaults_get_and_no_row_written(self) -> None:
        response = self.client.get("/api/v1/settings/zone-directory")
        self.assertEqual(response.status_code, 200, response.text)
        ZoneDirectorySettings.model_validate(response.json())
        self.assertEqual(
            response.json(),
            {
                "auto_sync_enabled": False,
                "auto_sync_interval_minutes": 60,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
                "updated_at": "",
            },
        )
        self.assertIsNone(db.get_zone_directory_settings())
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["ttl_seconds"], 3600)
        revision = directory["revision"]
        saved = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 15,
                "sync_account_workers": 12,
                "sync_request_interval": 0.25,
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        body = saved.json()
        self.assertTrue(body["auto_sync_enabled"])
        self.assertEqual(body["auto_sync_interval_minutes"], 15)
        self.assertEqual(body["sync_account_workers"], 12)
        self.assertEqual(body["sync_request_interval"], 0.25)
        self.assertTrue(body["updated_at"])
        self.assertEqual(
            self.client.get("/api/v1/settings/zone-directory").json(), body
        )
        persisted = db.get_zone_directory_settings()
        self.assertIsNotNone(persisted)
        self.assertTrue(persisted["auto_sync_enabled"])
        self.assertEqual(persisted["auto_sync_interval_minutes"], 15)
        self.assertEqual(persisted["sync_account_workers"], 12)
        self.assertEqual(persisted["sync_request_interval"], 0.25)
        after = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(after["ttl_seconds"], 900)
        self.assertEqual(after["revision"], revision)

        # 重启后从 SQLite 恢复设置。
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/settings/zone-directory").json()
        self.assertEqual(restored, body)
        self.assertEqual(
            self.client.get("/api/v1/zones/directory").json()["ttl_seconds"],
            900,
        )
        idle = self.client.get("/api/v1/zones/directory/sync").json()
        self.assertEqual(
            idle["params"],
            {"account_workers": 12, "interval": 0.25, "max_retries": 5},
        )

    def test_settings_validation_and_422(self) -> None:
        valid = {
            "auto_sync_enabled": True,
            "auto_sync_interval_minutes": 60,
            "sync_account_workers": 8,
            "sync_request_interval": 0.5,
        }
        for minutes in (4, 0, -1, 1441):
            response = self.client.put(
                "/api/v1/settings/zone-directory",
                json={**valid, "auto_sync_interval_minutes": minutes},
            )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["detail"],
                "自动拉取间隔需为 5~1440 分钟",
            )
        for workers in (0, 21, -1):
            response = self.client.put(
                "/api/v1/settings/zone-directory",
                json={**valid, "sync_account_workers": workers},
            )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["detail"],
                "同步账号并发需为 1~20 的整数",
            )
        for interval in (0.05, 5.1, -0.1):
            response = self.client.put(
                "/api/v1/settings/zone-directory",
                json={**valid, "sync_request_interval": interval},
            )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["detail"],
                "账号内请求间隔需为 0.1~5 秒",
            )
        for bad_workers in (1.5, True, "many"):
            response = self.client.put(
                "/api/v1/settings/zone-directory",
                json={**valid, "sync_account_workers": bad_workers},
            )
            self.assertEqual(response.status_code, 422, response.text)
            self.assertIsInstance(response.json()["detail"], str)
        for bad_interval in (True, "fast"):
            response = self.client.put(
                "/api/v1/settings/zone-directory",
                json={**valid, "sync_request_interval": bad_interval},
            )
            self.assertEqual(response.status_code, 422, response.text)
            self.assertIsInstance(response.json()["detail"], str)
        self.assertIsNone(db.get_zone_directory_settings())
        missing = self.client.put(
            "/api/v1/settings/zone-directory",
            json={"auto_sync_enabled": True},
        )
        self.assertEqual(missing.status_code, 422, missing.text)
        self.assertIsInstance(missing.json()["detail"], str)
        self.assertIn("请求参数格式错误：", missing.json()["detail"])
        missing_speed = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 10,
            },
        )
        self.assertEqual(missing_speed.status_code, 422, missing_speed.text)
        self.assertIn("请求参数格式错误：", missing_speed.json()["detail"])
        wrong = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                **valid,
                "auto_sync_enabled": {"unexpected": True},
            },
        )
        self.assertEqual(wrong.status_code, 422, wrong.text)
        self.assertIsInstance(wrong.json()["detail"], str)
        # 边界值可保存；关闭时仍可保存间隔与同步速度供后续使用。
        ok = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": False,
                "auto_sync_interval_minutes": 1440,
                "sync_account_workers": 1,
                "sync_request_interval": 0.1,
            },
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertFalse(ok.json()["auto_sync_enabled"])
        self.assertEqual(ok.json()["auto_sync_interval_minutes"], 1440)
        self.assertEqual(ok.json()["sync_account_workers"], 1)
        self.assertEqual(ok.json()["sync_request_interval"], 0.1)
        ok2 = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 5,
                "sync_account_workers": 20,
                "sync_request_interval": 5,
            },
        )
        self.assertEqual(ok2.status_code, 200, ok2.text)
        self.assertEqual(ok2.json()["auto_sync_interval_minutes"], 5)
        self.assertEqual(ok2.json()["sync_account_workers"], 20)
        self.assertEqual(ok2.json()["sync_request_interval"], 5.0)
        self.assertEqual(
            self.client.get("/api/v1/zones/directory").json()["ttl_seconds"],
            300,
        )

    # ---- 严格手动模式 ----

    def test_manual_mode_blocks_implicit_fetch_but_serves_cache(self) -> None:
        t1 = config_account("t1")
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=[zone("z1", "one.example.com")],
        ) as get_zones:
            response = self.client.get(
                "/api/v1/zones", params={"account": "t1"}
            )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(
                response.json()["detail"],
                "自动拉取已关闭，请先在域名管理页手动同步",
            )
            self.assertEqual(get_zones.call_count, 0)
            with self.assertRaises(StateConflictError):
                zones_service.get_zones(t1)
            self.assertEqual(get_zones.call_count, 0)
            sync = self.client.post(
                "/api/v1/zones/directory/sync", json={"stale_only": True}
            )
            self.assertEqual(sync.status_code, 200, sync.text)
            self.assertEqual(sync.json()["status"], "idle")
            self.assertEqual(sync.json()["sync_id"], "")
            self.assertEqual(get_zones.call_count, 0)

        # 手动同步可用并写入快照（runner 使用账号客户端读取，不经过隐式读取入口）。
        class ListClient:
            def set_log_listener(self, _listener: Any) -> None:
                pass

            def list_zones(self) -> list[dict[str, Any]]:
                return [zone("z1", "one.example.com")]

        with mock.patch(
            "webui.backend.zone_directory.runner.gateway."
            "create_directory_client",
            return_value=ListClient(),
        ):
            manual = self.client.post(
                "/api/v1/zones/directory/sync",
                json={"accounts": ["t1"]},
            )
            self.assertEqual(manual.status_code, 200, manual.text)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                snap = self.client.get(
                    "/api/v1/zones/directory/sync"
                ).json()
                if snap["status"] in TERMINAL:
                    break
                time.sleep(0.01)
            self.assertEqual(snap["status"], "done")

        # 缓存存在后单账号读取直接返回，过期也不回源。
        old = now_iso(-7200)
        self.seed_snapshot(
            "t1",
            [zone("z1", "one.example.com")],
            synced_at=old,
            last_attempt_at=old,
        )
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            side_effect=AssertionError("严格手动不应隐式回源"),
        ):
            rows = zones_service.get_zones(t1)
            self.assertEqual([item["name"] for item in rows], ["one.example.com"])
            response = self.client.get(
                "/api/v1/zones", params={"account": "t1"}
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                response.json()["items"][0]["name"], "one.example.com"
            )
            directory = self.client.get("/api/v1/zones/directory").json()
            self.assertTrue(directory["accounts"][0]["stale"])
            self.assertTrue(directory["accounts"][0]["needs_sync"])
            self.assertEqual(directory["items"][0]["name"], "one.example.com")
            stale_only = self.client.post(
                "/api/v1/zones/directory/sync", json={"stale_only": True}
            ).json()
            self.assertNotEqual(stale_only["status"], "running")
            self.assertEqual(stale_only["sync_id"], "zs-0001")

        # 写操作失效后无快照同样 409。
        zones_service.invalidate("t1")
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            side_effect=AssertionError("失效后不应隐式回源"),
        ):
            response = self.client.get(
                "/api/v1/zones", params={"account": "t1"}
            )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn("手动同步", response.json()["detail"])

    def test_manual_mode_fingerprint_mismatch_returns_conflict(self) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        changed = json.dumps(
            {
                "accounts": {
                    "t1": {"cf_api_token": "changed-token-9999999999"},
                    "t2": {"cf_api_token": "secret-token-2222222222"},
                }
            }
        )
        with open(self.cfg, "w", encoding="utf-8") as handle:
            handle.write(changed)
        deps.configure(self.cfg)
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            side_effect=AssertionError("指纹不匹配不应隐式回源"),
        ):
            response = self.client.get(
                "/api/v1/zones", params={"account": "t1"}
            )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn("手动同步", response.json()["detail"])
            # 旧快照已被丢弃，SQLite 行同步删除。
            self.assertEqual(db.load_zone_directory_rows(), [])
        # 目录视图对账后无快照。
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["accounts"][0]["zone_count"], 0)
        self.assertTrue(directory["accounts"][0]["needs_sync"])

    def test_enabled_auto_sync_restores_lazy_fetch_and_dynamic_ttl(self) -> None:
        t1 = config_account("t1")
        self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 5,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
            },
        )
        self.assertEqual(
            self.client.get("/api/v1/zones/directory").json()["ttl_seconds"],
            300,
        )
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=[zone("z1", "one.example.com")],
        ) as get_zones:
            rows = zones_service.get_zones(t1)
            self.assertEqual(len(rows), 1)
            self.assertEqual(get_zones.call_count, 1)
            base = self.client.get("/api/v1/zones/directory").json()
            self.assertFalse(base["accounts"][0]["stale"])
            time.sleep(0.01)
            # 新鲜命中不回源。
            zones_service.get_zones(t1)
            self.assertEqual(get_zones.call_count, 1)
        # 将间隔调大后快照仍新鲜；调小则过期并触发自动回源。
        old = now_iso(-600)
        self.seed_snapshot(
            "t1",
            [zone("z1", "one.example.com")],
            synced_at=old,
            last_attempt_at=old,
        )
        self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 30,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
            },
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["ttl_seconds"], 1800)
        self.assertFalse(directory["accounts"][0]["stale"])
        self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 5,
                "sync_account_workers": 8,
                "sync_request_interval": 0.5,
            },
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["ttl_seconds"], 300)
        self.assertTrue(directory["accounts"][0]["stale"])
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=[zone("z2", "two.example.com")],
        ) as get_zones:
            refreshed = zones_service.get_zones(t1)
            self.assertEqual(
                [item["name"] for item in refreshed], ["two.example.com"]
            )
            self.assertEqual(get_zones.call_count, 1)

    # ---- 刷新任务校验与基础契约 ----

    def test_refresh_task_validation_and_not_found(self) -> None:
        empty = self.client.post(
            "/api/v1/zones/directory/refresh-tasks", json={"items": []}
        )
        self.assertEqual(empty.status_code, 400, empty.text)
        self.assertEqual(empty.json()["detail"], "至少选择一个要刷新的域名")
        omitted = self.client.post(
            "/api/v1/zones/directory/refresh-tasks"
        )
        self.assertEqual(omitted.status_code, 400, omitted.text)
        self.assertEqual(
            omitted.json()["detail"], "至少选择一个要刷新的域名"
        )
        missing_field = self.client.post(
            "/api/v1/zones/directory/refresh-tasks",
            json={
                "items": [
                    {"account": "t1", "zone_id": "z1"},
                    {"account": "t1", "zone_id": "  "},
                ]
            },
        )
        self.assertEqual(missing_field.status_code, 400, missing_field.text)
        self.assertEqual(
            missing_field.json()["detail"], "第 2 项缺少账号或 Zone ID"
        )
        unknown = self.client.post(
            "/api/v1/zones/directory/refresh-tasks",
            json={"items": [{"account": "missing", "zone_id": "z1"}]},
        )
        self.assertEqual(unknown.status_code, 400, unknown.text)
        self.assertEqual(unknown.json()["detail"], "未知账号: ['missing']")
        duplicate = self.client.post(
            "/api/v1/zones/directory/refresh-tasks",
            json={
                "items": [
                    {"account": "t1", "zone_id": "z1"},
                    {"account": "t1", "zone_id": "z1"},
                ]
            },
        )
        self.assertEqual(duplicate.status_code, 400, duplicate.text)
        self.assertEqual(
            duplicate.json()["detail"], "存在重复的刷新目标: t1/z1"
        )
        too_many = self.client.post(
            "/api/v1/zones/directory/refresh-tasks",
            json={
                "items": [
                    {"account": "t1", "zone_id": f"z{i}"}
                    for i in range(1001)
                ]
            },
        )
        self.assertEqual(too_many.status_code, 400, too_many.text)
        self.assertEqual(
            too_many.json()["detail"],
            "单次最多刷新 1000 个域名，请分批提交",
        )
        invalid = self.client.post(
            "/api/v1/zones/directory/refresh-tasks",
            json={"items": "t1"},
        )
        self.assertEqual(invalid.status_code, 422, invalid.text)
        self.assertIsInstance(invalid.json()["detail"], str)
        for method, path in (
            ("get", "/api/v1/zones/directory/refresh-tasks/zf-9999"),
            ("post", "/api/v1/zones/directory/refresh-tasks/zf-9999/cancel"),
            ("post", "/api/v1/zones/directory/refresh-tasks/zf-9999/retry"),
        ):
            response = getattr(self.client, method)(path)
            self.assertEqual(response.status_code, 404, response.text)
            self.assertEqual(
                response.json()["detail"],
                "刷新任务不存在或已失效: zf-9999",
            )

    # ---- 所选刷新成功、持久化与并发 ----

    def test_refresh_selected_updates_only_target_and_preserves_account_meta(
        self,
    ) -> None:
        old_synced = now_iso(-7200)
        old_attempt = now_iso(-7000)
        self.seed_snapshot(
            "t1",
            [
                zone("z1", "one.example.com", "active", ["old1.example.com"]),
                zone("z2", "two.example.com", "pending", ["keep.example.com"]),
            ],
            synced_at=old_synced,
            last_attempt_at=old_attempt,
            last_error="旧错误",
        )
        self.seed_snapshot(
            "t2",
            [zone("z3", "three.example.net", "active", ["ns3.example.net"])],
            synced_at=old_synced,
            last_attempt_at=old_synced,
        )
        before = self.client.get("/api/v1/zones/directory").json()
        t1_before = next(
            row for row in before["accounts"] if row["account"] == "t1"
        )
        before_items = {
            (item["account"], item["id"]): item for item in before["items"]
        }
        state = FakeRefreshState()
        state.zones = {
            ("t1", "z1"): zone(
                "z1",
                "one-renamed.example.com",
                "moved",
                ["new1.example.com", "new2.example.com"],
            ),
            ("t2", "z3"): zone(
                "z3",
                "three.example.net",
                "active",
                ["new3.example.net"],
            ),
        }
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t2", "zone_id": "z3"},
                    ]
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            initial = created.json()
            self.assertEqual(initial["task_id"], "zf-0001")
            self.assertEqual(initial["run_seq"], 1)
            self.assertEqual(
                initial["params"],
                {"workers": 4, "interval": 0.5, "max_retries": 5},
            )
            self.assertEqual(
                [item["zone_id"] for item in initial["items"]],
                ["z1", "z3"],
            )
            self.assertEqual(
                [item["zone"] for item in initial["items"]],
                ["one.example.com", "three.example.net"],
            )
            done = wait_refresh(self.client, "zf-0001")
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["done"], 2)
        self.assertEqual(done["failed"], 0)
        self.assertEqual(done["finished"], 2)
        self.assertEqual(done["in_flight"], [])
        self.assertEqual(done["revision"], before["revision"] + 2)
        self.assertTrue(done["started_at"])
        self.assertTrue(done["finished_at"])
        self.assertFalse(done["can_cancel"])
        self.assertFalse(done["can_retry"])
        self.assertEqual(
            [item["zone"] for item in done["items"]],
            ["one-renamed.example.com", "three.example.net"],
        )
        self.assertTrue(
            any(
                event["level"] == "success"
                and "刷新完成" in event["message"]
                for event in done["events"]
            )
        )
        # 每个账号只构造一个共享客户端。
        self.assertEqual(sorted(name for name, _ in state.clients), ["t1", "t2"])
        for _, kwargs in state.clients:
            self.assertEqual(kwargs["workers"], 4)
            self.assertEqual(kwargs["interval"], 0.5)
            self.assertEqual(kwargs["max_retries"], 5)
            self.assertIsNotNone(kwargs["stop_event"])

        directory = self.client.get("/api/v1/zones/directory").json()
        t1 = next(row for row in directory["accounts"] if row["account"] == "t1")
        self.assertEqual(t1["synced_at"], old_synced)
        self.assertEqual(t1["last_attempt_at"], old_attempt)
        self.assertEqual(t1["last_error"], "旧错误")
        self.assertEqual(t1["zone_count"], 2)
        self.assertTrue(t1["stale"])
        self.assertTrue(t1["needs_sync"])
        items = {
            (item["account"], item["id"]): item for item in directory["items"]
        }
        self.assertEqual(
            items[("t1", "z1")]["name"], "one-renamed.example.com"
        )
        self.assertEqual(items[("t1", "z1")]["status"], "moved")
        self.assertEqual(
            items[("t1", "z1")]["name_servers"],
            ["new1.example.com", "new2.example.com"],
        )
        self.assertEqual(items[("t1", "z2")]["name"], "two.example.com")
        self.assertEqual(
            items[("t1", "z2")]["name_servers"], ["keep.example.com"]
        )
        self.assertEqual(
            items[("t2", "z3")]["name_servers"], ["new3.example.net"]
        )
        self.assertNotEqual(items[("t1", "z1")]["synced_at"], old_synced)
        self.assertEqual(items[("t1", "z2")]["synced_at"], old_synced)
        self.assertNotEqual(
            items[("t2", "z3")]["synced_at"],
            before_items[("t2", "z3")]["synced_at"],
        )
        before_accounts = {
            row["account"]: row for row in before["accounts"]
        }
        for account_row in directory["accounts"]:
            self.assertEqual(
                account_row["synced_at"],
                before_accounts[account_row["account"]]["synced_at"],
            )
        # SQLite 写穿对应条目且保留账号级字段。
        rows = {row["account"]: row for row in db.load_zone_directory_rows()}
        self.assertEqual(rows["t1"]["synced_at"], old_synced)
        self.assertEqual(rows["t1"]["last_attempt_at"], old_attempt)
        self.assertEqual(rows["t1"]["last_error"], "旧错误")
        stored = json.loads(rows["t1"]["zones_json"])
        self.assertEqual(stored[0]["name"], "one-renamed.example.com")
        self.assertEqual(stored[1]["name"], "two.example.com")
        self.assertEqual(
            stored[0]["synced_at"], items[("t1", "z1")]["synced_at"]
        )
        self.assertEqual(stored[1]["synced_at"], old_synced)
        self.assertEqual(
            rows["t1"]["zone_count"], t1_before["zone_count"]
        )

    def test_refresh_concurrency_global_four_and_shared_account_clients(self) -> None:
        self.seed_snapshot(
            "t1",
            [
                zone("z1", "one.example.com"),
                zone("z2", "two.example.com"),
                zone("z3", "three.example.com"),
            ],
        )
        self.seed_snapshot(
            "t2",
            [
                zone("z4", "four.example.com"),
                zone("z5", "five.example.com"),
                zone("z6", "six.example.com"),
            ],
        )
        state = FakeRefreshState()
        for zone_id in ("z1", "z2", "z3"):
            state.zones[("t1", zone_id)] = zone(zone_id, f"{zone_id}.example.com")
        for zone_id in ("z4", "z5", "z6"):
            state.zones[("t2", zone_id)] = zone(zone_id, f"{zone_id}.example.com")

        def slow(_client: Any, zone_id: str, _attempt: int) -> dict[str, Any]:
            time.sleep(0.12)
            return zone(zone_id, f"{zone_id}.example.com", "active", ["ns.example.com"])

        for key in list(state.zones):
            state.hooks[key] = slow
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": zid}
                        for zid in ("z1", "z2", "z3")
                    ]
                    + [
                        {"account": "t2", "zone_id": zid}
                        for zid in ("z4", "z5", "z6")
                    ]
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            active = wait_refresh(
                self.client,
                created.json()["task_id"],
                lambda snap: len(snap["in_flight"]) >= 1,
            )
            assert_refresh_invariants(self, active)
            done = wait_refresh(self.client, created.json()["task_id"])
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["done"], 6)
        self.assertEqual(len(state.clients), 2)
        self.assertEqual(state.max_active, 4)
        self.assertEqual(len(state.calls), 6)
        self.assertEqual(
            [item["index"] for item in done["items"]], list(range(6))
        )

    def test_refresh_retry_log_mapping(self) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        state = FakeRefreshState()
        release = threading.Event()

        def retry_then_ok(
            client: FakeRefreshClient, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            client.emit_log(
                "[RETRY] GET /zones/z1 触发 Cloudflare 限流 429，0.2s 后重试 (1/5)"
            )
            release.wait(3)
            return zone("z1", "one.example.com", "moved", ["ns-new.example.com"])

        state.hooks[("t1", "z1")] = retry_then_ok
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={"items": [{"account": "t1", "zone_id": "z1"}]},
            )
            task_id = created.json()["task_id"]
            retrying = wait_refresh(
                self.client,
                task_id,
                lambda snap: snap["items"][0]["attempts"] >= 1,
            )
            assert_refresh_invariants(self, retrying)
            item = retrying["items"][0]
            self.assertEqual(item["status"], "refreshing")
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
            done = wait_refresh(self.client, task_id)
        self.assertEqual(done["status"], "done")
        item = done["items"][0]
        self.assertEqual(item["status"], "done")
        self.assertEqual(item["attempts"], 1)
        self.assertEqual(item["retry_kind"], "")
        self.assertEqual(item["retry_delay"], 0.0)
        self.assertEqual(item["retry_until"], "")
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["items"][0]["status"], "moved")
        self.assertEqual(
            directory["items"][0]["name_servers"], ["ns-new.example.com"]
        )

    # ---- 失败、重试与快照缺失 ----

    def test_refresh_missing_snapshot_or_item_is_non_retryable_without_fetch(
        self,
    ) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        state = FakeRefreshState()
        state.zones[("t1", "z9")] = zone("z9", "nine.example.com")
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "missing-item"},
                        {"account": "t2", "zone_id": "z9"},
                    ]
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            done = wait_refresh(self.client, created.json()["task_id"])
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "failed")
        self.assertEqual(done["failed"], 2)
        self.assertEqual(done["retryable_failed"], 0)
        self.assertFalse(done["can_retry"])
        by_zone = {item["zone_id"]: item for item in done["items"]}
        self.assertEqual(by_zone["missing-item"]["error_kind"], "manual")
        self.assertFalse(by_zone["missing-item"]["retryable"])
        self.assertIn("不在目录快照中", by_zone["missing-item"]["message"])
        self.assertEqual(by_zone["z9"]["error_kind"], "manual")
        self.assertIn("快照不存在", by_zone["z9"]["message"])
        # 快照缺失或条目不在快照中时不访问 Cloudflare。
        self.assertEqual(state.calls, [])

    def test_refresh_1001_migration_removes_stale_entry_across_accounts(
        self,
    ) -> None:
        old_synced_t1 = now_iso(-7200)
        old_attempt_t1 = now_iso(-7000)
        self.seed_snapshot(
            "t1",
            [
                zone(
                    "z-old",
                    "goodec.top",
                    "active",
                    ["old-ns.example.com"],
                ),
                zone(
                    "z-keep",
                    "keep.example.com",
                    "active",
                    ["keep-ns.example.com"],
                ),
            ],
            synced_at=old_synced_t1,
            last_attempt_at=old_attempt_t1,
            last_error="旧错误",
        )
        self.seed_snapshot(
            "t2",
            [
                zone(
                    "z-new",
                    "goodec.top",
                    "active",
                    ["old-ns.example.com"],
                )
            ],
        )

        def invalid_zone(
            _client: FakeRefreshClient, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            raise RuntimeError(
                "HTTP 400, API 请求失败: "
                "[{'code': 1001, 'message': 'Invalid zone identifier'}]"
            )

        state = FakeRefreshState()
        state.hooks[("t1", "z-old")] = invalid_zone
        state.zones[("t2", "z-new")] = zone(
            "z-new", "goodec.top", "active", ["new-ns.example.com"]
        )
        before = self.client.get("/api/v1/zones/directory").json()
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "z-old"},
                        {"account": "t2", "zone_id": "z-new"},
                    ]
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            done = wait_refresh(self.client, created.json()["task_id"])
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["done"], 1)
        self.assertEqual(done["removed"], 1)
        self.assertEqual(done["failed"], 0)
        self.assertEqual(done["retryable_failed"], 0)
        self.assertFalse(done["can_retry"])
        self.assertEqual(done["revision"], before["revision"] + 2)
        by_key = {
            (item["account"], item["zone_id"]): item
            for item in done["items"]
        }
        removed_item = by_key[("t1", "z-old")]
        self.assertEqual(removed_item["status"], "removed")
        self.assertEqual(removed_item["error_kind"], "")
        self.assertFalse(removed_item["retryable"])
        self.assertIn("已从目录移除", removed_item["message"])
        self.assertEqual(by_key[("t2", "z-new")]["status"], "done")
        self.assertTrue(
            any(
                event["zone_id"] == "z-old"
                and "已移除失效条目" in event["message"]
                for event in done["events"]
            )
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        goodec_rows = [
            item for item in directory["items"] if item["name"] == "goodec.top"
        ]
        self.assertEqual(len(goodec_rows), 1)
        self.assertEqual(goodec_rows[0]["account"], "t2")
        self.assertEqual(
            goodec_rows[0]["name_servers"], ["new-ns.example.com"]
        )
        self.assertFalse(
            any(
                item["account"] == "t1" and item["id"] == "z-old"
                for item in directory["items"]
            )
        )
        t1 = next(
            row for row in directory["accounts"] if row["account"] == "t1"
        )
        t2 = next(
            row for row in directory["accounts"] if row["account"] == "t2"
        )
        self.assertEqual(t1["zone_count"], 1)
        self.assertEqual(t1["synced_at"], old_synced_t1)
        self.assertEqual(t1["last_attempt_at"], old_attempt_t1)
        self.assertEqual(t1["last_error"], "旧错误")
        self.assertEqual(t2["zone_count"], 1)
        rows = {row["account"]: row for row in db.load_zone_directory_rows()}
        self.assertEqual(rows["t1"]["zone_count"], 1)
        self.assertEqual(rows["t1"]["synced_at"], old_synced_t1)
        self.assertEqual(rows["t1"]["last_attempt_at"], old_attempt_t1)
        self.assertEqual(rows["t1"]["last_error"], "旧错误")
        stored_t1 = json.loads(rows["t1"]["zones_json"])
        self.assertEqual([item["id"] for item in stored_t1], ["z-keep"])
        self.assertEqual(rows["t2"]["zone_count"], 1)
        stored_t2 = json.loads(rows["t2"]["zones_json"])
        self.assertEqual(
            stored_t2[0]["name_servers"], ["new-ns.example.com"]
        )

    def test_refresh_404_removes_stale_row_and_is_not_retryable(self) -> None:
        old_synced = now_iso(-3600)
        self.seed_snapshot(
            "t1",
            [
                zone("z1", "one.example.com", "active", ["old-ns.example.com"]),
                zone("z2", "two.example.com", "pending", ["keep.example.com"]),
            ],
            synced_at=old_synced,
            last_attempt_at=old_synced,
        )
        before = self.client.get("/api/v1/zones/directory").json()
        state = FakeRefreshState()

        def not_found(
            _client: FakeRefreshClient, zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            raise RuntimeError(
                f"HTTP 404, API 请求失败: zone {zone_id} not found"
            )

        state.hooks[("t1", "z1")] = not_found
        state.zones[("t1", "z2")] = zone(
            "z2", "two.example.com", "active", ["new2.example.com"]
        )
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z2"},
                    ]
                },
            )
            done = wait_refresh(self.client, created.json()["task_id"])
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["done"], 1)
        self.assertEqual(done["removed"], 1)
        self.assertEqual(done["failed"], 0)
        self.assertEqual(done["retryable_failed"], 0)
        self.assertFalse(done["can_retry"])
        self.assertEqual(done["revision"], before["revision"] + 2)
        by_zone = {item["zone_id"]: item for item in done["items"]}
        self.assertEqual(by_zone["z1"]["status"], "removed")
        self.assertEqual(by_zone["z1"]["error_kind"], "")
        self.assertFalse(by_zone["z1"]["retryable"])
        self.assertIn("已从目录移除", by_zone["z1"]["message"])
        self.assertEqual(by_zone["z2"]["status"], "done")
        directory = self.client.get("/api/v1/zones/directory").json()
        items = {item["id"]: item for item in directory["items"]}
        self.assertNotIn("z1", items)
        self.assertEqual(items["z2"]["name_servers"], ["new2.example.com"])
        account = directory["accounts"][0]
        self.assertEqual(account["zone_count"], 1)
        self.assertEqual(account["synced_at"], old_synced)
        rows = {row["account"]: row for row in db.load_zone_directory_rows()}
        self.assertEqual(rows["t1"]["zone_count"], 1)
        stored = json.loads(rows["t1"]["zones_json"])
        self.assertEqual([item["id"] for item in stored], ["z2"])

    def test_refresh_remove_sqlite_write_failure_warns_without_reverting(
        self,
    ) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        state = FakeRefreshState()

        def invalid_zone(
            _client: FakeRefreshClient, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            raise RuntimeError(
                "HTTP 400, API 请求失败: "
                "[{'code': 1001, 'message': 'Invalid zone identifier'}]"
            )

        state.hooks[("t1", "z1")] = invalid_zone
        with (
            mock.patch(
                "webui.backend.zone_directory.refresh_runner.gateway."
                "create_directory_client",
                side_effect=fake_refresh_factory(state),
            ),
            mock.patch(
                "webui.backend.zone_directory.store.db."
                "upsert_zone_directory_snapshot",
                side_effect=RuntimeError("disk full"),
            ),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={"items": [{"account": "t1", "zone_id": "z1"}]},
            )
            done = wait_refresh(self.client, created.json()["task_id"])
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["removed"], 1)
        self.assertTrue(
            any(
                event["level"] == "warning"
                and "快照未写入本地数据库" in event["message"]
                for event in done["events"]
            )
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["items"], [])
        # 重启后由于写库失败，SQLite 仍是旧快照。
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(restored["items"][0]["name"], "one.example.com")

    def test_zone_missing_error_classification(self) -> None:
        from webui.backend.zone_directory import gateway

        missing = [
            "HTTP 404, API 请求失败: zone z1 not found",
            "读取域名信息失败: HTTP 404: not found",
            "HTTP 400, API 请求失败: "
            "[{'code': 1001, 'message': 'Invalid zone identifier'}]",
            "读取域名信息失败: HTTP 400, API 请求失败: "
            "[{'code': 7003, 'message': 'Could not route to /zones/x'}]",
            "API 请求失败: invalid zone identifier",
        ]
        for message in missing:
            self.assertTrue(gateway.is_zone_missing_error(message), message)
        kept = [
            "",
            "HTTP 400, API 请求失败: permission denied",
            "HTTP 400, API 请求失败: "
            "[{'code': 10000, 'message': 'Authentication error'}]",
            "HTTP 403, API 请求失败: forbidden",
            "HTTP 429: rate limit exceeded",
            "HTTP 500: internal error",
            "网络请求失败: timeout",
            "读取域名信息失败: 返回结果为空",
        ]
        for message in kept:
            self.assertFalse(gateway.is_zone_missing_error(message), message)

    def test_refresh_partial_retry_only_retryable_failed_items(self) -> None:
        self.seed_snapshot(
            "t1",
            [
                zone("z1", "one.example.com"),
                zone("z2", "two.example.com"),
                zone("z3", "three.example.com"),
            ],
        )
        state = FakeRefreshState()
        state.zones = {
            ("t1", "z1"): zone("z1", "one-new.example.com"),
            ("t1", "z2"): zone("z2", "two-new.example.com"),
            ("t1", "z3"): zone("z3", "three-new.example.com"),
        }
        retry_gate = threading.Event()

        def rate_limited_then_ok(
            _client: FakeRefreshClient, _zone_id: str, attempt: int
        ) -> dict[str, Any]:
            if attempt == 1:
                raise RuntimeError("HTTP 429: rate limit exceeded")
            retry_gate.wait(3)
            return zone("z2", "two-new.example.com")

        def bad_request(
            _client: FakeRefreshClient, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            raise RuntimeError("HTTP 400, API 请求失败: permission denied")

        state.hooks[("t1", "z2")] = rate_limited_then_ok
        state.hooks[("t1", "z3")] = bad_request
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z2"},
                        {"account": "t1", "zone_id": "z3"},
                    ]
                },
            )
            task_id = created.json()["task_id"]
            partial = wait_refresh(self.client, task_id)
            assert_refresh_invariants(self, partial)
            self.assertEqual(partial["status"], "partial")
            self.assertEqual(partial["done"], 1)
            self.assertEqual(partial["failed"], 2)
            self.assertEqual(partial["retryable_failed"], 1)
            self.assertTrue(partial["can_retry"])
            by_zone = {
                item["zone_id"]: item for item in partial["items"]
            }
            self.assertEqual(by_zone["z1"]["zone"], "one-new.example.com")
            self.assertEqual(by_zone["z2"]["error_kind"], "rate_limit")
            self.assertTrue(by_zone["z2"]["retryable"])
            self.assertEqual(by_zone["z3"]["error_kind"], "manual")
            self.assertFalse(by_zone["z3"]["retryable"])
            revision_before = partial["revision"]
            done_before = by_zone["z1"]["finished_at"]
            # 重试只重置可重试失败项，沿用同一 task_id 并递增 run_seq。
            retried_response = self.client.post(
                f"/api/v1/zones/directory/refresh-tasks/{task_id}/retry"
            )
            self.assertEqual(retried_response.status_code, 200, retried_response.text)
            retried_snap = retried_response.json()
            self.assertEqual(retried_snap["task_id"], task_id)
            self.assertEqual(retried_snap["run_seq"], 2)
            self.assertIn(retried_snap["status"], {"pending", "running"})
            by_zone_retry = {
                item["zone_id"]: item for item in retried_snap["items"]
            }
            self.assertEqual(by_zone_retry["z1"]["status"], "done")
            self.assertEqual(by_zone_retry["z3"]["status"], "error")
            self.assertFalse(by_zone_retry["z3"]["retryable"])
            self.assertIn(
                by_zone_retry["z2"]["status"], {"pending", "refreshing"}
            )
            self.assertFalse(by_zone_retry["z2"]["retryable"])
            self.assertEqual(by_zone_retry["z2"]["error_kind"], "")
            self.assertEqual(by_zone_retry["z2"]["attempts"], 0)
            retry_gate.set()
            done = wait_refresh(self.client, task_id)
        assert_refresh_invariants(self, done)
        self.assertEqual(done["status"], "partial")
        self.assertEqual(done["done"], 2)
        self.assertEqual(done["failed"], 1)
        self.assertEqual(done["retryable_failed"], 0)
        self.assertFalse(done["can_retry"])
        self.assertEqual(done["run_seq"], 2)
        self.assertGreater(done["revision"], revision_before)
        by_zone_final = {item["zone_id"]: item for item in done["items"]}
        self.assertEqual(by_zone_final["z2"]["status"], "done")
        self.assertEqual(
            by_zone_final["z1"]["finished_at"], done_before
        )
        self.assertEqual(
            state.calls.count(("t1", "z2")), 2
        )
        self.assertEqual(state.calls.count(("t1", "z3")), 1)
        self.assertEqual(state.calls.count(("t1", "z1")), 1)
        directory = self.client.get("/api/v1/zones/directory").json()
        items = {item["id"]: item for item in directory["items"]}
        self.assertEqual(items["z1"]["name"], "one-new.example.com")
        self.assertEqual(items["z2"]["name"], "two-new.example.com")
        self.assertEqual(items["z3"]["name"], "three.example.com")
        # 没有可重试失败项时重试返回 409。
        conflict = self.client.post(
            f"/api/v1/zones/directory/refresh-tasks/{task_id}/retry"
        )
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()["detail"], "没有可重试的失败项")

    # ---- 取消、单活动任务、写库失败与重启 ----

    def test_refresh_cancel_keeps_completed_and_cancels_unfinished(self) -> None:
        self.seed_snapshot(
            "t1",
            [
                zone("z1", "one.example.com"),
                zone("z2", "two.example.com"),
            ],
        )
        state = FakeRefreshState()
        state.zones[("t1", "z1")] = zone("z1", "one-new.example.com")
        release = threading.Event()

        def block_until_release(
            client: FakeRefreshClient, _zone_id: str, _attempt: int
        ) -> dict[str, Any]:
            assert client.stop_event is not None
            client.stop_event.wait(3)
            release.wait(3)
            raise RuntimeError("任务中断或取消")

        state.hooks[("t1", "z2")] = block_until_release
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={
                    "items": [
                        {"account": "t1", "zone_id": "z1"},
                        {"account": "t1", "zone_id": "z2"},
                    ]
                },
            )
            task_id = created.json()["task_id"]
            active = wait_refresh(
                self.client,
                task_id,
                lambda snap: any(
                    item["zone_id"] == "z1" and item["status"] == "done"
                    for item in snap["items"]
                )
                and any(
                    item["zone_id"] == "z2" and item["status"] == "refreshing"
                    for item in snap["items"]
                ),
            )
            assert_refresh_invariants(self, active)
            self.assertEqual(active["status"], "running")
            self.assertEqual(active["in_flight"], ["t1/z2"])
            # 活动任务存在时创建新任务返回 409。
            conflict = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={"items": [{"account": "t1", "zone_id": "z1"}]},
            )
            self.assertEqual(conflict.status_code, 409, conflict.text)
            self.assertEqual(
                conflict.json()["detail"],
                "已有域名刷新任务进行中，请等待完成或取消",
            )
            retry_conflict = self.client.post(
                f"/api/v1/zones/directory/refresh-tasks/{task_id}/retry"
            )
            self.assertEqual(retry_conflict.status_code, 409, retry_conflict.text)
            cancel = self.client.post(
                f"/api/v1/zones/directory/refresh-tasks/{task_id}/cancel"
            )
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertEqual(cancel.json()["status"], "cancelling")
            self.assertFalse(cancel.json()["can_cancel"])
            again = self.client.post(
                f"/api/v1/zones/directory/refresh-tasks/{task_id}/cancel"
            )
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["status"], "cancelling")
            release.set()
            cancelled = wait_refresh(self.client, task_id)
        assert_refresh_invariants(self, cancelled)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["done"], 1)
        self.assertEqual(cancelled["cancelled"], 1)
        self.assertEqual(cancelled["failed"], 0)
        self.assertFalse(cancelled["can_cancel"])
        self.assertFalse(cancelled["can_retry"])
        by_zone = {item["zone_id"]: item for item in cancelled["items"]}
        self.assertEqual(by_zone["z1"]["status"], "done")
        self.assertEqual(by_zone["z2"]["status"], "cancelled")
        self.assertEqual(by_zone["z2"]["error_kind"], "")
        directory = self.client.get("/api/v1/zones/directory").json()
        items = {item["id"]: item for item in directory["items"]}
        self.assertEqual(items["z1"]["name"], "one-new.example.com")
        self.assertEqual(items["z2"]["name"], "two.example.com")
        # 终态取消返回 409。
        terminal_cancel = self.client.post(
            f"/api/v1/zones/directory/refresh-tasks/{task_id}/cancel"
        )
        self.assertEqual(terminal_cancel.status_code, 409, terminal_cancel.text)
        self.assertEqual(
            terminal_cancel.json()["detail"], "刷新任务已结束，不能取消"
        )

    def test_refresh_sqlite_write_failure_warns_without_reverting(self) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        old_synced = self.client.get("/api/v1/zones/directory").json()[
            "accounts"
        ][0]["synced_at"]
        state = FakeRefreshState()
        state.zones[("t1", "z1")] = zone(
            "z1", "one-new.example.com", "active", ["new.example.com"]
        )
        with (
            mock.patch(
                "webui.backend.zone_directory.refresh_runner.gateway."
                "create_directory_client",
                side_effect=fake_refresh_factory(state),
            ),
            mock.patch(
                "webui.backend.zone_directory.store.db."
                "upsert_zone_directory_snapshot",
                side_effect=RuntimeError("disk full"),
            ),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={"items": [{"account": "t1", "zone_id": "z1"}]},
            )
            done = wait_refresh(self.client, created.json()["task_id"])
        self.assertEqual(done["status"], "done")
        self.assertTrue(
            any(
                event["level"] == "warning"
                and "快照未写入本地数据库" in event["message"]
                for event in done["events"]
            )
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["items"][0]["name"], "one-new.example.com")
        self.assertEqual(directory["accounts"][0]["synced_at"], old_synced)
        # 重启后由于写库失败，SQLite 仍是旧快照。
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(restored["items"][0]["name"], "one.example.com")

    def test_refresh_task_404_after_restart_and_data_persists(self) -> None:
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])
        state = FakeRefreshState()
        state.zones[("t1", "z1")] = zone(
            "z1", "one-persisted.example.com", "active", ["ns.example.com"]
        )
        with mock.patch(
            "webui.backend.zone_directory.refresh_runner.gateway."
            "create_directory_client",
            side_effect=fake_refresh_factory(state),
        ):
            created = self.client.post(
                "/api/v1/zones/directory/refresh-tasks",
                json={"items": [{"account": "t1", "zone_id": "z1"}]},
            )
            task_id = created.json()["task_id"]
            done = wait_refresh(self.client, task_id)
        self.assertEqual(done["status"], "done")
        before_restart = self.client.get("/api/v1/zones/directory").json()
        refreshed_synced_at = before_restart["items"][0]["synced_at"]
        self.assertNotEqual(
            refreshed_synced_at, before_restart["accounts"][0]["synced_at"]
        )
        deps.reset_zone_directory_manager()
        missing = self.client.get(
            f"/api/v1/zones/directory/refresh-tasks/{task_id}"
        )
        self.assertEqual(missing.status_code, 404, missing.text)
        self.assertEqual(
            missing.json()["detail"],
            f"刷新任务不存在或已失效: {task_id}",
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(
            directory["items"][0]["name"], "one-persisted.example.com"
        )
        self.assertEqual(
            directory["items"][0]["synced_at"], refreshed_synced_at
        )
        self.assertEqual(
            directory["accounts"][0]["synced_at"],
            before_restart["accounts"][0]["synced_at"],
        )

    def test_refresh_manager_retains_recent_twenty_terminal_tasks(self) -> None:
        store = ZoneSnapshotStore()
        self.seed_snapshot("t1", [zone("z1", "one.example.com")])

        def instant_runner(task: Any, _accounts: Any, _store: Any, _pool: Any) -> None:
            task.start()
            for index in task.pending_indices():
                if task.begin_item(index):
                    task.mark_error(
                        index, "http 400", "manual", False
                    )
            task.finish()

        manager = ZoneRefreshManager(store=store, runner=instant_runner)
        try:
            ids: list[str] = []
            for _ in range(22):
                task = manager.start(
                    [config_account("t1")],
                    [("t1", "z1")],
                )
                ids.append(task.id)
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline and not task.is_terminal():
                    time.sleep(0.005)
                self.assertTrue(task.is_terminal())
            # 触发一次 prune 访问。
            self.assertIsNone(manager.get(ids[0]))
            self.assertIsNone(manager.get(ids[1]))
            self.assertIsNotNone(manager.get(ids[2]))
            self.assertIsNotNone(manager.get(ids[-1]))
        finally:
            manager.shutdown()

    # ---- 引擎适配层单 zone 读取原语 ----

    def test_engine_adapter_get_zone_unwraps_result(self) -> None:
        updater = mock.Mock()
        updater.get_zone.return_value = {
            "success": True,
            "result": {
                "id": "z1",
                "name": "example.com",
                "status": "active",
                "name_servers": ["ns1.example.com"],
            },
        }
        with mock.patch(
            "webui.backend.engine_adapter.build_updater", return_value=updater
        ) as build:
            result = engine_adapter.get_zone(
                config_account("t1"), "z1", workers=4, interval=0.5
            )
        build.assert_called_once()
        self.assertEqual(result["id"], "z1")
        self.assertEqual(result["name"], "example.com")
        updater.get_zone.assert_called_once_with("z1")
        failing = mock.Mock()
        failing.get_zone.side_effect = RuntimeError("HTTP 404: not found")
        with mock.patch(
            "webui.backend.engine_adapter.build_updater", return_value=failing
        ):
            with self.assertRaises(engine_adapter.EngineError) as raised:
                engine_adapter.get_zone(config_account("t1"), "z1")
        self.assertIn("404", str(raised.exception))

    def test_gateway_directory_client_get_zone_uses_adapter_unwrap(self) -> None:
        from webui.backend.zone_directory import gateway

        updater = mock.Mock()
        updater.get_zone.return_value = {
            "success": True,
            "result": {
                "id": "z1",
                "name": "example.com",
                "status": "active",
                "name_servers": [],
            },
        }
        client = gateway.DirectoryAccountClient(updater)
        zone_data = client.get_zone("z1")
        self.assertEqual(zone_data["id"], "z1")
        updater.get_zone.assert_called_once_with("z1")


if __name__ == "__main__":
    unittest.main()
