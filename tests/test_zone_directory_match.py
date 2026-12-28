# -*- coding: utf-8 -*-
"""目录按清单匹配契约与解析测试（无外网依赖）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from typing import Any, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import db, deps, engine_adapter  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.zone_directory.contracts import (  # noqa: E402
    ZoneDirectoryMatchResponse,
)
from webui.backend.zone_directory.selection import (  # noqa: E402
    match_directory_text,
    parse_match_text,
)
from webui.backend.errors import InvalidInputError  # noqa: E402

CONFIG_JSON = json.dumps(
    {
        "accounts": {
            "t1": {"cf_api_token": "secret-token-1111111111"},
            "t2": {"cf_api_token": "secret-token-2222222222"},
        }
    }
)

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


def make_client() -> tuple[Any, str]:
    tmp = tempfile.mkdtemp(prefix="cf_zone_selection_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    from fastapi.testclient import TestClient

    return TestClient(create_app("")), cfg


def config_account(name: str) -> dict[str, Any]:
    return dict(CONFIG_ACCOUNTS[name])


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
        "name_servers": ns if ns is not None else ["ns1.example.com", "ns2.example.com"],
    }


class ParseMatchTextTest(unittest.TestCase):
    def test_plain_text_normalizes_comments_urls_wildcards_and_dedupes(self) -> None:
        parsed = parse_match_text(
            "\ufeff# 注释\n"
            "example.com\n"
            "https://www.Example.com/path\n"
            "*.sub.example.com\n"
            "not a domain\n"
            "example.com\n",
            True,
        )
        self.assertEqual(
            parsed["entries"],
            [
                {"account": "", "zone": "example.com"},
                {"account": "", "zone": "sub.example.com"},
            ],
        )
        self.assertEqual(parsed["entries_total"], 2)
        self.assertEqual(parsed["account_entries_total"], 0)
        self.assertEqual(parsed["duplicate_total"], 2)
        self.assertEqual(parsed["invalid_total"], 1)
        self.assertEqual(len(parsed["invalid_items"]), 1)
        self.assertEqual(parsed["invalid_items"][0]["line"], 5)
        self.assertEqual(parsed["invalid_items"][0]["raw"], "not a domain")
        self.assertEqual(parsed["invalid_items"][0]["reason"], "域名格式无效")

    def test_normalize_false_keeps_raw_text_and_rejects_overlong(self) -> None:
        too_long = "a" * 301
        parsed = parse_match_text(
            "https://www.Example.com/path\n"
            "Example.com\n"
            "example.com\n"
            + too_long
            + "\n",
            False,
        )
        self.assertEqual(
            [entry["zone"] for entry in parsed["entries"]],
            ["https://www.Example.com/path", "Example.com", "example.com"],
        )
        self.assertEqual(parsed["entries_total"], 3)
        self.assertEqual(parsed["duplicate_total"], 0)
        self.assertEqual(parsed["invalid_total"], 1)
        self.assertEqual(parsed["invalid_items"][0]["line"], 4)
        self.assertEqual(parsed["invalid_items"][0]["reason"], "域名格式无效")

    def test_csv_zone_account_columns_and_invalid_line_numbers(self) -> None:
        parsed = parse_match_text(
            "\ufeffzone,account,extra\r\n"
            "https://www.Example.com/a, T1 ,x\r\n"
            ", ,y\r\n"
            "bad domain,,z\r\n"
            "example.net,,\r\n"
            "example.com,t1,dup\r\n",
            True,
        )
        self.assertEqual(
            parsed["entries"],
            [
                {"account": "T1", "zone": "example.com"},
                {"account": "", "zone": "example.net"},
            ],
        )
        self.assertEqual(parsed["entries_total"], 2)
        self.assertEqual(parsed["account_entries_total"], 1)
        self.assertEqual(parsed["duplicate_total"], 1)
        self.assertEqual(parsed["invalid_total"], 2)
        self.assertEqual(
            [(item["line"], item["reason"]) for item in parsed["invalid_items"]],
            [(3, "缺少域名"), (4, "域名格式无效")],
        )

    def test_csv_domain_header_fallback_and_zone_priority(self) -> None:
        domain_header = parse_match_text(
            "domain,account\nsample.org, t1 \n", True
        )
        self.assertEqual(
            domain_header["entries"],
            [{"account": "t1", "zone": "sample.org"}],
        )
        both_headers = parse_match_text(
            "domain,zone\nignored.org,actual.org\n", True
        )
        self.assertEqual(
            both_headers["entries"],
            [{"account": "", "zone": "actual.org"}],
        )

    def test_empty_oversized_and_no_valid_entries(self) -> None:
        with self.assertRaisesRegex(InvalidInputError, "请提供域名清单"):
            parse_match_text(" \n\n", True)
        with self.assertRaisesRegex(InvalidInputError, "清单内容过大"):
            parse_match_text("a" * (2 * 1024 * 1024 + 1), True)
        with self.assertRaisesRegex(InvalidInputError, "清单中没有有效域名"):
            parse_match_text("# only comment\nnot a domain\n", True)

    def test_entry_limit_exactly_500_allowed_and_501_rejected(self) -> None:
        text_500 = "\n".join(f"d{i}.example.com" for i in range(500))
        parsed = parse_match_text(text_500, True)
        self.assertEqual(parsed["entries_total"], 500)
        text_501 = "\n".join(f"d{i}.example.com" for i in range(501))
        with self.assertRaisesRegex(InvalidInputError, "清单条目超出上限"):
            parse_match_text(text_501, True)
        duplicates_do_not_count = "\n".join(
            [f"d{i}.example.com" for i in range(500)] + ["d0.example.com"]
        )
        parsed_dup = parse_match_text(duplicates_do_not_count, True)
        self.assertEqual(parsed_dup["entries_total"], 500)
        self.assertEqual(parsed_dup["duplicate_total"], 1)


class ZoneDirectoryMatchApiTest(unittest.TestCase):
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

    def commit(self, account: str, zones: list[dict[str, Any]]) -> None:
        store = deps.get_zone_directory_manager().store
        store.commit_snapshot(
            config_account(account),
            zones,
            synced_at="2026-12-25T08:00:00+00:00",
            last_attempt_at="2026-12-25T08:00:00+00:00",
        )

    def post_match(
        self,
        text: str,
        *,
        scope: str = "all",
        account: str = "",
        normalize: bool = True,
    ) -> Any:
        return self.client.post(
            "/api/v1/zones/directory/match",
            json={
                "scope": scope,
                "account": account,
                "text": text,
                "normalize": normalize,
            },
        )

    def test_all_scope_match_order_counts_missing_and_read_only(self) -> None:
        self.commit(
            "t1",
            [
                zone("z1", "example.com", "active", ["ns1.example.com"]),
                zone("z2", "shared.example.com", "pending"),
            ],
        )
        self.commit(
            "t2",
            [
                zone("z3", "example.com", "moved", []),
                zone("z4", "only-t2.example.net"),
            ],
        )
        before_directory = self.client.get("/api/v1/zones/directory").json()
        before_rows = db.load_zone_directory_rows()

        response = self.post_match(
            "# 注释\n"
            "https://www.Example.com/path\n"
            "EXAMPLE.COM\n"
            "shared.example.com\n"
            "missing.example.org\n"
            "not a domain\n"
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        ZoneDirectoryMatchResponse.model_validate(body)
        self.assertEqual(body["revision"], before_directory["revision"])
        self.assertEqual(body["scope"], "all")
        self.assertEqual(body["account"], "")
        self.assertTrue(body["normalize"])
        self.assertEqual(body["accounts_total"], 2)
        self.assertEqual(body["accounts_cached_total"], 2)
        self.assertEqual(body["unsynced_accounts"], [])
        self.assertEqual(body["entries_total"], 3)
        self.assertEqual(body["account_entries_total"], 0)
        self.assertEqual(body["duplicate_total"], 1)
        self.assertEqual(body["invalid_total"], 1)
        self.assertEqual(
            body["invalid_items"],
            [{"line": 6, "raw": "not a domain", "reason": "域名格式无效"}],
        )
        self.assertEqual(body["matched_entries_total"], 2)
        self.assertEqual(body["matched_total"], 3)
        self.assertEqual(
            [(item["account"], item["name"], item["id"]) for item in body["items"]],
            [
                ("t1", "example.com", "z1"),
                ("t1", "shared.example.com", "z2"),
                ("t2", "example.com", "z3"),
            ],
        )
        self.assertEqual(
            body["items"][0]["name_servers"], ["ns1.example.com"]
        )
        self.assertEqual(body["items"][2]["name_servers"], [])
        self.assertEqual(
            [item["synced_at"] for item in body["items"]],
            ["2026-12-25T08:00:00+00:00"] * 3,
        )
        self.assertEqual(
            body["missing"],
            [
                {
                    "account": "",
                    "zone": "missing.example.org",
                    "reason": "not_found",
                }
            ],
        )
        after_directory = self.client.get("/api/v1/zones/directory").json()
        self.assertEqual(after_directory["revision"], before_directory["revision"])
        self.assertEqual(db.load_zone_directory_rows(), before_rows)

    def test_account_scope_canonicalizes_name_and_restricts_account_column(self) -> None:
        self.commit(
            "t1",
            [
                zone("z1", "one.example.com"),
                zone("z2", "dup.example.com", "pending"),
            ],
        )
        self.commit("t2", [zone("z3", "dup.example.com")])

        response = self.post_match(
            "account,zone,extra\n"
            ",one.example.com,x\n"
            "t2,dup.example.com,x\n"
            "T1,dup.example.com,x\n"
            "ghost,dup.example.com,x\n",
            scope="account",
            account="T1",
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        ZoneDirectoryMatchResponse.model_validate(body)
        self.assertEqual(body["scope"], "account")
        self.assertEqual(body["account"], "t1")
        self.assertEqual(body["accounts_total"], 1)
        self.assertEqual(body["accounts_cached_total"], 1)
        self.assertEqual(body["entries_total"], 4)
        self.assertEqual(body["account_entries_total"], 3)
        self.assertEqual(body["matched_entries_total"], 2)
        self.assertEqual(body["matched_total"], 2)
        self.assertEqual(
            [(item["account"], item["name"]) for item in body["items"]],
            [("t1", "dup.example.com"), ("t1", "one.example.com")],
        )
        self.assertEqual(
            body["missing"],
            [
                {
                    "account": "t2",
                    "zone": "dup.example.com",
                    "reason": "out_of_scope",
                },
                {
                    "account": "ghost",
                    "zone": "dup.example.com",
                    "reason": "unknown_account",
                },
            ],
        )

    def test_normalize_false_requires_exact_raw_match(self) -> None:
        self.commit("t1", [zone("z1", "example.com")])
        self.commit("t2", [zone("z2", "other.example.com")])
        text = "https://www.example.com\nExample.com\nexample.com\n"
        raw_response = self.post_match(text, normalize=False)
        self.assertEqual(raw_response.status_code, 200, raw_response.text)
        raw_body = raw_response.json()
        self.assertFalse(raw_body["normalize"])
        self.assertEqual(raw_body["entries_total"], 3)
        self.assertEqual(raw_body["matched_entries_total"], 1)
        self.assertEqual(raw_body["matched_total"], 1)
        self.assertEqual(raw_body["items"][0]["name"], "example.com")
        self.assertEqual(
            [item["zone"] for item in raw_body["missing"]],
            ["https://www.example.com", "Example.com"],
        )
        self.assertTrue(
            all(item["reason"] == "not_found" for item in raw_body["missing"])
        )

        normalized_response = self.post_match(text, normalize=True)
        self.assertEqual(normalized_response.status_code, 200, normalized_response.text)
        normalized_body = normalized_response.json()
        self.assertTrue(normalized_body["normalize"])
        self.assertEqual(normalized_body["entries_total"], 1)
        self.assertEqual(normalized_body["duplicate_total"], 2)
        self.assertEqual(normalized_body["matched_total"], 1)
        self.assertEqual(normalized_body["missing"], [])

    def test_unsynced_accounts_and_account_unsynced_reason(self) -> None:
        self.commit("t1", [zone("z1", "one.example.com")])
        response = self.post_match(
            "account,zone\n"
            ",one.example.com\n"
            ",other.example.com\n"
            "t2,one.example.com\n"
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["accounts_total"], 2)
        self.assertEqual(body["accounts_cached_total"], 1)
        self.assertEqual(body["unsynced_accounts"], ["t2"])
        self.assertEqual(body["matched_entries_total"], 1)
        self.assertEqual(body["matched_total"], 1)
        self.assertEqual(
            body["missing"],
            [
                {
                    "account": "",
                    "zone": "other.example.com",
                    "reason": "account_unsynced",
                },
                {
                    "account": "t2",
                    "zone": "one.example.com",
                    "reason": "account_unsynced",
                },
            ],
        )

        single = self.post_match(
            "one.example.com\nother.example.com\n",
            scope="account",
            account="t1",
        )
        self.assertEqual(single.status_code, 200, single.text)
        single_body = single.json()
        self.assertEqual(single_body["accounts_total"], 1)
        self.assertEqual(single_body["unsynced_accounts"], [])
        self.assertEqual(
            single_body["missing"],
            [
                {
                    "account": "",
                    "zone": "other.example.com",
                    "reason": "not_found",
                }
            ],
        )

    def test_no_cached_accounts_all_missing_are_account_unsynced(self) -> None:
        response = self.post_match("example.com\n")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["accounts_total"], 2)
        self.assertEqual(body["accounts_cached_total"], 0)
        self.assertEqual(body["unsynced_accounts"], ["t1", "t2"])
        self.assertEqual(body["matched_total"], 0)
        self.assertEqual(body["items"], [])
        self.assertEqual(
            body["missing"],
            [
                {
                    "account": "",
                    "zone": "example.com",
                    "reason": "account_unsynced",
                }
            ],
        )

    def test_validation_and_error_responses(self) -> None:
        self.commit("t1", [zone("z1", "example.com")])
        cases = [
            ("", "请提供域名清单"),
            ("   \n", "请提供域名清单"),
            ("# comment\nnot a domain\n", "清单中没有有效域名"),
        ]
        for text, detail in cases:
            response = self.post_match(text)
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(response.json()["detail"], detail)

        oversized = "a" * (2 * 1024 * 1024 + 1)
        response = self.post_match(oversized)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "清单内容过大（上限 2MB）")

        too_many = "\n".join(f"d{i}.example.com" for i in range(501))
        response = self.post_match(too_many)
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "清单条目超出上限（最多 500 条）")

        response = self.post_match("example.com\n", scope="account")
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "请选择账号")

        response = self.post_match("example.com\n", scope="account", account="ghost")
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "未知账号: ghost")

        response = self.client.post(
            "/api/v1/zones/directory/match", json={"scope": "all"}
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIsInstance(response.json()["detail"], str)
        self.assertIn("请求参数格式错误", response.json()["detail"])

        response = self.client.post(
            "/api/v1/zones/directory/match",
            json={"scope": "bad", "text": "example.com"},
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIsInstance(response.json()["detail"], str)

    def test_500_valid_entries_accepted(self) -> None:
        self.commit("t1", [zone("z1", "d0.example.com")])
        text = "\n".join(f"d{i}.example.com" for i in range(500))
        response = self.post_match(text)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        ZoneDirectoryMatchResponse.model_validate(body)
        self.assertEqual(body["entries_total"], 500)
        self.assertEqual(body["matched_entries_total"], 1)
        self.assertEqual(body["matched_total"], 1)
        self.assertEqual(body["items"][0]["name"], "d0.example.com")

    def test_account_config_failures(self) -> None:
        with mock.patch(
            "webui.backend.deps.get_accounts",
            side_effect=engine_adapter.EngineError("配置读取失败"),
        ):
            response = self.post_match("example.com\n")
            self.assertEqual(response.status_code, 502, response.text)
            self.assertIn("配置读取失败", response.json()["detail"])
        with mock.patch("webui.backend.deps.get_accounts", return_value=[]):
            response = self.post_match("example.com\n")
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(response.json()["detail"], "当前没有可用账号")

    def test_service_validation_rejects_scope_without_accounts(self) -> None:
        store = deps.get_zone_directory_manager().store
        with self.assertRaisesRegex(InvalidInputError, "当前没有可用账号"):
            match_directory_text(
                "example.com\n",
                scope="all",
                accounts=[],
                store=store,
            )
        with self.assertRaisesRegex(InvalidInputError, "请选择账号"):
            match_directory_text(
                "example.com\n",
                scope="account",
                account=" ",
                accounts=[config_account("t1")],
                store=store,
            )


if __name__ == "__main__":
    unittest.main()
