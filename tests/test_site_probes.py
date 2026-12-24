# -*- coding: utf-8 -*-
"""网站拨测契约与判定矩阵测试：规范化、DoH/HTTP、代理出口、轮次、调度与 API。"""

from __future__ import annotations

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

from webui.backend import db, deps  # noqa: E402
from webui.backend.app import create_app  # noqa: E402
from webui.backend.errors import InvalidInputError  # noqa: E402
from webui.backend.site_probes.checker import (  # noqa: E402
    FetchResult,
    ProbeChecker,
    find_signatures,
)
from webui.backend.site_probes.contracts import (  # noqa: E402
    DnsView,
    HttpStageView,
    ProbeResultView,
    ReasonView,
)
from webui.backend.site_probes.egress import (  # noqa: E402
    EgressSnapshot,
    freeze_egress,
    proxy_availability,
)
from webui.backend.site_probes.manager import SiteProbeManager  # noqa: E402
from webui.backend.site_probes.normalize import (  # noqa: E402
    normalize_host,
    parse_bulk_content,
)
from webui.backend.site_probes.scheduler import SiteProbeScheduler  # noqa: E402

CONFIG_JSON = '{"accounts":{"t1":{"cf_api_token":"secret-token-1234567890"}}}'
NOW = "2026-12-24T00:00:00.000+00:00"


def setup_config() -> str:
    tmp = tempfile.mkdtemp(prefix="cf_site_probe_test_")
    cfg = os.path.join(tmp, "cf_config.json")
    with open(cfg, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_JSON)
    deps.configure(cfg)
    return cfg


def dns_answer(record_type: int, data: str) -> dict[str, Any]:
    return {"name": "example.com", "type": record_type, "TTL": 60, "data": data}


def doh_body(status: int = 0, answers: Optional[list[dict[str, Any]]] = None) -> bytes:
    return json.dumps(
        {"Status": status, "Answer": answers or []}, ensure_ascii=False
    ).encode("utf-8")


def is_doh(url: str) -> bool:
    return "cloudflare-dns.com" in url or "dns.google" in url


class FakeClient:
    def __init__(self, handler: Callable[..., FetchResult]) -> None:
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    def fetch(
        self,
        url: str,
        *,
        params: Optional[dict[str, str]] = None,
        headers: Optional[dict[str, str]] = None,
        proxies: Optional[dict[str, str]] = None,
        timeout: tuple[float, float] = (5.0, 8.0),
    ) -> FetchResult:
        self.calls.append(
            {
                "url": url,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
                "proxies": proxies,
                "timeout": timeout,
            }
        )
        return self.handler(url, params or {}, proxies, timeout)


def ok_fetch(
    url: str,
    params: dict[str, str],
    _proxies: Optional[dict[str, str]],
    _timeout: tuple[float, float],
) -> FetchResult:
    if is_doh(url):
        if params.get("type") == "A":
            return FetchResult(
                status_code=200, url=url, body=doh_body(0, [dns_answer(1, "93.184.216.34")])
            )
        return FetchResult(
            status_code=200,
            url=url,
            body=doh_body(0, [dns_answer(28, "2606:2800:220:1:248:1893:25c8:1946")]),
        )
    if url.endswith("/robots.txt"):
        return FetchResult(status_code=200, url=url, body=b"User-agent: *\nAllow: /")
    if url.endswith("/"):
        return FetchResult(status_code=200, url=url, body=b"<html>ok</html>")
    return FetchResult(error_kind="connection", error="连接失败")


def make_result(
    site_id: int,
    host: str,
    *,
    run_id: str = "",
    trigger: str = "manual",
    egress_mode: str = "direct",
    verdict: str = "ok",
    checked_at: str = NOW,
) -> ProbeResultView:
    return ProbeResultView(
        site_id=site_id,
        host=host,
        run_id=run_id,
        trigger=trigger,  # type: ignore[arg-type]
        egress_mode=egress_mode,  # type: ignore[arg-type]
        checked_at=checked_at,
        verdict=verdict,  # type: ignore[arg-type]
        reasons=(
            [ReasonView(code="test_reason", message="测试异常")]
            if verdict != "ok"
            else []
        ),
        dns=DnsView(
            status="ok" if verdict == "ok" else "nxdomain",
            rcode="NOERROR" if verdict == "ok" else "NXDOMAIN",
            a=["93.184.216.34"] if verdict == "ok" else [],
            provider="cloudflare",
        ),
        robots=HttpStageView(
            skipped=verdict != "ok",
            reachable=verdict == "ok",
            protocol="https" if verdict == "ok" else "",
            status_code=200 if verdict == "ok" else None,
            final_url=f"https://{host}/robots.txt" if verdict == "ok" else "",
            elapsed_ms=10,
        ),
        home=HttpStageView(
            skipped=verdict != "ok",
            reachable=verdict == "ok",
            protocol="https" if verdict == "ok" else "",
            status_code=200 if verdict == "ok" else None,
            final_url=f"https://{host}/" if verdict == "ok" else "",
            elapsed_ms=20,
        ),
    )


class FakeChecker:
    def __init__(
        self,
        egress: EgressSnapshot,
        hook: Optional[
            Callable[[int, str, dict[str, str] | None, EgressSnapshot], ProbeResultView]
        ] = None,
    ) -> None:
        self.egress = egress
        self.hook = hook
        self.calls: list[dict[str, Any]] = []

    def check(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str = "",
        trigger: str = "manual",
        proxies: Optional[dict[str, str]] = None,
    ) -> ProbeResultView:
        self.calls.append(
            {
                "site_id": site_id,
                "host": host,
                "proxies": proxies,
                "run_id": run_id,
                "trigger": trigger,
            }
        )
        if self.hook is not None:
            result = self.hook(site_id, host, proxies, self.egress)
        else:
            result = make_result(
                site_id,
                host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=self.egress.mode,
            )
        return result.model_copy(
            update={
                "run_id": run_id,
                "trigger": trigger,
                "egress_mode": self.egress.mode,
            }
        )


