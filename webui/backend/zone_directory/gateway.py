# -*- coding: utf-8 -*-
"""跨账号域名目录的引擎网关。

集中处理账号客户端构造、fresh zone 列表读取、zone 规范化、引擎重试日志
解析与失败分类；状态机与路由不直接接触引擎对象。
"""

from __future__ import annotations

import re
from threading import Event
from typing import Any, Callable, Optional

from .. import engine_adapter

_RETRY_RE = re.compile(
    r"^\[RETRY\]\s+(?P<method>[A-Z]+)\s+(?P<endpoint>\S+)\s+"
    r"(?P<label>.+?)(?:\s+(?P<status>\d{3}))?，\s*"
    r"(?P<delay>\d+(?:\.\d+)?)s\s*后重试\s*\((?P<attempt>\d+)/(?P<total>\d+)\)"
)


def account_name(account: dict[str, Any]) -> str:
    """返回账号展示与索引使用的稳定名称。"""
    return str(account.get("name") or account.get("email") or "unknown")


def normalize_zone_name(text: str) -> str:
    """从清单输入提取规范化 zone 名；无法解析时返回空字符串。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    value = engine_adapter.main_domain_name(raw)
    return str(value or "").strip().lower()


class DirectoryAccountClient:
    """单账号目录读取客户端；封装引擎 updater，只暴露读取能力。"""

    def __init__(self, updater: Any) -> None:
        self._updater = updater

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        """监听引擎重试日志；回调异常不影响原日志与请求。"""
        setter = getattr(self._updater, "set_output_listener", None)
        if callable(setter):
            setter(listener)

    def list_zones(self) -> list[dict[str, Any]]:
        zones = self._updater.get_all_zones()
        return [zone for zone in (zones or []) if isinstance(zone, dict)]

    def get_zone(self, zone_id: str) -> dict[str, Any]:
        """读取单个 zone 详情，解包 result；失败抛 EngineError。"""
        return engine_adapter.read_zone(self._updater, zone_id)


def create_directory_client(
    account: dict[str, Any],
    *,
    workers: int = 1,
    interval: float = 0.5,
    max_retries: int = 5,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
) -> DirectoryAccountClient:
    """为目录同步构造单账号客户端，保留自适应限速与重试。"""
    updater = engine_adapter.build_updater(
        account,
        workers=workers,
        interval=interval,
        max_retries=max_retries,
        proxy_pool=proxy_pool,
        stop_event=stop_event,
        always_rate_limit=True,
    )
    return DirectoryAccountClient(updater)


def fetch_zones(account: dict[str, Any]) -> list[dict[str, Any]]:
    """单账号同步读取入口；保留 engine_adapter.get_zones 便于测试替换。"""
    return list(engine_adapter.get_zones(account) or [])


def normalize_zone(zone: dict[str, Any]) -> Optional[dict[str, Any]]:
    """把 Cloudflare zone 结果规范化为目录条目；缺少 id/name 返回 None。"""
    if not isinstance(zone, dict):
        return None
    zone_id = str(zone.get("id") or "").strip()
    name = str(zone.get("name") or "").strip()
    if not zone_id or not name:
        return None
    nameservers = [
        str(item)
        for item in (zone.get("name_servers") or [])
        if str(item).strip()
    ]
    return {
        "id": zone_id,
        "name": name,
        "status": str(zone.get("status") or ""),
        "name_servers": nameservers,
    }


def normalize_zones(zones: Any) -> list[dict[str, Any]]:
    """规范化整个账号的 zone 列表，过滤不可定位条目。"""
    result: list[dict[str, Any]] = []
    if not isinstance(zones, list):
        return result
    for zone in zones:
        normalized = normalize_zone(zone)
        if normalized is not None:
            result.append(normalized)
    return result


def parse_retry_log(text: str) -> Optional[dict[str, Any]]:
    """解析引擎的 [RETRY] 日志；不匹配时返回 None。"""
    match = _RETRY_RE.search(str(text or "").strip())
    if not match:
        return None
    label = match.group("label").strip()
    status = match.group("status") or ""
    if status == "429" or "限流" in label:
        kind = "rate_limit"
    elif "网络错误" in label:
        kind = "network_error"
    else:
        kind = "server_error"
    return {
        "method": match.group("method"),
        "endpoint": match.group("endpoint"),
        "kind": kind,
        "delay": max(0.0, float(match.group("delay"))),
        "attempt": int(match.group("attempt")),
        "max_attempts": int(match.group("total")),
    }


def classify_error(message: str) -> tuple[str, bool]:
    """把引擎失败分类映射为契约中的 (error_kind, retryable)。"""
    label, retryable = engine_adapter.classify_failure(message)
    label_text = str(label or "")
    if "中断" in label_text or "取消" in label_text:
        return "cancelled", False
    if "限流" in label_text:
        return "rate_limit", True
    if "服务端临时错误" in label_text:
        return "server_error", True
    if "网络错误" in label_text:
        return "network_error", True
    if retryable:
        return "server_error", True
    return "manual", False
