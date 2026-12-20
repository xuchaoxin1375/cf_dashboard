# -*- coding: utf-8 -*-
"""引擎适配层：按文件路径加载 cloudflare_dns_tool.py，提供 Web 所需原语。

设计原则：
- 遗留引擎保持向后兼容，本层只做转接；引擎内 sys.exit 路径全部转换为 EngineError。
- 密钥永不原文返回界面层，一律经引擎 mask_secret 脱敏。
"""

from __future__ import annotations

import importlib.util
import os
import sys
from threading import Event, Lock
from typing import Any, Callable, Optional

ENGINE_FILENAME = "cloudflare_dns_tool.py"


class EngineError(Exception):
    """引擎调用失败（配置无效、认证失败、网络异常等）。"""


_engine_module: Any = None


def engine_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(os.path.dirname(here)), ENGINE_FILENAME)


def default_config_path() -> str:
    """Web/CLI 共用的账号配置文件预设（与引擎 CF_CONFIG_PATH 同源）。"""
    try:
        mod = engine()
        preset = str(getattr(mod, "CF_CONFIG_PATH", "") or "").strip()
        if preset:
            return preset
    except Exception:
        pass
    return os.getenv("CF_CONFIG_PATH", "").strip()


def engine() -> Any:
    """加载并缓存引擎模块。"""
    global _engine_module
    if _engine_module is None:
        path = engine_path()
        if not os.path.exists(path):
            raise EngineError(f"引擎文件不存在: {path}")
        spec = importlib.util.spec_from_file_location("cf_engine", path)
        if spec is None or spec.loader is None:
            raise EngineError("引擎模块加载失败")
        module = importlib.util.module_from_spec(spec)
        sys.modules["cf_engine"] = module
        spec.loader.exec_module(module)
        _engine_module = module
    return _engine_module


def engine_version() -> str:
    """返回遗留引擎版本标识。"""
    return str(getattr(engine(), "VERSION", ""))


def speed_presets() -> dict[str, Any]:
    """返回速度档位定义（浅拷贝，避免调用方修改引擎常量）。"""
    presets = getattr(engine(), "SPEED_PRESETS", {})
    return dict(presets) if isinstance(presets, dict) else {}


def speed_preset(name: str) -> Optional[dict[str, Any]]:
    """返回指定速度档位，不存在或格式非法时返回 None。"""
    preset = speed_presets().get(name)
    return dict(preset) if isinstance(preset, dict) else None


def default_api_max_retries() -> int:
    """返回默认最大重试次数。"""
    return int(getattr(engine(), "DEFAULT_API_MAX_RETRIES", 5))


def zones_csv_fieldnames() -> list[str]:
    """zone CSV 导出列顺序。"""
    return [
        str(item) for item in (getattr(engine(), "ZONES_CSV_FIELDNAMES", []) or [])
    ]


def failure_csv_fieldnames() -> list[str]:
    """失败清单 CSV 列名；引擎未定义时使用兼容默认值。"""
    fieldnames = list(getattr(engine(), "FAILURE_CSV_FIELDNAMES", []) or [])
    if fieldnames:
        return [str(item) for item in fieldnames]
    return [
        "account",
        "zone",
        "record_id",
        "name",
        "type",
        "old_content",
        "new_content",
        "action",
        "status",
        "attempts",
        "error",
        "timestamp",
    ]


def retry_csv_fieldnames() -> list[str]:
    """请求异常 CSV 列名；引擎未定义时使用兼容默认值。"""
    fieldnames = list(getattr(engine(), "RETRY_CSV_FIELDNAMES", []) or [])
    if fieldnames:
        return [str(item) for item in fieldnames]
    return [
        "account",
        "zone",
        "zone_id",
        "method",
        "endpoint",
        "kind",
        "http_status",
        "attempts",
        "resolved",
        "error",
        "timestamp",
    ]


def main_domain_name(value: str) -> str:
    """从输入文本提取根域名；无法解析时返回空字符串。"""
    result = engine().get_main_domain_name_from_str(str(value or ""))
    return str(result or "")


def parse_add_record_spec(spec: str) -> tuple[str, str, str]:
    """解析添加记录规格；格式错误时由引擎抛 ValueError。"""
    return engine().parse_add_record_spec(spec)


def classify_failure(message: str) -> tuple[str, bool]:
    """调用引擎失败分类，返回(分类文案, 是否可重试)。"""
    label, retryable = engine().classify_failure(message)
    return str(label or ""), bool(retryable)


def validate_proxy_url(url: str) -> str:
    """校验代理 URL；格式错误时抛 ValueError。"""
    return str(engine().validate_proxy_url(url))


