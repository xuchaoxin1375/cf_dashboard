# -*- coding: utf-8 -*-
"""域名详细导出 CSV：统一列定义、行构建、文件名与渲染。"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import Any, Optional

ZONE_DETAIL_CSV_FIELDNAMES = [
    "account",
    "account_email",
    "name",
    "status",
    "zone_id",
    "nameservers",
    "cf_account_id",
    "cf_account_name",
    "plan_name",
    "zone_type",
    "paused",
    "development_mode",
    "created_on",
    "activated_on",
    "modified_on",
    "original_name_servers",
    "email_routing_enabled",
    "catch_all_enabled",
    "catch_all_forward_to",
    "email_routing_error",
    "source",
    "synced_at",
    "exported_at",
    "error",
]

OFFLINE_EMAIL_NOTE = "离线导出不包含邮箱转发信息"
MISSING_OFFLINE_ROW_ERROR = "目录缓存中不存在该域名，请先同步或刷新"


def bool_text(value: Any) -> str:
    """把布尔或缺失值转成统一的 CSV 文本。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip().lower()
    if text in {"true", "1", "on", "yes"}:
        return "true"
    if text in {"false", "0", "off", "no"}:
        return "false"
    return str(value)


def join_list(value: Any) -> str:
    """把列表字段用英文分号连接，过滤空项。"""
    if not isinstance(value, (list, tuple)):
        return ""
    return ";".join(str(item) for item in value if str(item).strip())


def _empty_row() -> dict[str, str]:
    return {name: "" for name in ZONE_DETAIL_CSV_FIELDNAMES}


def _account_email(account: dict[str, Any]) -> str:
    return str(account.get("email") or "").strip()


def _zone_detail_columns(zone: dict[str, Any]) -> dict[str, str]:
    return {
        "cf_account_id": str(zone.get("cf_account_id") or ""),
        "cf_account_name": str(zone.get("cf_account_name") or ""),
        "plan_name": str(zone.get("plan_name") or ""),
        "zone_type": str(zone.get("zone_type") or ""),
        "paused": bool_text(zone.get("paused")),
        "development_mode": (
            ""
            if zone.get("development_mode") is None
            else str(zone.get("development_mode"))
        ),
        "created_on": str(zone.get("created_on") or ""),
        "activated_on": str(zone.get("activated_on") or ""),
        "modified_on": str(zone.get("modified_on") or ""),
        "original_name_servers": join_list(zone.get("original_name_servers")),
    }


def online_row(
    account: dict[str, Any],
    zone: dict[str, Any],
    email_summary: dict[str, Any],
    synced_at: str,
) -> dict[str, str]:
    """构建在线导出成功行；zone 为规范化后的目录/导出条目。"""
    row = _empty_row()
    row.update(
        {
            "account": str(account.get("name") or account.get("email") or "unknown"),
            "account_email": _account_email(account),
            "name": str(zone.get("name") or ""),
            "status": str(zone.get("status") or ""),
            "zone_id": str(zone.get("id") or ""),
            "nameservers": join_list(zone.get("name_servers")),
        }
    )
    row.update(_zone_detail_columns(zone))
    summary = email_summary if isinstance(email_summary, dict) else {}
    row.update(
        {
            "email_routing_enabled": bool_text(summary.get("email_routing_enabled")),
            "catch_all_enabled": bool_text(summary.get("catch_all_enabled")),
            "catch_all_forward_to": join_list(summary.get("catch_all_forward_to")),
            "email_routing_error": str(
                summary.get("email_routing_error") or ""
            )[:500],
            "source": "online_live",
            "synced_at": synced_at,
        }
    )
    return row


def online_error_row(
    account: dict[str, Any],
    *,
    zone_id: str,
    zone_name: str,
    error: str,
    synced_at: str,
) -> dict[str, str]:
    """构建在线导出失败行（账号级失败时 zone_id 与 zone_name 为空）。"""
    row = _empty_row()
    row.update(
        {
            "account": str(account.get("name") or account.get("email") or "unknown"),
            "account_email": _account_email(account),
            "name": zone_name,
            "zone_id": zone_id,
            "source": "online_live",
            "synced_at": synced_at,
            "error": str(error or "")[:500],
        }
    )
    return row


def offline_row(
    account: dict[str, Any],
    zone: dict[str, Any],
    *,
    synced_at: str,
    exported_at: str,
) -> dict[str, str]:
    """构建离线导出缓存行；邮箱转发字段留空并写明离线说明。"""
    row = _empty_row()
    row.update(
        {
            "account": str(account.get("name") or account.get("email") or "unknown"),
            "account_email": _account_email(account),
            "name": str(zone.get("name") or ""),
            "status": str(zone.get("status") or ""),
            "zone_id": str(zone.get("id") or ""),
            "nameservers": join_list(zone.get("name_servers")),
        }
    )
    row.update(_zone_detail_columns(zone))
    row.update(
        {
            "email_routing_error": OFFLINE_EMAIL_NOTE,
            "source": "offline_cache",
            "synced_at": synced_at,
            "exported_at": exported_at,
        }
    )
    return row


def offline_error_row(
    account: dict[str, Any],
    *,
    zone_id: str,
    error: str,
    synced_at: str,
    exported_at: str,
) -> dict[str, str]:
    """离线所选条目在缓存中缺失时输出的显式错误行。"""
    row = _empty_row()
    row.update(
        {
            "account": str(account.get("name") or account.get("email") or "unknown"),
            "account_email": _account_email(account),
            "zone_id": zone_id,
            "email_routing_error": OFFLINE_EMAIL_NOTE,
            "source": "offline_cache",
            "synced_at": synced_at,
            "exported_at": exported_at,
            "error": error,
        }
    )
    return row


def render_detail_csv(
    rows: list[dict[str, Any]], *, exported_at: str = ""
) -> str:
    """按固定列顺序渲染 UTF-8 BOM CSV 文本。"""
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(
        buf, fieldnames=ZONE_DETAIL_CSV_FIELDNAMES, extrasaction="ignore"
    )
    writer.writeheader()
    for row in rows:
        data: dict[str, str] = {}
        for name in ZONE_DETAIL_CSV_FIELDNAMES:
            value = row.get(name, "")
            if name == "exported_at" and exported_at:
                value = exported_at
            data[name] = "" if value is None else str(value)
        writer.writerow(data)
    return "\ufeff" + buf.getvalue()


def error_count(rows: list[dict[str, Any]]) -> int:
    return sum(1 for row in rows if str(row.get("error") or "").strip())


def timestamp_slug(now: Optional[datetime] = None) -> str:
    return (now or datetime.now()).strftime("%Y%m%d-%H%M%S")


def safe_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())
    return cleaned.strip("._") or "account"


def online_export_filename(scope: str, now: Optional[datetime] = None) -> str:
    kind = "all" if scope == "all" else "selected"
    return f"zones_detail_{kind}_{timestamp_slug(now)}.csv"


def offline_export_filename(
    account: str = "", now: Optional[datetime] = None
) -> str:
    part = safe_filename_part(account) if account else "all"
    return f"zones_detail_offline_{part}_{timestamp_slug(now)}.csv"


def offline_selected_filename(now: Optional[datetime] = None) -> str:
    return f"zones_detail_offline_selected_{timestamp_slug(now)}.csv"
