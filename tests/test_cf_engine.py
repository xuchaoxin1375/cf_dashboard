# -*- coding: utf-8 -*-
"""cf_engine 模块包回归：领域规则、限速/重试、代理与配置读取。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cf_engine import (  # noqa: E402
    ApiRateLimiter,
    CloudflareDNSUpdater,
    OperationStats,
    ProxyPool,
    build_final_verdict,
    classify_failure,
    get_main_domain_name_from_str,
    load_proxy_file,
    load_whitelist,
    normalize_content_for_compare,
    parse_add_record_spec,
    resolve_delete_ip_record_type,
    resolve_delete_record_type,
    resolve_update_record_type,
    validate_proxy_url,
)


class DomainRulesTest(unittest.TestCase):
    def test_record_type_resolution(self) -> None:
        self.assertEqual(resolve_update_record_type("auto", "192.0.2.10", None), "A")
        self.assertEqual(
            resolve_update_record_type("auto", "2001:db8::1", None), "AAAA"
        )
        self.assertEqual(resolve_delete_record_type("auto"), "ALL")
        self.assertEqual(resolve_delete_ip_record_type("192.0.2.1", "auto"), "A")
        with self.assertRaises(ValueError):
            resolve_update_record_type("A", "2001:db8::1", None)

    def test_domain_and_content_normalization(self) -> None:
        self.assertEqual(
            get_main_domain_name_from_str("https://www.Example.com/path"),
            "example.com",
        )
        self.assertEqual(normalize_content_for_compare("2001:0db8::1"), "2001:db8::1")
        self.assertEqual(
            normalize_content_for_compare("Target.Example.COM."),
            "target.example.com",
        )

    def test_parse_add_record_spec_and_failure_classification(self) -> None:
        self.assertEqual(
            parse_add_record_spec("www:A:192.0.2.10"),
            ("www", "A", "192.0.2.10"),
        )
        self.assertEqual(
            parse_add_record_spec("www:AAAA:2001:db8::1"),
            ("www", "AAAA", "2001:db8::1"),
        )
        self.assertTrue(classify_failure("HTTP 429 rate limit")[1])
        self.assertFalse(classify_failure("HTTP 400 invalid token")[1])

    def test_final_verdict_uses_web_rerun_hint(self) -> None:
        code, lines = build_final_verdict(
            0,
            1,
            0,
            [
                {
                    "account": "t1",
                    "zone": "example.com",
                    "type": "A",
                    "name": "www.example.com",
                    "action": "update",
                    "status": "error",
                    "error": "HTTP 429 rate limit",
                }
            ],
            False,
        )
        self.assertEqual(code, 1)
        joined = "\n".join(lines)
        self.assertIn("任务重跑", joined)
        self.assertNotIn("--failed-output", joined)


class EnginePrimitivesTest(unittest.TestCase):
    def test_rate_limiter_adapts_and_decays(self) -> None:
        limiter = ApiRateLimiter(min_interval=0.0)
        self.assertFalse(limiter.enabled)
        limiter.note_rate_limited()
        self.assertGreater(limiter.adaptive_extra, 0)
        previous = limiter.adaptive_extra
        limiter.note_rate_limited()
        self.assertGreater(limiter.adaptive_extra, previous)
        for _ in range(60):
            limiter.note_success()
        self.assertEqual(limiter.adaptive_extra, 0.0)

    def test_proxy_validation_and_pool(self) -> None:
        self.assertEqual(
            validate_proxy_url(" http://user:pass@127.0.0.1:7897 "),
            "http://user:pass@127.0.0.1:7897",
        )
        with self.assertRaises(ValueError):
            validate_proxy_url("socks5://127.0.0.1:1080")
        pool = ProxyPool(
            ["http://127.0.0.1:7897", "http://127.0.0.1:7898"], mode="failover"
        )
        first = pool.next_proxy()
        pool.report_failure(first)
        self.assertNotEqual(pool.next_proxy(), first)

    def test_load_helpers_raise_instead_of_exit(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_proxy_file(os.path.join(tempfile.gettempdir(), "no-such-proxy-file.txt"))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "whitelist.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("example.com\nnot a domain !!!\n")
            self.assertEqual(load_whitelist(path), ["example.com"])
            with self.assertRaises(FileNotFoundError):
                load_whitelist(os.path.join(tmp, "missing.txt"))

    def test_updater_retries_retryable_response_then_records_anomaly(self) -> None:
        class FakeResponse:
            def __init__(self, status: int, payload: dict[str, Any], text: str = ""):
                self.status_code = status
                self._payload = payload
                self.text = text
                self.headers: dict[str, str] = {}
                self.ok = 200 <= status < 300

            def json(self) -> dict[str, Any]:
                return self._payload

        class FakeSession:
            def __init__(self) -> None:
                self.calls = 0

            def request(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
                self.calls += 1
                if self.calls == 1:
                    return FakeResponse(429, {"success": False}, "rate limited")
                return FakeResponse(200, {"success": True, "result": [{"id": "z1"}]})

        updater = CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            api_max_retries=2,
            api_retry_base_delay=0.1,
            api_retry_max_sleep=1.0,
        )
        fake_session = FakeSession()
        with mock.patch.object(updater, "_get_session", return_value=fake_session), mock.patch(
            "cf_engine.client.interruptible_sleep", return_value=None
        ):
            data = updater.api_request("GET", "/zones", params={"page": 1})
        self.assertEqual(data["result"][0]["id"], "z1")
        self.assertEqual(fake_session.calls, 2)
        anomalies = updater.request_anomalies()
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["resolved"], "yes")


class RecordIdsFilterTest(unittest.TestCase):
    def _updater(self) -> CloudflareDNSUpdater:
        return CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            api_max_retries=0,
        )

    def _patch_fetch(
        self, updater: CloudflareDNSUpdater, mapping: dict[Any, list[dict[str, Any]]]
    ) -> Any:
        def fake_fetch(
            zone_id: str,
            zone_name: str,
            record_type: Any,
            stats: OperationStats,
            results: list[Any],
            action: str = "",
        ) -> list[dict[str, Any]]:
            return list(mapping.get(record_type, []))

        return mock.patch.object(
            updater, "_fetch_records_with_retry", side_effect=fake_fetch
        )

    def _records(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "r1",
                "name": "*.dev.example.com",
                "type": "A",
                "content": "192.0.2.10",
                "proxied": False,
                "ttl": 300,
            },
            {
                "id": "r2",
                "name": "*.old.example.com",
                "type": "A",
                "content": "192.0.2.10",
                "proxied": False,
                "ttl": 300,
            },
            {
                "id": "r3",
                "name": "www.example.com",
                "type": "A",
                "content": "192.0.2.10",
                "proxied": False,
                "ttl": 300,
            },
        ]

    def test_delete_wildcard_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        with self._patch_fetch(updater, {None: self._records()}):
            results = updater._process_zone_delete_wildcard(
                zone,
                1,
                1,
                1,
                "ALL",
                None,
                True,
                OperationStats(),
                record_ids={"r1"},
            )
        self.assertEqual([row.name for row in results], ["*.dev.example.com"])

    def test_delete_ip_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        with self._patch_fetch(updater, {"A": self._records()}):
            results = updater._process_zone_delete_ip(
                zone,
                1,
                1,
                1,
                "192.0.2.10",
                "A",
                True,
                True,
                False,
                OperationStats(),
                record_ids={"r2"},
            )
        self.assertEqual([row.name for row in results], ["*.old.example.com"])

    def test_set_attrs_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        with self._patch_fetch(updater, {"A": self._records()}):
            results = updater._process_zone_set_attrs(
                zone,
                1,
                1,
                1,
                ["A"],
                True,
                None,
                None,
                True,
                True,
                False,
                OperationStats(),
                record_ids={"r3"},
            )
        self.assertEqual([row.name for row in results], ["www.example.com"])

    def test_update_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        with self._patch_fetch(updater, {"A": self._records()}):
            results = updater._process_zone_update(
                zone,
                1,
                1,
                1,
                "198.51.100.10",
                None,
                "A",
                True,
                True,
                False,
                OperationStats(),
                record_ids={"r1"},
            )
        self.assertEqual([row.name for row in results], ["*.dev.example.com"])

    def test_full_replace_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        records = self._records()
        with self._patch_fetch(updater, {"A": records, "AAAA": []}):
            results = updater._process_zone_full_replace(
                zone,
                1,
                1,
                1,
                "198.51.100.10",
                "A",
                "AAAA",
                True,
                True,
                False,
                OperationStats(),
                record_ids={"r2"},
            )
        self.assertEqual([row.name for row in results], ["*.old.example.com"])

    def test_migrate_ip_family_filters_record_ids(self) -> None:
        updater = self._updater()
        zone = {"id": "z1", "name": "example.com"}
        records = self._records()
        with self._patch_fetch(updater, {"A": records, "AAAA": []}):
            results = updater._process_zone_migrate_ip_family(
                zone,
                1,
                1,
                1,
                "192.0.2.10",
                "2001:db8::10",
                "A",
                "AAAA",
                True,
                True,
                False,
                OperationStats(),
                record_ids={"r3"},
            )
        self.assertEqual([row.name for row in results], ["www.example.com"])


if __name__ == "__main__":
    unittest.main()
