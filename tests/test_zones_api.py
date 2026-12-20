# -*- coding: utf-8 -*-
"""zone 列表契约测试（无外网依赖）。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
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

    def trigger_activation_check(self, zone_id: str) -> None:
        self.triggered.append(zone_id)


class ZonesApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.c = make_client()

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

    def test_sync_batch_route_removed(self) -> None:
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "t1", "domains": ["example.com"]},
        )
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
