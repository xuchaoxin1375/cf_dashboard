# -*- coding: utf-8 -*-
"""按清单匹配跨账号域名目录。

解析规则、账号归一键与匹配语义见 webui/ZONE_LIST_SELECTION_DESIGN.md 与
webui/API_CONTRACT.md。本模块只读目录快照，不访问 Cloudflare，不修改缓存。
"""

from __future__ import annotations

import csv
import io
from typing import Any, Optional

from ..errors import InvalidInputError
from . import gateway
from .contracts import (
    MATCH_DETAIL_LIMIT,
    MATCH_MAX_ENTRIES,
    MATCH_MAX_ENTRY_CHARS,
    MATCH_MAX_RAW_CHARS,
    MATCH_MAX_TEXT_BYTES,
)


def _truncate_raw(value: str) -> str:
    text = str(value or "").strip()
    return text if len(text) <= MATCH_MAX_RAW_CHARS else text[:MATCH_MAX_RAW_CHARS] + "…"


def _detect_csv_header(text: str) -> tuple[list[str], int]:
    """返回首个非空 CSV 记录与逻辑行号；无表头或解析失败时返回空表头。"""
    try:
        reader = csv.reader(io.StringIO(text))
        for row_num, row in enumerate(reader, start=1):
            if not any(str(cell).strip() for cell in row):
                continue
            return [str(cell).strip() for cell in row], row_num
    except csv.Error:
        return [], 0
    return [], 0


