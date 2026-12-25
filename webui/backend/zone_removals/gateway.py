# -*- coding: utf-8 -*-
"""待迁移域名移除任务的引擎网关。

把引擎客户端构造、fresh zone 列表读取、删除与失败分类收敛到本文件；
任务状态机与路由不直接接触引擎对象。
"""

from __future__ import annotations

from threading import Event
from typing import Any, Callable, Optional

from .. import engine_adapter


class ZoneRemovalClient:
    """单账号 zone 客户端；封装引擎 updater，只暴露读取与删除能力。"""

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

    def delete_zone(self, zone_id: str) -> dict[str, Any]:
        response = self._updater.delete_zone(zone_id)
        return response if isinstance(response, dict) else {}


def create_removal_client(
    account: dict[str, Any],
    *,
    workers: int,
    interval: float,
    max_retries: int,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
) -> ZoneRemovalClient:
    """为账号构造读取与删除共用的客户端，保留自适应限速与重试。"""
    updater = engine_adapter.build_updater(
        account,
        workers=workers,
        interval=interval,
        max_retries=max_retries,
        proxy_pool=proxy_pool,
        stop_event=stop_event,
        always_rate_limit=True,
    )
    return ZoneRemovalClient(updater)


def normalize_zone_name(text: str) -> str:
    """从清单行提取规范化 zone 名；无法解析时返回空字符串。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    value = engine_adapter.main_domain_name(raw)
    return str(value or "").strip().lower()


def is_moved(zone: dict[str, Any]) -> bool:
    """zone 是否为待迁移状态。"""
    return str(zone.get("status") or "").strip().lower() == "moved"


def moved_zones(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """从账号 zone 列表中筛出可定位的 moved zone。"""
    result: list[dict[str, Any]] = []
    for zone in zones:
        if not isinstance(zone, dict):
            continue
        if not is_moved(zone):
            continue
        if not str(zone.get("id") or "").strip():
            continue
        if not str(zone.get("name") or "").strip():
            continue
        result.append(zone)
    return result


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
