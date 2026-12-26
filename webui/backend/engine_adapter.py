# -*- coding: utf-8 -*-
"""引擎适配层：把 `cf_engine` 能力整理为 Web 后端受控原语。

设计原则：
- 后端服务、领域网关与任务执行器只依赖本层，不直接拼接引擎对象或访问私有状态。
- 引擎配置、文件解析与协议错误在本层转换为 `EngineError`，由应用层统一映射为 502。
- 密钥永不原文返回界面层，一律经 `mask_secret` 脱敏。
"""

from __future__ import annotations

import os
from threading import Event, Lock
from typing import Any, Callable, Optional

from cf_engine import (
    CF_CONFIG_PATH,
    DEFAULT_API_MAX_RETRIES,
    DEFAULT_API_RETRY_BASE_DELAY,
    DEFAULT_API_RETRY_MAX_SLEEP,
    FAILURE_CSV_FIELDNAMES,
    RETRY_CSV_FIELDNAMES,
    SPEED_PRESETS,
    VERSION,
    ZONES_CSV_FIELDNAMES,
    ApiRateLimiter,
    BatchRunResult,
    CloudflareDNSUpdater,
    DNSOperationResult,
    OperationStats,
    ProxyPool,
    ZoneProvisionOptions,
    classify_failure as _classify_failure,
    failure_rows_for_results as _failure_rows_for_results,
    get_cf_accounts,
    get_main_domain_name_from_str,
    load_proxy_file as _load_proxy_file,
    load_resume_entries,
    load_whitelist,
    mask_secret,
    parse_add_record_spec as _parse_add_record_spec,
    provision_zone as _provision_zone,
    resume_filter_for_account as _resume_filter_for_account,
    sanitize_proxy_url as _sanitize_proxy_url,
    utc_now_iso as _utc_now_iso,
    validate_proxy_url as _validate_proxy_url,
    add_log_listener as _add_log_listener,
    remove_log_listener as _remove_log_listener,
    build_final_verdict as _build_final_verdict,
    build_records_for_domain as _build_records_for_domain,
)


class EngineError(Exception):
    """引擎调用失败（配置无效、认证失败、网络异常等）。"""


def default_config_path() -> str:
    """Web/引擎共用的账号配置文件预设（与引擎 CF_CONFIG_PATH 同源）。"""
    preset = str(CF_CONFIG_PATH or "").strip()
    if preset:
        return preset
    return os.getenv("CF_CONFIG_PATH", "").strip()


def engine_version() -> str:
    """返回引擎版本标识。"""
    return str(VERSION)


def speed_presets() -> dict[str, Any]:
    """返回速度档位定义（浅拷贝，避免调用方修改引擎常量）。"""
    return dict(SPEED_PRESETS)


def speed_preset(name: str) -> Optional[dict[str, Any]]:
    """返回指定速度档位，不存在或格式非法时返回 None。"""
    preset = speed_presets().get(name)
    return dict(preset) if isinstance(preset, dict) else None


def default_api_max_retries() -> int:
    """返回默认最大重试次数。"""
    return int(DEFAULT_API_MAX_RETRIES)


def default_api_retry_base_delay() -> float:
    """返回默认重试基础退避秒数。"""
    return float(DEFAULT_API_RETRY_BASE_DELAY)


def default_api_retry_max_sleep() -> float:
    """返回默认单次重试最大等待秒数。"""
    return float(DEFAULT_API_RETRY_MAX_SLEEP)


def zones_csv_fieldnames() -> list[str]:
    """zone CSV 导出列顺序。"""
    return [str(item) for item in ZONES_CSV_FIELDNAMES]


def failure_csv_fieldnames() -> list[str]:
    """失败清单 CSV 列名。"""
    return [str(item) for item in FAILURE_CSV_FIELDNAMES]


def retry_csv_fieldnames() -> list[str]:
    """请求异常 CSV 列名。"""
    return [str(item) for item in RETRY_CSV_FIELDNAMES]


def main_domain_name(value: str) -> str:
    """从输入文本提取根域名；无法解析时返回空字符串。"""
    result = get_main_domain_name_from_str(str(value or ""))
    return str(result or "")


