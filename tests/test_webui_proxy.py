# -*- coding: utf-8 -*-
"""运行时出口代理 API 回归：列表保留、总开关、单项开关、脱敏与审计。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.services import proxy as proxy_service  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'


class ProxyApiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="cf_web_proxy_")
        self.cfg = os.path.join(tmp, "cf_config.json")
        with open(self.cfg, "w", encoding="utf-8") as fh:
            fh.write(CONFIG_JSON)
        deps.configure(self.cfg)
        from fastapi.testclient import TestClient

        self.c = TestClient(create_app(""))

    def tearDown(self):
        deps.configure(self.cfg)

    def save(self, enabled: bool, mode: str, proxies: list[dict]) -> dict:
        r = self.c.put(
            "/api/v1/proxy",
            json={"enabled": enabled, "mode": mode, "proxies": proxies},
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_empty_proxy_shape(self):
        body = self.c.get("/api/v1/proxy").json()
        self.assertEqual(
            body,
            {
                "enabled": False,
                "mode": "round-robin",
                "proxies": [],
                "count": 0,
                "total": 0,
                "enabled_count": 0,
                "active": False,
                "persisted": False,
            },
        )
        meta = self.c.get("/api/v1/meta").json()
        self.assertEqual(meta["proxy"]["count"], 0)
        self.assertEqual(meta["proxy"]["total"], 0)
        self.assertFalse(meta["proxy"]["enabled"])

    def test_save_entries_masks_credentials_and_builds_active_pool(self):
        body = self.save(
            True,
            "failover",
            [
                {"url": "http://user:pass@127.0.0.1:7897", "enabled": True},
                {"url": "http://127.0.0.1:7898", "enabled": False},
            ],
        )
        self.assertTrue(body["enabled"])
        self.assertEqual(body["mode"], "failover")
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["enabled_count"], 1)
        self.assertEqual(body["count"], 1)
        self.assertTrue(body["active"])
        self.assertEqual([item["enabled"] for item in body["proxies"]], [True, False])
        self.assertNotIn("user:pass", " ".join(item["url"] for item in body["proxies"]))
        self.assertIn("http://127.0.0.1:7897", body["proxies"][0]["url"])

        pool = deps.get_proxy_pool()
        self.assertIsNotNone(pool)
        self.assertEqual(pool.mode, "failover")
        self.assertEqual(pool.urls, ["http://user:pass@127.0.0.1:7897"])

        meta = self.c.get("/api/v1/meta").json()
        self.assertEqual(
            meta["proxy"],
            {
                "mode": "failover",
                "count": 1,
                "total": 2,
                "enabled": True,
                "enabled_count": 1,
            },
        )

    def test_toggle_existing_by_id_preserves_credentials(self):
        saved = self.save(
            True,
            "failover",
            [
                {"url": "http://user:pass@127.0.0.1:7897", "enabled": True},
                {"url": "http://127.0.0.1:7898", "enabled": False},
            ],
        )
        first_id = saved["proxies"][0]["id"]
        second_id = saved["proxies"][1]["id"]

        toggled = self.save(
            True,
            "failover",
            [
                {"id": first_id, "enabled": False},
                {"id": second_id, "enabled": True},
            ],
        )
        self.assertEqual(toggled["count"], 1)
        self.assertEqual(deps.get_proxy_pool().urls, ["http://127.0.0.1:7898"])
        # 只传 id 时服务端继续保留原凭据，界面无需回显或重填。
        stored = {entry.id: entry for entry in deps.get_proxy_config().entries}
        self.assertEqual(stored[first_id].url, "http://user:pass@127.0.0.1:7897")
        self.assertFalse(stored[first_id].enabled)

        restored = self.save(
            True,
            "failover",
            [
                {"id": first_id, "enabled": True},
                {"id": second_id, "enabled": False},
            ],
        )
        self.assertEqual(restored["count"], 1)
        self.assertEqual(
            deps.get_proxy_pool().urls, ["http://user:pass@127.0.0.1:7897"]
        )

    def test_master_switch_off_keeps_saved_entries(self):
        saved = self.save(
            True,
            "sticky",
            [{"url": "http://127.0.0.1:7897", "enabled": True}],
        )
        entry_id = saved["proxies"][0]["id"]
        body = self.save(
            False,
            "sticky",
            [{"id": entry_id, "enabled": True}],
        )
        self.assertFalse(body["enabled"])
        self.assertFalse(body["active"])
        self.assertEqual(body["count"], 0)
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["enabled_count"], 1)
        self.assertIsNone(deps.get_proxy_pool())
        self.assertEqual(len(deps.get_proxy_config().entries), 1)

        reenabled = self.save(
            True,
            "sticky",
            [{"id": entry_id, "enabled": True}],
        )
        self.assertTrue(reenabled["active"])
        self.assertEqual(reenabled["count"], 1)

    def test_clear_list(self):
        self.save(
            True,
            "round-robin",
            [{"url": "http://127.0.0.1:7897", "enabled": True}],
        )
        body = self.save(False, "round-robin", [])
        self.assertEqual(body["total"], 0)
        self.assertEqual(body["count"], 0)
        self.assertEqual(body["proxies"], [])
        self.assertIsNone(deps.get_proxy_pool())

    def test_duplicate_url_merges_to_one_entry(self):
        body = self.save(
            True,
            "round-robin",
            [
                {"url": "http://127.0.0.1:7897", "enabled": False},
                {"url": "http://127.0.0.1:7897", "enabled": True},
            ],
        )
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["enabled_count"], 1)
        self.assertEqual(deps.get_proxy_pool().urls, ["http://127.0.0.1:7897"])

    def test_invalid_mode_url_or_unknown_id_keeps_state(self):
        saved = self.save(
            True,
            "round-robin",
            [{"url": "http://127.0.0.1:7897", "enabled": True}],
        )
        entry_id = saved["proxies"][0]["id"]

        bad_mode = self.c.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "random",
                "proxies": [{"id": entry_id, "enabled": True}],
            },
        )
        self.assertEqual(bad_mode.status_code, 400)
        bad_url = self.c.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": "socks5://127.0.0.1:1080", "enabled": True}],
            },
        )
        self.assertEqual(bad_url.status_code, 400)
        unknown = self.c.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"id": "missing", "enabled": True}],
            },
        )
        self.assertEqual(unknown.status_code, 400)

        current = self.c.get("/api/v1/proxy").json()
        self.assertEqual(current["total"], 1)
        self.assertEqual(current["count"], 1)
        self.assertEqual(current["proxies"][0]["id"], entry_id)

    def test_proxy_change_audits_counts_not_urls(self):
        self.save(
            True,
            "failover",
            [
                {"url": "http://user:pass@127.0.0.1:7897", "enabled": True},
                {"url": "http://127.0.0.1:7898", "enabled": False},
            ],
        )
        audit = self.c.get("/api/v1/audit", params={"limit": 10}).json()
        rows = [item for item in audit["items"] if item["kind"] == "proxy_config"]
        self.assertTrue(rows)
        detail = rows[0]["detail"]
        self.assertIn("1/2", detail)
        self.assertIn("failover", detail)
        self.assertNotIn("127.0.0.1", detail)
        self.assertNotIn("user:pass", detail)

    def test_proxy_test_endpoint_reports_per_entry_results_without_state_change(
        self,
    ):
        saved = self.save(
            True,
            "failover",
            [
                {"url": "http://user:pass@127.0.0.1:7897", "enabled": True},
                {"url": "http://127.0.0.1:7898", "enabled": True},
            ],
        )
        first_id = saved["proxies"][0]["id"]
        second_id = saved["proxies"][1]["id"]
        pool_before = deps.get_proxy_pool()
        audit_before = [
            row
            for row in self.c.get("/api/v1/audit", params={"limit": 50}).json()[
                "items"
            ]
            if row["kind"] == "proxy_config"
        ]
        tested_urls: list[str] = []

        def fake_probe(url: str) -> tuple[bool, int, str]:
            tested_urls.append(url)
            if ":7897" in url:
                return True, 18, ""
            if ":7898" in url:
                return False, 35, "代理连接失败"
            return True, 12, ""

        with mock.patch(
            "webui.backend.services.proxy._probe_proxy_url",
            side_effect=fake_probe,
        ):
            response = self.c.post(
                "/api/v1/proxy/test",
                json={
                    "entries": [
                        {"id": first_id, "enabled": True},
                        {"id": second_id, "enabled": True},
                        {"url": "http://127.0.0.1:9999", "enabled": True},
                        {"id": "missing", "enabled": True},
                        {"url": "socks5://127.0.0.1:1080", "enabled": True},
                        {"url": "", "enabled": True},
                    ]
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["checked_at"])
        results = body["results"]
        self.assertEqual([item["index"] for item in results], [0, 1, 2, 3, 4, 5])
        self.assertTrue(results[0]["ok"])
        self.assertEqual(results[0]["id"], first_id)
        self.assertEqual(results[0]["elapsed_ms"], 18)
        self.assertEqual(results[0]["error"], "")
        self.assertFalse(results[1]["ok"])
        self.assertEqual(results[1]["error"], "代理连接失败")
        self.assertTrue(results[2]["ok"])
        self.assertFalse(results[3]["ok"])
        self.assertEqual(results[3]["error"], "代理条目不存在")
        self.assertFalse(results[4]["ok"])
        self.assertIn("代理地址格式错误", results[4]["error"])
        self.assertFalse(results[5]["ok"])
        self.assertEqual(results[5]["error"], "缺少代理地址")
        self.assertIn("http://user:pass@127.0.0.1:7897", tested_urls)
        self.assertIn("http://127.0.0.1:7898", tested_urls)
        self.assertNotIn("user:pass@127.0.0.1", response.text)
        self.assertNotIn("127.0.0.1", response.text)
        # 测试只读：配置、内存池与审计保持不变。
        current = self.c.get("/api/v1/proxy").json()
        self.assertEqual(current["proxies"], saved["proxies"])
        self.assertIs(deps.get_proxy_pool(), pool_before)
        self.assertEqual(list(deps.get_proxy_pool().urls), list(pool_before.urls))
        audit_after = [
            row
            for row in self.c.get("/api/v1/audit", params={"limit": 50}).json()[
                "items"
            ]
            if row["kind"] == "proxy_config"
        ]
        self.assertEqual(
            [row["detail"] for row in audit_after],
            [row["detail"] for row in audit_before],
        )

    def test_proxy_test_endpoint_validation_and_auth(self):
        empty = self.c.post("/api/v1/proxy/test", json={"entries": []})
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(empty.json()["detail"], "请提供要测试的代理")
        too_many = self.c.post(
            "/api/v1/proxy/test",
            json={
                "entries": [
                    {"url": f"http://127.0.0.1:{7000 + index}", "enabled": True}
                    for index in range(51)
                ]
            },
        )
        self.assertEqual(too_many.status_code, 400)
        self.assertIn("代理数量最多 50 个", too_many.json()["detail"])
        malformed = self.c.post(
            "/api/v1/proxy/test", json={"entries": "bad"}
        )
        self.assertEqual(malformed.status_code, 422)
        self.assertIsInstance(malformed.json()["detail"], str)

        from fastapi.testclient import TestClient

        deps.configure(self.cfg, password="secret")
        client = TestClient(create_app(""))
        denied = client.post(
            "/api/v1/proxy/test",
            json={"entries": [{"url": "http://127.0.0.1:7897", "enabled": True}]},
        )
        self.assertEqual(denied.status_code, 401)
        with mock.patch(
            "webui.backend.services.proxy._probe_proxy_url",
            return_value=(True, 5, ""),
        ):
            allowed = client.post(
                "/api/v1/proxy/test",
                json={
                    "entries": [
                        {"url": "http://127.0.0.1:7897", "enabled": True}
                    ]
                },
                headers={"X-Auth-Token": "secret"},
            )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(len(allowed.json()["results"]), 1)

    def test_proxy_test_service_sorts_results_and_contains_probe_exception(self):
        def fake_probe(url: str) -> tuple[bool, int, str]:
            if url.endswith(":7897"):
                raise RuntimeError("boom user:pass")
            return True, 9, ""

        body = proxy_service.test_proxy_entries(
            [
                {"url": "http://127.0.0.1:7897", "enabled": True},
                {"url": "http://127.0.0.1:7898", "enabled": True},
            ],
            probe_fn=fake_probe,
        )
        results = body["results"]
        self.assertEqual([item["index"] for item in results], [0, 1])
        self.assertEqual([item["ok"] for item in results], [False, True])
        self.assertEqual(results[0]["error"], "代理测试异常")
        self.assertNotIn("user:pass", str(body))

    def test_probe_proxy_url_uses_proxy_tls_and_classifies_errors(self):
        calls: list[dict] = []

        class FakeResponse:
            def __init__(self, status_code: int):
                self.status_code = status_code
                self.closed = False

            def close(self) -> None:
                self.closed = True

        class FakeSession:
            trust_env = True

            def __init__(self, outcome: object):
                self.outcome = outcome
                self.closed = False

            def get(self, url: str, **kwargs: object) -> FakeResponse:
                calls.append(
                    {
                        "url": url,
                        "kwargs": kwargs,
                        "trust_env": self.trust_env,
                    }
                )
                if isinstance(self.outcome, BaseException):
                    raise self.outcome
                return self.outcome  # type: ignore[return-value]

            def close(self) -> None:
                self.closed = True

        ok_response = FakeResponse(200)
        with mock.patch.object(
            proxy_service.requests, "Session", lambda: FakeSession(ok_response)
        ):
            ok, elapsed, error = proxy_service._probe_proxy_url(
                "http://user:pass@127.0.0.1:7897"
            )
        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(error, "")
        self.assertTrue(ok_response.closed)
        call = calls[0]
        self.assertEqual(call["url"], proxy_service.PROXY_TEST_URL)
        self.assertFalse(call["trust_env"])
        kwargs = call["kwargs"]  # type: ignore[assignment]
        self.assertEqual(
            kwargs["proxies"],
            {
                "http": "http://user:pass@127.0.0.1:7897",
                "https": "http://user:pass@127.0.0.1:7897",
            },
        )
        self.assertEqual(kwargs["timeout"], proxy_service.PROXY_TEST_TIMEOUT)
        self.assertTrue(kwargs["verify"])
        self.assertIn("Chrome/", kwargs["headers"]["User-Agent"])

        with mock.patch.object(
            proxy_service.requests,
            "Session",
            lambda: FakeSession(FakeResponse(503)),
        ):
            ok, _elapsed, error = proxy_service._probe_proxy_url(
                "http://127.0.0.1:7897"
            )
        self.assertFalse(ok)
        self.assertEqual(error, "探活地址返回 HTTP 503")

        cases = [
            (requests.exceptions.ProxyError("secret user:pass"), "代理连接失败"),
            (requests.exceptions.SSLError("tls"), "TLS 握手或证书校验失败"),
            (requests.exceptions.Timeout("slow"), "请求超时"),
            (requests.exceptions.ConnectionError("refused"), "连接失败"),
            (requests.exceptions.RequestException("bad"), "请求失败"),
        ]
        for exc, expected in cases:
            with mock.patch.object(
                proxy_service.requests,
                "Session",
                lambda exc=exc: FakeSession(exc),
            ):
                ok, _elapsed, error = proxy_service._probe_proxy_url(
                    "http://user:pass@127.0.0.1:7897"
                )
            self.assertFalse(ok)
            self.assertEqual(error, expected)
            self.assertNotIn("user:pass", error)

    def test_proxy_requires_auth_when_password_set(self):
        from fastapi.testclient import TestClient

        deps.configure(self.cfg, password="secret")
        client = TestClient(create_app(""))
        self.assertEqual(client.get("/api/v1/proxy").status_code, 401)
        self.assertEqual(
            client.put(
                "/api/v1/proxy",
                json={
                    "enabled": True,
                    "mode": "round-robin",
                    "proxies": [{"url": "http://127.0.0.1:7897", "enabled": True}],
                },
            ).status_code,
            401,
        )
        allowed = client.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": "http://127.0.0.1:7897", "enabled": True}],
            },
            headers={"X-Auth-Token": "secret"},
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["count"], 1)


if __name__ == "__main__":
    unittest.main()
