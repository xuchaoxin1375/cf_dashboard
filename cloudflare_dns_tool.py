#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cloudflare DNS 引擎模块。

提供账号配置读取、HTTP 传输与重试、限速与代理池、DNS 记录与 zone 操作、
邮箱转发、provision 与批量任务执行能力，供 WebUI 后端经适配层调用。
"""

from __future__ import annotations

import builtins
import ipaddress
import json
import os
import re
import time
from collections import Counter
from collections.abc import Iterable, Mapping
from concurrent.futures import (
    FIRST_COMPLETED,
    Future,
    ThreadPoolExecutor,
    wait,
)
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import Event, Lock, local as thread_local
from typing import Any, Callable, NoReturn, Optional, Union
from urllib.parse import urlparse

import requests

VERSION = "20260929"

# 默认配置文件路径，可通过环境变量 CF_CONFIG_PATH 或启动参数覆盖。
CF_CONFIG_PATH = os.getenv(
    "CF_CONFIG_PATH",
    os.path.join(os.path.expanduser("~"), "Desktop", "deploy_configs", "cf_config.csv"),
)

# Cloudflare 常见 DNS 记录类型。本脚本更新模式只处理这三类：
# - A    -> IPv4
# - AAAA -> IPv6
# - CNAME-> 域名别名
UPDATABLE_RECORD_TYPES = {"A", "AAAA", "CNAME"}

# 删除通配符记录时允许 ALL，因为通配符记录可能是 TXT/MX/SRV 等其他类型。
# 指定 ALL 时请求 Cloudflare 不带 type 过滤，由本地只筛选“名称以 * 开头”的记录。
DELETE_RECORD_TYPES = {"A", "AAAA", "CNAME", "ALL"}

# Cloudflare 官方 REST API 全局限额参考：1200 请求 / 5 分钟 ≈ 4 请求 / 秒。
# 保守模式默认只使用约一半额度：0.5 秒 / 请求 ≈ 2 请求 / 秒，给 Dashboard、
# 其他脚本、多个账号共享同一用户额度等情况留余量。
CF_GLOBAL_RATE_LIMIT_PER_5_MIN = 1200
CONSERVATIVE_REQUEST_INTERVAL = 0.5
CONSERVATIVE_ACCOUNT_WORKERS = 3
CONSERVATIVE_ZONE_WORKERS = 2
DEFAULT_RATE_LIMIT_SCOPE = "account"
DEFAULT_SPEED = "eco"
# 速度档位：默认 eco 保守（尽量不触碰限流），着急时用更高档位。
# 各档含义（account_workers / workers / request_interval 秒）：
# - eco：多账号各 3 并发、单账号内 2 并发、每账号约 2 请求/秒；
# - balanced：略微偏快，适合账号多、每账号域名少的日常批量；
# - fast：快速档，429 风险明显上升，失败项进清单需重跑；
# - turbo：不额外限速，仅保留自适应退避，限流几乎必然发生，只建议配合清单重跑使用。
SPEED_PRESETS: dict[str, dict[str, float]] = {
    "eco": {
        "account_workers": 3,
        "workers": 2,
        "request_interval": 0.5,
    },
    "balanced": {
        "account_workers": 5,
        "workers": 4,
        "request_interval": 0.2,
    },
    "fast": {
        "account_workers": 8,
        "workers": 6,
        "request_interval": 0.1,
    },
    "turbo": {
        "account_workers": 20,
        "workers": 20,
        "request_interval": 0.0,
    },
}
HARD_MAX_WORKERS = 20
DEFAULT_API_MAX_RETRIES = 5
DEFAULT_API_RETRY_BASE_DELAY = 2.0
DEFAULT_API_RETRY_MAX_SLEEP = 300.0

# 可重试的 HTTP 状态码。除 429 与常见 5xx 外，还覆盖 Cloudflare 源站错误
# 520~527/530（缓存/源站异常，常为临时性）以及 408/409/425 等临时性错误。
# 401/403/404 等语义性错误不在其中，失败即记账等待重跑，不做无意义重试。
RETRYABLE_HTTP_STATUS = frozenset(
    {
        408,
        409,
        425,
        429,
        500,
        502,
        503,
        504,
        520,
        521,
        522,
        523,
        524,
        525,
        526,
        527,
        530,
    }
)

# 自适应限速上限：连续触发限流时，限速器在用户配置间隔之上最多再叠加的秒数。
# 无 429/可重试错误时不叠加，小账号快速场景不受影响。
ADAPTIVE_MAX_EXTRA_INTERVAL = 5.0

# 失败清单 CSV 列。默认只写入 failed/cancelled 行，保持文件简洁；
# dry_run 预览行不写入失败清单。
FAILURE_CSV_FIELDNAMES = [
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

# 视为“未完成、需要重跑”的结果状态。done/skipped/dry_run_* 不在此列。
FAILURE_STATUSES = frozenset(
    {
        "error",
        "error_delete_old_after_migrate",
        "cancelled",
    }
)

# 请求异常清单 CSV 列。记录每一次出现过失败尝试的请求（含重试后成功），
# 用于大批量账号的稳定性复盘；与“最终失败”清单是两套口径。
RETRY_CSV_FIELDNAMES = [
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

# Cloudflare 拒绝同名同类型同内容的重复记录。撞上该错误说明目标内容已由
# 另一条记录达成，属于“已收敛”而非可重试故障，必须与临时错误区分处理。
CF_IDENTICAL_RECORD_ERROR_CODE = 81058


def is_identical_record_error(exc: BaseException | str) -> bool:
    """判断异常是否为 Cloudflare 81058（同名同内容记录已存在）。"""
    text = str(exc)
    if str(CF_IDENTICAL_RECORD_ERROR_CODE) in text:
        return True
    return "identical record" in text.lower()


# zone CSV 导出列。active 表示 Cloudflare 侧处于激活状态的 zone。
ZONES_CSV_FIELDNAMES = [
    "account",
    "name",
    "status",
    "zone_id",
    "nameservers",
]

# 基础安全设置：反机器人 / RUM 等默认不开启，只启用低风险基础项。
PROVISION_BASIC_SECURITY: dict[str, Any] = {
    "always_use_https": "on",
    "browser_check": "on",
    "security_level": "medium",
}
# 免费加速增益（与旧 cf_config_api.py 一致），默认开启。
PROVISION_SPEED: dict[str, Any] = {
    "speed_brain": "on",
    "0rtt": "on",
    "early_hints": "on",
}

# zone 级读取失败时最多尝试次数（初次 + 1 次补偿重试）。
ZONE_FETCH_MAX_ATTEMPTS = 2

PROXY_DEFAULT_MODE = "round-robin"
PROXY_FAILURE_COOLDOWN = 60.0



_LOG_LISTENERS: list[Callable[[str], None]] = []
_LOG_LISTENERS_LOCK = Lock()


def add_log_listener(listener: Callable[[str], None]) -> None:
    """注册全局日志监听器（幂等）；回调异常不影响正常输出。"""
    with _LOG_LISTENERS_LOCK:
        if listener not in _LOG_LISTENERS:
            _LOG_LISTENERS.append(listener)


def remove_log_listener(listener: Callable[[str], None]) -> None:
    """移除已注册的全局日志监听器。"""
    with _LOG_LISTENERS_LOCK:
        try:
            _LOG_LISTENERS.remove(listener)
        except ValueError:
            pass


def log_print(*args, **kwargs) -> None:
    """输出到控制台，并分发给已注册的全局日志监听器。"""
    sep = kwargs.get("sep", " ")
    if sep is None:
        sep = " "
    message = sep.join(str(arg) for arg in args)
    with _LOG_LISTENERS_LOCK:
        listeners = list(_LOG_LISTENERS)
    for listener in listeners:
        try:
            listener(message)
        except Exception:
            pass
    builtins.print(*args, **kwargs)






def get_main_domain_name_from_str(value: str, normalize: bool = True) -> str:
    """
    从一行文本、URL 或 Markdown 链接中尽量提取 hostname/domain。

    注意：
    - 该函数不依赖公共后缀列表，因此不会严格判断“主域/根域”。
    - 用于白名单时，建议白名单里直接写 Cloudflare zone 名，例如 example.com。
    - 若输入为 https://www.example.com/path，会返回 example.com。
    - 若输入为 *.example.com，会返回 example.com，便于和 zone 名匹配。

    Args:
        value: 待解析字符串，可以是域名、URL、Markdown 链接等。
        normalize: 是否小写化并去除首尾空白。

    Returns:
        解析到的域名/hostname；失败返回空字符串。
    """
    if value is None:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    # 兼容 Markdown 链接，例如：[example](https://www.example.com/path)
    md_link = re.search(r"\((https?://[^)]+)\)", text, flags=re.IGNORECASE)
    if md_link:
        text = md_link.group(1)

    # 去掉常见包裹符号，避免 "[example.com]" 这类格式影响解析。
    text = text.strip().strip("[]()<>\"'")

    # urlparse 需要 scheme 才能可靠识别 netloc；没有 scheme 时补 //。
    parse_target = (
        text if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.I) else f"//{text}"
    )
    parsed = urlparse(parse_target)
    host = parsed.hostname or ""

    # 如果 urlparse 没解析出 hostname，再用正则兜底提取域名片段。
    if not host:
        fallback = re.search(
            r"(?:https?://)?(?:www\.)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9][a-z0-9-]{0,61})",
            text,
            flags=re.IGNORECASE,
        )
        host = fallback.group(1) if fallback else ""

    host = host.strip().strip(".")
    if normalize:
        host = re.sub(r"\s+", "", host).lower()

    # 白名单匹配 Cloudflare zone 时，www. 和 *. 通常不是 zone 名本身。
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("*."):
        host = host[2:]

    # 简单域名格式校验；不支持下划线，符合 DNS hostname 常见约束。
    if not re.fullmatch(
        r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
        host,
        flags=re.IGNORECASE,
    ):
        return ""

    return host




def get_ip_version(value: str) -> Optional[int]:
    """返回 IP 版本：IPv4 -> 4，IPv6 -> 6；不是合法 IP 返回 None。"""
    try:
        return ipaddress.ip_address(str(value).strip()).version
    except ValueError:
        return None


def infer_record_type_from_content(content: str) -> str:
    """
    根据新内容自动推断记录类型。

    - IPv4 -> A
    - IPv6 -> AAAA
    - 其他内容无法自动推断，若要更新 CNAME 请显式指定 CNAME 类型。
    """
    version = get_ip_version(content)
    if version == 4:
        return "A"
    if version == 6:
        return "AAAA"
    raise ValueError(
        "record_type=auto 只能根据合法 IPv4/IPv6 自动判断；"
        "如需更新 CNAME，请显式指定 CNAME 类型"
    )


def resolve_update_record_type(
    record_type: str, new_content: str, old_content: Optional[str]
) -> str:
    """
    解析更新模式最终要处理的记录类型，并对 IP 类型做基础校验。

    设计原则：
    - 默认 auto，降低 IPv4/IPv6 使用门槛。
    - A 必须对应 IPv4，AAAA 必须对应 IPv6，避免误把 IPv6 写入 A 记录。
    - CNAME 内容不是 IP，不强制用 ipaddress 校验。
    """
    if not new_content:
        raise ValueError("更新模式必须提供新的内容")

    if record_type == "ALL":
        raise ValueError("更新模式不支持 ALL 类型；请使用 auto/A/AAAA/CNAME")

    final_type = (
        infer_record_type_from_content(new_content)
        if record_type == "auto"
        else record_type
    )
    if final_type not in UPDATABLE_RECORD_TYPES:
        raise ValueError(f"更新模式不支持记录类型: {record_type}")

    new_version = get_ip_version(new_content)
    old_version = get_ip_version(old_content) if old_content else None

    if final_type == "A":
        if new_version != 4:
            raise ValueError("A 记录的新内容必须是合法 IPv4 地址")
        if old_content and old_version not in {4, 6}:
            raise ValueError(
                "A 记录的旧内容必须是合法 IPv4/IPv6 地址；"
                "如需更新 CNAME 请显式指定 CNAME 类型"
            )

    if final_type == "AAAA":
        if new_version != 6:
            raise ValueError("AAAA 记录的新内容必须是合法 IPv6 地址")
        if old_content and old_version not in {4, 6}:
            raise ValueError(
                "AAAA 记录的旧内容必须是合法 IPv4/IPv6 地址；"
                "如需更新 CNAME 请显式指定 CNAME 类型"
            )

    return final_type


def record_type_for_ip_version(ip_version: int) -> str:
    """根据 IP 版本返回对应 DNS 记录类型。"""
    if ip_version == 4:
        return "A"
    if ip_version == 6:
        return "AAAA"
    raise ValueError(f"不支持的 IP 版本: {ip_version}")


def is_ip_family_migration(
    old_content: Optional[str], new_content: Optional[str]
) -> bool:
    """判断是否为 IPv4 <-> IPv6 跨记录类型迁移。"""
    if not old_content or not new_content:
        return False
    old_version = get_ip_version(old_content)
    new_version = get_ip_version(new_content)
    return (
        old_version in {4, 6} and new_version in {4, 6} and old_version != new_version
    )


def resolve_delete_ip_record_type(delete_ip: str, record_type: str) -> str:
    """
    解析“删除指向指定 IP 的记录”最终要读取的记录类型。

    删除 IPv4 时只需要扫描 A 记录；删除 IPv6 时只需要扫描 AAAA 记录。
    如果显式指定了不匹配的记录类型，则提前报错，避免误解。
    """
    ip_version = get_ip_version(delete_ip)
    if ip_version not in {4, 6}:
        raise ValueError("删除目标必须是合法 IPv4 或 IPv6 地址")

    inferred_type = record_type_for_ip_version(ip_version)
    if record_type in {"auto", "ALL", inferred_type}:
        return inferred_type

    raise ValueError(
        f"删除目标 {delete_ip} 对应记录类型为 {inferred_type}，"
        f"但当前记录类型 {record_type} 不匹配"
    )


def resolve_delete_record_type(record_type: str) -> str:
    """
    解析删除通配符模式最终使用的记录类型。

    删除模式没有 new_content，无法按 IP 自动判断，因此：
    - auto -> ALL
    - A/AAAA/CNAME -> 只删除对应类型的通配符记录
    - ALL -> 删除所有类型的通配符记录
    """
    if record_type == "auto":
        return "ALL"
    if record_type not in DELETE_RECORD_TYPES:
        raise ValueError("删除模式仅支持 auto/A/AAAA/CNAME/ALL 类型")
    return record_type


def is_wildcard_record_name(record_name: str) -> bool:
    """判断 Cloudflare 返回的记录名是否以星号开头，例如 *.example.com。"""
    return str(record_name or "").strip().startswith("*")


def normalize_content_for_compare(value: Optional[str]) -> str:
    """归一化 DNS 内容用于相等比对，不改变实际下发的原始值。

    - 去首尾空白；CNAME 忽略大小写与尾点；
    - IP 地址用 ipaddress 压缩表示，避免 IPv6 多种写法被误判为不同。
    """
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    lowered = text.lower().rstrip(".")
    try:
        return ipaddress.ip_address(text).compressed.lower()
    except ValueError:
        return lowered


def contents_equal(first: Optional[str], second: Optional[str]) -> bool:
    """比对两条 DNS 内容是否等价（归一化后）。"""
    return normalize_content_for_compare(first) == normalize_content_for_compare(second)


def is_rate_limit_api_payload(data: object) -> bool:
    """判断 success:false 的响应体是否实质为限流（值得重试）。

    Cloudflare 有时以 HTTP 200 + success:false 返回限流错误，
    此时不能按普通失败直接记账，应走 429 退避重试。
    """
    if not isinstance(data, dict):
        return False
    errors = data.get("errors")
    if not isinstance(errors, list):
        return False
    for item in errors:
        if not isinstance(item, dict):
            continue
        try:
            code = int(item.get("code", 0) or 0)
        except (TypeError, ValueError):
            code = 0
        message = str(item.get("message", "") or "").lower()
        if code in {10000, 8000000, 8000001}:
            return True
        if "rate limit" in message or "too many requests" in message:
            return True
    return False


def utc_now_iso() -> str:
    """返回当前 UTC 时间的 ISO8601 字符串，用于失败清单。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")








def load_resume_entries(path: str) -> list[tuple[str, str]]:
    """读取重跑清单 CSV，返回 (account, zone) 小写元组列表。

    account 为空表示适用于所有账号；zone 为空表示整个账号（账号级失败哨兵行），
    重跑时该账号不过滤、全量执行。
    """
    import csv

    entries: list[tuple[str, str]] = []
    with open(path, "r", newline="", encoding="utf-8-sig") as file_obj:
        reader = csv.DictReader(file_obj)
        if reader.fieldnames is None:
            return entries
        lowered = {str(name or "").strip().lower() for name in reader.fieldnames}
        if "zone" not in lowered:
            raise ValueError(f"重跑文件缺少 zone 列: {path}")
        for row in reader:
            account = (
                str(row.get("account") or row.get("Account") or "").strip().lower()
            )
            zone = str(row.get("zone") or row.get("Zone") or "").strip().lower()
            entries.append((account, zone))
    return entries


def resume_filter_for_account(
    entries: Optional[list[tuple[str, str]]], account_name: str
) -> Optional[set[str]]:
    """计算当前账号的重跑过滤集合。

    返回 None 表示不过滤（无重跑文件，或清单含本账号整账号哨兵行）；
    返回集合（含空集合）表示仅处理其中 zone，空集合即本账号无待重跑域名。
    """
    if entries is None:
        return None
    current = (account_name or "").strip().lower()
    for account, zone in entries:
        if not zone and account in {"", current}:
            return None
    return {zone for account, zone in entries if zone and account in {"", current}}




def infer_action_from_status(status: str) -> str:
    """从结果状态推断失败清单的 action 列。"""
    mapping = {
        "updated": "update",
        "updated_full": "full_replace",
        "created": "migrate",
        "deleted": "delete",
        "deleted_ip": "delete_ip",
        "deleted_old_after_migrate": "migrate",
        "deleted_old_full_migrate": "full_replace",
        "deleted_zone": "delete_zone",
        "cleared_dns": "delete_zone",
        "added_domain": "add",
        "added_record": "add",
        "updated_attrs": "set_attrs",
        "exported": "export",
        "error": "batch",
        "error_delete_old_after_migrate": "migrate",
        "cancelled": "batch",
        "deleted_duplicate_full": "full_replace",
        "dry_run_full_dedupe": "full_replace",
        "merged_duplicate": "update",
    }
    return mapping.get(status, "batch")