class NormalizeTest(unittest.TestCase):
    def test_normalize_host_variants(self):
        self.assertEqual(normalize_host("Example.COM."), "example.com")
        self.assertEqual(normalize_host("https://WWW.Example.com/path?q=1"), "www.example.com")
        self.assertEqual(normalize_host("example.com:443"), "example.com")
        self.assertEqual(normalize_host("  'https://example.com:80/a'  "), "example.com")
        idn = normalize_host("示例.中国")
        self.assertTrue(idn.startswith("xn--") and "." in idn)
        self.assertEqual(normalize_host("Example.COM."), "example.com")

    def test_normalize_host_rejects_invalid(self):
        for raw in [
            "",
            "localhost",
            "bad host.com",
            "example.com:8443",
            "https://user:pass@example.com/",
            "ftp://example.com/",
            "*.example.com",
            "-bad.example.com",
            "example..com",
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    normalize_host(raw)

    def test_parse_bulk_csv_and_text(self):
        content = (
            "host,note\n"
            "example.com,a\n"
            "https://www.example.com/x,b\n"
            "bad host,c\n"
            "example.com,dup\n"
        )
        result = parse_bulk_content(content)
        self.assertEqual(
            result.hosts, ["example.com", "www.example.com", "example.com"]
        )
        self.assertEqual(len(result.invalid), 1)
        self.assertEqual(result.invalid[0]["index"], 3)
        self.assertIn("bad host", result.invalid[0]["raw"])
        plain = parse_bulk_content("a.example.com\n\nb.example.com\n")
        self.assertEqual(plain.hosts, ["a.example.com", "b.example.com"])
        self.assertEqual(plain.invalid, [])

    def test_parse_bulk_limits_and_empty(self):
        with self.assertRaises(ValueError):
            parse_bulk_content("  \n ")
        with self.assertRaises(ValueError):
            parse_bulk_content("\n".join(f"s{i}.example.com" for i in range(2001)))
        with self.assertRaises(ValueError):
            parse_bulk_content("a" * (2 * 1024 * 1024 + 1))


class EgressTest(unittest.TestCase):
    def test_proxy_availability_and_freeze(self):
        disabled = deps.ProxyConfig(
            enabled=False,
            entries=[deps.ProxyEntry(id="1", url="http://u:p@127.0.0.1:7897", enabled=True)],
        )
        status = proxy_availability(disabled)
        self.assertFalse(status["active"])
        self.assertEqual(status["enabled_count"], 1)
        with self.assertRaises(InvalidInputError):
            freeze_egress("proxy", "cloudflare", disabled)

        empty_enabled = deps.ProxyConfig(enabled=True, entries=[])
        with self.assertRaises(InvalidInputError):
            freeze_egress("proxy", "cloudflare", empty_enabled)

        config = deps.ProxyConfig(
            enabled=True,
            mode="failover",
            entries=[
                deps.ProxyEntry(id="1", url="http://u:p@127.0.0.1:7897", enabled=True),
                deps.ProxyEntry(id="2", url="http://127.0.0.1:7898", enabled=True),
                deps.ProxyEntry(id="3", url="http://127.0.0.1:7899", enabled=False),
            ],
        )
        status = proxy_availability(config)
        self.assertTrue(status["active"])
        self.assertEqual(status["enabled_count"], 2)
        self.assertEqual(status["total"], 3)
        self.assertNotIn("u:p", json.dumps(status))
        snapshot = freeze_egress("proxy", "google", config)
        self.assertEqual(snapshot.mode, "proxy")
        self.assertEqual(snapshot.doh_provider, "google")
        self.assertEqual(
            snapshot.proxies_for(0),
            {"http": "http://u:p@127.0.0.1:7897", "https": "http://u:p@127.0.0.1:7897"},
        )
        self.assertEqual(snapshot.proxies_for(1)["http"], "http://127.0.0.1:7898")  # type: ignore[index]
        self.assertEqual(snapshot.proxies_for(2)["http"], "http://u:p@127.0.0.1:7897")  # type: ignore[index]
        self.assertNotIn("u:p", repr(snapshot))
        direct = freeze_egress("direct", "cloudflare", config)
        self.assertIsNone(direct.proxies_for(0))


class ProbeCheckerTest(unittest.TestCase):
    def make_checker(
        self, handler: Callable[..., FetchResult], provider: str = "cloudflare"
    ) -> tuple[ProbeChecker, FakeClient]:
        egress = EgressSnapshot(mode="direct", proxy_urls=(), doh_provider=provider)  # type: ignore[arg-type]
        client = FakeClient(handler)
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        return checker, client

    def test_ok_site_records_dns_and_http(self):
        checker, client = self.make_checker(ok_fetch)
        result = checker.check(site_id=7, host="example.com", run_id="sp-1")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.site_id, 7)
        self.assertEqual(result.dns.status, "ok")
        self.assertEqual(result.dns.a, ["93.184.216.34"])
        self.assertEqual(result.dns.aaaa, ["2606:2800:220:1:248:1893:25c8:1946"])
        self.assertEqual(result.dns.provider, "cloudflare")
        self.assertFalse(result.dns.fallback_used)
        self.assertTrue(result.robots.reachable)
        self.assertEqual(result.robots.protocol, "https")
        self.assertEqual(result.robots.status_code, 200)
        self.assertEqual(result.home.status_code, 200)
        self.assertEqual(result.reasons, [])
        # 所有请求直连、固定 UA 与预期超时。
        self.assertTrue(all(call["proxies"] is None for call in client.calls))
        self.assertEqual([call["url"] for call in client.calls[:2]], [
            "https://cloudflare-dns.com/dns-query",
            "https://cloudflare-dns.com/dns-query",
        ])
        self.assertEqual(client.calls[2]["timeout"], (5.0, 8.0))
        self.assertEqual(client.calls[3]["timeout"], (10.0, 15.0))
        self.assertIn("CFDashboard-SiteProbe", client.calls[2]["headers"]["User-Agent"])

    def test_dns_nxdomain_and_no_records_suspect_suspended(self):
        def nxdomain(url: str, params: dict[str, str], _p: Any, _t: Any) -> FetchResult:
            return FetchResult(status_code=200, url=url, body=doh_body(3, []))
        checker, client = self.make_checker(nxdomain)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.dns.status, "nxdomain")
        self.assertTrue(result.robots.skipped)
        self.assertTrue(result.home.skipped)
        self.assertEqual(len(client.calls), 2)  # 仅 DoH A/AAAA，未请求站点

        def no_records(url: str, params: dict[str, str], _p: Any, _t: Any) -> FetchResult:
            return FetchResult(status_code=200, url=url, body=doh_body(0, []))
        checker, _ = self.make_checker(no_records)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.dns.status, "no_records")
        self.assertEqual(result.reasons[0].code, "dns_no_records")

    def test_dns_error_rcodes_skip_http(self):
        for status, expected, code in [
            (2, "servfail", "dns_servfail"),
            (5, "refused", "dns_refused"),
            (9, "error", "dns_error"),
        ]:
            with self.subTest(status=status):
                def handler(
                    url: str, params: dict[str, str], _p: Any, _t: Any, status: int = status
                ) -> FetchResult:
                    return FetchResult(
                        status_code=200, url=url, body=doh_body(status, [])
                    )
                checker, client = self.make_checker(handler)
                result = checker.check(site_id=1, host="example.com")
                self.assertEqual(result.verdict, "dns_error")
                self.assertEqual(result.dns.status, expected)
                self.assertEqual(result.reasons[0].code, code)
                self.assertEqual(len(client.calls), 2)

    def test_doh_primary_failure_falls_back_to_backup(self):
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if "cloudflare-dns.com" in url:
                return FetchResult(error_kind="timeout", error="请求超时")
            if "dns.google" in url:
                answers = (
                    [dns_answer(1, "1.2.3.4")]
                    if params.get("type") == "A"
                    else [dns_answer(28, "2001:db8::1")]
                )
                return FetchResult(status_code=200, url=url, body=doh_body(0, answers))
            return ok_fetch(url, params, _p, _t)

        checker, client = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.dns.provider, "google")
        self.assertTrue(result.dns.fallback_used)
        # 主解析器 A 失败后直接切换备用，不再查询主 AAAA；备用查 A 与 AAAA。
        doh_calls = [call for call in client.calls if is_doh(call["url"])]
        self.assertEqual(len(doh_calls), 3)
        self.assertIn("dns.google", doh_calls[1]["url"])
        self.assertEqual(doh_calls[1]["params"]["type"], "A")
        self.assertEqual(doh_calls[2]["params"]["type"], "AAAA")

    def test_doh_both_unavailable_is_probe_error(self):
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return FetchResult(error_kind="connection", error="连接失败")
            return ok_fetch(url, params, _p, _t)

        checker, client = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "probe_error")
        self.assertEqual(result.dns.status, "unavailable")
        self.assertEqual(result.reasons[0].code, "doh_unavailable")
        self.assertTrue(result.robots.skipped)
        self.assertTrue(result.home.skipped)
        # 主解析器 A 失败即切换备用；备用 A 失败即结束，共 2 次 DoH 请求。
        self.assertEqual(len(client.calls), 2)

    def test_https_tls_failure_falls_back_to_http_for_robots_and_home(self):
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            if url.startswith("https://"):
                return FetchResult(error_kind="tls", error="TLS 握手或证书校验失败")
            return FetchResult(status_code=404, url=url, body=b"not found")

        checker, _ = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertTrue(result.robots.reachable)
        self.assertEqual(result.robots.protocol, "http")
        self.assertEqual(result.robots.status_code, 404)
        self.assertEqual(result.robots.final_url, "http://example.com/robots.txt")
        self.assertEqual(result.home.protocol, "http")
        self.assertEqual(result.home.status_code, 404)

    def test_robots_unreachable_is_web_unreachable_and_skips_home(self):
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            if url.endswith("/robots.txt"):
                return FetchResult(error_kind="connection", error="连接失败")
            raise AssertionError("robots 不可达时不应请求首页")

        checker, client = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "web_unreachable")
        self.assertFalse(result.robots.reachable)
        self.assertTrue(result.home.skipped)
        self.assertEqual(result.reasons[0].code, "web_unreachable")
        self.assertEqual(
            [call["url"] for call in client.calls if not is_doh(call["url"])],
            ["https://example.com/robots.txt", "http://example.com/robots.txt"],
        )

    def test_home_timeout_and_5xx_do_not_fail_site(self):
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=503, url=url, body=b"dag")
            if url.startswith("https://"):
                return FetchResult(error_kind="timeout", error="请求超时")
            return FetchResult(error_kind="timeout", error="请求超时")

        checker, _ = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.robots.status_code, 503)
        self.assertEqual(result.home.error_kind, "timeout")
        codes = {reason.code for reason in result.reasons}
        self.assertIn("robots_http_error", codes)
        self.assertIn("home_timeout", codes)

        def home_5xx(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=200, url=url, body=b"ok")
            return FetchResult(status_code=502, url=url, body=b"bad gateway")

        checker, _ = self.make_checker(home_5xx)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertIn("home_http_error", {r.code for r in result.reasons})

    def test_parking_signature_keyword_and_url(self):
        secret_body = b"Welcome! This domain is parked. UNIQUE_BODY_SECRET not saved"
        def handler(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=200, url=url, body=secret_body)
            return FetchResult(
                status_code=200,
                url="https://www.sedoparking.com/example.com",
                body=b"<html>for sale</html>",
            )

        checker, _ = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.reasons[0].code, "parking_signature")
        sources = {(hit.code, hit.source) for hit in result.signatures}
        self.assertIn(("parking_keyword", "body"), sources)
        self.assertIn(("parking_host", "url"), sources)
        dumped = json.dumps(result.model_dump(), ensure_ascii=False)
        self.assertNotIn("UNIQUE_BODY_SECRET", dumped)
        self.assertIn("domain is parked", dumped.lower())

    def test_find_signatures_detects_chinese_keywords(self):
        body = "提示：域名已过期，请联系注册商".encode("utf-8")
        hits = find_signatures("https://example.com/", body)
        self.assertTrue(
            any(hit.source == "body" and hit.label == "域名已过期" for hit in hits)
        )

    def test_proxy_mode_uses_frozen_proxy_for_all_requests_and_never_leaks(self):
        secret_proxy = "http://user:super-secret@127.0.0.1:7890"
        egress = EgressSnapshot(
            mode="proxy",
            proxy_urls=(secret_proxy,),
            doh_provider="cloudflare",
        )
        seen_proxies: list[Any] = []

        def handler(
            url: str, params: dict[str, str], proxies: Any, _t: Any
        ) -> FetchResult:
            seen_proxies.append(proxies)
            return ok_fetch(url, params, proxies, _t)

        client = FakeClient(handler)
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(
            site_id=1,
            host="example.com",
            run_id="sp-1",
            proxies=egress.proxies_for(0),
        )
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.egress_mode, "proxy")
        self.assertEqual(len(seen_proxies), 4)
        for proxies in seen_proxies:
            self.assertEqual(
                proxies,
                {"http": secret_proxy, "https": secret_proxy},
            )
        dumped = json.dumps(result.model_dump(), ensure_ascii=False)
        self.assertNotIn("super-secret", dumped)
        self.assertNotIn("127.0.0.1:7890", dumped)

        def proxy_error(
            url: str, params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, _p, _t)
            return FetchResult(error_kind="proxy", error="代理连接失败")

        checker = ProbeChecker(egress, client=FakeClient(proxy_error), clock=lambda: NOW)
        result = checker.check(
            site_id=1,
            host="example.com",
            run_id="sp-2",
            proxies=egress.proxies_for(0),
        )
        self.assertEqual(result.verdict, "probe_error")
        self.assertIn("代理连接失败", result.reasons[0].message)
        self.assertTrue(result.home.skipped)
        self.assertNotIn("super-secret", json.dumps(result.model_dump()))