def parse_add_record_spec(spec: str) -> tuple[str, str, str]:
    """解析添加记录规格；格式错误时由引擎抛 ValueError。"""
    return _parse_add_record_spec(spec)


def classify_failure(message: str) -> tuple[str, bool]:
    """调用引擎失败分类，返回(分类文案, 是否可重试)。"""
    label, retryable = _classify_failure(message)
    return str(label or ""), bool(retryable)


def validate_proxy_url(url: str) -> str:
    """校验代理 URL；格式错误时抛 ValueError。"""
    return str(_validate_proxy_url(url))


def sanitize_proxy_url(url: str) -> str:
    """返回代理 URL 的脱敏展示形式。"""
    return str(_sanitize_proxy_url(url))


def load_proxy_file(path: str) -> list[str]:
    """读取代理列表文件；文件不存在或格式错误时抛 EngineError。"""
    try:
        return list(_load_proxy_file(path))
    except (OSError, ValueError) as exc:
        raise EngineError(f"代理文件无效: {exc}") from exc


def create_proxy_pool(urls: list[str], mode: str = "round-robin") -> Any:
    """构造引擎代理池。"""
    return ProxyPool(list(urls), mode=mode)


def add_log_listener(listener: Callable[[str], None]) -> None:
    """注册全局引擎日志监听器；回调异常不影响引擎输出。"""
    _add_log_listener(listener)


def remove_log_listener(listener: Callable[[str], None]) -> None:
    """移除全局引擎日志监听器。"""
    _remove_log_listener(listener)


def get_accounts(config_path: str) -> list[dict]:
    """读取账号列表；配置无效抛 EngineError，配置有效但无账号返回空列表。"""
    try:
        accounts = get_cf_accounts(config_path)
    except (OSError, ValueError) as exc:
        raise EngineError(f"配置文件无效或无可用账号: {config_path}") from exc
    return accounts


def masked_accounts(accounts: list[dict]) -> list[dict[str, Any]]:
    """返回脱敏后的账号摘要，供界面展示（含 has_secret，不含原文）。"""
    rows: list[dict[str, Any]] = []
    for account in accounts:
        auth = account.get("auth_method", "")
        secret = account.get("token") or account.get("key") or ""
        rows.append(
            {
                "name": account.get("name") or account.get("email") or "unknown",
                "auth": auth,
                "email": account.get("email") or "不可用",
                "secret": mask_secret(secret, show=False),
                "has_secret": bool(secret),
            }
        )
    return rows


def build_updater(
    account: dict,
    workers: int = 2,
    interval: float = 0.5,
    scope: str = "account",  # 作用域由调用方限速器体现
    max_retries: int = 5,
    proxy_pool: Any = None,
    stop_event: Optional[Event] = None,
    print_lock: Optional[Lock] = None,
    always_rate_limit: bool = False,
    retry_base_delay: Optional[float] = None,
    retry_max_sleep: Optional[float] = None,
    explicit_domains: Optional[list[str]] = None,
) -> Any:
    """为单个账号构造引擎 updater（限速器按传入间隔创建）。

    always_rate_limit=True 时即使 interval=0 也保留限速器实例，用于需要
    触发 429/临时错误后自适应退避的调用方；重试退避与显式域名仅在传入时
    覆盖引擎默认值。
    """
    stop = stop_event or Event()
    limiter = None
    if (interval and interval > 0) or always_rate_limit:
        limiter = ApiRateLimiter(
            min_interval=max(0.0, float(interval)), stop_event=stop
        )
    kwargs: dict[str, Any] = {
        "auth_method": account["auth_method"],
        "api_token": account.get("token"),
        "api_email": account.get("email"),
        "api_key": account.get("key"),
        "max_workers": max(1, workers),
        "print_lock": print_lock or Lock(),
        "stop_event": stop,
        "account_name": account.get("name") or account.get("email") or "unknown",
        "rate_limiter": limiter,
        "api_max_retries": max_retries,
        "proxy_pool": proxy_pool,
    }
    if retry_base_delay is not None:
        kwargs["api_retry_base_delay"] = float(retry_base_delay)
    if retry_max_sleep is not None:
        kwargs["api_retry_max_sleep"] = float(retry_max_sleep)
    if explicit_domains:
        kwargs["explicit_domains"] = list(explicit_domains)
    return CloudflareDNSUpdater(**kwargs)