def classify_failure(error: str) -> tuple[str, bool]:
    """归类失败原因，返回 (原因说明, 是否可重跑)。

    可重跑仅指限流、服务端 5xx 与网络类临时错误；其余（4xx 语义错误、
    81058 重复记录、权限问题）重跑结果不变，必须人工处理后才能继续。
    """
    text = (error or "").lower()
    if "81058" in text or "identical record" in text:
        return "同名记录已存在（需确认是否保留多值）", False
    if "429" in text or "rate limit" in text or "限流" in text:
        return "触发 Cloudflare 限流", True
    for status in (
        "500",
        "502",
        "503",
        "504",
        "520",
        "521",
        "522",
        "523",
        "524",
        "525",
        "526",
        "527",
        "530",
    ):
        if f"http {status}" in text:
            return f"服务端临时错误 {status}", True
    if "网络请求失败" in error or "connection" in text or "timeout" in text:
        return "网络错误", True
    if "中断" in error or "取消" in error:
        return "任务中断或取消", True
    if "http 4" in text:
        return "请求被拒绝（重跑结果不变）", False
    return "需人工处理", False


def failure_row_sample(row: dict[str, Any]) -> str:
    """取失败行中最能定位问题的 account/zone/type/name 片段。"""
    parts = [str(row.get(key) or "") for key in ("account", "zone", "type", "name")]
    return "/".join(part for part in parts if part) or "-"


def failure_rows_for_results(
    account_name: str, results: list["DNSOperationResult"]
) -> list[dict[str, Any]]:
    """提取失败/取消行并补齐账号，供失败清单 CSV 使用。"""
    rows: list[dict[str, Any]] = []
    for item in results:
        if item.status not in FAILURE_STATUSES:
            continue
        if not item.account:
            item.account = account_name
        rows.append(item.to_failure_row(infer_action_from_status(item.status)))
    return rows




def serialize_zone_backup(
    account_name: str, zone: dict, records: list[dict]
) -> dict[str, Any]:
    """序列化单个 zone 的备份载荷（JSON 全量，可读可审计）。"""
    slim_records = [
        {
            "id": record.get("id", ""),
            "type": record.get("type", ""),
            "name": record.get("name", ""),
            "content": record.get("content", ""),
            "ttl": record.get("ttl", 1),
            "proxied": bool(record.get("proxied", False)),
        }
        for record in records
    ]
    return {
        "tool": "cloudflare_dns_tool",
        "version": VERSION,
        "account": account_name,
        "zone": zone.get("name", ""),
        "zone_id": zone.get("id", ""),
        "exported_at": utc_now_iso(),
        "record_count": len(slim_records),
        "records": slim_records,
    }


def format_bind_zone(zone_name: str, records: list[dict]) -> str:
    """生成简化 BIND 区域文件（仅记录行，供人阅读与外部工具消费）。

    注意：不含 SOA/NS 权威记录，不可直接灌入权威服务，仅作备份参考。
    """
    lines = [
        f"; cloudflare_dns_tool export, zone={zone_name}, at={utc_now_iso()}",
        f"$ORIGIN {zone_name}.",
    ]
    for record in records:
        r_type = str(record.get("type", ""))
        r_name = str(record.get("name", ""))
        short = "@" if r_name.lower() == zone_name.lower() else r_name
        content = str(record.get("content", ""))
        ttl = record.get("ttl", 1)
        proxied = "yes" if record.get("proxied") else "no"
        lines.append(f"{short}\t{ttl}\tIN\t{r_type}\t{content} ; proxied={proxied}")
    return "\n".join(lines) + "\n"


def write_zone_backup_file(
    base_dir: str, account_name: str, zone_name: str, payload: dict[str, Any], fmt: str
) -> str:
    """写入单个 zone 备份文件，返回写入路径。"""
    safe_account = re.sub(r"[^\w\-.]+", "_", account_name or "unknown")
    safe_zone = re.sub(r"[^\w\-.]+", "_", zone_name or "unknown")
    account_dir = os.path.join(os.path.abspath(base_dir), safe_account)
    os.makedirs(account_dir, exist_ok=True)
    if fmt == "bind":
        path = os.path.join(account_dir, f"{safe_zone}.bind")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(format_bind_zone(zone_name, payload.get("records", [])))
    else:
        path = os.path.join(account_dir, f"{safe_zone}.json")
        with open(path, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, ensure_ascii=False, indent=2)
    return path


def parse_add_record_spec(spec: str) -> tuple[str, str, str]:
    """解析 --add-record 参数，兼容 IPv6 内容中的冒号。

    支持 name:type:content、name-type-content、空格分隔。中间的 type
    通过已知类型 token 定位，避免 IPv6 的冒号破坏切分。名称含连字符时
    优先用冒号分隔，避免把名称片段误判为类型。
    """
    text = (spec or "").strip()
    if not text:
        raise ValueError("记录格式为空")
    # 名称不允许冒号，内容可能含冒号（IPv6）；先按前两个冒号切分。
    if ":" in text:
        name, _, rest = text.partition(":")
        if ":" in rest:
            rtype, _, content = rest.partition(":")
            if (
                name.strip()
                and re.fullmatch(r"[A-Za-z]+", rtype.strip())
                and content.strip()
            ):
                return name.strip(), rtype.strip().upper(), content.strip()
    match = re.match(
        r"^(?P<name>.+?)[\s:\-]+(?P<rtype>[A-Za-z]+)[\s:\-]+(?P<content>.+)$",
        text,
    )
    if not match:
        raise ValueError(
            "格式错误，支持 name:type:content / name-type-content / name type content，"
            f"收到: {spec}"
        )
    name = match.group("name").strip()
    rtype = match.group("rtype").strip().upper()
    content = match.group("content").strip()
    if not name or not rtype or not content:
        raise ValueError(
            "格式错误，支持 name:type:content / name-type-content / name type content，"
            f"收到: {spec}"
        )
    return name, rtype, content


def mask_secret(value: Optional[str], show: bool = False) -> str:
    """列表展示账号时默认隐藏 token/key，避免误泄露。"""
    if not value:
        return ""
    if show:
        return value
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def normalize_config_text(value: Any) -> str:
    """将配置值规范化为文本，并把常见表格空值统一转换为空字符串。"""
    if value is None:
        return ""

    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "null", "<na>"}:
        return ""
    return text




def interruptible_sleep(seconds: float, stop_event: Optional[Event] = None) -> None:
    """
    可被 Ctrl+C / stop_event 中断的 sleep。

    普通 time.sleep(300) 在收到 429 后可能长时间卡住。这里把长 sleep 切成短片，
    便于用户中断任务，也便于多线程任务尽快响应 stop_event。
    """
    if seconds <= 0:
        return

    deadline = time.monotonic() + seconds
    while True:
        if stop_event and stop_event.is_set():
            raise KeyboardInterrupt
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.5))