def sanitize_proxy_url(url: str) -> str:
    """返回代理 URL 的脱敏展示形式。"""
    return str(engine().sanitize_proxy_url(url))


def load_proxy_file(path: str) -> list[str]:
    """读取代理列表文件。"""
    return list(engine().load_proxy_file(path))


def create_proxy_pool(urls: list[str], mode: str = "round-robin") -> Any:
    """构造引擎代理池。"""
    return engine().ProxyPool(list(urls), mode=mode)


def add_log_listener(listener: Callable[[str], None]) -> None:
    """注册全局引擎日志监听器；回调异常不影响引擎输出。"""
    engine().add_log_listener(listener)


def remove_log_listener(listener: Callable[[str], None]) -> None:
    """移除全局引擎日志监听器。"""
    engine().remove_log_listener(listener)


def get_accounts(config_path: str) -> list[dict]:
    """读取账号列表，失败抛 EngineError（不直接退出进程）。"""
    mod = engine()
    try:
        accounts = mod.get_cf_accounts(config_path)
    except SystemExit as exc:
        raise EngineError(f"配置文件无效或无可用账号: {config_path}") from exc
    if not accounts:
        raise EngineError(f"配置文件中没有可用账号: {config_path}")
    return accounts


def masked_accounts(accounts: list[dict]) -> list[dict[str, Any]]:
    """返回脱敏后的账号摘要，供界面展示（含 has_secret，不含原文）。"""
    mod = engine()
    rows: list[dict[str, Any]] = []
    for account in accounts:
        auth = account.get("auth_method", "")
        secret = account.get("token") or account.get("key") or ""
        rows.append(
            {
                "name": account.get("name") or account.get("email") or "unknown",
                "auth": auth,
                "email": account.get("email") or "不可用",
                "secret": mod.mask_secret(secret, show=False),
                "has_secret": bool(secret),
            }
        )
    return rows


def build_updater(
    account: dict,
    workers: int = 2,
    interval: float = 0.5,
    scope: str = "account",  # noqa: ARG001 - 作用域由调用方限速器体现，保持签名兼容
    max_retries: int = 5,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
    print_lock: Optional[Lock] = None,
    always_rate_limit: bool = False,
) -> Any:
    """为单个账号构造引擎 updater（限速器按传入间隔创建）。

    always_rate_limit=True 时即使 interval=0 也保留限速器实例，用于需要
    触发 429/临时错误后自适应退避的调用方。
    """
    mod = engine()
    stop = stop_event or Event()
    limiter = None
    if (interval and interval > 0) or always_rate_limit:
        limiter = mod.ApiRateLimiter(
            min_interval=max(0.0, float(interval)), stop_event=stop
        )
    return mod.CloudflareDNSUpdater(
        auth_method=account["auth_method"],
        api_token=account.get("token"),
        api_email=account.get("email"),
        api_key=account.get("key"),
        max_workers=max(1, workers),
        print_lock=print_lock or Lock(),
        stop_event=stop,
        account_name=account.get("name") or account.get("email") or "unknown",
        rate_limiter=limiter,
        api_max_retries=max_retries,
        proxy_pool=proxy_pool,
    )


def get_zones(account: dict, **updater_kwargs: Any) -> list[dict]:
    """读取账号下所有 zone，失败抛 EngineError。"""
    updater = build_updater(account, **updater_kwargs)
    try:
        return updater.get_all_zones()
    except Exception as exc:
        raise EngineError(f"读取域名列表失败: {exc}") from exc


def get_records(
    account: dict, zone_id: str, record_type: str = "ALL", **updater_kwargs: Any
) -> list[dict]:
    """读取单个 zone 的 DNS 记录，失败抛 EngineError。"""
    updater = build_updater(account, **updater_kwargs)
    try:
        return updater.get_dns_records(zone_id, record_type or "ALL")
    except Exception as exc:
        raise EngineError(f"读取 DNS 记录失败: {exc}") from exc


def load_whitelist_strict(path: str) -> list[str]:
    """读取白名单文件，失败抛 EngineError（不直接退出进程）。"""
    mod = engine()
    try:
        return mod.load_whitelist(path)
    except SystemExit as exc:
        raise EngineError(f"白名单文件无效: {path}") from exc


def load_resume_entries_strict(path: str) -> list[tuple[str, str]]:
    """读取重跑清单，失败抛 EngineError（不直接退出进程）。"""
    mod = engine()
    try:
        return mod.load_resume_entries(path)
    except (FileNotFoundError, ValueError) as exc:
        raise EngineError(f"重跑清单无效: {exc}") from exc