def get_zones(account: dict, **updater_kwargs: Any) -> list[dict]:
    """读取账号下所有 zone，失败抛 EngineError。"""
    updater = build_updater(account, **updater_kwargs)
    try:
        return updater.get_all_zones()
    except Exception as exc:
        raise EngineError(f"读取域名列表失败: {exc}") from exc


def unwrap_zone_detail(data: Any) -> dict[str, Any]:
    """解包引擎 get_zone 返回的 Cloudflare 结果对象。"""
    if not isinstance(data, dict):
        return {}
    if "result" in data:
        result = data.get("result")
        return dict(result) if isinstance(result, dict) else {}
    return dict(data)


def read_zone(updater: Any, zone_id: str) -> dict[str, Any]:
    """用已构造的 updater 读取单个 zone 详情；失败抛 EngineError。"""
    try:
        data = updater.get_zone(str(zone_id or "").strip())
    except Exception as exc:
        raise EngineError(f"读取域名信息失败: {exc}") from exc
    result = unwrap_zone_detail(data)
    if not result:
        raise EngineError("读取域名信息失败: 返回结果为空")
    return result


def get_zone(
    account: dict, zone_id: str, **updater_kwargs: Any
) -> dict[str, Any]:
    """读取单个 zone 详情并解包 result，失败抛 EngineError。"""
    updater = build_updater(account, **updater_kwargs)
    return read_zone(updater, zone_id)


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
    """读取白名单文件，失败抛 EngineError。"""
    try:
        return load_whitelist(path)
    except (OSError, ValueError) as exc:
        raise EngineError(f"白名单文件无效: {path}") from exc


def load_resume_entries_strict(path: str) -> list[tuple[str, str]]:
    """读取重跑清单，失败抛 EngineError。"""
    try:
        return load_resume_entries(path)
    except (OSError, ValueError) as exc:
        raise EngineError(f"重跑清单无效: {exc}") from exc


def resume_filter_for_account(
    entries: Optional[list[tuple[str, str]]], account_name: str
) -> Optional[set[str]]:
    """计算账号的重跑过滤集合；None 表示不过滤。"""
    return _resume_filter_for_account(entries, account_name)


def failure_rows_for_results(
    account_name: str, results: list[Any]
) -> list[dict[str, Any]]:
    """提取失败/取消结果行并补齐账号。"""
    return list(_failure_rows_for_results(account_name, results))


def utc_now_iso() -> str:
    """返回当前 UTC ISO8601 时间字符串。"""
    return str(_utc_now_iso())


def build_final_verdict(
    success: int,
    failed: int,
    cancelled_accounts: int,
    failure_rows: list[dict[str, Any]],
    interrupted: bool,
) -> tuple[int, list[str]]:
    """构建任务最终结论（退出码与输出行）。"""
    code, lines = _build_final_verdict(
        success,
        failed,
        cancelled_accounts,
        failure_rows,
        interrupted,
    )
    return int(code), [str(line) for line in lines]


def operation_stats() -> Any:
    """创建引擎操作统计对象。"""
    return OperationStats()


def operation_result(
    *,
    zone: str,
    name: str,
    record_type: str,
    old_content: Optional[str] = None,
    new_content: Optional[str] = None,
    status: str,
    message: str = "",
    account: str = "",
) -> Any:
    """构造单条操作结果（DNSOperationResult）。"""
    return DNSOperationResult(
        zone=zone,
        name=name,
        record_type=record_type,
        old_content=old_content,
        new_content=new_content,
        status=status,
        message=message,
        account=account,
    )


def batch_run_result(results: list[Any], stats: Any) -> Any:
    """构造单账号批处理结果（BatchRunResult）。"""
    return BatchRunResult(results=results, stats=stats)


def build_records_for_domain(
    domain: str,
    table: dict[str, dict[str, str]],
    server_ip: str,
    proxied: bool,
    ttl: int,
) -> list[dict[str, Any]]:
    """按表格/默认 IP 生成典型记录。"""
    return list(_build_records_for_domain(domain, table, server_ip, proxied, ttl))


