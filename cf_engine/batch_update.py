# -*- coding: utf-8 -*-
"""批量更新：同类型更新、全量替换与 IPv4/IPv6 跨类型迁移。"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Optional

from .batch_core import BatchCoreOperations
from .domain import (
    contents_equal,
    get_ip_version,
    is_identical_record_error,
    normalize_content_for_compare,
    record_type_for_ip_version,
    resolve_update_record_type,
)
from .models import BatchRunResult, DNSOperationResult, OperationStats
from .rate_limit import interruptible_sleep


class BatchUpdateOperations(BatchCoreOperations):
    """批量更新模式。"""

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
        record_ids: Optional[set[str]] = None,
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

            if record_ids is not None and str(r_id) not in record_ids:
                continue

            # 白名单模式下，include_subdomains=False 表示只处理 zone 根记录，不处理子域名记录。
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
        record_ids: Optional[set[str]] = None,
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
        if record_ids is not None:
            target_records = [
                record
                for record in target_records
                if str(record.get("id", "")) in record_ids
            ]
            opposite_records = [
                record
                for record in opposite_records
                if str(record.get("id", "")) in record_ids
            ]
        normalized_new = normalize_content_for_compare(new_content)
        handled = 0

        # ========== 1. 处理当前类型记录（同名收敛后逐组更新） ==========
        # Cloudflare 不允许同名同类型同内容重复，因此全量替换的收敛状态只能是
        # 每个主机名一条记录：优先改一条，其余同名旧记录按 id 删除。
        # 这与 add_records 的「同名只保留一条」语义一致；否则第二条 PUT 会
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
        record_ids: Optional[set[str]] = None,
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
        if record_ids is not None:
            old_records = [
                record
                for record in old_records
                if str(record.get("id", "")) in record_ids
            ]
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
        record_ids: Optional[set[str]] = None,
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
                        record_ids=record_ids,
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
                        record_ids=record_ids,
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
                        record_ids=record_ids,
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
