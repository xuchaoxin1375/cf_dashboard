# -*- coding: utf-8 -*-
"""邮箱转发路由契约测试：目标地址、域名设置、catch-all 与命名规则。"""

from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from typing import Any, Optional
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'


def make_client(config_json: str = CONFIG_JSON):
    tmp = tempfile.mkdtemp(prefix="cf_web_email_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write(config_json)
    deps.configure(cfg)
    app = create_app("")
    from fastapi.testclient import TestClient

    return TestClient(app)


class FakeUpdater:
    """只实现邮箱转发服务用到的引擎方法。"""

    account_name = "t1"

    def __init__(self) -> None:
        self.addresses: list[dict[str, Any]] = [
            {
                "id": "a1",
                "email": "owner@example.com",
                "verified": "2026-11-16T00:00:00Z",
                "created": "",
                "modified": "",
            },
            {
                "id": "a2",
                "email": "pending@example.net",
                "verified": None,
                "created": "",
                "modified": "",
            },
        ]
        self.zone_state = "active"
        self.mx_records: list[dict[str, Any]] = [
            {
                "name": "example.com",
                "content": "route1.mx.cloudflare.net",
                "priority": 10,
            }
        ]
        self.settings: dict[str, Any] = {
            "enabled": True,
            "status": "ready",
            "support_subaddress": False,
        }
        self.catch_all: dict[str, Any] = {
            "enabled": True,
            "name": "catch-all",
            "actions": [{"type": "forward", "value": ["owner@example.com"]}],
        }
        self.rules: list[dict[str, Any]] = [
            {
                "id": "r1",
                "name": "forward support@example.com to owner@example.com",
                "enabled": True,
                "matchers": [
                    {
                        "type": "literal",
                        "field": "to",
                        "value": "support@example.com",
                    }
                ],
                "actions": [
                    {"type": "forward", "value": ["owner@example.com"]}
                ],
                "source": "api",
                "priority": 1,
            },
            {
                "id": "r2",
                "name": "wrangler rule",
                "enabled": True,
                "matchers": [
                    {
                        "type": "literal",
                        "field": "to",
                        "value": "wrangler@example.com",
                    }
                ],
                "actions": [
                    {"type": "forward", "value": ["owner@example.com"]}
                ],
                "source": "wrangler",
                "priority": 2,
            },
            {
                "id": "r3",
                "name": "drop rule",
                "enabled": True,
                "matchers": [
                    {
                        "type": "literal",
                        "field": "to",
                        "value": "drop@example.com",
                    }
                ],
                "actions": [{"type": "drop"}],
                "source": "api",
                "priority": 3,
            },
            {
                "id": "r4",
                "name": "non literal rule",
                "enabled": False,
                "matchers": [{"type": "all"}],
                "actions": [
                    {"type": "forward", "value": ["owner@example.com"]}
                ],
                "source": "api",
                "priority": 4,
            },
        ]
        self.created_addresses: list[str] = []
        self.configured: list[tuple[str, str, str]] = []
        self.catch_all_calls: list[dict[str, Any]] = []
        self.settings_calls: list[dict[str, Any]] = []
        self.disabled_zones: list[str] = []
        self.rule_create_calls: list[dict[str, Any]] = []
        self.rule_update_calls: list[dict[str, Any]] = []
        self.rule_delete_calls: list[tuple[str, str]] = []
        self.auto_verify_created = False
        self.fail_settings = False
        self.fail_catch_all = False
        self.fail_rules = False
        self.fail_required = False

    def get_account_id(self) -> str:
        return "acc1"

    def api_request(
        self,
        method: str,
        path: str,
        params: Optional[dict[str, Any]] = None,
        json: Any = None,
    ) -> dict[str, Any]:
        if method == "GET" and path.endswith("/email/routing/addresses"):
            return {"result": copy.deepcopy(self.addresses)}
        if method == "GET" and path.endswith("/email/routing/rules/catch_all"):
            if self.fail_catch_all:
                raise Exception("catch-all boom")
            return {"result": copy.deepcopy(self.catch_all)}
        raise AssertionError(f"未模拟: {method} {path}")

    def create_email_routing_address(self, email: str) -> dict[str, Any]:
        self.created_addresses.append(email)
        self.addresses.append(
            {
                "id": f"a{len(self.addresses) + 1}",
                "email": email,
                "verified": (
                    "2026-11-20T00:00:00Z" if self.auto_verify_created else None
                ),
                "created": "",
                "modified": "",
            }
        )
        return {}

    def get_zone(self, zone_id: str) -> dict[str, Any]:
        return {
            "result": {
                "id": zone_id,
                "name": "example.com",
                "status": self.zone_state,
            }
        }

    def get_email_routing_settings(
        self, zone_id: str, *, raise_errors: bool = False
    ) -> dict[str, Any]:
        if self.fail_settings:
            if raise_errors:
                raise Exception("settings boom")
            return {}
        return copy.deepcopy(self.settings)

    def get_email_routing_required_records(
        self, zone_id: str
    ) -> list[dict[str, Any]]:
        if self.fail_required:
            raise Exception("required records boom")
        return [
            {
                "type": "MX",
                "name": "example.com",
                "content": "route1.mx.cloudflare.net",
                "priority": 10,
            }
        ]

    def get_dns_records(self, zone_id: str, record_type: str) -> list[dict[str, Any]]:
        return copy.deepcopy(self.mx_records)

    def configure_email_routing(
        self, zone_id: str, zone_name: str, email: str
    ) -> tuple[str, str, list[str]]:
        self.configured.append((zone_id, zone_name, email))
        return "ok", f"邮箱转发已配置到 {email}", ["MX example.com: ok"]

    def set_email_routing_catch_all(
        self,
        zone_id: str,
        *,
        enabled: bool = True,
        forward_email: Optional[str] = None,
        name: str = "",
    ) -> dict[str, Any]:
        self.catch_all_calls.append(
            {"enabled": enabled, "forward_email": forward_email, "name": name}
        )
        if forward_email:
            actions = [{"type": "forward", "value": [forward_email]}]
        else:
            existing = copy.deepcopy(self.catch_all.get("actions") or [])
            actions = existing or [{"type": "drop"}]
        self.catch_all = {
            "enabled": bool(enabled),
            "name": name
            or str(self.catch_all.get("name") or f"catch-all-{zone_id}"),
            "actions": actions,
        }
        return {"result": copy.deepcopy(self.catch_all)}

    def update_email_routing_settings(
        self, zone_id: str, *, support_subaddress: Optional[bool] = None
    ) -> dict[str, Any]:
        self.settings_calls.append({"support_subaddress": support_subaddress})
        if support_subaddress is not None:
            self.settings["support_subaddress"] = bool(support_subaddress)
        return {"result": copy.deepcopy(self.settings)}

    def disable_email_routing(self, zone_id: str) -> dict[str, Any]:
        self.disabled_zones.append(zone_id)
        self.settings["enabled"] = False
        return {"result": copy.deepcopy(self.settings)}

    def list_email_routing_rules(
        self, zone_id: str, enabled: Optional[bool] = None
    ) -> list[dict[str, Any]]:
        if self.fail_rules:
            raise Exception("rules boom")
        return copy.deepcopy(self.rules)

    def create_email_routing_rule(
        self,
        zone_id: str,
        address: str,
        *,
        forward_email: str,
        name: str = "",
        enabled: bool = True,
        priority: Optional[int] = None,
    ) -> dict[str, Any]:
        self.rule_create_calls.append(
            {
                "address": address,
                "forward_email": forward_email,
                "name": name,
                "enabled": enabled,
            }
        )
        rule = {
            "id": f"r{len(self.rules) + 1}",
            "name": name or f"forward {address} to {forward_email}",
            "enabled": bool(enabled),
            "matchers": [
                {
                    "type": "literal",
                    "field": "to",
                    "value": address,
                }
            ],
            "actions": [{"type": "forward", "value": [forward_email]}],
            "source": "api",
            "priority": None,
        }
        self.rules.append(rule)
        return {"result": copy.deepcopy(rule)}

    def update_email_routing_rule(
        self,
        zone_id: str,
        rule_id: str,
        *,
        enabled: Optional[bool] = None,
        address: Optional[str] = None,
        forward_email: Optional[str] = None,
    ) -> dict[str, Any]:
        self.rule_update_calls.append(
            {
                "rule_id": rule_id,
                "enabled": enabled,
                "address": address,
                "forward_email": forward_email,
            }
        )
        current = next(
            (item for item in self.rules if item.get("id") == rule_id), None
        )
        if current is None:
            raise Exception("rule not found")
        if enabled is not None:
            current["enabled"] = bool(enabled)
        if address is not None:
            for matcher in current.get("matchers") or []:
                if isinstance(matcher, dict) and matcher.get("type") == "literal":
                    matcher["value"] = address
                    break
        if forward_email is not None:
            for action in current.get("actions") or []:
                if isinstance(action, dict) and action.get("type") == "forward":
                    action["value"] = [forward_email]
                    break
        return {"result": copy.deepcopy(current)}

    def delete_email_routing_rule(
        self, zone_id: str, rule_id: str
    ) -> dict[str, Any]:
        self.rule_delete_calls.append((zone_id, rule_id))
        self.rules = [item for item in self.rules if item.get("id") != rule_id]
        return {"result": {"id": rule_id}}


class EmailRoutingContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client()

    def setUp(self):
        self.updater = FakeUpdater()
        self.patches = [
            patch(
                "webui.backend.engine_adapter.build_updater",
                return_value=self.updater,
            ),
            patch(
                "webui.backend.services.zones.get_zones",
                return_value=[{"id": "z1", "name": "example.com", "status": "active"}],
            ),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()

    def test_addresses_and_target(self):
        body = self.c.get(
            "/api/v1/email-routing/addresses",
            params={"account": "t1", "email": "OWNER@example.com"},
        ).json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["account_email"], "")
        self.assertTrue(body["target"]["verified"])
        self.assertEqual(body["target"]["email"], "owner@example.com")

    def test_addresses_returns_configured_account_email(self):
        client = make_client(
            '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890",'
            '"cf_account_email":"Owner@Example.com"}}}'
        )
        body = client.get(
            "/api/v1/email-routing/addresses",
            params={"account": "t1"},
        ).json()
        self.assertEqual(body["account_email"], "owner@example.com")

    def test_unknown_account_400(self):
        r = self.c.get("/api/v1/email-routing/addresses", params={"account": "no-such"})
        self.assertEqual(r.status_code, 400)

    def test_status_reports_catch_all_and_mx(self):
        body = self.c.get(
            "/api/v1/email-routing/status",
            params={"account": "t1", "zone": "example.com"},
        ).json()
        self.assertEqual(body["zone_status"], "active")
        self.assertTrue(body["routing_enabled"])
        self.assertEqual(body["settings_status"], "ready")
        self.assertFalse(body["support_subaddress"])
        self.assertEqual(body["settings_error"], "")
        self.assertEqual(body["catch_all_error"], "")
        self.assertEqual(body["rules_error"], "")
        self.assertTrue(body["catch_all"]["enabled"])
        self.assertEqual(body["catch_all"]["forward_to"], ["owner@example.com"])
        self.assertEqual(body["catch_all"]["action_type"], "forward")
        self.assertEqual(body["non_cloudflare_mx"], [])
        self.assertEqual(body["required_records"][0]["type"], "MX")

    def test_status_rules_include_read_only_reasons(self):
        body = self.c.get(
            "/api/v1/email-routing/status",
            params={"account": "t1", "zone": "example.com"},
        ).json()
        rules = {item["id"]: item for item in body["rules"]}
        self.assertEqual(len(rules), 4)
        self.assertTrue(rules["r1"]["editable"])
        self.assertEqual(rules["r1"]["address"], "support@example.com")
        self.assertEqual(rules["r1"]["forward_to"], ["owner@example.com"])
        self.assertEqual(rules["r1"]["matcher_type"], "literal")
        self.assertEqual(rules["r1"]["action_type"], "forward")
        self.assertEqual(rules["r1"]["source"], "api")
        self.assertEqual(rules["r1"]["priority"], 1)
        self.assertEqual(rules["r1"]["read_only_reason"], "")
        self.assertFalse(rules["r2"]["editable"])
        self.assertIn("Wrangler", rules["r2"]["read_only_reason"])
        self.assertFalse(rules["r3"]["editable"])
        self.assertIn("Drop", rules["r3"]["read_only_reason"])
        self.assertFalse(rules["r4"]["editable"])
        self.assertIn("literal", rules["r4"]["read_only_reason"])

    def test_status_partial_errors_preserve_remaining_fields(self):
        self.updater.fail_settings = True
        self.updater.fail_catch_all = True
        self.updater.fail_rules = True
        self.updater.fail_required = True
        response = self.c.get(
            "/api/v1/email-routing/status",
            params={"account": "t1", "zone": "example.com"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertFalse(body["routing_enabled"])
        self.assertFalse(body["support_subaddress"])
        self.assertIn("settings boom", body["settings_error"])
        self.assertIn("catch-all boom", body["catch_all_error"])
        self.assertIn("rules boom", body["rules_error"])
        self.assertIn("required records boom", body["records_error"])
        self.assertEqual(body["catch_all"]["forward_to"], [])
        self.assertEqual(body["catch_all"]["action_type"], "")
        self.assertEqual(body["rules"], [])
        self.assertEqual(body["zone_status"], "active")
        self.assertEqual(body["mx_records"][0]["content"], "route1.mx.cloudflare.net")

    def test_status_flags_non_cloudflare_mx(self):
        self.updater.mx_records = [
            {"name": "example.com", "content": "mx.google.com", "priority": 1}
        ]
        body = self.c.get(
            "/api/v1/email-routing/status",
            params={"account": "t1", "zone": "example.com"},
        ).json()
        self.assertEqual(body["non_cloudflare_mx"], ["mx.google.com"])

    def test_status_unknown_zone_404(self):
        r = self.c.get(
            "/api/v1/email-routing/status",
            params={"account": "t1", "zone": "missing.example"},
        )
        self.assertEqual(r.status_code, 404)

    def test_add_existing_verified_address(self):
        body = self.c.post(
            "/api/v1/email-routing/addresses",
            json={"account": "t1", "email": "owner@example.com"},
        ).json()
        self.assertTrue(body["found"])
        self.assertTrue(body["verified"])
        self.assertFalse(body["created"])
        self.assertEqual(self.updater.created_addresses, [])

    def test_add_new_address_triggers_verification(self):
        body = self.c.post(
            "/api/v1/email-routing/addresses",
            json={"account": "t1", "email": "new@example.com"},
        ).json()
        self.assertTrue(body["found"])
        self.assertFalse(body["verified"])
        self.assertTrue(body["created"])
        self.assertIn("new@example.com", self.updater.created_addresses)

    def test_add_new_address_auto_verified_by_cloudflare(self):
        self.updater.auto_verify_created = True
        body = self.c.post(
            "/api/v1/email-routing/addresses",
            json={"account": "t1", "email": "owner2@example.com"},
        ).json()
        self.assertTrue(body["found"])
        self.assertTrue(body["verified"])
        self.assertTrue(body["created"])
        self.assertIn("owner2@example.com", self.updater.created_addresses)

    def test_add_invalid_email_400(self):
        r = self.c.post(
            "/api/v1/email-routing/addresses",
            json={"account": "t1", "email": "not-an-email"},
        )
        self.assertEqual(r.status_code, 400)

    def test_complete_requires_verified_address(self):
        r = self.c.post(
            "/api/v1/email-routing/complete",
            json={
                "account": "t1",
                "zone": "example.com",
                "email": "pending@example.net",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("尚未验证", r.json()["detail"])

    def test_complete_requires_active_zone(self):
        self.updater.zone_state = "pending"
        r = self.c.post(
            "/api/v1/email-routing/complete",
            json={
                "account": "t1",
                "zone": "example.com",
                "email": "owner@example.com",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("active", r.json()["detail"])

    def test_complete_sets_catch_all(self):
        body = self.c.post(
            "/api/v1/email-routing/complete",
            json={
                "account": "t1",
                "zone": "example.com",
                "email": "owner@example.com",
            },
        ).json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["zone"], "example.com")
        self.assertEqual(
            self.updater.configured,
            [("z1", "example.com", "owner@example.com")],
        )

    def test_disable_idempotent_when_not_enabled(self):
        self.updater.settings["enabled"] = False
        with patch("webui.backend.services.records.invalidate") as invalidate:
            body = self.c.post(
                "/api/v1/email-routing/disable",
                json={"account": "t1", "zone": "example.com"},
            ).json()
        self.assertFalse(body["changed"])
        self.assertEqual(self.updater.disabled_zones, [])
        invalidate.assert_not_called()

    def test_disable_enabled_invalidates_records_cache(self):
        with patch("webui.backend.services.records.invalidate") as invalidate:
            body = self.c.post(
                "/api/v1/email-routing/disable",
                json={"account": "t1", "zone": "example.com"},
            ).json()
        self.assertTrue(body["changed"])
        self.assertEqual(body["zone"], "example.com")
        self.assertEqual(self.updater.disabled_zones, ["z1"])
        invalidate.assert_called_once()
        self.assertEqual(invalidate.call_args.args[1], "z1")

    def test_disable_settings_failure_502_without_disable(self):
        self.updater.fail_settings = True
        r = self.c.post(
            "/api/v1/email-routing/disable",
            json={"account": "t1", "zone": "example.com"},
        )
        self.assertEqual(r.status_code, 502)
        self.assertIn("settings boom", r.json()["detail"])
        self.assertEqual(self.updater.disabled_zones, [])

    def test_update_settings_only_support_subaddress(self):
        response = self.c.put(
            "/api/v1/email-routing/settings",
            json={
                "account": "t1",
                "zone": "example.com",
                "support_subaddress": True,
                "enabled": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["support_subaddress"])
        self.assertTrue(body["enabled"])
        self.assertEqual(body["settings_status"], "ready")
        self.assertEqual(
            self.updater.settings_calls, [{"support_subaddress": True}]
        )

    def test_update_settings_422_detail_is_string(self):
        r = self.c.put(
            "/api/v1/email-routing/settings",
            json={"account": "t1", "zone": "example.com"},
        )
        self.assertEqual(r.status_code, 422)
        self.assertIsInstance(r.json()["detail"], str)

    def test_catch_all_enable_requires_verified_target(self):
        for email, expected in (
            ("pending@example.net", "尚未验证"),
            ("missing@example.com", "尚未添加"),
            ("not-an-email", "格式不正确"),
        ):
            r = self.c.put(
                "/api/v1/email-routing/catch-all",
                json={
                    "account": "t1",
                    "zone": "example.com",
                    "enabled": True,
                    "email": email,
                },
            )
            self.assertEqual(r.status_code, 400)
            self.assertIn(expected, r.json()["detail"])
        self.assertEqual(self.updater.catch_all_calls, [])

    def test_catch_all_enable_and_disable_preserves_action(self):
        enabled = self.c.put(
            "/api/v1/email-routing/catch-all",
            json={
                "account": "t1",
                "zone": "example.com",
                "enabled": True,
                "email": "OWNER@example.com",
            },
        ).json()
        self.assertTrue(enabled["catch_all"]["enabled"])
        self.assertEqual(enabled["catch_all"]["forward_to"], ["owner@example.com"])
        self.assertEqual(enabled["catch_all"]["action_type"], "forward")
        self.assertEqual(self.updater.catch_all_calls[0]["forward_email"], "owner@example.com")

        disabled = self.c.put(
            "/api/v1/email-routing/catch-all",
            json={
                "account": "t1",
                "zone": "example.com",
                "enabled": False,
            },
        ).json()
        self.assertFalse(disabled["catch_all"]["enabled"])
        self.assertEqual(disabled["catch_all"]["forward_to"], ["owner@example.com"])
        self.assertIsNone(self.updater.catch_all_calls[1]["forward_email"])

    def test_catch_all_disable_preserves_drop_action(self):
        self.updater.catch_all = {
            "enabled": True,
            "name": "drop-catch-all",
            "actions": [{"type": "drop"}],
        }
        body = self.c.put(
            "/api/v1/email-routing/catch-all",
            json={"account": "t1", "zone": "example.com", "enabled": False},
        ).json()
        self.assertFalse(body["catch_all"]["enabled"])
        self.assertEqual(body["catch_all"]["action_type"], "drop")
        self.assertEqual(body["catch_all"]["forward_to"], [])
        self.assertEqual(self.updater.catch_all["name"], "drop-catch-all")

    def test_create_rule_normalizes_address_and_target(self):
        body = self.c.post(
            "/api/v1/email-routing/rules",
            json={
                "account": "t1",
                "zone": "example.com",
                "address": "Sales",
                "forward_to": "OWNER@example.com",
            },
        ).json()
        self.assertEqual(body["zone"], "example.com")
        rule = body["rule"]
        self.assertEqual(rule["address"], "sales@example.com")
        self.assertEqual(rule["forward_to"], ["owner@example.com"])
        self.assertTrue(rule["editable"])
        self.assertEqual(rule["source"], "api")
        self.assertEqual(
            rule["name"], "forward sales@example.com to owner@example.com"
        )
        self.assertEqual(self.updater.rule_create_calls[0]["name"], "")
        self.assertTrue(self.updater.rule_create_calls[0]["enabled"])

    def test_create_rule_accepts_subdomain_address(self):
        body = self.c.post(
            "/api/v1/email-routing/rules",
            json={
                "account": "t1",
                "zone": "example.com",
                "address": "vip@sub.example.com",
                "forward_to": "owner@example.com",
                "enabled": False,
                "name": "VIP 转发",
            },
        ).json()
        self.assertEqual(body["rule"]["address"], "vip@sub.example.com")
        self.assertFalse(body["rule"]["enabled"])
        self.assertEqual(
            self.updater.rule_create_calls[0]["name"], "VIP 转发"
        )

    def test_create_rule_rejects_invalid_address_and_target(self):
        cases = [
            (
                {"address": "x@other.com", "forward_to": "owner@example.com"},
                "当前域名或其子域名",
            ),
            (
                {
                    "address": "a" * 64 + "@longsubdomainname.example.com",
                    "forward_to": "owner@example.com",
                },
                "90",
            ),
            (
                {"address": "support@example.com", "forward_to": "owner@example.com"},
                "已存在",
            ),
            (
                {"address": "new@example.com", "forward_to": "pending@example.net"},
                "尚未验证",
            ),
            (
                {"address": "new@example.com", "forward_to": "nobody@example.com"},
                "尚未添加",
            ),
            (
                {"address": "bad address", "forward_to": "owner@example.com"},
                "格式不正确",
            ),
        ]
        for payload, expected in cases:
            r = self.c.post(
                "/api/v1/email-routing/rules",
                json={"account": "t1", "zone": "example.com", **payload},
            )
            self.assertEqual(r.status_code, 400, payload)
            self.assertIn(expected, r.json()["detail"], payload)
        self.assertEqual(self.updater.rule_create_calls, [])

    def test_update_rule_toggles_enabled(self):
        body = self.c.put(
            "/api/v1/email-routing/rules/r1",
            json={
                "account": "t1",
                "zone": "example.com",
                "enabled": False,
            },
        ).json()
        self.assertFalse(body["rule"]["enabled"])
        self.assertEqual(body["rule"]["address"], "support@example.com")
        call = self.updater.rule_update_calls[0]
        self.assertEqual(call["rule_id"], "r1")
        self.assertFalse(call["enabled"])
        self.assertEqual(call["address"], "support@example.com")
        self.assertEqual(call["forward_email"], "owner@example.com")

    def test_update_rule_rejects_no_change(self):
        r = self.c.put(
            "/api/v1/email-routing/rules/r1",
            json={
                "account": "t1",
                "zone": "example.com",
                "enabled": True,
                "address": "support@example.com",
                "forward_to": "owner@example.com",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("没有需要保存的变更", r.json()["detail"])
        self.assertEqual(self.updater.rule_update_calls, [])

    def test_update_rule_rejects_duplicate_address(self):
        r = self.c.put(
            "/api/v1/email-routing/rules/r1",
            json={
                "account": "t1",
                "zone": "example.com",
                "address": "drop@example.com",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("已存在", r.json()["detail"])

    def test_update_rule_rejects_unverified_target(self):
        r = self.c.put(
            "/api/v1/email-routing/rules/r1",
            json={
                "account": "t1",
                "zone": "example.com",
                "forward_to": "pending@example.net",
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("尚未验证", r.json()["detail"])

    def test_update_rule_can_change_address_and_target(self):
        body = self.c.put(
            "/api/v1/email-routing/rules/r1",
            json={
                "account": "t1",
                "zone": "example.com",
                "address": "alias@example.com",
                "forward_to": "owner@example.com",
            },
        ).json()
        self.assertEqual(body["rule"]["address"], "alias@example.com")
        self.assertEqual(body["rule"]["forward_to"], ["owner@example.com"])

    def test_readonly_rules_reject_update_and_delete(self):
        for rule_id, expected in (
            ("r2", "Wrangler"),
            ("r3", "Drop"),
            ("r4", "literal to"),
        ):
            update = self.c.put(
                f"/api/v1/email-routing/rules/{rule_id}",
                json={
                    "account": "t1",
                    "zone": "example.com",
                    "enabled": False,
                },
            )
            self.assertEqual(update.status_code, 400)
            self.assertIn(expected, update.json()["detail"])
            delete = self.c.delete(
                f"/api/v1/email-routing/rules/{rule_id}",
                params={"account": "t1", "zone": "example.com"},
            )
            self.assertEqual(delete.status_code, 400)
            self.assertIn(expected, delete.json()["detail"])
        self.assertEqual(self.updater.rule_update_calls, [])
        self.assertEqual(self.updater.rule_delete_calls, [])

    def test_rule_missing_returns_404(self):
        update = self.c.put(
            "/api/v1/email-routing/rules/nope",
            json={
                "account": "t1",
                "zone": "example.com",
                "enabled": False,
            },
        )
        self.assertEqual(update.status_code, 404)
        delete = self.c.delete(
            "/api/v1/email-routing/rules/nope",
            params={"account": "t1", "zone": "example.com"},
        )
        self.assertEqual(delete.status_code, 404)

    def test_delete_rule_success(self):
        body = self.c.delete(
            "/api/v1/email-routing/rules/r1",
            params={"account": "t1", "zone": "example.com"},
        ).json()
        self.assertTrue(body["deleted"])
        self.assertEqual(body["id"], "r1")
        self.assertEqual(self.updater.rule_delete_calls, [("z1", "r1")])


if __name__ == "__main__":
    unittest.main()
