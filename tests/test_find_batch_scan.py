# -*- coding: utf-8 -*-
"""跨账号批量查找：清单解析、任务状态机、并发、取消、继续与路由契约。"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from threading import Event, Lock
from typing import Any, Callable
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from webui.backend import deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.errors import InvalidInputError  # noqa: E402
from webui.backend.services import find_batch  # noqa: E402
from webui.backend.services.find_batch import (  # noqa: E402
    MAX_FIND_DOMAINS,
    MAX_TEXT_BYTES,
    FindBatchManager,
    FindBatchSnapshot,
    parse_domain_list_text,
    preview_payload,
)

SPEED = {
    "speed": "test",
    "account_workers": 2,
    "request_interval": 0.0,
    "max_retries": 1,
}
TERMINAL = {"done", "partial", "failed", "cancelled"}


def make_result(kind: str, domain: str, account: str) -> dict[str, Any]:
    if kind == "hit":
        return {
            "kind": "hit",
            "zone": domain,
            "zone_id": f"z-{account}-{domain}",
            "status": "active",
            "elapsed_ms": 1,
            "nameservers": ["ns1.example.com", "ns2.example.com"],
        }
    if kind == "error":
        return {
            "kind": "error",
            "error": "token 无 Zone:Read 权限",
            "elapsed_ms": 1,
        }
    if kind == "cancelled":
        return {"kind": "cancelled", "elapsed_ms": 0}
    return {"kind": "miss", "elapsed_ms": 1}


def make_manager(
    behavior: dict[Any, Any] | None = None,
    *,
    log: list[tuple[str, str]] | None = None,
    init_log: list[str] | None = None,
    query_hook: Callable[[str, str, Any], Any] | None = None,
) -> FindBatchManager:
    """构造使用假查询会话的批量查找管理器。"""
    rules = behavior or {}

    class FakeSession:
        def __init__(self, account: dict[str, Any], **kwargs: Any) -> None:
            self.account = (
                account.get("name") or account.get("email") or "unknown"
            )
            self.kwargs = kwargs
            self.stop_event = kwargs.get("stop_event")
            if init_log is not None:
                init_log.append(self.account)

        def query(self, domain: str) -> dict[str, Any]:
            if log is not None:
                log.append((self.account, domain))
            if query_hook is not None:
                value = query_hook(self.account, domain, self)
            else:
                value = rules.get(
                    (self.account, domain),
                    rules.get(self.account, "miss"),
                )
                if callable(value):
                    value = value(domain, self)
            if isinstance(value, dict):
                return value
            return make_result(str(value), domain, self.account)

    return FindBatchManager(session_factory=FakeSession)


def wait_terminal(scan: find_batch.FindBatchScan, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = scan.snapshot()
        if data["status"] in TERMINAL:
            return data
        time.sleep(0.01)
    raise AssertionError(f"扫描未在 {timeout}s 内结束: {scan.snapshot()}")


def assert_batch_invariants(test: unittest.TestCase, data: dict[str, Any]) -> None:
    FindBatchSnapshot.model_validate(data)
    domains = data["domains"]
    test.assertEqual(
        [item["index"] for item in domains], list(range(len(domains)))
    )
    test.assertEqual(data["domains_total"], len(domains))
    test.assertEqual(
        data["total"], data["domains_total"] * data["accounts_total"]
    )
    test.assertEqual(data["checked"], sum(item["checked"] for item in domains))
    test.assertEqual(data["hits"], sum(item["hits"] for item in domains))
    test.assertEqual(data["misses"], sum(item["misses"] for item in domains))
    test.assertEqual(data["failed"], sum(item["failed"] for item in domains))
    test.assertEqual(data["unchecked"], max(0, data["total"] - data["checked"]))
    test.assertEqual(
        data["domains_completed"],
        sum(
            1
            for item in domains
            if item["status"] in {"done", "partial", "failed", "cancelled"}
        ),
    )
    for item in domains:
        test.assertEqual(item["total"], data["accounts_total"])
        test.assertEqual(
            item["checked"], item["hits"] + item["misses"] + item["failed"]
        )
        test.assertEqual(item["hits"], len(item["results"]))
        test.assertEqual(item["misses"], len(item["missed_accounts"]))
        test.assertEqual(item["failed"], len(item["errors"]))
        test.assertEqual(item["unchecked"], item["total"] - item["checked"])
        test.assertEqual(
            item["unchecked"], len(item["unchecked_accounts"])
        )
        test.assertLessEqual(
            set(item["in_flight"]), set(item["unchecked_accounts"])
        )
        test.assertEqual(
            item["complete"],
            item["checked"] >= item["total"]
            and not item["stopped_early"]
            and item["status"] in {"done", "partial", "failed"},
        )
    test.assertLessEqual(
        len(data["in_flight"]), data["params"]["account_workers"]
    )
    test.assertEqual(data["can_cancel"], data["status"] in {"pending", "running"})
    test.assertEqual(
        data["can_continue"],
        data["status"] in TERMINAL and data["unchecked"] > 0,
    )
    test.assertEqual(
        data["complete"],
        data["total"] > 0
        and data["checked"] >= data["total"]
        and not data["stopped_early"]
        and data["status"] in {"done", "partial", "failed"},
    )
    test.assertEqual(data["stopped_early"], any(i["stopped_early"] for i in domains))


class DomainListParseTest(unittest.TestCase):
    def test_plain_text_normalizes_skips_comments_and_dedupes(self):
        parsed = parse_domain_list_text(
            "\ufeff# 注释\n"
            "Example.COM\n"
            "\n"
            "https://www.example.com/path?q=1\n"
            "*.shop.example.net\n"
            "[docs](https://docs.example.org/start)\n"
            "not a domain !!!\n"
        )
        self.assertEqual(
            parsed["domains"],
            ["example.com", "shop.example.net", "docs.example.org"],
        )
        self.assertEqual(parsed["domains_total"], 3)
        self.assertEqual(parsed["duplicate_total"], 1)
        self.assertEqual(parsed["invalid_total"], 1)
        self.assertEqual(parsed["invalid_items"][0]["line"], 7)
        self.assertEqual(parsed["invalid_items"][0]["reason"], "域名格式无效")
        self.assertIn("not a domain", parsed["invalid_items"][0]["raw"])

    def test_csv_domain_and_zone_headers(self):
        for header in ("domain,note", "account,zone,extra"):
            with self.subTest(header=header):
                column = "domain" if header.startswith("domain") else "zone"
                rows = (
                    f"{header}\n"
                    + (
                        "example.com,first\n"
                        if column == "domain"
                        else "a1,example.com,first\n"
                    )
                    + (
                        ",empty\n"
                        if column == "domain"
                        else "a1,,empty\n"
                    )
                    + (
                        "bad domain,x\n"
                        if column == "domain"
                        else "a1,bad domain,x\n"
                    )
                )
                parsed = parse_domain_list_text(rows)
                self.assertEqual(parsed["domains"], ["example.com"])
                self.assertEqual(parsed["invalid_total"], 2)
                reasons = [item["reason"] for item in parsed["invalid_items"]]
                self.assertEqual(reasons, ["缺少域名", "域名格式无效"])
                self.assertEqual(
                    [item["line"] for item in parsed["invalid_items"]], [3, 4]
                )

    def test_subdomain_is_not_truncated_to_root(self):
        parsed = parse_domain_list_text("sub.example.com\n")
        self.assertEqual(parsed["domains"], ["sub.example.com"])

    def test_empty_and_oversized_text(self):
        with self.assertRaisesRegex(InvalidInputError, "请提供域名清单"):
            parse_domain_list_text("  \n")
        comment_only = parse_domain_list_text("# only comment\n")
        self.assertEqual(comment_only["domains_total"], 0)
        self.assertEqual(comment_only["invalid_total"], 0)
        too_large = "a" * (MAX_TEXT_BYTES + 1)
        with self.assertRaisesRegex(InvalidInputError, "清单内容过大"):
            parse_domain_list_text(too_large)

    def test_domain_limit(self):
        lines = [f"d{i}.example.com" for i in range(MAX_FIND_DOMAINS)]
        parsed = parse_domain_list_text("\n".join(lines))
        self.assertEqual(parsed["domains_total"], MAX_FIND_DOMAINS)
        preview = preview_payload(parsed)
        self.assertEqual(len(preview["preview_domains"]), MAX_FIND_DOMAINS)
        with self.assertRaisesRegex(InvalidInputError, "域名数量超出上限"):
            parse_domain_list_text(
                "\n".join(lines + ["overflow.example.com"])
            )

    def test_preview_payload_caps_details(self):
        parsed = parse_domain_list_text(
            "\n".join(f"ok{i}.example.com" for i in range(5))
        )
        payload = preview_payload(parsed)
        self.assertEqual(payload["domains_total"], 5)
        self.assertEqual(payload["duplicate_total"], 0)
        self.assertEqual(payload["invalid_total"], 0)
        self.assertEqual(payload["invalid_items"], [])
        self.assertEqual(
            payload["preview_domains"],
            [f"ok{i}.example.com" for i in range(5)],
        )


class FindBatchScanTest(unittest.TestCase):
    def test_mixed_results_and_snapshot_invariants(self):
        manager = make_manager(
            {
                ("hit", "example.com"): "hit",
                ("miss", "example.com"): "miss",
                ("error", "example.com"): "error",
                ("hit", "shop.example.net"): "miss",
                ("miss", "shop.example.net"): "hit",
                ("error", "shop.example.net"): "miss",
                ("hit", "mix.example.org"): "error",
                ("miss", "mix.example.org"): "error",
                ("error", "mix.example.org"): "error",
            }
        )
        self.addCleanup(manager.shutdown)
        accounts = [
            {"name": "hit"},
            {"name": "miss"},
            {"name": "error"},
        ]
        scan = manager.start(
            ["example.com", "shop.example.net", "mix.example.org"],
            accounts,
            {**SPEED, "account_workers": 3},
            stop_on_first=False,
            duplicate_total=2,
            invalid_total=1,
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "partial")
        self.assertFalse(data["stopped_early"])
        self.assertFalse(data["can_cancel"])
        self.assertFalse(data["can_continue"])
        self.assertTrue(data["complete"])
        self.assertEqual(data["duplicate_total"], 2)
        self.assertEqual(data["invalid_total"], 1)
        self.assertEqual(data["domains_total"], 3)
        self.assertEqual(data["accounts_total"], 3)
        self.assertEqual(data["total"], 9)
        self.assertEqual(data["checked"], 9)
        self.assertEqual(data["hits"], 2)
        self.assertEqual(data["misses"], 3)
        self.assertEqual(data["failed"], 4)
        domains = {item["domain"]: item for item in data["domains"]}
        self.assertEqual(domains["example.com"]["status"], "partial")
        self.assertEqual(domains["example.com"]["hits"], 1)
        self.assertEqual(domains["example.com"]["misses"], 1)
        self.assertEqual(domains["example.com"]["failed"], 1)
        self.assertEqual(domains["shop.example.net"]["status"], "done")
        self.assertEqual(domains["shop.example.net"]["hits"], 1)
        self.assertEqual(domains["shop.example.net"]["misses"], 2)
        self.assertEqual(domains["shop.example.net"]["failed"], 0)
        self.assertEqual(domains["mix.example.org"]["hits"], 0)
        self.assertEqual(domains["mix.example.org"]["misses"], 0)
        self.assertEqual(domains["mix.example.org"]["failed"], 3)
        hit = domains["example.com"]["results"][0]
        self.assertEqual(hit["account"], "hit")
        self.assertEqual(hit["zone_id"], "z-hit-example.com")
        self.assertEqual(
            hit["nameservers"], ["ns1.example.com", "ns2.example.com"]
        )
        self.assertTrue(any(event["level"] == "error" for event in data["events"]))
        self.assertTrue(
            any("查找结束（部分失败）" in event["message"] for event in data["events"])
        )

    def test_all_failed_is_not_reported_as_not_found(self):
        manager = make_manager({"error1": "error", "error2": "error"})
        self.addCleanup(manager.shutdown)
        scan = manager.start(
            ["example.com", "shop.example.net"],
            [{"name": "error1"}, {"name": "error2"}],
            SPEED,
            stop_on_first=False,
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "failed")
        self.assertTrue(data["complete"])
        self.assertEqual(data["hits"], 0)
        self.assertEqual(data["misses"], 0)
        self.assertEqual(data["failed"], 4)
        for item in data["domains"]:
            self.assertEqual(item["status"], "failed")
            self.assertEqual(item["unchecked"], 0)

    def test_stop_on_first_per_domain_and_continue(self):
        manager = make_manager(
            {
                ("hit", "example.com"): "hit",
                ("miss1", "example.com"): "miss",
                ("miss2", "example.com"): "miss",
                "hit": "miss",
                "miss1": "miss",
                "miss2": "miss",
            }
        )
        self.addCleanup(manager.shutdown)
        accounts = [
            {"name": "hit"},
            {"name": "miss1"},
            {"name": "miss2"},
        ]
        scan = manager.start(
            ["example.com", "other.example.net"],
            accounts,
            {**SPEED, "account_workers": 1},
            stop_on_first=True,
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "done")
        self.assertTrue(data["stopped_early"])
        self.assertTrue(data["can_continue"])
        self.assertFalse(data["complete"])
        first = data["domains"][0]
        self.assertTrue(first["stopped_early"])
        self.assertEqual(first["stop_reason"], "first_hit")
        self.assertGreater(first["unchecked"], 0)
        self.assertEqual(first["hits"], 1)
        second = data["domains"][1]
        self.assertFalse(second["stopped_early"])
        self.assertEqual(second["checked"], 3)

        resumed = manager.continue_scan(scan.id, accounts)
        self.assertIs(resumed, scan)
        new_data = wait_terminal(scan)
        assert_batch_invariants(self, new_data)
        self.assertFalse(new_data["stop_on_first"])
        self.assertFalse(new_data["stopped_early"])
        self.assertFalse(new_data["can_continue"])
        self.assertTrue(new_data["complete"])
        first = new_data["domains"][0]
        self.assertEqual(first["status"], "done")
        self.assertFalse(first["stopped_early"])
        self.assertEqual(first["checked"], 3)
        self.assertEqual(first["hits"], 1)
        self.assertEqual(first["misses"], 2)
        self.assertTrue(
            any("继续查找" in event["message"] for event in new_data["events"])
        )

    def test_cancel_preserves_completed_domains_and_continue_resumes_rest(self):
        started = Event()
        blocking = {"enabled": True}

        def hook(account, domain, session):
            if domain == "blocked.example" and blocking["enabled"]:
                started.set()
                if session.stop_event.wait(2):
                    return {"kind": "cancelled", "elapsed_ms": 0}
                return "miss"
            return "miss"

        manager = make_manager(query_hook=hook)
        self.addCleanup(manager.shutdown)
        accounts = [{"name": "a1"}, {"name": "a2"}]
        scan = manager.start(
            ["done.example", "blocked.example"],
            accounts,
            {**SPEED, "account_workers": 1},
            stop_on_first=False,
        )
        self.assertTrue(started.wait(3))
        self.assertTrue(manager.cancel(scan.id))
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "cancelled")
        self.assertEqual(data["domains"][0]["status"], "done")
        self.assertEqual(data["domains"][0]["checked"], 2)
        self.assertEqual(data["domains"][1]["status"], "cancelled")
        self.assertFalse(data["complete"])
        self.assertTrue(data["can_continue"])
        self.assertEqual(data["events"][-1]["level"], "warning")
        self.assertIn("查找已取消", data["events"][-1]["message"])

        blocking["enabled"] = False
        manager.continue_scan(scan.id, accounts)
        new_data = wait_terminal(scan)
        assert_batch_invariants(self, new_data)
        self.assertEqual(new_data["status"], "done")
        self.assertFalse(new_data["can_continue"])
        self.assertEqual(new_data["domains"][0]["status"], "done")
        self.assertEqual(new_data["domains"][1]["status"], "done")
        self.assertEqual(new_data["domains"][1]["checked"], 2)
        self.assertTrue(new_data["complete"])

    def test_cancel_before_worker_start(self):
        scan = find_batch.FindBatchScan(
            id="fb-early",
            domains=["example.com"],
            account_names=["a1"],
        )
        self.assertTrue(scan.cancel())
        scan.start()
        scan.finish(cancelled=True)
        data = scan.snapshot()
        self.assertEqual(data["status"], "cancelled")
        self.assertEqual(data["domains"][0]["status"], "cancelled")
        self.assertFalse(data["complete"])

    def test_account_session_reused_and_concurrency_bounded(self):
        lock = Lock()
        state = {
            "active": 0,
            "max_active": 0,
            "per_account": {},
            "max_per_account": 0,
            "queries": 0,
        }
        init_log: list[str] = []

        def hook(account, domain, session):
            with lock:
                state["active"] += 1
                state["queries"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                per = state["per_account"].get(account, 0) + 1
                state["per_account"][account] = per
                state["max_per_account"] = max(
                    state["max_per_account"], per
                )
            time.sleep(0.02)
            with lock:
                state["active"] -= 1
                state["per_account"][account] -= 1
            return "miss"

        manager = make_manager(query_hook=hook, init_log=init_log)
        self.addCleanup(manager.shutdown)
        accounts = [{"name": f"a{i}"} for i in range(1, 5)]
        domains = [f"d{i}.example.com" for i in range(5)]
        scan = manager.start(
            domains,
            accounts,
            {**SPEED, "account_workers": 2},
            stop_on_first=False,
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "done")
        self.assertEqual(state["queries"], 20)
        self.assertEqual(state["max_active"], 2)
        self.assertEqual(state["max_per_account"], 1)
        self.assertEqual(sorted(init_log), ["a1", "a2", "a3", "a4"])
        self.assertEqual(data["params"]["account_workers"], 2)

    def test_query_failure_is_recorded_per_check(self):
        class BrokenSession:
            def __init__(self, account, **kwargs):
                self.account = account

            def query(self, domain):
                raise RuntimeError("无权读取账号域名")

        manager = FindBatchManager(session_factory=BrokenSession)
        self.addCleanup(manager.shutdown)
        accounts = [{"name": "a1"}, {"name": "a2"}]
        scan = manager.start(
            ["example.com"], accounts, SPEED, stop_on_first=False
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "failed")
        self.assertEqual(data["failed"], 2)
        self.assertEqual(data["domains"][0]["status"], "failed")
        self.assertIn("无权读取账号域名", data["domains"][0]["errors"][0]["error"])

    def test_session_initialization_failure_is_recorded_per_check(self):
        class BrokenInit:
            def __init__(self, account, **kwargs):
                raise RuntimeError("账号配置初始化失败")

        manager = FindBatchManager(session_factory=BrokenInit)
        self.addCleanup(manager.shutdown)
        accounts = [{"name": "a1"}, {"name": "a2"}]
        scan = manager.start(
            ["example.com"], accounts, SPEED, stop_on_first=False
        )
        data = wait_terminal(scan)
        assert_batch_invariants(self, data)
        self.assertEqual(data["status"], "failed")
        self.assertEqual(data["failed"], 2)
        for error in data["domains"][0]["errors"]:
            self.assertIn("账号配置初始化失败", error["error"])

    def test_manager_retains_recent_terminal_scans(self):
        manager = make_manager()
        self.addCleanup(manager.shutdown)
        accounts = [{"name": "a1"}]
        first = manager.start(["first.example.com"], accounts, SPEED)
        wait_terminal(first)
        for index in range(24):
            scan = manager.start(
                [f"d{index}.example.com"], accounts, SPEED
            )
            wait_terminal(scan)
        self.assertIsNone(manager.get(first.id))
        self.assertIsNotNone(manager.get(scan.id))

    def test_continue_validation_messages(self):
        manager = make_manager(
            {("hit", "example.com"): "hit", "miss1": "miss", "miss2": "miss"}
        )
        self.addCleanup(manager.shutdown)
        accounts = [{"name": "hit"}, {"name": "miss1"}]
        scan = manager.start(
            ["example.com"], accounts, {**SPEED, "account_workers": 1}
        )
        wait_terminal(scan)
        self.assertTrue(scan.snapshot()["can_continue"])
        with self.assertRaisesRegex(ValueError, "未找到可继续的账号配置"):
            manager.continue_scan(scan.id, [{"name": "other"}])
        with self.assertRaises(KeyError):
            manager.continue_scan("fb-9999", accounts)

        pending = find_batch.FindBatchScan(
            id="fb-pending",
            domains=["example.com"],
            account_names=["a1"],
        )
        with self.assertRaisesRegex(ValueError, "扫描仍在进行，不能继续"):
            pending.begin_continuation()

        done = manager.start(
            ["other.example.net"],
            accounts,
            {**SPEED, "account_workers": 1},
            stop_on_first=False,
        )
        wait_terminal(done)
        with self.assertRaisesRegex(ValueError, "没有未检查的账号"):
            manager.continue_scan(done.id, accounts)


class FindBatchRouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="cf_web_find_batch_")
        cls.cfg = os.path.join(cls.tmp, "cf_config.json")
        with open(cls.cfg, "w", encoding="utf-8") as handle:
            handle.write(
                '{"accounts":{"hit":{"cf_api_token":"token-1234567890"},'
                '"miss":{"cf_api_token":"token-2234567890"}}}'
            )
        deps.configure(cls.cfg)
        deps.reset_find_manager()
        cls.app = create_app("")

    def setUp(self):
        self.manager = make_manager(
            {
                ("hit", "example.com"): "hit",
                ("miss", "example.com"): "miss",
                ("hit", "shop.example.net"): "miss",
                ("miss", "shop.example.net"): "miss",
            }
        )
        self.patcher = patch(
            "webui.backend.deps.get_find_batch_manager",
            return_value=self.manager,
        )
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.manager.shutdown()

    def _client(self):
        from fastapi.testclient import TestClient

        return TestClient(self.app)

    def _create_and_wait(self, client, payload: dict[str, Any]) -> dict[str, Any]:
        response = client.post("/api/v1/find/batch-scans", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        scan_id = response.json()["scan_id"]
        deadline = time.monotonic() + 5
        data = response.json()
        while data["status"] not in TERMINAL:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.02)
            polled = client.get(f"/api/v1/find/batch-scans/{scan_id}")
            self.assertEqual(polled.status_code, 200)
            data = polled.json()
        return data

    def test_preview_route_and_errors(self):
        client = self._client()
        response = client.post(
            "/api/v1/find/domains-preview",
            content=(
                "# comment\n"
                "example.com\n"
                "https://www.example.com/a\n"
                "not a domain !!!\n"
            ).encode("utf-8"),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["domains_total"], 1)
        self.assertEqual(body["duplicate_total"], 1)
        self.assertEqual(body["invalid_total"], 1)
        self.assertEqual(body["preview_domains"], ["example.com"])
        self.assertEqual(body["invalid_items"][0]["line"], 4)

        empty = client.post("/api/v1/find/domains-preview", content=b"  \n")
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(empty.json()["detail"], "请提供域名清单")

        oversized = client.post(
            "/api/v1/find/domains-preview",
            content=b"a" * (MAX_TEXT_BYTES + 1),
        )
        self.assertEqual(oversized.status_code, 400)
        self.assertEqual(oversized.json()["detail"], "清单内容过大（上限 2MB）")

        too_many = "\n".join(
            f"d{i}.example.com" for i in range(MAX_FIND_DOMAINS + 1)
        )
        limit = client.post(
            "/api/v1/find/domains-preview", content=too_many.encode("utf-8")
        )
        self.assertEqual(limit.status_code, 400)
        self.assertIn("域名数量超出上限", limit.json()["detail"])

    def test_batch_route_progress_and_result(self):
        client = self._client()
        data = self._create_and_wait(
            client,
            {
                "text": "example.com\nshop.example.net\nnot valid !!!\nexample.com\n",
                "speed": "eco",
                "max_retries": 1,
                "stop_on_first": False,
            },
        )
        assert_batch_invariants(self, data)
        self.assertTrue(data["scan_id"].startswith("fb-"))
        self.assertEqual(data["status"], "done")
        self.assertEqual(data["domains_total"], 2)
        self.assertEqual(data["accounts_total"], 2)
        self.assertEqual(data["checked"], 4)
        self.assertEqual(data["hits"], 1)
        self.assertEqual(data["misses"], 3)
        self.assertEqual(data["invalid_total"], 1)
        self.assertEqual(data["duplicate_total"], 1)
        self.assertEqual(data["domains"][0]["results"][0]["account"], "hit")
        self.assertEqual(data["domains"][0]["domain"], "example.com")

    def test_create_validation_errors(self):
        client = self._client()
        no_valid = client.post(
            "/api/v1/find/batch-scans",
            json={"text": "not a domain !!!", "speed": "eco"},
        )
        self.assertEqual(no_valid.status_code, 400)
        self.assertEqual(no_valid.json()["detail"], "清单中没有有效域名")

        bad_speed = client.post(
            "/api/v1/find/batch-scans",
            json={"text": "example.com", "speed": "unknown-speed"},
        )
        self.assertEqual(bad_speed.status_code, 400)
        self.assertIn("不支持的速度档位", bad_speed.json()["detail"])

        invalid_type = client.post(
            "/api/v1/find/batch-scans",
            json={"text": "example.com", "stop_on_first": "maybe"},
        )
        self.assertEqual(invalid_type.status_code, 422)
        self.assertIsInstance(invalid_type.json()["detail"], str)

        with patch(
            "webui.backend.routers.find._accounts_or_502", return_value=[]
        ):
            no_accounts = client.post(
                "/api/v1/find/batch-scans",
                json={"text": "example.com"},
            )
        self.assertEqual(no_accounts.status_code, 400)
        self.assertEqual(no_accounts.json()["detail"], "当前没有可用账号")

    def test_missing_cancel_and_continue_errors(self):
        client = self._client()
        missing = client.get("/api/v1/find/batch-scans/fb-9999")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("扫描不存在", missing.json()["detail"])
        cancel_missing = client.post(
            "/api/v1/find/batch-scans/fb-9999/cancel"
        )
        self.assertEqual(cancel_missing.status_code, 404)
        continue_missing = client.post(
            "/api/v1/find/batch-scans/fb-9999/continue"
        )
        self.assertEqual(continue_missing.status_code, 404)

        done = self._create_and_wait(
            client,
            {"text": "example.com", "stop_on_first": False},
        )
        cancel_done = client.post(
            f"/api/v1/find/batch-scans/{done['scan_id']}/cancel"
        )
        self.assertEqual(cancel_done.status_code, 409)
        self.assertEqual(cancel_done.json()["detail"], "扫描已结束，不能取消")
        continue_done = client.post(
            f"/api/v1/find/batch-scans/{done['scan_id']}/continue"
        )
        self.assertEqual(continue_done.status_code, 409)
        self.assertEqual(continue_done.json()["detail"], "没有未检查的账号")

    def test_stopped_early_route_continue(self):
        client = self._client()

        def hook(account, domain, session):
            if domain == "example.com" and account == "miss":
                time.sleep(0.08)
                return "miss"
            if domain == "example.com" and account == "hit":
                return "hit"
            time.sleep(0.08)
            return "miss"

        manager = make_manager(query_hook=hook)
        self.addCleanup(manager.shutdown)
        with patch(
            "webui.backend.deps.get_find_batch_manager",
            return_value=manager,
        ):
            data = self._create_and_wait(
                client,
                {
                    "text": "example.com\nshop.example.net",
                    "speed": "eco",
                    "max_retries": 1,
                    "stop_on_first": True,
                },
            )
            self.assertTrue(data["can_continue"])
            self.assertTrue(data["stopped_early"])
            self.assertEqual(data["domains"][0]["status"], "done")
            self.assertTrue(data["domains"][0]["stopped_early"])
            self.assertGreater(data["domains"][0]["unchecked"], 0)
            resumed = client.post(
                f"/api/v1/find/batch-scans/{data['scan_id']}/continue"
            )
            self.assertEqual(resumed.status_code, 200)
            scan_id = data["scan_id"]
            deadline = time.monotonic() + 5
            final = resumed.json()
            while final["status"] not in TERMINAL:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
                final = client.get(
                    f"/api/v1/find/batch-scans/{scan_id}"
                ).json()
        assert_batch_invariants(self, final)
        self.assertFalse(final["stop_on_first"])
        self.assertTrue(final["complete"])
        self.assertEqual(final["status"], "done")
        self.assertEqual(final["domains"][0]["checked"], 2)

    def test_reset_find_manager_resets_batch_manager(self):
        manager = deps.get_find_batch_manager()
        self.assertIsNotNone(manager)
        deps.reset_find_manager()
        self.assertIsNone(deps._find_batch_manager)  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
