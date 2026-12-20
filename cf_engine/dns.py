# -*- coding: utf-8 -*-
"""DNS 记录查询、增删改与幂等确保逻辑。"""

from __future__ import annotations

from typing import Any, Optional, Union

from .rate_limit import interruptible_sleep
from .zones import ZoneOperations


class DnsOperations(ZoneOperations):
    """Cloudflare DNS 记录 CRUD 与幂等收敛。"""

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
