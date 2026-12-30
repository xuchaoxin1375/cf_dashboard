# -*- coding: utf-8 -*-
"""拨测出口快照、拨测代理校验与可用性读取。

拨测代理独立于 Cloudflare API 出口代理，保存在 SQLite 的 site_probe_proxies 表。
代理 URL 含凭据：只在冻结快照中保存，`repr=False` 且不进入结果、日志、审计或
API 原始地址；API 只返回脱敏后的 scheme://host:port。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlsplit

from ..errors import InvalidInputError
from .contracts import (
    DEFAULT_OK_STANDARD,
    DEFAULT_PROBE_MODE,
    DEFAULT_PROBE_PATH,
    OK_STANDARDS,
    PROBE_MODES,
    DoHProvider,
    EgressMode,
    OkStandard,
    ProbeMode,
)


@dataclass(frozen=True)
class EgressSnapshot:
    """一轮拨测冻结的出口、探测方式、快速探测路径与正常判定标准。"""

    mode: EgressMode
    proxy_urls: tuple[str, ...] = field(default=(), repr=False)
    doh_provider: DoHProvider = "cloudflare"
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    probe_path: str = DEFAULT_PROBE_PATH
    ok_standard: OkStandard = DEFAULT_OK_STANDARD

    def proxies_for(self, index: int) -> Optional[dict[str, str]]:
        """返回第 index 个站点应使用的 requests proxies 映射；直连为 None。"""
        if self.mode != "proxy" or not self.proxy_urls:
            return None
        url = self.proxy_urls[max(0, int(index)) % len(self.proxy_urls)]
        return {"http": url, "https": url}


def sanitize_probe_proxy_url(url: str) -> str:
    """返回脱敏代理地址：去掉 userinfo，仅保留 scheme://host[:port]。"""
    text = str(url or "").strip()
    try:
        parsed = urlsplit(text)
        host = parsed.hostname or ""
        if not host:
            return "***"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parsed.port}" if parsed.port else ""
        scheme = (parsed.scheme or "http").lower()
        return f"{scheme}://{host}{port}"
    except (ValueError, TypeError):
        return "***"


def validate_probe_proxy_url(url: str) -> str:
    """校验拨测代理 URL，返回去首尾空白后的原始串（保留凭据）。"""
    text = str(url or "").strip()
    if not text:
        raise ValueError("缺少代理地址")
    try:
        parsed = urlsplit(text)
        hostname = parsed.hostname
        # 访问 port 以触发非法端口校验
        _ = parsed.port
    except ValueError as exc:
        raise ValueError(
            "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
        ) from exc
    if parsed.scheme.lower() not in {"http", "https"} or not hostname:
        raise ValueError(
            "代理地址格式错误，需为 http(s)://[user:pass@]host:port"
        )
    if parsed.path and parsed.path not in {"/"}:
        raise ValueError("代理地址不能包含路径")
    if parsed.query or parsed.fragment:
        raise ValueError("代理地址不能包含查询参数或片段")
    return text


def proxy_availability(proxy_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """返回可下发的拨测代理可用状态，不含地址与凭据。"""
    enabled_count = sum(1 for row in proxy_rows if bool(row.get("enabled")))
    return {
        "active": enabled_count > 0,
        "enabled_count": enabled_count,
        "total": len(proxy_rows),
    }


def _normalized_probe_mode(probe_mode: str) -> ProbeMode:
    for candidate in PROBE_MODES:
        if probe_mode == candidate:
            return candidate
    return DEFAULT_PROBE_MODE


def resolve_effective_egress(
    global_mode: str,
    run_override: str = "inherit",
    site_override: str = "inherit",
) -> EgressMode:
    """按 单次显式选择 > 单站覆盖 > 全局默认 解析生效出口。"""
    if run_override == "direct":
        return "direct"
    if run_override == "proxy":
        return "proxy"
    if site_override == "direct":
        return "direct"
    if site_override == "proxy":
        return "proxy"
    return "proxy" if global_mode == "proxy" else "direct"


def resolve_effective_probe_mode(
    global_mode: str,
    site_override: str = "inherit",
) -> ProbeMode:
    if site_override in PROBE_MODES:
        return _normalized_probe_mode(site_override)
    return _normalized_probe_mode(global_mode)


def _normalized_ok_standard(ok_standard: str) -> OkStandard:
    for candidate in OK_STANDARDS:
        if ok_standard == candidate:
            return candidate
    return DEFAULT_OK_STANDARD


def resolve_effective_ok_standard(
    global_standard: str,
    site_override: str = "inherit",
) -> OkStandard:
    """按 单站覆盖（非 inherit） > 全局默认 解析正常判定标准。"""
    if site_override in OK_STANDARDS:
        return _normalized_ok_standard(site_override)
    return _normalized_ok_standard(global_standard)


def freeze_egress(
    mode: str,
    doh_provider: str,
    proxy_rows: list[dict[str, Any]],
    probe_mode: str = DEFAULT_PROBE_MODE,
    probe_path: str = DEFAULT_PROBE_PATH,
    ok_standard: str = DEFAULT_OK_STANDARD,
) -> EgressSnapshot:
    """校验并冻结本轮出口；proxy 模式无可用拨测代理时拒绝，不回退直连。"""
    normalized_mode: EgressMode = "proxy" if mode == "proxy" else "direct"
    provider: DoHProvider = "google" if doh_provider == "google" else "cloudflare"
    mode_value = _normalized_probe_mode(probe_mode)
    path_value = str(probe_path or "").strip() or DEFAULT_PROBE_PATH
    standard_value = _normalized_ok_standard(ok_standard)
    if normalized_mode == "direct":
        return EgressSnapshot(
            mode="direct",
            proxy_urls=(),
            doh_provider=provider,
            probe_mode=mode_value,
            probe_path=path_value,
            ok_standard=standard_value,
        )

    urls = tuple(
        str(row.get("url") or "").strip()
        for row in proxy_rows
        if bool(row.get("enabled")) and str(row.get("url") or "").strip()
    )
    if not urls:
        raise InvalidInputError(
            "走拨测代理需要至少一个启用的拨测代理，请先在出口配置中添加并启用代理"
        )
    return EgressSnapshot(
        mode="proxy",
        proxy_urls=urls,
        doh_provider=provider,
        probe_mode=mode_value,
        probe_path=path_value,
        ok_standard=standard_value,
    )
