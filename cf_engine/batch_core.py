# -*- coding: utf-8 -*-
"""批量任务的公共能力：记录读取补偿重试、并发收敛、进度上报与域名过滤。"""

from __future__ import annotations

from collections.abc import Iterable
from concurrent.futures import FIRST_COMPLETED, Future, wait
from typing import Any, Optional

from .constants import ZONE_FETCH_MAX_ATTEMPTS
from .email_routing import EmailRoutingOperations
from .models import DNSOperationResult, OperationStats
from .rate_limit import interruptible_sleep


def cancel_pending_futures(futures: Iterable[Future[Any]]) -> None:
    """取消尚未开始执行的 future；已经运行中的线程会通过 stop_event 协作退出。"""
    for future in futures:
        future.cancel()


class BatchCoreOperations(EmailRoutingOperations):
    """批量任务共享的并发收敛与结果记账辅助。"""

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
        - explicit_domains：显式指定的域名（explicit_domains）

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
            mode_desc = "指定域名"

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