def wait_run(
    client: Any,
    run_id: str,
    predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: Optional[dict[str, Any]] = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/site-probes/runs/{run_id}")
        if response.status_code != 200:
            raise AssertionError(response.text)
        last = response.json()
        if predicate is not None:
            if predicate(last):
                return last
        elif last["status"] in {"done", "cancelled", "failed"}:
            return last
        time.sleep(0.01)
    raise AssertionError(f"轮次未在 {timeout}s 内达到期望状态: {last}")


def wait_manager_run(
    manager: SiteProbeManager,
    run_id: str,
    timeout: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: Optional[dict[str, Any]] = None
    while time.monotonic() < deadline:
        last = manager.get_run(run_id)
        if last["status"] in {"done", "cancelled", "failed"}:
            return last
        time.sleep(0.01)
    raise AssertionError(f"轮次未在 {timeout}s 内结束: {last}")


class SiteProbeManagerTest(unittest.TestCase):
    def setUp(self):
        self.cfg = setup_config()
        self.proxy_config = deps.ProxyConfig()
        self.fixed_now = datetime(2026, 12, 24, 0, 0, 0, tzinfo=timezone.utc)

    def tearDown(self):
        deps.reset_site_probe_manager()

    def make_manager(
        self,
        hook: Optional[
            Callable[[int, str, dict[str, str] | None, EgressSnapshot], ProbeResultView]
        ] = None,
        *,
        max_terminal_runs: int = 20,
    ) -> SiteProbeManager:
        return SiteProbeManager(
            checker_factory=lambda egress: FakeChecker(egress, hook),
            proxy_config_provider=lambda: self.proxy_config,
            max_terminal_runs=max_terminal_runs,
            now_fn=lambda: self.fixed_now,
        )

    def test_retention_keeps_latest_terminal_snapshots(self):
        manager = self.make_manager(max_terminal_runs=2)
        try:
            site = manager.add_site("example.com")
            first = manager.start_run(scope="all")["run_id"]
            wait_manager_run(manager, first)
            second = manager.start_run(scope="all")["run_id"]
            wait_manager_run(manager, second)
            self.assertEqual(manager.get_run(first)["status"], "done")
            third = manager.start_run(scope="all")["run_id"]
            wait_manager_run(manager, third)
            from webui.backend.errors import NotFoundError

            with self.assertRaises(NotFoundError):
                manager.get_run(first)
            self.assertEqual(manager.get_run(second)["status"], "done")
            self.assertEqual(manager.get_run(third)["status"], "done")
            self.assertEqual(site["host"], "example.com")
        finally:
            manager.shutdown()

    def test_storage_failure_marks_run_failed_without_history(self):
        manager = self.make_manager()
        try:
            manager.add_site("example.com")
            with mock.patch.object(
                manager._store, "save_terminal_run", side_effect=RuntimeError("disk full")
            ):
                run_id = manager.start_run(scope="all")["run_id"]
                snap = wait_manager_run(manager, run_id)
            self.assertEqual(snap["status"], "failed")
            self.assertIn("写入轮次历史失败", snap["error"])
            self.assertIn("disk full", snap["error"])
            overview = manager.list_overview()
            self.assertIsNone(overview["latest_run"])
            self.assertIsNone(overview["active_run"])
            history = manager.history(manager._store.list_sites()[0]["id"], 50)
            self.assertEqual(history["items"], [])
        finally:
            manager.shutdown()

    def test_schedule_immediate_due_interval_and_empty_sites(self):
        manager = self.make_manager()
        try:
            settings = manager.get_settings_view()
            self.assertFalse(settings["schedule_enabled"])
            self.assertEqual(settings["schedule_interval_minutes"], 60)
            self.assertEqual(settings["next_run_at"], "")
            self.assertFalse(settings["proxy"]["active"])

            saved = manager.update_settings(
                schedule_enabled=True,
                schedule_interval_minutes=5,
                egress_mode="direct",
                doh_provider="cloudflare",
            )
            self.assertTrue(saved["schedule_enabled"])
            self.assertEqual(saved["next_run_at"], NOW)

            # 没有启用站点时不创建空轮次，并把下一次触发顺延一个间隔。
            self.assertIsNone(manager.tick_schedule(self.fixed_now))
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=4))
            )
            manager.add_site("example.com")
            run_id = manager.tick_schedule(self.fixed_now + timedelta(minutes=5))
            self.assertIsNotNone(run_id)
            snap = wait_manager_run(manager, str(run_id))
            self.assertEqual(snap["trigger"], "scheduled")
            self.assertEqual(snap["scope"], "all")
            self.assertEqual(snap["status"], "done")
            self.assertEqual(snap["total"], 1)

            # 同一时刻未到下一次间隔不触发；到期再触发。
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=6))
            )
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=9, seconds=59))
            )
            next_id = manager.tick_schedule(self.fixed_now + timedelta(minutes=10))
            self.assertIsNotNone(next_id)
            wait_manager_run(manager, str(next_id))
            self.assertEqual(manager.get_run(str(next_id))["trigger"], "scheduled")
            last_started = db.get_last_scheduled_site_probe_started_at()
            self.assertTrue(last_started)
        finally:
            manager.shutdown()

    def test_schedule_skips_when_active_and_postpones(self):
        started = threading.Event()
        release = threading.Event()

        def hook(site_id, host, proxies, egress):
            started.set()
            release.wait(3.0)
            return make_result(site_id, host, trigger="manual", egress_mode=egress.mode)

        manager = self.make_manager(hook)
        try:
            manager.add_site("example.com")
            manager.update_settings(
                schedule_enabled=True,
                schedule_interval_minutes=5,
                egress_mode="direct",
                doh_provider="cloudflare",
            )
            manual_id = manager.start_run(scope="all")["run_id"]
            self.assertTrue(started.wait(2.0))
            # 到期时遇活动轮次：跳过并顺延一个间隔。
            self.assertIsNone(manager.tick_schedule(self.fixed_now))
            release.set()
            wait_manager_run(manager, manual_id)
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=4, seconds=59))
            )
            scheduled_id = manager.tick_schedule(self.fixed_now + timedelta(minutes=5))
            self.assertIsNotNone(scheduled_id)
            snap = wait_manager_run(manager, str(scheduled_id))
            self.assertEqual(snap["trigger"], "scheduled")
        finally:
            release.set()
            manager.shutdown()

    def test_schedule_proxy_unavailable_skips_instead_of_direct(self):
        self.proxy_config.enabled = True
        self.proxy_config.entries = [
            deps.ProxyEntry(id="p1", url="http://127.0.0.1:7890", enabled=True)
        ]
        manager = self.make_manager()
        try:
            manager.add_site("example.com")
            manager.update_settings(
                schedule_enabled=True,
                schedule_interval_minutes=5,
                egress_mode="proxy",
                doh_provider="cloudflare",
            )
            # 保存后被停用：调度到期时跳过，不回退直连。
            self.proxy_config.enabled = False
            self.assertIsNone(manager.tick_schedule(self.fixed_now))
            runs = manager._runs  # noqa: SLF001 - 测试确认未创建轮次
            self.assertEqual(len(runs), 0)
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=4))
            )
        finally:
            manager.shutdown()

    def test_concurrency_limited_to_four_sites(self):
        lock = threading.Lock()
        active = 0
        max_active = 0

        def hook(site_id, host, proxies, egress):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return make_result(site_id, host, egress_mode=egress.mode)

        manager = self.make_manager(hook)
        try:
            for index in range(8):
                manager.add_site(f"s{index}.example.com")
            run_id = manager.start_run(scope="all")["run_id"]
            snap = wait_manager_run(manager, run_id)
            self.assertEqual(snap["status"], "done")
            self.assertEqual(snap["processed"], 8)
            self.assertEqual(snap["counts"]["ok"], 8)
            self.assertLessEqual(max_active, 4)
            self.assertGreaterEqual(max_active, 2)
        finally:
            manager.shutdown()

    def test_scheduler_thread_start_stop(self):
        manager = self.make_manager()
        scheduler = SiteProbeScheduler(manager, tick_seconds=0.05)
        try:
            self.assertFalse(scheduler.running)
            scheduler.start()
            self.assertTrue(scheduler.running)
            time.sleep(0.12)
            scheduler.stop()
            self.assertFalse(scheduler.running)
        finally:
            scheduler.stop()
            manager.shutdown()