def slim_record(record: dict) -> dict[str, Any]:
    """记录精简视图，供表格展示（含备注与 MX 优先级透传）。"""
    prio = record.get("priority", None)
    try:
        prio = int(prio) if prio is not None else None
    except (TypeError, ValueError):
        prio = None
    return {
        "id": record.get("id", ""),
        "type": record.get("type", ""),
        "name": record.get("name", ""),
        "content": record.get("content", ""),
        "ttl": record.get("ttl", 1),
        "proxied": bool(record.get("proxied", False)),
        "comment": str(record.get("comment") or ""),
        "priority": prio,
    }


def write_record_full(
    updater: Any, zone_id: str, record_id: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """全量改写单条记录（含 comment/priority）。

    引擎 `update_dns_record` 的 payload 固定，不含 Cloudflare 新增字段；
    本函数经引擎传输层直发 PUT，引擎文件本身零改动。调用方须先完成校验。
    """
    allowed = {"type", "name", "content", "proxied", "ttl", "comment", "priority"}
    body = {k: v for k, v in payload.items() if k in allowed}
    if body.get("priority") is None:
        body.pop("priority", None)
    return updater.api_request(
        "PUT", f"/zones/{zone_id}/dns_records/{record_id}", json=body
    )


def create_record_full(
    updater: Any, zone_id: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """直建单条记录（含 comment/priority），返回 Cloudflare 原始结果。"""
    allowed = {"type", "name", "content", "proxied", "ttl", "comment", "priority"}
    body = {k: v for k, v in payload.items() if k in allowed}
    if body.get("priority") is None:
        body.pop("priority", None)
    if not str(body.get("comment") or ""):
        body.pop("comment", None)
    return updater.api_request(
        "POST", f"/zones/{zone_id}/dns_records", json=body
    )


def list_email_routing_addresses(updater: Any) -> list[dict[str, Any]]:
    """读取账号级邮箱转发目标，分页取回并归一化验证状态。"""
    try:
        account_id = updater.get_account_id()
    except Exception as exc:  # noqa: BLE001 - 统一转成 Web 可展示错误
        raise EngineError(f"无法获取账号 ID: {exc}") from exc
    if not account_id:
        raise EngineError("无法获取账号 ID，不能读取邮箱转发目标")
    try:
        raw_items: list[Any] = []
        page = 1
        while True:
            data = updater.api_request(
                "GET",
                f"/accounts/{account_id}/email/routing/addresses",
                params={"page": page, "per_page": 50},
            )
            batch = data.get("result", []) if isinstance(data, dict) else []
            if not isinstance(batch, list) or not batch:
                break
            raw_items.extend(batch)
            info = data.get("result_info", {}) if isinstance(data, dict) else {}
            if not isinstance(info, dict):
                info = {}
            total_pages = int(info.get("total_pages", 1) or 1)
            if page >= total_pages or page >= 4:
                break
            page += 1
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"读取邮箱转发目标失败: {exc}") from exc
    rows: list[dict[str, Any]] = []
    for item in raw_items:
        if isinstance(item, str):
            rows.append(
                {
                    "id": "",
                    "email": item,
                    "verified": False,
                    "created": "",
                    "modified": "",
                }
            )
            continue
        if not isinstance(item, dict):
            continue
        email = str(item.get("email") or "").strip()
        if not email:
            continue
        rows.append(
            {
                "id": str(item.get("id") or item.get("tag") or ""),
                "email": email,
                "verified": bool(item.get("verified")),
                "created": str(item.get("created") or ""),
                "modified": str(item.get("modified") or ""),
            }
        )
    return rows


def get_email_routing_catch_all(updater: Any, zone_id: str) -> dict[str, Any]:
    """读取 zone 的 catch-all 规则；未配置或无权读取时返回空状态。"""
    try:
        data = updater.api_request(
            "GET", f"/zones/{zone_id}/email/routing/rules/catch_all"
        )
    except Exception:  # noqa: BLE001 - 未配置时 Cloudflare 可能返回 404
        return {"enabled": False, "forward_to": [], "name": ""}
    result = data.get("result", {}) if isinstance(data, dict) else {}
    if not isinstance(result, dict):
        return {"enabled": False, "forward_to": [], "name": ""}
    forward_to: list[str] = []
    for action in result.get("actions") or []:
        if not isinstance(action, dict) or action.get("type") != "forward":
            continue
        value = action.get("value")
        if isinstance(value, list):
            forward_to.extend(str(item) for item in value if item)
        elif isinstance(value, str) and value:
            forward_to.append(value)
    return {
        "enabled": bool(result.get("enabled")),
        "forward_to": forward_to,
        "name": str(result.get("name") or ""),
    }
