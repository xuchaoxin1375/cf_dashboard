# -*- coding: utf-8 -*-
"""按清单移除域名的清单解析与账号归一键。

解析规则见 webui/ZONE_LIST_REMOVAL_DESIGN.md：纯文本每行一个域名/URL，
CSV 表头须含 zone 列并支持可选 account 列；规范化后按账号与域名去重。
"""

from __future__ import annotations

import csv
import io
from typing import Any

from ..errors import InvalidInputError
from . import gateway

MAX_TEXT_BYTES = 2 * 1024 * 1024
DETAIL_LIMIT = 200
MAX_RAW_CHARS = 200


def _truncate_raw(value: str) -> str:
    text = str(value or "").strip()
    return text if len(text) <= MAX_RAW_CHARS else text[:MAX_RAW_CHARS] + "…"


def _detect_csv_header(text: str) -> tuple[list[str], int]:
    """返回首个非空 CSV 记录与逻辑行号；无表头或非 CSV 时返回空表头。"""
    try:
        reader = csv.reader(io.StringIO(text))
        for row_num, row in enumerate(reader, start=1):
            if not any(str(cell).strip() for cell in row):
                continue
            return [str(cell).strip() for cell in row], row_num
    except csv.Error:
        return [], 0
    return [], 0


def parse_list_text(text: str) -> dict[str, Any]:
    """解析清单原文，返回规范化条目、重复/无效统计与无效明细预览。"""
    raw_text = str(text or "")
    if raw_text.startswith("\ufeff"):
        raw_text = raw_text[1:]
    normalized_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized_text.strip():
        raise InvalidInputError("请提供域名清单")
    if len(normalized_text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise InvalidInputError("清单内容过大（上限 2MB）")

    entries: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    duplicate_total = 0
    invalid_total = 0
    invalid_items: list[dict[str, Any]] = []

    def record_invalid(line_no: int, raw: str, reason: str) -> None:
        nonlocal invalid_total
        invalid_total += 1
        if len(invalid_items) < DETAIL_LIMIT:
            invalid_items.append(
                {"line": line_no, "raw": _truncate_raw(raw), "reason": reason}
            )

    def add_entry(line_no: int, raw: str, account: str, zone_raw: str) -> None:
        nonlocal duplicate_total
        zone = gateway.normalize_zone_name(zone_raw)
        if not zone:
            reason = "缺少域名" if not str(zone_raw or "").strip() else "域名格式无效"
            record_invalid(line_no, raw, reason)
            return
        account_text = str(account or "").strip()
        key = (account_text.lower(), zone)
        if key in seen:
            duplicate_total += 1
            return
        seen.add(key)
        entries.append({"account": account_text, "zone": zone})

    header, header_row_num = _detect_csv_header(normalized_text)
    lowered_header = [cell.lower() for cell in header]
    if header and "zone" in lowered_header:
        zone_index = lowered_header.index("zone")
        account_index = (
            lowered_header.index("account") if "account" in lowered_header else -1
        )
        try:
            reader = csv.reader(io.StringIO(normalized_text))
            started = False
            for row_num, row in enumerate(reader, start=1):
                if not started:
                    if row_num == header_row_num:
                        started = True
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

    account_entries_total = sum(1 for entry in entries if entry["account"])
    return {
        "entries": entries,
        "entries_total": len(entries),
        "account_entries_total": account_entries_total,
        "duplicate_total": duplicate_total,
        "invalid_total": invalid_total,
        "invalid_items": invalid_items,
    }


def canonicalize_entries(
    entries: list[dict[str, str]], account_names: list[str]
) -> list[dict[str, str]]:
    """把清单中的账号名按配置账号名忽略大小写归一为显示名；未知账号保留原文。"""
    mapping: dict[str, str] = {}
    for name in account_names:
        text = str(name or "").strip()
        if text:
            mapping.setdefault(text.lower(), text)
    result: list[dict[str, str]] = []
    for entry in entries:
        account = str(entry.get("account") or "").strip()
        canonical = mapping.get(account.lower(), account) if account else ""
        result.append({"account": canonical, "zone": str(entry.get("zone") or "")})
    return result