def zone_provision_options(
    *,
    records: list[dict[str, Any]],
    forward_email: str = "",
    ssl_mode: str = "",
    do_dns: bool = True,
    do_activation: bool = True,
    do_email: bool = True,
    do_ssl: bool = True,
    do_security: bool = True,
    do_optimize: bool = True,
    activation_timeout: float = 300.0,
    activation_interval: float = 5.0,
    verbose: bool = False,
) -> Any:
    """构造引擎 zone provision 选项（ZoneProvisionOptions）。"""
    return ZoneProvisionOptions(
        records=records,
        forward_email=forward_email,
        ssl_mode=ssl_mode,
        do_dns=do_dns,
        do_activation=do_activation,
        do_email=do_email,
        do_ssl=do_ssl,
        do_security=do_security,
        do_optimize=do_optimize,
        activation_timeout=activation_timeout,
        activation_interval=activation_interval,
        verbose=verbose,
    )


def provision_zone(
    updater: Any,
    zone_id: str,
    zone_name: str,
    domain: str,
    options: Any,
) -> dict[str, str]:
    """对单个 zone 执行 provision，返回各步骤状态。"""
    result = _provision_zone(updater, zone_id, zone_name, domain, options)
    return dict(result or {})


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
    本函数经引擎传输入口直发 PUT。调用方须先完成校验。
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


def read_email_routing_summary(updater: Any, zone_id: str) -> dict[str, Any]:
    """读取 zone 的 Email Routing 摘要；单项失败写入错误并保留已读字段。"""
    zone = str(zone_id or "").strip()
    errors: list[str] = []
    enabled: Optional[bool] = None
    catch_all_enabled: Optional[bool] = None
    forward_to: list[str] = []
    if not zone:
        return {
            "email_routing_enabled": None,
            "catch_all_enabled": None,
            "catch_all_forward_to": [],
            "email_routing_error": "缺少 Zone ID，无法读取邮箱转发信息",
        }
    try:
        data = updater.api_request("GET", f"/zones/{zone}/email/routing")
        result = data.get("result", {}) if isinstance(data, dict) else {}
        if not isinstance(result, dict):
            raise ValueError("返回结果格式异常")
        enabled = bool(result.get("enabled"))
    except Exception as exc:  # noqa: BLE001 - 单项失败转成告警字段
        errors.append(f"读取邮箱路由设置失败: {exc}")
    try:
        data = updater.api_request(
            "GET", f"/zones/{zone}/email/routing/rules/catch_all"
        )
        result = data.get("result", {}) if isinstance(data, dict) else {}
        if not isinstance(result, dict):
            raise ValueError("返回结果格式异常")
        catch_all_enabled = bool(result.get("enabled"))
        for action in result.get("actions") or []:
            if not isinstance(action, dict) or action.get("type") != "forward":
                continue
            value = action.get("value")
            if isinstance(value, list):
                forward_to.extend(str(item) for item in value if item)
            elif isinstance(value, str) and value:
                forward_to.append(value)
    except Exception as exc:  # noqa: BLE001 - 单项失败转成告警字段
        errors.append(f"读取 catch-all 规则失败: {exc}")
    return {
        "email_routing_enabled": enabled,
        "catch_all_enabled": catch_all_enabled,
        "catch_all_forward_to": forward_to,
        "email_routing_error": "; ".join(errors)[:500],
    }


def _unwrap_email_result(payload: Any) -> Any:
    if isinstance(payload, dict) and "result" in payload:
        return payload.get("result")
    return payload


def normalize_email_routing_catch_all(result: Any) -> dict[str, Any]:
    """将 Cloudflare catch-all 规则归一化为前端契约结构。"""
    if not isinstance(result, dict):
        return {"enabled": False, "forward_to": [], "name": "", "action_type": ""}
    actions = [
        action
        for action in (result.get("actions") or [])
        if isinstance(action, dict)
    ]
    forward_to: list[str] = []
    for action in actions:
        if action.get("type") != "forward":
            continue
        value = action.get("value")
        if isinstance(value, list):
            forward_to.extend(str(item) for item in value if item)
        elif isinstance(value, str) and value:
            forward_to.append(value)
    action_type = str(actions[0].get("type") or "") if actions else ""
    return {
        "enabled": bool(result.get("enabled")),
        "forward_to": forward_to,
        "name": str(result.get("name") or ""),
        "action_type": action_type,
    }


