# -*- coding: utf-8 -*-
"""zone 列表契约测试（无外网依赖）。"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.services import zones as zones_service  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'


def make_client():
    tmp = tempfile.mkdtemp(prefix="cf_zones_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app(""))


class FakeUpdater:
    def __init__(self) -> None:
        self.triggered: list[str] = []
        self.deleted: list[str] = []

    def trigger_activation_check(self, zone_id: str) -> None:
        self.triggered.append(zone_id)

    def delete_zone(self, zone_id: str) -> dict[str, str]:
        self.deleted.append(zone_id)
        return {"success": True}


class FailingDeleteUpdater(FakeUpdater):
    def delete_zone(self, zone_id: str) -> dict[str, str]:
        raise RuntimeError("boom")


class ZonesApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.c = make_client()
        # 本套回归沿用历史自动拉取语义；间隔设为 5 分钟。
        deps.get_zone_directory_store().save_settings(
            auto_sync_enabled=True,
            auto_sync_interval_minutes=5,
            sync_account_workers=8,
            sync_request_interval=0.5,
        )

    def setUp(self) -> None:
        zones_service.invalidate()

    def tearDown(self) -> None:
        zones_service.invalidate()

    def test_zone_list_includes_nameservers(self) -> None:
        rows: list[dict[str, Any]] = [
            {
                "id": "z1",
                "name": "example.com",
                "status": "active",
                "name_servers": ["ns1.example.com", "ns2.example.com"],
            }
        ]
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=rows,
        ):
            r = self.c.get("/api/v1/zones", params={"account": "t1"})
        self.assertEqual(r.status_code, 200)
        item = r.json()["items"][0]
        self.assertEqual(item["name"], "example.com")
        self.assertEqual(
            item["name_servers"], ["ns1.example.com", "ns2.example.com"]
        )

    def test_activation_check_triggers_updater(self) -> None:
        fake = FakeUpdater()
        with (
            mock.patch(
                "webui.backend.services.zones.get_zones",
                return_value=[{"id": "z1", "name": "example.com"}],
            ),
            mock.patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=fake,
            ),
        ):
            r = self.c.post(
                "/api/v1/zones/activation-check",
                json={"account": "t1", "zone": "example.com"},
            )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(fake.triggered, ["z1"])

    def test_zone_delete_requires_account_and_zone(self) -> None:
        r = self.c.post(
            "/api/v1/zones/delete",
            json={"account": "t1", "zone": ""},
        )
        self.assertEqual(r.status_code, 400)
        r = self.c.post(
            "/api/v1/zones/delete",
            json={"account": "", "zone": "example.com"},
        )
        self.assertEqual(r.status_code, 400)

    def test_zone_delete_updates_cache_without_refetch(self) -> None:
        fake = FakeUpdater()
        rows = [
            {"id": "z1", "name": "example.com", "status": "moved"},
            {"id": "z2", "name": "example.net", "status": "active"},
        ]
        with (
            mock.patch(
                "webui.backend.services.zones.engine_adapter.get_zones",
                return_value=rows,
            ) as get_zones,
            mock.patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=fake,
            ),
            mock.patch("webui.backend.services.zones.db.audit") as audit,
        ):
            self.c.get("/api/v1/zones", params={"account": "t1"})
            self.c.get("/api/v1/zones", params={"account": "t1"})
            self.assertEqual(get_zones.call_count, 1)
            r = self.c.post(
                "/api/v1/zones/delete",
                json={"account": "t1", "zone": "example.com"},
            )
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(
                r.json(),
                {
                    "account": "t1",
                    "zone": "example.com",
                    "zone_id": "z1",
                    "deleted": True,
                },
            )
            self.assertEqual(fake.deleted, ["z1"])
            audit.assert_called_once()
            self.assertEqual(audit.call_args.args[0], "single_delete")
            r = self.c.get("/api/v1/zones", params={"account": "t1"})
            self.assertEqual(get_zones.call_count, 1)
            self.assertEqual(
                [item["name"] for item in r.json()["items"]],
                ["example.net"],
            )
            zones_service.invalidate("t1")
            self.c.get("/api/v1/zones", params={"account": "t1"})
            self.assertEqual(get_zones.call_count, 2)

    def test_concurrent_deletes_share_fetch_and_update_cache(self) -> None:
        fake = FakeUpdater()
        rows = [
            {"id": f"z{i}", "name": f"example{i}.com", "status": "active"}
            for i in range(1, 5)
        ]
        account = {"name": "t1", "auth_method": "token", "token": "x"}

        def slow_get_zones(_account: dict) -> list[dict]:
            time.sleep(0.05)
            return rows

        with (
            mock.patch(
                "webui.backend.services.zones.engine_adapter.get_zones",
                side_effect=slow_get_zones,
            ) as get_zones,
            mock.patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=fake,
            ),
            mock.patch("webui.backend.services.zones.db.audit") as audit,
        ):
            zones_service.invalidate()
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(
                    pool.map(
                        lambda i: zones_service.remove_zone(
                            account, f"example{i}.com"
                        ),
                        range(1, 5),
                    )
                )
            self.assertEqual(len(results), 4)
            self.assertEqual(get_zones.call_count, 1)
            self.assertEqual(sorted(fake.deleted), ["z1", "z2", "z3", "z4"])
            self.assertEqual(audit.call_count, 4)
            self.assertEqual(zones_service.get_zones(account), [])
            self.assertEqual(get_zones.call_count, 1)

    def test_zone_delete_reports_missing_and_upstream_failure(self) -> None:
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=[],
        ):
            r = self.c.post(
                "/api/v1/zones/delete",
                json={"account": "t1", "zone": "missing.example.com"},
            )
        self.assertEqual(r.status_code, 404)
        zones_service.invalidate()
        failing = FailingDeleteUpdater()
        with (
            mock.patch(
                "webui.backend.services.zones.engine_adapter.get_zones",
                return_value=[{"id": "z1", "name": "example.com"}],
            ),
            mock.patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=failing,
            ),
        ):
            r = self.c.post(
                "/api/v1/zones/delete",
                json={"account": "t1", "zone": "example.com"},
            )
        self.assertEqual(r.status_code, 502)
        self.assertIn("移除域名失败", r.json()["detail"])

    def test_zone_delete_zone_id_conflict_and_csv_zone_id(self) -> None:
        fake = FakeUpdater()
        rows = [
            {
                "id": "z1",
                "name": "example.com",
                "status": "active",
                "name_servers": ["ns1.example.com"],
            }
        ]
        with (
            mock.patch(
                "webui.backend.services.zones.engine_adapter.get_zones",
                return_value=rows,
            ),
            mock.patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=fake,
            ),
        ):
            conflict = self.c.post(
                "/api/v1/zones/delete",
                json={
                    "account": "t1",
                    "zone": "example.com",
                    "zone_id": "wrong-id",
                },
            )
            self.assertEqual(conflict.status_code, 409, conflict.text)
            self.assertEqual(
                conflict.json()["detail"], "域名信息已变化，请刷新列表后重试"
            )
            self.assertEqual(fake.deleted, [])
            ok = self.c.post(
                "/api/v1/zones/delete",
                json={
                    "account": "t1",
                    "zone": "example.com",
                    "zone_id": "z1",
                },
            )
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(fake.deleted, ["z1"])

        zones_service.invalidate("t1")
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.get_zones",
            return_value=rows,
        ):
            csv_response = self.c.get(
                "/api/v1/zones.csv", params={"account": "t1"}
            )
        self.assertEqual(csv_response.status_code, 200, csv_response.text)
        lines = csv_response.content.decode("utf-8-sig").splitlines()
        self.assertEqual(lines[0], "account,name,status,zone_id,nameservers")
        self.assertEqual(lines[1], "t1,example.com,active,z1,ns1.example.com")

    def test_sync_batch_route_removed(self) -> None:
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "t1", "domains": ["example.com"]},
        )
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
