# -*- coding: utf-8 -*-
"""跨账号域名目录与同步契约测试（无外网依赖）。"""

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
from webui.backend.services import records as records_service  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402
from webui.backend.zone_directory.contracts import (  # noqa: E402
    DirectorySyncSnapshot,
    ZoneDirectorySnapshot,
)
from webui.backend.zone_directory.store import account_fingerprint  # noqa: E402

CONFIG_JSON = json.dumps(
    {
        "accounts": {
            "t1": {"cf_api_token": "secret-token-1111111111"},
            "t2": {"cf_api_token": "secret-token-2222222222"},
        }
    }
)
TERMINAL = {"done", "partial", "failed", "cancelled"}


def make_client(config_text: str = CONFIG_JSON) -> tuple[Any, str]:
    tmp = tempfile.mkdtemp(prefix="cf_zone_directory_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(config_text)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app("")), cfg


def account(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "auth_method": "token",
        "token": f"secret-{name}",
        "email": None,
        "key": None,
    }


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


def zone(zone_id: str, name: str, status: str = "active", ns: Optional[list[str]] = None) -> dict[str, Any]:
    return {
        "id": zone_id,
        "name": name,
        "status": status,
        "name_servers": ns if ns is not None else ["ns1.example.com", "ns2.example.com"],
    }


def assert_sync_invariants(test: unittest.TestCase, snap: dict[str, Any]) -> None:
    DirectorySyncSnapshot.model_validate(snap)
    accounts = snap["accounts"]
    test.assertEqual(snap["accounts_total"], len(accounts))
    test.assertEqual(
        snap["accounts_finished"],
        snap["accounts_done"] + snap["accounts_failed"] + snap["accounts_cancelled"],
    )
    in_flight = [row["account"] for row in accounts if row["status"] == "syncing"]
    test.assertEqual(snap["in_flight"], in_flight)
    test.assertLessEqual(len(in_flight), snap["params"]["account_workers"])
    pending = sum(1 for row in accounts if row["status"] == "pending")
    test.assertEqual(
        snap["accounts_done"]
        + snap["accounts_failed"]
        + snap["accounts_cancelled"]
        + len(in_flight)
        + pending,
        snap["accounts_total"],
    )
    test.assertEqual(
        snap["zones_total"],
        sum(row["zones_total"] for row in accounts if row["status"] == "done"),
    )
    test.assertEqual(
        snap["retryable_failed"],
        sum(
            1
            for row in accounts
            if row["status"] == "error" and row["retryable"]
        ),
    )
    test.assertEqual(
        snap["can_cancel"], snap["status"] in {"pending", "running"}
    )
    test.assertEqual(
        snap["can_retry"],
        snap["status"] in TERMINAL and snap["accounts_failed"] > 0,
    )


class _SignalingLock:
    """测试辅助：在同步任务真正排队取锁时发出信号，避免释放时机竞态。"""

    def __init__(self, inner: Any, waiting: threading.Event) -> None:
        self._inner = inner
        self._waiting = waiting
        self._signaled = False

    def __enter__(self) -> Any:
        if not self._signaled:
            self._signaled = True
            self._waiting.set()
        return self._inner.__enter__()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        return self._inner.__exit__(exc_type, exc, tb)


def wait_sync(
    client: Any,
    predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: Optional[dict[str, Any]] = None
    while time.monotonic() < deadline:
        response = client.get("/api/v1/zones/directory/sync")
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        if predicate is None:
            if last["status"] in TERMINAL:
                return last
        elif predicate(last):
            return last
        time.sleep(0.01)
    raise AssertionError(f"同步未在 {timeout}s 内达到期望状态: {last}")


class FakeDirectoryState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.zones: dict[str, list[dict[str, Any]]] = {}
        self.hooks: dict[str, Callable[["FakeDirectoryClient", int], list[dict[str, Any]]]] = {}
        self.delay = 0.0
        self.active = 0
        self.max_active = 0
        self.started: list[str] = []
        self.finished: list[str] = []
        self.calls: dict[str, int] = {}
        self.list_calls = 0
        self.clients: list["FakeDirectoryClient"] = []


class FakeDirectoryClient:
    def __init__(
        self,
        name: str,
        state: FakeDirectoryState,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        self.name = name
        self.state = state
        self.stop_event = stop_event
        self.listener: Optional[Callable[[str], None]] = None

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        self.listener = listener

    def log(self, text: str) -> None:
        if self.listener is not None:
            self.listener(text)

    def list_zones(self) -> list[dict[str, Any]]:
        with self.state.lock:
            self.state.list_calls += 1
            attempt = self.state.calls.get(self.name, 0) + 1
            self.state.calls[self.name] = attempt
            self.state.active += 1
            self.state.max_active = max(self.state.max_active, self.state.active)
            self.state.started.append(self.name)
        try:
            if self.state.delay:
                time.sleep(self.state.delay)
            hook = self.state.hooks.get(self.name)
            if hook is not None:
                return hook(self, attempt)
            with self.state.lock:
                return [dict(item) for item in self.state.zones.get(self.name, [])]
        finally:
            with self.state.lock:
                self.state.active -= 1
                self.state.finished.append(self.name)


def fake_factory(state: FakeDirectoryState, captured: Optional[list[dict[str, Any]]] = None):
    def factory(account_data: dict[str, Any], **kwargs: Any) -> FakeDirectoryClient:
        name = str(account_data.get("name") or account_data.get("email") or "unknown")
        if captured is not None:
            captured.append({"account": name, "kwargs": dict(kwargs)})
        client = FakeDirectoryClient(name, state, stop_event=kwargs.get("stop_event"))
        state.clients.append(client)
        return client

    return factory


class ZoneDirectoryApiTest(unittest.TestCase):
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
        # 本套回归用例沿用历史自动拉取语义；间隔设为 5 分钟保持 TTL=300 秒断言。
        deps.get_zone_directory_store().save_settings(
            auto_sync_enabled=True,
            auto_sync_interval_minutes=5,
            sync_account_workers=8,
            sync_request_interval=0.5,
        )

    def tearDown(self) -> None:
        deps.reset_zone_directory_manager()
        deps.set_proxy_pool(None)

    # ---- 目录读取与 idle ----

    def test_initial_directory_and_idle_snapshot(self) -> None:
        response = self.client.get("/api/v1/zones/directory")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        ZoneDirectorySnapshot.model_validate(body)
        self.assertEqual(body["ttl_seconds"], 300)
        self.assertFalse(body["syncing"])
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["items"], [])
        self.assertEqual([row["account"] for row in body["accounts"]], ["t1", "t2"])
        for row in body["accounts"]:
            self.assertEqual(row["zone_count"], 0)
            self.assertTrue(row["stale"])
            self.assertTrue(row["needs_sync"])
            self.assertFalse(row["syncing"])
            self.assertEqual(row["synced_at"], "")
            self.assertEqual(row["last_attempt_at"], "")
            self.assertEqual(row["last_error"], "")

        sync = self.client.get("/api/v1/zones/directory/sync").json()
        assert_sync_invariants(self, sync)
        self.assertEqual(sync["status"], "idle")
        self.assertEqual(sync["sync_id"], "")
        self.assertEqual(sync["params"], {"account_workers": 8, "interval": 0.5, "max_retries": 5})
        self.assertEqual(sync["accounts"], [])
        self.assertEqual(sync["events"], [])
        self.assertEqual(sync["revision"], body["revision"])
        self.assertFalse(sync["can_cancel"])
        self.assertFalse(sync["can_retry"])

    def test_directory_account_failure_and_empty_accounts(self) -> None:
        with mock.patch(
            "webui.backend.deps.get_accounts",
            side_effect=engine_adapter.EngineError("配置读取失败"),
        ):
            for path in (
                "/api/v1/zones/directory",
                "/api/v1/zones/directory.csv",
            ):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertIn("配置读取失败", response.json()["detail"])
            response = self.client.post("/api/v1/zones/directory/sync")
            self.assertEqual(response.status_code, 502, response.text)
        with mock.patch("webui.backend.deps.get_accounts", return_value=[]):
            response = self.client.get("/api/v1/zones/directory")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["accounts"], [])
            self.assertEqual(response.json()["total"], 0)
            response = self.client.post("/api/v1/zones/directory/sync")
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(response.json()["detail"], "当前没有可用账号")
            response = self.client.get("/api/v1/zones/directory.csv")
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(
                response.json()["detail"], "暂无可导出的域名快照，请先同步账号"
            )

    # ---- 同步生命周期、排序与计数 ----

    def test_manual_sync_success_directory_sorting_counts_and_persistence(self) -> None:
        state = FakeDirectoryState()
        state.zones = {
            "t1": [
                zone("z2", "b.example.com", "pending", ["ns2.example.com", ""]),
                zone("z1", "A.example.com", "active", ["ns1.example.com"]),
                {"id": "", "name": "ignored.example.com", "status": "active"},
            ],
            "t2": [zone("z3", "c.example.com", "moved", [])],
        }
        captured: list[dict[str, Any]] = []
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state, captured),
        ):
            response = self.client.post("/api/v1/zones/directory/sync")
            self.assertEqual(response.status_code, 200, response.text)
            snap = wait_sync(self.client)
        assert_sync_invariants(self, snap)
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["sync_id"], "zs-0001")
        self.assertFalse(snap["stale_only"])
        self.assertEqual(snap["accounts_total"], 2)
        self.assertEqual(snap["accounts_done"], 2)
        self.assertEqual(snap["zones_total"], 3)
        self.assertEqual([row["account"] for row in snap["accounts"]], ["t1", "t2"])
        self.assertTrue(all(row["status"] == "done" for row in snap["accounts"]))
        self.assertTrue(all(row["zones_total"] > 0 for row in snap["accounts"]))
        self.assertFalse(snap["can_cancel"])
        self.assertFalse(snap["can_retry"])
        self.assertTrue(any("同步任务已创建" in e["message"] for e in snap["events"]))
        self.assertTrue(any("同步完成" in e["message"] for e in snap["events"]))
        self.assertEqual(len(captured), 2)
        for row in captured:
            self.assertEqual(row["kwargs"]["workers"], 1)
            self.assertEqual(row["kwargs"]["interval"], 0.5)
            self.assertEqual(row["kwargs"]["max_retries"], 5)
            self.assertEqual(row["kwargs"]["page_workers"], 4)
            self.assertIsNotNone(row["kwargs"]["stop_event"])

        directory = self.client.get("/api/v1/zones/directory").json()
        ZoneDirectorySnapshot.model_validate(directory)
        self.assertFalse(directory["syncing"])
        self.assertEqual(directory["total"], 3)
        self.assertEqual(
            [(item["account"], item["name"]) for item in directory["items"]],
            [("t1", "A.example.com"), ("t1", "b.example.com"), ("t2", "c.example.com")],
        )
        self.assertEqual(
            directory["items"][0]["name_servers"], ["ns1.example.com"]
        )
        self.assertEqual(
            directory["items"][1]["name_servers"], ["ns2.example.com"]
        )
        self.assertEqual(directory["items"][2]["name_servers"], [])
        t1 = directory["accounts"][0]
        self.assertEqual(t1["zone_count"], 2)
        self.assertEqual(t1["active_count"], 1)
        self.assertEqual(t1["pending_count"], 1)
        self.assertEqual(t1["moved_count"], 0)
        self.assertFalse(t1["stale"])
        self.assertFalse(t1["needs_sync"])
        self.assertTrue(t1["synced_at"])
        self.assertEqual(t1["last_attempt_at"], t1["synced_at"])
        self.assertEqual(t1["last_error"], "")
        t2 = directory["accounts"][1]
        self.assertEqual(t2["zone_count"], 1)
        self.assertEqual(t2["moved_count"], 1)
        self.assertGreater(directory["revision"], 0)
        self.assertEqual(
            [item["synced_at"] for item in directory["items"]],
            [t1["synced_at"], t1["synced_at"], t2["synced_at"]],
        )

        rows = db.load_zone_directory_rows()
        self.assertEqual({row["account"] for row in rows}, {"t1", "t2"})
        for row in rows:
            self.assertNotIn("secret-token", str(row["config_fingerprint"]))
            self.assertNotIn("secret-token", str(row["zones_json"]))
            self.assertEqual(row["zone_count"], len(json.loads(row["zones_json"])))

        # 模拟服务重启：目录从 SQLite 恢复，同步快照回到 idle。
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(restored["total"], 3)
        self.assertEqual(
            [item["name"] for item in restored["items"]],
            ["A.example.com", "b.example.com", "c.example.com"],
        )
        restored_accounts = {
            row["account"]: row for row in restored["accounts"]
        }
        self.assertEqual(
            [item["synced_at"] for item in restored["items"]],
            [
                restored_accounts["t1"]["synced_at"],
                restored_accounts["t1"]["synced_at"],
                restored_accounts["t2"]["synced_at"],
            ],
        )
        idle = self.client.get("/api/v1/zones/directory/sync").json()
        self.assertEqual(idle["status"], "idle")
        self.assertEqual(idle["revision"], restored["revision"])

    def test_legacy_snapshot_item_synced_at_falls_back_to_account_time(self) -> None:
        old = (
            datetime.now(timezone.utc) - timedelta(hours=2)
        ).isoformat(timespec="milliseconds")
        db.upsert_zone_directory_snapshot(
            {
                "account": "t1",
                "config_fingerprint": account_fingerprint(config_account("t1")),
                "zones_json": json.dumps(
                    [
                        {
                            "id": "z1",
                            "name": "legacy.example.com",
                            "status": "active",
                            "name_servers": ["ns1.example.com"],
                        }
                    ],
                    ensure_ascii=False,
                ),
                "zone_count": 1,
                "synced_at": old,
                "last_attempt_at": old,
                "last_error": "",
            }
        )
        deps.reset_zone_directory_manager()
        directory = self.client.get("/api/v1/zones/directory").json()
        item = next(row for row in directory["items"] if row["id"] == "z1")
        self.assertEqual(item["synced_at"], old)
        self.assertEqual(item["name"], "legacy.example.com")

    def test_stale_only_skips_fresh_and_manual_force_refreshes(self) -> None:
        state = FakeDirectoryState()
        state.zones = {"t1": [zone("z1", "one.example.com")], "t2": [zone("z2", "two.example.com")]}
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"stale_only": True})
            first = wait_sync(self.client)
            self.assertEqual(first["status"], "done")
            self.assertTrue(first["stale_only"])
            self.assertEqual(first["sync_id"], "zs-0001")
            self.assertEqual(state.list_calls, 2)

            # 全部新鲜：stale_only 不创建新运行、不发起请求。
            response = self.client.post(
                "/api/v1/zones/directory/sync", json={"stale_only": True}
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["sync_id"], "zs-0001")
            self.assertEqual(response.json()["status"], "done")
            self.assertEqual(state.list_calls, 2)

            # 手动强制刷新创建新运行。
            self.client.post("/api/v1/zones/directory/sync")
            second = wait_sync(self.client)
            self.assertEqual(second["status"], "done")
            self.assertEqual(second["sync_id"], "zs-0002")
            self.assertFalse(second["stale_only"])
            self.assertEqual(state.list_calls, 4)

            # 只让 t1 过期：stale_only 只同步 t1。
            manager = deps.get_zone_directory_manager()
            old = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
            manager.store.commit_snapshot(
                config_account("t1"),
                state.zones["t1"],
                synced_at=old,
                last_attempt_at=old,
            )
            before = state.calls.get("t1", 0)
            before_t2 = state.calls.get("t2", 0)
            self.client.post(
                "/api/v1/zones/directory/sync",
                json={"accounts": ["t1", "t2"], "stale_only": True},
            )
            third = wait_sync(self.client)
            self.assertEqual(third["status"], "done")
            self.assertEqual(third["sync_id"], "zs-0003")
            self.assertEqual(third["accounts_total"], 1)
            self.assertEqual([row["account"] for row in third["accounts"]], ["t1"])
            self.assertEqual(state.calls.get("t1", 0), before + 1)
            self.assertEqual(state.calls.get("t2", 0), before_t2)

    def test_sync_validation_unknown_accounts_and_422(self) -> None:
        response = self.client.post(
            "/api/v1/zones/directory/sync", json={"accounts": ["missing"]}
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "未知账号: ['missing']")
        response = self.client.post(
            "/api/v1/zones/directory/sync", json={"accounts": "t1"}
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIsInstance(response.json()["detail"], str)
        self.assertIn("请求参数格式错误：", response.json()["detail"])
        response = self.client.post(
            "/api/v1/zones/directory/sync/cancel"
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"], "当前没有可取消的同步任务")

    def test_active_run_is_single_flight_and_idempotent(self) -> None:
        state = FakeDirectoryState()
        release = threading.Event()

        def block_t1(client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            release.wait(3)
            return [zone("z1", "one.example.com")]

        state.hooks["t1"] = block_t1
        state.zones["t2"] = [zone("z2", "two.example.com")]
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            first = self.client.post("/api/v1/zones/directory/sync").json()
            self.assertEqual(first["status"], "running")
            self.assertEqual(first["accounts_total"], 2)
            self.assertEqual(first["sync_id"], "zs-0001")
            second = self.client.post(
                "/api/v1/zones/directory/sync", json={"accounts": ["t2"]}
            )
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(second.json()["sync_id"], "zs-0001")
            self.assertEqual(second.json()["accounts_total"], 2)
            release.set()
            done = wait_sync(self.client)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["accounts_done"], 2)

    def test_concurrency_limit_and_queue_order(self) -> None:
        deps.get_zone_directory_store().save_settings(
            auto_sync_enabled=True,
            auto_sync_interval_minutes=5,
            sync_account_workers=4,
            sync_request_interval=0.5,
        )
        names = [f"a{i}" for i in range(1, 7)]
        accounts = [account(name) for name in names]
        state = FakeDirectoryState()
        release = threading.Event()

        def block(_client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            release.wait(3)
            return [zone(f"z-{_client.name}", f"{_client.name}.example.com")]

        for name in names:
            state.hooks[name] = block
        with (
            mock.patch("webui.backend.deps.get_accounts", return_value=accounts),
            mock.patch(
                "webui.backend.zone_directory.runner.gateway.create_directory_client",
                side_effect=fake_factory(state),
            ),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with state.lock:
                    if state.active == 4:
                        break
                time.sleep(0.01)
            with state.lock:
                self.assertEqual(state.active, 4)
                self.assertEqual(set(state.started), set(names[:4]))
            active_snap = self.client.get("/api/v1/zones/directory/sync").json()
            assert_sync_invariants(self, active_snap)
            self.assertEqual(active_snap["status"], "running")
            self.assertEqual(len(active_snap["in_flight"]), 4)
            self.assertEqual(set(active_snap["in_flight"]), set(names[:4]))
            release.set()
            done = wait_sync(self.client)
        assert_sync_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["accounts_done"], 6)
        self.assertEqual([row["account"] for row in done["accounts"]], names)
        self.assertEqual(state.max_active, 4)
        self.assertEqual(set(state.started[4:]), set(names[4:]))

    def test_sync_speed_settings_apply_to_new_runs_and_freeze_active(self) -> None:
        saved = self.client.put(
            "/api/v1/settings/zone-directory",
            json={
                "auto_sync_enabled": True,
                "auto_sync_interval_minutes": 5,
                "sync_account_workers": 1,
                "sync_request_interval": 0.25,
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        idle = self.client.get("/api/v1/zones/directory/sync").json()
        self.assertEqual(idle["status"], "idle")
        self.assertEqual(
            idle["params"],
            {"account_workers": 1, "interval": 0.25, "max_retries": 5},
        )
        state = FakeDirectoryState()
        gate = threading.Event()

        def block(client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            gate.wait(3)
            return [zone(f"z-{client.name}", f"{client.name}.example.com")]

        state.hooks["t1"] = block
        state.hooks["t2"] = block
        captured: list[dict[str, Any]] = []
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state, captured),
        ):
            started = self.client.post("/api/v1/zones/directory/sync").json()
            self.assertEqual(
                started["params"],
                {"account_workers": 1, "interval": 0.25, "max_retries": 5},
            )
            wait_sync(
                self.client,
                predicate=lambda snap: snap["status"] == "running"
                and "t1" in snap["in_flight"],
            )
            changed = self.client.put(
                "/api/v1/settings/zone-directory",
                json={
                    "auto_sync_enabled": True,
                    "auto_sync_interval_minutes": 5,
                    "sync_account_workers": 3,
                    "sync_request_interval": 0.4,
                },
            )
            self.assertEqual(changed.status_code, 200, changed.text)
            active_snap = self.client.get(
                "/api/v1/zones/directory/sync"
            ).json()
            self.assertEqual(
                active_snap["params"],
                {"account_workers": 1, "interval": 0.25, "max_retries": 5},
            )
            gate.set()
            done = wait_sync(self.client)
        self.assertEqual(done["status"], "done")
        self.assertEqual(state.max_active, 1)
        self.assertEqual(done["params"]["account_workers"], 1)
        self.assertEqual(done["params"]["interval"], 0.25)
        self.assertEqual(len(captured), 2)
        for row in captured:
            self.assertEqual(row["kwargs"]["workers"], 1)
            self.assertEqual(row["kwargs"]["interval"], 0.25)
            self.assertEqual(row["kwargs"]["page_workers"], 4)

        # 新设置只作用于之后新建的运行。
        state.max_active = 0
        state.active = 0
        captured.clear()
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state, captured),
        ):
            started2 = self.client.post("/api/v1/zones/directory/sync").json()
            self.assertEqual(
                started2["params"],
                {"account_workers": 3, "interval": 0.4, "max_retries": 5},
            )
            done2 = wait_sync(self.client)
        self.assertEqual(done2["status"], "done")
        self.assertEqual(done2["params"]["account_workers"], 3)
        self.assertEqual(done2["params"]["interval"], 0.4)
        self.assertEqual(len(captured), 2)
        for row in captured:
            self.assertEqual(row["kwargs"]["workers"], 1)
            self.assertEqual(row["kwargs"]["interval"], 0.4)
            self.assertEqual(row["kwargs"]["page_workers"], 4)
        self.assertLessEqual(state.max_active, 3)

    # ---- 重试、失败与重试失败账号 ----

    def test_retry_log_mapping_and_partial_failure_retry(self) -> None:
        state = FakeDirectoryState()
        release = threading.Event()

        def retry_then_ok(client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            client.log("[RETRY] GET /zones 触发 Cloudflare 限流 429，0.1s 后重试 (1/5)")
            release.wait(3)
            return [zone("z1", "one.example.com")]

        state.hooks["t1"] = retry_then_ok
        state.hooks["t2"] = lambda _client, _attempt: (_ for _ in ()).throw(
            RuntimeError("HTTP 400, API 请求失败: permission denied")
        )
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            retrying = wait_sync(
                self.client,
                lambda snap: any(
                    row["account"] == "t1" and row["attempts"] == 1
                    for row in snap["accounts"]
                ),
            )
            assert_sync_invariants(self, retrying)
            t1 = next(row for row in retrying["accounts"] if row["account"] == "t1")
            self.assertEqual(t1["status"], "syncing")
            self.assertEqual(t1["retry_kind"], "rate_limit")
            self.assertEqual(t1["retry_delay"], 0.1)
            self.assertTrue(t1["retry_until"])
            self.assertIn("t1", retrying["in_flight"])
            self.assertTrue(
                any(
                    event["level"] == "warning"
                    and event["account"] == "t1"
                    and "重试" in event["message"]
                    for event in retrying["events"]
                )
            )
            release.set()
            partial = wait_sync(self.client)
        assert_sync_invariants(self, partial)
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["accounts_done"], 1)
        self.assertEqual(partial["accounts_failed"], 1)
        self.assertEqual(partial["retryable_failed"], 0)
        self.assertTrue(partial["can_retry"])
        t1 = next(row for row in partial["accounts"] if row["account"] == "t1")
        self.assertEqual(t1["status"], "done")
        self.assertEqual(t1["attempts"], 1)
        self.assertEqual(t1["retry_delay"], 0.0)
        self.assertEqual(t1["retry_until"], "")
        self.assertEqual(t1["retry_kind"], "")
        t2 = next(row for row in partial["accounts"] if row["account"] == "t2")
        self.assertEqual(t2["status"], "error")
        self.assertEqual(t2["error_kind"], "manual")
        self.assertFalse(t2["retryable"])
        self.assertIn("permission denied", t2["error"])

        # 按失败账号列表重试，只同步 t2。
        state.hooks.pop("t2")
        state.zones["t2"] = [zone("z2", "two.example.com")]
        before_t1 = state.calls.get("t1", 0)
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post(
                "/api/v1/zones/directory/sync",
                json={"accounts": ["t2"], "stale_only": False},
            )
            retried = wait_sync(self.client)
        assert_sync_invariants(self, retried)
        self.assertEqual(retried["status"], "done")
        self.assertEqual(retried["sync_id"], "zs-0002")
        self.assertEqual(retried["accounts_total"], 1)
        self.assertEqual(retried["accounts"][0]["account"], "t2")
        self.assertEqual(state.calls.get("t1", 0), before_t1)
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["total"], 2)
        self.assertEqual(directory["accounts"][1]["last_error"], "")

    def test_all_failed_and_retryable_classification(self) -> None:
        state = FakeDirectoryState()
        state.hooks["t1"] = lambda _client, _attempt: (_ for _ in ()).throw(
            RuntimeError("HTTP 429: rate limit exceeded")
        )
        state.hooks["t2"] = lambda _client, _attempt: (_ for _ in ()).throw(
            RuntimeError("HTTP 503: service unavailable")
        )
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            failed = wait_sync(self.client)
        assert_sync_invariants(self, failed)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["accounts_failed"], 2)
        self.assertEqual(failed["retryable_failed"], 2)
        self.assertEqual(failed["error"], "所有账号读取失败")
        self.assertTrue(failed["can_retry"])
        self.assertEqual(
            {row["error_kind"] for row in failed["accounts"]},
            {"rate_limit", "server_error"},
        )
        self.assertTrue(all(row["retryable"] for row in failed["accounts"]))
        directory = self.client.get("/api/v1/zones/directory").json()
        for row in directory["accounts"]:
            self.assertEqual(row["zone_count"], 0)
            self.assertTrue(row["needs_sync"])
            self.assertTrue(row["last_attempt_at"])
            self.assertTrue(row["last_error"])

    def test_failure_preserves_old_snapshot_and_updates_error(self) -> None:
        state = FakeDirectoryState()
        state.zones["t1"] = [zone("z1", "one.example.com")]
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            first = wait_sync(self.client)
        self.assertEqual(first["status"], "done")
        before = self.client.get("/api/v1/zones/directory").json()["accounts"][0]
        old_synced = before["synced_at"]
        old_attempt = before["last_attempt_at"]
        time.sleep(0.01)
        state.hooks["t1"] = lambda _client, _attempt: (_ for _ in ()).throw(
            RuntimeError("HTTP 400: bad request")
        )
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            failed = wait_sync(self.client)
        self.assertEqual(failed["status"], "failed")
        directory = self.client.get("/api/v1/zones/directory").json()
        row = directory["accounts"][0]
        self.assertEqual(row["zone_count"], 1)
        self.assertEqual(row["synced_at"], old_synced)
        self.assertNotEqual(row["last_attempt_at"], old_attempt)
        self.assertIn("bad request", row["last_error"])
        self.assertFalse(row["stale"])
        self.assertFalse(row["needs_sync"])
        self.assertEqual(directory["items"][0]["name"], "one.example.com")

        # 旧快照过期后失败仍保留旧数据，但 needs_sync 为 true。
        manager = deps.get_zone_directory_manager()
        old = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
        manager.store.commit_snapshot(
            config_account("t1"),
            state.zones["t1"],
            synced_at=old,
            last_attempt_at=old,
        )
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            wait_sync(self.client)
        directory = self.client.get("/api/v1/zones/directory").json()
        row = directory["accounts"][0]
        self.assertEqual(row["zone_count"], 1)
        self.assertTrue(row["stale"])
        self.assertTrue(row["needs_sync"])
        self.assertIn("bad request", row["last_error"])

    # ---- 取消 ----

    def test_cancel_running_preserves_committed_and_cancels_unfinished(self) -> None:
        state = FakeDirectoryState()
        state.zones["t1"] = [zone("z1", "one.example.com")]

        def block_until_stop(client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            client.stop_event.wait(3)
            time.sleep(0.05)
            raise RuntimeError("任务中断或取消")

        state.hooks["t2"] = block_until_stop
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            active = wait_sync(
                self.client,
                lambda snap: any(
                    row["account"] == "t1" and row["status"] == "done"
                    for row in snap["accounts"]
                )
                and any(
                    row["account"] == "t2" and row["status"] == "syncing"
                    for row in snap["accounts"]
                ),
            )
            self.assertEqual(active["status"], "running")
            cancel = self.client.post("/api/v1/zones/directory/sync/cancel")
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertEqual(cancel.json()["status"], "cancelling")
            self.assertFalse(cancel.json()["can_cancel"])
            again = self.client.post("/api/v1/zones/directory/sync/cancel")
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["status"], "cancelling")
            cancelled = wait_sync(self.client)
        assert_sync_invariants(self, cancelled)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["accounts_done"], 1)
        self.assertEqual(cancelled["accounts_cancelled"], 1)
        self.assertEqual(cancelled["zones_total"], 1)
        self.assertFalse(cancelled["can_cancel"])
        self.assertFalse(cancelled["can_retry"])
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["accounts"][0]["zone_count"], 1)
        self.assertEqual(directory["accounts"][1]["zone_count"], 0)
        self.assertTrue(directory["accounts"][1]["needs_sync"])
        # 终态取消返回 409。
        response = self.client.post("/api/v1/zones/directory/sync/cancel")
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"], "当前没有可取消的同步任务")

    def test_cancel_pending_accounts_never_start(self) -> None:
        deps.get_zone_directory_store().save_settings(
            auto_sync_enabled=True,
            auto_sync_interval_minutes=5,
            sync_account_workers=4,
            sync_request_interval=0.5,
        )
        names = [f"a{i}" for i in range(1, 7)]
        accounts = [account(name) for name in names]
        state = FakeDirectoryState()

        def block_until_stop(client: FakeDirectoryClient, _attempt: int) -> list[dict[str, Any]]:
            client.stop_event.wait(3)
            raise RuntimeError("任务中断或取消")

        for name in names:
            state.hooks[name] = block_until_stop
        with (
            mock.patch("webui.backend.deps.get_accounts", return_value=accounts),
            mock.patch(
                "webui.backend.zone_directory.runner.gateway.create_directory_client",
                side_effect=fake_factory(state),
            ),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            active = wait_sync(
                self.client, lambda snap: len(snap["in_flight"]) == 4
            )
            assert_sync_invariants(self, active)
            self.assertEqual(active["status"], "running")
            self.client.post("/api/v1/zones/directory/sync/cancel")
            cancelled = wait_sync(self.client)
        assert_sync_invariants(self, cancelled)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["accounts_cancelled"], 6)
        self.assertEqual(cancelled["accounts_done"], 0)
        self.assertEqual(set(state.started), set(names[:4]))
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertTrue(all(row["needs_sync"] for row in directory["accounts"]))
        self.assertEqual(directory["total"], 0)

    # ---- 持久化、对账与写库失败 ----

    def test_sqlite_write_failure_keeps_memory_success_with_warning(self) -> None:
        state = FakeDirectoryState()
        state.zones["t1"] = [zone("z1", "one.example.com")]
        with (
            mock.patch(
                "webui.backend.zone_directory.runner.gateway.create_directory_client",
                side_effect=fake_factory(state),
            ),
            mock.patch(
                "webui.backend.zone_directory.store.db.upsert_zone_directory_snapshot",
                side_effect=RuntimeError("disk full"),
            ),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            done = wait_sync(self.client)
        assert_sync_invariants(self, done)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["accounts_done"], 1)
        self.assertEqual(done["zones_total"], 1)
        self.assertTrue(
            any(
                event["level"] == "warning"
                and "快照未写入本地数据库，服务重启后会丢失" in event["message"]
                for event in done["events"]
            )
        )
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["accounts"][0]["zone_count"], 1)
        self.assertEqual(directory["total"], 1)
        # 重启后内存快照丢失，数据库为空。
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(restored["total"], 0)
        self.assertTrue(restored["accounts"][0]["needs_sync"])

    def test_config_fingerprint_change_and_account_removal_reconcile(self) -> None:
        state = FakeDirectoryState()
        state.zones = {"t1": [zone("z1", "one.example.com")], "t2": [zone("z2", "two.example.com")]}
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            wait_sync(self.client)
        before = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(before["total"], 2)

        changed = json.dumps(
            {
                "accounts": {
                    "t1": {"cf_api_token": "changed-token-3333333333"},
                    "t2": {"cf_api_token": "secret-token-2222222222"},
                }
            }
        )
        with open(self.cfg, "w", encoding="utf-8") as handle:
            handle.write(changed)
        deps.configure(self.cfg)
        after = self.client.get("/api/v1/zones/directory").json()
        self.assertGreater(after["revision"], before["revision"])
        self.assertEqual(after["accounts"][0]["zone_count"], 0)
        self.assertEqual(after["accounts"][0]["synced_at"], "")
        self.assertTrue(after["accounts"][0]["needs_sync"])
        self.assertEqual(after["accounts"][1]["zone_count"], 1)
        self.assertEqual(after["total"], 1)
        self.assertEqual(
            [row["account"] for row in db.load_zone_directory_rows()], ["t2"]
        )

        only_t1 = json.dumps(
            {"accounts": {"t1": {"cf_api_token": "changed-token-3333333333"}}}
        )
        with open(self.cfg, "w", encoding="utf-8") as handle:
            handle.write(only_t1)
        deps.configure(self.cfg)
        removed = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual([row["account"] for row in removed["accounts"]], ["t1"])
        self.assertEqual(removed["total"], 0)
        self.assertEqual(db.load_zone_directory_rows(), [])

    # ---- 统一读取、单飞锁与失效 ----

    def test_single_account_get_zones_fresh_stale_failure_and_invalidate(self) -> None:
        t1 = config_account("t1")
        rows = [zone("z1", "one.example.com")]
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=rows,
        ) as get_zones:
            first = zones_service.get_zones(t1)
            second = zones_service.get_zones(t1)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertEqual(get_zones.call_count, 1)
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["accounts"][0]["zone_count"], 1)

        # 过期后回源并更新快照。
        manager = deps.get_zone_directory_manager()
        old = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
        manager.store.commit_snapshot(
            t1, rows, synced_at=old, last_attempt_at=old
        )
        new_rows = [zone("z2", "two.example.com")]
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=new_rows,
        ) as get_zones:
            refreshed = zones_service.get_zones(t1)
        self.assertEqual([item["name"] for item in refreshed], ["two.example.com"])
        self.assertEqual(get_zones.call_count, 1)
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["items"][0]["name"], "two.example.com")
        self.assertFalse(directory["accounts"][0]["stale"])

        # 过期回源失败保留旧快照并记录错误。
        manager.store.commit_snapshot(
            t1, new_rows, synced_at=old, last_attempt_at=old
        )
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            side_effect=engine_adapter.EngineError("读取域名列表失败: boom"),
        ):
            with self.assertRaises(engine_adapter.EngineError):
                zones_service.get_zones(t1)
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["items"][0]["name"], "two.example.com")
        self.assertIn("boom", directory["accounts"][0]["last_error"])
        self.assertTrue(directory["accounts"][0]["stale"])

        # 失效删除内存与 SQLite 行。
        zones_service.invalidate("t1")
        self.assertEqual(db.load_zone_directory_rows(), [])
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(directory["accounts"][0]["zone_count"], 0)
        self.assertTrue(directory["accounts"][0]["needs_sync"])

    def test_directory_sync_adopts_single_account_fresh_snapshot(self) -> None:
        t1 = config_account("t1")
        rows = [zone("z1", "one.example.com")]
        started = threading.Event()
        release = threading.Event()
        sync_waiting = threading.Event()

        def slow_get_zones(_account: dict[str, Any]) -> list[dict[str, Any]]:
            started.set()
            release.wait(10)
            return rows

        with (
            mock.patch(
                "webui.backend.services.zones.engine_adapter.get_zones",
                side_effect=slow_get_zones,
            ),
            mock.patch(
                "webui.backend.zone_directory.runner.gateway.create_directory_client",
                side_effect=AssertionError("同步不应重复回源"),
            ),
        ):
            worker = threading.Thread(target=zones_service.get_zones, args=(t1,))
            worker.start()
            self.assertTrue(started.wait(2))
            store = deps.get_zone_directory_store()
            account_name = str(t1.get("name") or t1.get("email") or "unknown")
            with store._lock:
                original_lock = store._fetch_locks[account_name]
                store._fetch_locks[account_name] = _SignalingLock(
                    original_lock, sync_waiting
                )
            try:
                self.client.post(
                    "/api/v1/zones/directory/sync", json={"accounts": ["t1"]}
                )
                self.assertTrue(sync_waiting.wait(5))
                release.set()
                worker.join(3)
                done = wait_sync(self.client)
            finally:
                with store._lock:
                    store._fetch_locks[account_name] = original_lock
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["accounts_done"], 1)
        self.assertEqual(done["zones_total"], 1)
        self.assertEqual(done["accounts"][0]["zones_total"], 1)

    def test_record_cache_invalidation_does_not_touch_directory(self) -> None:
        state = FakeDirectoryState()
        state.zones["t1"] = [zone("z1", "one.example.com")]
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            wait_sync(self.client)
        before = self.client.get("/api/v1/zones/directory").json()
        records_service.invalidate()
        after = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(after["total"], before["total"])
        self.assertEqual(after["revision"], before["revision"])

    # ---- 删除与 CSV ----

    def test_delete_zone_id_conflict_and_precise_snapshot_removal(self) -> None:
        state = FakeDirectoryState()
        state.zones["t1"] = [
            zone("z1", "one.example.com"),
            zone("z2", "two.example.com"),
        ]
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync", json={"accounts": ["t1"]})
            wait_sync(self.client)
        fake = mock.Mock()
        fake.delete_zone.return_value = {"success": True}
        with mock.patch(
            "webui.backend.engine_adapter.build_updater", return_value=fake
        ):
            conflict = self.client.post(
                "/api/v1/zones/delete",
                json={"account": "t1", "zone": "one.example.com", "zone_id": "wrong"},
            )
            self.assertEqual(conflict.status_code, 409, conflict.text)
            self.assertEqual(
                conflict.json()["detail"], "域名信息已变化，请刷新列表后重试"
            )
            self.assertEqual(fake.delete_zone.call_count, 0)
            ok = self.client.post(
                "/api/v1/zones/delete",
                json={"account": "t1", "zone": "one.example.com", "zone_id": "z1"},
            )
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(ok.json()["zone_id"], "z1")
            fake.delete_zone.assert_called_once_with("z1")
        directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual([item["name"] for item in directory["items"]], ["two.example.com"])
        self.assertEqual(directory["accounts"][0]["zone_count"], 1)
        deps.reset_zone_directory_manager()
        restored = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual([item["name"] for item in restored["items"]], ["two.example.com"])

    def test_directory_csv_headers_filter_and_single_account_csv_zone_id(self) -> None:
        state = FakeDirectoryState()
        state.zones = {
            "t1": [
                zone("z1", "one.example.com", "active", ["ns1.example.com", "ns2.example.com"]),
                zone("z2", "two.example.com", "pending", []),
            ],
            "t2": [zone("z3", "three.example.net", "moved", ["ns3.example.net"])],
        }
        with mock.patch(
            "webui.backend.zone_directory.runner.gateway.create_directory_client",
            side_effect=fake_factory(state),
        ):
            self.client.post("/api/v1/zones/directory/sync")
            wait_sync(self.client)
        response = self.client.get("/api/v1/zones/directory.csv")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn("zones_all_", response.headers["content-disposition"])
        self.assertRegex(
            response.headers["content-disposition"],
            r"zones_all_\d{8}-\d{6}\.csv",
        )
        self.assertEqual(response.headers["x-zone-directory-covered-count"], "2")
        self.assertEqual(response.headers["x-zone-directory-missing-count"], "0")
        self.assertEqual(response.headers["x-zone-directory-stale-count"], "0")
        self.assertTrue(response.headers["x-zone-directory-revision"].isdigit())
        text = response.content.decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(
            list(rows[0].keys()),
            ["account", "name", "status", "zone_id", "nameservers"],
        )
        self.assertEqual(
            [(row["account"], row["name"], row["zone_id"]) for row in rows],
            [
                ("t1", "one.example.com", "z1"),
                ("t1", "two.example.com", "z2"),
                ("t2", "three.example.net", "z3"),
            ],
        )
        self.assertEqual(rows[0]["nameservers"], "ns1.example.com;ns2.example.com")

        filtered = self.client.get(
            "/api/v1/zones/directory.csv",
            params={"filter": "TWO", "status": "pending"},
        )
        self.assertEqual(filtered.status_code, 200, filtered.text)
        filtered_rows = list(
            csv.DictReader(io.StringIO(filtered.content.decode("utf-8-sig")))
        )
        self.assertEqual([row["name"] for row in filtered_rows], ["two.example.com"])
        self.assertEqual(filtered.headers["x-zone-directory-covered-count"], "2")
        self.assertEqual(filtered.headers["x-zone-directory-missing-count"], "0")

        conditioned = self.client.get(
            "/api/v1/zones/directory.csv",
            params={
                "condition": [
                    "account:equals:t2",
                    "nameservers:contains:ns3",
                    "status:equals:moved",
                ]
            },
        )
        self.assertEqual(conditioned.status_code, 200, conditioned.text)
        conditioned_rows = list(
            csv.DictReader(io.StringIO(conditioned.content.decode("utf-8-sig")))
        )
        self.assertEqual(
            [row["name"] for row in conditioned_rows], ["three.example.net"]
        )
        bad_condition = self.client.get(
            "/api/v1/zones/directory.csv",
            params={"condition": "status:contains:active"},
        )
        self.assertEqual(bad_condition.status_code, 400)
        self.assertIsInstance(bad_condition.json()["detail"], str)
        single_conditioned = self.client.get(
            "/api/v1/zones.csv",
            params={
                "account": "t1",
                "condition": "status:equals:pending",
            },
        )
        self.assertEqual(single_conditioned.status_code, 200, single_conditioned.text)
        single_conditioned_rows = list(
            csv.DictReader(
                io.StringIO(single_conditioned.content.decode("utf-8-sig"))
            )
        )
        self.assertEqual(
            [row["zone_id"] for row in single_conditioned_rows], ["z2"]
        )

        # 单账号 CSV 的 zone_id 列值正确。
        single = self.client.get("/api/v1/zones.csv", params={"account": "t1"})
        self.assertEqual(single.status_code, 200, single.text)
        single_rows = list(
            csv.DictReader(io.StringIO(single.content.decode("utf-8-sig")))
        )
        self.assertEqual([row["zone_id"] for row in single_rows], ["z1", "z2"])

        # 部分覆盖：失效 t2 后 covered=1、missing=1。
        zones_service.invalidate("t2")
        partial = self.client.get("/api/v1/zones/directory.csv")
        self.assertEqual(partial.status_code, 200, partial.text)
        self.assertEqual(partial.headers["x-zone-directory-covered-count"], "1")
        self.assertEqual(partial.headers["x-zone-directory-missing-count"], "1")
        self.assertEqual(partial.headers["x-zone-directory-stale-count"], "0")

        # 过期覆盖：stale=1。
        manager = deps.get_zone_directory_manager()
        old = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
        manager.store.commit_snapshot(
            config_account("t1"),
            state.zones["t1"],
            synced_at=old,
            last_attempt_at=old,
        )
        stale = self.client.get("/api/v1/zones/directory.csv")
        self.assertEqual(stale.status_code, 200, stale.text)
        self.assertEqual(stale.headers["x-zone-directory-covered-count"], "1")
        self.assertEqual(stale.headers["x-zone-directory-missing-count"], "1")
        self.assertEqual(stale.headers["x-zone-directory-stale-count"], "1")

        # 无任何快照返回 409。
        zones_service.invalidate()
        empty = self.client.get("/api/v1/zones/directory.csv")
        self.assertEqual(empty.status_code, 409, empty.text)
        self.assertEqual(
            empty.json()["detail"], "暂无可导出的域名快照，请先同步账号"
        )


if __name__ == "__main__":
    unittest.main()
