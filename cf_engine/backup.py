# -*- coding: utf-8 -*-
"""zone 快照与导出文件序列化。"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from .constants import VERSION
from .models import utc_now_iso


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
        "tool": "cf_engine",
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
        f"; cf_engine export, zone={zone_name}, at={utc_now_iso()}",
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