class SiteProbeApiTest(unittest.TestCase):
    def setUp(self):
        self.cfg = setup_config()
        self.hook: Optional[
            Callable[[int, str, dict[str, str] | None, EgressSnapshot], ProbeResultView]
        ] = None
        self.manager = self.make_manager()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()
        from fastapi.testclient import TestClient

        self.client = TestClient(create_app(""))

    def make_manager(self) -> SiteProbeManager:
        holder = self

        def factory(egress: EgressSnapshot) -> FakeChecker:
            def hook(site_id, host, proxies, egress_arg):
                if holder.hook is not None:
                    return holder.hook(site_id, host, proxies, egress_arg)
                return make_result(
                    site_id,
                    host,
                    run_id="",
                    trigger="manual",
                    egress_mode=egress_arg.mode,
                )

            return FakeChecker(egress, hook)

        return SiteProbeManager(checker_factory=factory)

    def tearDown(self):
        self.patcher.stop()
        self.manager.shutdown()
        deps.reset_site_probe_manager()

    def add_site(self, host: str, note: str = "") -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/site-probes/sites", json={"host": host, "note": note}
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_empty_overview_defaults(self):
        response = self.client.get("/api/v1/site-probes/sites")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["items"], [])
        self.assertEqual(
            body["counts"],
            {
                "total": 0,
                "enabled": 0,
                "disabled": 0,
                "untested": 0,
                "verdicts": {
                    "ok": 0,
                    "suspected_suspended": 0,
                    "dns_error": 0,
                    "web_unreachable": 0,
                    "probe_error": 0,
                },
            },
        )
        self.assertIsNone(body["active_run"])
        self.assertIsNone(body["latest_run"])
        settings = body["settings"]
        self.assertFalse(settings["schedule_enabled"])
        self.assertEqual(settings["schedule_interval_minutes"], 60)
        self.assertEqual(settings["egress_mode"], "direct")
        self.assertEqual(settings["doh_provider"], "cloudflare")
        self.assertEqual(settings["next_run_at"], "")
        self.assertEqual(
            settings["proxy"],
            {
                "enabled": False,
                "active": False,
                "enabled_count": 0,
                "total": 0,
                "mode": "round-robin",
            },
        )
        response = self.client.get("/api/v1/site-probes/settings")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), settings)

    def test_site_crud_and_errors(self):
        response = self.client.post(
            "/api/v1/site-probes/sites", json={"host": "not a host"}
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/site-probes/sites", json={"host": "https://Example.com/a", "note": " 主站 "}
        )
        self.assertEqual(response.status_code, 200, response.text)
        site = response.json()
        self.assertEqual(site["host"], "example.com")
        self.assertEqual(site["note"], "主站")
        self.assertTrue(site["enabled"])
        self.assertIsNone(site["latest_result"])
        self.assertEqual(site["consecutive_failures"], 0)

        response = self.client.post(
            "/api/v1/site-probes/sites", json={"host": "EXAMPLE.com."}
        )
        self.assertEqual(response.status_code, 409)

        response = self.client.patch(
            f"/api/v1/site-probes/sites/{site['id']}",
            json={"note": "新备注", "enabled": False},
        )
        self.assertEqual(response.status_code, 200, response.text)
        updated = response.json()
        self.assertEqual(updated["note"], "新备注")
        self.assertFalse(updated["enabled"])

        response = self.client.patch(
            f"/api/v1/site-probes/sites/{site['id']}", json={}
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.patch(
            "/api/v1/site-probes/sites/99999", json={"enabled": True}
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.delete("/api/v1/site-probes/sites/99999")
        self.assertEqual(response.status_code, 404)

        response = self.client.get("/api/v1/site-probes/sites/99999/history")
        self.assertEqual(response.status_code, 404)
        response = self.client.delete(f"/api/v1/site-probes/sites/{site['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"deleted": True})
        self.assertEqual(self.client.get("/api/v1/site-probes/sites").json()["items"], [])

    def test_bulk_add_status_delete_and_validation(self):
        self.add_site("existing.example.com", "保留")
        content = "host,note\nexisting.example.com,ignored\nnew.example.com,new\nhttps://new.example.com/x,dup\nbad host,x\nnew2.example.com,ok\n"
        response = self.client.post(
            "/api/v1/site-probes/sites/bulk", json={"content": content}
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["added"], 2)
        self.assertEqual(body["existing"], 2)
        self.assertEqual(body["invalid"], 1)
        self.assertEqual(len(body["invalid_items"]), 1)
        self.assertEqual(body["invalid_items"][0]["index"], 4)
        self.assertIn("bad host", body["invalid_items"][0]["raw"])

        overview = self.client.get("/api/v1/site-probes/sites").json()
        hosts = {item["host"]: item for item in overview["items"]}
        self.assertEqual(set(hosts), {"existing.example.com", "new.example.com", "new2.example.com"})
        self.assertEqual(hosts["existing.example.com"]["note"], "保留")

        response = self.client.post(
            "/api/v1/site-probes/sites/bulk",
            json={"content": "\n".join(f"s{i}.example.com" for i in range(2001))},
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/site-probes/sites/bulk", json={"content": "   "}
        )
        self.assertEqual(response.status_code, 400)

        ids = [item["id"] for item in overview["items"]]
        response = self.client.post(
            "/api/v1/site-probes/sites/bulk-status",
            json={"site_ids": ids[:2], "enabled": False},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"updated": 2, "enabled": False})
        response = self.client.post(
            "/api/v1/site-probes/sites/bulk-status",
            json={"site_ids": [], "enabled": True},
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.post(
            "/api/v1/site-probes/sites/bulk-delete",
            json={"site_ids": [ids[0], 99999]},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"deleted": 1})
        remaining = self.client.get("/api/v1/site-probes/sites").json()["items"]
        self.assertEqual(len(remaining), 2)

    def test_validation_error_detail_is_string(self):
        response = self.client.post("/api/v1/site-probes/sites", json={})
        self.assertEqual(response.status_code, 422)
        self.assertIsInstance(response.json()["detail"], str)
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": "bad",
                "egress_mode": "direct",
                "doh_provider": "cloudflare",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertIsInstance(response.json()["detail"], str)

    def test_run_all_history_and_audit(self):
        one = self.add_site("example.com")
        two = self.add_site("second.example.com")
        disabled = self.add_site("paused.example.com")
        self.client.patch(
            f"/api/v1/site-probes/sites/{disabled['id']}", json={"enabled": False}
        )

        verdicts = {"example.com": "ok", "second.example.com": "suspected_suspended"}

        def hook(site_id, host, proxies, egress):
            return make_result(
                site_id,
                host,
                run_id="",
                trigger="manual",
                egress_mode=egress.mode,
                verdict=verdicts.get(host, "ok"),
            )

        self.hook = hook
        response = self.client.post("/api/v1/site-probes/runs", json={"scope": "all"})
        self.assertEqual(response.status_code, 200, response.text)
        snap = response.json()
        run_id = snap["run_id"]
        self.assertEqual(snap["total"], 2)
        self.assertEqual(snap["trigger"], "manual")
        self.assertEqual(snap["egress_mode"], "direct")
        self.assertEqual(snap["doh_provider"], "cloudflare")

        terminal = wait_run(self.client, run_id)
        self.assertEqual(terminal["status"], "done")
        self.assertEqual(terminal["processed"], 2)
        self.assertEqual(terminal["counts"]["ok"], 1)
        self.assertEqual(terminal["counts"]["suspected_suspended"], 1)
        self.assertEqual(terminal["current_hosts"], [])
        self.assertFalse(terminal["can_cancel"])
        self.assertEqual(len(terminal["items"]), 2)
        self.assertTrue(all(item["status"] == "done" for item in terminal["items"]))
        # 校验落库结果中的 run_id/trigger/egress_mode 为实际轮次值。
        for item in terminal["items"]:
            result = item["result"]
            self.assertEqual(result["run_id"], run_id)
            self.assertEqual(result["trigger"], "manual")
            self.assertEqual(result["egress_mode"], "direct")

        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNone(overview["active_run"])
        self.assertEqual(overview["latest_run"]["run_id"], run_id)
        self.assertEqual(overview["counts"]["total"], 3)
        self.assertEqual(overview["counts"]["enabled"], 2)
        self.assertEqual(overview["counts"]["disabled"], 1)
        self.assertEqual(overview["counts"]["untested"], 1)
        self.assertEqual(overview["counts"]["verdicts"]["ok"], 1)
        self.assertEqual(overview["counts"]["verdicts"]["suspected_suspended"], 1)
        by_host = {item["host"]: item for item in overview["items"]}
        self.assertEqual(by_host["example.com"]["latest_result"]["verdict"], "ok")
        self.assertEqual(by_host["example.com"]["consecutive_failures"], 0)
        self.assertIsNone(by_host["paused.example.com"]["latest_result"])

        history = self.client.get(
            f"/api/v1/site-probes/sites/{two['id']}/history?limit=500"
        )
        self.assertEqual(history.status_code, 200, history.text)
        body = history.json()
        self.assertEqual(body["limit"], 200)
        self.assertEqual(body["site_id"], two["id"])
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["trigger"], "manual")
        self.assertEqual(body["items"][0]["egress_mode"], "direct")
        self.assertEqual(body["items"][0]["host"], "second.example.com")
        self.assertEqual(body["items"][0]["verdict"], "suspected_suspended")

        audits = db.list_audit(20)
        probe_audits = [row for row in audits if row["kind"] == "site_probe_run"]
        self.assertEqual(len(probe_audits), 1)
        detail = probe_audits[0]["detail"]
        self.assertIn(f"run={run_id}", detail)
        self.assertIn("trigger=manual", detail)
        self.assertIn("suspected_suspended=1", detail)
        self.assertIn("egress=direct", detail)

        # 删除站点连带删除其历史结果。
        self.client.delete(f"/api/v1/site-probes/sites/{two['id']}")
        self.assertEqual(
            self.client.get(f"/api/v1/site-probes/sites/{two['id']}/history").status_code,
            404,
        )
        self.assertEqual(db.list_site_probe_result_rows(two["id"], 50), [])

    def test_consecutive_failures_and_first_failure_time(self):
        site = self.add_site("example.com")
        state = {"verdict": "ok"}

        def hook(site_id, host, proxies, egress):
            return make_result(
                site_id,
                host,
                run_id="",
                trigger="manual",
                egress_mode=egress.mode,
                verdict=state["verdict"],
            )

        self.hook = hook
        for verdict in ("ok", "dns_error", "web_unreachable", "dns_error"):
            state["verdict"] = verdict
            run_id = self.client.post("/api/v1/site-probes/runs", json={}).json()["run_id"]
            wait_run(self.client, run_id)
        overview = self.client.get("/api/v1/site-probes/sites").json()
        item = [row for row in overview["items"] if row["id"] == site["id"]][0]
        self.assertEqual(item["latest_result"]["verdict"], "dns_error")
        self.assertEqual(item["consecutive_failures"], 3)
        self.assertEqual(item["first_failure_at"], NOW)

        history = self.client.get(
            f"/api/v1/site-probes/sites/{site['id']}/history?limit=50"
        ).json()
        self.assertEqual([row["verdict"] for row in history["items"]], [
            "dns_error",
            "web_unreachable",
            "dns_error",
            "ok",
        ])

    def test_run_selected_validation_and_conflicts(self):
        response = self.client.post(
            "/api/v1/site-probes/runs", json={"scope": "all"}
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/site-probes/runs", json={"scope": "selected"}
        )
        self.assertEqual(response.status_code, 400)
        enabled = self.add_site("enabled.example.com")
        disabled = self.add_site("disabled.example.com")
        self.client.patch(
            f"/api/v1/site-probes/sites/{disabled['id']}", json={"enabled": False}
        )
        response = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [disabled["id"]]},
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [99999]},
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [enabled["id"], disabled["id"]]},
        )
        self.assertEqual(response.status_code, 200, response.text)
        run_id = response.json()["run_id"]
        wait_run(self.client, run_id)
        snap = self.client.get(f"/api/v1/site-probes/runs/{run_id}").json()
        self.assertEqual(snap["total"], 1)
        self.assertEqual(snap["items"][0]["host"], "enabled.example.com")

    def test_run_conflict_and_cancel_with_partial_results(self):
        first = self.add_site("first.example.com")
        second = self.add_site("second.example.com")
        second_started = threading.Event()
        release = threading.Event()
        lock = threading.Lock()
        done_hosts: list[str] = []

        def hook(site_id, host, proxies, egress):
            if host == "first.example.com":
                result = make_result(
                    site_id, host, trigger="manual", egress_mode=egress.mode
                )
                with lock:
                    done_hosts.append(host)
                return result
            second_started.set()
            release.wait(3.0)
            return make_result(site_id, host, trigger="manual", egress_mode=egress.mode)

        self.hook = hook
        started = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(started.status_code, 200, started.text)
        run_id = started.json()["run_id"]
        self.assertTrue(second_started.wait(2.0))
        wait_run(self.client, run_id, lambda snap: snap["processed"] >= 1)

        conflict = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(conflict.status_code, 409)

        overview_during = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNotNone(overview_during["active_run"])
        self.assertEqual(overview_during["active_run"]["run_id"], run_id)

        cancel = self.client.post(f"/api/v1/site-probes/runs/{run_id}/cancel")
        self.assertEqual(cancel.status_code, 200, cancel.text)
        self.assertEqual(cancel.json()["status"], "cancelling")
        self.assertFalse(cancel.json()["can_cancel"])
        again = self.client.post(f"/api/v1/site-probes/runs/{run_id}/cancel")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["status"], "cancelling")

        release.set()
        terminal = wait_run(self.client, run_id)
        self.assertEqual(terminal["status"], "cancelled")
        statuses = {item["host"]: item["status"] for item in terminal["items"]}
        self.assertEqual(statuses["first.example.com"], "done")
        self.assertEqual(statuses["second.example.com"], "cancelled")
        self.assertIsNone(
            [i for i in terminal["items"] if i["host"] == "second.example.com"][0]["result"]
        )
        self.assertEqual(terminal["processed"], 1)
        self.assertEqual(terminal["counts"]["ok"], 1)

        late_cancel = self.client.post(f"/api/v1/site-probes/runs/{run_id}/cancel")
        self.assertEqual(late_cancel.status_code, 409)
        missing = self.client.get("/api/v1/site-probes/runs/sp-missing")
        self.assertEqual(missing.status_code, 404)
        missing_cancel = self.client.post("/api/v1/site-probes/runs/sp-missing/cancel")
        self.assertEqual(missing_cancel.status_code, 404)

        history = self.client.get(
            f"/api/v1/site-probes/sites/{first['id']}/history"
        ).json()
        self.assertEqual(len(history["items"]), 1)
        history_second = self.client.get(
            f"/api/v1/site-probes/sites/{second['id']}/history"
        ).json()
        self.assertEqual(history_second["items"], [])
        # 取消轮次也落库并审计。
        audits = [row for row in db.list_audit(20) if row["kind"] == "site_probe_run"]
        self.assertTrue(any("status=cancelled" in row["detail"] for row in audits))

    def test_proxy_settings_validation_and_run_uses_existing_proxy_config(self):
        self.add_site("example.com")
        bad = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "cloudflare",
            },
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("代理", bad.json()["detail"])
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "cloudflare",
            },
        )
        self.assertEqual(response.status_code, 200)

        secret_proxy = "http://user:proxy-pass@127.0.0.1:7897"
        saved_proxy = self.client.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": secret_proxy, "enabled": True}],
            },
        )
        self.assertEqual(saved_proxy.status_code, 200, saved_proxy.text)
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "google",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        settings = response.json()
        self.assertEqual(settings["egress_mode"], "proxy")
        self.assertEqual(settings["doh_provider"], "google")
        self.assertTrue(settings["proxy"]["active"])
        self.assertEqual(settings["proxy"]["enabled_count"], 1)
        self.assertNotIn("proxy-pass", json.dumps(settings))
        self.assertNotIn("127.0.0.1:7897", json.dumps(settings))

        seen: list[Any] = []

        def hook(site_id, host, proxies, egress):
            seen.append(
                {
                    "proxies": proxies,
                    "mode": egress.mode,
                    "provider": egress.doh_provider,
                }
            )
            return make_result(
                site_id,
                host,
                trigger="manual",
                egress_mode=egress.mode,
            )

        self.hook = hook
        response = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(response.status_code, 200, response.text)
        snap = response.json()
        self.assertEqual(snap["egress_mode"], "proxy")
        self.assertEqual(snap["doh_provider"], "google")
        run_id = snap["run_id"]
        terminal = wait_run(self.client, run_id)
        self.assertEqual(terminal["status"], "done")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["mode"], "proxy")
        self.assertEqual(seen[0]["provider"], "google")
        self.assertEqual(
            seen[0]["proxies"], {"http": secret_proxy, "https": secret_proxy}
        )

        stored_detail = json.dumps(
            self.client.get(
                f"/api/v1/site-probes/sites/{terminal['items'][0]['site_id']}/history"
            ).json(),
            ensure_ascii=False,
        )
        audit_text = json.dumps(db.list_audit(20), ensure_ascii=False)
        overview_text = json.dumps(
            self.client.get("/api/v1/site-probes/sites").json(), ensure_ascii=False
        )
        for text in (stored_detail, audit_text, overview_text):
            self.assertNotIn("proxy-pass", text)
            self.assertNotIn(secret_proxy, text)

        # 关闭总开关后保存/启动 proxy 模式均拒绝，不静默回退直连。
        self.client.put(
            "/api/v1/proxy",
            json={
                "enabled": False,
                "mode": "round-robin",
                "proxies": [{"id": saved_proxy.json()["proxies"][0]["id"], "enabled": True}],
            },
        )
        refused_save = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "google",
            },
        )
        self.assertEqual(refused_save.status_code, 400)
        refused_run = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(refused_run.status_code, 400)
        self.assertIn("代理", refused_run.json()["detail"])

    def test_run_freezes_proxy_snapshot_during_execution(self):
        self.add_site("example.com")
        saved = self.client.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": "http://127.0.0.1:7897", "enabled": True}],
            },
        )
        self.assertEqual(saved.status_code, 200)
        self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "cloudflare",
            },
        )
        started = threading.Event()
        release = threading.Event()
        seen: list[Any] = []

        def hook(site_id, host, proxies, egress):
            started.set()
            release.wait(3.0)
            seen.append(proxies)
            return make_result(site_id, host, egress_mode=egress.mode)

        self.hook = hook
        response = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(response.status_code, 200, response.text)
        run_id = response.json()["run_id"]
        self.assertTrue(started.wait(2.0))
        # 运行中修改代理不影响本轮冻结的 URL。
        self.client.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": "http://127.0.0.1:9999", "enabled": True}],
            },
        )
        release.set()
        wait_run(self.client, run_id)
        self.assertEqual(seen, [{"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"}])

    def test_settings_validation_and_persistence(self):
        for interval in (4, 1441):
            response = self.client.put(
                "/api/v1/site-probes/settings",
                json={
                    "schedule_enabled": True,
                    "schedule_interval_minutes": interval,
                    "egress_mode": "direct",
                    "doh_provider": "cloudflare",
                },
            )
            self.assertEqual(response.status_code, 400)
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        settings = response.json()
        self.assertTrue(settings["schedule_enabled"])
        self.assertEqual(settings["schedule_interval_minutes"], 15)
        self.assertEqual(settings["doh_provider"], "google")
        self.assertTrue(settings["next_run_at"])
        # 重新构造管理器（模拟重启）后设置与数据库仍保留。
        self.manager.shutdown()
        self.manager = SiteProbeManager()
        self.patcher.stop()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()
        restored = self.client.get("/api/v1/site-probes/settings").json()
        self.assertTrue(restored["schedule_enabled"])
        self.assertEqual(restored["schedule_interval_minutes"], 15)
        self.assertEqual(restored["doh_provider"], "google")
        self.assertEqual(restored["updated_at"], settings["updated_at"])

    def test_restart_clears_memory_run_but_keeps_history_and_settings(self):
        site = self.add_site("example.com")
        run_id = self.client.post("/api/v1/site-probes/runs", json={}).json()["run_id"]
        wait_run(self.client, run_id)
        self.assertEqual(
            self.client.get(f"/api/v1/site-probes/runs/{run_id}").status_code, 200
        )
        self.manager.shutdown()
        self.manager = SiteProbeManager()
        self.patcher.stop()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()
        self.assertEqual(
            self.client.get(f"/api/v1/site-probes/runs/{run_id}").status_code, 404
        )
        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNone(overview["active_run"])
        self.assertEqual(overview["latest_run"]["run_id"], run_id)
        self.assertEqual(overview["items"][0]["latest_result"]["run_id"], run_id)
        history = self.client.get(
            f"/api/v1/site-probes/sites/{site['id']}/history"
        ).json()
        self.assertEqual(len(history["items"]), 1)


