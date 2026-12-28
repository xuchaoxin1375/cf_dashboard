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
_ZONE_MISSING_CODE_RE = re.compile(
    r"""['"]?code['"]?\s*[:=]\s*['"]?(?:1001|7003)\b""",
    re.IGNORECASE,
)


def is_zone_missing_error(message: str) -> bool:
    """判断单 zone 读取错误是否表示该账号已无此 zone。

    仅识别 HTTP 404 与 Cloudflare 明确的无效 zone 标识符错误码/文案；
    权限、限流、服务端与网络错误继续走既有错误分类。
    """
    text = str(message or "").strip().lower()
    if not text:
        return False
    if re.search(r"\bhttp\s*404\b", text):
        return True
    if "invalid zone identifier" in text:
        return True
    return bool(_ZONE_MISSING_CODE_RE.search(text))


def account_name(account: dict[str, Any]) -> str:
    """返回账号展示与索引使用的稳定名称。"""
    return str(account.get("name") or account.get("email") or "unknown")


def account_email(account: dict[str, Any]) -> str:
    """返回账号配置邮箱；不可用时为空字符串。"""
    return str(account.get("email") or "").strip()


ZONE_DETAIL_DEFAULTS: dict[str, Any] = {
    "cf_account_id": "",
    "cf_account_name": "",
    "plan_name": "",
    "zone_type": "",
    "paused": None,
    "development_mode": "",
    "created_on": "",
    "activated_on": "",
    "modified_on": "",
    "original_name_servers": [],
}


def normalize_zone_name(text: str) -> str:
    """从清单输入提取规范化 zone 名；无法解析时返回空字符串。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    value = engine_adapter.main_domain_name(raw)
    return str(value or "").strip().lower()


class DirectoryAccountClient:
    """单账号目录读取客户端；封装引擎 updater，只暴露读取能力。"""

    def __init__(self, updater: Any, *, page_workers: int = 1) -> None:
        self._updater = updater
        self._page_workers = max(1, int(page_workers))

    def set_log_listener(self, listener: Callable[[str], None]) -> None:
        """监听引擎重试日志；回调异常不影响原日志与请求。"""
        setter = getattr(self._updater, "set_output_listener", None)
        if callable(setter):
            setter(listener)

    def list_zones(self) -> list[dict[str, Any]]:
        if self._page_workers > 1:
            zones = self._updater.get_all_zones(page_workers=self._page_workers)
        else:
            zones = self._updater.get_all_zones()
        return [zone for zone in (zones or []) if isinstance(zone, dict)]

    def get_zone(self, zone_id: str) -> dict[str, Any]:
        """读取单个 zone 详情，解包 result；失败抛 EngineError。"""
        return engine_adapter.read_zone(self._updater, zone_id)

    def email_routing_summary(self, zone_id: str) -> dict[str, Any]:
        """读取 Email Routing 摘要；单项失败写入错误字段不抛异常。"""
        return engine_adapter.read_email_routing_summary(self._updater, zone_id)


def create_directory_client(
    account: dict[str, Any],
    *,
    workers: int = 1,
    interval: float = 0.5,
    max_retries: int = 5,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
    page_workers: int = 1,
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
    return DirectoryAccountClient(updater, page_workers=page_workers)


def fetch_zones(account: dict[str, Any]) -> list[dict[str, Any]]:
    """单账号同步读取入口；保留 engine_adapter.get_zones 便于测试替换。"""
    return list(engine_adapter.get_zones(account) or [])


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if str(item).strip()]


def zone_detail_fields(zone: dict[str, Any]) -> dict[str, Any]:
    """从原始 Cloudflare zone 结果提取详细扩展字段。"""
    if not isinstance(zone, dict):
        zone = {}
    account_raw = zone.get("account")
    if not isinstance(account_raw, dict):
        account_raw = {}
    plan_raw = zone.get("plan")
    if isinstance(plan_raw, dict):
        plan_name = str(plan_raw.get("name") or "").strip()
    else:
        plan_name = str(plan_raw or "").strip()
    raw_paused = zone.get("paused")
    paused: Optional[bool]
    if raw_paused is None:
        paused = None
    else:
        paused = bool(raw_paused)
    raw_dev = zone.get("development_mode")
    return {
        "cf_account_id": str(account_raw.get("id") or "").strip(),
        "cf_account_name": str(account_raw.get("name") or "").strip(),
        "plan_name": plan_name,
        "zone_type": str(zone.get("type") or zone.get("zone_type") or ""),
        "paused": paused,
        "development_mode": "" if raw_dev is None else str(raw_dev),
        "created_on": str(zone.get("created_on") or ""),
        "activated_on": str(zone.get("activated_on") or ""),
        "modified_on": str(zone.get("modified_on") or ""),
        "original_name_servers": _string_list(
            zone.get("original_name_servers")
        ),
    }


def copy_zone_fields(zone: dict[str, Any]) -> dict[str, Any]:
    """复制已规范化的目录条目，并为旧快照缺失的扩展字段补默认值。"""
    item = {
        "id": str(zone.get("id") or ""),
        "name": str(zone.get("name") or ""),
        "status": str(zone.get("status") or ""),
        "name_servers": _string_list(zone.get("name_servers")),
        "synced_at": str(zone.get("synced_at") or ""),
    }
    for key, default in ZONE_DETAIL_DEFAULTS.items():
        raw = zone.get(key, default)
        if key == "original_name_servers":
            item[key] = _string_list(raw)
        elif key == "paused":
            item[key] = None if raw is None else bool(raw)
        elif key == "development_mode":
            item[key] = "" if raw is None else str(raw)
        else:
            item[key] = str(raw or "")
    return item


def normalize_zone(zone: dict[str, Any]) -> Optional[dict[str, Any]]:
    """把 Cloudflare zone 结果规范化为目录条目；缺少 id/name 返回 None。"""
    if not isinstance(zone, dict):
        return None
    zone_id = str(zone.get("id") or "").strip()
    name = str(zone.get("name") or "").strip()
    if not zone_id or not name:
        return None
    if "cf_account_id" in zone or "plan_name" in zone:
        # 已规范化的条目（或测试/缓存回放）直接复制，避免重复提取丢失字段。
        item = copy_zone_fields(zone)
        item["id"] = zone_id
        item["name"] = name
        return item
    nameservers = _string_list(zone.get("name_servers"))
    item = {
        "id": zone_id,
        "name": name,
        "status": str(zone.get("status") or ""),
        "name_servers": nameservers,
    }
    item.update(zone_detail_fields(zone))
    return item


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
