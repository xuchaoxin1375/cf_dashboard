# -*- coding: utf-8 -*-
"""账号级批量建 zone 的契约测试（无外网依赖）。"""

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
    def __init__(
        self,
        zones: list[dict[str, Any]] | None = None,
        fail_create: set[str] | None = None,
        list_error: Exception | None = None,
    ) -> None:
        self.zones = list(zones or [])
        self.fail_create = set(fail_create or [])
        self.list_error = list_error
        self.created: list[str] = []

    def get_all_zones(self) -> list[dict[str, Any]]:
        if self.list_error is not None:
            raise self.list_error
        return list(self.zones)

    def create_zone(self, domain: str) -> dict[str, Any]:
        if domain in self.fail_create:
            raise RuntimeError("cloudflare mock failure")
        self.created.append(domain)
        zone = {
            "id": f"z-{domain}",
            "name": domain,
            "status": "pending",
            "name_servers": [f"ns1.{domain}", f"ns2.{domain}"],
        }
        self.zones.append(zone)
        return {"result": zone}


class ZonesApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.c = make_client()

    def setUp(self) -> None:
        zones_service.invalidate()

    def tearDown(self) -> None:
        zones_service.invalidate()

    def test_zone_list_includes_nameservers(self) -> None:
        rows = [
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

    def test_batch_create_skips_existing_and_reports_nameservers(self) -> None:
        fake = FakeUpdater(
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
            "webui.backend.services.zones.engine_adapter.build_updater",
            return_value=fake,
        ):
            r = self.c.post(
                "/api/v1/zones/batch",
                json={
                    "account": "t1",
                    "domains": [
                        "new.example.org",
                        "example.com",
                        "new.example.org",
                        "bad domain",
                    ],
                    "skip_existing": True,
                },
            )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(fake.created, ["new.example.org"])
        self.assertEqual(body["created"], 1)
        self.assertEqual(body["skipped"], 2)
        self.assertEqual(body["failed"], 1)
        self.assertEqual(body["total"], 4)
        statuses = [row["status"] for row in body["results"]]
        self.assertEqual(statuses, ["created", "skipped", "skipped", "error"])
        created = body["results"][0]
        self.assertEqual(created["zone_id"], "z-new.example.org")
        self.assertEqual(
            created["nameservers"],
            ["ns1.new.example.org", "ns2.new.example.org"],
        )
        existing = body["results"][1]
        self.assertEqual(existing["zone_id"], "z-old")
        self.assertEqual(existing["nameservers"], ["ns1.example.com"])

    def test_batch_create_strict_existing_is_error(self) -> None:
        fake = FakeUpdater(
            zones=[{"id": "z-old", "name": "example.com", "status": "active"}]
        )
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.build_updater",
            return_value=fake,
        ):
            r = self.c.post(
                "/api/v1/zones/batch",
                json={
                    "account": "t1",
                    "domains": ["example.com"],
                    "skip_existing": False,
                },
            )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["failed"], 1)
        self.assertEqual(body["results"][0]["status"], "error")

    def test_batch_create_validates_scope(self) -> None:
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "t1", "domains": []},
        )
        self.assertEqual(r.status_code, 400)
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "", "domains": ["example.com"]},
        )
        self.assertEqual(r.status_code, 400)
        too_many = [f"d{i}.example.com" for i in range(51)]
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "t1", "domains": too_many},
        )
        self.assertEqual(r.status_code, 400)
        r = self.c.post(
            "/api/v1/zones/batch",
            json={"account": "missing", "domains": ["example.com"]},
        )
        self.assertEqual(r.status_code, 400)

    def test_batch_create_maps_upstream_errors_to_502(self) -> None:
        fake = FakeUpdater(list_error=RuntimeError("token invalid"))
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.build_updater",
            return_value=fake,
        ):
            r = self.c.post(
                "/api/v1/zones/batch",
                json={"account": "t1", "domains": ["example.com"]},
            )
        self.assertEqual(r.status_code, 502)
        self.assertIn("读取账号域名失败", r.json()["detail"])

    def test_batch_create_continues_after_single_failure(self) -> None:
        fake = FakeUpdater(fail_create={"bad.example.com"})
        with mock.patch(
            "webui.backend.services.zones.engine_adapter.build_updater",
            return_value=fake,
        ):
            r = self.c.post(
                "/api/v1/zones/batch",
                json={
                    "account": "t1",
                    "domains": ["bad.example.com", "good.example.com"],
                    "skip_existing": True,
                },
            )
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["created"], 1)
        self.assertEqual(body["failed"], 1)
        self.assertEqual(body["results"][1]["domain"], "good.example.com")
        self.assertEqual(body["results"][1]["status"], "created")


if __name__ == "__main__":
    unittest.main()