def normalize_email_routing_rule(rule: Any) -> dict[str, Any]:
    """将 Cloudflare 命名规则归一化并计算可编辑判定与只读原因。"""
    if not isinstance(rule, dict):
        rule = {}
    matchers = [
        matcher
        for matcher in (rule.get("matchers") or [])
        if isinstance(matcher, dict)
    ]
    matcher_type = str(matchers[0].get("type") or "") if matchers else ""
    address = ""
    for matcher in matchers:
        if matcher.get("type") == "literal" and str(
            matcher.get("field") or "to"
        ) == "to":
            value = matcher.get("value")
            if value:
                address = str(value)
            break
    actions = [
        action
        for action in (rule.get("actions") or [])
        if isinstance(action, dict)
    ]
    action_type = str(actions[0].get("type") or "") if actions else ""
    forward_to: list[str] = []
    for action in actions:
        if action.get("type") != "forward":
            continue
        value = action.get("value")
        if isinstance(value, list):
            forward_to.extend(str(item) for item in value if item)
        elif isinstance(value, str) and value:
            forward_to.append(value)
    source = str(rule.get("source") or "")
    priority_raw = rule.get("priority")
    priority: Optional[int] = None
    if priority_raw is not None:
        try:
            priority = int(priority_raw)
        except (TypeError, ValueError):
            priority = None
    editable = False
    read_only_reason = ""
    if source.lower() == "wrangler":
        read_only_reason = (
            "由 Wrangler 管理的规则只读；请在 Wrangler 或 Cloudflare 控制台维护"
        )
    elif len(matchers) != 1 or matcher_type != "literal" or not address:
        read_only_reason = (
            "仅支持管理单个 literal to 匹配的规则；其他匹配方式只读，"
            "请在 Cloudflare 控制台维护"
        )
    elif len(actions) != 1 or action_type != "forward" or not forward_to:
        read_only_reason = (
            "仅支持管理转发（forward）规则；Drop、Worker 等动作只读，"
            "请在 Cloudflare 控制台维护"
        )
    else:
        editable = True
    return {
        "id": str(rule.get("id") or ""),
        "name": str(rule.get("name") or ""),
        "enabled": bool(rule.get("enabled")),
        "matcher_type": matcher_type,
        "address": address,
        "action_type": action_type,
        "forward_to": forward_to,
        "source": source,
        "priority": priority,
        "editable": editable,
        "read_only_reason": read_only_reason,
    }


def get_email_routing_settings(
    updater: Any, zone_id: str, *, raise_errors: bool = False
) -> dict[str, Any]:
    """读取 zone 邮箱路由设置；raise_errors 为真时读取失败抛 EngineError。"""
    try:
        result = updater.get_email_routing_settings(zone_id, raise_errors=raise_errors)
    except Exception as exc:  # noqa: BLE001 - 统一转成 Web 可展示错误
        if raise_errors:
            raise EngineError(f"读取邮箱路由设置失败: {exc}") from exc
        return {}
    return result if isinstance(result, dict) else {}


def get_email_routing_catch_all(
    updater: Any, zone_id: str, *, raise_errors: bool = False
) -> dict[str, Any]:
    """读取 zone 的 catch-all 规则；未配置或无权读取时按需返回空状态。"""
    try:
        data = updater.api_request(
            "GET", f"/zones/{zone_id}/email/routing/rules/catch_all"
        )
    except Exception as exc:  # noqa: BLE001 - 未配置时 Cloudflare 可能返回 404
        if raise_errors:
            raise EngineError(f"读取 catch-all 规则失败: {exc}") from exc
        return normalize_email_routing_catch_all({})
    result = data.get("result", {}) if isinstance(data, dict) else {}
    if not isinstance(result, dict):
        if raise_errors:
            raise EngineError("读取 catch-all 规则失败: 返回结果格式异常")
        return normalize_email_routing_catch_all({})
    return normalize_email_routing_catch_all(result)


