# -*- coding: utf-8 -*-
"""网站拨测契约与判定矩阵测试：规范化、DoH/HTTP、代理出口、轮次、调度与 API。"""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import struct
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
from webui.backend.errors import InvalidInputError, StateConflictError  # noqa: E402
from webui.backend.site_probes.checker import (  # noqa: E402
    FetchResult,
    ProbeChecker,
    RequestsProbeClient,
    find_signatures,
    test_proxy_connectivity,
)
from webui.backend.site_probes.discovery import (  # noqa: E402
    ListeningPort,
    LocalProxyProcess,
    RawProxyCandidate,
    _collect_windows_processes,
    _loopback_controller,
    _parse_proc_net_tcp,
    _parse_windows_listening_table,
    discover_local_candidates,
    discover_proxy_entries,
    parse_mihomo_process_paths,
    parse_mihomo_runtime_config,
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
    sanitize_probe_proxy_url,
    validate_probe_proxy_url,
)
from webui.backend.site_probes.manager import SiteProbeManager  # noqa: E402
from webui.backend.site_probes.normalize import (  # noqa: E402
    normalize_host,
    normalize_probe_path,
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
        method: str = "GET",
        params: Optional[dict[str, str]] = None,
        headers: Optional[dict[str, str]] = None,
        proxies: Optional[dict[str, str]] = None,
        timeout: tuple[float, float] = (5.0, 8.0),
        read_body: bool = True,
    ) -> FetchResult:
        self.calls.append(
            {
                "url": url,
                "method": method,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
                "proxies": proxies,
                "timeout": timeout,
                "read_body": read_body,
            }
        )
        return self.handler(url, params or {}, proxies, timeout)


