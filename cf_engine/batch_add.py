# -*- coding: utf-8 -*-
"""批量添加域名与 DNS 记录。"""

from __future__ import annotations

from typing import Optional

from .batch_manage import BatchManageOperations
from .domain import infer_record_type_from_content, parse_add_record_spec
from .models import BatchRunResult, DNSOperationResult, OperationStats
from .rate_limit import interruptible_sleep


class BatchAddOperations(BatchManageOperations):
    """批量添加域名/记录模式。"""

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

        # 如果显式指定了域名但没有 add_domain，则视为向已有域名添加记录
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

        # 如果指定了已有域名但没有 add_domain，尝试获取 zone_id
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
                    "  [ERR] 没有可用的 zone_id，请提供 add_domain 添加域名，或指定已有域名"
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