def parse_match_text(text: str, normalize: bool = True) -> dict[str, Any]:
    """解析按清单勾选的清单原文，返回规范化条目与统计。"""
    raw_text = str(text or "")
    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]
    normalized_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized_text.strip():
        raise InvalidInputError("请提供域名清单")
    if len(normalized_text.encode("utf-8")) > MATCH_MAX_TEXT_BYTES:
        raise InvalidInputError("清单内容过大（上限 2MB）")

    entries: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    duplicate_total = 0
    invalid_total = 0
    invalid_items: list[dict[str, Any]] = []

    def record_invalid(line_no: int, raw: str, reason: str) -> None:
        nonlocal invalid_total
        invalid_total += 1
        if len(invalid_items) < MATCH_DETAIL_LIMIT:
            invalid_items.append(
                {
                    "line": line_no,
                    "raw": _truncate_raw(raw),
                    "reason": reason,
                }
            )

    def add_entry(line_no: int, raw: str, account: str, zone_raw: str) -> None:
        nonlocal duplicate_total
        account_text = str(account or "").strip()
        text_value = str(zone_raw or "").strip()
        if not text_value:
            record_invalid(line_no, raw, "缺少域名")
            return
        if normalize:
            zone = gateway.normalize_zone_name(text_value)
            if not zone:
                record_invalid(line_no, raw, "域名格式无效")
                return
        else:
            if len(text_value) > MATCH_MAX_ENTRY_CHARS:
                record_invalid(line_no, raw, "域名格式无效")
                return
            zone = text_value
        key = (account_text.lower(), zone)
        if key in seen:
            duplicate_total += 1
            return
        if len(entries) >= MATCH_MAX_ENTRIES:
            raise InvalidInputError("清单条目超出上限（最多 500 条）")
        seen.add(key)
        entries.append({"account": account_text, "zone": zone})

    header, header_row_num = _detect_csv_header(normalized_text)
    lowered_header = [cell.lower() for cell in header]
    zone_index = -1
    if "zone" in lowered_header:
        zone_index = lowered_header.index("zone")
    elif "domain" in lowered_header:
        zone_index = lowered_header.index("domain")

    if zone_index >= 0:
        account_index = (
            lowered_header.index("account") if "account" in lowered_header else -1
        )
        try:
            reader = csv.reader(io.StringIO(normalized_text))
            for row_num, row in enumerate(reader, start=1):
                if row_num <= header_row_num:
                    continue
                if not any(str(cell).strip() for cell in row):
                    continue
                zone_raw = row[zone_index] if zone_index < len(row) else ""
                account_raw = (
                    row[account_index]
                    if account_index >= 0 and account_index < len(row)
                    else ""
                )
                raw = ",".join(str(cell) for cell in row)
                add_entry(row_num, raw, account_raw, zone_raw)
        except csv.Error as exc:
            raise InvalidInputError(f"清单 CSV 格式无效: {exc}") from exc
    else:
        for line_no, raw_line in enumerate(normalized_text.split("\n"), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            add_entry(line_no, line, "", line)

    if not entries:
        raise InvalidInputError("清单中没有有效域名")
    account_entries_total = sum(1 for entry in entries if entry["account"])
    return {
        "entries": entries,
        "entries_total": len(entries),
        "account_entries_total": account_entries_total,
        "duplicate_total": duplicate_total,
        "invalid_total": invalid_total,
        "invalid_items": invalid_items,
    }


def _account_lookup(accounts: list[dict[str, Any]]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for account in accounts:
        name = gateway.account_name(account).strip()
        if name:
            lookup.setdefault(name.lower(), name)
    return lookup


def _resolve_scope(
    accounts: list[dict[str, Any]],
    scope: str,
    account: str,
    lookup: dict[str, str],
) -> tuple[list[dict[str, Any]], str]:
    if not accounts:
        raise InvalidInputError("当前没有可用账号")
    if scope != "account":
        return list(accounts), ""
    account_text = str(account or "").strip()
    if not account_text:
        raise InvalidInputError("请选择账号")
    canonical = lookup.get(account_text.lower())
    if canonical is None:
        raise InvalidInputError(f"未知账号: {account_text}")
    selected = [
        item for item in accounts if gateway.account_name(item) == canonical
    ]
    return selected, canonical


def _has_cache(row: dict[str, Any]) -> bool:
    return bool(str(row.get("synced_at") or "").strip())


def _item_key(item: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(item.get("account") or ""),
        str(item.get("id") or ""),
        str(item.get("name") or ""),
    )


def _zone_index_key(name: str, normalize: bool) -> str:
    raw = str(name or "").strip()
    if not normalize:
        return raw
    normalized = gateway.normalize_zone_name(raw)
    return normalized or raw.lower()


def match_directory_text(
    text: str,
    *,
    scope: str = "all",
    account: str = "",
    normalize: bool = True,
    accounts: list[dict[str, Any]],
    store: Any,
    syncing: bool = False,
    syncing_accounts: Optional[set[str]] = None,
) -> dict[str, Any]:
    """解析清单并只读匹配目录快照，返回 ZoneDirectoryMatchResponse 字典。"""
    lookup = _account_lookup(accounts)
    scope_accounts, scope_account = _resolve_scope(accounts, scope, account, lookup)
    parsed = parse_match_text(text, normalize)

    snapshot, _coverage = store.directory_view(
        accounts,
        syncing=syncing,
        syncing_accounts=syncing_accounts,
    )
    scope_name_order = [
        gateway.account_name(item).strip() for item in scope_accounts
    ]
    scope_names = set(scope_name_order)
    scope_rows = [
        row
        for row in snapshot.get("accounts", [])
        if str(row.get("account") or "") in scope_names
    ]
    unsynced_accounts = [
        str(row.get("account") or "")
        for row in scope_rows
        if not _has_cache(row)
    ]
    unsynced_set = set(unsynced_accounts)
    cached_scope_names = [
        name for name in scope_name_order if name not in unsynced_set
    ]

    scope_items = [
        item
        for item in snapshot.get("items", [])
        if str(item.get("account") or "") in scope_names
    ]
    index: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for item in scope_items:
        account_name = str(item.get("account") or "")
        key = _zone_index_key(str(item.get("name") or ""), normalize)
        index.setdefault(account_name, {}).setdefault(key, []).append(item)

    matched_keys: set[tuple[str, str, str]] = set()
    missing: list[dict[str, str]] = []
    matched_entries_total = 0

    for entry in parsed["entries"]:
        entry_account = str(entry.get("account") or "")
        zone = str(entry.get("zone") or "")
        matched_any = False
        if entry_account:
            canonical = lookup.get(entry_account.lower(), entry_account)
            if canonical.lower() not in lookup:
                missing.append(
                    {
                        "account": entry_account,
                        "zone": zone,
                        "reason": "unknown_account",
                    }
                )
                continue
            if canonical not in scope_names:
                missing.append(
                    {
                        "account": canonical,
                        "zone": zone,
                        "reason": "out_of_scope",
                    }
                )
                continue
            if canonical in unsynced_set:
                missing.append(
                    {
                        "account": canonical,
                        "zone": zone,
                        "reason": "account_unsynced",
                    }
                )
                continue
            hits = index.get(canonical, {}).get(zone, [])
            for item in hits:
                matched_keys.add(_item_key(item))
                matched_any = True
            if not matched_any:
                missing.append(
                    {
                        "account": canonical,
                        "zone": zone,
                        "reason": "not_found",
                    }
                )
        else:
            for account_name in cached_scope_names:
                hits = index.get(account_name, {}).get(zone, [])
                for item in hits:
                    matched_keys.add(_item_key(item))
                    matched_any = True
            if not matched_any:
                missing.append(
                    {
                        "account": "",
                        "zone": zone,
                        "reason": (
                            "account_unsynced" if unsynced_accounts else "not_found"
                        ),
                    }
                )
        if matched_any:
            matched_entries_total += 1

    matched_items = [
        {
            "account": str(item.get("account") or ""),
            "name": str(item.get("name") or ""),
            "status": str(item.get("status") or ""),
            "id": str(item.get("id") or ""),
            "name_servers": [
                str(ns) for ns in (item.get("name_servers") or [])
            ],
            "synced_at": str(item.get("synced_at") or ""),
        }
        for item in scope_items
        if _item_key(item) in matched_keys
    ]
    return {
        "revision": int(snapshot.get("revision") or 0),
        "scope": "account" if scope == "account" else "all",
        "account": scope_account,
        "normalize": bool(normalize),
        "accounts_total": len(scope_rows),
        "accounts_cached_total": sum(1 for row in scope_rows if _has_cache(row)),
        "unsynced_accounts": unsynced_accounts,
        "entries_total": int(parsed["entries_total"]),
        "account_entries_total": int(parsed["account_entries_total"]),
        "duplicate_total": int(parsed["duplicate_total"]),
        "invalid_total": int(parsed["invalid_total"]),
        "invalid_items": list(parsed["invalid_items"]),
        "matched_entries_total": matched_entries_total,
        "matched_total": len(matched_items),
        "items": matched_items,
        "missing": missing,
    }
