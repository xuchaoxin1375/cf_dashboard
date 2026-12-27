# -*- coding: utf-8 -*-
"""cf_engine 模块包回归：领域规则、限速/重试、代理与配置读取。"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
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
    get_cf_accounts,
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


class ZonePaginationTest(unittest.TestCase):
    def test_concurrent_pages_preserve_order_limit_and_rate_limit(self) -> None:
        updater = CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            rate_limiter=ApiRateLimiter(min_interval=0.01),
        )
        lock = threading.Lock()
        active = 0
        max_active = 0
        pages: list[int] = []

        def fake_request(
            method: str, endpoint: str, **kwargs: Any
        ) -> dict[str, Any]:
            nonlocal active, max_active
            self.assertEqual(method, "GET")
            self.assertEqual(endpoint, "/zones")
            self.assertEqual(kwargs["params"]["per_page"], 50)
            page = int(kwargs["params"]["page"])
            with lock:
                active += 1
                max_active = max(max_active, active)
                pages.append(page)
            try:
                time.sleep(0.03)
                return {
                    "result": [
                        {
                            "id": f"z{page}",
                            "name": f"page{page}.example.com",
                        }
                    ],
                    "result_info": {"total_pages": 6},
                }
            finally:
                with lock:
                    active -= 1

        with (
            mock.patch.object(
                updater, "_request", side_effect=fake_request
            ),
            mock.patch(
                "cf_engine.zones.interruptible_sleep"
            ) as sleep_mock,
        ):
            zones = updater.get_all_zones(page_workers=4)
        self.assertEqual(
            [zone["id"] for zone in zones],
            [f"z{page}" for page in range(1, 7)],
        )
        self.assertEqual(sorted(pages), [1, 2, 3, 4, 5, 6])
        self.assertLessEqual(max_active, 4)
        self.assertGreaterEqual(max_active, 2)
        self.assertEqual(sleep_mock.call_count, 0)

    def test_sequential_without_rate_limiter_keeps_page_sleep(self) -> None:
        updater = CloudflareDNSUpdater(
            auth_method="token", api_token="dummy-token"
        )
        pages: list[int] = []

        def fake_request(
            method: str, endpoint: str, **kwargs: Any
        ) -> dict[str, Any]:
            page = int(kwargs["params"]["page"])
            pages.append(page)
            return {
                "result": [
                    {"id": f"z{page}", "name": f"page{page}.example.com"}
                ],
                "result_info": {"total_pages": 3},
            }

        with (
            mock.patch.object(
                updater, "_request", side_effect=fake_request
            ),
            mock.patch(
                "cf_engine.zones.interruptible_sleep"
            ) as sleep_mock,
        ):
            zones = updater.get_all_zones(page_workers=4)
        self.assertEqual([zone["id"] for zone in zones], ["z1", "z2", "z3"])
        self.assertEqual(pages, [1, 2, 3])
        self.assertEqual(sleep_mock.call_count, 2)

    def test_concurrent_pages_stop_event_prevents_remaining_requests(self) -> None:
        stop_event = threading.Event()
        updater = CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            stop_event=stop_event,
            rate_limiter=ApiRateLimiter(
                min_interval=0.01, stop_event=stop_event
            ),
        )
        pages: list[int] = []

        def fake_request(
            method: str, endpoint: str, **kwargs: Any
        ) -> dict[str, Any]:
            page = int(kwargs["params"]["page"])
            pages.append(page)
            stop_event.set()
            return {
                "result": [{"id": "z1", "name": "page1.example.com"}],
                "result_info": {"total_pages": 4},
            }

        with mock.patch.object(updater, "_request", side_effect=fake_request):
            with self.assertRaises(KeyboardInterrupt):
                updater.get_all_zones(page_workers=4)
        self.assertEqual(pages, [1])

    def test_concurrent_page_failure_propagates(self) -> None:
        updater = CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            rate_limiter=ApiRateLimiter(min_interval=0.01),
        )

        def fake_request(
            method: str, endpoint: str, **kwargs: Any
        ) -> dict[str, Any]:
            page = int(kwargs["params"]["page"])
            if page == 2:
                raise RuntimeError("page 2 failed")
            return {
                "result": [
                    {"id": f"z{page}", "name": f"page{page}.example.com"}
                ],
                "result_info": {"total_pages": 4},
            }

        with mock.patch.object(updater, "_request", side_effect=fake_request):
            with self.assertRaises(RuntimeError) as raised:
                updater.get_all_zones(page_workers=4)
        self.assertIn("page 2 failed", str(raised.exception))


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


class AccountEmailConfigTest(unittest.TestCase):
    def test_json_account_email_parsing(self) -> None:
        payload = {
            "accounts": {
                "token-owner": {
                    "cf_api_token": "token-1234567890",
                    "cf_account_email": "Owner@Example.com",
                },
                "token-plain": {"cf_api_token": "token-1234567890"},
                "token-invalid": {
                    "cf_api_token": "token-1234567890",
                    "cf_account_email": "not-an-email",
                },
                "key-fallback": {
                    "cf_api_email": "key@example.com",
                    "cf_api_key": "key-1234567890",
                },
                "key-override": {
                    "cf_api_email": "key@example.com",
                    "cf_api_key": "key-1234567890",
                    "cf_account_email": "billing@example.com",
                },
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cf_config.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(__import__("json").dumps(payload))
            accounts = {item["name"]: item for item in get_cf_accounts(path)}
        owner = accounts["token-owner"]
        self.assertEqual(owner["auth_method"], "token")
        self.assertIsNone(owner["email"])
        self.assertEqual(owner["account_email"], "owner@example.com")
        self.assertEqual(accounts["token-plain"]["account_email"], "")
        self.assertEqual(accounts["token-invalid"]["account_email"], "")
        fallback = accounts["key-fallback"]
        self.assertEqual(fallback["auth_method"], "key")
        self.assertEqual(fallback["email"], "key@example.com")
        self.assertEqual(fallback["account_email"], "key@example.com")
        self.assertEqual(
            accounts["key-override"]["account_email"], "billing@example.com"
        )

    def test_csv_and_excel_account_email_column(self) -> None:
        csv_text = (
            "account,cf_api_email,cf_api_key,cf_account_email\n"
            "csv-owner,login@example.com,key-1234567890,Owner@Example.com\n"
            "csv-fallback,login2@example.com,key-1234567890,\n"
            "csv-invalid,login3@example.com,key-1234567890,bad-email\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "cf_config.csv")
            with open(csv_path, "w", encoding="utf-8") as handle:
                handle.write(csv_text)
            accounts = {item["name"]: item for item in get_cf_accounts(csv_path)}
            self.assertEqual(
                accounts["csv-owner"]["account_email"], "owner@example.com"
            )
            self.assertEqual(
                accounts["csv-fallback"]["account_email"], "login2@example.com"
            )
            self.assertEqual(
                accounts["csv-invalid"]["account_email"], "login3@example.com"
            )
            self.assertEqual(accounts["csv-owner"]["email"], "login@example.com")
            try:
                import pandas as pd
            except ImportError:  # pragma: no cover - 依赖缺失时跳过表格分支
                return
            frame = pd.DataFrame(
                [
                    {
                        "account": "xlsx-owner",
                        "cf_api_email": "xlsx@example.com",
                        "cf_api_key": "key-1234567890",
                        "cf_account_email": "xlsxowner@example.com",
                    }
                ]
            )
            xlsx_path = os.path.join(tmp, "cf_config.xlsx")
            frame.to_excel(xlsx_path, index=False)
            xlsx_accounts = {
                item["name"]: item for item in get_cf_accounts(xlsx_path)
            }
            self.assertEqual(
                xlsx_accounts["xlsx-owner"]["account_email"],
                "xlsxowner@example.com",
            )


class EmailRoutingEngineTest(unittest.TestCase):
    def _updater(self) -> CloudflareDNSUpdater:
        return CloudflareDNSUpdater(
            auth_method="token",
            api_token="dummy-token",
            api_max_retries=0,
        )

    def test_settings_raise_errors_and_catch_all(self) -> None:
        updater = self._updater()
        with mock.patch.object(
            updater, "_request", side_effect=Exception("settings boom")
        ):
            self.assertEqual(updater.get_email_routing_settings("z1"), {})
            with self.assertRaises(Exception):
                updater.get_email_routing_settings("z1", raise_errors=True)
        with mock.patch.object(
            updater,
            "_request",
            return_value={
                "result": {
                    "name": "catch-all-z1",
                    "enabled": True,
                    "actions": [{"type": "forward", "value": ["owner@example.com"]}],
                }
            },
        ) as request:
            result = updater.get_email_routing_catch_all("z1")
        self.assertTrue(result["enabled"])
        request.assert_called_once_with(
            "GET", "/zones/z1/email/routing/rules/catch_all"
        )

    def test_set_catch_all_enable_and_disable_preserve_action(self) -> None:
        updater = self._updater()
        with mock.patch.object(
            updater, "_request", return_value={"result": {"ok": True}}
        ) as request:
            updater.set_email_routing_catch_all(
                "z1", enabled=True, forward_email="owner@example.com"
            )
        method, path = request.call_args.args
        self.assertEqual(method, "PUT")
        self.assertEqual(path, "/zones/z1/email/routing/rules/catch_all")
        payload = request.call_args.kwargs["json"]
        self.assertTrue(payload["enabled"])
        self.assertEqual(
            payload["actions"],
            [{"type": "forward", "value": ["owner@example.com"]}],
        )
        self.assertEqual(payload["matchers"], [{"type": "all"}])

        existing = {
            "result": {
                "name": "custom-catch-all",
                "enabled": True,
                "actions": [{"type": "forward", "value": ["owner@example.com"]}],
            }
        }
        with mock.patch.object(
            updater, "_request", side_effect=[existing, {"result": {}}]
        ) as request:
            updater.set_email_routing_catch_all("z1", enabled=False)
        put_call = request.call_args_list[1]
        payload = put_call.kwargs["json"]
        self.assertFalse(payload["enabled"])
        self.assertEqual(payload["name"], "custom-catch-all")
        self.assertEqual(
            payload["actions"],
            [{"type": "forward", "value": ["owner@example.com"]}],
        )

    def test_update_settings_and_disable_routing(self) -> None:
        updater = self._updater()
        with mock.patch.object(
            updater, "_request", return_value={"result": {"ok": True}}
        ) as request:
            updater.update_email_routing_settings("z1", support_subaddress=True)
        request.assert_called_once_with(
            "PATCH",
            "/zones/z1/email/routing",
            json={"support_subaddress": True},
        )
        with self.assertRaises(ValueError):
            updater.update_email_routing_settings("z1")
        with mock.patch.object(
            updater, "_request", return_value={"result": {"ok": True}}
        ) as request:
            updater.disable_email_routing("z1")
        request.assert_called_once_with(
            "DELETE", "/zones/z1/email/routing/dns"
        )

    def test_rule_crud_requests_and_pagination(self) -> None:
        updater = self._updater()
        with mock.patch.object(
            updater,
            "_request",
            side_effect=[
                {
                    "result": [{"id": "r1"}],
                    "result_info": {"total_pages": 2},
                },
                {
                    "result": [{"id": "r2"}],
                    "result_info": {"total_pages": 2},
                },
            ],
        ) as request:
            rules = updater.list_email_routing_rules("z1")
        self.assertEqual([item["id"] for item in rules], ["r1", "r2"])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].kwargs["params"]["page"], 1)
        self.assertEqual(request.call_args_list[1].kwargs["params"]["page"], 2)
        self.assertEqual(request.call_args_list[1].kwargs["params"]["per_page"], 50)

        with mock.patch.object(
            updater, "_request", return_value={"result": {"ok": True}}
        ) as request:
            updater.create_email_routing_rule(
                "z1",
                "support@example.com",
                forward_email="owner@example.com",
                name="",
                enabled=True,
            )
        method, path = request.call_args.args
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/zones/z1/email/routing/rules")
        payload = request.call_args.kwargs["json"]
        self.assertEqual(
            payload["name"], "forward support@example.com to owner@example.com"
        )
        self.assertEqual(
            payload["matchers"],
            [{"type": "literal", "field": "to", "value": "support@example.com"}],
        )
        self.assertEqual(
            payload["actions"],
            [{"type": "forward", "value": ["owner@example.com"]}],
        )
        self.assertTrue(payload["enabled"])

        current = {
            "id": "r1",
            "name": "forward support@example.com to owner@example.com",
            "enabled": True,
            "priority": 7,
            "matchers": [
                {"type": "literal", "field": "to", "value": "support@example.com"}
            ],
            "actions": [{"type": "forward", "value": ["owner@example.com"]}],
        }
        with mock.patch.object(
            updater,
            "_request",
            side_effect=[{"result": current}, {"result": {"ok": True}}],
        ) as request:
            updater.update_email_routing_rule(
                "z1",
                "r1",
                enabled=False,
                address="alias@example.com",
                forward_email="ops@example.com",
            )
        get_call, put_call = request.call_args_list
        self.assertEqual(
            get_call.args, ("GET", "/zones/z1/email/routing/rules/r1")
        )
        self.assertEqual(
            put_call.args, ("PUT", "/zones/z1/email/routing/rules/r1")
        )
        payload = put_call.kwargs["json"]
        self.assertFalse(payload["enabled"])
        self.assertEqual(
            payload["name"], "forward support@example.com to owner@example.com"
        )
        self.assertEqual(payload["priority"], 7)
        self.assertEqual(
            payload["matchers"],
            [{"type": "literal", "field": "to", "value": "alias@example.com"}],
        )
        self.assertEqual(
            payload["actions"],
            [{"type": "forward", "value": ["ops@example.com"]}],
        )

        with mock.patch.object(
            updater, "_request", return_value={"result": {"id": "r1"}}
        ) as request:
            updater.delete_email_routing_rule("z1", "r1")
        request.assert_called_once_with(
            "DELETE", "/zones/z1/email/routing/rules/r1"
        )


if __name__ == "__main__":
    unittest.main()