def set_email_routing_catch_all(
    updater: Any,
    zone_id: str,
    *,
    enabled: bool,
    forward_email: Optional[str] = None,
    name: str = "",
) -> dict[str, Any]:
    """设置 catch-all 启停与转发目标，返回归一化规则。"""
    try:
        data = updater.set_email_routing_catch_all(
            zone_id,
            enabled=enabled,
            forward_email=forward_email,
            name=name,
        )
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"设置 catch-all 失败: {exc}") from exc
    result = _unwrap_email_result(data)
    if isinstance(result, dict) and result:
        return normalize_email_routing_catch_all(result)
    return get_email_routing_catch_all(updater, zone_id, raise_errors=True)


def update_email_routing_settings(
    updater: Any, zone_id: str, *, support_subaddress: bool
) -> dict[str, Any]:
    """更新 zone 邮箱设置（仅 support_subaddress），返回归一化结果。"""
    try:
        data = updater.update_email_routing_settings(
            zone_id, support_subaddress=support_subaddress
        )
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"更新邮箱路由设置失败: {exc}") from exc
    result = _unwrap_email_result(data)
    if not isinstance(result, dict):
        result = {}
    return {
        "enabled": bool(result.get("enabled")),
        "support_subaddress": bool(
            result["support_subaddress"]
            if "support_subaddress" in result
            else support_subaddress
        ),
        "settings_status": str(result.get("status") or ""),
    }


def disable_email_routing(updater: Any, zone_id: str) -> None:
    """停用 zone 的 Email Routing（移除 Cloudflare 管理的路由 DNS 记录）。"""
    try:
        updater.disable_email_routing(zone_id)
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"停用邮箱路由失败: {exc}") from exc


def list_email_routing_rules(updater: Any, zone_id: str) -> list[dict[str, Any]]:
    """读取 zone 命名规则并归一化（含只读判定）。"""
    try:
        raw = updater.list_email_routing_rules(zone_id)
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"读取邮箱路由规则失败: {exc}") from exc
    return [
        normalize_email_routing_rule(item)
        for item in (raw if isinstance(raw, list) else [])
    ]


def _find_email_routing_rule(
    updater: Any, zone_id: str, rule_id: str
) -> Optional[dict[str, Any]]:
    for item in list_email_routing_rules(updater, zone_id):
        if item.get("id") == rule_id:
            return item
    return None


def create_email_routing_rule(
    updater: Any,
    zone_id: str,
    *,
    address: str,
    forward_email: str,
    name: str = "",
    enabled: bool = True,
) -> dict[str, Any]:
    """创建 literal to + forward 命名规则并返回归一化结果。"""
    try:
        data = updater.create_email_routing_rule(
            zone_id,
            address,
            forward_email=forward_email,
            name=name,
            enabled=enabled,
        )
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"创建邮箱路由规则失败: {exc}") from exc
    result = _unwrap_email_result(data)
    rule = normalize_email_routing_rule(result)
    if rule["id"]:
        return rule
    found = next(
        (
            item
            for item in list_email_routing_rules(updater, zone_id)
            if str(item.get("address", "")).strip().lower()
            == address.strip().lower()
        ),
        None,
    )
    if found is not None:
        return found
    raise EngineError("创建邮箱路由规则失败: 返回结果缺少规则 ID")


def update_email_routing_rule(
    updater: Any,
    zone_id: str,
    rule_id: str,
    *,
    enabled: Optional[bool] = None,
    address: Optional[str] = None,
    forward_email: Optional[str] = None,
) -> dict[str, Any]:
    """更新命名规则并返回归一化结果。"""
    try:
        data = updater.update_email_routing_rule(
            zone_id,
            rule_id,
            enabled=enabled,
            address=address,
            forward_email=forward_email,
        )
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"更新邮箱路由规则失败: {exc}") from exc
    result = _unwrap_email_result(data)
    rule = normalize_email_routing_rule(result)
    if rule["id"]:
        return rule
    found = _find_email_routing_rule(updater, zone_id, rule_id)
    if found is not None:
        return found
    raise EngineError("更新邮箱路由规则失败: 返回结果缺少规则 ID")


def delete_email_routing_rule(updater: Any, zone_id: str, rule_id: str) -> None:
    """删除命名规则。"""
    try:
        updater.delete_email_routing_rule(zone_id, rule_id)
    except Exception as exc:  # noqa: BLE001
        raise EngineError(f"删除邮箱路由规则失败: {exc}") from exc
