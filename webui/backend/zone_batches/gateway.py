# -*- coding: utf-8 -*-
"""批量建域的引擎网关。

把当前遗留引擎的能力收敛到本文件：域名规范化、失败分类、账号客户端构造、
zone 字段提取。任务状态机与路由不直接接触遗留引擎对象；未来替换引擎时
只需要替换这里的实现。
"""

from __future__ import annotations

from threading import Event
from typing import Any, Callable, Optional

from .. import engine_adapter


class ZoneAccountClient:
    """单账号 zone 客户端；封装遗留 updater，只暴露建域所需能力。"""

    def __init__(self, updater: Any) -> None:
        self._updater = updater

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        """监听引擎重试日志；回调异常不影响原日志与请求。"""
        original = getattr(self._updater, "_safe_print", None)
        if not callable(original):
            return

        def hooked(*args: Any, **kwargs: Any) -> Any:
            try:
                listener(" ".join(str(arg) for arg in args))
            except Exception:  # noqa: BLE001 - 日志监听不能影响请求
                pass
            return original(*args, **kwargs)

        self._updater._safe_print = hooked  # noqa: SLF001

    def list_zones(self) -> list[dict[str, Any]]:
        zones = self._updater.get_all_zones()
        return [zone for zone in (zones or []) if isinstance(zone, dict)]

    def create_zone(self, domain: str) -> dict[str, Any]:
        response = self._updater.create_zone(domain)
        return response if isinstance(response, dict) else {}


def create_zone_client(
    account: dict[str, Any],
    *,
    workers: int,
    interval: float,
    max_retries: int,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
) -> ZoneAccountClient:
    """为一次批量建域构造账号客户端。

    与旧任务执行器不同，这里即使 interval=0 也保留限速器实例：没有固定间隔时
    不额外限速，但触发 429 或可重试错误后仍可叠加自适应退避。
    """
    mod = engine_adapter.engine()
    stop = stop_event or Event()
    limiter = mod.ApiRateLimiter(
        min_interval=max(0.0, float(interval)),
        stop_event=stop,
    )
    updater = mod.CloudflareDNSUpdater(
        auth_method=account["auth_method"],
        api_token=account.get("token"),
        api_email=account.get("email"),
        api_key=account.get("key"),
        max_workers=max(1, int(workers)),
        stop_event=stop,
        account_name=account.get("name") or account.get("email") or "unknown",
        rate_limiter=limiter,
        api_max_retries=max(0, int(max_retries)),
        proxy_pool=proxy_pool,
    )
    return ZoneAccountClient(updater)


def normalize_domain(text: str) -> str:
    """从输入文本提取规范化 zone 名；无法解析时返回空字符串。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    value = engine_adapter.engine().get_main_domain_name_from_str(raw)
    return str(value or "").strip().lower()


def zone_payload(zone: dict[str, Any]) -> dict[str, Any]:
    """把 Cloudflare zone 结果映射为契约中的逐项字段。"""
    nameservers = [
        str(item)
        for item in (zone.get("name_servers") or [])
        if str(item).strip()
    ]
    return {
        "zone_id": str(zone.get("id") or ""),
        "zone_status": str(zone.get("status") or ""),
        "nameservers": nameservers,
    }


def classify_error(message: str) -> tuple[str, bool]:
    """把引擎失败分类映射为契约中的 (error_kind, retryable)。"""
    label, retryable = engine_adapter.engine().classify_failure(message)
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