def parse_retry_after_seconds(value: Optional[str]) -> Optional[float]:
    """
    解析 Retry-After 响应头。

    RFC 允许 Retry-After 为秒数或 HTTP-date；Cloudflare 文档说明 REST API
    的 retry-after 为秒数，但这里兼容两种格式。
    """
    if not value:
        return None

    raw_value = value.strip()
    try:
        return max(0.0, float(raw_value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(raw_value)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None

    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())


def parse_ratelimit_reset_seconds(value: Optional[str]) -> Optional[float]:
    """
    从 Cloudflare Ratelimit 头中提取需要等待的 reset 时间。

    Cloudflare 示例：
        Ratelimit: "default";r=50;t=30
    其中 r 是剩余额度，t 是窗口重置秒数。若发现 r=0，则返回需要等待的 t。
    """
    if not value:
        return None

    waits: list[float] = []
    for remaining, reset_after in re.findall(r"r=(\d+)\s*;\s*t=(\d+)", value):
        try:
            if int(remaining) <= 0:
                waits.append(float(reset_after))
        except ValueError:
            continue

    if not waits:
        return None
    return max(waits)


def calc_retry_delay(
    headers: Mapping[str, str],
    attempt_index: int,
    base_delay: float,
    max_sleep: float,
) -> float:
    """
    计算限流/临时错误后的退避时间。

    优先级：
    1. retry-after：Cloudflare 明确告诉客户端等待多久。
    2. Ratelimit 中 r=0 的 t：等待当前窗口重置。
    3. 指数退避：兜底处理响应头缺失或网络错误。
    """
    delay = parse_retry_after_seconds(headers.get("retry-after"))
    if delay is None:
        delay = parse_ratelimit_reset_seconds(headers.get("Ratelimit"))
    if delay is None:
        delay = base_delay * (2**attempt_index)
    return min(max(0.0, delay), max_sleep)


class ApiRateLimiter:
    """
    本进程内共享的 Cloudflare API 调用限速器（ floor + 自适应叠加 ）。

    设计要点：
    - 账号多、zone 多时，即使每个账号/zone 线程并发，实际 API 请求仍会被统一限速。
    - 限速器只影响本脚本进程内的请求，无法感知其他脚本或 Cloudflare Dashboard。
      因此保守模式默认使用 0.5 秒/请求，为外部调用留出余量。
    - 该限速器是“最小请求间隔”模型，简单、可维护，不依赖第三方包。
    - 自适应部分只在触发 429/可重试错误后临时叠加等待；无错误时保持用户配置
      的 floor 不变，小账号快速场景不受影响（不漏优先、速度其次）。
    """

    def __init__(self, min_interval: float = 0.0, stop_event: Optional[Event] = None):
        self.min_interval = max(0.0, float(min_interval or 0.0))
        self._stop_event = stop_event or Event()
        self._lock = Lock()
        self._next_allowed_at = 0.0
        self._adaptive_extra = 0.0

    @property
    def enabled(self) -> bool:
        return self.min_interval > 0 or self._adaptive_extra > 0

    @property
    def adaptive_extra(self) -> float:
        with self._lock:
            return self._adaptive_extra

    def note_rate_limited(self) -> None:
        """记录一次限流/可重试错误，临时放大后续等待间隔。"""
        with self._lock:
            if self._adaptive_extra <= 0:
                self._adaptive_extra = 0.5
            else:
                self._adaptive_extra = min(
                    ADAPTIVE_MAX_EXTRA_INTERVAL, self._adaptive_extra * 2.0
                )

    def note_success(self) -> None:
        """记录一次成功，逐步衰减自适应叠加。"""
        with self._lock:
            if self._adaptive_extra > 0:
                self._adaptive_extra = max(0.0, self._adaptive_extra * 0.9)
                if self._adaptive_extra < 0.05:
                    self._adaptive_extra = 0.0

    def wait(self) -> None:
        """在发起 API 请求前调用，确保相邻请求至少间隔 floor + 自适应秒数。"""
        while True:
            if self._stop_event.is_set():
                raise KeyboardInterrupt

            with self._lock:
                interval = self.min_interval + self._adaptive_extra
                if interval <= 0:
                    return
                now = time.monotonic()
                wait_seconds = self._next_allowed_at - now
                if wait_seconds <= 0:
                    self._next_allowed_at = now + interval
                    return

            interruptible_sleep(min(wait_seconds, 0.5), self._stop_event)


def sanitize_proxy_url(url: str) -> str:
    """脱敏代理 URL：去掉 userinfo，仅保留 scheme://host:port，用于日志展示。"""
    try:
        parsed = urlparse(str(url).strip())
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        scheme = (parsed.scheme or "http").lower()
        return f"{scheme}://{host}{port}" if host else "***"
    except (ValueError, TypeError):
        return "***"


def validate_proxy_url(url: str) -> str:
    """校验代理 URL，返回规范化后的原始串（保留凭证供 requests 使用）。

    仅支持 http/https（requests 原生支持，无需额外依赖）。
    """
    text = str(url or "").strip()
    parsed = urlparse(text)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError(
            f"代理地址格式错误，需为 http(s)://[user:pass@]host:port，收到: {url}"
        )
    return text


def load_proxy_file(path: str) -> list[str]:
    """读取代理文件，每行一个 URL，空行与 # 注释忽略。"""
    proxies: list[str] = []
    try:
        with open(path, "r", encoding="utf-8") as file_obj:
            for line_no, raw_line in enumerate(file_obj, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    proxies.append(validate_proxy_url(line))
                except ValueError as exc:
                    log_print(f"[WARN] 代理文件第 {line_no} 行无效，已跳过: {exc}")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"代理文件不存在: {path}") from exc
    return proxies


class ProxyPool:
    """线程安全的出口代理池（HTTP/HTTPS）。

    作用与边界（诚实说明）：
    - 代理切换改变的是出口 IP 与链路，可缓解 egress-IP 级限流/封禁、
      本地链路故障，并在网络错误时自动切换，提高重试成功率；
    - Cloudflare REST 配额按 credential 计算（1200/5min），换代理
      不能提高该配额，配额侧仍需 --conservative/--request-interval。
    - 模式：round-robin（逐请求轮转，默认）、sticky（每线程固定一个）、
      failover（首个健康代理，仅故障时切换）。
    - 网络错误（RequestException）触发故障标记与冷却；429/5xx 属于
      服务端语义，不标记代理故障（round-robin 下次自然换出口）。
    """

    def __init__(
        self,
        urls: list[str],
        mode: str = PROXY_DEFAULT_MODE,
        failure_cooldown: float = PROXY_FAILURE_COOLDOWN,
    ):
        if mode not in {"round-robin", "sticky", "failover"}:
            raise ValueError(f"不支持的代理模式: {mode}")
        unique = list(dict.fromkeys(urls))
        if not unique:
            raise ValueError("代理池为空")
        self._urls = unique
        self._mode = mode
        self._cooldown = max(1.0, float(failure_cooldown))
        self._lock = Lock()
        self._counter = 0
        self._current = 0
        self._unhealthy: dict[str, float] = {}
        self._local = thread_local()

    @property
    def urls(self) -> list[str]:
        return list(self._urls)

    @property
    def mode(self) -> str:
        return self._mode

    def sanitized_list(self) -> str:
        return ", ".join(sanitize_proxy_url(url) for url in self._urls)

    def _healthy(self, url: str, now: float) -> bool:
        return self._unhealthy.get(url, 0.0) <= now

    def _pick_fallback(self) -> str:
        """全部不健康时仍选最早过期的，保证请求不被饿死。"""
        return min(self._urls, key=lambda url: self._unhealthy.get(url, 0.0))

    def next_proxy(self) -> str:
        """取下一个出口代理（必定返回一个，不断流）。"""
        now = time.monotonic()
        with self._lock:
            if self._mode == "sticky":
                idx = getattr(self._local, "proxy_index", None)
                if idx is None or not self._healthy(self._urls[idx], now):
                    idx = self._counter % len(self._urls)
                    self._counter += 1
                    self._local.proxy_index = idx
                url = self._urls[idx]
                return url if self._healthy(url, now) else self._pick_fallback()
            if self._mode == "failover":
                url = self._urls[self._current % len(self._urls)]
                if self._healthy(url, now):
                    return url
                for step in range(1, len(self._urls) + 1):
                    candidate = self._urls[(self._current + step) % len(self._urls)]
                    if self._healthy(candidate, now):
                        self._current += step
                        return candidate
                return self._pick_fallback()
            # round-robin
            for _ in range(len(self._urls)):
                url = self._urls[self._counter % len(self._urls)]
                self._counter += 1
                if self._healthy(url, now):
                    return url
            return self._pick_fallback()

    def report_success(self, url: str) -> None:
        with self._lock:
            self._unhealthy.pop(url, None)

    def report_failure(self, url: str) -> None:
        with self._lock:
            self._unhealthy[url] = time.monotonic() + self._cooldown




def cancel_pending_futures(futures: Iterable[Future[Any]]) -> None:
    """取消尚未开始执行的 future；已经运行中的线程会通过 stop_event 协作退出。"""
    for future in futures:
        future.cancel()


@dataclass
class DNSOperationResult:
    """单条 DNS 记录操作结果，可直接导出为失败清单 CSV。"""

    zone: str
    name: str
    record_type: str
    old_content: Optional[str]
    new_content: Optional[str]
    # updated / created / deleted / dry_run_* / skipped / error /
    # error_delete_old_after_migrate / cancelled
    status: str
    message: str = ""
    account: str = ""
    attempts: int = 1
    record_id: str = ""
    # 失败清单的 action 列；为空时由状态推断，避免全部退化成 "batch"。
    action: str = ""

    def to_failure_row(self, action: str) -> dict[str, Any]:
        """转换为失败清单 CSV 行；调用方保证 status 已属于失败集合。"""
        return {
            "account": self.account,
            "zone": self.zone,
            "record_id": self.record_id,
            "name": self.name,
            "type": self.record_type,
            "old_content": self.old_content or "",
            "new_content": self.new_content or "",
            "action": self.action or action or infer_action_from_status(self.status),
            "status": self.status,
            "attempts": self.attempts,
            "error": self.message,
            "timestamp": utc_now_iso(),
        }


@dataclass
class RequestAnomaly:
    """一次 Cloudflare API 请求的异常记录。

    只要某个请求出现过失败尝试（429/5xx/网络等）就记录一条，并标注最终是否
    恢复；供大批量账号复盘“当时出过错但重试后成功”的情况。
    """

    account: str
    method: str
    endpoint: str
    zone_id: str
    zone: str
    kind: str
    http_status: str
    attempts: int
    resolved: bool
    error: str
    timestamp: str

    def to_row(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "zone": self.zone,
            "zone_id": self.zone_id,
            "method": self.method,
            "endpoint": self.endpoint,
            "kind": self.kind,
            "http_status": self.http_status,
            "attempts": self.attempts,
            "resolved": "yes" if self.resolved else "no",
            "error": self.error,
            "timestamp": self.timestamp,
        }


@dataclass
class OperationStats:
    """线程安全统计信息。多个 zone 并发处理时统一累加。

    cancelled 统计因中断/取消而未执行的条目，与 errors 并列为
    “需要重跑”信号；skipped 仅表示本次按规则跳过，无需重跑。
    """

    updated: int = 0
    created: int = 0
    deleted: int = 0
    dry_run: int = 0
    skipped: int = 0
    errors: int = 0
    cancelled: int = 0
    _lock: Lock = field(default_factory=Lock, repr=False)

    def inc_updated(self) -> None:
        with self._lock:
            self.updated += 1

    def inc_created(self) -> None:
        with self._lock:
            self.created += 1

    def inc_deleted(self, count: int = 1) -> None:
        with self._lock:
            self.deleted += count

    def inc_dry_run(self) -> None:
        with self._lock:
            self.dry_run += 1

    def inc_skipped(self) -> None:
        with self._lock:
            self.skipped += 1

    def inc_errors(self) -> None:
        with self._lock:
            self.errors += 1

    def inc_cancelled(self, count: int = 1) -> None:
        with self._lock:
            self.cancelled += count

    def summary(self) -> str:
        with self._lock:
            return (
                f"updated={self.updated}, created={self.created}, "
                f"deleted={self.deleted}, dry_run={self.dry_run}, "
                f"skipped={self.skipped}, errors={self.errors}, "
                f"cancelled={self.cancelled}"
            )


@dataclass
class BatchRunResult:
    """单账号批处理结果（含对账字段）。"""

    results: list[DNSOperationResult]
    stats: OperationStats
    expected_zones: int = 0
    completed_zones: int = 0
    cancelled_zones: int = 0

    def reconcile_text(self) -> str:
        return (
            f"zones expected={self.expected_zones}, "
            f"completed={self.completed_zones}, "
            f"cancelled={self.cancelled_zones}"
        )






class CloudflareDNSUpdater:
    """
    Cloudflare DNS 操作封装。

    线程模型：
    - 每个账号会创建一个 CloudflareDNSUpdater。
    - 单账号内多个 zone 可以并发处理。
    - requests.Session 不是严格线程安全对象，所以这里使用 thread_local，
      确保每个工作线程独立持有一个 Session。
    - 多账号场景下可传入同一个 ApiRateLimiter，使所有账号/zone 线程共享
      一个本进程级别的 Cloudflare API 调用节流器。
    """

    BASE_URL = "https://api.cloudflare.com/client/v4"

    def __init__(
        self,
        auth_method: str,
        api_token: Optional[str] = None,
        api_email: Optional[str] = None,
        api_key: Optional[str] = None,
        max_workers: int = 5,
        print_lock: Optional[Lock] = None,
        stop_event: Optional[Event] = None,
        account_name: str = "unknown",
        rate_limiter: Optional[ApiRateLimiter] = None,
        api_max_retries: int = DEFAULT_API_MAX_RETRIES,
        api_retry_base_delay: float = DEFAULT_API_RETRY_BASE_DELAY,
        api_retry_max_sleep: float = DEFAULT_API_RETRY_MAX_SLEEP,
        explicit_domains: Optional[list[str]] = None,
        proxy_pool: Optional[ProxyPool] = None,
    ):
        self.max_workers = max_workers
        self.account_name = account_name
        self._explicit_domains = explicit_domains
        self._print_lock = print_lock or Lock()
        self._stop_event = stop_event or Event()
        self._thread_local = thread_local()
        self._rate_limiter = rate_limiter
        self._proxy_pool = proxy_pool
        # 可选进度回调 progress_cb(zone_name, state)，state 为 done/error/cancelled。
        # CLI 不设置；Web 任务层可设置以接收 zone 级进度，回调异常不影响引擎。
        self.progress_cb: Optional[Callable[[str, str], None]] = None
        # 可选输出监听器(例如 Web 批量建域解析重试日志)；回调异常不影响日志与请求。
        self._output_listener: Optional[Callable[[str], None]] = None
        self._api_max_retries = max(0, int(api_max_retries))
        self._api_retry_base_delay = max(0.1, float(api_retry_base_delay))
        self._api_retry_max_sleep = max(1.0, float(api_retry_max_sleep))
        # 账号 ID 缓存:zone 创建、邮箱转发等接口需要,按凭证解析一次即可。
        self._account_id: Optional[str] = None
        self._account_id_loaded = False
        # 请求异常历史：请求出现失败尝试（含重试后成功）就记一条，
        # 供账号结束后输出“请求异常汇总/清单”。zone id→name 缓存用于定位。
        self._anomalies: list[RequestAnomaly] = []
        self._anomaly_lock = Lock()
        self._zone_names: dict[str, str] = {}

        if auth_method == "token":
            if not api_token:
                raise ValueError("API Token 不能为空")
            self._headers = {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            }
        elif auth_method == "key":
            if not api_email or not api_key:
                raise ValueError("API Email 和 API Key 不能为空")
            self._headers = {
                "X-Auth-Email": api_email,
                "X-Auth-Key": api_key,
                "Content-Type": "application/json",
            }
        else:
            raise ValueError("auth_method 仅支持 token 或 key")

    def _get_session(self) -> requests.Session:
        """为当前线程获取/创建 requests.Session。"""
        session = getattr(self._thread_local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update(self._headers)
            self._thread_local.session = session
        return session

    def set_output_listener(
        self, listener: Optional[Callable[[str], None]]
    ) -> None:
        """设置本 updater 的输出监听器；回调异常不影响日志与请求。"""
        self._output_listener = listener

    def stop_requested(self) -> bool:
        """是否已请求停止(供 Web 侧只读判断)。"""
        return self._stop_event.is_set()

    def _safe_print(self, *args, **kwargs) -> None:
        """多线程环境下串行打印，并通知可选输出监听器。"""
        listener = self._output_listener
        if listener is not None:
            sep = kwargs.get("sep", " ")
            if sep is None:
                sep = " "
            try:
                listener(sep.join(str(arg) for arg in args))
            except Exception:
                pass
        with self._print_lock:
            log_print(*args, **kwargs)

    def _should_stop(self) -> bool:
        return self._stop_event.is_set()

    def _check_stop(self) -> None:
        if self._should_stop():
            raise KeyboardInterrupt

    def api_request(self, method: str, endpoint: str, **kwargs) -> dict:
        """受控公开传输入口，供 Web 适配层复用限速、重试与异常记录。"""
        return self._request(method, endpoint, **kwargs)

    def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """
        统一处理 Cloudflare API 请求、限速和重试。

        限流处理策略：
        - 请求前先经过 ApiRateLimiter，控制本脚本进程内的总体请求间隔。
        - 收到 HTTP 429 时，优先使用 retry-after，其次使用 Ratelimit 头中的 t。
        - 对 RETRYABLE_HTTP_STATUS（含 Cloudflare 520~527/530）与短暂网络错误
          做有限次数指数退避重试；401/403/404 等语义错误直接失败记账。
        - HTTP 200 + success:false 若为限流载荷，同样走 429 退避重试。
        - 每次限流/可重试错误会通知限速器临时叠加等待；成功则逐步衰减，
          因此小账号快速场景不受影响，大批量限流场景自动变慢但不丢。
        """
        url = f"{self.BASE_URL}{endpoint}"
        last_error = ""
        last_status = ""
        failed_attempts: list[str] = []
        failed_statuses: list[str] = []

        def record_final_failure(
            message: str,
            http_status: str = "",
            cause: BaseException | None = None,
        ) -> NoReturn:
            """记录最终失败（含重试耗尽）并抛出，保证异常报告不遗漏。"""
            self._record_request_anomaly(
                method=method,
                endpoint=endpoint,
                attempts=len(failed_attempts) + 1,
                error=message,
                resolved=False,
                http_status=http_status,
            )
            if cause is not None:
                raise Exception(message) from cause  # noqa: TRY002 - 保持既有异常契约
            raise Exception(message)  # noqa: TRY002 - 保持既有异常契约

        for attempt in range(self._api_max_retries + 1):
            self._check_stop()
            if self._rate_limiter:
                self._rate_limiter.wait()
            proxy_url = self._proxy_pool.next_proxy() if self._proxy_pool else None
            proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

            try:
                resp = self._get_session().request(
                    method, url, timeout=30, proxies=proxies, **kwargs
                )
            except requests.RequestException as exc:
                if self._proxy_pool and proxy_url:
                    self._proxy_pool.report_failure(proxy_url)
                if self._rate_limiter:
                    self._rate_limiter.note_rate_limited()
                last_error = f"网络请求失败: {exc}"
                last_status = ""
                if attempt >= self._api_max_retries:
                    record_final_failure(last_error, "", exc)
                failed_attempts.append(last_error)
                failed_statuses.append("")

                delay = min(
                    self._api_retry_base_delay * (2**attempt),
                    self._api_retry_max_sleep,
                )
                self._safe_print(
                    f"[RETRY] {method} {endpoint} 网络错误，{delay:.1f}s 后重试 "
                    f"({attempt + 1}/{self._api_max_retries})"
                )
                interruptible_sleep(delay, self._stop_event)
                continue

            status = resp.status_code
            if status in RETRYABLE_HTTP_STATUS:
                if self._rate_limiter:
                    self._rate_limiter.note_rate_limited()
                last_error = f"HTTP {status}: {resp.text[:300]}"
                last_status = str(status)
                if attempt >= self._api_max_retries:
                    record_final_failure(last_error, last_status)
                failed_attempts.append(last_error)
                failed_statuses.append(last_status)

                delay = calc_retry_delay(
                    resp.headers,
                    attempt_index=attempt,
                    base_delay=self._api_retry_base_delay,
                    max_sleep=self._api_retry_max_sleep,
                )
                label = "触发 Cloudflare 限流" if status == 429 else "服务端临时错误"
                self._safe_print(
                    f"[RETRY] {method} {endpoint} {label} {status}，"
                    f"{delay:.1f}s 后重试 ({attempt + 1}/{self._api_max_retries})"
                )
                interruptible_sleep(delay, self._stop_event)
                continue

            try:
                data = resp.json()
            except ValueError as exc:
                # 可重试状态已在上一步处理；此处非 JSON 视为硬失败。
                record_final_failure(
                    f"HTTP {status}: 返回非 JSON 内容: {resp.text[:300]}",
                    str(status) if not resp.ok else "",
                    exc,
                )

            if not resp.ok or not data.get("success"):
                if is_rate_limit_api_payload(data):
                    if self._rate_limiter:
                        self._rate_limiter.note_rate_limited()
                    last_error = (
                        f"HTTP {status}, API 限流载荷: {data.get('errors', [])}"
                    )
                    last_status = str(status) if not resp.ok else ""
                    if attempt >= self._api_max_retries:
                        record_final_failure(last_error, last_status)
                    failed_attempts.append(last_error)
                    failed_statuses.append(last_status)
                    delay = calc_retry_delay(
                        resp.headers,
                        attempt_index=attempt,
                        base_delay=self._api_retry_base_delay,
                        max_sleep=self._api_retry_max_sleep,
                    )
                    self._safe_print(
                        f"[RETRY] {method} {endpoint} 限流载荷，"
                        f"{delay:.1f}s 后重试 ({attempt + 1}/{self._api_max_retries})"
                    )
                    interruptible_sleep(delay, self._stop_event)
                    continue
                record_final_failure(
                    f"HTTP {status}, API 请求失败: {data.get('errors', [])}",
                    str(status) if not resp.ok else "",
                )

            if failed_attempts:
                self._record_request_anomaly(
                    method=method,
                    endpoint=endpoint,
                    attempts=len(failed_attempts) + 1,
                    error=failed_attempts[-1],
                    resolved=True,
                    http_status=failed_statuses[-1] if failed_statuses else "",
                )
            if self._rate_limiter:
                self._rate_limiter.note_success()
            if self._proxy_pool and proxy_url:
                self._proxy_pool.report_success(proxy_url)
            return data

        record_final_failure(
            last_error or f"API 请求失败: {method} {endpoint}", last_status
        )

    def _zone_name_for_endpoint(self, endpoint: str) -> tuple[str, str]:
        """从 /zones/<id>/... 端点解析 zone id 与已知名称。"""
        match = re.search(r"/zones/([0-9a-fA-F]{32})(?:/|$)", endpoint)
        if not match:
            return "", ""
        zone_id = match.group(1)
        return zone_id, self._zone_names.get(zone_id, "")

    def _record_request_anomaly(
        self,
        method: str,
        endpoint: str,
        attempts: int,
        error: str,
        resolved: bool,
        http_status: str = "",
    ) -> None:
        """记录一条请求异常（含重试后成功），线程安全。"""
        zone_id, zone = self._zone_name_for_endpoint(endpoint)
        kind = classify_failure(error)[0]
        anomaly = RequestAnomaly(
            account=self.account_name,
            method=method,
            endpoint=endpoint,
            zone_id=zone_id,
            zone=zone,
            kind=kind,
            http_status=http_status,
            attempts=attempts,
            resolved=resolved,
            error=error,
            timestamp=utc_now_iso(),
        )
        with self._anomaly_lock:
            self._anomalies.append(anomaly)

    def request_anomalies(self) -> list[dict[str, Any]]:
        """返回本账号的请求异常清单（按发生顺序，供汇总/导出）。"""
        with self._anomaly_lock:
            return [anomaly.to_row() for anomaly in self._anomalies]

    def zone_exists(self, domain: str) -> bool:
        """快速检查某域名/zone 是否存在于当前账号。"""
        target = (get_main_domain_name_from_str(domain) or domain.strip()).lower()
        data = self._request(
            "GET",
            "/zones",
            params={"name": target, "page": 1, "per_page": 1, "status": "active"},
        )
        for zone in data.get("result", []):
            if zone.get("name", "").lower() == target:
                return True
        return False

    def get_all_zones(self) -> list[dict]:
        """分页读取当前账号下所有 zone。"""
        zones: list[dict] = []
        page = 1
        while True:
            self._check_stop()
            data = self._request("GET", "/zones", params={"page": page, "per_page": 50})
            zones.extend(data.get("result", []))

            result_info = data.get("result_info", {})
            total_pages = int(result_info.get("total_pages", 1) or 1)
            if page >= total_pages:
                break
            page += 1
            # 分页间隔走可中断 sleep；真正的请求节流由 ApiRateLimiter 承担。
            interruptible_sleep(0.2, self._stop_event)
        for zone in zones:
            zone_id = str(zone.get("id") or "")
            zone_name = str(zone.get("name") or "")
            if zone_id and zone_name:
                self._zone_names[zone_id] = zone_name
        return zones

    def get_dns_records(
        self, zone_id: str, record_type: Optional[str] = "A"
    ) -> list[dict]:
        """
        分页读取某个 zone 下的 DNS 记录。

        Args:
            zone_id: Cloudflare zone id。
            record_type: A/AAAA/CNAME 等；为 None 或 ALL 时不按类型过滤。
        """
        records: list[dict] = []
        page = 1
        while True:
            self._check_stop()
            # 显式声明 value 可为 int 或 str，避免 Pylance/pyright 将该字典
            # 从初始值错误推断为 dict[str, int]，从而在后续写入 "type" 字符串时报错。
            params: dict[str, Union[int, str]] = {"page": page, "per_page": 100}
            if record_type and record_type != "ALL":
                params["type"] = record_type

            data = self._request("GET", f"/zones/{zone_id}/dns_records", params=params)
            records.extend(data.get("result", []))

            result_info = data.get("result_info", {})
            total_pages = int(result_info.get("total_pages", 1) or 1)
            if page >= total_pages:
                break
            page += 1
            interruptible_sleep(0.1, self._stop_event)
        return records

    def _fetch_records_with_retry(
        self,
        zone_id: str,
        zone_name: str,
        record_type: Optional[str],
        stats: OperationStats,
        results: list[DNSOperationResult],
        action: str,
    ) -> Optional[list[dict]]:
        """读取单个 zone 的记录，失败时做一次补偿重试，仍失败则记账返回 None。

        避免“读失败 = 整个 zone 本次静默跳过”：最终失败会产生一条
        record_type=ZONE、status=error 的记账，供失败清单与重跑使用。
        """
        last_error = ""
        for attempt in range(1, ZONE_FETCH_MAX_ATTEMPTS + 1):
            try:
                return self.get_dns_records(zone_id, record_type)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                last_error = str(exc)
                if attempt < ZONE_FETCH_MAX_ATTEMPTS:
                    self._safe_print(
                        f"  [zone] {zone_name} 读取记录失败，第 {attempt} 次重试: {exc}"
                    )
                    interruptible_sleep(float(attempt), self._stop_event)
        self._safe_print(f"  [zone] {zone_name} 获取记录失败: {last_error}")
        stats.inc_errors()
        results.append(
            DNSOperationResult(
                zone=zone_name,
                name="",
                record_type="ZONE",
                old_content=None,
                new_content=None,
                status="error",
                message=f"{action} 读取记录失败: {last_error}",
                account=self.account_name,
                attempts=ZONE_FETCH_MAX_ATTEMPTS,
            )
        )
        return None

    def _mark_remaining_cancelled(
        self,
        results: list[DNSOperationResult],
        stats: OperationStats,
        zone_name: str,
        record_type_label: str,
        remaining: list[dict],
        action: str,
    ) -> None:
        """中断时把未处理的记录记为 cancelled，避免静默丢失。

        剩余条数较多时记一条聚合行，避免失败清单膨胀。
        """
        if not remaining:
            return
        stats.inc_cancelled(len(remaining))
        if len(remaining) > 50:
            results.append(
                DNSOperationResult(
                    zone=zone_name,
                    name=f"(剩余 {len(remaining)} 条记录未执行)",
                    record_type=record_type_label,
                    old_content=None,
                    new_content=None,
                    status="cancelled",
                    message=f"{action} 被中断",
                    account=self.account_name,
                )
            )
            return
        for record in remaining:
            results.append(
                DNSOperationResult(
                    zone=zone_name,
                    name=str(record.get("name", "")),
                    record_type=str(record.get("type", record_type_label)),
                    old_content=str(record.get("content", "")),
                    new_content=None,
                    status="cancelled",
                    message=f"{action} 被中断",
                    account=self.account_name,
                    record_id=str(record.get("id", "")),
                )
            )

    def _drain_zone_futures(
        self,
        future_to_zone: dict[Future[Any], dict],
        stats: OperationStats,
        all_results: list[DNSOperationResult],
        action: str,
    ) -> tuple[int, int]:
        """回收 zone fan-out 的 future，返回 (completed_zones, cancelled_zones)。

        - future 自身抛异常时记一条 zone 级 error，不吞掉整个 zone；
        - 中断时取消未开始的 future 并为每个未完成 zone 记 cancelled，
          保证 expected == completed + cancelled 可对账。
        - 进度回调：若实例属性 progress_cb 可调用，则以上报
          progress_cb(zone_name, state) 通知外部，state 为
          done/error/cancelled 之一；回调异常会被吞掉，不影响引擎。
        """
        notify = getattr(self, "progress_cb", None)
        if not callable(notify):
            notify = None

        def _report(zone_name: str, state: str) -> None:
            if notify is None:
                return
            try:
                notify(zone_name, state)
            except Exception:
                pass

        pending: set[Future[Any]] = set(future_to_zone)
        completed = 0
        cancelled = 0
        try:
            while pending and not self._should_stop():
                done, pending = wait(
                    pending,
                    timeout=0.5,
                    return_when=FIRST_COMPLETED,
                )
                if not done:
                    continue
                for future in done:
                    zone = future_to_zone[future]
                    zone_name = str(zone.get("name", "unknown"))
                    try:
                        all_results.extend(future.result())
                        completed += 1
                        _report(zone_name, "done")
                    except KeyboardInterrupt:
                        self._stop_event.set()
                        pending.add(future)
                        break
                    except Exception as exc:
                        completed += 1
                        self._safe_print(f"[zone-error] {zone_name}: {exc}")
                        stats.inc_errors()
                        all_results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name="",
                                record_type="ZONE",
                                old_content=None,
                                new_content=None,
                                status="error",
                                message=f"{action} zone 任务异常: {exc}",
                                account=self.account_name,
                            )
                        )
                        _report(zone_name, "error")
        except KeyboardInterrupt:
            self._stop_event.set()
            self._safe_print("\n[INTERRUPT] 收到 Ctrl+C，正在停止当前账号任务...")
        if self._should_stop() and pending:
            cancel_pending_futures(pending)
            for future in pending:
                zone = future_to_zone.get(future, {})
                zone_name = str(zone.get("name", "unknown"))
                if not future.done() or future.cancelled():
                    cancelled += 1
                    stats.inc_cancelled()
                    all_results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name="",
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="cancelled",
                            message=f"{action} 未执行（任务被取消）",
                            account=self.account_name,
                        )
                    )
                    _report(zone_name, "cancelled")
                else:
                    try:
                        all_results.extend(future.result())
                        completed += 1
                        _report(zone_name, "done")
                    except Exception as exc:
                        completed += 1
                        stats.inc_errors()
                        all_results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name="",
                                record_type="ZONE",
                                old_content=None,
                                new_content=None,
                                status="error",
                                message=f"{action} zone 任务异常: {exc}",
                                account=self.account_name,
                            )
                        )
                        _report(zone_name, "error")
        return completed, cancelled

    def _report_zone(self, zone_name: str, state: str) -> None:
        """串行批量循环用的进度上报（与 _drain 内 _report 语义一致）。"""
        notify = getattr(self, "progress_cb", None)
        if not callable(notify):
            return
        try:
            notify(zone_name, state)
        except Exception:
            pass

    def update_dns_record(
        self,
        zone_id: str,
        record_id: str,
        record_name: str,
        new_content: str,
        proxied: bool,
        ttl: int,
        record_type: str,
    ) -> dict:
        """
        更新单条 DNS 记录。

        这里沿用 PUT 全量更新方式，保留原记录的 name/proxied/ttl/type，只替换 content。
        若后续需要保留更多 Cloudflare 新字段（comment/tags/settings），可扩展 payload。
        """
        payload = {
            "type": record_type,
            "name": record_name,
            "content": new_content,
            "proxied": proxied,
            "ttl": ttl,
        }
        return self._request(
            "PUT", f"/zones/{zone_id}/dns_records/{record_id}", json=payload
        )

    def create_dns_record(
        self,
        zone_id: str,
        record_name: str,
        content: str,
        proxied: bool,
        ttl: int,
        record_type: str,
    ) -> dict:
        """
        创建单条 DNS 记录。

        主要用于 IPv4 <-> IPv6 迁移：先创建目标类型记录，再删除旧类型记录，
        尽量降低迁移过程中的解析中断风险。
        """
        payload = {
            "type": record_type,
            "name": record_name,
            "content": content,
            "proxied": proxied,
            "ttl": ttl,
        }
        return self._request("POST", f"/zones/{zone_id}/dns_records", json=payload)

    def delete_dns_record(self, zone_id: str, record_id: str) -> dict:
        """删除单条 DNS 记录。调用前应确保已完成过滤与 dry-run 判断。"""
        return self._request("DELETE", f"/zones/{zone_id}/dns_records/{record_id}")

    def delete_zone(self, zone_id: str) -> dict:
        """删除整个 zone（域名）。此操作不可逆，请谨慎使用。"""
        return self._request("DELETE", f"/zones/{zone_id}")

    def get_account_id(self) -> Optional[str]:
        """解析当前凭证可访问的账号 ID(取第一个),结果缓存。

        部分接口(创建 zone、邮箱转发)需要 account id。若凭证无权访问
        /accounts(例如仅 zone 级权限),返回 None 而不是抛错,由调用方决定降级行为。
        """
        if self._account_id_loaded:
            return self._account_id
        self._account_id_loaded = True
        try:
            data = self._request("GET", "/accounts", params={"page": 1, "per_page": 50})
        except Exception as exc:  # noqa: BLE001 - 无权限时降级为 None
            self._safe_print(f"  [WARN] 获取账号 ID 失败,将不带 account 继续: {exc}")
            self._account_id = None
            return None
        for account in data.get("result", []):
            if not isinstance(account, dict):
                continue
            account_id = account.get("id")
            if account_id:
                self._account_id = account_id
                return account_id
        self._account_id = None
        return None

    def create_zone(
        self, domain: str, account_id: Optional[str] = None, zone_type: str = "full"
    ) -> dict:
        """在当前账号下添加新域名(zone)。

        优先带上 account id(创建 zone 的推荐写法);拿不到 account id 时保持旧行为。
        """
        payload: dict[str, Any] = {"name": domain, "type": zone_type}
        resolved_account = account_id or self.get_account_id()
        if resolved_account:
            payload["account"] = {"id": resolved_account}
        return self._request("POST", "/zones", json=payload)

    def get_zone_by_name(self, domain: str) -> Optional[dict]:
        """按域名查询 zone 详情;不存在返回 None。"""
        target = (get_main_domain_name_from_str(domain) or domain.strip()).lower()
        data = self._request(
            "GET", "/zones", params={"name": target, "page": 1, "per_page": 1}
        )
        for zone in data.get("result", []):
            if zone.get("name", "").lower() == target:
                return zone
        return None

    def get_zone(self, zone_id: str) -> dict:
        """读取单个 zone 详情。"""
        return self._request("GET", f"/zones/{zone_id}")

    def trigger_activation_check(self, zone_id: str) -> dict:
        """触发一次 zone 激活检查（催激活），仅对 pending/moved zone 有意义。

        对应 `PUT /zones/{zone_id}/activation_check`。成功仅表示已进入 Cloudflare
        的优先重查队列，**不等于立即激活**（通常数分钟到数小时，取决于 NS 是否已生效）。
        """
        return self._request("PUT", f"/zones/{zone_id}/activation_check")

    def wait_zone_active(
        self,
        zone_id: str,
        timeout: float = 300.0,
        interval: float = 5.0,
        on_tick: Optional[Callable[[str, float], None]] = None,
    ) -> tuple[bool, str]:
        """轮询 zone 状态直到 active 或超时。

        Returns:
            (是否已激活, 最后一次观察到的状态)
        """
        deadline = time.monotonic() + max(0.0, timeout)
        last_status = ""
        while True:
            self._check_stop()
            try:
                zone = self.get_zone(zone_id)
                last_status = str((zone.get("result") or {}).get("status") or "")
            except Exception as exc:  # noqa: BLE001 - 轮询期间的临时错误继续重试
                last_status = f"error: {exc}"
            if last_status == "active":
                return True, last_status
            remaining = deadline - time.monotonic()
            if on_tick:
                on_tick(last_status, max(0.0, remaining))
            if remaining <= 0:
                return False, last_status
            interruptible_sleep(min(interval, remaining), self._stop_event)

    def add_dns_record(
        self,
        zone_id: str,
        record_name: str,
        content: str,
        record_type: str,
        proxied: bool = False,
        ttl: int = 1,
        priority: Optional[int] = None,
    ) -> dict:
        """添加单条 DNS 记录。"""
        payload: dict[str, Any] = {
            "type": record_type,
            "name": record_name,
            "content": content,
            "proxied": proxied,
            "ttl": ttl,
        }
        if priority is not None:
            payload["priority"] = priority
        return self._request("POST", f"/zones/{zone_id}/dns_records", json=payload)

    def ensure_dns_record(
        self,
        zone_id: str,
        zone_name: str,
        record_name: str,
        record_type: str,
        content: str,
        proxied: bool = False,
        ttl: int = 1,
        priority: Optional[int] = None,
        allow_multi: bool = False,
        _records_cache: Optional[dict] = None,
    ) -> tuple[str, str]:
        """幂等地确保某条 DNS 记录存在，并避免同名劈叉。

        语义：

        - A/AAAA/CNAME 默认视为「同名单值」：同名同类型已有记录时，内容一致则跳过，
          不一致则覆盖（PUT）；并删除同名同类型的多余记录。
        - 指定 allow_multi=True 时，A/AAAA 改为允许多值（同名可指向多个 IP）：
          存在完全相同的记录则跳过，否则追加，不覆盖、不去重。
        - CNAME 与其它类型互斥：新增 CNAME 会清理同名其它记录；新增 A/AAAA 会清理同名 CNAME。
          CNAME 始终为单值（DNS 规则不允许同名多 CNAME）。
        - 其它类型（TXT/MX 等）本就走多值逻辑：仅当存在完全相同的记录时跳过，否则新增。
        - _records_cache：可选的同 zone 记录缓存（调用方每 zone 一个 dict），命中则跳过
          LIST 查询；函数内在增/删后同步维护缓存（改走失效重查）。跨 zone/跨线程不得共用。

        Returns:
            (状态, 说明)；状态取值 added/updated/unchanged/error。
        """
        normalized_type = (record_type or "").upper()
        # allow_multi 仅放宽 A/AAAA；CNAME 因 DNS 规则始终单值。
        if allow_multi and normalized_type in {"A", "AAAA"}:
            single_value = False
        else:
            single_value = normalized_type in {"A", "AAAA", "CNAME"}
        if record_name in ("", "@"):
            fqdn = zone_name.lower()
        elif record_name.endswith(zone_name.lower()):
            fqdn = record_name.lower()
        else:
            fqdn = f"{record_name}.{zone_name}".lower()

        cache = _records_cache

        def _fetch(rtype):
            key = rtype or "ALL"
            if cache is not None and key in cache:
                return cache[key]
            records = self.get_dns_records(zone_id, record_type=rtype)
            if cache is not None:
                cache[key] = records
            return records

        def _cache_forget(record_id):
            """删除成功后把该记录从缓存各表中摘除（精确，剩余条目依然有效）。"""
            if cache is None or not record_id:
                return
            rid = str(record_id)
            for records in cache.values():
                if isinstance(records, list):
                    records[:] = [r for r in records if str(r.get("id", "")) != rid]

        def _cache_invalidate():
            """覆盖成功后使相关表失效，下次重查（改是低频路径，简单且正确）。"""
            if cache is None:
                return
            cache.pop(normalized_type, None)
            cache.pop("ALL", None)

        def _cache_append(record):
            """新增成功后把返回的记录并入缓存（服务端已规范化为 FQDN，可直接用于后继比对）。"""
            if cache is None or not isinstance(record, dict):
                return
            rid = str(record.get("id", ""))
            for key in {normalized_type, "ALL"}:
                records = cache.get(key)
                if isinstance(records, list):
                    cache[key] = [r for r in records if str(r.get("id", "")) != rid]
                    cache[key].append(record)

        try:
            same_type = _fetch(normalized_type)
            conflicts: list[dict] = []
            if normalized_type == "CNAME":
                all_records = _fetch(None)
                conflicts = [
                    r
                    for r in all_records
                    if str(r.get("name", "")).lower() == fqdn
                    and str(r.get("type", "")).upper() != "CNAME"
                ]
            elif normalized_type in {"A", "AAAA"}:
                cname_records = _fetch("CNAME")
                conflicts = [
                    r for r in cname_records if str(r.get("name", "")).lower() == fqdn
                ]
        except Exception as exc:  # noqa: BLE001
            return "error", f"读取现有记录失败: {exc}"

        matches = [
            r
            for r in same_type
            if str(r.get("name", "")).lower() == fqdn
            and str(r.get("type", "")).upper() == normalized_type
        ]

        payload: dict[str, Any] = {
            "type": normalized_type,
            "name": record_name,
            "content": content,
            "proxied": proxied,
            "ttl": ttl,
        }
        if priority is not None:
            payload["priority"] = priority

        def _identical(record: dict) -> bool:
            return (
                str(record.get("content", "")) == str(content)
                and bool(record.get("proxied", False)) == bool(proxied)
                and int(record.get("ttl", 1) or 1) == int(ttl)
                and (
                    priority is None
                    or int(record.get("priority", 0) or 0) == int(priority)
                )
            )

        # 1) 清理冲突记录（CNAME 与其它类型互斥）
        cleaned = 0
        for conflict in conflicts:
            conflict_id = conflict.get("id")
            if not conflict_id:
                continue
            try:
                self.delete_dns_record(zone_id, str(conflict_id))
                _cache_forget(conflict_id)
                cleaned += 1
            except Exception as exc:  # noqa: BLE001
                return "error", f"清理冲突记录失败: {exc}"

        # 2) 多值记录（TXT/MX，或 allow_multi 的 A/AAAA）：存在完全相同则跳过，否则新增
        if not single_value:
            if any(_identical(record) for record in matches):
                return "unchanged", "记录已存在且一致"
            try:
                created = self.add_dns_record(
                    zone_id,
                    record_name,
                    content,
                    normalized_type,
                    proxied=proxied,
                    ttl=ttl,
                    priority=priority,
                )
                _cache_append((created or {}).get("result"))
            except Exception as exc:  # noqa: BLE001
                return "error", f"新增记录失败: {exc}"
            if cleaned:
                return "added", f"已新增记录；清理冲突 {cleaned} 条"
            return "added", "已新增记录"

        # 3) 同名单值类型：覆盖 + 去重
        if matches:
            primary = matches[0]
            identical = _identical(primary)
            if not identical:
                try:
                    self._request(
                        "PUT",
                        f"/zones/{zone_id}/dns_records/{primary.get('id')}",
                        json=payload,
                    )
                    _cache_invalidate()
                except Exception as exc:  # noqa: BLE001
                    return "error", f"更新记录失败: {exc}"
            removed = 0
            for extra in matches[1:]:
                extra_id = extra.get("id")
                if not extra_id:
                    continue
                try:
                    self.delete_dns_record(zone_id, str(extra_id))
                    _cache_forget(extra_id)
                    removed += 1
                except Exception as exc:  # noqa: BLE001
                    return "error", f"删除重复记录失败: {exc}"
            if identical and cleaned == 0 and removed == 0:
                return "unchanged", "记录已存在且一致"
            notes: list[str] = []
            if not identical:
                notes.append("已覆盖为指定内容")
            if removed:
                notes.append(f"删除重复 {removed} 条")
            if cleaned:
                notes.append(f"清理冲突 {cleaned} 条")
            return "updated", "；".join(notes) or "已更新"

        try:
            created = self.add_dns_record(
                zone_id,
                record_name,
                content,
                normalized_type,
                proxied=proxied,
                ttl=ttl,
                priority=priority,
            )
            _cache_append((created or {}).get("result"))
        except Exception as exc:  # noqa: BLE001
            return "error", f"新增记录失败: {exc}"
        if cleaned:
            return "added", f"已新增记录；清理冲突 {cleaned} 条"
        return "added", "已新增记录"

    def update_zone_setting(self, zone_id: str, setting_id: str, value: Any) -> dict:
        """更新单个 zone 设置(如 ssl、speed_brain、always_use_https)。"""
        return self._request(
            "PATCH", f"/zones/{zone_id}/settings/{setting_id}", json={"value": value}
        )

    def list_email_routing_addresses(
        self, account_id: Optional[str] = None
    ) -> list[dict]:
        """列出账号下已配置的邮箱转发目标地址。"""
        aid = account_id or self.get_account_id()
        if not aid:
            raise Exception("无法获取账号 ID,不能管理邮箱转发地址")
        data = self._request(
            "GET",
            f"/accounts/{aid}/email/routing/addresses",
            params={"page": 1, "per_page": 50},
        )
        return data.get("result", [])

    def create_email_routing_address(
        self, email: str, account_id: Optional[str] = None
    ) -> dict:
        """创建邮箱转发目标地址(需要收件人点击验证邮件后才会 verified)。"""
        aid = account_id or self.get_account_id()
        if not aid:
            raise Exception("无法获取账号 ID,不能创建邮箱转发地址")
        return self._request(
            "POST",
            f"/accounts/{aid}/email/routing/addresses",
            json={"email": email},
        )

    def ensure_email_routing_address(
        self, email: str, account_id: Optional[str] = None
    ) -> tuple[bool, str]:
        """确保目标邮箱存在,返回 (是否已验证, 状态)。

        状态: verified / unverified / created_pending_verification。
        """
        target = (email or "").strip().lower()
        if not target:
            return False, "empty"
        for address in self.list_email_routing_addresses(account_id):
            # API 在不同账号/版本下可能返回字符串列表或对象列表，二者均兼容；
            # 字符串元素无法确认验证状态，一律按未验证处理，不启用路由。
            if isinstance(address, str):
                addr_email, addr_verified = address, False
            elif isinstance(address, dict):
                addr_email = str(address.get("email", ""))
                addr_verified = bool(address.get("verified"))
            else:
                continue
            if addr_email.strip().lower() == target:
                return addr_verified, "verified" if addr_verified else "unverified"
        self.create_email_routing_address(target, account_id)
        return False, "created_pending_verification"

    def get_email_routing_settings(self, zone_id: str) -> dict:
        """读取 zone 的邮箱路由设置（是否已启用等）。

        对应 `GET /zones/{zone_id}/email/routing`，返回 settings 对象；
        形状异常时返回空 dict（调用方按“未启用”继续走启用流程）。
        """
        try:
            data = self._request("GET", f"/zones/{zone_id}/email/routing")
        except Exception:
            return {}
        result = (data or {}).get("result", {})
        return result if isinstance(result, dict) else {}

    def get_email_routing_required_records(self, zone_id: str) -> list[dict]:
        """获取启用邮箱路由所需的 DNS 记录(MX/SPF/DKIM)。

        对应 `GET /zones/{zone_id}/email/routing/dns`，返回 DNSRecord 数组
        （`{type, name, content, priority, ttl}`）。注意：`POST` 同路径是
        “启用路由”端点（返回 settings 对象），不可用于取记录。
        """
        data = self._request("GET", f"/zones/{zone_id}/email/routing/dns")
        return data.get("result", [])

    def enable_email_routing(self, zone_id: str) -> dict:
        """启用 zone 的邮箱路由（新版规范端点；旧 `POST .../enable` 已废弃）。

        对应 `POST /zones/{zone_id}/email/routing/dns`，返回 settings 对象。
        同 pending zone 会 403（Active zone required），调用前须确认已激活。
        """
        return self._request("POST", f"/zones/{zone_id}/email/routing/dns")

    def update_email_routing_catch_all(self, zone_id: str, forward_email: str) -> dict:
        """设置 catch-all 规则,把所有收件转发到指定邮箱。"""
        payload = {
            "name": f"catch-all-{zone_id}",
            "enabled": True,
            "matchers": [{"type": "all"}],
            "actions": [{"type": "forward", "value": [forward_email]}],
        }
        return self._request(
            "PUT", f"/zones/{zone_id}/email/routing/rules/catch_all", json=payload
        )

    def apply_zone_settings(
        self, zone_id: str, settings: Mapping[str, Any]
    ) -> list[tuple[str, str, str]]:
        """批量应用 zone 设置,逐项容错。

        Returns:
            [(setting_id, status, message)];status 为 ok/error。
        """
        results: list[tuple[str, str, str]] = []
        for setting_id, value in settings.items():
            try:
                self.update_zone_setting(zone_id, setting_id, value)
                results.append((setting_id, "ok", ""))
            except Exception as exc:  # noqa: BLE001 - 单项失败不影响其它设置
                results.append((setting_id, "error", str(exc)))
        return results

    def configure_email_routing(
        self,
        zone_id: str,
        zone_name: str,
        forward_email: str,
        catch_all: bool = True,
    ) -> tuple[str, str, list[str]]:
        """完整配置邮箱路由:补齐所需 DNS、启用路由、设置 catch-all。

        未验证的目标地址只确保存在并返回 pending_verification；在目标邮箱
        验证完成前不修改 DNS、MX 或路由，避免 catch-all 未生效就切换收信。

        Returns:
            (status, message, records_status)
            status: ok / pending_verification / error
        """
        if not (forward_email or "").strip():
            return "error", "邮箱转发目标为空", []
        verified, addr_status = self.ensure_email_routing_address(forward_email)
        records_status: list[str] = []
        if not verified:
            return (
                "pending_verification",
                f"目标邮箱 {forward_email} 未验证({addr_status});"
                "未修改 DNS、MX 或路由；请先完成邮箱验证后重跑",
                records_status,
            )
        try:
            required = self.get_email_routing_required_records(zone_id)
        except Exception as exc:  # noqa: BLE001
            return "error", f"获取邮箱路由所需记录失败: {exc}", records_status

        # 不同账号/版本下 result 可能是对象数组，也可能包一层 dict；
        # 先归一化，归一化失败则报明错（带实际形状），不再以 AttributeError 裸崩。
        normalized: Optional[list] = None
        if isinstance(required, list):
            normalized = required
        elif isinstance(required, dict):
            for key in ("records", "result", "items", "data"):
                if isinstance(required.get(key), list):
                    normalized = required[key]
                    break
        if normalized is None or any(
            not isinstance(record, dict) for record in normalized
        ):
            preview = str(required)[:200]
            return (
                "error",
                f"邮箱路由所需记录格式异常: {type(required).__name__}:{preview}",
                records_status,
            )
        required = normalized

        for record in required:
            name = str(record.get("name", ""))
            record_type = str(record.get("type", ""))
            content = str(record.get("content", ""))
            priority = record.get("priority")
            status, msg = self.ensure_dns_record(
                zone_id,
                zone_name,
                name,
                record_type,
                content,
                proxied=bool(record.get("proxied", False)),
                ttl=int(record.get("ttl", 1) or 1),
                priority=int(priority) if priority is not None else None,
            )
            detail = f"（{msg}）" if msg else ""
            records_status.append(f"{record_type} {name}: {status}{detail}")

        # 已启用则跳过启用调用（幂等）；settings 查不到时按未启用继续走启用流程。
        if not self.get_email_routing_settings(zone_id).get("enabled"):
            try:
                self.enable_email_routing(zone_id)
            except Exception as exc:  # noqa: BLE001
                return "error", f"启用邮箱路由失败: {exc}", records_status

        if not catch_all:
            return "ok", "邮箱路由已启用(未设置 catch-all)", records_status
        try:
            self.update_email_routing_catch_all(zone_id, forward_email)
        except Exception as exc:  # noqa: BLE001
            return "error", f"设置 catch-all 失败: {exc}", records_status
        return "ok", f"邮箱转发已配置到 {forward_email}", records_status

    def _progress_prefix(
        self,
        zone_name: str,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        action_name: str,
    ) -> str:
        """生成账号内 zone 处理进度文案。"""
        if selected_zone_total == account_zone_total:
            scope_text = f"账号共 {account_zone_total} 个域名"
        else:
            scope_text = f"账号共 {account_zone_total} 个域名，本次待处理 {selected_zone_total} 个"
        return (
            f"\n[账号:{self.account_name}] [{zone_index}/{selected_zone_total}] "
            f"正在处理域名: {zone_name} ({scope_text}, 操作: {action_name})"
        )

    def _process_zone_update(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        new_content: str,
        old_content: Optional[str],
        record_type: str,
        dry_run: bool,
        include_subdomains: bool,
        whitelist_active: bool,
        stats: OperationStats,
    ) -> list[DNSOperationResult]:
        """处理单个 zone 的更新逻辑。"""
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list[DNSOperationResult] = []

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=f"更新 {record_type}",
            )
        )

        try:
            records = self._fetch_records_with_retry(
                zone_id, zone_name, record_type, stats, results, action="更新"
            )
        except KeyboardInterrupt:
            return results
        if records is None:
            return results

        if not records:
            self._safe_print(f"  [zone] {zone_name} 未找到 {record_type} 记录,跳过处理")
            return results

        for index, record in enumerate(records):
            if self._should_stop():
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    record_type,
                    records[index:],
                    action="更新",
                )
                return results

            r_name = record.get("name", "")
            r_content = record.get("content", "")
            r_id = record.get("id", "")
            r_proxied = bool(record.get("proxied", False))
            r_ttl = int(record.get("ttl", 1) or 1)
            r_type = record.get("type", record_type)

            # 白名单模式下，--no-subdomains 表示只处理 zone 根记录，不处理子域名记录。
            if (
                whitelist_active
                and not include_subdomains
                and r_name.lower() != zone_name.lower()
            ):
                continue

            # 如果指定了 old-content/old-ip，则只更新内容归一化后匹配的记录
            # （兼容 IPv6 多种写法与 CNAME 尾点/大小写差异）。
            if old_content and not contents_equal(r_content, old_content):
                stats.inc_skipped()
                continue

            # 新旧内容一致，无需重复更新（幂等：重跑已完成项自动跳过）。
            if contents_equal(r_content, new_content):
                stats.inc_skipped()
                continue

            if dry_run:
                self._safe_print(
                    f"  [DRY-UPDATE] {r_type} {r_name}: {r_content} -> {new_content}"
                )
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=new_content,
                        status="dry_run_update",
                        account=self.account_name,
                    )
                )
                continue

            try:
                self.update_dns_record(
                    zone_id=zone_id,
                    record_id=r_id,
                    record_name=r_name,
                    new_content=new_content,
                    proxied=r_proxied,
                    ttl=r_ttl,
                    record_type=record_type,
                )
                self._safe_print(
                    f"  [OK] {r_type} {r_name}: {r_content} -> {new_content}"
                )
                stats.inc_updated()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=new_content,
                        status="updated",
                        account=self.account_name,
                    )
                )
                interruptible_sleep(0.1, self._stop_event)
            except Exception as exc:
                if is_identical_record_error(exc):
                    # 同名记录已指向目标内容：删除本条旧记录即可完成收敛，
                    # 否则旧内容会残留在 DNS 中继续分流。
                    try:
                        self.delete_dns_record(zone_id, r_id)
                        stats.inc_deleted()
                        self._safe_print(
                            f"  [MERGE] {r_type} {r_name}: 已存在指向 {new_content} "
                            f"的同名记录，删除旧记录 {r_content}"
                        )
                        results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=r_name,
                                record_type=r_type,
                                old_content=r_content,
                                new_content=None,
                                status="merged_duplicate",
                                message="同名记录已指向新内容，旧记录已删除",
                                account=self.account_name,
                                record_id=r_id,
                                action="update",
                            )
                        )
                        interruptible_sleep(0.1, self._stop_event)
                    except Exception as del_exc:  # noqa: BLE001 - 删除失败需单独记账
                        self._safe_print(
                            f"  [ERR] {r_type} {r_name}: 目标内容已存在，"
                            f"但删除旧记录失败: {del_exc}"
                        )
                        stats.inc_errors()
                        results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=r_name,
                                record_type=r_type,
                                old_content=r_content,
                                new_content=new_content,
                                status="error",
                                message=f"目标内容已存在，删除旧记录失败: {del_exc}",
                                account=self.account_name,
                                record_id=r_id,
                                action="update",
                            )
                        )
                    continue
                self._safe_print(f"  [ERR] {r_type} {r_name}: {exc}")
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=new_content,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                        record_id=r_id,
                        action="update",
                    )
                )

        return results

    def _process_zone_full_replace(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        new_content: str,
        record_type: str,
        opposite_record_type: str | None,
        dry_run: bool,
        include_subdomains: bool,
        whitelist_active: bool,
        stats: "OperationStats",
    ) -> list["DNSOperationResult"]:
        """未指定旧内容过滤时的全量替换处理：处理当前类型 + 对立类型记录。

        以 record id 为单位处理，同一主机名下多条同类型记录都会被处理；
        创建去重依靠 existing_targets（同名同内容），删除按 id 逐条执行。
        """
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list["DNSOperationResult"] = []

        action_desc = f"全量替换->{record_type}"
        if opposite_record_type:
            action_desc += f"/{opposite_record_type}"

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=action_desc,
            )
        )

        try:
            target_records = self._fetch_records_with_retry(
                zone_id, zone_name, record_type, stats, results, action="全量替换"
            )
            if target_records is None:
                return results
            opposite_records: list[dict] = []
            if opposite_record_type:
                fetched = self._fetch_records_with_retry(
                    zone_id,
                    zone_name,
                    opposite_record_type,
                    stats,
                    results,
                    action="全量替换",
                )
                if fetched is None:
                    return results
                opposite_records = fetched
        except KeyboardInterrupt:
            return results

        # 已存在的目标（同名 + 归一化内容），用于避免重复创建。
        existing_targets = {
            (
                str(record.get("name", "")).lower(),
                normalize_content_for_compare(record.get("content", "")),
            )
            for record in target_records
        }
        normalized_new = normalize_content_for_compare(new_content)
        handled = 0

        # ========== 1. 处理当前类型记录（同名收敛后逐组更新） ==========
        # Cloudflare 不允许同名同类型同内容重复，因此全量替换的收敛状态只能是
        # 每个主机名一条记录：优先改一条，其余同名旧记录按 id 删除。
        # 这与 --add-record 的「同名只保留一条」语义一致；否则第二条 PUT 会
        # 触发 81058，旧 IP 残留导致流量仍打向旧服务器（半迁移）。
        groups: list[tuple[str, list[dict]]] = []
        group_positions: dict[str, int] = {}
        for record in target_records:
            r_name = str(record.get("name", ""))
            if (
                whitelist_active
                and not include_subdomains
                and r_name.lower() != zone_name.lower()
            ):
                continue
            key = r_name.lower()
            position = group_positions.get(key)
            if position is None:
                group_positions[key] = len(groups)
                groups.append((r_name, [record]))
            else:
                groups[position][1].append(record)

        for position, (r_name, group) in enumerate(groups):
            if self._should_stop():
                remaining = [
                    record for _, records in groups[position:] for record in records
                ]
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    record_type,
                    remaining,
                    action="全量替换",
                )
                return results

            handled += len(group)
            # 已等于目标内容的记录直接沿用，避免先改成别的值再改回来。
            primary = next(
                (
                    record
                    for record in group
                    if contents_equal(record.get("content", ""), new_content)
                ),
                group[0],
            )
            duplicates = [record for record in group if record is not primary]

            r_id = primary.get("id", "")
            r_content = primary.get("content", "")
            r_proxied = bool(primary.get("proxied", False))
            r_ttl = int(primary.get("ttl", 1) or 1)
            r_type = primary.get("type", record_type)
            primary_ready = True

            if contents_equal(r_content, new_content):
                stats.inc_skipped()
            elif dry_run:
                self._safe_print(
                    f"  [DRY-FULL] {r_type} {r_name}: {r_content} -> {new_content}"
                )
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=new_content,
                        status="dry_run_full_update",
                        account=self.account_name,
                    )
                )
            else:
                try:
                    self.update_dns_record(
                        zone_id=zone_id,
                        record_id=r_id,
                        record_name=r_name,
                        new_content=new_content,
                        proxied=r_proxied,
                        ttl=r_ttl,
                        record_type=record_type,
                    )
                    existing_targets.add((r_name.lower(), normalized_new))
                    self._safe_print(
                        f"  [OK-FULL] {r_type} {r_name}: {r_content} -> {new_content}"
                    )
                    stats.inc_updated()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=r_type,
                            old_content=r_content,
                            new_content=new_content,
                            status="updated_full",
                            account=self.account_name,
                            record_id=r_id,
                        )
                    )
                    interruptible_sleep(0.08, self._stop_event)
                except Exception as exc:
                    if is_identical_record_error(exc):
                        # 目标内容已由同名记录达成：更新不需要再做，继续清理多余记录。
                        existing_targets.add((r_name.lower(), normalized_new))
                        stats.inc_skipped()
                        self._safe_print(
                            f"  [SKIP-FULL] {r_type} {r_name}: {new_content} 已存在相同记录"
                        )
                        results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=r_name,
                                record_type=r_type,
                                old_content=r_content,
                                new_content=new_content,
                                status="skipped",
                                message="目标内容已存在相同记录",
                                account=self.account_name,
                                record_id=r_id,
                            )
                        )
                    else:
                        primary_ready = False
                        keep_note = (
                            f"；同名其余 {len(duplicates)} 条记录未删除（保留现场）"
                            if duplicates
                            else ""
                        )
                        self._safe_print(
                            f"  [ERR-FULL] {r_type} {r_name}: {exc}{keep_note}"
                        )
                        stats.inc_errors()
                        results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=r_name,
                                record_type=r_type,
                                old_content=r_content,
                                new_content=new_content,
                                status="error",
                                message=f"{exc}{keep_note}",
                                account=self.account_name,
                                record_id=r_id,
                                action="full_replace",
                            )
                        )

            if not primary_ready:
                # 主记录未达成目标内容时不动其余同名记录，避免删除后无记录指向新 IP。
                continue

            for duplicate in duplicates:
                d_id = duplicate.get("id", "")
                d_content = duplicate.get("content", "")
                d_type = duplicate.get("type", record_type)
                if dry_run:
                    self._safe_print(
                        f"  [DRY-DEDUPE] {d_type} {r_name}: 将删除同名多余记录 {d_content}"
                    )
                    stats.inc_dry_run()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=d_type,
                            old_content=d_content,
                            new_content=None,
                            status="dry_run_full_dedupe",
                            account=self.account_name,
                            record_id=d_id,
                        )
                    )
                    continue
                try:
                    self.delete_dns_record(zone_id, d_id)
                    stats.inc_deleted()
                    self._safe_print(
                        f"  [DEL-DEDUPE] {d_type} {r_name}: {d_content}（同名收敛为单值）"
                    )
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=d_type,
                            old_content=d_content,
                            new_content=None,
                            status="deleted_duplicate_full",
                            account=self.account_name,
                            record_id=d_id,
                        )
                    )
                    interruptible_sleep(0.08, self._stop_event)
                except Exception as exc:  # noqa: BLE001 - 逐条删除需继续处理其余记录
                    self._safe_print(f"  [ERR-FULL-DEDUPE] {d_type} {r_name}: {exc}")
                    stats.inc_errors()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=d_type,
                            old_content=d_content,
                            new_content=None,
                            status="error",
                            message=f"删除同名多余记录失败: {exc}",
                            account=self.account_name,
                            record_id=d_id,
                            action="full_replace",
                        )
                    )

        # ========== 2. 处理对立类型记录（跨类型迁移，逐 id 删除） ==========
        if opposite_record_type and opposite_records:
            self._safe_print(
                f"  [INFO] 检测到 {len(opposite_records)} 条 {opposite_record_type} 记录，执行跨类型迁移..."
            )

            for index, record in enumerate(opposite_records):
                if self._should_stop():
                    self._mark_remaining_cancelled(
                        results,
                        stats,
                        zone_name,
                        opposite_record_type,
                        opposite_records[index:],
                        action="全量替换迁移",
                    )
                    return results

                r_name = record.get("name", "")
                r_content = record.get("content", "")
                r_id = record.get("id", "")
                r_proxied = bool(record.get("proxied", False))
                r_ttl = int(record.get("ttl", 1) or 1)

                if (
                    whitelist_active
                    and not include_subdomains
                    and r_name.lower() != zone_name.lower()
                ):
                    continue

                handled += 1
                target_exists = (r_name.lower(), normalized_new) in existing_targets

                if dry_run:
                    self._safe_print(
                        f"  [DRY-FULL-MIGRATE] {opposite_record_type} {r_name}: {r_content} -> "
                        f"{record_type} {new_content} ({'已存在' if target_exists else '创建+删除旧记录'})"
                    )
                    stats.inc_dry_run()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=f"{opposite_record_type}->{record_type}",
                            old_content=r_content,
                            new_content=new_content,
                            status="dry_run_full_migrate",
                            account=self.account_name,
                        )
                    )
                    continue

                if not target_exists:
                    try:
                        self.create_dns_record(
                            zone_id=zone_id,
                            record_name=r_name,
                            content=new_content,
                            proxied=r_proxied,
                            ttl=r_ttl,
                            record_type=record_type,
                        )
                        existing_targets.add((r_name.lower(), normalized_new))
                        stats.inc_created()
                        self._safe_print(
                            f"  [CREATE-FULL] {record_type} {r_name}: {new_content}"
                        )
                        interruptible_sleep(0.08, self._stop_event)
                    except Exception as exc:
                        if is_identical_record_error(exc):
                            # 并发或缓存未覆盖到：目标记录其实已存在，跳过创建继续删旧。
                            existing_targets.add((r_name.lower(), normalized_new))
                            stats.inc_skipped()
                            self._safe_print(
                                f"  [SKIP-CREATE] {record_type} {r_name}: "
                                f"{new_content} 已存在"
                            )
                        else:
                            self._safe_print(
                                f"  [ERR-FULL-CREATE] {record_type} {r_name}: {exc}"
                            )
                            stats.inc_errors()
                            results.append(
                                DNSOperationResult(
                                    zone=zone_name,
                                    name=r_name,
                                    record_type=record_type,
                                    old_content=r_content,
                                    new_content=new_content,
                                    status="error",
                                    message=str(exc),
                                    account=self.account_name,
                                    record_id=r_id,
                                    action="full_replace",
                                )
                            )
                            continue

                # 删除旧记录（逐 id；失败记半迁移状态，便于重跑清理）。
                try:
                    self.delete_dns_record(zone_id, r_id)
                    stats.inc_deleted()
                    self._safe_print(
                        f"  [DEL-OLD-FULL] {opposite_record_type} {r_name}: {r_content}"
                    )
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=opposite_record_type,
                            old_content=r_content,
                            new_content=None,
                            status="deleted_old_full_migrate",
                            account=self.account_name,
                        )
                    )
                    interruptible_sleep(0.08, self._stop_event)
                except Exception as exc:
                    self._safe_print(
                        f"  [ERR-FULL-DEL] 删除旧 {opposite_record_type} {r_name}: {exc}"
                    )
                    stats.inc_errors()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=opposite_record_type,
                            old_content=r_content,
                            new_content=None,
                            status="error_delete_old_after_migrate",
                            message=str(exc),
                            account=self.account_name,
                            record_id=r_id,
                            action="full_replace",
                        )
                    )

        if handled == 0:
            self._safe_print(f"  [zone] {zone_name} 未找到任何 A/AAAA 记录需要处理")

        return results

    def _process_zone_migrate_ip_family(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        old_content: str,
        new_content: str,
        old_record_type: str,
        new_record_type: str,
        dry_run: bool,
        include_subdomains: bool,
        whitelist_active: bool,
        stats: OperationStats,
    ) -> list[DNSOperationResult]:
        """处理单个 zone 的 IPv4 <-> IPv6 跨类型迁移。"""
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list[DNSOperationResult] = []

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=f"迁移 {old_record_type}->{new_record_type}",
            )
        )

        try:
            old_records = self._fetch_records_with_retry(
                zone_id, zone_name, old_record_type, stats, results, action="迁移"
            )
            if old_records is None:
                return results
            target_records = self._fetch_records_with_retry(
                zone_id, zone_name, new_record_type, stats, results, action="迁移"
            )
            if target_records is None:
                return results
        except KeyboardInterrupt:
            return results

        existing_targets = {
            (
                str(record.get("name", "")).lower(),
                normalize_content_for_compare(record.get("content", "")),
            )
            for record in target_records
        }
        normalized_new = normalize_content_for_compare(new_content)
        matched = 0

        for index, record in enumerate(old_records):
            if self._should_stop():
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    old_record_type,
                    old_records[index:],
                    action="迁移",
                )
                return results

            r_name = record.get("name", "")
            r_content = record.get("content", "")
            r_id = record.get("id", "")
            r_proxied = bool(record.get("proxied", False))
            r_ttl = int(record.get("ttl", 1) or 1)

            if (
                whitelist_active
                and not include_subdomains
                and r_name.lower() != zone_name.lower()
            ):
                continue

            if not contents_equal(r_content, old_content):
                stats.inc_skipped()
                continue

            matched += 1
            target_exists = (r_name.lower(), normalized_new) in existing_targets
            create_text = "目标记录已存在" if target_exists else "创建目标记录"

            if dry_run:
                self._safe_print(
                    f"  [DRY-MIGRATE] {old_record_type} {r_name}: {old_content} -> "
                    f"{new_record_type} {new_content} ({create_text}; 删除旧记录)"
                )
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=f"{old_record_type}->{new_record_type}",
                        old_content=old_content,
                        new_content=new_content,
                        status="dry_run_migrate",
                        account=self.account_name,
                    )
                )
                continue

            if not target_exists:
                try:
                    self.create_dns_record(
                        zone_id=zone_id,
                        record_name=r_name,
                        content=new_content,
                        proxied=r_proxied,
                        ttl=r_ttl,
                        record_type=new_record_type,
                    )
                    existing_targets.add((r_name.lower(), normalized_new))
                    stats.inc_created()
                    self._safe_print(
                        f"  [CREATE] {new_record_type} {r_name}: {new_content}"
                    )
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=r_name,
                            record_type=new_record_type,
                            old_content="",
                            new_content=new_content,
                            status="created",
                            account=self.account_name,
                        )
                    )
                    interruptible_sleep(0.1, self._stop_event)
                except Exception as exc:
                    if is_identical_record_error(exc):
                        # 目标记录已由并发或先前操作创建，跳过创建继续删旧。
                        existing_targets.add((r_name.lower(), normalized_new))
                        stats.inc_skipped()
                        self._safe_print(
                            f"  [SKIP-CREATE] {new_record_type} {r_name}: "
                            f"{new_content} 已存在"
                        )
                    else:
                        self._safe_print(
                            f"  [ERR] 创建 {new_record_type} {r_name}: {exc}; 已保留旧记录"
                        )
                        stats.inc_errors()
                        results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=r_name,
                                record_type=new_record_type,
                                old_content=old_content,
                                new_content=new_content,
                                status="error",
                                message=str(exc),
                                account=self.account_name,
                                record_id=r_id,
                                action="migrate",
                            )
                        )
                        continue
            else:
                stats.inc_skipped()
                self._safe_print(
                    f"  [SKIP-CREATE] {new_record_type} {r_name}: {new_content} 已存在"
                )

            try:
                self.delete_dns_record(zone_id, r_id)
                stats.inc_deleted()
                self._safe_print(
                    f"  [DEL-OLD] {old_record_type} {r_name}: {old_content}"
                )
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=old_record_type,
                        old_content=old_content,
                        new_content=None,
                        status="deleted_old_after_migrate",
                        account=self.account_name,
                    )
                )
                interruptible_sleep(0.1, self._stop_event)
            except Exception as exc:
                self._safe_print(
                    f"  [ERR] 删除旧记录失败 {old_record_type} {r_name}: {exc}"
                )
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=old_record_type,
                        old_content=old_content,
                        new_content=None,
                        status="error_delete_old_after_migrate",
                        message=str(exc),
                        account=self.account_name,
                        record_id=r_id,
                        action="migrate",
                    )
                )

        if matched == 0:
            self._safe_print(f"  [zone] 未找到 {old_record_type} {old_content} 记录")

        return results

    def _process_zone_delete_ip(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        delete_ip: str,
        record_type: str,
        dry_run: bool,
        include_subdomains: bool,
        whitelist_active: bool,
        stats: OperationStats,
    ) -> list[DNSOperationResult]:
        """处理单个 zone 中所有指向指定 IP 的 A/AAAA 记录删除。"""
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list[DNSOperationResult] = []

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=f"删除指向 IP 的记录(type={record_type})",
            )
        )

        try:
            records = self._fetch_records_with_retry(
                zone_id, zone_name, record_type, stats, results, action="删除指定 IP"
            )
        except KeyboardInterrupt:
            return results
        if records is None:
            return results

        matched = 0
        for index, record in enumerate(records):
            if self._should_stop():
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    record_type,
                    records[index:],
                    action="删除指定 IP",
                )
                return results

            r_name = record.get("name", "")
            r_content = record.get("content", "")
            r_id = record.get("id", "")
            r_type = record.get("type", record_type)

            if (
                whitelist_active
                and not include_subdomains
                and r_name.lower() != zone_name.lower()
            ):
                continue

            if not contents_equal(r_content, delete_ip):
                stats.inc_skipped()
                continue

            matched += 1
            if dry_run:
                self._safe_print(f"  [DRY-DELETE-IP] {r_type} {r_name}: {r_content}")
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="dry_run_delete_ip",
                        account=self.account_name,
                    )
                )
                continue

            try:
                self.delete_dns_record(zone_id, r_id)
                self._safe_print(f"  [DEL-IP] {r_type} {r_name}: {r_content}")
                stats.inc_deleted()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="deleted_ip",
                        account=self.account_name,
                    )
                )
                interruptible_sleep(0.1, self._stop_event)
            except Exception as exc:
                self._safe_print(f"  [ERR] 删除失败 {r_type} {r_name}: {exc}")
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                    )
                )

        if matched == 0:
            self._safe_print(f"  [zone] 未找到指向 {delete_ip} 的 {record_type} 记录")

        return results

    def _process_zone_delete_wildcard(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        record_type: str,
        old_content: Optional[str],
        dry_run: bool,
        stats: OperationStats,
    ) -> list[DNSOperationResult]:
        """处理单个 zone 的“删除以 * 开头的 DNS 记录”逻辑。"""
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list[DNSOperationResult] = []

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=f"删除通配符记录(type={record_type})",
            )
        )

        try:
            records = self._fetch_records_with_retry(
                zone_id,
                zone_name,
                None if record_type == "ALL" else record_type,
                stats,
                results,
                action="删除通配符",
            )
        except KeyboardInterrupt:
            return results
        if records is None:
            return results

        matched = 0
        for index, record in enumerate(records):
            if self._should_stop():
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    record_type,
                    records[index:],
                    action="删除通配符",
                )
                return results

            r_name = record.get("name", "")
            if not is_wildcard_record_name(r_name):
                continue

            r_content = record.get("content", "")
            r_id = record.get("id", "")
            r_type = record.get("type", "")
            matched += 1

            # 删除模式下复用旧内容过滤，便于只删除指向旧地址的通配符记录。
            if old_content and not contents_equal(r_content, old_content):
                stats.inc_skipped()
                continue

            if dry_run:
                self._safe_print(f"  [DRY-DELETE] {r_type} {r_name}: {r_content}")
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="dry_run_delete",
                        account=self.account_name,
                    )
                )
                continue

            try:
                self.delete_dns_record(zone_id, r_id)
                self._safe_print(f"  [DEL] {r_type} {r_name}: {r_content}")
                stats.inc_deleted()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="deleted",
                        account=self.account_name,
                    )
                )
                interruptible_sleep(0.1, self._stop_event)
            except Exception as exc:
                self._safe_print(f"  [ERR] 删除失败 {r_type} {r_name}: {exc}")
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=None,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                    )
                )

        if matched == 0:
            self._safe_print("  [zone] 未发现以 * 开头的记录")

        return results

    def _filter_zones(
        self,
        all_zones: list[dict],
        whitelist: Optional[list[str]] = None,
        explicit_domains: Optional[list[str]] = None,
    ) -> tuple[list[dict], Optional[set[str]]]:
        """
        按白名单或显式域名过滤 zone。

        支持两种模式：
        - whitelist：文件白名单模式
        - explicit_domains：命令行直接指定的域名（--domain）

        同时提供两者时取交集。
        """
        if not whitelist and not explicit_domains:
            return all_zones, None

        whitelist_set = set()
        if whitelist:
            whitelist_set = {d.lower().strip() for d in whitelist if d and d.strip()}

        explicit_set = set()
        if explicit_domains:
            explicit_set = {
                d.lower().strip() for d in explicit_domains if d and d.strip()
            }

        # 同时指定时取交集，否则使用任一集合
        if whitelist_set and explicit_set:
            target_set = whitelist_set & explicit_set
            mode_desc = "白名单+指定域名交集"
        elif whitelist_set:
            target_set = whitelist_set
            mode_desc = "白名单"
        else:
            target_set = explicit_set
            mode_desc = "命令行指定域名"

        if not target_set:
            self._safe_print(f"[{mode_desc}] 没有匹配的域名")
            return [], None

        zones = [z for z in all_zones if z.get("name", "").lower() in target_set]
        self._safe_print(
            f"[{mode_desc}] 目标域名数: {len(target_set)}, "
            f"匹配到账号内域名: {len(zones)}"
        )
        return zones, target_set if target_set else None

    def _apply_resume_filter(
        self, zones: list[dict], resume_zones: Optional[set[str]]
    ) -> list[dict]:
        """按重跑清单过滤 zone（zone 级重跑）。

        已完成的记录天然幂等（内容一致自动跳过），因此重跑整个失败 zone
        即可补齐失败/取消项，无需记录级精确定位。

        resume_zones 为 None 表示无重跑文件（不过滤）；空集合表示本账号
        在清单中无待重跑域名（全部跳过）。
        """
        if resume_zones is None:
            return zones
        kept = [
            zone for zone in zones if str(zone.get("name", "")).lower() in resume_zones
        ]
        self._safe_print(
            f"[resume] 失败清单涉及 {len(resume_zones)} 个域名，"
            f"本账号匹配 {len(kept)} 个"
        )
        return kept

    def batch_update(
        self,
        new_content: str,
        old_content: Optional[str] = None,
        whitelist: Optional[list[str]] = None,
        record_type: str = "auto",
        dry_run: bool = False,
        include_subdomains: bool = True,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """当前账号下批量更新 DNS 记录。"""
        self._check_stop()
        final_record_type = resolve_update_record_type(
            record_type, new_content, old_content
        )
        new_version = get_ip_version(new_content)
        old_version = get_ip_version(old_content) if old_content else None
        migrate_ip_family = bool(
            old_content
            and old_version in {4, 6}
            and new_version in {4, 6}
            and old_version != new_version
        )
        old_record_type = None
        if migrate_ip_family and old_content and old_version is not None:
            old_record_type = record_type_for_ip_version(old_version)

        # full_replace 模式：未指定旧内容过滤时，自动处理域名下所有 A/AAAA 记录
        # 包括同类型更新 和 跨类型迁移（自动检测并迁移旧记录）
        full_replace = old_content is None
        opposite_record_type = None
        if full_replace and new_version in {4, 6}:
            opposite_version = 6 if new_version == 4 else 4
            opposite_record_type = record_type_for_ip_version(opposite_version)

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 批量更新 | 账号: {self.account_name}")
        self._safe_print(
            f"new_content={new_content}, old_content={old_content}, "
            f"type={final_record_type}, migrate_ip_family={migrate_ip_family}, "
            f"full_replace={full_replace}, workers={self.max_workers}, dry_run={dry_run}"
        )
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        # 合并实例级 explicit_domains 和方法参数
        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, whitelist_set = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)

        executor = ThreadPoolExecutor(max_workers=self.max_workers)
        future_to_zone: dict[Future[Any], dict] = {}
        try:
            future_to_zone: dict[Future[Any], dict] = {}
            for zone_index, zone in enumerate(zones, start=1):
                if migrate_ip_family:
                    if old_record_type is None or old_content is None:
                        raise ValueError("跨 IP 类型迁移必须提供合法的旧地址")
                    future = executor.submit(
                        self._process_zone_migrate_ip_family,
                        zone,
                        zone_index,
                        selected_zone_total,
                        account_zone_total,
                        old_content,
                        new_content,
                        old_record_type,
                        final_record_type,
                        dry_run,
                        include_subdomains,
                        whitelist_active=whitelist_set is not None,
                        stats=stats,
                    )
                elif full_replace:
                    future = executor.submit(
                        self._process_zone_full_replace,
                        zone,
                        zone_index,
                        selected_zone_total,
                        account_zone_total,
                        new_content,
                        final_record_type,
                        opposite_record_type,
                        dry_run,
                        include_subdomains,
                        whitelist_active=whitelist_set is not None,
                        stats=stats,
                    )
                else:
                    future = executor.submit(
                        self._process_zone_update,
                        zone,
                        zone_index,
                        selected_zone_total,
                        account_zone_total,
                        new_content,
                        old_content,
                        final_record_type,
                        dry_run,
                        include_subdomains,
                        whitelist_active=whitelist_set is not None,
                        stats=stats,
                    )
                future_to_zone[future] = zone

            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="批量更新"
            )
        except KeyboardInterrupt:
            self._stop_event.set()
            self._safe_print("\n[INTERRUPT] 收到 Ctrl+C，正在停止当前账号任务...")
            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="批量更新"
            )
        finally:
            # 正常路径排空等待，保证不丢任务；中断路径才立即取消。
            executor.shutdown(
                wait=not self._should_stop(), cancel_futures=bool(self._should_stop())
            )

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed,
            cancelled_zones=cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result

    def batch_delete_wildcard(
        self,
        whitelist: Optional[list[str]] = None,
        record_type: str = "auto",
        old_content: Optional[str] = None,
        dry_run: bool = False,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """当前账号下批量删除所有名称以 * 开头的 DNS 记录。"""
        self._check_stop()
        final_record_type = resolve_delete_record_type(record_type)

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 通配符记录删除 | 账号: {self.account_name}")
        self._safe_print(
            f"record_type={final_record_type}, old_content_filter={old_content}, "
            f"workers={self.max_workers}, dry_run={dry_run}"
        )
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, _ = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)

        executor = ThreadPoolExecutor(max_workers=self.max_workers)
        future_to_zone: dict[Future[Any], dict] = {}
        try:
            future_to_zone = {
                executor.submit(
                    self._process_zone_delete_wildcard,
                    zone,
                    zone_index,
                    selected_zone_total,
                    account_zone_total,
                    final_record_type,
                    old_content,
                    dry_run,
                    stats,
                ): zone
                for zone_index, zone in enumerate(zones, start=1)
            }

            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="删除通配符"
            )
        except KeyboardInterrupt:
            self._stop_event.set()
            self._safe_print("\n[INTERRUPT] 收到 Ctrl+C，正在停止当前账号任务...")
            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="删除通配符"
            )
        finally:
            executor.shutdown(
                wait=not self._should_stop(), cancel_futures=bool(self._should_stop())
            )

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed,
            cancelled_zones=cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result

    def batch_add_domain_and_records(
        self,
        add_domain: Optional[str] = None,
        add_records: Optional[list[str]] = None,
        proxied: bool = True,  # 默认启用代理
        ttl: int = 1,
        dry_run: bool = False,
        existing_zone_id: Optional[str] = None,
        existing_zone_name: Optional[str] = None,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
        allow_multi_value: bool = False,
    ) -> BatchRunResult:
        """添加域名（可选）并批量添加 DNS 记录。"""
        self._check_stop()

        # 如果用户通过 -z 指定了域名但没有 --add-domain，则视为向已有域名添加记录
        target_zone_name = existing_zone_name or (
            explicit_domains[0] if explicit_domains else None
        )

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 添加域名/记录 | 账号: {self.account_name}")
        self._safe_print(
            f"add_domain={add_domain}, target_zone={target_zone_name}, records={len(add_records) if add_records else 0}, "
            f"proxied={proxied}, ttl={ttl}, dry_run={dry_run}"
        )
        self._safe_print("=" * 70)

        stats = OperationStats()
        results: list[DNSOperationResult] = []

        if resume_zones is not None and target_zone_name:
            if target_zone_name.strip().lower() not in resume_zones:
                self._safe_print(
                    f"[resume] 目标域名 {target_zone_name} 不在失败清单中，跳过"
                )
                return BatchRunResult(results=[], stats=OperationStats())

        # 1. 处理 zone（优先使用已有 zone，其次添加新域名）
        zone_id = existing_zone_id
        zone_name = target_zone_name

        if add_domain and not zone_id:
            # 只有在没有已有 zone 时才添加新域名
            domain = add_domain.strip().lower()
            if dry_run:
                self._safe_print(f"  [DRY-ADD-DOMAIN] 将添加域名: {domain}")
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=domain,
                        name=domain,
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="dry_run_add_domain",
                        account=self.account_name,
                    )
                )
            else:
                try:
                    resp = self.create_zone(domain)
                    zone_id = resp.get("result", {}).get("id")
                    zone_name = resp.get("result", {}).get("name", domain)
                    self._safe_print(
                        f"  [OK] 已添加域名: {zone_name} (zone_id={zone_id})"
                    )
                    stats.inc_created()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=zone_name,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="added_domain",
                            account=self.account_name,
                        )
                    )
                except Exception as exc:
                    self._safe_print(f"  [ERR] 添加域名失败 {domain}: {exc}")
                    stats.inc_errors()
                    results.append(
                        DNSOperationResult(
                            zone=domain,
                            name=domain,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="error",
                            message=str(exc),
                            account=self.account_name,
                        )
                    )
                    return BatchRunResult(results=results, stats=stats)

        # 如果用户指定了 -z 但没有 --add-domain，尝试获取 zone_id
        if not zone_id and zone_name:
            try:
                all_zones = self.get_all_zones()
                for z in all_zones:
                    if z.get("name", "").lower() == zone_name.lower():
                        zone_id = z["id"]
                        zone_name = z["name"]
                        self._safe_print(
                            f"  [INFO] 使用已有域名: {zone_name} (zone_id={zone_id})"
                        )
                        break
                if not zone_id:
                    self._safe_print(f"  [ERR] 未在账号中找到域名: {zone_name}")
                    stats.inc_errors()
                    results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name="",
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="error",
                            message="账号中未找到该域名",
                            account=self.account_name,
                        )
                    )
                    return BatchRunResult(results=results, stats=stats)
            except Exception as exc:
                self._safe_print(f"  [ERR] 获取域名列表失败: {exc}")
                stats.inc_errors()
                return BatchRunResult(results=results, stats=stats)

        # 2. 添加 DNS 记录
        if add_records:
            if zone_id and not zone_name:
                try:
                    zone_data = self.get_zone(zone_id)
                    zone_name = (zone_data.get("result") or {}).get("name") or zone_name
                except Exception:  # noqa: BLE001 - 仅用于补全 zone 名,失败不阻塞
                    pass
            if not zone_id:
                self._safe_print(
                    "  [ERR] 没有可用的 zone_id，请使用 --add-domain 添加域名，或使用 -z 指定已有域名"
                )
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name or "unknown",
                        name="",
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="error",
                        message="没有可用的 zone_id",
                        account=self.account_name,
                    )
                )

            if zone_id:
                for record_index, rec_str in enumerate(add_records):
                    if self._should_stop():
                        for pending_spec in add_records[record_index:]:
                            stats.inc_cancelled()
                            results.append(
                                DNSOperationResult(
                                    zone=zone_name or "unknown",
                                    name=pending_spec,
                                    record_type="RECORD",
                                    old_content=None,
                                    new_content=None,
                                    status="cancelled",
                                    message="添加任务被中断",
                                    account=self.account_name,
                                )
                            )
                        break
                    try:
                        rec_name, rec_type, rec_content = parse_add_record_spec(rec_str)

                        # auto 自动判断记录类型（最常用场景）
                        if rec_type in ("AUTO", "auto", ""):
                            rec_type = infer_record_type_from_content(rec_content)
                            self._safe_print(
                                f"  [AUTO] 自动判断记录类型: {rec_content} -> {rec_type}"
                            )

                        if dry_run:
                            self._safe_print(
                                f"  [DRY-ADD-RECORD] {rec_type} {rec_name} -> {rec_content}"
                            )
                            stats.inc_dry_run()
                            results.append(
                                DNSOperationResult(
                                    zone=zone_name or "unknown",
                                    name=rec_name,
                                    record_type=rec_type,
                                    old_content=None,
                                    new_content=rec_content,
                                    status="dry_run_add_record",
                                    account=self.account_name,
                                )
                            )
                            continue

                        status, message = self.ensure_dns_record(
                            zone_id=zone_id,
                            zone_name=zone_name or "",
                            record_name=rec_name,
                            record_type=rec_type,
                            content=rec_content,
                            proxied=proxied,
                            ttl=ttl,
                            allow_multi=allow_multi_value,
                        )
                        if status == "error":
                            self._safe_print(
                                f"  [ERR-ADD] {rec_type} {rec_name} -> {rec_content}: {message}"
                            )
                            stats.inc_errors()
                            results.append(
                                DNSOperationResult(
                                    zone=zone_name or "unknown",
                                    name=rec_name,
                                    record_type=rec_type,
                                    old_content=None,
                                    new_content=rec_content,
                                    status="error",
                                    message=message,
                                    account=self.account_name,
                                )
                            )
                            continue
                        if status == "unchanged":
                            self._safe_print(
                                f"  [SKIP-ADD] {rec_type} {rec_name} -> {rec_content}（已存在且一致）"
                            )
                            stats.inc_skipped()
                            result_status = "skipped"
                        elif status == "updated":
                            self._safe_print(
                                f"  [OK-UPDATE] {rec_type} {rec_name} -> {rec_content}（已覆盖旧记录）"
                            )
                            stats.inc_updated()
                            result_status = "updated_record"
                        else:
                            self._safe_print(
                                f"  [OK-ADD] {rec_type} {rec_name} -> {rec_content}"
                            )
                            stats.inc_created()
                            result_status = "added_record"
                        results.append(
                            DNSOperationResult(
                                zone=zone_name or "unknown",
                                name=rec_name,
                                record_type=rec_type,
                                old_content=None,
                                new_content=rec_content,
                                status=result_status,
                                message=message,
                                account=self.account_name,
                            )
                        )
                        interruptible_sleep(0.08, self._stop_event)

                    except Exception as exc:
                        self._safe_print(f"  [ERR-ADD] 添加记录失败 {rec_str}: {exc}")
                        stats.inc_errors()
                        results.append(
                            DNSOperationResult(
                                zone=zone_name or "unknown",
                                name=rec_str,
                                record_type="RECORD",
                                old_content=None,
                                new_content=None,
                                status="error",
                                message=str(exc),
                                account=self.account_name,
                            )
                        )

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        self._safe_print("=" * 70)
        return BatchRunResult(results=results, stats=stats)

    def batch_delete_zone(
        self,
        whitelist: Optional[list[str]] = None,
        dry_run: bool = False,
        delete_zone_completely: bool = False,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """清空域名所有 DNS 记录（dns 模式），或彻底删除域名（full 模式）。

        参数：
            delete_zone_completely: True 表示彻底删除域名（full），False 仅清空 DNS 记录（dns）
        """
        self._check_stop()

        mode = "full（删除域名）" if delete_zone_completely else "dns（仅清空解析）"
        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 域名删除 | 账号: {self.account_name}")
        self._safe_print(f"mode={mode}, workers={self.max_workers}, dry_run={dry_run}")
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        zones, target_set = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=explicit_domains
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)
        completed_zones = 0

        for zone_index, zone in enumerate(zones, start=1):
            if self._should_stop():
                for pending_zone in zones[zone_index - 1 :]:
                    pending_name = str(pending_zone.get("name", "unknown"))
                    stats.inc_cancelled()
                    all_results.append(
                        DNSOperationResult(
                            zone=pending_name,
                            name="",
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="cancelled",
                            message="删除域名任务被中断",
                            account=self.account_name,
                        )
                    )
                    self._report_zone(pending_name, "cancelled")
                break

            zone_name = zone["name"]
            zone_id = zone["id"]

            self._safe_print(
                self._progress_prefix(
                    zone_name,
                    zone_index,
                    selected_zone_total,
                    account_zone_total,
                    action_name="删除域名"
                    if delete_zone_completely
                    else "清空 DNS 记录",
                )
            )

            try:
                # 1. 获取该 zone 下的所有 DNS 记录
                records = self._fetch_records_with_retry(
                    zone_id, zone_name, "ALL", stats, all_results, action="删除域名"
                )
                if records is None:
                    continue
                record_count = len(records)
                self._safe_print(f"  [zone] 发现 {record_count} 条 DNS 记录")

                if dry_run:
                    self._safe_print(
                        f"  [DRY-DELETE-ZONE] 将删除 {record_count} 条记录"
                    )
                    if delete_zone_completely:
                        self._safe_print(
                            f"  [DRY-DELETE-ZONE] 将彻底删除域名 {zone_name}"
                        )
                    stats.inc_dry_run()
                    all_results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=zone_name,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="dry_run_delete_zone"
                            if delete_zone_completely
                            else "dry_run_clear_dns",
                            account=self.account_name,
                        )
                    )
                    self._report_zone(zone_name, "done")
                    completed_zones += 1
                    continue

                # 2. 删除所有 DNS 记录
                deleted_count = 0
                for record in records:
                    if self._should_stop():
                        break
                    try:
                        self.delete_dns_record(zone_id, record["id"])
                        deleted_count += 1
                        interruptible_sleep(0.05, self._stop_event)
                    except Exception as exc:
                        self._safe_print(
                            f"  [ERR] 删除记录失败 {record.get('name')}: {exc}"
                        )
                        stats.inc_errors()
                        all_results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=str(record.get("name", "")),
                                record_type=str(record.get("type", "")),
                                old_content=str(record.get("content", "")),
                                new_content=None,
                                status="error",
                                message=str(exc),
                                account=self.account_name,
                            )
                        )

                stats.inc_deleted(deleted_count)
                self._safe_print(
                    f"  [OK] 已删除 {deleted_count}/{record_count} 条 DNS 记录"
                )

                # 3. 如果是 full 模式，删除整个 zone
                if delete_zone_completely:
                    try:
                        self.delete_zone(zone_id)
                        stats.inc_deleted(1)  # 计入域名删除
                        self._safe_print(f"  [OK-FULL] 已彻底删除域名 {zone_name}")
                        all_results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=zone_name,
                                record_type="ZONE",
                                old_content=None,
                                new_content=None,
                                status="deleted_zone",
                                account=self.account_name,
                            )
                        )
                        self._report_zone(zone_name, "done")
                    except Exception as exc:
                        self._safe_print(f"  [ERR-FULL] 删除域名失败: {exc}")
                        stats.inc_errors()
                        all_results.append(
                            DNSOperationResult(
                                zone=zone_name,
                                name=zone_name,
                                record_type="ZONE",
                                old_content=None,
                                new_content=None,
                                status="error",
                                message=str(exc),
                                account=self.account_name,
                            )
                        )
                        self._report_zone(zone_name, "error")
                else:
                    all_results.append(
                        DNSOperationResult(
                            zone=zone_name,
                            name=zone_name,
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="cleared_dns",
                            account=self.account_name,
                        )
                    )
                    self._report_zone(zone_name, "done")
                completed_zones += 1

            except KeyboardInterrupt:
                self._stop_event.set()
                for pending_zone in zones[zone_index:]:
                    pending_name = str(pending_zone.get("name", "unknown"))
                    stats.inc_cancelled()
                    all_results.append(
                        DNSOperationResult(
                            zone=pending_name,
                            name="",
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="cancelled",
                            message="删除域名任务被中断",
                            account=self.account_name,
                        )
                    )
                    self._report_zone(pending_name, "cancelled")
                break
            except Exception as exc:
                self._safe_print(f"  [zone] 处理失败: {exc}")
                stats.inc_errors()
                all_results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name="",
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                    )
                )
                self._report_zone(zone_name, "error")

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed_zones,
            cancelled_zones=stats.cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result

    def _process_zone_set_attrs(
        self,
        zone: dict,
        zone_index: int,
        selected_zone_total: int,
        account_zone_total: int,
        fetch_types: list[str],
        set_proxied: Optional[bool],
        set_ttl: Optional[int],
        old_content: Optional[str],
        dry_run: bool,
        include_subdomains: bool,
        whitelist_active: bool,
        stats: OperationStats,
    ) -> list[DNSOperationResult]:
        """处理单个 zone 的代理状态/TTL 批量设置（内容保持不变）。"""
        zone_name = zone["name"]
        zone_id = zone["id"]
        results: list[DNSOperationResult] = []

        self._safe_print(
            self._progress_prefix(
                zone_name,
                zone_index,
                selected_zone_total,
                account_zone_total,
                action_name=f"设置属性(proxied={set_proxied}, ttl={set_ttl})",
            )
        )

        all_records: list[dict] = []
        try:
            for fetch_type in fetch_types:
                fetched = self._fetch_records_with_retry(
                    zone_id, zone_name, fetch_type, stats, results, action="设置属性"
                )
                if fetched is None:
                    return results
                all_records.extend(fetched)
        except KeyboardInterrupt:
            return results

        for index, record in enumerate(all_records):
            if self._should_stop():
                self._mark_remaining_cancelled(
                    results,
                    stats,
                    zone_name,
                    "RECORD",
                    all_records[index:],
                    action="设置属性",
                )
                return results

            r_name = record.get("name", "")
            r_content = record.get("content", "")
            r_id = record.get("id", "")
            r_type = record.get("type", "")
            r_proxied = bool(record.get("proxied", False))
            r_ttl = int(record.get("ttl", 1) or 1)

            if (
                whitelist_active
                and not include_subdomains
                and r_name.lower() != zone_name.lower()
            ):
                continue
            if old_content and not contents_equal(r_content, old_content):
                stats.inc_skipped()
                continue

            new_proxied = r_proxied if set_proxied is None else set_proxied
            new_ttl = r_ttl if set_ttl is None else set_ttl
            if new_proxied == r_proxied and new_ttl == r_ttl:
                stats.inc_skipped()
                continue

            if dry_run:
                self._safe_print(
                    f"  [DRY-ATTRS] {r_type} {r_name}: "
                    f"proxied {r_proxied}->{new_proxied}, ttl {r_ttl}->{new_ttl}"
                )
                stats.inc_dry_run()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=r_content,
                        status="dry_run_set_attrs",
                        account=self.account_name,
                    )
                )
                continue

            try:
                self.update_dns_record(
                    zone_id=zone_id,
                    record_id=r_id,
                    record_name=r_name,
                    new_content=r_content,
                    proxied=new_proxied,
                    ttl=new_ttl,
                    record_type=r_type,
                )
                self._safe_print(
                    f"  [OK-ATTRS] {r_type} {r_name}: "
                    f"proxied {r_proxied}->{new_proxied}, ttl {r_ttl}->{new_ttl}"
                )
                stats.inc_updated()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=r_content,
                        status="updated_attrs",
                        account=self.account_name,
                    )
                )
                interruptible_sleep(0.1, self._stop_event)
            except Exception as exc:
                self._safe_print(f"  [ERR-ATTRS] {r_type} {r_name}: {exc}")
                stats.inc_errors()
                results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=r_name,
                        record_type=r_type,
                        old_content=r_content,
                        new_content=r_content,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                    )
                )

        return results

    def batch_set_attrs(
        self,
        set_proxied: Optional[bool] = None,
        set_ttl: Optional[int] = None,
        whitelist: Optional[list[str]] = None,
        record_type: str = "auto",
        old_content: Optional[str] = None,
        dry_run: bool = False,
        include_subdomains: bool = True,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """当前账号下批量设置 DNS 记录的代理状态/TTL（内容不变）。"""
        self._check_stop()
        if set_proxied is None and set_ttl is None:
            raise ValueError("至少指定 --set-proxied 或 --set-ttl 之一")
        if set_ttl is not None and set_ttl < 1:
            raise ValueError("--set-ttl 必须为正整数（1 表示自动）")

        normalized = (record_type or "auto").strip().upper()
        if normalized in {"AUTO", "ALL"}:
            fetch_types = ["A", "AAAA", "CNAME"]
        elif normalized in UPDATABLE_RECORD_TYPES:
            fetch_types = [normalized]
        else:
            raise ValueError(f"属性设置不支持记录类型: {record_type}")

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 属性批量设置 | 账号: {self.account_name}")
        self._safe_print(
            f"set_proxied={set_proxied}, set_ttl={set_ttl}, types={fetch_types}, "
            f"workers={self.max_workers}, dry_run={dry_run}"
        )
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, whitelist_set = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)

        executor = ThreadPoolExecutor(max_workers=self.max_workers)
        future_to_zone: dict[Future[Any], dict] = {}
        try:
            for zone_index, zone in enumerate(zones, start=1):
                future = executor.submit(
                    self._process_zone_set_attrs,
                    zone,
                    zone_index,
                    selected_zone_total,
                    account_zone_total,
                    fetch_types,
                    set_proxied,
                    set_ttl,
                    old_content,
                    dry_run,
                    include_subdomains,
                    whitelist_set is not None,
                    stats,
                )
                future_to_zone[future] = zone

            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="设置属性"
            )
        except KeyboardInterrupt:
            self._stop_event.set()
            self._safe_print("\n[INTERRUPT] 收到 Ctrl+C，正在停止当前账号任务...")
            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="设置属性"
            )
        finally:
            executor.shutdown(
                wait=not self._should_stop(), cancel_futures=bool(self._should_stop())
            )

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed,
            cancelled_zones=cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result

    def batch_export(
        self,
        export_dir: str,
        fmt: str = "json",
        whitelist: Optional[list[str]] = None,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """导出当前账号下 zone 的 DNS 记录（变更前备份/审计用）。"""
        self._check_stop()
        if fmt not in {"json", "bind"}:
            raise ValueError("--export 仅支持 json/bind")

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 导出 | 账号: {self.account_name}")
        self._safe_print(f"format={fmt}, dir={export_dir}")
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, _ = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)
        completed = 0

        for zone_index, zone in enumerate(zones, start=1):
            if self._should_stop():
                for pending_zone in zones[zone_index - 1 :]:
                    stats.inc_cancelled()
                    pending_name = str(pending_zone.get("name", "unknown"))
                    all_results.append(
                        DNSOperationResult(
                            zone=pending_name,
                            name="",
                            record_type="ZONE",
                            old_content=None,
                            new_content=None,
                            status="cancelled",
                            message="导出任务被中断",
                            account=self.account_name,
                        )
                    )
                    self._report_zone(pending_name, "cancelled")
                break
            zone_name = zone.get("name", "unknown")
            zone_id = zone.get("id", "")
            self._safe_print(
                f"[{zone_index}/{selected_zone_total}] 导出域名: {zone_name}"
            )
            try:
                records = self._fetch_records_with_retry(
                    zone_id, zone_name, "ALL", stats, all_results, action="导出"
                )
                if records is None:
                    self._report_zone(zone_name, "error")
                    continue
                payload = serialize_zone_backup(self.account_name, zone, records)
                path = write_zone_backup_file(
                    export_dir, self.account_name, zone_name, payload, fmt
                )
                self._safe_print(f"  [OK-EXPORT] {zone_name} -> {path}")
                stats.inc_updated()
                all_results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name=zone_name,
                        record_type="ZONE",
                        old_content=None,
                        new_content=path,
                        status="exported",
                        account=self.account_name,
                    )
                )
                self._report_zone(zone_name, "done")
                completed += 1
            except KeyboardInterrupt:
                self._stop_event.set()
                self._report_zone(zone_name, "cancelled")
                break
            except Exception as exc:
                self._safe_print(f"  [ERR-EXPORT] {zone_name}: {exc}")
                stats.inc_errors()
                all_results.append(
                    DNSOperationResult(
                        zone=zone_name,
                        name="",
                        record_type="ZONE",
                        old_content=None,
                        new_content=None,
                        status="error",
                        message=str(exc),
                        account=self.account_name,
                    )
                )
                self._report_zone(zone_name, "error")

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed,
            cancelled_zones=stats.cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result

    def batch_backup(
        self,
        backup_dir: str,
        whitelist: Optional[list[str]] = None,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> tuple[bool, str]:
        """变更前自动快照：将待处理 zone 全量导出为 JSON。

        任一 zone 快照失败即返回 False，调用方应中止变更，保证“无备份不变更”。
        """
        self._check_stop()
        all_zones = self.get_all_zones()
        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, _ = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            return True, "无待处理域名，无需备份"

        stats = OperationStats()
        ledger: list[DNSOperationResult] = []
        for zone in zones:
            self._check_stop()
            zone_name = zone.get("name", "unknown")
            records = self._fetch_records_with_retry(
                zone.get("id", ""), zone_name, "ALL", stats, ledger, action="备份"
            )
            if records is None:
                return False, f"备份失败：{zone_name} 记录读取失败，已中止变更"
            try:
                payload = serialize_zone_backup(self.account_name, zone, records)
                write_zone_backup_file(
                    backup_dir, self.account_name, zone_name, payload, "json"
                )
            except (OSError, ValueError) as exc:
                return False, f"备份失败：{zone_name} 写入失败({exc})，已中止变更"
        self._safe_print(
            f"[BACKUP] 账号 {self.account_name} 已快照 {len(zones)} 个域名到 {backup_dir}"
        )
        return True, f"已备份 {len(zones)} 个域名"

    def batch_delete_ip(
        self,
        delete_ip: str,
        whitelist: Optional[list[str]] = None,
        record_type: str = "auto",
        dry_run: bool = False,
        include_subdomains: bool = True,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """当前账号下批量删除所有指向指定 IP 的 A/AAAA 记录。"""
        self._check_stop()
        final_record_type = resolve_delete_ip_record_type(delete_ip, record_type)

        self._safe_print("=" * 70)
        self._safe_print(f"Cloudflare DNS 指定 IP 记录删除 | 账号: {self.account_name}")
        self._safe_print(
            f"delete_ip={delete_ip}, record_type={final_record_type}, "
            f"workers={self.max_workers}, dry_run={dry_run}"
        )
        self._safe_print("=" * 70)

        all_zones = self.get_all_zones()
        account_zone_total = len(all_zones)
        self._safe_print(f"账号 {self.account_name} 下共 {account_zone_total} 个域名")

        # 合并实例级 explicit_domains 和方法参数
        final_explicit = explicit_domains or getattr(self, "_explicit_domains", None)
        zones, whitelist_set = self._filter_zones(
            all_zones, whitelist=whitelist, explicit_domains=final_explicit
        )
        zones = self._apply_resume_filter(zones, resume_zones)
        if not zones:
            self._safe_print("没有需要处理的域名")
            return BatchRunResult(results=[], stats=OperationStats())

        stats = OperationStats()
        all_results: list[DNSOperationResult] = []
        selected_zone_total = len(zones)

        executor = ThreadPoolExecutor(max_workers=self.max_workers)
        future_to_zone: dict[Future[Any], dict] = {}
        try:
            future_to_zone = {
                executor.submit(
                    self._process_zone_delete_ip,
                    zone,
                    zone_index,
                    selected_zone_total,
                    account_zone_total,
                    delete_ip,
                    final_record_type,
                    dry_run,
                    include_subdomains,
                    whitelist_active=whitelist_set is not None,
                    stats=stats,
                ): zone
                for zone_index, zone in enumerate(zones, start=1)
            }

            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="删除指定 IP"
            )
        except KeyboardInterrupt:
            self._stop_event.set()
            self._safe_print("\n[INTERRUPT] 收到 Ctrl+C，正在停止当前账号任务...")
            completed, cancelled = self._drain_zone_futures(
                future_to_zone, stats, all_results, action="删除指定 IP"
            )
        finally:
            executor.shutdown(
                wait=not self._should_stop(), cancel_futures=bool(self._should_stop())
            )

        self._safe_print("\n" + "=" * 70)
        self._safe_print(f"账号 {self.account_name} 完成: {stats.summary()}")
        result = BatchRunResult(
            results=all_results,
            stats=stats,
            expected_zones=selected_zone_total,
            completed_zones=completed,
            cancelled_zones=cancelled,
        )
        self._safe_print(f"对账: {result.reconcile_text()}")
        self._safe_print("=" * 70)
        return result


def load_whitelist(filepath: str) -> list[str]:
    """
    加载白名单文件中的域名。

    文件规则：
    - 每行一个域名或 URL。
    - 空行忽略。
    - 以 # 开头的行视为注释。
    - URL 会尽量提取 hostname；www. 和 *. 会被去掉。
    """
    domains: list[str] = []
    seen: set[str] = set()

    try:
        with open(filepath, "r", encoding="utf-8") as file_obj:
            for line_no, raw_line in enumerate(file_obj, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue

                domain = get_main_domain_name_from_str(line)
                if not domain:
                    log_print(f"[WARN] 白名单第 {line_no} 行未解析到有效域名: {line}")
                    continue

                if domain not in seen:
                    seen.add(domain)
                    domains.append(domain)
                    log_print(f"解析到白名单域名: {domain}")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"白名单文件不存在: {filepath}") from exc

    return domains


def load_config(config_path: str) -> dict:
    """读取配置文件，支持 JSON、CSV、Excel（.xlsx/.xls）格式。

    表格格式要求（表头）：
        account, cf_api_email, password, cf_api_key, email_routing_verified

    返回统一结构：
        {
          "accounts": {
            "account-name": {
              "cf_api_email": "...",
              "cf_api_key": "...",
              ...
            }
          }
        }
    """
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    ext = os.path.splitext(config_path)[1].lower()

    # JSON 格式
    if ext == ".json":
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
            # 兼容旧格式：如果已经是 {"accounts": {...}} 则直接返回
            if isinstance(data, dict) and "accounts" in data:
                return data
            # 否则假定它是 accounts 列表/字典
            return {"accounts": data}

    # 表格格式（CSV / Excel）
    elif ext in {".csv", ".xlsx", ".xls"}:
        try:
            import pandas as pd
        except ImportError as exc:
            raise ValueError("读取表格格式需要安装 pandas：pip install pandas openpyxl") from exc

        if ext == ".csv":
            df = pd.read_csv(config_path)
        else:
            df = pd.read_excel(config_path)

        # 标准化列名（去除空格、大小写）
        df.columns = [str(c).strip().lower() for c in df.columns]

        required = {"cf_api_email", "cf_api_key"}
        if not required.issubset(set(df.columns)):
            raise ValueError(
                f"表格缺少必要列 {required}，当前列: {list(df.columns)}"
            )

        accounts_dict: dict[str, dict[str, Any]] = {}
        for row_number, (_, row) in enumerate(df.iterrows(), start=2):
            email = normalize_config_text(row.get("cf_api_email"))
            key = normalize_config_text(row.get("cf_api_key"))
            if not email or not key:
                account_name = normalize_config_text(row.get("account")) or "未命名账号"
                log_print(
                    f"[WARN] 配置文件第 {row_number} 行 {account_name} "
                    f"缺少有效的 cf_api_email 或 cf_api_key，已跳过"
                )
                continue

            name = normalize_config_text(row.get("account")) or email.split("@")[0]
            acc: dict[str, Any] = {
                "cf_api_email": email,
                "cf_api_key": key,
            }
            if "password" in df.columns:
                pwd = row.get("password")
                if bool(pd.notna(pwd)):
                    pwd_str = normalize_config_text(pwd)
                    if pwd_str:
                        acc["password"] = pwd_str
            if "email_routing_verified" in df.columns:
                val = row.get("email_routing_verified")
                if bool(pd.notna(val)):
                    acc["email_routing_verified"] = bool(val)

            accounts_dict[name] = acc

        return {"accounts": accounts_dict}

    else:
        raise ValueError(f"不支持的配置文件格式: {ext}")


def get_cf_accounts(config_path: str) -> list[dict]:
    """
    从配置文件读取 Cloudflare 账号。

    支持格式：
      - JSON（旧格式）
      - CSV / Excel 表格（新格式）

    表格表头（必需）：
        cf_api_email, cf_api_key
    可选列：
        account, password, email_routing_verified

    返回的账号对象统一为：
      {
        "name": "account-name",
        "auth_method": "token" 或 "key",
        "token": "..." 或 None,
        "email": "..." 或 None,
        "key": "..." 或 None
      }
    """
    cf_config = load_config(config_path)
    raw_accounts = cf_config.get("accounts", {})

    # 原脚本使用 dict；这里额外兼容 list，便于未来迁移配置格式。
    if isinstance(raw_accounts, list):
        iterable_accounts = [
            (acc.get("name") or acc.get("cf_api_email") or f"account-{idx}", acc)
            for idx, acc in enumerate(raw_accounts, start=1)
            if isinstance(acc, dict)
        ]
    elif isinstance(raw_accounts, dict):
        iterable_accounts = list(raw_accounts.items())
    else:
        iterable_accounts = []

    accounts: list[dict] = []
    for name, acc_obj in iterable_accounts:
        token = normalize_config_text(acc_obj.get("cf_api_token"))
        email = normalize_config_text(acc_obj.get("cf_api_email"))
        key = normalize_config_text(acc_obj.get("cf_api_key"))
        account_name = normalize_config_text(name) or email or "unknown"
        # 透传旧配置里的可选字段(默认服务器 IP、邮箱路由验证状态),供上层编排使用。
        extras: dict = {}
        server_ip = normalize_config_text(acc_obj.get("default_server_ip"))
        if server_ip:
            extras["default_server_ip"] = server_ip
        if "email_routing_verified" in acc_obj:
            extras["email_routing_verified"] = bool(
                acc_obj.get("email_routing_verified")
            )

        if token:
            accounts.append(
                {
                    "name": account_name,
                    "auth_method": "token",
                    "token": token,
                    "email": None,
                    "key": None,
                    **extras,
                }
            )
        elif email and key:
            accounts.append(
                {
                    "name": account_name,
                    "auth_method": "key",
                    "token": None,
                    "email": email,
                    "key": key,
                    **extras,
                }
            )
        else:
            log_print(
                f"[WARN] 账号 {account_name}"
                + (f" <{email}>" if email else "")
                + " 缺少有效认证字段，已跳过"
            )

    return accounts






















@dataclass
class ZoneProvisionOptions:
    """单个 zone 的配置选项（供 provision 编排复用）。"""

    records: list[dict] = field(default_factory=list)
    forward_email: str = ""
    ssl_mode: str = ""
    do_dns: bool = True
    do_activation: bool = True
    do_email: bool = True
    do_ssl: bool = True
    do_security: bool = True
    do_optimize: bool = True
    activation_timeout: float = 300.0
    activation_interval: float = 5.0
    on_tick: Optional[Callable[[str, float], None]] = None
    allow_multi_value: bool = False
    # 详情日志：逐条打印 DNS 记录（名/类型/内容/状态）与邮箱各步骤/所需记录。
    verbose: bool = False


def _zone_is_active(updater: CloudflareDNSUpdater, zone_id: str) -> bool:
    """查询 zone 是否已激活。

    查询失败或无状态字段时返回 True（走原逻辑，由各步骤 API 报错为准），
    避免一次查询抖动导致整站跳过。
    """
    try:
        zone = updater.get_zone(zone_id) or {}
    except Exception:  # noqa: BLE001
        return True
    status = str((zone.get("result") or {}).get("status") or "").lower()
    return status in ("", "active")


def provision_zone(
    updater: CloudflareDNSUpdater,
    zone_id: str,
    zone_name: str,
    domain: str,
    options: ZoneProvisionOptions,
) -> dict[str, str]:
    """对一个已存在的 zone 执行 DNS/激活/邮箱/SSL/安全/加速配置。

    返回状态字典(activation/record_status/email_status/ssl_status/security_status/error)。
    所有步骤均容错，单项失败不影响其它步骤。邮箱步骤要求 zone 为 active，
    未激活时记 `deferred:requires-active-zone`（待激活后重跑补配），不记 error。
    """
    result: dict[str, str] = {
        "activation": "skipped",
        "record_status": "skipped",
        "email_status": "skipped",
        "ssl_status": "skipped",
        "security_status": "skipped",
        "error": "",
    }

    if options.do_dns:
        if options.records:
            statuses: list[str] = []
            records_cache: dict = {}
            for record in options.records:
                name = str(record.get("name", "@"))
                record_type = str(record.get("type", "A"))
                content = str(record.get("content", ""))
                status, msg = updater.ensure_dns_record(
                    zone_id,
                    zone_name,
                    name,
                    record_type,
                    content,
                    proxied=bool(record.get("proxied", False)),
                    ttl=int(record.get("ttl", 1) or 1),
                    priority=record.get("priority"),
                    allow_multi=options.allow_multi_value,
                    _records_cache=records_cache,
                )
                statuses.append(f"{name}:{status}")
                if options.verbose:
                    detail = f"（{msg}）" if msg else ""
                    log_print(
                        f"      [DNS] {zone_name} {record_type} {name} -> {content} "
                        f"[{status}]{detail}"
                    )
            result["record_status"] = ";".join(statuses)
        else:
            result["record_status"] = "no-records"

    if options.do_activation:
        try:
            activated, status = updater.wait_zone_active(
                zone_id,
                timeout=options.activation_timeout,
                interval=options.activation_interval,
                on_tick=options.on_tick,
            )
            result["activation"] = "active" if activated else f"pending:{status}"
        except Exception as exc:  # noqa: BLE001
            result["activation"] = f"error:{exc}"

    if options.do_email:
        if options.forward_email:
            # Email Routing 要求 zone 为 active；pending 时硬调只会吃 403
            # (code 2009)，故先查状态，未激活则延期，待激活后重跑补配。
            if _zone_is_active(updater, zone_id):
                try:
                    status, message, records = updater.configure_email_routing(
                        zone_id, zone_name, options.forward_email
                    )
                    result["email_status"] = (
                        status if status == "ok" else f"{status}:{message}"
                    )
                    if options.verbose:
                        for item in records:
                            log_print(f"      [邮箱] {zone_name} {item}")
                        log_print(
                            f"      [邮箱] {zone_name} 结果: {status}"
                            + (f"（{message}）" if message else "")
                        )
                except Exception as exc:  # noqa: BLE001
                    result["email_status"] = f"error:{exc}"
            else:
                result["email_status"] = "deferred:requires-active-zone"
                if options.verbose:
                    log_print(
                        f"      [邮箱] {zone_name} 暂缓: zone 未激活，"
                        "待激活后由回访补配"
                    )
        else:
            result["email_status"] = "no-forward-email"

    if options.do_ssl:
        if options.ssl_mode:
            try:
                updater.update_zone_setting(zone_id, "ssl", options.ssl_mode)
                result["ssl_status"] = options.ssl_mode
            except Exception as exc:  # noqa: BLE001
                result["ssl_status"] = f"error:{exc}"
        else:
            result["ssl_status"] = "no-ssl-mode"

    if options.do_security or options.do_optimize:
        settings: dict[str, Any] = {}
        if options.do_security:
            settings.update(PROVISION_BASIC_SECURITY)
        if options.do_optimize:
            settings.update(PROVISION_SPEED)
        setting_results = updater.apply_zone_settings(zone_id, settings)
        ok = sum(1 for _s, status, _m in setting_results if status == "ok")
        errs = [f"{s}:{m}" for s, status, m in setting_results if status != "ok"]
        result["security_status"] = f"ok={ok}/{len(setting_results)}" + (
            ";errors=" + "|".join(errs) if errs else ""
        )

    return result


def build_records_for_domain(
    domain: str,
    table: dict[str, dict[str, str]],
    server_ip: str,
    proxied: bool,
    ttl: int,
) -> list[dict]:
    """按旧表格/默认 IP 生成典型记录：@ 与 www 的 A/AAAA。"""
    ip = (table.get(domain, {}) or {}).get("ip") or server_ip
    if not ip:
        return []
    record_type = "A"
    try:
        if isinstance(ipaddress.ip_address(ip), ipaddress.IPv6Address):
            record_type = "AAAA"
    except ValueError:
        record_type = "A"
    return [
        {
            "name": "@",
            "type": record_type,
            "content": ip,
            "proxied": proxied,
            "ttl": ttl,
            "priority": None,
        },
        {
            "name": "www",
            "type": record_type,
            "content": ip,
            "proxied": proxied,
            "ttl": ttl,
            "priority": None,
        },
    ]


























def build_final_verdict(
    success: int,
    failed: int,
    cancelled_accounts: int,
    failure_rows: list[dict[str, Any]],
    interrupted: bool,
) -> tuple[int, list[str]]:
    """构建任务最终结论（退出码与展示行）。

    返回 (exit_code, 输出行)。判定标准：
    - 完美执行：无失败账号、无取消账号、无失败清单行、未被中断；
    - 否则明确给出失败/取消统计、主要原因 Top5 与处理提示。
    """
    error_rows = [
        row for row in failure_rows if str(row.get("status", "")) != "cancelled"
    ]
    cancelled_rows = [
        row for row in failure_rows if str(row.get("status", "")) == "cancelled"
    ]
    lines = ["", "账号汇总:", f"- 成功: {success}", f"- 失败: {failed}"]
    if cancelled_accounts:
        lines.append(f"- 取消账号: {cancelled_accounts}")
    if failure_rows:
        lines.append(
            f"- 未完成条目: {len(failure_rows)}"
            f"（失败 {len(error_rows)}，取消 {len(cancelled_rows)}）"
        )

    causes, samples = group_failure_causes(failure_rows)
    # 只有限流、5xx、网络类错误值得重跑；4xx 与 81058 重跑结果不变。
    retryable_errors = [
        row for row in error_rows if classify_failure(str(row.get("error", "")))[1]
    ]
    deterministic_errors = [
        row for row in error_rows if not classify_failure(str(row.get("error", "")))[1]
    ]

    rerun_hint: list[str] = []
    if retryable_errors or cancelled_rows:
        rerun_hint = ["可重试失败与取消项可通过任务重跑补齐。"]
        if deterministic_errors:
            rerun_hint.append(
                f"注意：另有 {len(deterministic_errors)} 条为确定性错误，"
                "重跑仍会失败，需先人工处理（见上方主要原因）。"
            )
    elif deterministic_errors:
        rerun_hint = [
            (
                f"本次 {len(deterministic_errors)} 条失败均为确定性错误，直接重跑无效；"
                "请按上方主要原因人工修正后再执行。"
            )
        ]

    if retryable_errors or cancelled_rows:
        verdict_tail = "可重试失败与取消项可通过任务重跑补齐，失败清单可在任务详情下载。"
    else:
        verdict_tail = "全部为确定性错误，需人工处理后再执行。"

    if interrupted:
        lines.append(
            "[VERDICT] 任务被中断：未能完美执行，"
            f"成功 {success}，失败 {failed}，取消账号 {cancelled_accounts}，"
            f"未完成条目 {len(failure_rows)}。"
        )
        lines.extend(verdict_cause_lines(causes, samples))
        lines.extend(rerun_hint)
        return 130, lines

    if failed == 0 and cancelled_accounts == 0 and not failure_rows:
        lines.append(
            "[VERDICT] 完美执行："
            f"{success} 个账号全部成功，无失败、无取消、无未完成条目。"
        )
        return 0, lines

    lines.append(
        "[VERDICT] 未完美执行："
        f"成功 {success}，失败 {failed}，取消账号 {cancelled_accounts}，"
        f"未完成条目 {len(failure_rows)}"
        f"（失败 {len(error_rows)}，取消 {len(cancelled_rows)}）。"
        f"{verdict_tail}"
    )
    lines.extend(verdict_cause_lines(causes, samples))
    lines.extend(rerun_hint)
    return 1, lines

def group_failure_causes(
    failure_rows: list[dict[str, Any]],
) -> tuple[Counter[tuple[str, str]], dict[tuple[str, str], list[str]]]:
    """按 (action, 错误摘要) 聚合失败原因，并保留最多 3 条定位样例。

    聚合只用于 Top5 展示；完整明细见失败清单。
    """
    causes: Counter[tuple[str, str]] = Counter()
    samples: dict[tuple[str, str], list[str]] = {}
    for row in failure_rows:
        action = str(row.get("action") or "batch")
        error = str(row.get("error", ""))[:120]
        key = (action, error)
        causes[key] += 1
        bucket = samples.setdefault(key, [])
        if len(bucket) < 3:
            sample = failure_row_sample(row)
            if sample not in bucket:
                bucket.append(sample)
    return causes, samples


def verdict_cause_lines(
    causes: Counter[tuple[str, str]],
    samples: dict[tuple[str, str], list[str]] | None = None,
) -> list[str]:
    """将原因计数器转为 Top5 输出行，标注可重跑性与定位样例。"""
    if not causes:
        return []
    lines = ["主要原因 Top:"]
    for (action, error), count in causes.most_common(5):
        reason, retryable = classify_failure(error)
        hint = "可重跑" if retryable else "重跑无效"
        line = f"- [{action}] x{count}（{hint}：{reason}）: {error}"
        examples = samples.get((action, error)) if samples else None
        if examples:
            line += f"；示例 {', '.join(examples)}"
        lines.append(line)
    return lines
