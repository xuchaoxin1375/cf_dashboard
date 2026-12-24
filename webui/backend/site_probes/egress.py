# -*- coding: utf-8 -*-
"""拨测出口快照与代理可用性读取。

代理 URL 含凭据：只在冻结快照中保存，`repr=False` 且不进入结果、日志、审计或
API 响应。拨测复用现有出口代理配置（deps.get_proxy_config()），不另建代理池。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from ..errors import InvalidInputError
from .contracts import EgressMode, DoHProvider


@dataclass(frozen=True)
class EgressSnapshot:
    """一轮拨测冻结的出口配置。"""

    mode: EgressMode
    proxy_urls: tuple[str, ...] = field(default=(), repr=False)
    doh_provider: DoHProvider = "cloudflare"

    def proxies_for(self, index: int) -> Optional[dict[str, str]]:
        """返回第 index 个站点应使用的 requests proxies 映射；直连为 None。"""
        if self.mode != "proxy" or not self.proxy_urls:
            return None
        url = self.proxy_urls[max(0, int(index)) % len(self.proxy_urls)]
        return {"http": url, "https": url}


def _snapshot_proxy_config(
    proxy_config: Any,
) -> tuple[bool, str, list[tuple[str, bool]]]:
    if proxy_config is None:
        return False, "round-robin", []
    lock = getattr(proxy_config, "lock", None)
    if lock is not None:
        lock.acquire()
    try:
        enabled = bool(getattr(proxy_config, "enabled", False))
        mode = str(getattr(proxy_config, "mode", "") or "round-robin")
        entries: list[tuple[str, bool]] = []
        for entry in list(getattr(proxy_config, "entries", []) or []):
            url = str(getattr(entry, "url", "") or "").strip()
            is_enabled = bool(getattr(entry, "enabled", False))
            if url:
                entries.append((url, is_enabled))
        return enabled, mode, entries
    finally:
        if lock is not None:
            lock.release()


def proxy_availability(proxy_config: Any) -> dict[str, Any]:
    """返回可下发的代理可用状态，不含地址与凭据。"""
    enabled, mode, entries = _snapshot_proxy_config(proxy_config)
    enabled_count = sum(1 for _url, is_enabled in entries if is_enabled)
    return {
        "enabled": enabled,
        "active": bool(enabled and enabled_count > 0),
        "enabled_count": enabled_count,
        "total": len(entries),
        "mode": mode,
    }


def freeze_egress(
    mode: str,
    doh_provider: str,
    proxy_config: Any,
) -> EgressSnapshot:
    """校验并冻结本轮出口；proxy 模式无可用代理时拒绝，不回退直连。"""
    normalized_mode: EgressMode = "proxy" if mode == "proxy" else "direct"
    provider: DoHProvider = "google" if doh_provider == "google" else "cloudflare"
    if normalized_mode == "direct":
        return EgressSnapshot(mode="direct", proxy_urls=(), doh_provider=provider)

    enabled, _mode, entries = _snapshot_proxy_config(proxy_config)
    if not enabled:
        raise InvalidInputError("走代理拨测需要先启用出口代理，请先在代理设置中开启总开关")
    urls = tuple(url for url, is_enabled in entries if is_enabled)
    if not urls:
        raise InvalidInputError("走代理拨测需要至少一个启用的出口代理")
    return EgressSnapshot(mode="proxy", proxy_urls=urls, doh_provider=provider)
