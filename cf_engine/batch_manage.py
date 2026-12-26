# -*- coding: utf-8 -*-
"""批量删除、设置属性、导出与备份。"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Optional

from .backup import serialize_zone_backup, write_zone_backup_file
from .batch_update import BatchUpdateOperations
from .constants import UPDATABLE_RECORD_TYPES
from .domain import (
    contents_equal,
    is_wildcard_record_name,
    resolve_delete_ip_record_type,
    resolve_delete_record_type,
)
from .models import BatchRunResult, DNSOperationResult, OperationStats
from .rate_limit import interruptible_sleep


class BatchManageOperations(BatchUpdateOperations):
    """批量删除、属性设置、导出与备份模式。"""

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
        record_ids: Optional[set[str]] = None,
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

            if record_ids is not None and str(r_id) not in record_ids:
                continue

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
        record_ids: Optional[set[str]] = None,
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
            r_id = record.get("id", "")
            if record_ids is not None and str(r_id) not in record_ids:
                continue
            if not is_wildcard_record_name(r_name):
                continue

            r_content = record.get("content", "")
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
        record_ids: Optional[set[str]] = None,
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

            if record_ids is not None and str(r_id) not in record_ids:
                continue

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

    def batch_delete_wildcard(
        self,
        whitelist: Optional[list[str]] = None,
        record_type: str = "auto",
        old_content: Optional[str] = None,
        dry_run: bool = False,
        explicit_domains: Optional[list[str]] = None,
        resume_zones: Optional[set[str]] = None,
        record_ids: Optional[set[str]] = None,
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
                    record_ids=record_ids,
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
        record_ids: Optional[set[str]] = None,
    ) -> BatchRunResult:
        """当前账号下批量设置 DNS 记录的代理状态/TTL（内容不变）。"""
        self._check_stop()
        if set_proxied is None and set_ttl is None:
            raise ValueError("至少指定 set_proxied 或 set_ttl 之一")
        if set_ttl is not None and set_ttl < 1:
            raise ValueError("set_ttl 必须为正整数（1 表示自动）")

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
                    record_ids=record_ids,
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
            raise ValueError("导出仅支持 json/bind")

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
        record_ids: Optional[set[str]] = None,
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
                    record_ids=record_ids,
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
