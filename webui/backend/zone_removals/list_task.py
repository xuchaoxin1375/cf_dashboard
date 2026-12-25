# -*- coding: utf-8 -*-
"""按清单移除域名任务状态机。

复用 MovedRemovalTask 的确认、删除、取消、重试、事件与计数骨架，
补充清单条目匹配、未匹配结算与清单专属快照字段。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .task import (
    MAX_ERROR_CHARS,
    TERMINAL_STATUSES,
    MovedRemovalTask,
    _new_item,
    utc_now,
)

UNMATCHED_LIMIT = 200


def _new_list_account_scan(account: str) -> dict[str, Any]:
    return {
        "account": account,
        "status": "pending",
        "zones_total": 0,
        "matched_total": 0,
        "error": "",
        "started_at": "",
        "finished_at": "",
        "elapsed_ms": 0,
        "_started_mono": 0.0,
    }


def _entry_key(entry: dict[str, Any]) -> str:
    return f"{str(entry.get('account') or '').strip().lower()}\u0000{str(entry.get('zone') or '')}"


@dataclass
class ListRemovalTask(MovedRemovalTask):
    """一次按清单移除域名任务的可轮询状态。"""

    entries: list[dict[str, str]] = field(default_factory=list)
    configured_accounts: list[str] = field(default_factory=list)
    duplicate_total: int = 0
    invalid_total: int = 0
    unmatched_entries: list[dict[str, Any]] = field(default_factory=list)
    unmatched_entries_total: int = 0
    _matched_entry_keys: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        if not self.account_scans and self.account_names:
            self.account_scans = [
                _new_list_account_scan(name) for name in self.account_names
            ]

    # ---- 扫描阶段 ----

    def start_scan(self) -> None:
        """进入扫描阶段；pending -> scanning。"""
        with self._lock:
            self.run_seq += 1
            self._run_started_mono = time.monotonic()
            self.error = ""
            self.finished_at = ""
            self.current_account = ""
            if not self.started_at:
                self.started_at = utc_now()
            stopping = self._stop_event.is_set()
            self.status = "cancelling" if stopping else "scanning"
            if stopping:
                self._append_event_unlocked(
                    "warning", "已请求取消，任务未开始执行；未执行任何删除"
                )
            else:
                scope_text = (
                    f"当前账号 {self.account}"
                    if self.scope == "account"
                    else f"{self.accounts_total} 个账号"
                )
                concurrency = max(
                    1, min(int(self.scan_workers), max(1, self.accounts_total))
                )
                self._append_event_unlocked(
                    "info",
                    f"开始并行扫描{scope_text}中的域名并按清单匹配"
                    f"（并发 {concurrency}，清单有效 {len(self.entries)} 条）",
                )

    def match_account_zones(self, account: str, zones: list[dict[str, Any]]) -> int:
        """把账号 zone 列表与适用于该账号的清单条目匹配，返回账号匹配总数。"""
        by_name: dict[str, list[dict[str, Any]]] = {}
        for zone in zones:
            if not isinstance(zone, dict):
                continue
            zone_id = str(zone.get("id") or "").strip()
            zone_name = str(zone.get("name") or "").strip()
            if not zone_id or not zone_name:
                continue
            by_name.setdefault(zone_name.lower(), []).append(zone)
        account_lower = str(account or "").strip().lower()
        with self._lock:
            row = self._account_scan_unlocked(account)
            if row is None or self.status != "scanning":
                return 0
            existing = {
                (str(item["account"]), str(item["zone_id"])) for item in self.items
            }
            applicable = [
                entry
                for entry in self.entries
                if not str(entry.get("account") or "").strip()
                or str(entry.get("account") or "").strip().lower() == account_lower
            ]
            for entry in applicable:
                zone_key = str(entry.get("zone") or "")
                matched_zones = by_name.get(zone_key, [])
                if not matched_zones:
                    continue
                self._matched_entry_keys.add(_entry_key(entry))
                for zone in matched_zones:
                    zone_id = str(zone.get("id") or "").strip()
                    zone_name = str(zone.get("name") or "").strip()
                    key = (account, zone_id)
                    if key in existing:
                        continue
                    existing.add(key)
                    item = _new_item(
                        len(self.items),
                        account,
                        zone_name,
                        zone_id,
                        zone_status=str(zone.get("status") or ""),
                    )
                    self.items.append(item)
                    row["matched_total"] = int(row["matched_total"]) + 1
                    self._append_event_unlocked(
                        "success",
                        f"匹配到清单域名：{zone_name}",
                        account=account,
                        zone=zone_name,
                    )
            return int(row["matched_total"])

    def mark_account_scanned(
        self, account: str, found_count: int, zones_total: int = 0
    ) -> None:
        """记录账号扫描成功、匹配总数与完成事件。"""
        with self._lock:
            self.accounts_scanned += 1
            row = self._account_scan_unlocked(account)
            if row is not None:
                self._finish_account_scan_unlocked(row, status="done")
                row["matched_total"] = int(found_count)
                row["zones_total"] = max(0, int(zones_total))
            if found_count > 0:
                self._append_event_unlocked(
                    "success",
                    f"扫描完成：匹配到 {found_count} 个清单域名（共 {zones_total} 个 zone）",
                    account=account,
                )
            else:
                self._append_event_unlocked(
                    "info",
                    f"扫描完成：未匹配到清单域名（共 {zones_total} 个 zone）",
                    account=account,
                )

    def _settle_unmatched_unlocked(self) -> None:
        """扫描结束后结算未匹配条目及原因，明细只保留前 200 条。"""
        configured = {
            str(name or "").strip().lower()
            for name in (self.configured_accounts or self.account_names)
        }
        selected = {
            str(name or "").strip().lower() for name in self.account_names
        }
        unverified = {
            str(row.get("account") or "").strip().lower()
            for row in self.account_scans
            if row.get("status") in {"error", "cancelled"}
        }
        rows: list[dict[str, Any]] = []
        total = 0
        for entry in self.entries:
            account = str(entry.get("account") or "").strip()
            zone = str(entry.get("zone") or "")
            low = account.lower()
            key = _entry_key(entry)
            reason = ""
            if account:
                if low not in configured:
                    reason = "unknown_account"
                elif low not in selected:
                    reason = "out_of_scope"
                elif key in self._matched_entry_keys:
                    continue
                elif low in unverified:
                    reason = "account_unverified"
                else:
                    reason = "not_found"
            else:
                if key in self._matched_entry_keys:
                    continue
                if any(name in unverified for name in selected):
                    reason = "account_unverified"
                else:
                    reason = "not_found"
            total += 1
            if len(rows) < UNMATCHED_LIMIT:
                rows.append({"account": account, "zone": zone, "reason": reason})
        self.unmatched_entries = rows
        self.unmatched_entries_total = total

    def finish_scan(self, fatal_error: str = "") -> None:
        """扫描阶段收敛：进入等待确认或终态，并结算未匹配条目。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            self._accumulate_elapsed_unlocked()
            self.current_account = ""
            now_iso = utc_now()
            stopped = self._stop_event.is_set() or self.status == "cancelling"
            if stopped or fatal_error:
                self._cancel_unfinished_account_scans_unlocked()
            self._settle_unmatched_unlocked()

            if stopped:
                for item in self.items:
                    if item["status"] == "available":
                        item["status"] = "cancelled"
                        item["message"] = "任务已取消，未执行"
                        item["error_kind"] = ""
                        item["retryable"] = False
                        item["finished_at"] = now_iso
                        item["elapsed_ms"] = 0
                self.status = "cancelled"
                self.error = ""
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "warning", "任务已取消：扫描阶段取消，未执行任何删除"
                )
                return

            if fatal_error:
                self.status = "failed"
                self.error = str(fatal_error)[:MAX_ERROR_CHARS]
                self.finished_at = now_iso
                self._append_event_unlocked("error", f"任务失败：{self.error}")
                return

            if (
                self.accounts_total > 0
                and len(self.account_errors) >= self.accounts_total
            ):
                self.status = "failed"
                self.error = "所有账号读取失败"
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "error",
                    f"任务失败：所有账号读取失败（{self.accounts_total} 个账号）",
                )
                return

            if not self.items:
                if self.account_errors:
                    self.status = "partial"
                    self.finished_at = now_iso
                    self._append_event_unlocked(
                        "warning",
                        "扫描完成：清单未匹配到可移除域名，"
                        f"{len(self.account_errors)} 个账号读取失败，"
                        f"未匹配清单条目 {self.unmatched_entries_total} 条",
                    )
                else:
                    self.status = "done"
                    self.finished_at = now_iso
                    self._append_event_unlocked(
                        "success",
                        "扫描完成：清单未匹配到可移除域名"
                        f"（未匹配清单条目 {self.unmatched_entries_total} 条）",
                    )
                return

            self.status = "awaiting_confirm"
            self.finished_at = ""
            suffix = (
                f"，另有 {len(self.account_errors)} 个账号读取失败"
                if self.account_errors
                else ""
            )
            self._append_event_unlocked(
                "success" if not self.account_errors else "warning",
                f"扫描完成：匹配到 {len(self.items)} 个清单域名，等待确认；"
                f"未匹配清单条目 {self.unmatched_entries_total} 条{suffix}",
            )

    # ---- 快照 ----

    def snapshot(self) -> dict[str, Any]:
        """输出按清单移除任务的公开契约快照。"""
        with self._lock:
            data = super().snapshot()
            data["entries_total"] = len(self.entries)
            data["duplicate_total"] = int(self.duplicate_total)
            data["invalid_total"] = int(self.invalid_total)
            data["unmatched_entries_total"] = int(self.unmatched_entries_total)
            data["unmatched_entries"] = [
                dict(row) for row in self.unmatched_entries
            ]
            return data