class MethodFakeClient(FakeClient):
    """按请求方法分派的假客户端，用于覆盖 HEAD/GET 回退。"""

    def __init__(self, handler: Callable[..., FetchResult]) -> None:
        super().__init__(handler)
        self.method_handler = handler

    def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        params: Optional[dict[str, str]] = None,
        headers: Optional[dict[str, str]] = None,
        proxies: Optional[dict[str, str]] = None,
        timeout: tuple[float, float] = (5.0, 8.0),
        read_body: bool = True,
    ) -> FetchResult:
        self.calls.append(
            {
                "url": url,
                "method": method,
                "params": dict(params or {}),
                "headers": dict(headers or {}),
                "proxies": proxies,
                "timeout": timeout,
                "read_body": read_body,
            }
        )
        return self.method_handler(url, params or {}, proxies, timeout, method)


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
    probe_mode: str = "standard",
    ok_standard: str = "any_http",
    verdict: str = "ok",
    checked_at: str = NOW,
) -> ProbeResultView:
    return ProbeResultView(
        site_id=site_id,
        host=host,
        run_id=run_id,
        trigger=trigger,  # type: ignore[arg-type]
        egress_mode=egress_mode,  # type: ignore[arg-type]
        probe_mode=probe_mode,  # type: ignore[arg-type]
        ok_standard=ok_standard,  # type: ignore[arg-type]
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
                probe_mode=self.egress.probe_mode,
                ok_standard=self.egress.ok_standard,
            )
        return result.model_copy(
            update={
                "run_id": run_id,
                "trigger": trigger,
                "egress_mode": self.egress.mode,
                "probe_mode": self.egress.probe_mode,
                "ok_standard": self.egress.ok_standard,
                "probe_path": self.egress.probe_path,
                "robots": result.robots.model_copy(
                    update={"path": self.egress.probe_path}
                ),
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

    def test_normalize_probe_path_validation(self):
        self.assertEqual(normalize_probe_path(""), "")
        self.assertEqual(normalize_probe_path(" /healthz "), "/healthz")
        self.assertEqual(normalize_probe_path("/health-check_1.json"), "/health-check_1.json")
        self.assertEqual(normalize_probe_path("/"), "/")
        for raw in [
            "healthz",
            "//example.com/healthz",
            "https://example.com/healthz",
            "http://example.com",
            "/health?x=1",
            "/health#frag",
            "/health path",
            "/health\x00",
            "/health\\x",
            "/../health",
            "/a/../b",
            "/" + "a" * 200,
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    normalize_probe_path(raw)


class EgressTest(unittest.TestCase):
    def test_proxy_availability_and_freeze(self):
        disabled = [
            {"id": "1", "url": "http://u:p@127.0.0.1:7897", "enabled": False},
        ]
        status = proxy_availability(disabled)
        self.assertFalse(status["active"])
        self.assertEqual(status["enabled_count"], 0)
        with self.assertRaises(InvalidInputError):
            freeze_egress("proxy", "cloudflare", disabled)
        with self.assertRaises(InvalidInputError):
            freeze_egress("proxy", "cloudflare", [])

        rows = [
            {"id": "1", "url": "http://u:p@127.0.0.1:7897", "enabled": True},
            {"id": "2", "url": "http://127.0.0.1:7898", "enabled": True},
            {"id": "3", "url": "http://127.0.0.1:7899", "enabled": False},
        ]
        status = proxy_availability(rows)
        self.assertTrue(status["active"])
        self.assertEqual(status["enabled_count"], 2)
        self.assertEqual(status["total"], 3)
        self.assertNotIn("u:p", json.dumps(status))
        snapshot = freeze_egress("proxy", "google", rows, "minimal")
        self.assertEqual(snapshot.mode, "proxy")
        self.assertEqual(snapshot.doh_provider, "google")
        self.assertEqual(snapshot.probe_mode, "minimal")
        self.assertEqual(
            snapshot.proxies_for(0),
            {"http": "http://u:p@127.0.0.1:7897", "https": "http://u:p@127.0.0.1:7897"},
        )
        self.assertEqual(snapshot.proxies_for(1)["http"], "http://127.0.0.1:7898")  # type: ignore[index]
        self.assertEqual(snapshot.proxies_for(2)["http"], "http://u:p@127.0.0.1:7897")  # type: ignore[index]
        self.assertNotIn("u:p", repr(snapshot))
        direct = freeze_egress("direct", "cloudflare", rows)
        self.assertIsNone(direct.proxies_for(0))
        self.assertEqual(direct.probe_mode, "minimal")
        self.assertEqual(direct.probe_path, "/robots.txt")

    def test_proxy_url_validation_and_sanitize(self):
        self.assertEqual(
            validate_probe_proxy_url(" http://u:p@127.0.0.1:7897 "),
            "http://u:p@127.0.0.1:7897",
        )
        self.assertEqual(
            validate_probe_proxy_url("https://proxy.example.com:8443/"),
            "https://proxy.example.com:8443/",
        )
        self.assertEqual(
            sanitize_probe_proxy_url("http://u:p@127.0.0.1:7897"),
            "http://127.0.0.1:7897",
        )
        self.assertEqual(
            sanitize_probe_proxy_url("http://u:p@[2001:db8::1]:7897"),
            "http://[2001:db8::1]:7897",
        )
        self.assertEqual(
            sanitize_probe_proxy_url("http://2001:db8::1:7897"), "***"
        )
        for raw in [
            "",
            "socks5://127.0.0.1:10808",
            "http://127.0.0.1:7897/path",
            "http://127.0.0.1:7897?x=1",
            "127.0.0.1:7897",
            "http://127.0.0.1:99999",
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    validate_probe_proxy_url(raw)


class ProxyDiscoveryTest(unittest.TestCase):
    def test_parse_mihomo_config_and_cmdline(self):
        text = """\
mode: rule
mixed-port: 7897
port: 7898
socks-port: 7899
external-controller: 127.0.0.1:9097
secret: 'config-secret'
listeners:
- name: crawler-all
  type: mixed
  port: 17200
  proxy: PROXY
- name: socks-only
  type: socks
  port: 17201
  proxy: PROXY
proxies:
- name: example
  type: ss
  port: 9999
"""
        parsed = parse_mihomo_runtime_config(text)
        self.assertEqual(parsed["mixed_port"], 7897)
        self.assertEqual(parsed["http_port"], 7898)
        self.assertEqual(parsed["socks_port"], 7899)
        self.assertEqual(parsed["controller"], "127.0.0.1:9097")
        self.assertEqual(parsed["secret"], "config-secret")
        self.assertEqual(
            [(item.get("name"), item.get("type"), item.get("port")) for item in parsed["listeners"]],
            [("crawler-all", "mixed", 17200), ("socks-only", "socks", 17201)],
        )
        paths = parse_mihomo_process_paths(
            '"C:/Program Files/Clash/verge-mihomo.exe" '
            '-d "C:/Users/demo/verge" -f "C:/Users/demo/verge/clash-verge.yaml" '
            "-ext-ctl 127.0.0.1:19097 -secret cmd-secret -ext-ctl-pipe \\\\.\\pipe\\demo"
        )
        self.assertEqual(paths["dirs"], ["C:/Users/demo/verge"])
        self.assertEqual(paths["files"], ["C:/Users/demo/verge/clash-verge.yaml"])
        self.assertEqual(paths["controller"], "127.0.0.1:19097")
        self.assertEqual(paths["secret"], "cmd-secret")
        paths_eq = parse_mihomo_process_paths(
            "--directory=C:/Users/demo/home "
            "--config=\"\\\\?\\C:/Users/demo/home/clash-verge.yaml\" "
            "--ext-ctl=127.0.0.1:29097 --secret=eq-secret"
        )
        self.assertEqual(paths_eq["dirs"], ["C:/Users/demo/home"])
        self.assertEqual(
            paths_eq["files"], ["C:/Users/demo/home/clash-verge.yaml"]
        )
        self.assertEqual(paths_eq["controller"], "127.0.0.1:29097")
        self.assertEqual(paths_eq["secret"], "eq-secret")

    def test_controller_loopback_validation_and_wildcards(self):
        self.assertEqual(
            _loopback_controller("http://127.0.0.1:9097"), ("127.0.0.1", 9097)
        )
        self.assertEqual(
            _loopback_controller("0.0.0.0:9097"), ("127.0.0.1", 9097)
        )
        self.assertEqual(
            _loopback_controller("http://0.0.0.0:9097"), ("127.0.0.1", 9097)
        )
        self.assertEqual(_loopback_controller("[::]:9097"), ("::1", 9097))
        self.assertEqual(
            _loopback_controller("http://[::]:9097"), ("::1", 9097)
        )
        self.assertEqual(_loopback_controller(":::9097"), ("::1", 9097))
        self.assertIsNone(_loopback_controller("http://192.168.1.2:9097"))
        self.assertIsNone(
            _loopback_controller("http://user:pass@127.0.0.1:9097")
        )
        self.assertIsNone(_loopback_controller("http://127.0.0.1:9097/configs"))
        self.assertIsNone(_loopback_controller("unix:/tmp/mihomo.sock"))

    def test_parse_proc_net_tcp_filters_non_loopback_ipv6(self):
        def line(address_hex: str, port_hex: str, inode: int) -> str:
            return (
                f"  0: {address_hex}:{port_hex} "
                "00000000000000000000000000000000:0000 0A "
                f"00000000:00000000 00:00000000 00000000 0 0 {inode}"
            )

        text = "\n".join(
            [
                "  sl local_address rem_address st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode",
                line("00000000000000000000000001000000", "1F90", 101),
                line("00000000000000000000000002000000", "1F91", 102),
                line("0000000000000000FFFF00000100007F", "1F92", 103),
                line("B80D0120000000000000000001000000", "1F93", 104),
            ]
        )
        parsed = _parse_proc_net_tcp(text, True)
        self.assertEqual(parsed[101], ListeningPort("::1", 8080))
        self.assertNotIn(102, parsed)
        self.assertNotIn(104, parsed)
        self.assertEqual(parsed[103], ListeningPort("127.0.0.1", 8082))

    def test_parse_windows_listening_table_ipv4_and_ipv6(self):
        v4_rows = [
            struct.pack(
                "<6I",
                2,
                int.from_bytes(socket.inet_aton("127.0.0.1"), "little"),
                socket.htons(7897),
                0,
                0,
                37976,
            ),
            struct.pack(
                "<6I",
                2,
                int.from_bytes(socket.inet_aton("0.0.0.0"), "little"),
                socket.htons(9097),
                0,
                0,
                37976,
            ),
        ]
        parsed_v4 = _parse_windows_listening_table(
            struct.pack("<I", len(v4_rows)) + b"".join(v4_rows)
        )
        self.assertEqual(
            parsed_v4,
            [(37976, 7897, "127.0.0.1"), (37976, 9097, "0.0.0.0")],
        )
        v6_rows = [
            struct.pack(
                "<16sII16sIIII",
                socket.inet_pton(socket.AF_INET6, "::1"),
                0,
                socket.htons(10808),
                b"\x00" * 16,
                0,
                0,
                2,
                18592,
            ),
            struct.pack(
                "<16sII16sIIII",
                socket.inet_pton(socket.AF_INET6, "::"),
                0,
                socket.htons(10809),
                b"\x00" * 16,
                0,
                0,
                2,
                18592,
            ),
        ]
        parsed_v6 = _parse_windows_listening_table(
            struct.pack("<I", len(v6_rows)) + b"".join(v6_rows), ipv6=True
        )
        self.assertEqual(
            parsed_v6,
            [(18592, 10808, "::1"), (18592, 10809, "::")],
        )
        with self.assertRaises(ValueError):
            _parse_windows_listening_table(b"\x01\x00\x00\x00")

    def test_windows_collector_falls_back_to_powershell(self):
        fallback = (
            [LocalProxyProcess(pid=100, name="mihomo.exe", cmdline="-f x.yaml")],
            {100: [ListeningPort("127.0.0.1", 7890)]},
        )
        with mock.patch(
            "webui.backend.site_probes.discovery._collect_windows_processes_native",
            side_effect=OSError("native failed"),
        ), mock.patch(
            "webui.backend.site_probes.discovery._collect_windows_processes_powershell",
            return_value=fallback,
        ) as mocked:
            self.assertEqual(_collect_windows_processes(), fallback)
        mocked.assert_called_once()

    def test_discover_candidates_resolves_relative_config_and_controller_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            os.makedirs(home)
            config_path = os.path.join(home, "config.yaml")
            with open(config_path, "w", encoding="utf-8") as handle:
                handle.write(
                    "mixed-port: 7890\n"
                    "external-controller: 0.0.0.0:9097\n"
                    "secret: config-secret\n"
                )
            configured = LocalProxyProcess(
                pid=123,
                name="mihomo.exe",
                cmdline=(
                    f'-d "{home}" -f config.yaml '
                    "--ext-ctl=0.0.0.0:9097 --secret=cmd-secret"
                ),
            )
            controller_only = LocalProxyProcess(
                pid=456,
                name="mihomo.exe",
                cmdline="-ext-ctl 0.0.0.0:19097",
            )
            ports = {
                123: [
                    ListeningPort("127.0.0.1", 7890),
                    ListeningPort("127.0.0.1", 9097),
                ],
                456: [
                    ListeningPort("127.0.0.1", 19097),
                    ListeningPort("127.0.0.1", 1080),
                ],
            }
            calls: list[tuple[str, str]] = []

            def fetcher(controller: str, secret: str) -> dict[str, Any] | None:
                calls.append((controller, secret))
                if controller == "0.0.0.0:9097":
                    return {"mixed-port": 7890}
                return None

            candidates = discover_local_candidates(
                process_provider=lambda: (
                    [controller_only, configured],
                    ports,
                ),
                controller_fetcher=fetcher,
            )
        urls = [item.url for item in candidates]
        self.assertIn("http://127.0.0.1:7890", urls)
        self.assertIn("http://127.0.0.1:1080", urls)
        self.assertNotIn("http://127.0.0.1:9097", urls)
        self.assertNotIn("http://127.0.0.1:19097", urls)
        self.assertIn(("0.0.0.0:9097", "cmd-secret"), calls)
        self.assertIn(("0.0.0.0:19097", ""), calls)
        by_url = {item.url: item for item in candidates}
        self.assertEqual(by_url["http://127.0.0.1:7890"].source, "mihomo_api")
        self.assertEqual(by_url["http://127.0.0.1:7890"].group, "mihomo 实例 1")

    def test_discover_candidates_combines_config_api_and_process(self):
        config_text = """\
mixed-port: 7897
port: 7898
socks-port: 7899
external-controller: 127.0.0.1:9097
secret: 'config-secret'
listeners:
- name: crawler-all
  type: mixed
  port: 17200
  proxy: PROXY
- name: socks-only
  type: socks
  port: 17201
  proxy: PROXY
"""
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "io.github.clash-verge-rev.clash-verge-rev")
            os.makedirs(home)
            config_path = os.path.join(home, "clash-verge.yaml")
            with open(config_path, "w", encoding="utf-8") as handle:
                handle.write(config_text)
            mihomo = LocalProxyProcess(
                pid=37976,
                name="verge-mihomo.exe",
                cmdline=(
                    f'-d "{home}" -f "{config_path}" '
                    "-ext-ctl 127.0.0.1:19097 -secret cmd-secret"
                ),
            )
            xray = LocalProxyProcess(
                pid=18592,
                name="xray.exe",
                cmdline='"xray.exe" run -c config.json',
            )
            gui = LocalProxyProcess(
                pid=38092,
                name="clash-verge.exe",
                cmdline='"clash-verge.exe"',
            )
            ports = {
                37976: [
                    ListeningPort("127.0.0.1", 7897),
                    ListeningPort("127.0.0.1", 9097),
                    ListeningPort("127.0.0.1", 19097),
                ],
                18592: [
                    ListeningPort("127.0.0.1", 10808),
                    ListeningPort("::1", 10812),
                ],
                38092: [ListeningPort("127.0.0.1", 62153)],
            }
            calls: list[tuple[str, str]] = []

            def fetcher(controller: str, secret: str) -> dict[str, Any]:
                calls.append((controller, secret))
                return {"mixed-port": 7897, "port": 7898, "socks-port": 7899}

            candidates = discover_local_candidates(
                process_provider=lambda: ([mihomo, xray, gui], ports),
                controller_fetcher=fetcher,
            )
        urls = [item.url for item in candidates]
        self.assertEqual(
            urls,
            [
                "http://127.0.0.1:7897",
                "http://127.0.0.1:7898",
                "http://127.0.0.1:17200",
                "http://127.0.0.1:10808",
                "http://[::1]:10812",
                "http://127.0.0.1:62153",
            ],
        )
        by_url = {item.url: item for item in candidates}
        self.assertEqual(by_url["http://127.0.0.1:7897"].source, "mihomo_api")
        self.assertIn("运行时 API", by_url["http://127.0.0.1:7897"].label)
        self.assertEqual(by_url["http://127.0.0.1:7897"].group, "Clash Verge")
        self.assertEqual(by_url["http://127.0.0.1:7897"].name, "运行时 API · mixed-port")
        self.assertEqual(by_url["http://127.0.0.1:17200"].source, "mihomo_config")
        self.assertEqual(by_url["http://127.0.0.1:17200"].group, "Clash Verge")
        self.assertEqual(by_url["http://127.0.0.1:17200"].name, "crawler-all")
        self.assertEqual(by_url["http://127.0.0.1:10808"].source, "process")
        self.assertEqual(by_url["http://127.0.0.1:10808"].pid, 18592)
        self.assertEqual(by_url["http://127.0.0.1:10808"].group, "xray.exe")
        self.assertEqual(by_url["http://127.0.0.1:10808"].name, "本机监听端口")
        self.assertEqual(
            by_url["http://127.0.0.1:62153"].group, "Clash Verge 客户端"
        )
        self.assertEqual(calls, [("127.0.0.1:19097", "cmd-secret")])
        serialized = json.dumps([item.__dict__ for item in candidates], ensure_ascii=False)
        self.assertNotIn("secret", serialized)
        self.assertNotIn("9097", serialized)
        self.assertNotIn("19097", serialized)
        self.assertNotIn("7899", serialized)
        self.assertNotIn("17201", serialized)

    def test_discover_candidates_groups_multiple_instances_and_listeners(self):
        with tempfile.TemporaryDirectory() as tmp:
            first_home = os.path.join(tmp, "clash-verge-one")
            second_home = os.path.join(tmp, "clash-verge-two")
            os.makedirs(first_home)
            os.makedirs(second_home)
            first = os.path.join(first_home, "one.yaml")
            second = os.path.join(second_home, "two.yaml")
            with open(first, "w", encoding="utf-8") as handle:
                handle.write(
                    "mixed-port: 7890\n"
                    "listeners:\n"
                    "- name: crawler-us\n"
                    "  type: mixed\n"
                    "  port: 7881\n"
                )
            with open(second, "w", encoding="utf-8") as handle:
                handle.write(
                    "listeners:\n"
                    "- name: crawler-jp\n"
                    "  type: mixed\n"
                    "  port: 7882\n"
                )
            mihomo_second = LocalProxyProcess(
                pid=200,
                name="verge-mihomo.exe",
                cmdline=f'-f "{second}"',
            )
            mihomo_first = LocalProxyProcess(
                pid=100,
                name="verge-mihomo.exe",
                cmdline=f'-f "{first}"',
            )
            xray_second = LocalProxyProcess(pid=400, name="xray.exe")
            xray_first = LocalProxyProcess(pid=300, name="xray.exe")
            ports = {
                300: [ListeningPort("127.0.0.1", 10808)],
                400: [ListeningPort("127.0.0.1", 10809)],
            }
            candidates = discover_local_candidates(
                process_provider=lambda: (
                    [mihomo_second, mihomo_first, xray_second, xray_first],
                    ports,
                ),
                controller_fetcher=lambda _controller, _secret: None,
            )
        by_url = {item.url: item for item in candidates}
        self.assertEqual(
            list(by_url),
            [
                "http://127.0.0.1:7890",
                "http://127.0.0.1:7881",
                "http://127.0.0.1:7882",
                "http://127.0.0.1:10808",
                "http://127.0.0.1:10809",
            ],
        )
        self.assertEqual(by_url["http://127.0.0.1:7890"].group, "Clash Verge 实例 1")
        self.assertEqual(
            by_url["http://127.0.0.1:7890"].name, "混合端口 (mixed-port)"
        )
        self.assertEqual(by_url["http://127.0.0.1:7881"].group, "Clash Verge 实例 1")
        self.assertEqual(by_url["http://127.0.0.1:7881"].name, "crawler-us")
        self.assertIn(
            "Clash Verge 实例 1 配置", by_url["http://127.0.0.1:7881"].label
        )
        self.assertEqual(by_url["http://127.0.0.1:7882"].group, "Clash Verge 实例 2")
        self.assertEqual(by_url["http://127.0.0.1:7882"].name, "crawler-jp")
        self.assertEqual(by_url["http://127.0.0.1:10808"].group, "xray.exe 实例 1")
        self.assertEqual(by_url["http://127.0.0.1:10808"].name, "本机监听端口")
        self.assertEqual(by_url["http://127.0.0.1:10809"].group, "xray.exe 实例 2")

    def test_discover_proxy_entries_defaults_to_assume_available(self):
        raw = [
            RawProxyCandidate(
                url=f"http://127.0.0.1:{port}",
                source="process",
                label=f"candidate-{port}",
                port=port,
            )
            for port in range(1, 4)
        ]
        called: list[str] = []

        def tester(url: str, provider: Any) -> tuple[bool, int, str]:
            called.append(url)
            return False, 10, "代理连接失败"

        result = discover_proxy_entries(
            "cloudflare",
            candidate_provider=lambda: raw,
            tester=tester,
        )
        self.assertEqual(called, [])
        self.assertEqual(result["discovered"], 3)
        self.assertEqual(result["skipped"], 0)
        self.assertFalse(result["verified"])
        self.assertEqual(len(result["candidates"]), 3)
        self.assertTrue(
            all(int(item["elapsed_ms"]) == 0 for item in result["candidates"])
        )

    def test_discover_proxy_entries_default_concurrency_runs_all_candidates(self):
        raw = [
            RawProxyCandidate(
                url=f"http://127.0.0.1:{port}",
                source="process",
                label=f"candidate-{port}",
                port=port,
            )
            for port in range(1, 17)
        ]
        barrier = threading.Barrier(16)

        def tester(url: str, provider: Any) -> tuple[bool, int, str]:
            barrier.wait(timeout=2.0)
            return True, 5, ""

        result = discover_proxy_entries(
            "cloudflare",
            candidate_provider=lambda: raw,
            tester=tester,
            verify=True,
        )
        self.assertEqual(result["discovered"], 16)
        self.assertEqual(len(result["candidates"]), 16)
        self.assertTrue(result["verified"])

    def test_discover_proxy_entries_filters_and_caps_candidates(self):
        raw = [
            RawProxyCandidate(
                url=f"http://127.0.0.1:{port}",
                source="mihomo_config" if port <= 2 else "process",
                label=f"candidate-{port}",
                port=port,
                group="Clash Verge" if port <= 2 else "",
                name=f"listener-{port}" if port <= 2 else "",
            )
            for port in range(1, 21)
        ]
        seen_providers: set[str] = set()

        def tester(url: str, provider: Any) -> tuple[bool, int, str]:
            seen_providers.add(str(provider))
            if url.endswith(":1") or url.endswith(":2"):
                return True, 12, ""
            if url.endswith(":3"):
                raise RuntimeError("boom")
            return False, 20, "代理连接失败"

        result = discover_proxy_entries(
            "google",
            candidate_provider=lambda: raw,
            tester=tester,
            verify=True,
            concurrency=4,
        )
        self.assertEqual(seen_providers, {"google"})
        self.assertEqual(result["discovered"], 16)
        self.assertEqual(result["skipped"], 14)
        self.assertTrue(result["verified"])
        self.assertEqual(
            [item["url"] for item in result["candidates"]],
            ["http://127.0.0.1:1", "http://127.0.0.1:2"],
        )
        self.assertTrue(all(item["elapsed_ms"] == 12 for item in result["candidates"]))
        self.assertEqual(
            [item["group"] for item in result["candidates"]],
            ["Clash Verge", "Clash Verge"],
        )
        self.assertEqual(
            [item["name"] for item in result["candidates"]],
            ["listener-1", "listener-2"],
        )
        self.assertTrue(
            all(item["source"] == "mihomo_config" for item in result["candidates"])
        )
        checked_at = datetime.fromisoformat(result["checked_at"])
        self.assertIsNotNone(checked_at.tzinfo)
        self.assertGreater(checked_at.timestamp(), 0)


class ProbeCheckerTest(unittest.TestCase):
    def make_checker(
        self,
        handler: Callable[..., FetchResult],
        provider: str = "cloudflare",
        probe_mode: str = "standard",
        ok_standard: str = "any_http",
    ) -> tuple[ProbeChecker, FakeClient]:
        egress = EgressSnapshot(
            mode="direct",
            proxy_urls=(),
            doh_provider=provider,  # type: ignore[arg-type]
            probe_mode=probe_mode,  # type: ignore[arg-type]
            ok_standard=ok_standard,  # type: ignore[arg-type]
        )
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
        self.assertEqual(result.robots.method, "GET")
        self.assertEqual(result.robots.status_code, 200)
        self.assertEqual(result.home.method, "GET")
        self.assertEqual(result.home.status_code, 200)
        self.assertEqual(result.probe_mode, "standard")
        self.assertEqual(result.probe_path, "/robots.txt")
        self.assertEqual(result.robots.path, "/robots.txt")
        self.assertEqual(result.reasons, [])
        # 所有请求直连、Chrome 浏览器 UA、浏览器风格请求头与预期超时。
        self.assertTrue(all(call["proxies"] is None for call in client.calls))
        self.assertTrue(
            all(
                call["read_body"] is True
                for call in client.calls
                if not is_doh(call["url"])
            )
        )
        self.assertEqual([call["url"] for call in client.calls[:2]], [
            "https://cloudflare-dns.com/dns-query",
            "https://cloudflare-dns.com/dns-query",
        ])
        self.assertEqual(client.calls[2]["timeout"], (5.0, 8.0))
        self.assertEqual(client.calls[3]["timeout"], (10.0, 15.0))
        ua = client.calls[2]["headers"]["User-Agent"]
        self.assertIn("Mozilla/5.0", ua)
        self.assertIn("Chrome/", ua)
        self.assertNotIn("CFDashboard-SiteProbe", ua)
        self.assertEqual(client.calls[2]["headers"]["Accept"], "*/*")
        self.assertIn("zh-CN", client.calls[2]["headers"]["Accept-Language"])
        self.assertIn("text/html", client.calls[3]["headers"]["Accept"])
        self.assertEqual(client.calls[3]["headers"]["User-Agent"], ua)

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
                return FetchResult(status_code=200, url=url, body=b"ok")
            return FetchResult(error_kind="timeout", error="请求超时")

        checker, _ = self.make_checker(handler)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.robots.status_code, 200)
        self.assertEqual(result.home.error_kind, "timeout")
        self.assertIn("home_timeout", {reason.code for reason in result.reasons})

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
            probe_mode="head",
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

    def test_head_mode_uses_head_skips_body_and_keeps_url_signature(self):
        secret_body = b"<html>This domain is parked. SECRET_BODY_MARKER</html>"

        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            if url.endswith("/robots.txt"):
                return FetchResult(
                    status_code=405,
                    url="https://parking.sedoparking.com/robots.txt",
                    body=b"domain is parked SECRET",
                )
            return FetchResult(
                status_code=501,
                url="https://parking.sedoparking.com/",
                body=secret_body,
            )

        client = MethodFakeClient(handler)
        egress = EgressSnapshot(
            mode="direct",
            doh_provider="cloudflare",
            probe_mode="head",
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.probe_mode, "head")
        self.assertEqual(result.robots.method, "HEAD")
        self.assertEqual(result.home.method, "HEAD")
        self.assertEqual(result.robots.status_code, 405)
        self.assertEqual(result.home.status_code, 501)
        self.assertTrue(result.robots.reachable)
        self.assertTrue(result.home.reachable)
        http_calls = [call for call in client.calls if not is_doh(call["url"])]
        self.assertTrue(all(call["method"] == "HEAD" for call in http_calls))
        sources = {(hit.code, hit.source) for hit in result.signatures}
        self.assertEqual(sources, {("parking_host", "url")})
        dumped = json.dumps(result.model_dump(), ensure_ascii=False)
        self.assertNotIn("SECRET_BODY_MARKER", dumped)
        self.assertNotIn("domain is parked", dumped.lower())

    def test_head_mode_falls_back_to_get_on_connection_error_not_timeout(self):
        calls_by_method: list[tuple[str, str]] = []

        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            calls_by_method.append((url, method))
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            if method == "HEAD" and url.startswith("https://"):
                return FetchResult(error_kind="tls", error="TLS 错误")
            if url.endswith("/robots.txt"):
                return FetchResult(
                    status_code=200, url=url, body=b"domain is parked"
                )
            return FetchResult(status_code=200, url=url, body=b"<html>ok</html>")

        client = MethodFakeClient(handler)
        egress = EgressSnapshot(
            mode="direct", doh_provider="cloudflare", probe_mode="head"
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.robots.method, "GET")
        self.assertEqual(result.home.method, "GET")
        self.assertIn(
            ("https://example.com/robots.txt", "HEAD"), calls_by_method
        )
        self.assertIn(
            ("https://example.com/robots.txt", "GET"), calls_by_method
        )
        http_calls = [call for call in client.calls if not is_doh(call["url"])]
        self.assertTrue(
            all(call["read_body"] is False for call in http_calls)
        )
        self.assertEqual(result.signatures, [])

        # 超时：HEAD 超时后不立即回退 GET，只尝试下一个协议。
        timeout_calls: list[tuple[str, str]] = []

        def timeout_handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            timeout_calls.append((url, method))
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            return FetchResult(error_kind="timeout", error="请求超时")

        client2 = MethodFakeClient(timeout_handler)
        checker2 = ProbeChecker(egress, client=client2, clock=lambda: NOW)
        result2 = checker2.check(site_id=1, host="example.com")
        self.assertEqual(result2.verdict, "web_unreachable")
        self.assertEqual(result2.robots.method, "HEAD")
        http_calls = [c for c in timeout_calls if not is_doh(c[0])]
        self.assertEqual(
            http_calls,
            [
                ("https://example.com/robots.txt", "HEAD"),
                ("http://example.com/robots.txt", "HEAD"),
            ],
        )

    def test_default_mode_is_minimal_and_skips_dns_and_home(self):
        checker, client = self.make_checker(ok_fetch, probe_mode="minimal")
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.probe_mode, "minimal")
        self.assertEqual(result.probe_path, "/robots.txt")
        self.assertEqual(result.dns.status, "skipped")
        self.assertEqual(result.dns.elapsed_ms, 0)
        self.assertTrue(result.home.skipped)
        self.assertEqual(result.reasons, [])
        self.assertEqual(result.elapsed_ms, result.robots.elapsed_ms)
        self.assertEqual(
            [c["url"] for c in client.calls], ["https://example.com/robots.txt"]
        )
        self.assertEqual(client.calls[0]["method"], "HEAD")
        self.assertFalse(client.calls[0]["read_body"])

    def test_minimal_failure_queries_doh_after_robots_no_response(self):
        def case(
            *,
            doh_status: int = 0,
            answers: Optional[list[dict[str, Any]]] = None,
            doh_error: str = "",
            robots_error: str = "timeout",
        ) -> tuple[ProbeResultView, MethodFakeClient]:
            def handler(
                url: str,
                params: dict[str, str],
                proxies: Any,
                timeout: Any,
                method: str,
            ) -> FetchResult:
                if is_doh(url):
                    if doh_error:
                        return FetchResult(error_kind=doh_error, error="DoH 失败")
                    return FetchResult(
                        status_code=200,
                        url=url,
                        body=doh_body(doh_status, answers),
                    )
                return FetchResult(error_kind=robots_error, error="探测路径无响应")

            client = MethodFakeClient(handler)
            egress = EgressSnapshot(
                mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
            )
            checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
            return checker.check(site_id=1, host="example.com"), client

        result, client = case(doh_status=3, answers=[])
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.dns.status, "nxdomain")
        self.assertFalse(result.robots.skipped)
        self.assertFalse(result.robots.reachable)
        self.assertEqual(result.home.skipped, True)
        non_doh = [i for i, c in enumerate(client.calls) if not is_doh(c["url"])]
        doh = [i for i, c in enumerate(client.calls) if is_doh(c["url"])]
        self.assertEqual(len(non_doh), 2)
        self.assertTrue(max(non_doh) < min(doh))
        self.assertEqual(
            result.elapsed_ms,
            result.dns.elapsed_ms + result.robots.elapsed_ms,
        )

        result, _ = case(doh_status=2, answers=[])
        self.assertEqual(result.verdict, "dns_error")
        self.assertEqual(result.reasons[0].code, "dns_servfail")

        result, _ = case(
            answers=[dns_answer(1, "93.184.216.34")],
        )
        self.assertEqual(result.verdict, "web_unreachable")
        self.assertEqual(result.dns.status, "ok")
        self.assertEqual(result.reasons[0].code, "web_unreachable")

        result, _ = case(doh_error="connection")
        self.assertEqual(result.verdict, "probe_error")
        self.assertEqual(result.dns.status, "unavailable")
        self.assertEqual(result.reasons[0].code, "doh_unavailable")

        result, _ = case(
            answers=[dns_answer(1, "93.184.216.34")],
            robots_error="proxy",
        )
        self.assertEqual(result.verdict, "probe_error")
        self.assertEqual(result.reasons[0].code, "proxy_error")

    def test_custom_probe_path_is_recorded_and_headers_only(self):
        calls: list[dict[str, Any]] = []

        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            calls.append({"url": url, "method": method})
            if url.endswith("/healthz"):
                return FetchResult(
                    status_code=204,
                    url=url,
                    body=b"SECRET_BODY_SHOULD_NOT_BE_READ",
                )
            raise AssertionError(f"不应请求其他路径: {url}")

        egress = EgressSnapshot(
            mode="direct",
            doh_provider="cloudflare",
            probe_mode="minimal",
            probe_path="/healthz",
        )
        client = MethodFakeClient(handler)
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.probe_path, "/healthz")
        self.assertEqual(result.robots.path, "/healthz")
        self.assertEqual(result.robots.status_code, 204)
        self.assertEqual(result.dns.status, "skipped")
        self.assertEqual(calls, [{"url": "https://example.com/healthz", "method": "HEAD"}])
        http_calls = [c for c in client.calls if not is_doh(c["url"])]
        self.assertTrue(all(c["read_body"] is False for c in http_calls))
        self.assertEqual(result.signatures, [])
        self.assertNotIn("SECRET_BODY", json.dumps(result.model_dump()))

    def test_challenge_header_is_reachable_with_reason_and_no_retry(self):
        calls = {"http": 0}

        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("挑战 5xx 不应补查 DoH")
            calls["http"] += 1
            return FetchResult(
                status_code=503,
                url=url,
                headers={"cf-mitigated": "challenge", "Server": "cloudflare"},
            )

        client = FakeClient(handler)
        egress = EgressSnapshot(
            mode="direct", doh_provider="cloudflare", probe_mode="minimal"
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.dns.status, "skipped")
        self.assertTrue(result.robots.reachable)
        self.assertTrue(result.robots.challenge)
        self.assertEqual(calls["http"], 1)
        self.assertEqual(len(client.calls), 1)
        codes = [reason.code for reason in result.reasons]
        self.assertEqual(codes, ["http_challenge"])
        self.assertNotIn("probe_path_http_error", codes)
        self.assertIn("JavaScript", result.reasons[0].message)

        strict_client = FakeClient(handler)
        strict = ProbeChecker(
            EgressSnapshot(
                mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
                ok_standard="http_200",
            ),
            client=strict_client,
            clock=lambda: NOW,
        )
        strict_result = strict.check(site_id=1, host="example.com")
        self.assertEqual(strict_result.verdict, "http_status_error")
        self.assertEqual(strict_result.dns.status, "skipped")
        self.assertEqual(calls["http"], 2)
        self.assertEqual(len(strict_client.calls), 1)
        self.assertEqual(
            [reason.code for reason in strict_result.reasons],
            ["probe_path_status_error", "http_challenge"],
        )

    def test_standard_mode_detects_challenge_body_marker(self):
        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=200, url=url)
            return FetchResult(
                status_code=403,
                url=url,
                body=b"<html><title>Just a moment...</title></html>",
            )

        client = MethodFakeClient(handler)
        egress = EgressSnapshot(
            mode="direct",
            doh_provider="cloudflare",
            probe_mode="standard",
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertTrue(result.home.reachable)
        self.assertTrue(result.home.challenge)
        self.assertIn("home_js_challenge", {r.code for r in result.reasons})

    def test_requests_probe_client_read_body_false_skips_content(self):
        response = mock.Mock()
        response.status_code = 204
        response.url = "https://example.com/healthz"
        response.headers = {"Server": "nginx", "CF-Mitigated": "challenge"}
        response.iter_content.side_effect = AssertionError("不应读取正文")
        session = mock.Mock()
        session.request.return_value = response
        with mock.patch(
            "webui.backend.site_probes.checker.requests.Session",
            return_value=session,
        ):
            result = RequestsProbeClient().fetch(
                "https://example.com/healthz",
                method="GET",
                read_body=False,
            )
        self.assertEqual(result.status_code, 204)
        self.assertEqual(result.body, b"")
        self.assertEqual(result.headers["cf-mitigated"], "challenge")
        response.iter_content.assert_not_called()
        response.close.assert_called_once()
        session.close.assert_called_once()

    def test_optional_home_challenge_is_reference_only_with_head_mode(self):
        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            if is_doh(url):
                return ok_fetch(url, params, proxies, timeout)
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=200, url=url)
            return FetchResult(
                status_code=403,
                url=url,
                headers={"cf-mitigated": "challenge"},
            )

        client = MethodFakeClient(handler)
        egress = EgressSnapshot(
            mode="direct",
            doh_provider="cloudflare",
            probe_mode="head",
            probe_path="/robots.txt",
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertTrue(result.home.reachable)
        self.assertTrue(result.home.challenge)
        codes = [reason.code for reason in result.reasons]
        self.assertIn("home_js_challenge", codes)
        self.assertNotIn("home_http_error", codes)
        http_calls = [c for c in client.calls if not is_doh(c["url"])]
        self.assertTrue(all(c["read_body"] is False for c in http_calls))

    def test_minimal_mode_skips_dns_and_home_when_robots_responds(self):
        def handler(
            url: str, params: dict[str, str], proxies: Any, timeout: Any, method: str
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("基础模式成功时不应查询 DoH")
            if url.endswith("/robots.txt"):
                return FetchResult(status_code=200, url=url, body=b"User-agent: *")
            raise AssertionError("基础模式不应请求首页")

        client = MethodFakeClient(handler)
        egress = EgressSnapshot(
            mode="direct", doh_provider="cloudflare", probe_mode="minimal"
        )
        checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "ok")
        self.assertEqual(result.probe_mode, "minimal")
        self.assertEqual(result.dns.status, "skipped")
        self.assertEqual(result.robots.method, "HEAD")
        self.assertEqual(result.robots.path, "/robots.txt")
        self.assertTrue(result.home.skipped)
        self.assertEqual(result.reasons, [])
        self.assertEqual(result.elapsed_ms, result.robots.elapsed_ms)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(client.calls[0]["method"], "HEAD")
        self.assertFalse(client.calls[0]["read_body"])

    def test_ok_standard_http_200_minimal_marks_non_200_without_dns(self):
        def handler(
            url: str, _params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("严格标准 non-200 不应补查 DNS")
            return FetchResult(status_code=404, url=url, body=b"")

        checker, client = self.make_checker(
            handler, probe_mode="minimal", ok_standard="http_200"
        )
        result = checker.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "http_status_error")
        self.assertEqual(result.ok_standard, "http_200")
        self.assertEqual(result.robots.status_code, 404)
        self.assertEqual(result.dns.status, "skipped")
        self.assertEqual(
            [reason.code for reason in result.reasons],
            ["probe_path_status_error"],
        )
        self.assertIn("HTTP 404", result.reasons[0].message)
        self.assertIn("仅 HTTP 200", result.reasons[0].message)
        self.assertEqual(len(client.calls), 1)

    def test_ok_standard_any_http_keeps_non_5xx_status_codes_ok(self):
        for status in (200, 301, 403, 404):
            def handler(
                url: str,
                _params: dict[str, str],
                _p: Any,
                _t: Any,
                code: int = status,
            ) -> FetchResult:
                if is_doh(url):
                    raise AssertionError("any_http 收到响应时不应查询 DNS")
                return FetchResult(status_code=code, url=url, body=b"")

            checker, _ = self.make_checker(
                handler, probe_mode="minimal", ok_standard="any_http"
            )
            result = checker.check(site_id=1, host="example.com")
            self.assertEqual(result.verdict, "ok", status)
            self.assertEqual(result.ok_standard, "any_http")
            self.assertEqual(result.reasons, [])

    def test_minimal_5xx_rechecks_dns_and_marks_http_status_error(self):
        for standard in ("any_http", "http_200"):
            for status in (500, 502, 503, 504):
                with self.subTest(standard=standard, status=status):
                    def handler(
                        url: str,
                        params: dict[str, str],
                        proxies: Optional[dict[str, str]],
                        timeout: tuple[float, float],
                        code: int = status,
                    ) -> FetchResult:
                        if is_doh(url):
                            return ok_fetch(url, params, proxies, timeout)
                        return FetchResult(
                            status_code=code, url=url, body=b"gateway error"
                        )

                    checker, client = self.make_checker(
                        handler,
                        probe_mode="minimal",
                        ok_standard=standard,
                    )
                    result = checker.check(site_id=1, host="example.com")
                    self.assertEqual(result.verdict, "http_status_error")
                    self.assertEqual(result.dns.status, "ok")
                    self.assertTrue(result.robots.reachable)
                    self.assertEqual(result.robots.status_code, status)
                    self.assertTrue(result.home.skipped)
                    self.assertEqual(
                        [reason.code for reason in result.reasons],
                        ["probe_path_status_error"],
                    )
                    message = result.reasons[0].message
                    self.assertIn(f"HTTP {status}", message)
                    self.assertIn(
                        "仅 HTTP 200" if standard == "http_200" else "非 5xx HTTP 响应",
                        message,
                    )
                    non_doh = [
                        call for call in client.calls if not is_doh(call["url"])
                    ]
                    self.assertEqual(
                        [call["url"] for call in non_doh],
                        ["https://example.com/robots.txt"],
                    )
                    self.assertEqual(non_doh[0]["method"], "HEAD")
                    self.assertFalse(non_doh[0]["read_body"])
                    self.assertEqual(
                        len([call for call in client.calls if is_doh(call["url"])]),
                        2,
                    )
                    self.assertEqual(
                        result.elapsed_ms,
                        result.dns.elapsed_ms + result.robots.elapsed_ms,
                    )

    def test_minimal_5xx_dns_issue_takes_priority_over_http_status(self):
        def make_case(
            *,
            doh_status: int = 0,
            answers: Optional[list[dict[str, Any]]] = None,
            doh_error: str = "",
            standard: str = "any_http",
        ) -> tuple[ProbeResultView, FakeClient]:
            def handler(
                url: str,
                params: dict[str, str],
                proxies: Optional[dict[str, str]],
                timeout: tuple[float, float],
            ) -> FetchResult:
                if is_doh(url):
                    if doh_error:
                        return FetchResult(error_kind=doh_error, error="DoH 失败")
                    return FetchResult(
                        status_code=200,
                        url=url,
                        body=doh_body(doh_status, answers),
                    )
                return FetchResult(
                    status_code=502, url=url, body=b"bad gateway"
                )

            client = FakeClient(handler)
            egress = EgressSnapshot(
                mode="proxy",
                proxy_urls=("http://127.0.0.1:7890",),
                doh_provider="cloudflare",
                probe_mode="minimal",
                ok_standard=standard,  # type: ignore[arg-type]
            )
            checker = ProbeChecker(egress, client=client, clock=lambda: NOW)
            return (
                checker.check(
                    site_id=1,
                    host="example.com",
                    proxies=egress.proxies_for(0),
                ),
                client,
            )

        result, client = make_case(doh_status=3, answers=[])
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.dns.status, "nxdomain")
        self.assertEqual(result.reasons[0].code, "dns_nxdomain")
        self.assertTrue(result.robots.reachable)
        self.assertEqual(result.robots.status_code, 502)
        self.assertEqual(result.egress_mode, "proxy")
        non_doh = [call for call in client.calls if not is_doh(call["url"])]
        self.assertEqual(len(non_doh), 1)

        result, _ = make_case(doh_status=0, answers=[])
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.dns.status, "no_records")
        self.assertEqual(result.reasons[0].code, "dns_no_records")

        result, _ = make_case(doh_status=2, answers=[])
        self.assertEqual(result.verdict, "dns_error")
        self.assertEqual(result.dns.status, "servfail")
        self.assertEqual(result.reasons[0].code, "dns_servfail")

        result, _ = make_case(doh_status=5, answers=[])
        self.assertEqual(result.verdict, "dns_error")
        self.assertEqual(result.dns.status, "refused")
        self.assertEqual(result.reasons[0].code, "dns_refused")

        result, _ = make_case(doh_error="connection")
        self.assertEqual(result.verdict, "probe_error")
        self.assertEqual(result.dns.status, "unavailable")
        self.assertEqual(result.reasons[0].code, "doh_unavailable")

        result, _ = make_case(
            doh_status=3, answers=[], standard="http_200"
        )
        self.assertEqual(result.verdict, "suspected_suspended")
        self.assertEqual(result.ok_standard, "http_200")

    def test_any_http_advanced_modes_mark_path_5xx_http_status_error(self):
        for probe_mode in ("head", "standard"):
            with self.subTest(probe_mode=probe_mode):
                def handler(
                    url: str,
                    params: dict[str, str],
                    proxies: Optional[dict[str, str]],
                    timeout: tuple[float, float],
                ) -> FetchResult:
                    if is_doh(url):
                        return ok_fetch(url, params, proxies, timeout)
                    if url.endswith("/robots.txt"):
                        return FetchResult(
                            status_code=503, url=url, body=b"bad gateway"
                        )
                    return FetchResult(status_code=200, url=url, body=b"ok")

                checker, _ = self.make_checker(
                    handler, probe_mode=probe_mode, ok_standard="any_http"
                )
                result = checker.check(site_id=1, host="example.com")
                self.assertEqual(result.verdict, "http_status_error")
                self.assertEqual(result.ok_standard, "any_http")
                self.assertEqual(result.dns.status, "ok")
                self.assertEqual(result.robots.status_code, 503)
                self.assertTrue(result.home.reachable)
                self.assertEqual(result.home.status_code, 200)
                self.assertEqual(
                    [reason.code for reason in result.reasons],
                    ["probe_path_status_error"],
                )
                self.assertIn("HTTP 503", result.reasons[0].message)
                self.assertIn("非 5xx HTTP 响应", result.reasons[0].message)

    def test_ok_standard_http_200_advanced_modes_and_home_reference(self):
        for probe_mode in ("head", "standard"):
            def handler(
                url: str,
                params: dict[str, str],
                _p: Any,
                _t: Any,
                _mode: str = probe_mode,
            ) -> FetchResult:
                if is_doh(url):
                    if params.get("type") == "A":
                        return FetchResult(
                            status_code=200,
                            url=url,
                            body=doh_body(0, [dns_answer(1, "93.184.216.34")]),
                        )
                    return FetchResult(
                        status_code=200,
                        url=url,
                        body=doh_body(
                            0, [dns_answer(28, "2606:2800:220:1:248:1893:25c8:1946")]
                        ),
                    )
                if url.endswith("/robots.txt"):
                    return FetchResult(status_code=301, url=url, body=b"")
                return FetchResult(status_code=200, url=url, body=b"<html>ok</html>")

            checker, _ = self.make_checker(
                handler, probe_mode=probe_mode, ok_standard="http_200"
            )
            result = checker.check(site_id=1, host="example.com")
            self.assertEqual(result.verdict, "http_status_error")
            self.assertEqual(result.dns.status, "ok")
            self.assertEqual(result.robots.status_code, 301)
            self.assertEqual(
                [reason.code for reason in result.reasons],
                ["probe_path_status_error"],
            )
            self.assertIn("HTTP 301", result.reasons[0].message)

            def ok_handler(
                url: str,
                params: dict[str, str],
                _p: Any,
                _t: Any,
                _mode: str = probe_mode,
            ) -> FetchResult:
                if is_doh(url):
                    if params.get("type") == "A":
                        return FetchResult(
                            status_code=200,
                            url=url,
                            body=doh_body(0, [dns_answer(1, "93.184.216.34")]),
                        )
                    return FetchResult(
                        status_code=200,
                        url=url,
                        body=doh_body(
                            0, [dns_answer(28, "2606:2800:220:1:248:1893:25c8:1946")]
                        ),
                    )
                if url.endswith("/robots.txt"):
                    return FetchResult(
                        status_code=200, url=url, body=b"User-agent: *"
                    )
                return FetchResult(status_code=500, url=url, body=b"<html>err</html>")

            checker2, _ = self.make_checker(
                ok_handler, probe_mode=probe_mode, ok_standard="http_200"
            )
            result2 = checker2.check(site_id=1, host="example.com")
            self.assertEqual(result2.verdict, "ok")
            self.assertEqual(result2.ok_standard, "http_200")
            self.assertEqual(
                [reason.code for reason in result2.reasons],
                ["home_http_error"],
            )

    def test_ok_standard_challenge_follows_status_and_parking_wins(self):
        def challenge_403(
            url: str, _params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("不应查询 DNS")
            return FetchResult(
                status_code=403,
                url=url,
                headers={"cf-mitigated": "challenge"},
                body=b"",
            )

        strict, _ = self.make_checker(
            challenge_403, probe_mode="minimal", ok_standard="http_200"
        )
        result = strict.check(site_id=1, host="example.com")
        self.assertEqual(result.verdict, "http_status_error")
        self.assertEqual(
            [reason.code for reason in result.reasons],
            ["probe_path_status_error", "http_challenge"],
        )
        loose, _ = self.make_checker(
            challenge_403, probe_mode="minimal", ok_standard="any_http"
        )
        result_loose = loose.check(site_id=1, host="example.com")
        self.assertEqual(result_loose.verdict, "ok")
        self.assertEqual(
            [reason.code for reason in result_loose.reasons],
            ["http_challenge"],
        )

        def challenge_200(
            url: str, _params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("不应查询 DNS")
            return FetchResult(
                status_code=200,
                url=url,
                headers={"cf-mitigated": "challenge"},
                body=b"",
            )

        strict_200, _ = self.make_checker(
            challenge_200, probe_mode="minimal", ok_standard="http_200"
        )
        result_200 = strict_200.check(site_id=1, host="example.com")
        self.assertEqual(result_200.verdict, "ok")
        self.assertEqual(
            [reason.code for reason in result_200.reasons],
            ["http_challenge"],
        )

        def parking_404(
            url: str, _params: dict[str, str], _p: Any, _t: Any
        ) -> FetchResult:
            if is_doh(url):
                raise AssertionError("不应查询 DNS")
            return FetchResult(
                status_code=404,
                url="https://sedoparking.com/landing",
                body=b"",
            )

        strict_parking, _ = self.make_checker(
            parking_404, probe_mode="minimal", ok_standard="http_200"
        )
        result_parking = strict_parking.check(site_id=1, host="example.com")
        self.assertEqual(result_parking.verdict, "suspected_suspended")
        self.assertEqual(
            [reason.code for reason in result_parking.reasons],
            ["parking_signature"],
        )

    def test_result_elapsed_ms_sums_executed_stages(self):
        skipped_dns = ProbeResultView(
            host="example.com",
            checked_at=NOW,
            verdict="ok",
            probe_mode="minimal",
            dns=DnsView(status="skipped", elapsed_ms=0),
            robots=HttpStageView(reachable=True, elapsed_ms=120),
            home=HttpStageView(skipped=True, elapsed_ms=0),
        )
        self.assertEqual(skipped_dns.elapsed_ms, 120)
        full = ProbeResultView(
            host="example.com",
            checked_at=NOW,
            verdict="ok",
            dns=DnsView(status="ok", elapsed_ms=50),
            robots=HttpStageView(reachable=True, elapsed_ms=120),
            home=HttpStageView(reachable=True, elapsed_ms=80),
        )
        self.assertEqual(full.elapsed_ms, 250)
        self.assertEqual(full.model_dump()["elapsed_ms"], 250)
        failed = ProbeResultView(
            host="example.com",
            checked_at=NOW,
            verdict="web_unreachable",
            dns=DnsView(status="ok", elapsed_ms=70),
            robots=HttpStageView(reachable=False, elapsed_ms=180),
            home=HttpStageView(skipped=True),
        )
        self.assertEqual(failed.elapsed_ms, 250)

    def test_test_proxy_connectivity_uses_doh_and_classifies_errors(self):
        calls: list[dict[str, Any]] = []

        def handler(url: str, params: dict[str, str], proxies: Any, timeout: Any) -> FetchResult:
            calls.append({"url": url, "params": params, "proxies": proxies})
            return FetchResult(status_code=200, url=url, body=doh_body(0, [dns_answer(1, "1.1.1.1")]))

        ok, elapsed, error = test_proxy_connectivity(
            "http://127.0.0.1:7897",
            "cloudflare",
            client=FakeClient(handler),
        )
        self.assertTrue(ok)
        self.assertGreaterEqual(elapsed, 0)
        self.assertEqual(error, "")
        self.assertEqual(calls[0]["url"], "https://cloudflare-dns.com/dns-query")
        self.assertEqual(calls[0]["params"], {"name": "example.com", "type": "A"})
        self.assertEqual(
            calls[0]["proxies"],
            {
                "http": "http://127.0.0.1:7897",
                "https": "http://127.0.0.1:7897",
            },
        )

        def bad_json(url: str, params: dict[str, str], proxies: Any, timeout: Any) -> FetchResult:
            return FetchResult(status_code=200, url=url, body=b"not-json")

        ok, _elapsed, error = test_proxy_connectivity(
            "http://127.0.0.1:7897",
            "google",
            client=FakeClient(bad_json),
        )
        self.assertFalse(ok)
        self.assertIn("JSON", error)

        def proxy_error(url: str, params: dict[str, str], proxies: Any, timeout: Any) -> FetchResult:
            return FetchResult(error_kind="proxy", error="代理连接失败")

        ok, _elapsed, error = test_proxy_connectivity(
            "http://127.0.0.1:7897",
            "cloudflare",
            client=FakeClient(proxy_error),
        )
        self.assertFalse(ok)
        self.assertEqual(error, "代理连接失败")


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
            # 内存只保留最近终态快照，持久化历史仍可按 run_id 查询。
            self.assertNotIn(first, manager._runs)
            self.assertEqual(manager.get_run(first)["status"], "done")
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
                probe_mode="minimal",
            )
            self.assertTrue(saved["schedule_enabled"])
            self.assertEqual(saved["probe_mode"], "minimal")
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
            self.assertEqual(snap["lane"], "batch")
            self.assertEqual(snap["probe_mode"], "minimal")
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
                probe_mode="head",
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
        manager = self.make_manager()
        try:
            manager.add_site("example.com")
            saved_proxy = manager.update_proxies(
                [{"url": "http://127.0.0.1:7890", "enabled": True}]
            )
            proxy_id = saved_proxy["entries"][0]["id"]
            manager.update_settings(
                schedule_enabled=True,
                schedule_interval_minutes=5,
                egress_mode="proxy",
                doh_provider="cloudflare",
                probe_mode="head",
            )
            # 模拟数据库中的代理被停用：调度到期时跳过，不回退直连。
            manager._store.save_proxies(  # noqa: SLF001 - 覆盖异常状态
                [
                    {
                        "id": proxy_id,
                        "url": "http://127.0.0.1:7890",
                        "enabled": False,
                        "created_at": NOW,
                    }
                ],
                NOW,
            )
            manager._next_due_at = self.fixed_now
            self.assertIsNone(manager.tick_schedule(self.fixed_now))
            self.assertEqual(len(manager._runs), 0)
            self.assertIsNone(
                manager.tick_schedule(self.fixed_now + timedelta(minutes=4))
            )
        finally:
            manager.shutdown()

    def test_concurrency_setting_limits_workers_and_freezes_run(self):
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
            saved = manager.update_settings(
                schedule_enabled=False,
                schedule_interval_minutes=60,
                egress_mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
                probe_concurrency=2,
            )
            self.assertEqual(saved["probe_concurrency"], 2)
            run_id = manager.start_run(scope="all")["run_id"]
            snap = wait_manager_run(manager, run_id)
            self.assertEqual(snap["status"], "done")
            self.assertEqual(snap["processed"], 8)
            self.assertEqual(snap["counts"]["ok"], 8)
            self.assertEqual(snap["concurrency"], 2)
            self.assertLessEqual(max_active, 2)
            self.assertGreaterEqual(max_active, 2)
            persisted = manager.get_run(run_id)
            self.assertEqual(persisted["concurrency"], 2)
        finally:
            manager.shutdown()

    def test_single_concurrency_queue_and_dynamic_settings(self):
        hosts = [
            "a.example.com",
            "b.example.com",
            "c.example.com",
            "d.example.com",
        ]
        release = {host: threading.Event() for host in hosts}
        started = {host: threading.Event() for host in hosts}
        lock = threading.Lock()
        active = 0
        max_active = 0

        def hook(site_id, host, proxies, egress):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            started[host].set()
            release[host].wait(5.0)
            with lock:
                active -= 1
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        def save_single_concurrency(manager: SiteProbeManager, value: int):
            return manager.update_settings(
                schedule_enabled=False,
                schedule_interval_minutes=60,
                egress_mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
                single_probe_concurrency=value,
            )

        manager = self.make_manager(hook)
        try:
            site_ids = {
                host: manager.add_site(host)["id"] for host in hosts
            }
            saved = save_single_concurrency(manager, 1)
            self.assertEqual(saved["single_probe_concurrency"], 1)

            def start_single(host: str) -> str:
                snap = manager.start_run(
                    scope="selected", site_ids=[site_ids[host]]
                )
                self.assertEqual(snap["lane"], "single")
                return str(snap["run_id"])

            run_a = start_single("a.example.com")
            run_b = start_single("b.example.com")
            run_c = start_single("c.example.com")
            self.assertTrue(started["a.example.com"].wait(2.0))
            # 上限 1：b/c 按创建顺序排队，运行项保持 pending。
            self.assertEqual(
                manager.get_run(run_b)["items"][0]["status"], "pending"
            )
            self.assertEqual(
                manager.get_run(run_c)["items"][0]["status"], "pending"
            )
            overview = manager.list_overview()
            self.assertIsNone(overview["active_run"])
            self.assertEqual(
                [run["run_id"] for run in overview["active_single_runs"]],
                [run_a, run_b, run_c],
            )
            # 排队/运行中的主机同样占用，重复发起被拒绝。
            with self.assertRaises(StateConflictError) as ctx:
                manager.start_run(
                    scope="selected",
                    site_ids=[site_ids["b.example.com"]],
                )
            self.assertIn("b.example.com", ctx.exception.detail)

            # 调大上限立即派发排队项（FIFO）。
            save_single_concurrency(manager, 2)
            self.assertTrue(started["b.example.com"].wait(2.0))
            self.assertFalse(started["c.example.com"].wait(0.1))
            save_single_concurrency(manager, 3)
            self.assertTrue(started["c.example.com"].wait(2.0))

            # 调小上限不打断在途项；新轮次排队。
            save_single_concurrency(manager, 1)
            for run_id in (run_a, run_b, run_c):
                self.assertEqual(
                    manager.get_run(run_id)["items"][0]["status"], "running"
                )
            run_d = start_single("d.example.com")
            self.assertFalse(started["d.example.com"].wait(0.1))
            self.assertEqual(
                manager.get_run(run_d)["items"][0]["status"], "pending"
            )

            # 有空位后按 FIFO 自动继续：在途数降到新上限以下才派发 d。
            release["a.example.com"].set()
            self.assertEqual(wait_manager_run(manager, run_a)["status"], "done")
            self.assertEqual(
                manager.get_run(run_b)["items"][0]["status"], "running"
            )
            self.assertEqual(
                manager.get_run(run_d)["items"][0]["status"], "pending"
            )
            release["b.example.com"].set()
            self.assertEqual(wait_manager_run(manager, run_b)["status"], "done")
            self.assertEqual(
                manager.get_run(run_c)["items"][0]["status"], "running"
            )
            self.assertEqual(
                manager.get_run(run_d)["items"][0]["status"], "pending"
            )
            release["c.example.com"].set()
            self.assertEqual(wait_manager_run(manager, run_c)["status"], "done")
            self.assertTrue(started["d.example.com"].wait(2.0))
            release["d.example.com"].set()
            self.assertEqual(wait_manager_run(manager, run_d)["status"], "done")
            self.assertEqual(
                manager.list_overview()["active_single_runs"], []
            )
            self.assertLessEqual(max_active, 3)
            self.assertGreaterEqual(max_active, 2)
            # 单站轮次持久化 lane，并在审计中记录 lane=single。
            self.assertEqual(manager.get_run(run_a)["lane"], "single")
            audits = [
                row
                for row in db.list_audit(50)
                if row["kind"] == "site_probe_run" and run_a in row["detail"]
            ]
            self.assertTrue(any("lane=single" in row["detail"] for row in audits))
        finally:
            for event in release.values():
                event.set()
            manager.shutdown()

    def test_cancel_queued_single_run_finalizes_immediately(self):
        started = threading.Event()
        release = threading.Event()

        def hook(site_id, host, proxies, egress):
            started.set()
            release.wait(5.0)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        manager = self.make_manager(hook)
        try:
            site_a = manager.add_site("a.example.com")
            site_b = manager.add_site("b.example.com")
            manager.update_settings(
                schedule_enabled=False,
                schedule_interval_minutes=60,
                egress_mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
                single_probe_concurrency=1,
            )
            run_a = manager.start_run(
                scope="selected", site_ids=[site_a["id"]]
            )["run_id"]
            self.assertTrue(started.wait(2.0))
            run_b = manager.start_run(
                scope="selected", site_ids=[site_b["id"]]
            )["run_id"]
            self.assertEqual(
                manager.get_run(run_b)["items"][0]["status"], "pending"
            )
            cancelled = manager.cancel_run(run_b)
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertFalse(cancelled["can_cancel"])
            self.assertEqual(manager.get_run(run_b)["status"], "cancelled")
            persisted = manager._store.get_persisted_run(run_b)  # noqa: SLF001
            self.assertIsNotNone(persisted)
            assert persisted is not None
            self.assertEqual(persisted["lane"], "single")
            self.assertEqual(persisted["status"], "cancelled")
            overview = manager.list_overview()
            self.assertEqual(
                [run["run_id"] for run in overview["active_single_runs"]],
                [run_a],
            )
            self.assertEqual(manager.history(int(site_b["id"]), 50)["items"], [])
            release.set()
            self.assertEqual(wait_manager_run(manager, run_a)["status"], "done")
        finally:
            release.set()
            manager.shutdown()

    def test_schedule_waits_for_single_host_release_without_postponing(self):
        started = threading.Event()
        release = threading.Event()

        def hook(site_id, host, proxies, egress):
            started.set()
            release.wait(5.0)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        manager = self.make_manager(hook)
        try:
            site = manager.add_site("example.com")
            manager.update_settings(
                schedule_enabled=True,
                schedule_interval_minutes=5,
                egress_mode="direct",
                doh_provider="cloudflare",
                probe_mode="minimal",
            )
            run_id = manager.start_run(
                scope="selected", site_ids=[site["id"]]
            )["run_id"]
            self.assertTrue(started.wait(2.0))
            # 仅因与活动单站主机重叠而无法启动：不推进到期时间。
            self.assertIsNone(manager.tick_schedule(self.fixed_now))
            self.assertEqual(manager._next_due_at, self.fixed_now)
            release.set()
            self.assertEqual(wait_manager_run(manager, run_id)["status"], "done")
            scheduled_id = manager.tick_schedule(self.fixed_now)
            self.assertIsNotNone(scheduled_id)
            snap = wait_manager_run(manager, str(scheduled_id))
            self.assertEqual(snap["trigger"], "scheduled")
            self.assertEqual(snap["lane"], "batch")
            self.assertEqual(snap["status"], "done")
        finally:
            release.set()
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
                    probe_mode=egress_arg.probe_mode,
                    ok_standard=egress_arg.ok_standard,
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
                    "http_status_error": 0,
                    "probe_error": 0,
                },
            },
        )
        self.assertIsNone(body["active_run"])
        self.assertEqual(body["active_single_runs"], [])
        self.assertIsNone(body["latest_run"])
        settings = body["settings"]
        self.assertFalse(settings["schedule_enabled"])
        self.assertEqual(settings["schedule_interval_minutes"], 60)
        self.assertEqual(settings["egress_mode"], "direct")
        self.assertEqual(settings["doh_provider"], "cloudflare")
        self.assertEqual(settings["probe_mode"], "minimal")
        self.assertEqual(settings["ok_standard"], "any_http")
        self.assertEqual(settings["probe_concurrency"], 32)
        self.assertEqual(settings["single_probe_concurrency"], 4)
        self.assertEqual(settings["next_run_at"], "")
        self.assertEqual(
            settings["proxy"],
            {
                "active": False,
                "enabled_count": 0,
                "total": 0,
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
                "probe_mode": "head",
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
        self.assertEqual(snap["probe_mode"], "minimal")
        self.assertEqual(snap["concurrency"], 32)
        self.assertTrue(all(item["probe_path"] == "/robots.txt" for item in snap["items"]))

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
            self.assertEqual(result["probe_mode"], "minimal")
            self.assertEqual(result["probe_path"], "/robots.txt")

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
        self.assertEqual(body["items"][0]["probe_mode"], "minimal")
        self.assertEqual(body["items"][0]["probe_path"], "/robots.txt")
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
        self.assertIn("probe_mode=minimal", detail)
        self.assertIn("concurrency=32", detail)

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
        # selected 包含所选暂停站点；不存在的 id 仍拒绝。
        response = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [disabled["id"]]},
        )
        self.assertEqual(response.status_code, 200, response.text)
        disabled_run = response.json()
        self.assertEqual(disabled_run["total"], 1)
        self.assertEqual(disabled_run["items"][0]["host"], "disabled.example.com")
        wait_run(self.client, disabled_run["run_id"])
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
        self.assertEqual(snap["total"], 2)
        self.assertEqual(
            [item["host"] for item in snap["items"]],
            ["enabled.example.com", "disabled.example.com"],
        )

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

    def test_lane_determination_manual_hosts_and_all(self):
        one = self.add_site("one.example.com")
        two = self.add_site("two.example.com")

        def post(payload: dict[str, Any]) -> dict[str, Any]:
            response = self.client.post(
                "/api/v1/site-probes/runs", json=payload
            )
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        r1 = post({"scope": "selected", "site_ids": [one["id"]]})
        self.assertEqual(r1["lane"], "single")
        wait_run(self.client, r1["run_id"])
        r2 = post(
            {
                "scope": "hosts",
                "hosts": ["one.example.com", "ONE.EXAMPLE.COM"],
            }
        )
        self.assertEqual(r2["lane"], "single")
        self.assertEqual(r2["total"], 1)
        wait_run(self.client, r2["run_id"])
        r3 = post(
            {"scope": "selected", "site_ids": [one["id"], two["id"]]}
        )
        self.assertEqual(r3["lane"], "batch")
        wait_run(self.client, r3["run_id"])
        r4 = post(
            {
                "scope": "hosts",
                "hosts": ["one.example.com", "three.example.com"],
            }
        )
        self.assertEqual(r4["lane"], "batch")
        self.assertEqual(r4["total"], 2)
        wait_run(self.client, r4["run_id"])
        # scope=all 即使仅 1 个启用站点也进入 batch 通道。
        self.client.patch(
            f"/api/v1/site-probes/sites/{two['id']}",
            json={"enabled": False},
        )
        r5 = post({"scope": "all"})
        self.assertEqual(r5["lane"], "batch")
        self.assertEqual(r5["total"], 1)
        wait_run(self.client, r5["run_id"])
        listed = self.client.get("/api/v1/site-probes/runs").json()
        self.assertTrue(all("lane" in item for item in listed["items"]))
        self.assertEqual(
            self.client.get(f"/api/v1/site-probes/runs/{r1['run_id']}").json()[
                "lane"
            ],
            "single",
        )

    def test_single_lane_parallel_with_batch_and_host_occupancy(self):
        first = self.add_site("first.example.com")
        second = self.add_site("second.example.com")
        third = self.add_site("third.example.com")
        first_started = threading.Event()
        third_started = threading.Event()
        release_first = threading.Event()
        release_third = threading.Event()

        def hook(site_id, host, proxies, egress):
            if host == "first.example.com":
                first_started.set()
                release_first.wait(5.0)
            if host == "third.example.com":
                third_started.set()
                release_third.wait(5.0)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        batch_id = ""
        single_id = ""
        try:
            batch = self.client.post(
                "/api/v1/site-probes/runs",
                json={
                    "scope": "selected",
                    "site_ids": [first["id"], second["id"]],
                },
            )
            self.assertEqual(batch.status_code, 200, batch.text)
            batch_id = batch.json()["run_id"]
            self.assertEqual(batch.json()["lane"], "batch")
            self.assertTrue(first_started.wait(2.0))
            # 批量占用的 first 拒绝单站请求，且不创建轮次。
            before_total = self.client.get(
                "/api/v1/site-probes/runs?limit=100"
            ).json()["total"]
            conflict = self.client.post(
                "/api/v1/site-probes/runs",
                json={"scope": "selected", "site_ids": [first["id"]]},
            )
            self.assertEqual(conflict.status_code, 409)
            self.assertIsInstance(conflict.json()["detail"], str)
            self.assertIn("first.example.com", conflict.json()["detail"])
            after_total = self.client.get(
                "/api/v1/site-probes/runs?limit=100"
            ).json()["total"]
            self.assertEqual(after_total, before_total)

            # third 未被批量占用：单站请求进入 single 通道并立即运行。
            single = self.client.post(
                "/api/v1/site-probes/runs",
                json={"scope": "selected", "site_ids": [third["id"]]},
            )
            self.assertEqual(single.status_code, 200, single.text)
            single_id = single.json()["run_id"]
            self.assertEqual(single.json()["lane"], "single")
            self.assertTrue(third_started.wait(2.0))
            overview = self.client.get("/api/v1/site-probes/sites").json()
            self.assertEqual(overview["active_run"]["run_id"], batch_id)
            self.assertEqual(
                [run["run_id"] for run in overview["active_single_runs"]],
                [single_id],
            )
            self.assertEqual(
                overview["active_single_runs"][0]["lane"], "single"
            )
            duplicate = self.client.post(
                "/api/v1/site-probes/runs",
                json={"scope": "selected", "site_ids": [third["id"]]},
            )
            self.assertEqual(duplicate.status_code, 409)
            self.assertIn("third.example.com", duplicate.json()["detail"])

            release_third.set()
            single_done = wait_run(self.client, single_id)
            self.assertEqual(single_done["status"], "done")
            self.assertEqual(single_done["lane"], "single")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                overview = self.client.get(
                    "/api/v1/site-probes/sites"
                ).json()
                if not overview["active_single_runs"]:
                    break
                time.sleep(0.01)
            self.assertEqual(overview["active_single_runs"], [])
            history = self.client.get(
                f"/api/v1/site-probes/sites/{third['id']}/history"
            ).json()
            self.assertEqual(len(history["items"]), 1)
            self.assertEqual(history["items"][0]["run_id"], single_id)
            audits = [
                row
                for row in db.list_audit(50)
                if row["kind"] == "site_probe_run"
                and single_id in row["detail"]
            ]
            self.assertTrue(
                any("lane=single" in row["detail"] for row in audits)
            )
        finally:
            release_first.set()
            release_third.set()
        batch_done = wait_run(self.client, batch_id)
        self.assertEqual(batch_done["status"], "done")
        self.assertEqual(batch_done["lane"], "batch")

    def test_batch_lane_conflicts_with_active_single_and_runs_in_parallel(self):
        site_a = self.add_site("a-single.example.com")
        site_b = self.add_site("b-single.example.com")
        single_started = threading.Event()
        batch_started = threading.Event()
        release_single = threading.Event()
        release_batch = threading.Event()

        def hook(site_id, host, proxies, egress):
            if host == "a-single.example.com":
                single_started.set()
                release_single.wait(5.0)
            if host == "b-single.example.com":
                batch_started.set()
                release_batch.wait(5.0)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        single_id = ""
        batch_id = ""
        try:
            single = self.client.post(
                "/api/v1/site-probes/runs",
                json={"scope": "selected", "site_ids": [site_a["id"]]},
            )
            self.assertEqual(single.status_code, 200, single.text)
            single_id = single.json()["run_id"]
            self.assertEqual(single.json()["lane"], "single")
            self.assertTrue(single_started.wait(2.0))
            # 批量目标与活动单站占用主机重叠 -> 409 主机冲突。
            conflict = self.client.post(
                "/api/v1/site-probes/runs",
                json={
                    "scope": "hosts",
                    "hosts": ["a-single.example.com", "extra.example.com"],
                },
            )
            self.assertEqual(conflict.status_code, 409)
            self.assertIn(
                "a-single.example.com", conflict.json()["detail"]
            )
            # 不重叠的批量可与单站并行。
            batch = self.client.post(
                "/api/v1/site-probes/runs",
                json={
                    "scope": "hosts",
                    "hosts": [
                        "b-single.example.com",
                        "other.example.com",
                    ],
                },
            )
            self.assertEqual(batch.status_code, 200, batch.text)
            batch_id = batch.json()["run_id"]
            self.assertEqual(batch.json()["lane"], "batch")
            self.assertTrue(batch_started.wait(2.0))
            overview = self.client.get("/api/v1/site-probes/sites").json()
            self.assertEqual(overview["active_run"]["run_id"], batch_id)
            self.assertEqual(
                [run["run_id"] for run in overview["active_single_runs"]],
                [single_id],
            )
            # 已有活动批量时再次发起批量：保持批量互斥文案。
            busy = self.client.post(
                "/api/v1/site-probes/runs",
                json={
                    "scope": "hosts",
                    "hosts": [
                        "b-single.example.com",
                        "another.example.com",
                    ],
                },
            )
            self.assertEqual(busy.status_code, 409)
            self.assertEqual(
                busy.json()["detail"],
                "已有拨测轮次正在运行，请等待完成或先取消",
            )
        finally:
            release_single.set()
            release_batch.set()
        self.assertEqual(wait_run(self.client, single_id)["lane"], "single")
        self.assertEqual(wait_run(self.client, batch_id)["lane"], "batch")

    def test_all_batch_orders_untested_sites_first(self):
        a = self.add_site("a.example.com")
        b = self.add_site("b.example.com")
        c = self.add_site("c.example.com")
        d = self.add_site("d.example.com")
        seed = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [a["id"], c["id"]]},
        )
        self.assertEqual(seed.status_code, 200, seed.text)
        wait_run(self.client, seed.json()["run_id"])
        all_run = self.client.post(
            "/api/v1/site-probes/runs", json={"scope": "all"}
        )
        self.assertEqual(all_run.status_code, 200, all_run.text)
        snap = all_run.json()
        self.assertEqual(snap["lane"], "batch")
        self.assertEqual(
            [item["host"] for item in snap["items"]],
            [
                "b.example.com",
                "d.example.com",
                "a.example.com",
                "c.example.com",
            ],
        )
        wait_run(self.client, snap["run_id"])
        # selected 不按已拨测状态重排。
        selected = self.client.post(
            "/api/v1/site-probes/runs",
            json={
                "scope": "selected",
                "site_ids": [c["id"], b["id"], a["id"]],
            },
        )
        self.assertEqual(selected.status_code, 200, selected.text)
        self.assertEqual(
            [item["host"] for item in selected.json()["items"]],
            ["c.example.com", "b.example.com", "a.example.com"],
        )
        wait_run(self.client, selected.json()["run_id"])

    def test_retry_lane_batch_for_multiple_targets(self):
        self.add_site("r1.example.com")
        self.add_site("r2.example.com")

        def hook(site_id, host, proxies, egress):
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
                verdict="probe_error",
            )

        self.hook = hook
        started = self.client.post(
            "/api/v1/site-probes/runs",
            json={
                "scope": "hosts",
                "hosts": ["r1.example.com", "r2.example.com"],
            },
        )
        self.assertEqual(started.status_code, 200, started.text)
        old_run = started.json()
        self.assertEqual(old_run["lane"], "batch")
        wait_run(self.client, old_run["run_id"])
        retried = self.client.post(
            f"/api/v1/site-probes/runs/{old_run['run_id']}/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["lane"], "batch")
        self.assertEqual(retry_snap["total"], 2)
        wait_run(self.client, retry_snap["run_id"])

    def test_proxy_settings_validation_and_run_uses_probe_proxy(self):
        self.add_site("example.com")
        base_settings = {
            "schedule_enabled": False,
            "schedule_interval_minutes": 60,
            "doh_provider": "cloudflare",
            "probe_mode": "head",
        }
        bad = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "egress_mode": "proxy"},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("代理", bad.json()["detail"])
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "egress_mode": "direct"},
        )
        self.assertEqual(response.status_code, 200)

        # 全局出口代理不再影响拨测代理可用性。
        global_saved = self.client.put(
            "/api/v1/proxy",
            json={
                "enabled": True,
                "mode": "round-robin",
                "proxies": [{"url": "http://127.0.0.1:7000", "enabled": True}],
            },
        )
        self.assertEqual(global_saved.status_code, 200, global_saved.text)
        probe_proxy = self.client.get("/api/v1/site-probes/proxy").json()
        self.assertFalse(probe_proxy["active"])
        self.assertEqual(probe_proxy["entries"], [])
        still_bad = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "egress_mode": "proxy"},
        )
        self.assertEqual(still_bad.status_code, 400)

        secret_proxy = "http://user:proxy-pass@127.0.0.1:7897"
        saved_proxy = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"url": secret_proxy, "enabled": True}]},
        )
        self.assertEqual(saved_proxy.status_code, 200, saved_proxy.text)
        proxy_body = saved_proxy.json()
        self.assertEqual(proxy_body["enabled_count"], 1)
        self.assertEqual(proxy_body["total"], 1)
        self.assertTrue(proxy_body["active"])
        self.assertEqual(proxy_body["entries"][0]["url"], "http://127.0.0.1:7897")
        self.assertTrue(proxy_body["entries"][0]["enabled"])
        proxy_id = proxy_body["entries"][0]["id"]
        self.assertNotIn("proxy-pass", saved_proxy.text)

        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                **base_settings,
                "egress_mode": "proxy",
                "doh_provider": "google",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        settings = response.json()
        self.assertEqual(settings["egress_mode"], "proxy")
        self.assertEqual(settings["doh_provider"], "google")
        self.assertEqual(settings["probe_mode"], "head")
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
                    "probe_mode": egress.probe_mode,
                }
            )
            return make_result(
                site_id,
                host,
                trigger="manual",
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        response = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(response.status_code, 200, response.text)
        snap = response.json()
        self.assertEqual(snap["egress_mode"], "proxy")
        self.assertEqual(snap["doh_provider"], "google")
        self.assertEqual(snap["probe_mode"], "head")
        run_id = snap["run_id"]
        terminal = wait_run(self.client, run_id)
        self.assertEqual(terminal["status"], "done")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["mode"], "proxy")
        self.assertEqual(seen[0]["provider"], "google")
        self.assertEqual(seen[0]["probe_mode"], "head")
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
        proxy_audits = [
            row
            for row in db.list_audit(20)
            if row["kind"] == "site_probe_proxy_config"
        ]
        self.assertEqual(len(proxy_audits), 1)
        self.assertIn("total=1", proxy_audits[0]["detail"])
        self.assertIn("enabled=1", proxy_audits[0]["detail"])
        self.assertNotIn("127.0.0.1:7897", proxy_audits[0]["detail"])

        # 当前为 proxy 模式时拒绝清空全部启用项。
        refused_proxy_save = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"id": proxy_id, "enabled": False}]},
        )
        self.assertEqual(refused_proxy_save.status_code, 400)
        self.assertIn("至少保留一个启用", refused_proxy_save.json()["detail"])

        # 切回直连后可停用；再切 proxy 模式会被拒绝。
        self.assertEqual(
            self.client.put(
                "/api/v1/site-probes/settings",
                json={**base_settings, "egress_mode": "direct"},
            ).status_code,
            200,
        )
        disabled_proxy = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"id": proxy_id, "enabled": False}]},
        )
        self.assertEqual(disabled_proxy.status_code, 200)
        self.assertFalse(disabled_proxy.json()["active"])
        refused_save = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "egress_mode": "proxy", "doh_provider": "google"},
        )
        self.assertEqual(refused_save.status_code, 400)

        # 模拟已保存设置仍为 proxy 但代理被外部停用：启动时再次拒绝，不回退直连。
        self.manager._store.save_settings(  # noqa: SLF001 - 构造异常状态
            schedule_enabled=False,
            schedule_interval_minutes=60,
            egress_mode="proxy",
            doh_provider="google",
            probe_mode="head",
            updated_at=NOW,
        )
        refused_run = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(refused_run.status_code, 400)
        self.assertIn("代理", refused_run.json()["detail"])

    def test_discover_proxy_endpoint_contract(self):
        fake = {
            "candidates": [
                {
                    "url": "http://127.0.0.1:7897",
                    "source": "mihomo_api",
                    "label": "Clash Verge 运行时 API · mixed-port",
                    "group": "Clash Verge",
                    "name": "运行时 API · mixed-port",
                    "elapsed_ms": 18,
                }
            ],
            "discovered": 3,
            "skipped": 2,
            "verified": False,
            "elapsed_ms": 45,
            "checked_at": NOW,
        }
        with mock.patch(
            "webui.backend.site_probes.manager.discover_proxy_entries",
            return_value=fake,
        ) as discover:
            response = self.client.get(
                "/api/v1/site-probes/proxy/discover?doh_provider=google"
            )
        self.assertEqual(response.status_code, 200, response.text)
        discover.assert_called_once_with("google", verify=False)
        self.assertEqual(response.json(), fake)
        verified_fake = {**fake, "verified": True}
        with mock.patch(
            "webui.backend.site_probes.manager.discover_proxy_entries",
            return_value=verified_fake,
        ) as discover:
            verified_response = self.client.get(
                "/api/v1/site-probes/proxy/discover?doh_provider=google&verify_connectivity=true"
            )
        self.assertEqual(verified_response.status_code, 200, verified_response.text)
        discover.assert_called_once_with("google", verify=True)
        self.assertEqual(verified_response.json(), verified_fake)
        self.assertNotIn("secret", response.text)
        self.assertEqual(
            self.client.get("/api/v1/site-probes/proxy").json()["total"], 0
        )
        bad = self.client.get(
            "/api/v1/site-probes/proxy/discover?doh_provider=bad"
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIsInstance(bad.json()["detail"], str)

    def test_probe_proxy_crud_validation_test_and_persistence(self):
        # 添加、去重、脱敏与排序。
        first = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [
                    {"url": "http://u:p@127.0.0.1:7890", "enabled": True},
                    {"url": "http://127.0.0.1:7897", "enabled": False},
                    {"url": "http://u:p@127.0.0.1:7890", "enabled": False},
                ]
            },
        )
        self.assertEqual(first.status_code, 200, first.text)
        body = first.json()
        self.assertEqual(len(body["entries"]), 2)
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["enabled_count"], 1)
        self.assertEqual(body["entries"][0]["url"], "http://127.0.0.1:7890")
        self.assertTrue(body["entries"][0]["enabled"])
        self.assertEqual(body["entries"][1]["url"], "http://127.0.0.1:7897")
        self.assertFalse(body["entries"][1]["enabled"])
        first_id = body["entries"][0]["id"]
        second_id = body["entries"][1]["id"]
        self.assertNotIn("u:p", first.text)

        # 已有条目只传 id 保留凭据与地址；可改启用状态。
        toggled = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [
                    {"id": first_id, "enabled": True},
                    {"id": second_id, "enabled": True},
                ]
            },
        )
        self.assertEqual(toggled.status_code, 200, toggled.text)
        self.assertEqual(toggled.json()["enabled_count"], 2)
        raw_rows = db.list_site_probe_proxies()
        self.assertEqual(raw_rows[0]["url"], "http://u:p@127.0.0.1:7890")
        self.assertEqual([row["id"] for row in raw_rows], [first_id, second_id])

        # 校验错误。
        for payload in (
            {"entries": [{"url": "socks5://127.0.0.1:10808", "enabled": True}]},
            {"entries": [{"url": "http://127.0.0.1:7890/path", "enabled": True}]},
            {"entries": [{"url": "", "enabled": True}]},
            {"entries": [{"id": "missing", "enabled": True}]},
            {
                "entries": [
                    {"url": f"http://127.0.0.1:{7000 + i}", "enabled": True}
                    for i in range(51)
                ]
            },
        ):
            response = self.client.put("/api/v1/site-probes/proxy", json=payload)
            self.assertEqual(response.status_code, 400, response.text)
            self.assertIn("detail", response.json())

        # 测试接口：使用草稿条目，逐条结果不泄露地址与凭据。
        def fake_test(url: str, provider: str) -> tuple[bool, int, str]:
            if "7890" in url:
                return True, 12, ""
            return False, 30, "代理连接失败"

        with mock.patch(
            "webui.backend.site_probes.manager.test_proxy_connectivity",
            side_effect=fake_test,
        ):
            tested = self.client.post(
                "/api/v1/site-probes/proxy/test",
                json={
                    "entries": [
                        {"id": first_id, "enabled": True},
                        {"url": "http://u:p@127.0.0.1:7897", "enabled": True},
                        {"url": "socks5://127.0.0.1:10808", "enabled": True},
                    ],
                    "doh_provider": "google",
                },
            )
        self.assertEqual(tested.status_code, 200, tested.text)
        self.assertTrue(tested.json()["checked_at"])
        self.assertIsNotNone(
            datetime.fromisoformat(tested.json()["checked_at"]).tzinfo
        )
        results = tested.json()["results"]
        self.assertEqual(len(results), 3)
        self.assertTrue(results[0]["ok"])
        self.assertEqual(results[0]["id"], first_id)
        self.assertEqual(results[0]["elapsed_ms"], 12)
        self.assertFalse(results[1]["ok"])
        self.assertEqual(results[1]["error"], "代理连接失败")
        self.assertFalse(results[2]["ok"])
        self.assertIn("格式错误", results[2]["error"])
        self.assertNotIn("u:p", tested.text)
        self.assertNotIn("127.0.0.1:7897", tested.text)
        empty_test = self.client.post(
            "/api/v1/site-probes/proxy/test", json={"entries": []}
        )
        self.assertEqual(empty_test.status_code, 400)

        # 重启后拨测代理与设置仍保留，API 仍只返回脱敏地址。
        self.manager.shutdown()
        self.manager = SiteProbeManager()
        self.patcher.stop()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()
        restored = self.client.get("/api/v1/site-probes/proxy")
        self.assertEqual(restored.status_code, 200)
        restored_body = restored.json()
        self.assertEqual(restored_body["total"], 2)
        self.assertEqual(restored_body["enabled_count"], 2)
        self.assertEqual(
            restored_body["entries"][0]["url"], "http://127.0.0.1:7890"
        )
        self.assertNotIn("u:p", restored.text)

    def test_run_freezes_proxy_snapshot_during_execution(self):
        self.add_site("example.com")
        saved = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [{"url": "http://127.0.0.1:7897", "enabled": True}]
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        proxy_id = saved.json()["entries"][0]["id"]
        self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "cloudflare",
                "probe_mode": "head",
            },
        )
        started = threading.Event()
        release = threading.Event()
        seen: list[Any] = []

        def hook(site_id, host, proxies, egress):
            started.set()
            release.wait(3.0)
            seen.append(proxies)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        response = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(response.status_code, 200, response.text)
        run_id = response.json()["run_id"]
        self.assertTrue(started.wait(2.0))
        # 运行中修改拨测代理不影响本轮冻结的 URL。
        changed = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [
                    {
                        "id": proxy_id,
                        "url": "http://127.0.0.1:9999",
                        "enabled": True,
                    }
                ]
            },
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        release.set()
        wait_run(self.client, run_id)
        self.assertEqual(
            seen,
            [{"http": "http://127.0.0.1:7897", "https": "http://127.0.0.1:7897"}],
        )

    def test_settings_validation_and_persistence(self):
        for interval in (4, 1441):
            response = self.client.put(
                "/api/v1/site-probes/settings",
                json={
                    "schedule_enabled": True,
                    "schedule_interval_minutes": interval,
                    "egress_mode": "direct",
                    "doh_provider": "cloudflare",
                    "probe_mode": "head",
                },
            )
            self.assertEqual(response.status_code, 400)
        invalid_mode = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "unknown",
            },
        )
        self.assertEqual(invalid_mode.status_code, 422)
        invalid_standard = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "head",
                "ok_standard": "http_2xx_3xx",
            },
        )
        self.assertEqual(invalid_standard.status_code, 422)
        self.assertIsInstance(invalid_standard.json()["detail"], str)
        for concurrency in (0, 201):
            bad_concurrency = self.client.put(
                "/api/v1/site-probes/settings",
                json={
                    "schedule_enabled": True,
                    "schedule_interval_minutes": 15,
                    "egress_mode": "direct",
                    "doh_provider": "google",
                    "probe_mode": "head",
                    "probe_concurrency": concurrency,
                },
            )
            self.assertEqual(bad_concurrency.status_code, 400)
            self.assertIsInstance(bad_concurrency.json()["detail"], str)
        bad_type = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "head",
                "probe_concurrency": "bad",
            },
        )
        self.assertEqual(bad_type.status_code, 422)
        self.assertIsInstance(bad_type.json()["detail"], str)
        for single_concurrency in (0, 33):
            bad_single = self.client.put(
                "/api/v1/site-probes/settings",
                json={
                    "schedule_enabled": True,
                    "schedule_interval_minutes": 15,
                    "egress_mode": "direct",
                    "doh_provider": "google",
                    "probe_mode": "head",
                    "single_probe_concurrency": single_concurrency,
                },
            )
            self.assertEqual(bad_single.status_code, 400)
            self.assertIsInstance(bad_single.json()["detail"], str)
        for bad_single_type in (True, "5", 1.5):
            bad_single = self.client.put(
                "/api/v1/site-probes/settings",
                json={
                    "schedule_enabled": True,
                    "schedule_interval_minutes": 15,
                    "egress_mode": "direct",
                    "doh_provider": "google",
                    "probe_mode": "head",
                    "single_probe_concurrency": bad_single_type,
                },
            )
            self.assertEqual(bad_single.status_code, 422)
            self.assertIsInstance(bad_single.json()["detail"], str)
        response = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "standard",
                "ok_standard": "http_200",
                "probe_concurrency": 64,
                "single_probe_concurrency": 7,
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        settings = response.json()
        self.assertTrue(settings["schedule_enabled"])
        self.assertEqual(settings["schedule_interval_minutes"], 15)
        self.assertEqual(settings["doh_provider"], "google")
        self.assertEqual(settings["probe_mode"], "standard")
        self.assertEqual(settings["ok_standard"], "http_200")
        self.assertEqual(settings["probe_concurrency"], 64)
        self.assertEqual(settings["single_probe_concurrency"], 7)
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
        self.assertEqual(restored["probe_mode"], "standard")
        self.assertEqual(restored["ok_standard"], "http_200")
        self.assertEqual(restored["probe_concurrency"], 64)
        self.assertEqual(restored["single_probe_concurrency"], 7)
        self.assertEqual(restored["updated_at"], settings["updated_at"])
        omitted = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": True,
                "schedule_interval_minutes": 15,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "standard",
                "probe_concurrency": 64,
                "single_probe_concurrency": 7,
            },
        )
        self.assertEqual(omitted.status_code, 200, omitted.text)
        self.assertEqual(omitted.json()["ok_standard"], "http_200")

    def test_ok_standard_override_freeze_retry_and_statistics(self):
        strict = self.add_site("strict.example.com")
        loose = self.add_site("loose.example.com")
        base_settings = {
            "schedule_enabled": False,
            "schedule_interval_minutes": 60,
            "egress_mode": "direct",
            "doh_provider": "cloudflare",
            "probe_mode": "minimal",
            "probe_concurrency": 8,
            "single_probe_concurrency": 4,
        }
        saved = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "ok_standard": "http_200"},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["ok_standard"], "http_200")
        patched = self.client.patch(
            f"/api/v1/site-probes/sites/{loose['id']}",
            json={"ok_standard_override": "any_http"},
        )
        self.assertEqual(patched.status_code, 200, patched.text)
        self.assertEqual(patched.json()["ok_standard_override"], "any_http")
        bad_override = self.client.patch(
            f"/api/v1/site-probes/sites/{loose['id']}",
            json={"ok_standard_override": "unknown"},
        )
        self.assertEqual(bad_override.status_code, 422)
        self.assertIsInstance(bad_override.json()["detail"], str)

        seen: list[tuple[str, str]] = []
        verdicts = ["http_status_error", "probe_error", "ok"]
        strict_calls = {"count": 0}

        def hook(site_id, host, proxies, egress):
            seen.append((host, egress.ok_standard))
            if host == "strict.example.com":
                index = strict_calls["count"]
                strict_calls["count"] += 1
                verdict = verdicts[index] if index < len(verdicts) else "ok"
            else:
                verdict = "ok"
            return make_result(
                site_id,
                host,
                probe_mode=egress.probe_mode,
                ok_standard=egress.ok_standard,
                verdict=verdict,
            )

        self.hook = hook
        started = self.client.post("/api/v1/site-probes/runs", json={"scope": "all"})
        self.assertEqual(started.status_code, 200, started.text)
        run = started.json()
        self.assertEqual(run["ok_standard"], "http_200")
        self.assertEqual(
            {item["host"]: item["ok_standard"] for item in run["items"]},
            {"strict.example.com": "http_200", "loose.example.com": "any_http"},
        )
        done = wait_run(self.client, run["run_id"])
        self.assertEqual(done["counts"]["ok"], 1)
        self.assertEqual(done["counts"]["http_status_error"], 1)
        self.assertEqual(done["counts"]["probe_error"], 0)
        done_items = {item["host"]: item for item in done["items"]}
        self.assertEqual(
            done_items["strict.example.com"]["verdict"], "http_status_error"
        )
        self.assertEqual(
            done_items["strict.example.com"]["result"]["ok_standard"], "http_200"
        )
        self.assertEqual(
            done_items["loose.example.com"]["result"]["ok_standard"], "any_http"
        )
        self.assertEqual(
            set(seen),
            {
                ("strict.example.com", "http_200"),
                ("loose.example.com", "any_http"),
            },
        )

        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertEqual(overview["counts"]["verdicts"]["http_status_error"], 1)
        self.assertEqual(overview["counts"]["verdicts"]["ok"], 1)
        sites_by_host = {site["host"]: site for site in overview["items"]}
        self.assertEqual(
            sites_by_host["strict.example.com"]["consecutive_failures"], 1
        )
        self.assertEqual(
            sites_by_host["loose.example.com"]["consecutive_failures"], 0
        )
        self.assertEqual(
            sites_by_host["strict.example.com"]["latest_result"]["ok_standard"],
            "http_200",
        )
        self.assertEqual(
            sites_by_host["loose.example.com"]["latest_result"]["ok_standard"],
            "any_http",
        )
        history = self.client.get(
            f"/api/v1/site-probes/sites/{strict['id']}/history"
        ).json()["items"]
        self.assertEqual(history[0]["ok_standard"], "http_200")
        self.assertEqual(history[0]["verdict"], "http_status_error")

        analytics = self.client.get(
            "/api/v1/site-probes/analytics/availability"
        ).json()
        self.assertEqual(analytics["summary"]["counts"]["ok"], 1)
        self.assertEqual(
            analytics["summary"]["counts"]["http_status_error"], 1
        )
        self.assertEqual(analytics["summary"]["site_abnormal"], 1)
        self.assertEqual(analytics["summary"]["availability"], 0.5)
        analytics_runs = self.client.get(
            "/api/v1/site-probes/analytics/runs"
        ).json()
        self.assertEqual(analytics_runs["items"][0]["run_id"], run["run_id"])
        self.assertEqual(analytics_runs["items"][0]["ok_standard"], "http_200")
        analytics_sites = self.client.get(
            f"/api/v1/site-probes/analytics/runs/{run['run_id']}/sites"
        ).json()
        analytics_by_host = {
            item["host"]: item for item in analytics_sites["items"]
        }
        self.assertEqual(
            analytics_by_host["strict.example.com"]["verdict"],
            "http_status_error",
        )
        self.assertEqual(
            analytics_by_host["strict.example.com"]["ok_standard"], "http_200"
        )
        self.assertEqual(
            [reason["code"] for reason in analytics_by_host["strict.example.com"]["reasons"]],
            ["test_reason"],
        )
        self.assertEqual(
            analytics_by_host["loose.example.com"]["ok_standard"], "any_http"
        )
        self.assertEqual(
            [reason["code"] for reason in done_items["strict.example.com"]["result"]["reasons"]],
            ["test_reason"],
        )

        single = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [strict["id"]]},
        )
        self.assertEqual(single.status_code, 200, single.text)
        single_snap = single.json()
        self.assertEqual(single_snap["ok_standard"], "http_200")
        single_done = wait_run(self.client, single_snap["run_id"])
        self.assertEqual(single_done["items"][0]["verdict"], "probe_error")
        self.assertEqual(
            single_done["items"][0]["result"]["ok_standard"], "http_200"
        )

        changed = self.client.put(
            "/api/v1/site-probes/settings",
            json={**base_settings, "ok_standard": "any_http"},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        changed_site = self.client.patch(
            f"/api/v1/site-probes/sites/{strict['id']}",
            json={"ok_standard_override": "any_http"},
        )
        self.assertEqual(changed_site.status_code, 200, changed_site.text)
        old_run = self.client.get(f"/api/v1/site-probes/runs/{run['run_id']}").json()
        self.assertEqual(old_run["ok_standard"], "http_200")
        self.assertEqual(
            {item["host"]: item["ok_standard"] for item in old_run["items"]},
            {"strict.example.com": "http_200", "loose.example.com": "any_http"},
        )

        retried = self.client.post(
            f"/api/v1/site-probes/runs/{single_snap['run_id']}/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["ok_standard"], "http_200")
        self.assertEqual(retry_snap["items"][0]["ok_standard"], "http_200")
        retry_done = wait_run(self.client, retry_snap["run_id"])
        self.assertEqual(retry_done["items"][0]["verdict"], "ok")
        self.assertEqual(
            retry_done["items"][0]["result"]["ok_standard"], "http_200"
        )
        self.assertEqual(seen[-1], ("strict.example.com", "http_200"))

        new_run = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [strict["id"]]},
        ).json()
        self.assertEqual(new_run["ok_standard"], "any_http")
        self.assertEqual(new_run["items"][0]["ok_standard"], "any_http")
        wait_run(self.client, new_run["run_id"])
        self.assertEqual(seen[-1], ("strict.example.com", "any_http"))
        audits = [
            row for row in db.list_audit(50) if row["kind"] == "site_probe_run"
        ]
        self.assertTrue(
            any(
                "ok_standard=http_200" in row["detail"]
                and "http_status_error=1" in row["detail"]
                for row in audits
            )
        )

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
        # 重启后内存清空，但终态轮次从 SQLite 返回完整快照。
        persisted = self.client.get(f"/api/v1/site-probes/runs/{run_id}")
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(persisted.json()["status"], "done")
        self.assertEqual(persisted.json()["items"][0]["host"], "example.com")
        self.assertFalse(persisted.json()["can_cancel"])
        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNone(overview["active_run"])
        self.assertEqual(overview["latest_run"]["run_id"], run_id)
        self.assertEqual(overview["items"][0]["latest_result"]["run_id"], run_id)
        history = self.client.get(
            f"/api/v1/site-probes/sites/{site['id']}/history"
        ).json()
        self.assertEqual(len(history["items"]), 1)


    def test_site_source_overrides_bulk_and_update(self):
        created = self.add_site("manual.example.com", "主站")
        self.assertEqual(created["source"], "manual")
        self.assertEqual(created["source_label"], "")
        self.assertEqual(created["probe_mode_override"], "inherit")
        self.assertEqual(created["egress_override"], "inherit")

        patched = self.client.patch(
            f"/api/v1/site-probes/sites/{created['id']}",
            json={
                "probe_mode_override": "minimal",
                "egress_override": "direct",
                "enabled": False,
            },
        )
        self.assertEqual(patched.status_code, 200, patched.text)
        body = patched.json()
        self.assertEqual(body["probe_mode_override"], "minimal")
        self.assertEqual(body["egress_override"], "direct")
        self.assertFalse(body["enabled"])

        refused_proxy = self.client.patch(
            f"/api/v1/site-probes/sites/{created['id']}",
            json={"egress_override": "proxy"},
        )
        self.assertEqual(refused_proxy.status_code, 400)
        self.assertIn("代理", refused_proxy.json()["detail"])
        unchanged = self.client.get("/api/v1/site-probes/sites").json()["items"][0]
        self.assertEqual(unchanged["egress_override"], "direct")

        bad_override = self.client.patch(
            f"/api/v1/site-probes/sites/{created['id']}",
            json={"probe_mode_override": "unknown"},
        )
        self.assertEqual(bad_override.status_code, 422)

        bulk = self.client.post(
            "/api/v1/site-probes/sites/bulk",
            json={
                "content": "manual.example.com\nnew.example.com\nnew.example.com\ncf.example.com\nbad host",
                "source": "cloudflare",
                "source_label": "Cloudflare · 测试账号",
            },
        )
        self.assertEqual(bulk.status_code, 200, bulk.text)
        bulk_body = bulk.json()
        self.assertEqual(bulk_body["added"], 2)
        self.assertEqual(bulk_body["existing"], 2)
        self.assertEqual(bulk_body["invalid"], 1)
        self.assertEqual(
            bulk_body["added_hosts"], ["new.example.com", "cf.example.com"]
        )
        self.assertEqual(
            bulk_body["existing_hosts"],
            ["manual.example.com", "new.example.com"],
        )
        sites = {
            item["host"]: item
            for item in self.client.get("/api/v1/site-probes/sites").json()["items"]
        }
        self.assertEqual(sites["manual.example.com"]["source"], "manual")
        self.assertEqual(sites["manual.example.com"]["note"], "主站")
        self.assertEqual(sites["manual.example.com"]["probe_mode_override"], "minimal")
        self.assertEqual(sites["new.example.com"]["source"], "cloudflare")
        self.assertEqual(
            sites["new.example.com"]["source_label"], "Cloudflare · 测试账号"
        )

    def test_site_probe_path_override_validation_freeze_and_retry(self):
        ok_site = self.add_site("ok-path.example.com")
        fail_site = self.add_site("fail-path.example.com")
        self.assertEqual(ok_site["probe_path_override"], "")
        self.assertEqual(ok_site["probe_path"], "/robots.txt")
        for bad in [
            "healthz",
            "//example.com/healthz",
            "https://example.com/healthz",
            "/health?x=1",
            "/health#frag",
            "/health path",
            "/a/../b",
            "/" + "a" * 200,
        ]:
            response = self.client.patch(
                f"/api/v1/site-probes/sites/{ok_site['id']}",
                json={"probe_path_override": bad},
            )
            self.assertEqual(response.status_code, 400, (bad, response.text))
            self.assertIsInstance(response.json()["detail"], str)
        unchanged = self.client.get("/api/v1/site-probes/sites").json()["items"]
        by_id = {item["id"]: item for item in unchanged}
        self.assertEqual(by_id[ok_site["id"]]["probe_path_override"], "")
        self.assertEqual(by_id[ok_site["id"]]["probe_path"], "/robots.txt")

        patched_ok = self.client.patch(
            f"/api/v1/site-probes/sites/{ok_site['id']}",
            json={"probe_path_override": "/healthz"},
        )
        self.assertEqual(patched_ok.status_code, 200, patched_ok.text)
        self.assertEqual(patched_ok.json()["probe_path_override"], "/healthz")
        self.assertEqual(patched_ok.json()["probe_path"], "/healthz")
        patched_fail = self.client.patch(
            f"/api/v1/site-probes/sites/{fail_site['id']}",
            json={"probe_path_override": "/status"},
        )
        self.assertEqual(patched_fail.status_code, 200, patched_fail.text)
        saved_settings = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "cloudflare",
                "probe_mode": "head",
                "probe_concurrency": 12,
            },
        )
        self.assertEqual(saved_settings.status_code, 200, saved_settings.text)

        seen_paths: dict[str, str] = {}

        def hook(site_id, host, proxies, egress):
            seen_paths[host] = egress.probe_path
            verdict = (
                "probe_error" if host == "fail-path.example.com" else "ok"
            )
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
                verdict=verdict,
            )

        self.hook = hook
        started = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(started.status_code, 200, started.text)
        original = started.json()
        old_run_id = original["run_id"]
        self.assertEqual(original["concurrency"], 12)
        item_paths = {item["host"]: item["probe_path"] for item in original["items"]}
        self.assertEqual(item_paths["ok-path.example.com"], "/healthz")
        self.assertEqual(item_paths["fail-path.example.com"], "/status")
        terminal = wait_run(self.client, old_run_id)
        self.assertEqual(seen_paths["ok-path.example.com"], "/healthz")
        self.assertEqual(seen_paths["fail-path.example.com"], "/status")
        by_host = {item["host"]: item for item in terminal["items"]}
        self.assertEqual(by_host["ok-path.example.com"]["result"]["probe_path"], "/healthz")
        history = self.client.get(
            f"/api/v1/site-probes/sites/{ok_site['id']}/history"
        ).json()
        self.assertEqual(history["items"][0]["probe_path"], "/healthz")
        self.assertEqual(history["items"][0]["robots"]["path"], "/healthz")

        # 修改当前配置后重试，仍沿用原轮次冻结的路径、方式、并发与 DoH。
        changed = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "standard",
                "probe_concurrency": 5,
            },
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.client.patch(
            f"/api/v1/site-probes/sites/{fail_site['id']}",
            json={"probe_path_override": "/changed"},
        )
        retried = self.client.post(
            f"/api/v1/site-probes/runs/{old_run_id}/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["concurrency"], 12)
        self.assertEqual(retry_snap["probe_mode"], "head")
        self.assertEqual(retry_snap["doh_provider"], "cloudflare")
        self.assertEqual(retry_snap["items"][0]["probe_path"], "/status")
        wait_run(self.client, retry_snap["run_id"])
        self.assertEqual(seen_paths["fail-path.example.com"], "/status")

        # 清空单站覆盖回到默认路径。
        cleared = self.client.patch(
            f"/api/v1/site-probes/sites/{fail_site['id']}",
            json={"probe_path_override": ""},
        )
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertEqual(cleared.json()["probe_path_override"], "")
        self.assertEqual(cleared.json()["probe_path"], "/robots.txt")

    def test_override_egress_priority_and_proxy_validation(self):
        saved_proxy = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"url": "http://127.0.0.1:7890", "enabled": True}]},
        )
        self.assertEqual(saved_proxy.status_code, 200, saved_proxy.text)
        proxy_id = saved_proxy.json()["entries"][0]["id"]
        a = self.add_site("a.example.com")
        b = self.add_site("b.example.com")
        c = self.add_site("c.example.com")
        patched_b = self.client.patch(
            f"/api/v1/site-probes/sites/{b['id']}",
            json={"egress_override": "proxy"},
        )
        self.assertEqual(patched_b.status_code, 200, patched_b.text)
        patched_c = self.client.patch(
            f"/api/v1/site-probes/sites/{c['id']}",
            json={"egress_override": "direct", "probe_mode_override": "minimal"},
        )
        self.assertEqual(patched_c.status_code, 200, patched_c.text)

        # 单站覆盖为代理时，清空启用代理被拒绝。
        blocked_disable = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"id": proxy_id, "enabled": False}]},
        )
        self.assertEqual(blocked_disable.status_code, 400)
        self.assertIn("至少保留一个启用", blocked_disable.json()["detail"])

        seen: dict[str, dict[str, Any]] = {}

        def hook(site_id, host, proxies, egress):
            seen[host] = {
                "proxies": proxies,
                "mode": egress.mode,
                "probe_mode": egress.probe_mode,
            }
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        # 全局直连：a 直连、b 单站覆盖代理、c 单站直连 + 极简。
        started = self.client.post("/api/v1/site-probes/runs", json={"scope": "all"})
        self.assertEqual(started.status_code, 200, started.text)
        snap = wait_run(self.client, started.json()["run_id"])
        items = {item["host"]: item for item in snap["items"]}
        self.assertEqual(items["a.example.com"]["egress_mode"], "direct")
        self.assertEqual(items["b.example.com"]["egress_mode"], "proxy")
        self.assertEqual(items["b.example.com"]["probe_mode"], "minimal")
        self.assertEqual(items["c.example.com"]["egress_mode"], "direct")
        self.assertEqual(items["c.example.com"]["probe_mode"], "minimal")
        self.assertIsNone(seen["a.example.com"]["proxies"])
        self.assertEqual(
            seen["b.example.com"]["proxies"],
            {"http": "http://127.0.0.1:7890", "https": "http://127.0.0.1:7890"},
        )
        self.assertIsNone(seen["c.example.com"]["proxies"])
        self.assertEqual(seen["c.example.com"]["probe_mode"], "minimal")

        # 单次显式选择优先于单站覆盖（直连覆盖也可被单次强制代理）。
        started = self.client.post(
            "/api/v1/site-probes/runs",
            json={
                "scope": "selected",
                "site_ids": [c["id"]],
                "egress_override": "proxy",
            },
        )
        self.assertEqual(started.status_code, 200, started.text)
        snap = wait_run(self.client, started.json()["run_id"])
        self.assertEqual(snap["egress_override"], "proxy")
        self.assertEqual(snap["egress_mode"], "proxy")
        self.assertEqual(snap["items"][0]["egress_mode"], "proxy")
        self.assertEqual(snap["items"][0]["probe_mode"], "minimal")
        self.assertEqual(seen["c.example.com"]["mode"], "proxy")

        started = self.client.post(
            "/api/v1/site-probes/runs",
            json={
                "scope": "selected",
                "site_ids": [b["id"]],
                "egress_override": "direct",
            },
        )
        self.assertEqual(started.status_code, 200, started.text)
        snap = wait_run(self.client, started.json()["run_id"])
        self.assertEqual(snap["items"][0]["egress_mode"], "direct")
        self.assertIsNone(seen["b.example.com"]["proxies"])

        # 清掉单站代理覆盖后可停用唯一代理；全局 proxy 无启用代理保存被拒。
        self.client.patch(
            f"/api/v1/site-probes/sites/{b['id']}",
            json={"egress_override": "inherit"},
        )
        disabled = self.client.put(
            "/api/v1/site-probes/proxy",
            json={"entries": [{"id": proxy_id, "enabled": False}]},
        )
        self.assertEqual(disabled.status_code, 200, disabled.text)
        refused_settings = self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "cloudflare",
                "probe_mode": "head",
            },
        )
        self.assertEqual(refused_settings.status_code, 400)
        self.assertIn("代理", refused_settings.json()["detail"])

    def test_hosts_scope_one_off_existing_site_and_validation(self):
        existing = self.add_site("existing.example.com", "保留")
        self.client.patch(
            f"/api/v1/site-probes/sites/{existing['id']}",
            json={"enabled": False, "probe_mode_override": "minimal"},
        )
        started = self.client.post(
            "/api/v1/site-probes/runs",
            json={
                "scope": "hosts",
                "hosts": [
                    "https://Existing.example.com/x",
                    "oneoff.example.com",
                    "ONEOFF.example.com",
                ],
            },
        )
        self.assertEqual(started.status_code, 200, started.text)
        snap = started.json()
        self.assertEqual(snap["scope"], "hosts")
        self.assertEqual(snap["total"], 2)
        self.assertEqual(
            [(item["host"], item["site_id"]) for item in snap["items"]],
            [("existing.example.com", existing["id"]), ("oneoff.example.com", None)],
        )
        self.assertEqual(snap["items"][0]["probe_mode"], "minimal")
        self.assertEqual(snap["items"][1]["probe_mode"], "minimal")
        self.assertEqual(snap["items"][1]["probe_path"], "/robots.txt")
        terminal = wait_run(self.client, snap["run_id"])
        self.assertEqual(terminal["items"][1]["result"]["site_id"], None)

        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertEqual([item["host"] for item in overview["items"]], ["existing.example.com"])
        by_host = {item["host"]: item for item in overview["items"]}
        self.assertEqual(
            by_host["existing.example.com"]["latest_result"]["run_id"],
            snap["run_id"],
        )
        self.assertEqual(by_host["existing.example.com"]["note"], "保留")
        history = self.client.get(
            f"/api/v1/site-probes/sites/{existing['id']}/history"
        ).json()
        self.assertEqual(len(history["items"]), 1)

        for payload in (
            {"scope": "hosts"},
            {"scope": "hosts", "hosts": ["bad host"]},
            {
                "scope": "hosts",
                "hosts": [f"s{i}.example.com" for i in range(2001)],
            },
        ):
            response = self.client.post("/api/v1/site-probes/runs", json=payload)
            self.assertEqual(response.status_code, 400, response.text)

        # 删除站点后一次性轮次详情仍完整保留。
        self.client.delete(f"/api/v1/site-probes/sites/{existing['id']}")
        run_detail = self.client.get(
            f"/api/v1/site-probes/runs/{snap['run_id']}"
        ).json()
        self.assertEqual(len(run_detail["items"]), 2)
        self.assertEqual(run_detail["items"][1]["host"], "oneoff.example.com")

    def test_run_persistence_retry_probe_error_and_frozen_params(self):
        ok_site = self.add_site("ok.example.com")
        fail_site = self.add_site("probe-fail.example.com")
        self.client.patch(
            f"/api/v1/site-probes/sites/{fail_site['id']}",
            json={"probe_mode_override": "minimal"},
        )

        seen_probe_modes: dict[str, str] = {}

        def hook(site_id, host, proxies, egress):
            seen_probe_modes[host] = egress.probe_mode
            verdict = "probe_error" if host == "probe-fail.example.com" else "ok"
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
                verdict=verdict,
            )

        self.hook = hook
        started = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(started.status_code, 200, started.text)
        old_run_id = started.json()["run_id"]
        old_terminal = wait_run(self.client, old_run_id)
        self.assertEqual(old_terminal["retryable_count"], 1)
        retryable = {item["host"]: item["retryable"] for item in old_terminal["items"]}
        self.assertFalse(retryable["ok.example.com"])
        self.assertTrue(retryable["probe-fail.example.com"])
        self.assertEqual(seen_probe_modes["probe-fail.example.com"], "minimal")

        # 删除故障站点并修改全局设置，验证重试沿用原轮次冻结参数。
        self.client.delete(f"/api/v1/site-probes/sites/{fail_site['id']}")
        self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "standard",
            },
        )
        retried = self.client.post(
            f"/api/v1/site-probes/runs/{old_run_id}/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        new_snap = retried.json()
        self.assertNotEqual(new_snap["run_id"], old_run_id)
        self.assertEqual(new_snap["retry_of"], old_run_id)
        self.assertEqual(new_snap["trigger"], "manual")
        self.assertEqual(new_snap["lane"], "single")
        self.assertEqual(new_snap["total"], 1)
        self.assertEqual(new_snap["doh_provider"], "cloudflare")
        self.assertEqual(new_snap["items"][0]["host"], "probe-fail.example.com")
        self.assertIsNone(new_snap["items"][0]["site_id"])
        self.assertEqual(new_snap["items"][0]["probe_mode"], "minimal")
        self.assertEqual(new_snap["items"][0]["egress_mode"], "direct")
        wait_run(self.client, new_snap["run_id"])

        # 旧轮次快照不变。
        old_after = self.client.get(f"/api/v1/site-probes/runs/{old_run_id}").json()
        self.assertEqual(old_after["status"], "done")
        self.assertEqual(old_after["total"], 2)
        self.assertEqual(old_after["retry_of"], "")
        self.assertEqual(
            [item["host"] for item in old_after["items"]],
            ["ok.example.com", "probe-fail.example.com"],
        )

        # 无重试项返回 400；不存在返回 404。
        ok_only = self.client.post(
            "/api/v1/site-probes/runs",
            json={"scope": "selected", "site_ids": [ok_site["id"]]},
        )
        self.assertEqual(ok_only.status_code, 200, ok_only.text)
        ok_run_id = ok_only.json()["run_id"]
        wait_run(self.client, ok_run_id)
        no_retry = self.client.post(
            f"/api/v1/site-probes/runs/{ok_run_id}/retry"
        )
        self.assertEqual(no_retry.status_code, 400)
        missing = self.client.post("/api/v1/site-probes/runs/sp-missing/retry")
        self.assertEqual(missing.status_code, 404)
        history_ok = self.client.get(
            f"/api/v1/site-probes/sites/{ok_site['id']}/history"
        ).json()
        self.assertEqual(len(history_ok["items"]), 2)

    def test_cancel_retry_unfinished_uses_frozen_proxy_and_active_conflict(self):
        first = self.add_site("first.example.com")
        second = self.add_site("second.example.com")
        saved = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [
                    {"url": "http://user:pass@127.0.0.1:7897", "enabled": True}
                ]
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        proxy_id = saved.json()["entries"][0]["id"]
        self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "proxy",
                "doh_provider": "cloudflare",
                "probe_mode": "head",
            },
        )
        second_started = threading.Event()
        release = threading.Event()
        blocked_host = "second.example.com"
        seen_retry_proxies: list[Any] = []
        retry_started = threading.Event()
        retry_release = threading.Event()

        def hook(site_id, host, proxies, egress):
            if host == blocked_host and not retry_started.is_set():
                second_started.set()
                release.wait(3.0)
            if retry_started.is_set():
                seen_retry_proxies.append(proxies)
                retry_release.wait(3.0)
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
            )

        self.hook = hook
        started = self.client.post("/api/v1/site-probes/runs", json={})
        self.assertEqual(started.status_code, 200, started.text)
        old_run_id = started.json()["run_id"]
        self.assertTrue(second_started.wait(2.0))
        wait_run(self.client, old_run_id, lambda snap: snap["processed"] >= 1)
        cancel = self.client.post(f"/api/v1/site-probes/runs/{old_run_id}/cancel")
        self.assertEqual(cancel.status_code, 200)
        release.set()
        terminal = wait_run(self.client, old_run_id)
        self.assertEqual(terminal["status"], "cancelled")
        by_host = {item["host"]: item for item in terminal["items"]}
        self.assertEqual(by_host["first.example.com"]["status"], "done")
        self.assertEqual(by_host["second.example.com"]["status"], "cancelled")
        self.assertEqual(
            by_host["second.example.com"]["incomplete_reason"], "已取消，未执行"
        )
        self.assertEqual(terminal["retryable_count"], 1)
        self.assertEqual(
            len(
                self.client.get(
                    f"/api/v1/site-probes/sites/{first['id']}/history"
                ).json()["items"]
            ),
            1,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/site-probes/sites/{second['id']}/history"
            ).json()["items"],
            [],
        )

        # 修改代理与全局设置；重试取消项仍使用旧轮次冻结的代理和出口。
        changed = self.client.put(
            "/api/v1/site-probes/proxy",
            json={
                "entries": [
                    {
                        "id": proxy_id,
                        "url": "http://127.0.0.1:9999",
                        "enabled": True,
                    }
                ]
            },
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.client.put(
            "/api/v1/site-probes/settings",
            json={
                "schedule_enabled": False,
                "schedule_interval_minutes": 60,
                "egress_mode": "direct",
                "doh_provider": "google",
                "probe_mode": "standard",
            },
        )
        retry_started.set()
        retried = self.client.post(f"/api/v1/site-probes/runs/{old_run_id}/retry")
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["retry_of"], old_run_id)
        self.assertEqual(retry_snap["egress_mode"], "proxy")
        self.assertEqual(retry_snap["egress_override"], "inherit")
        self.assertEqual(retry_snap["doh_provider"], "cloudflare")
        self.assertEqual(retry_snap["total"], 1)
        self.assertEqual(retry_snap["items"][0]["host"], "second.example.com")
        self.assertEqual(retry_snap["items"][0]["egress_mode"], "proxy")
        self.assertEqual(retry_snap["items"][0]["probe_mode"], "head")
        self.assertTrue(retry_started.is_set() and not retry_release.is_set())
        # 已有活动轮次时再次重试旧轮次返回 409；取消活动轮次也返回 409 冲突判断在终态后。
        conflict = self.client.post(
            f"/api/v1/site-probes/runs/{old_run_id}/retry"
        )
        self.assertEqual(conflict.status_code, 409)
        cancel_retry = self.client.post(
            f"/api/v1/site-probes/runs/{retry_snap['run_id']}/cancel"
        )
        self.assertEqual(cancel_retry.status_code, 200)
        retry_release.set()
        retry_terminal = wait_run(self.client, retry_snap["run_id"])
        self.assertIn(retry_terminal["status"], {"cancelled", "done"})
        self.assertTrue(seen_retry_proxies)
        self.assertEqual(
            seen_retry_proxies[0],
            {
                "http": "http://user:pass@127.0.0.1:7897",
                "https": "http://user:pass@127.0.0.1:7897",
            },
        )
        # 终态轮次取消返回 409；内存外持久化轮次取消也返回 409。
        late_cancel = self.client.post(
            f"/api/v1/site-probes/runs/{old_run_id}/cancel"
        )
        self.assertEqual(late_cancel.status_code, 409)

    def test_restart_recovery_marks_interrupted_and_retryable(self):
        one = self.add_site("one.example.com")
        self.add_site("two.example.com")
        now = datetime.now(timezone.utc)
        snapshot = {
            "run_id": "sp-interrupted",
            "trigger": "manual",
            "status": "running",
            "scope": "all",
            "egress_mode": "direct",
            "egress_override": "inherit",
            "retry_of": "",
            "doh_provider": "cloudflare",
            "probe_mode": "head",
            "total": 2,
            "counts": {
                "ok": 0,
                "suspected_suspended": 0,
                "dns_error": 0,
                "web_unreachable": 0,
                "probe_error": 0,
            },
            "started_at": (now - timedelta(seconds=5)).isoformat(
                timespec="milliseconds"
            ),
        }
        internal_items = [
            {
                "site_id": one["id"],
                "host": "one.example.com",
                "egress_mode": "direct",
                "probe_mode": "minimal",
                "proxy_url": "",
            },
            {
                "site_id": None,
                "host": "two.example.com",
                "egress_mode": "direct",
                "probe_mode": "head",
                "proxy_url": "",
            },
        ]
        self.manager._store.create_run(snapshot, internal_items, (), now)
        done_result = make_result(
            one["id"],
            "one.example.com",
            run_id="sp-interrupted",
            probe_mode="minimal",
        ).model_dump()
        db.save_site_probe_item_done(
            "sp-interrupted",
            0,
            verdict="ok",
            result_json=json.dumps(done_result, ensure_ascii=False),
            result_row=None,
        )
        self.manager.shutdown()
        self.manager = SiteProbeManager(checker_factory=lambda egress: FakeChecker(egress))
        self.patcher.stop()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()

        detail = self.client.get("/api/v1/site-probes/runs/sp-interrupted")
        self.assertEqual(detail.status_code, 200, detail.text)
        body = detail.json()
        self.assertEqual(body["status"], "interrupted")
        self.assertEqual(body["lane"], "batch")
        self.assertEqual(body["processed"], 1)
        self.assertEqual(body["retryable_count"], 1)
        self.assertFalse(body["can_cancel"])
        self.assertEqual(body["counts"]["ok"], 1)
        items = {item["host"]: item for item in body["items"]}
        self.assertEqual(items["one.example.com"]["status"], "done")
        self.assertEqual(items["one.example.com"]["result"]["verdict"], "ok")
        self.assertEqual(
            items["two.example.com"]["incomplete_reason"],
            "服务重启中断，未执行",
        )
        self.assertEqual(items["two.example.com"]["status"], "cancelled")
        self.assertTrue(items["two.example.com"]["retryable"])
        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNone(overview["active_run"])
        self.assertEqual(overview["latest_run"]["status"], "interrupted")
        listed = self.client.get(
            "/api/v1/site-probes/runs?status=interrupted&q=two.example.com"
        )
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual(listed.json()["total"], 1)
        self.assertEqual(listed.json()["items"][0]["run_id"], "sp-interrupted")

        retried = self.client.post(
            "/api/v1/site-probes/runs/sp-interrupted/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["retry_of"], "sp-interrupted")
        self.assertEqual(retry_snap["total"], 1)
        self.assertEqual(retry_snap["items"][0]["host"], "two.example.com")
        wait_run(self.client, retry_snap["run_id"])

    def test_restart_recovery_keeps_single_lane(self):
        site = self.add_site("recover.example.com")
        now = datetime.now(timezone.utc)
        snapshot = {
            "run_id": "sp-single-interrupted",
            "trigger": "manual",
            "status": "running",
            "scope": "selected",
            "lane": "single",
            "egress_mode": "direct",
            "egress_override": "inherit",
            "retry_of": "",
            "doh_provider": "cloudflare",
            "probe_mode": "minimal",
            "concurrency": 4,
            "total": 1,
            "counts": {
                "ok": 0,
                "suspected_suspended": 0,
                "dns_error": 0,
                "web_unreachable": 0,
                "probe_error": 0,
            },
            "started_at": (now - timedelta(seconds=5)).isoformat(
                timespec="milliseconds"
            ),
        }
        internal_items = [
            {
                "site_id": site["id"],
                "host": "recover.example.com",
                "egress_mode": "direct",
                "probe_mode": "minimal",
                "proxy_url": "",
            }
        ]
        self.manager._store.create_run(snapshot, internal_items, (), now)
        self.manager.shutdown()
        self.manager = SiteProbeManager(
            checker_factory=lambda egress: FakeChecker(egress)
        )
        self.patcher.stop()
        self.patcher = mock.patch.object(
            deps, "get_site_probe_manager", return_value=self.manager
        )
        self.patcher.start()

        detail = self.client.get(
            "/api/v1/site-probes/runs/sp-single-interrupted"
        )
        self.assertEqual(detail.status_code, 200, detail.text)
        body = detail.json()
        self.assertEqual(body["status"], "interrupted")
        self.assertEqual(body["lane"], "single")
        self.assertEqual(body["items"][0]["status"], "cancelled")
        self.assertTrue(body["items"][0]["retryable"])
        overview = self.client.get("/api/v1/site-probes/sites").json()
        self.assertIsNone(overview["active_run"])
        self.assertEqual(overview["active_single_runs"], [])
        retried = self.client.post(
            "/api/v1/site-probes/runs/sp-single-interrupted/retry"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        retry_snap = retried.json()
        self.assertEqual(retry_snap["lane"], "single")
        self.assertEqual(retry_snap["total"], 1)
        self.assertEqual(
            retry_snap["items"][0]["host"], "recover.example.com"
        )
        wait_run(self.client, retry_snap["run_id"])

    def test_run_list_filters_pagination_and_deleted_site_snapshot(self):
        site = self.add_site("list.example.com")
        state = {"verdict": "ok"}

        def hook(site_id, host, proxies, egress):
            return make_result(
                site_id,
                host,
                egress_mode=egress.mode,
                probe_mode=egress.probe_mode,
                verdict=state["verdict"],
            )

        self.hook = hook
        ids = []
        for verdict in ("ok", "probe_error"):
            state["verdict"] = verdict
            start = self.client.post("/api/v1/site-probes/runs", json={})
            ids.append(start.json()["run_id"])
            wait_run(self.client, ids[-1])

        listing = self.client.get("/api/v1/site-probes/runs")
        self.assertEqual(listing.status_code, 200, listing.text)
        body = listing.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual([item["run_id"] for item in body["items"]], list(reversed(ids)))
        self.assertEqual(body["items"][0]["status"], "done")
        self.assertEqual(body["items"][0]["retryable_count"], 1)
        self.assertEqual(body["items"][1]["retryable_count"], 0)

        filtered = self.client.get(
            "/api/v1/site-probes/runs?status=interrupted"
        ).json()
        self.assertEqual(filtered["total"], 0)
        search = self.client.get(
            "/api/v1/site-probes/runs?q=list.example.com&limit=1&offset=1"
        ).json()
        self.assertEqual(search["total"], 2)
        self.assertEqual(len(search["items"]), 1)
        self.assertEqual(search["limit"], 1)
        self.assertEqual(search["offset"], 1)
        by_id = self.client.get(f"/api/v1/site-probes/runs?q={ids[0][3:]}")
        self.assertEqual(by_id.status_code, 200)
        self.assertEqual(by_id.json()["total"], 1)
        self.assertEqual(by_id.json()["items"][0]["run_id"], ids[0])
        bad_status = self.client.get("/api/v1/site-probes/runs?status=bad")
        self.assertEqual(bad_status.status_code, 400)
        clamped = self.client.get("/api/v1/site-probes/runs?limit=500&offset=-5")
        self.assertEqual(clamped.status_code, 200)
        self.assertEqual(clamped.json()["limit"], 100)
        self.assertEqual(clamped.json()["offset"], 0)
        start_asc = self.client.get(
            "/api/v1/site-probes/runs?sort=started_at&order=asc"
        )
        self.assertEqual(start_asc.status_code, 200, start_asc.text)
        self.assertEqual(
            [item["run_id"] for item in start_asc.json()["items"]], ids
        )
        retry_asc = self.client.get(
            "/api/v1/site-probes/runs?sort=retryable_count&order=asc"
        )
        self.assertEqual(retry_asc.status_code, 200, retry_asc.text)
        self.assertEqual(
            [item["run_id"] for item in retry_asc.json()["items"]], ids
        )
        self.assertEqual(
            [
                item["retryable_count"]
                for item in retry_asc.json()["items"]
            ],
            [0, 1],
        )
        retry_desc = self.client.get(
            "/api/v1/site-probes/runs?sort=retryable_count&order=desc"
        ).json()
        self.assertEqual(
            [item["run_id"] for item in retry_desc["items"]],
            list(reversed(ids)),
        )
        elapsed_asc = self.client.get(
            "/api/v1/site-probes/runs?sort=elapsed_ms&order=asc"
        ).json()
        elapsed_asc_values = [
            item["elapsed_ms"] for item in elapsed_asc["items"]
        ]
        self.assertEqual(elapsed_asc_values, sorted(elapsed_asc_values))
        elapsed_desc = self.client.get(
            "/api/v1/site-probes/runs?sort=elapsed_ms&order=desc"
        ).json()
        elapsed_desc_values = [
            item["elapsed_ms"] for item in elapsed_desc["items"]
        ]
        self.assertEqual(
            elapsed_desc_values, sorted(elapsed_desc_values, reverse=True)
        )
        sort_fields = (
            "started_at",
            "finished_at",
            "trigger",
            "retry_of",
            "status",
            "scope",
            "total",
            "ok",
            "suspected_suspended",
            "dns_error",
            "web_unreachable",
            "http_status_error",
            "probe_error",
            "egress_mode",
            "egress_override",
            "probe_mode",
            "ok_standard",
            "concurrency",
            "doh_provider",
            "elapsed_ms",
            "retryable_count",
        )
        for sort_field in sort_fields:
            for order in ("asc", "desc"):
                sorted_resp = self.client.get(
                    f"/api/v1/site-probes/runs?sort={sort_field}&order={order}"
                )
                self.assertEqual(
                    sorted_resp.status_code,
                    200,
                    f"{sort_field}/{order}: {sorted_resp.text}",
                )
                self.assertEqual(sorted_resp.json()["total"], 2)
                self.assertEqual(len(sorted_resp.json()["items"]), 2)
        ok_asc = self.client.get(
            "/api/v1/site-probes/runs?sort=ok&order=asc"
        ).json()
        self.assertEqual(
            [item["run_id"] for item in ok_asc["items"]],
            [ids[1], ids[0]],
        )
        ok_desc = self.client.get(
            "/api/v1/site-probes/runs?sort=ok&order=desc"
        ).json()
        self.assertEqual(
            [item["run_id"] for item in ok_desc["items"]], ids
        )
        probe_error_desc = self.client.get(
            "/api/v1/site-probes/runs?sort=probe_error&order=desc"
        ).json()
        self.assertEqual(
            [item["run_id"] for item in probe_error_desc["items"]],
            [ids[1], ids[0]],
        )
        bad_sort = self.client.get(
            "/api/v1/site-probes/runs?sort=counts"
        )
        self.assertEqual(bad_sort.status_code, 400)
        self.assertIsInstance(bad_sort.json()["detail"], str)
        self.assertIn("排序字段", bad_sort.json()["detail"])
        bad_order = self.client.get(
            "/api/v1/site-probes/runs?order=sideways"
        )
        self.assertEqual(bad_order.status_code, 400)
        self.assertIsInstance(bad_order.json()["detail"], str)
        self.assertIn("排序方向", bad_order.json()["detail"])

        self.client.delete(f"/api/v1/site-probes/sites/{site['id']}")
        detail = self.client.get(f"/api/v1/site-probes/runs/{ids[0]}").json()
        self.assertEqual(detail["items"][0]["host"], "list.example.com")
        still_found = self.client.get(
            "/api/v1/site-probes/runs?q=list.example.com"
        ).json()
        self.assertEqual(still_found["total"], 2)


class SiteProbeOkStandardMigrationTest(unittest.TestCase):
    def tearDown(self):
        deps.reset_site_probe_manager()

    def test_old_schema_adds_ok_standard_columns_without_rewriting_history(self):
        tmp = tempfile.mkdtemp(prefix="cf_site_probe_mig_")
        cfg = os.path.join(tmp, "cf_config.json")
        with open(cfg, "w", encoding="utf-8") as handle:
            handle.write(CONFIG_JSON)
        db_path = os.path.join(tmp, "cf_web.db")
        conn = sqlite3.connect(db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE site_probe_sites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    host TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL DEFAULT 'manual',
                    source_label TEXT NOT NULL DEFAULT '',
                    probe_mode_override TEXT NOT NULL DEFAULT 'inherit',
                    probe_path_override TEXT NOT NULL DEFAULT '',
                    egress_override TEXT NOT NULL DEFAULT 'inherit',
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE site_probe_runs (
                    id TEXT PRIMARY KEY,
                    trigger TEXT NOT NULL,
                    status TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    lane TEXT NOT NULL DEFAULT 'batch',
                    egress_mode TEXT NOT NULL,
                    egress_override TEXT NOT NULL DEFAULT 'inherit',
                    retry_of TEXT NOT NULL DEFAULT '',
                    doh_provider TEXT NOT NULL,
                    probe_mode TEXT NOT NULL DEFAULT 'minimal',
                    concurrency INTEGER NOT NULL DEFAULT 4,
                    proxy_urls_json TEXT NOT NULL DEFAULT '[]',
                    total INTEGER NOT NULL,
                    counts_json TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    elapsed_ms INTEGER NOT NULL,
                    error TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE site_probe_run_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    site_id INTEGER,
                    host TEXT NOT NULL,
                    status TEXT NOT NULL,
                    verdict TEXT NOT NULL DEFAULT '',
                    result_json TEXT NOT NULL DEFAULT '',
                    egress_mode TEXT NOT NULL DEFAULT 'direct',
                    probe_mode TEXT NOT NULL DEFAULT 'minimal',
                    probe_path TEXT NOT NULL DEFAULT '/robots.txt',
                    proxy_url TEXT NOT NULL DEFAULT '',
                    incomplete_reason TEXT NOT NULL DEFAULT '',
                    UNIQUE(run_id, position)
                );
                CREATE TABLE site_probe_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    site_id INTEGER NOT NULL,
                    host TEXT NOT NULL,
                    checked_at TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    reasons_json TEXT NOT NULL,
                    dns_json TEXT NOT NULL,
                    robots_json TEXT NOT NULL,
                    home_json TEXT NOT NULL
                );
                CREATE TABLE site_probe_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    schedule_enabled INTEGER NOT NULL DEFAULT 0,
                    schedule_interval_minutes INTEGER NOT NULL DEFAULT 60,
                    egress_mode TEXT NOT NULL DEFAULT 'direct',
                    doh_provider TEXT NOT NULL DEFAULT 'cloudflare',
                    probe_mode TEXT NOT NULL DEFAULT 'minimal',
                    probe_concurrency INTEGER NOT NULL DEFAULT 32,
                    single_probe_concurrency INTEGER NOT NULL DEFAULT 4,
                    updated_at TEXT NOT NULL DEFAULT ''
                );
                """
            )
            conn.execute(
                "INSERT INTO site_probe_sites(id, host, note, enabled,"
                " created_at, updated_at) VALUES(1, 'legacy.example.com', '',"
                " 1, ?, ?)",
                (NOW, NOW),
            )
            old_counts = {
                "ok": 1,
                "suspected_suspended": 0,
                "dns_error": 0,
                "web_unreachable": 0,
                "probe_error": 0,
            }
            conn.execute(
                "INSERT INTO site_probe_runs(id, trigger, status, scope,"
                " egress_mode, doh_provider, probe_mode, concurrency, total,"
                " counts_json, started_at, finished_at, elapsed_ms)"
                " VALUES('sp-old', 'manual', 'done', 'all', 'direct',"
                " 'cloudflare', 'minimal', 4, 1, ?, ?, ?, 50)",
                (
                    json.dumps(old_counts, ensure_ascii=False),
                    NOW,
                    NOW,
                ),
            )
            result_json = json.dumps(
                {
                    "site_id": 1,
                    "host": "legacy.example.com",
                    "run_id": "sp-old",
                    "trigger": "manual",
                    "egress_mode": "direct",
                    "probe_mode": "minimal",
                    "probe_path": "/robots.txt",
                    "checked_at": NOW,
                    "verdict": "ok",
                    "reasons": [],
                    "dns": {"status": "skipped", "elapsed_ms": 0},
                    "robots": {
                        "skipped": False,
                        "reachable": True,
                        "status_code": 200,
                        "elapsed_ms": 50,
                    },
                    "home": {"skipped": True, "elapsed_ms": 0},
                },
                ensure_ascii=False,
            )
            conn.execute(
                "INSERT INTO site_probe_run_items(run_id, position, site_id,"
                " host, status, verdict, result_json, egress_mode, probe_mode,"
                " probe_path) VALUES('sp-old', 0, 1, 'legacy.example.com',"
                " 'done', 'ok', ?, 'direct', 'minimal', '/robots.txt')",
                (result_json,),
            )
            conn.execute(
                "INSERT INTO site_probe_results(run_id, site_id, host,"
                " checked_at, verdict, reasons_json, dns_json, robots_json,"
                " home_json) VALUES('sp-old', 1, 'legacy.example.com', ?,"
                " 'ok', '[]', ?, ?, ?)",
                (
                    NOW,
                    json.dumps({"status": "skipped", "elapsed_ms": 0}),
                    json.dumps(
                        {
                            "skipped": False,
                            "reachable": True,
                            "status_code": 200,
                            "path": "/robots.txt",
                            "elapsed_ms": 50,
                        }
                    ),
                    json.dumps({"skipped": True, "elapsed_ms": 0}),
                ),
            )
            conn.execute(
                "INSERT INTO site_probe_settings(id, schedule_enabled,"
                " schedule_interval_minutes, egress_mode, doh_provider,"
                " probe_mode, probe_concurrency, single_probe_concurrency,"
                " updated_at) VALUES(1, 0, 60, 'direct', 'cloudflare',"
                " 'minimal', 32, 4, ?)",
                (NOW,),
            )
            conn.commit()
        finally:
            conn.close()

        deps.configure(cfg)
        fixed_now = datetime(2026, 12, 24, 0, 0, 0, tzinfo=timezone.utc)
        manager = SiteProbeManager(now_fn=lambda: fixed_now)
        try:
            self.assertEqual(
                manager.get_settings_view()["ok_standard"], "any_http"
            )
            overview = manager.list_overview()
            site = overview["items"][0]
            self.assertEqual(site["ok_standard_override"], "inherit")
            self.assertEqual(site["latest_result"]["verdict"], "ok")
            self.assertEqual(site["latest_result"]["ok_standard"], "any_http")
            self.assertEqual(
                overview["counts"]["verdicts"]["http_status_error"], 0
            )
            runs = manager.list_runs()
            self.assertEqual(runs["items"][0]["ok_standard"], "any_http")
            self.assertEqual(runs["items"][0]["counts"]["http_status_error"], 0)
            persisted = manager.get_run("sp-old")
            self.assertEqual(persisted["ok_standard"], "any_http")
            self.assertEqual(persisted["items"][0]["ok_standard"], "any_http")
            self.assertEqual(
                persisted["items"][0]["result"]["ok_standard"], "any_http"
            )
            self.assertEqual(
                persisted["items"][0]["result"]["verdict"], "ok"
            )
            history = manager.history(1, 5)
            self.assertEqual(history["items"][0]["ok_standard"], "any_http")
            analytics = manager.analytics_availability(
                range_value="24h", trigger="all"
            )
            self.assertEqual(analytics["summary"]["counts"]["ok"], 1)
            self.assertEqual(
                analytics["summary"]["counts"]["http_status_error"], 0
            )
            self.assertEqual(analytics["summary"]["availability"], 1.0)
        finally:
            manager.shutdown()


class SiteProbeRetentionTest(unittest.TestCase):
    def test_history_cleanup_on_terminal(self):
        setup_config()
        manager = SiteProbeManager(
            checker_factory=lambda egress: FakeChecker(egress),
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