class SiteProbeRetentionTest(unittest.TestCase):
    def test_history_cleanup_on_terminal(self):
        setup_config()
        manager = SiteProbeManager(
            checker_factory=lambda egress: FakeChecker(egress),
            proxy_config_provider=lambda: deps.ProxyConfig(),
        )
        try:
            manager.add_site("example.com")
            # 直接写一条 31 天前的旧轮次与结果（先不清理，模拟历史遗留）。
            old_time = (
                datetime.now(timezone.utc) - timedelta(days=31)
            ).isoformat(timespec="milliseconds")
            db.save_site_probe_run(
                {
                    "id": "sp-old",
                    "trigger": "manual",
                    "status": "done",
                    "scope": "all",
                    "egress_mode": "direct",
                    "doh_provider": "cloudflare",
                    "total": 1,
                    "counts_json": '{"ok":1,"suspected_suspended":0,"dns_error":0,"web_unreachable":0,"probe_error":0}',
                    "started_at": old_time,
                    "finished_at": old_time,
                    "elapsed_ms": 1,
                    "error": "",
                },
                [
                    {
                        "run_id": "sp-old",
                        "site_id": 1,
                        "host": "example.com",
                        "checked_at": old_time,
                        "verdict": "ok",
                        "reasons_json": "[]",
                        "dns_json": "{}",
                        "robots_json": "{}",
                        "home_json": "{}",
                    }
                ],
                "2000-01-01T00:00:00.000+00:00",
            )
            self.assertEqual(
                len(db.list_site_probe_result_rows(1, 50)), 1
            )
            run_id = manager.start_run(scope="all")["run_id"]
            wait_manager_run(manager, run_id)
            # 旧记录在新轮次收敛时清理。
            remaining = db.list_site_probe_result_rows(1, 50)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0]["run_id"], run_id)
        finally:
            manager.shutdown()
            deps.reset_site_probe_manager()


if __name__ == "__main__":
    unittest.main()
