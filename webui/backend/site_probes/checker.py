# -*- coding: utf-8 -*-
"""单站探测：DoH 解析、robots.txt / 首页 HTTP 探测与停放特征判定。

网络访问通过可注入的 ProbeClient 抽象；生产实现使用 requests.Session，
每次请求禁用环境代理、使用常见桌面 Chrome 浏览器 UA 与浏览器风格请求头、
开启证书校验并限制重定向最多 5 跳。
结果只保存状态、耗时、最终 URL 与特征命中，不保存响应正文或代理地址。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Literal, Optional, Protocol, cast
from urllib.parse import urlsplit

import requests

from .contracts import (
    BODY_PREFIX_BYTES,
    DEFAULT_PROBE_MODE,
    DEFAULT_PROBE_PATH,
    DOH_ENDPOINTS,
    DOH_TIMEOUT,
    FALLBACK_DOH_PROVIDER,
    HOME_TIMEOUT,
    MAX_REDIRECTS,
    OK_STANDARD_LABELS,
    PARKING_HOSTS,
    PARKING_KEYWORDS,
    ROBOTS_TIMEOUT,
    SLOW_HOME_MS,
    DnsStatus,
    DnsView,
    DoHProvider,
    EgressMode,
    HttpErrorKind,
    HttpMethod,
    HttpStageView,
    ProbeMode,
    ProbeResultView,
    ReasonView,
    SignatureHit,
    Trigger,
)
from .egress import EgressSnapshot

HTTP_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/136.0.0.0 Safari/537.36"
)
HTTP_ACCEPT_LANGUAGE = "zh-CN,zh;q=0.9,en;q=0.8"
HTTP_HOME_ACCEPT = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,"
    "image/avif,image/webp,*/*;q=0.8"
)
_ERROR_KINDS: frozenset[str] = frozenset(
    {"timeout", "tls", "connection", "proxy", "redirect", "request"}
)
_ERROR_LABELS = {
    "timeout": "请求超时",
    "tls": "TLS 错误",
    "connection": "连接失败",
    "proxy": "代理连接失败",
    "redirect": "重定向次数过多",
    "request": "请求失败",
}
_CHALLENGE_MARKERS = (
    "just a moment",
    "attention required",
    "challenge-platform",
    "enable javascript and cookies",
    "__cf_chl",
    "cf-chl",
)


def utc_now_ms() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass
class FetchResult:
    """一次 HTTP/DoH 请求的原始结果；error_kind 非空表示未收到 HTTP 响应。"""

    status_code: int = 0
    url: str = ""
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    error_kind: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error_kind


class ProbeClient(Protocol):
    """可注入的 HTTP 客户端接口；测试用假实现覆盖判定矩阵。"""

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
    ) -> FetchResult: ...


def _classify_request_error(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, requests.exceptions.ProxyError):
        return "proxy", "代理连接失败"
    if isinstance(exc, requests.exceptions.SSLError):
        return "tls", "TLS 握手或证书校验失败"
    if isinstance(exc, requests.exceptions.Timeout):
        return "timeout", "请求超时"
    if isinstance(exc, requests.exceptions.TooManyRedirects):
        return "redirect", f"重定向超过最多 {MAX_REDIRECTS} 跳"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "connection", "连接失败"
    if isinstance(exc, requests.exceptions.RequestException):
        return "request", "请求失败"
    return "request", "请求失败"


class RequestsProbeClient:
    """生产网络客户端：独立 Session、trust_env=False、可按需跳过正文读取。

    HEAD 与 read_body=False 的 GET 只读取响应头并立即关闭；standard 模式
    的 GET 流式读取前 64KB。
    """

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
        normalized = "HEAD" if str(method).upper() == "HEAD" else "GET"
        session = requests.Session()
        session.trust_env = False
        session.max_redirects = MAX_REDIRECTS
        try:
            response = session.request(
                normalized,
                url,
                params=params,
                headers=headers,
                proxies=proxies,
                timeout=timeout,
                allow_redirects=True,
                stream=True,
                verify=True,
            )
            chunks: list[bytes] = []
            if normalized == "GET" and read_body:
                total = 0
                try:
                    for chunk in response.iter_content(chunk_size=8192):
                        if not chunk:
                            continue
                        remaining = BODY_PREFIX_BYTES - total
                        if remaining > 0:
                            piece = chunk[:remaining]
                            chunks.append(piece)
                            total += len(piece)
                        if total >= BODY_PREFIX_BYTES:
                            break
                except requests.exceptions.RequestException:
                    # 已收到 HTTP 响应头但正文读取中断，仍视为收到 HTTP 响应。
                    pass
            response_headers = {
                str(key).lower(): str(value)
                for key, value in response.headers.items()
            }
            response.close()
            return FetchResult(
                status_code=int(response.status_code),
                url=str(response.url or url),
                body=b"".join(chunks),
                headers=response_headers,
            )
        except BaseException as exc:  # noqa: BLE001 - 统一转换为无响应错误分类
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            kind, message = _classify_request_error(exc)
            return FetchResult(error_kind=kind, error=message)
        finally:
            session.close()


def test_proxy_connectivity(
    proxy_url: str,
    doh_provider: DoHProvider,
    client: Optional[ProbeClient] = None,
    timeout: tuple[float, float] = DOH_TIMEOUT,
) -> tuple[bool, int, str]:
    """经指定代理查询一次 DoH example.com A 记录，返回 (ok, elapsed_ms, error)。"""
    started = time.monotonic()
    probe_client = client or RequestsProbeClient()
    proxies = {"http": proxy_url, "https": proxy_url}
    result = probe_client.fetch(
        DOH_ENDPOINTS[doh_provider],
        method="GET",
        params={"name": "example.com", "type": "A"},
        headers={
            "Accept": "application/dns-json",
            "User-Agent": HTTP_USER_AGENT,
        },
        proxies=proxies,
        timeout=timeout,
    )
    elapsed = max(0, int((time.monotonic() - started) * 1000))
    if result.error_kind:
        return False, elapsed, _error_label(result.error_kind)
    if result.status_code != 200:
        return False, elapsed, f"DoH 返回 HTTP {result.status_code}"
    try:
        decoded = json.loads(result.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False, elapsed, "DoH 响应不是有效 JSON"
    if not isinstance(decoded, dict):
        return False, elapsed, "DoH 响应格式错误"
    status = decoded.get("Status")
    if not isinstance(status, int) or isinstance(status, bool):
        return False, elapsed, "DoH 响应缺少 Status"
    return True, elapsed, ""


class _ResolverError(Exception):
    pass


def _normalized_error_kind(kind: str) -> HttpErrorKind:
    if kind in _ERROR_KINDS:
        return cast(HttpErrorKind, kind)
    return "request" if kind else ""


def _error_label(kind: str) -> str:
    return _ERROR_LABELS.get(kind, "请求失败")


def _is_challenge_response(
    status_code: int, headers: dict[str, str], body: bytes
) -> bool:
    """仅识别明确的挑战信号，不执行脚本也不猜测普通错误页。"""
    normalized_headers = {
        str(key).lower(): str(value) for key, value in headers.items()
    }
    mitigated = normalized_headers.get("cf-mitigated", "").lower()
    if "challenge" in mitigated:
        return True
    if body and int(status_code) in {403, 429, 503}:
        text = bytes(body[:BODY_PREFIX_BYTES]).decode(
            "utf-8", errors="ignore"
        ).lower()
        return any(marker in text for marker in _CHALLENGE_MARKERS)
    return False


def find_signatures(final_url: str, body: bytes) -> list[SignatureHit]:
    """匹配最终 URL 停放域名与正文前 64KB 关键词，仅返回命中元数据。"""
    hits: list[SignatureHit] = []
    seen: set[tuple[str, str, str]] = set()

    host = ""
    try:
        host = (urlsplit(final_url).hostname or "").lower().rstrip(".")
    except ValueError:
        host = ""
    for parked in PARKING_HOSTS:
        if host == parked or host.endswith("." + parked):
            key = ("parking_host", parked, "url")
            if key not in seen:
                seen.add(key)
                hits.append(
                    SignatureHit(code="parking_host", label=parked, source="url")
                )

    prefix = bytes(body[:BODY_PREFIX_BYTES])
    text_utf8 = prefix.decode("utf-8", errors="ignore").lower()
    try:
        text_gbk = prefix.decode("gb18030", errors="ignore").lower()
    except LookupError:
        text_gbk = ""
    for keyword in PARKING_KEYWORDS:
        needle = keyword.lower()
        if needle in text_utf8 or (text_gbk and needle in text_gbk):
            key = ("parking_keyword", keyword, "body")
            if key not in seen:
                seen.add(key)
                hits.append(
                    SignatureHit(
                        code="parking_keyword", label=keyword, source="body"
                    )
                )
    return hits


def _merge_signatures(*stages: HttpStageView) -> list[SignatureHit]:
    hits: list[SignatureHit] = []
    seen: set[tuple[str, str, str]] = set()
    for stage in stages:
        for hit in stage.signatures:
            key = (hit.code, hit.label, hit.source)
            if key not in seen:
                seen.add(key)
                hits.append(hit)
    return hits


def status_meets_ok_standard(
    status_code: Optional[int], ok_standard: str, *, challenge: bool = False
) -> bool:
    """按正常判定标准检查探测路径最终状态码；只支持 any_http / http_200。

    ``any_http`` 仅把非 5xx HTTP 响应视为正常；带明确挑战信号的 5xx
    保持按挑战响应处理的既有例外。
    """
    if status_code is None or int(status_code) <= 0:
        return False
    code = int(status_code)
    if ok_standard == "http_200":
        return code == 200
    if challenge:
        return True
    return not (500 <= code <= 599)


def needs_dns_after_http_response(stage: HttpStageView) -> bool:
    """判断可达 HTTP 响应是否需要在 minimal 模式补查 DoH 归因。"""
    if not stage.reachable or stage.challenge:
        return False
    status_code = stage.status_code
    return status_code is not None and 500 <= int(status_code) <= 599


class ProbeChecker:
    """单站检查器：默认快速模式先探测路径，异常时再补查 DNS。"""

    def __init__(
        self,
        egress: EgressSnapshot,
        client: Optional[ProbeClient] = None,
        clock: Callable[[], str] = utc_now_ms,
    ) -> None:
        self.egress = egress
        self.client: ProbeClient = client or RequestsProbeClient()
        self._clock = clock

    def check(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str = "",
        trigger: str = "manual",
        proxies: Optional[dict[str, str]] = None,
    ) -> ProbeResultView:
        probe_path = self.egress.probe_path or DEFAULT_PROBE_PATH
        ok_standard = (
            "http_200" if self.egress.ok_standard == "http_200" else "any_http"
        )
        result = self._check_impl(
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger,
            proxies=proxies,
        )
        return result.model_copy(
            update={"probe_path": probe_path, "ok_standard": ok_standard}
        )

    def _check_impl(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str = "",
        trigger: str = "manual",
        proxies: Optional[dict[str, str]] = None,
    ) -> ProbeResultView:
        trigger_value: Trigger = (
            "scheduled" if trigger == "scheduled" else "manual"
        )
        egress_mode: EgressMode = self.egress.mode
        probe_mode: ProbeMode = self.egress.probe_mode
        probe_path = self.egress.probe_path or DEFAULT_PROBE_PATH
        checked_at = self._clock()
        if probe_mode == "minimal":
            return self._check_minimal(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_path=probe_path,
                checked_at=checked_at,
                proxies=proxies,
            )
        dns = self._resolve(host, proxies)
        dns_issue = self._dns_issue_result(
            dns,
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger_value,
            egress_mode=egress_mode,
            probe_mode=probe_mode,
            checked_at=checked_at,
            robots=HttpStageView(skipped=True),
            home=HttpStageView(skipped=True),
        )
        if dns_issue is not None:
            return dns_issue

        robots = self._fetch_stage(
            host,
            probe_path,
            ROBOTS_TIMEOUT,
            proxies,
            probe_mode,
            accept="*/*",
        )
        if robots.error_kind == "proxy":
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="probe_error",
                reasons=[
                    ReasonView(
                        code="proxy_error",
                        message=f"探测路径 {probe_path} 请求代理连接失败",
                    )
                ],
                dns=dns,
                robots=robots,
                home=HttpStageView(skipped=True),
                signatures=list(robots.signatures),
            )

        if not robots.reachable:
            error_hint = _error_label(robots.error_kind)
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="web_unreachable",
                reasons=[
                    ReasonView(
                        code="web_unreachable",
                        message=(
                            f"探测路径 {probe_path} 在 HTTPS 与 HTTP 尝试后均无 HTTP 响应"
                            f"（{error_hint}）"
                        ),
                    )
                ],
                dns=dns,
                robots=robots,
                home=HttpStageView(skipped=True),
                signatures=list(robots.signatures),
            )

        home = self._fetch_stage(
            host,
            "/",
            HOME_TIMEOUT,
            proxies,
            probe_mode,
            accept=HTTP_HOME_ACCEPT,
        )
        aggregated = _merge_signatures(robots, home)

        if home.error_kind == "proxy":
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="probe_error",
                reasons=[
                    ReasonView(
                        code="proxy_error", message="首页请求代理连接失败"
                    )
                ],
                dns=dns,
                robots=robots,
                home=home,
                signatures=aggregated,
            )

        if aggregated:
            return self._parking_result(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                dns=dns,
                robots=robots,
                home=home,
                aggregated=aggregated,
            )

        if not status_meets_ok_standard(
            robots.status_code, self.egress.ok_standard, challenge=robots.challenge
        ):
            return self._status_error_result(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger_value,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                probe_path=probe_path,
                checked_at=checked_at,
                dns=dns,
                robots=robots,
                home=home,
            )

        return ProbeResultView(
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger_value,
            egress_mode=egress_mode,
            probe_mode=probe_mode,
            checked_at=checked_at,
            verdict="ok",
            reasons=self._ok_reasons(
                robots, home, probe_path=probe_path, include_home=True
            ),
            dns=dns,
            robots=robots,
            home=home,
        )

    def _check_minimal(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str,
        trigger: Trigger,
        egress_mode: EgressMode,
        probe_path: str,
        checked_at: str,
        proxies: Optional[dict[str, str]],
    ) -> ProbeResultView:
        """基础模式：先 HEAD 探测路径，正常跳过 DNS；无响应或 5xx 补查 DNS。"""
        robots = self._fetch_stage(
            host,
            probe_path,
            ROBOTS_TIMEOUT,
            proxies,
            "minimal",
            accept="*/*",
        )
        home = HttpStageView(skipped=True)
        dns = DnsView(status="skipped", provider=self.egress.doh_provider)
        if robots.reachable:
            aggregated = _merge_signatures(robots)
            if aggregated:
                return self._parking_result(
                    site_id=site_id,
                    host=host,
                    run_id=run_id,
                    trigger=trigger,
                    egress_mode=egress_mode,
                    probe_mode="minimal",
                    checked_at=checked_at,
                    dns=dns,
                    robots=robots,
                    home=home,
                    aggregated=aggregated,
                )
            if needs_dns_after_http_response(robots):
                dns = self._resolve(host, proxies)
                dns_issue = self._dns_issue_result(
                    dns,
                    site_id=site_id,
                    host=host,
                    run_id=run_id,
                    trigger=trigger,
                    egress_mode=egress_mode,
                    probe_mode="minimal",
                    checked_at=checked_at,
                    robots=robots,
                    home=home,
                )
                if dns_issue is not None:
                    return dns_issue
            if not status_meets_ok_standard(
                robots.status_code, self.egress.ok_standard, challenge=robots.challenge
            ):
                return self._status_error_result(
                    site_id=site_id,
                    host=host,
                    run_id=run_id,
                    trigger=trigger,
                    egress_mode=egress_mode,
                    probe_mode="minimal",
                    probe_path=probe_path,
                    checked_at=checked_at,
                    dns=dns,
                    robots=robots,
                    home=home,
                )
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=egress_mode,
                probe_mode="minimal",
                checked_at=checked_at,
                verdict="ok",
                reasons=self._ok_reasons(
                    robots, home, probe_path=probe_path, include_home=False
                ),
                dns=dns,
                robots=robots,
                home=home,
            )

        # 探测路径无 HTTP 响应时才补查 DoH，用于区分停止解析、解析异常与不可达。
        dns = self._resolve(host, proxies)
        dns_issue = self._dns_issue_result(
            dns,
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger,
            egress_mode=egress_mode,
            probe_mode="minimal",
            checked_at=checked_at,
            robots=robots,
            home=home,
        )
        if dns_issue is not None:
            return dns_issue

        if robots.error_kind == "proxy":
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=egress_mode,
                probe_mode="minimal",
                checked_at=checked_at,
                verdict="probe_error",
                reasons=[
                    ReasonView(
                        code="proxy_error",
                        message=f"探测路径 {probe_path} 请求代理连接失败",
                    )
                ],
                dns=dns,
                robots=robots,
                home=home,
                signatures=list(robots.signatures),
            )

        error_hint = _error_label(robots.error_kind)
        return ProbeResultView(
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger,
            egress_mode=egress_mode,
            probe_mode="minimal",
            checked_at=checked_at,
            verdict="web_unreachable",
            reasons=[
                ReasonView(
                    code="web_unreachable",
                    message=(
                        f"探测路径 {probe_path} 在 HTTPS 与 HTTP 尝试后均无 HTTP 响应"
                        f"（{error_hint}）"
                    ),
                )
            ],
            dns=dns,
            robots=robots,
            home=home,
            signatures=list(robots.signatures),
        )

    def _dns_issue_result(
        self,
        dns: DnsView,
        *,
        site_id: int,
        host: str,
        run_id: str,
        trigger: Trigger,
        egress_mode: EgressMode,
        probe_mode: ProbeMode,
        checked_at: str,
        robots: HttpStageView,
        home: HttpStageView,
    ) -> Optional[ProbeResultView]:
        if dns.status == "unavailable":
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="probe_error",
                reasons=[
                    ReasonView(
                        code="doh_unavailable",
                        message=(
                            "DoH 主备解析器均不可达："
                            + (dns.error or "请求失败")
                        ),
                    )
                ],
                dns=dns,
                robots=robots,
                home=home,
                signatures=list(robots.signatures),
            )

        if dns.status in {"nxdomain", "no_records"}:
            if dns.status == "nxdomain":
                code = "dns_nxdomain"
                message = "DNS 返回 NXDOMAIN，域名可能已停止解析"
            else:
                code = "dns_no_records"
                message = "DNS 无 A/AAAA 记录，域名可能已停止解析"
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="suspected_suspended",
                reasons=[ReasonView(code=code, message=message)],
                dns=dns,
                robots=robots,
                home=home,
                signatures=list(robots.signatures),
            )

        if dns.status in {"servfail", "refused", "error"}:
            if dns.status == "servfail":
                code = "dns_servfail"
                message = "DNS 返回 SERVFAIL"
            elif dns.status == "refused":
                code = "dns_refused"
                message = "DNS 返回 REFUSED"
            else:
                code = "dns_error"
                message = f"DNS 返回错误响应（{dns.rcode or '未知'}）"
            return ProbeResultView(
                site_id=site_id,
                host=host,
                run_id=run_id,
                trigger=trigger,
                egress_mode=egress_mode,
                probe_mode=probe_mode,
                checked_at=checked_at,
                verdict="dns_error",
                reasons=[ReasonView(code=code, message=message)],
                dns=dns,
                robots=robots,
                home=home,
                signatures=list(robots.signatures),
            )
        return None

    def _status_error_result(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str,
        trigger: Trigger,
        egress_mode: EgressMode,
        probe_mode: ProbeMode,
        probe_path: str,
        checked_at: str,
        dns: DnsView,
        robots: HttpStageView,
        home: HttpStageView,
    ) -> ProbeResultView:
        standard = self.egress.ok_standard
        standard_label = OK_STANDARD_LABELS.get(standard, standard)
        status_text = (
            f"HTTP {robots.status_code}"
            if robots.status_code is not None
            else "无状态码"
        )
        reasons = [
            ReasonView(
                code="probe_path_status_error",
                message=(
                    f"探测路径 {probe_path} 返回 {status_text}，"
                    f"不符合正常判定标准“{standard_label}”"
                ),
            )
        ]
        if robots.challenge:
            reasons.append(
                ReasonView(
                    code="http_challenge",
                    message=(
                        f"探测路径 {probe_path} 返回反爬/JavaScript 挑战响应"
                        f"（{status_text}），未执行脚本，按状态码判定标准判为异常"
                    ),
                )
            )
        return ProbeResultView(
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger,
            egress_mode=egress_mode,
            probe_mode=probe_mode,
            probe_path=probe_path,
            checked_at=checked_at,
            verdict="http_status_error",
            reasons=reasons,
            dns=dns,
            robots=robots,
            home=home,
            signatures=_merge_signatures(robots, home),
        )

    def _parking_result(
        self,
        *,
        site_id: int,
        host: str,
        run_id: str,
        trigger: Trigger,
        egress_mode: EgressMode,
        probe_mode: ProbeMode,
        checked_at: str,
        dns: DnsView,
        robots: HttpStageView,
        home: HttpStageView,
        aggregated: list[SignatureHit],
    ) -> ProbeResultView:
        details: list[str] = []
        for stage_label, stage in (("robots.txt", robots), ("首页", home)):
            for hit in stage.signatures:
                source_label = "URL" if hit.source == "url" else "正文"
                details.append(
                    f"{stage_label} {source_label}命中 {hit.label}"
                )
        prefix = (
            "检测到停放或投诉特征："
            if probe_mode == "minimal"
            else "DNS 正常，但检测到停放或投诉特征："
        )
        message = prefix + "；".join(details[:4])
        return ProbeResultView(
            site_id=site_id,
            host=host,
            run_id=run_id,
            trigger=trigger,
            egress_mode=egress_mode,
            probe_mode=probe_mode,
            checked_at=checked_at,
            verdict="suspected_suspended",
            reasons=[ReasonView(code="parking_signature", message=message)],
            dns=dns,
            robots=robots,
            home=home,
            signatures=aggregated,
        )

    def _ok_reasons(
        self,
        robots: HttpStageView,
        home: HttpStageView,
        *,
        probe_path: str,
        include_home: bool,
    ) -> list[ReasonView]:
        reasons: list[ReasonView] = []
        if robots.challenge:
            reasons.append(
                ReasonView(
                    code="http_challenge",
                    message=(
                        f"探测路径 {probe_path} 返回反爬/JavaScript 挑战响应"
                        f"（HTTP {robots.status_code}），未执行脚本，按 HTTP 可达处理"
                    ),
                )
            )
        if not include_home:
            return reasons
        if home.challenge:
            reasons.append(
                ReasonView(
                    code="home_js_challenge",
                    message=(
                        f"首页返回反爬/JavaScript 挑战响应（HTTP {home.status_code}），"
                        "未执行脚本，不影响站点结论"
                    ),
                )
            )
        elif home.error_kind == "timeout":
            reasons.append(
                ReasonView(
                    code="home_timeout",
                    message="首页请求超时，不影响站点结论",
                )
            )
        elif home.error_kind:
            reasons.append(
                ReasonView(
                    code="home_error",
                    message=(
                        f"首页无法访问（{_error_label(home.error_kind)}），"
                        "不影响站点结论"
                    ),
                )
            )
        elif home.status_code is not None and home.status_code >= 500:
            reasons.append(
                ReasonView(
                    code="home_http_error",
                    message=(
                        f"首页返回 HTTP {home.status_code}，不影响站点结论"
                    ),
                )
            )
        elif home.reachable and home.elapsed_ms >= SLOW_HOME_MS:
            reasons.append(
                ReasonView(
                    code="home_slow",
                    message=(
                        f"首页响应较慢（{home.elapsed_ms}ms），"
                        "不影响站点结论"
                    ),
                )
            )
        return reasons

    # ---- DNS ----

    def _resolve(
        self, host: str, proxies: Optional[dict[str, str]]
    ) -> DnsView:
        started = time.monotonic()
        primary = self.egress.doh_provider
        backup = FALLBACK_DOH_PROVIDER[primary]
        primary_error = ""
        try:
            payloads = self._query_provider(primary, host, proxies)
        except _ResolverError as exc:
            primary_error = str(exc)
            try:
                payloads = self._query_provider(backup, host, proxies)
            except _ResolverError as exc2:
                elapsed = max(0, int((time.monotonic() - started) * 1000))
                return DnsView(
                    status="unavailable",
                    provider=primary,
                    fallback_used=True,
                    elapsed_ms=elapsed,
                    error=(
                        f"主解析器 {primary} 失败（{primary_error}）；"
                        f"备用解析器 {backup} 失败（{exc2}）"
                    ),
                )
            elapsed = max(0, int((time.monotonic() - started) * 1000))
            return self._build_dns_view(
                payloads,
                provider=backup,
                fallback_used=True,
                elapsed_ms=elapsed,
            )

        elapsed = max(0, int((time.monotonic() - started) * 1000))
        return self._build_dns_view(
            payloads,
            provider=primary,
            fallback_used=False,
            elapsed_ms=elapsed,
        )

    def _query_provider(
        self,
        provider: DoHProvider,
        host: str,
        proxies: Optional[dict[str, str]],
    ) -> list[dict[str, Any]]:
        url = DOH_ENDPOINTS[provider]
        payloads: list[dict[str, Any]] = []
        for record_type in ("A", "AAAA"):
            result = self.client.fetch(
                url,
                params={"name": host, "type": record_type},
                headers={
                    "Accept": "application/dns-json",
                    "User-Agent": HTTP_USER_AGENT,
                },
                proxies=proxies,
                timeout=DOH_TIMEOUT,
            )
            if result.error_kind:
                raise _ResolverError(_error_label(result.error_kind))
            if result.status_code != 200:
                raise _ResolverError(f"DoH 返回 HTTP {result.status_code}")
            try:
                decoded = json.loads(result.body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise _ResolverError("DoH 响应不是有效 JSON") from exc
            if not isinstance(decoded, dict):
                raise _ResolverError("DoH 响应格式错误")
            status = decoded.get("Status")
            if not isinstance(status, int) or isinstance(status, bool):
                raise _ResolverError("DoH 响应缺少 Status")
            answers = decoded.get("Answer")
            if answers is not None and not isinstance(answers, list):
                raise _ResolverError("DoH 响应 Answer 格式错误")
            payloads.append(decoded)
        return payloads

    @staticmethod
    def _build_dns_view(
        payloads: list[dict[str, Any]],
        *,
        provider: DoHProvider,
        fallback_used: bool,
        elapsed_ms: int,
    ) -> DnsView:
        statuses = [int(payload.get("Status", 0)) for payload in payloads]
        a_records: list[str] = []
        aaaa_records: list[str] = []
        cname_records: list[str] = []
        seen: set[tuple[str, str]] = set()
        for payload in payloads:
            answers = payload.get("Answer") or []
            if not isinstance(answers, list):
                continue
            for answer in answers:
                if not isinstance(answer, dict):
                    continue
                record_type = answer.get("type")
                data = answer.get("data")
                if not isinstance(data, str):
                    continue
                value = data.strip()
                if not value:
                    continue
                if record_type == 1:
                    target, bucket = "A", a_records
                elif record_type == 28:
                    target, bucket = "AAAA", aaaa_records
                elif record_type == 5:
                    target, bucket = "CNAME", cname_records
                    value = value.rstrip(".")
                else:
                    continue
                key = (target, value)
                if key not in seen:
                    seen.add(key)
                    bucket.append(value)

        rcode_map = {0: "NOERROR", 2: "SERVFAIL", 3: "NXDOMAIN", 5: "REFUSED"}
        bad_status = next((code for code in statuses if code not in {0, 3}), None)
        if bad_status is not None:
            rcode = rcode_map.get(bad_status, f"RCODE_{bad_status}")
            if bad_status == 2:
                dns_status: DnsStatus = "servfail"
            elif bad_status == 5:
                dns_status = "refused"
            else:
                dns_status = "error"
            return DnsView(
                status=dns_status,
                rcode=rcode,
                a=a_records,
                aaaa=aaaa_records,
                cname=cname_records,
                provider=provider,
                fallback_used=fallback_used,
                elapsed_ms=elapsed_ms,
            )

        if not a_records and not aaaa_records:
            if any(code == 3 for code in statuses):
                return DnsView(
                    status="nxdomain",
                    rcode="NXDOMAIN",
                    a=[],
                    aaaa=[],
                    cname=cname_records,
                    provider=provider,
                    fallback_used=fallback_used,
                    elapsed_ms=elapsed_ms,
                )
            return DnsView(
                status="no_records",
                rcode="NOERROR",
                a=[],
                aaaa=[],
                cname=cname_records,
                provider=provider,
                fallback_used=fallback_used,
                elapsed_ms=elapsed_ms,
            )

        return DnsView(
            status="ok",
            rcode="NOERROR",
            a=a_records,
            aaaa=aaaa_records,
            cname=cname_records,
            provider=provider,
            fallback_used=fallback_used,
            elapsed_ms=elapsed_ms,
        )

    # ---- HTTP ----

    def _fetch_stage(
        self,
        host: str,
        path: str,
        timeout: tuple[float, float],
        proxies: Optional[dict[str, str]],
        probe_mode: str = DEFAULT_PROBE_MODE,
        *,
        accept: str = "*/*",
    ) -> HttpStageView:
        started = time.monotonic()
        last_result: Optional[FetchResult] = None
        primary_method: HttpMethod = (
            "GET" if probe_mode == "standard" else "HEAD"
        )
        last_method: HttpMethod = primary_method
        read_body = probe_mode == "standard"

        def success(
            result: FetchResult,
            fallback_url: str,
            scheme: str,
            method: HttpMethod,
        ) -> HttpStageView:
            elapsed = max(0, int((time.monotonic() - started) * 1000))
            final_url = result.url or fallback_url
            try:
                final_scheme = urlsplit(final_url).scheme.lower()
            except ValueError:
                final_scheme = scheme
            protocol: Literal["http", "https"] = (
                "http" if final_scheme == "http" else "https"
            )
            body = result.body if method == "GET" and read_body else b""
            status_code = int(result.status_code)
            return HttpStageView(
                skipped=False,
                reachable=True,
                protocol=protocol,
                method=method,
                status_code=status_code,
                final_url=final_url,
                path=path,
                elapsed_ms=elapsed,
                error_kind="",
                error="",
                challenge=_is_challenge_response(
                    status_code, result.headers, body
                ),
                signatures=find_signatures(final_url, body),
            )

        def proxy_error(result: FetchResult, method: HttpMethod) -> HttpStageView:
            elapsed = max(0, int((time.monotonic() - started) * 1000))
            return HttpStageView(
                skipped=False,
                reachable=False,
                protocol="",
                method=method,
                status_code=None,
                final_url="",
                path=path,
                elapsed_ms=elapsed,
                error_kind="proxy",
                error=result.error or "代理连接失败",
            )

        for scheme in ("https", "http"):
            url = f"{scheme}://{host}{path}"
            headers = {
                "User-Agent": HTTP_USER_AGENT,
                "Accept": accept,
                "Accept-Language": HTTP_ACCEPT_LANGUAGE,
            }
            result = self.client.fetch(
                url,
                method=primary_method,
                params=None,
                headers=headers,
                proxies=proxies,
                timeout=timeout,
                read_body=read_body,
            )
            last_method = primary_method
            if result.error_kind == "proxy":
                return proxy_error(result, primary_method)
            if not result.error_kind:
                return success(result, url, scheme, primary_method)
            if primary_method == "GET":
                last_result = result
                continue
            # 轻量 HEAD 未收到 HTTP 响应：超时不立即回退 GET，避免超时翻倍；
            # 连接/TLS/重定向/请求错误在同一协议回退 GET 一次。
            if result.error_kind == "timeout":
                last_result = result
                continue
            get_result = self.client.fetch(
                url,
                method="GET",
                params=None,
                headers=headers,
                proxies=proxies,
                timeout=timeout,
                read_body=read_body,
            )
            last_method = "GET"
            if get_result.error_kind == "proxy":
                return proxy_error(get_result, "GET")
            if not get_result.error_kind:
                return success(get_result, url, scheme, "GET")
            last_result = get_result

        elapsed = max(0, int((time.monotonic() - started) * 1000))
        error_kind = _normalized_error_kind(
            last_result.error_kind if last_result is not None else ""
        )
        return HttpStageView(
            skipped=False,
            reachable=False,
            protocol="",
            method=last_method,
            status_code=None,
            final_url="",
            path=path,
            elapsed_ms=elapsed,
            error_kind=error_kind,
            error=(
                (last_result.error if last_result is not None else "")
                or _error_label(error_kind)
            ),
        )
