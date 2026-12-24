# -*- coding: utf-8 -*-
"""待迁移域名跨账号移除任务状态机。

线程安全地维护扫描、等待确认、删除、取消与重试的逐项状态、计数、事件与
时间统计；执行器只通过本类的方法更新状态，快照严格按 webui/API_CONTRACT.md
输出，不泄漏内部字段。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Event, RLock
from typing import Any

from ..errors import InvalidInputError, StateConflictError
from .contracts import INTERVAL, MAX_RETRIES, SCAN_WORKERS, WORKERS

MAX_EVENTS = 400
MAX_ERROR_CHARS = 500
ACTIVE_STATUSES = frozenset({"pending", "scanning", "deleting", "cancelling"})
TERMINAL_STATUSES = frozenset({"done", "partial", "failed", "cancelled"})
ITEM_ACTIVE_STATUSES = frozenset({"in_flight", "retrying"})

RETRY_LABELS = {
    "rate_limit": "触发 Cloudflare 限流",
    "server_error": "服务端临时错误",
    "network_error": "网络错误",
}
ERROR_KIND_LABELS = {
    "rate_limit": "触发 Cloudflare 限流",
    "server_error": "服务端临时错误",
    "network_error": "网络错误",
    "cancelled": "任务已取消",
    "manual": "需人工处理",
}


def utc_now() -> str:
    """UTC ISO 时间（毫秒精度），用于任务字段与事件。"""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def iso_after(seconds: float) -> str:
    """当前时间之后若干秒的 UTC ISO 时间。"""
    due = datetime.now(timezone.utc) + timedelta(seconds=max(0.0, float(seconds)))
    return due.isoformat(timespec="milliseconds")


def _new_account_scan(account: str) -> dict[str, Any]:
    return {
        "account": account,
        "status": "pending",
        "zones_total": 0,
        "moved_total": 0,
        "error": "",
        "started_at": "",
        "finished_at": "",
        "elapsed_ms": 0,
        "_started_mono": 0.0,
    }


def _new_item(
    index: int,
    account: str,
    zone: str,
    zone_id: str,
    *,
    zone_status: str = "moved",
) -> dict[str, Any]:
    return {
        "index": index,
        "account": account,
        "zone": zone,
        "zone_id": zone_id,
        "zone_status": zone_status,
        "status": "available",
        "message": "",
        "retryable": False,
        "error_kind": "",
        "attempts": 0,
        "retry_delay": 0.0,
        "retry_until": "",
        "retry_kind": "",
        "started_at": "",
        "finished_at": "",
        "elapsed_ms": 0,
        "_started_mono": 0.0,
    }


@dataclass
class MovedRemovalTask:
    """一次待迁移域名跨账号移除任务的可轮询状态。"""

    id: str
    accounts_total: int
    scope: str = "all"
    account: str = ""
    scan_workers: int = SCAN_WORKERS
    workers: int = WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES
    account_names: list[str] = field(default_factory=list)
    account_scans: list[dict[str, Any]] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)
    account_errors: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    current_account: str = ""
    accounts_scanned: int = 0
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    run_seq: int = 0
    _elapsed_base_ms: int = 0
    _run_started_mono: float = 0.0
    _stop_event: Event = field(default_factory=Event)
    _lock: RLock = field(default_factory=RLock)
    _thread_local: threading.local = field(default_factory=threading.local)
    _audit_accounts: list[str] = field(default_factory=list)
    _audit_indices: set[int] = field(default_factory=set)

    def __post_init__(self) -> None:
        if not self.account_scans and self.account_names:
            self.account_scans = [
                _new_account_scan(name) for name in self.account_names
            ]

    # ---- 只读状态 ----

    @property
    def stop_event(self) -> Event:
        return self._stop_event

    @property
    def params(self) -> dict[str, Any]:
        return {
            "scan_workers": int(self.scan_workers),
            "workers": int(self.workers),
            "interval": float(self.interval),
            "max_retries": int(self.max_retries),
        }

    def is_terminal(self) -> bool:
        with self._lock:
            return self.status in TERMINAL_STATUSES

    def stop_requested(self) -> bool:
        return self._stop_event.is_set()

    # ---- 执行线程绑定，用于把引擎日志映射到当前域名 ----

    def bind_current(self, index: int | None) -> None:
        self._thread_local.item_index = index

    def current_item_index(self) -> int | None:
        value = getattr(self._thread_local, "item_index", None)
        return value if isinstance(value, int) else None

    # ---- 事件 ----

    def _append_event_unlocked(
        self,
        level: str,
        message: str,
        account: str = "",
        zone: str = "",
    ) -> None:
        self.events.append(
            {
                "ts": utc_now(),
                "level": level,
                "account": account,
                "zone": zone,
                "message": message,
            }
        )
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def append_event(
        self,
        level: str,
        message: str,
        account: str = "",
        zone: str = "",
    ) -> None:
        with self._lock:
            self._append_event_unlocked(level, message, account, zone)

    def set_current_account(self, account: str) -> None:
        with self._lock:
            self.current_account = account

    # ---- 扫描阶段 ----

    def _account_scan_unlocked(self, account: str) -> dict[str, Any] | None:
        for row in self.account_scans:
            if row["account"] == account:
                return row
        return None

    @staticmethod
    def _finish_account_scan_unlocked(
        row: dict[str, Any],
        *,
        status: str,
        error: str = "",
    ) -> None:
        started = float(row.get("_started_mono") or 0.0)
        if started > 0:
            row["elapsed_ms"] = max(0, int((time.monotonic() - started) * 1000))
        row["_started_mono"] = 0.0
        row["status"] = status
        row["error"] = error
        row["finished_at"] = utc_now()

    def begin_account_scan(self, account: str) -> bool:
        """标记账号开始扫描并记录事件；已取消、已完成或不在范围内返回 False。"""
        with self._lock:
            if self._stop_event.is_set() or self.status != "scanning":
                return False
            row = self._account_scan_unlocked(account)
            if row is None or row["status"] != "pending":
                return False
            row["status"] = "scanning"
            row["started_at"] = utc_now()
            row["finished_at"] = ""
            row["error"] = ""
            row["elapsed_ms"] = 0
            row["_started_mono"] = time.monotonic()
            self.current_account = account
            self._append_event_unlocked(
                "info", f"开始扫描账号 {account}", account=account
            )
            return True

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
                    f"开始并行扫描{scope_text}中的待迁移域名（并发 {concurrency}）",
                )

    def add_found_zone(self, account: str, zone: dict[str, Any]) -> bool:
        """登记扫描发现的 moved zone；重复项忽略。"""
        zone_id = str(zone.get("id") or "").strip()
        zone_name = str(zone.get("name") or "").strip()
        if not account or not zone_id or not zone_name:
            return False
        with self._lock:
            for existing in self.items:
                if (
                    existing["account"] == account
                    and existing["zone_id"] == zone_id
                ):
                    return False
            item = _new_item(
                len(self.items),
                account,
                zone_name,
                zone_id,
                zone_status=str(zone.get("status") or "moved"),
            )
            self.items.append(item)
            row = self._account_scan_unlocked(account)
            if row is not None:
                row["moved_total"] = int(row["moved_total"]) + 1
            self._append_event_unlocked(
                "success",
                f"发现待迁移域名：{zone_name}",
                account=account,
                zone=zone_name,
            )
            return True

    def record_account_error(self, account: str, error: str) -> None:
        """记录账号扫描失败并推进已扫描计数。"""
        raw = (str(error or "").strip() or "读取账号域名失败")[:MAX_ERROR_CHARS]
        with self._lock:
            self.account_errors.append({"account": account, "error": raw})
            self.accounts_scanned += 1
            row = self._account_scan_unlocked(account)
            if row is not None:
                self._finish_account_scan_unlocked(row, status="error", error=raw)
            self._append_event_unlocked(
                "error", f"读取账号 {account} 失败：{raw}", account=account
            )

    def mark_account_scanned(
        self, account: str, found_count: int, zones_total: int = 0
    ) -> None:
        """记录账号扫描成功并推进已扫描计数。"""
        with self._lock:
            self.accounts_scanned += 1
            row = self._account_scan_unlocked(account)
            if row is not None:
                self._finish_account_scan_unlocked(row, status="done")
                row["moved_total"] = int(found_count)
                row["zones_total"] = max(0, int(zones_total))
            if found_count > 0:
                self._append_event_unlocked(
                    "success",
                    f"扫描完成：发现 {found_count} 个待迁移域名（共 {zones_total} 个 zone）",
                    account=account,
                )
            else:
                self._append_event_unlocked(
                    "info",
                    f"扫描完成：未发现待迁移域名（共 {zones_total} 个 zone）",
                    account=account,
                )

    def mark_account_cancelled(
        self, account: str, zones_total: int | None = None
    ) -> None:
        """记录账号扫描因取消或中断未完成。"""
        with self._lock:
            row = self._account_scan_unlocked(account)
            if row is None or row["status"] not in {"pending", "scanning"}:
                return
            self._finish_account_scan_unlocked(row, status="cancelled")
            if zones_total is not None:
                row["zones_total"] = max(0, int(zones_total))
            if row["started_at"]:
                self._append_event_unlocked(
                    "warning", f"账号 {account} 扫描已取消", account=account
                )

    def _cancel_unfinished_account_scans_unlocked(self) -> None:
        for row in self.account_scans:
            if row["status"] in {"pending", "scanning"}:
                self._finish_account_scan_unlocked(row, status="cancelled")

    def finish_scan(self, fatal_error: str = "") -> None:
        """扫描阶段收敛：进入等待确认或终态。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            self._accumulate_elapsed_unlocked()
            self.current_account = ""
            now_iso = utc_now()
            stopped = self._stop_event.is_set() or self.status == "cancelling"
            if stopped or fatal_error:
                self._cancel_unfinished_account_scans_unlocked()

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
                        "扫描完成：未发现待迁移域名，"
                        f"{len(self.account_errors)} 个账号读取失败",
                    )
                else:
                    self.status = "done"
                    self.finished_at = now_iso
                    self._append_event_unlocked(
                        "success", "扫描完成：未发现待迁移域名"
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
                f"扫描完成：发现 {len(self.items)} 个待迁移域名，等待确认{suffix}",
            )

    # ---- 确认与重试 ----

    def prepare_delete(self, targets: list[tuple[str, str]]) -> int:
        """校验确认目标并把选中项入队；未选项记为 skipped。"""
        if not targets:
            raise InvalidInputError("请选择要移除的域名")
        normalized: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for account, zone_id in targets:
            account_name = str(account or "").strip()
            zone_id_text = str(zone_id or "").strip()
            if not account_name and not zone_id_text:
                continue
            key = (account_name, zone_id_text)
            if key not in seen:
                seen.add(key)
                normalized.append(key)
        if not normalized:
            raise InvalidInputError("请选择要移除的域名")

        with self._lock:
            if self.status != "awaiting_confirm":
                raise StateConflictError("任务当前状态不能确认删除")
            available = {
                (str(item["account"]), str(item["zone_id"])): item
                for item in self.items
                if item["status"] == "available"
            }
            for account_name, zone_id_text in normalized:
                if not account_name or not zone_id_text:
                    raise InvalidInputError(
                        f"目标不在本次移除列表中: {account_name or '—'}/{zone_id_text or '—'}"
                    )
                if (account_name, zone_id_text) not in available:
                    raise InvalidInputError(
                        f"目标不在本次移除列表中: {account_name}/{zone_id_text}"
                    )

            chosen = set(normalized)
            now_iso = utc_now()
            unselected = 0
            selected = 0
            self._audit_accounts = []
            self._audit_indices = set()
            for item in self.items:
                if item["status"] != "available":
                    continue
                key = (str(item["account"]), str(item["zone_id"]))
                if key in chosen:
                    self._reset_item_for_round_unlocked(item)
                    item["status"] = "queued"
                    selected += 1
                    if item["account"] not in self._audit_accounts:
                        self._audit_accounts.append(str(item["account"]))
                    self._audit_indices.add(int(item["index"]))
                else:
                    item["status"] = "skipped"
                    item["message"] = "未选择，不删除"
                    item["error_kind"] = ""
                    item["retryable"] = False
                    item["finished_at"] = now_iso
                    item["elapsed_ms"] = 0
                    unselected += 1
            if selected <= 0:
                raise StateConflictError("任务当前状态不能确认删除")

            self.status = "deleting"
            self.error = ""
            self.finished_at = ""
            self.run_seq += 1
            self._run_started_mono = time.monotonic()
            if unselected > 0:
                self._append_event_unlocked(
                    "info", f"未选择 {unselected} 个域名，保持不删除"
                )
            self._append_event_unlocked(
                "info", f"已确认移除 {selected} 个域名，开始删除前复核状态"
            )
            return selected

    def prepare_retry(self) -> int:
        """只把可重试失败项重新入队并进入删除阶段。"""
        with self._lock:
            if self.status not in TERMINAL_STATUSES:
                raise StateConflictError("任务当前状态不能重试")
            targets = [
                item
                for item in self.items
                if item["status"] == "error" and bool(item["retryable"])
            ]
            if not targets:
                raise StateConflictError("没有可重试的失败项")
            self._audit_accounts = []
            self._audit_indices = set()
            for item in targets:
                self._reset_item_for_round_unlocked(item)
                item["status"] = "queued"
                if item["account"] not in self._audit_accounts:
                    self._audit_accounts.append(str(item["account"]))
                self._audit_indices.add(int(item["index"]))
            self.status = "deleting"
            self.error = ""
            self.finished_at = ""
            self.run_seq += 1
            self._stop_event = Event()
            self._run_started_mono = time.monotonic()
            self._append_event_unlocked(
                "info",
                f"重试 {len(targets)} 个可重试失败项，开始删除前复核状态",
            )
            return len(targets)

    def _reset_item_for_round_unlocked(self, item: dict[str, Any]) -> None:
        item["message"] = ""
        item["retryable"] = False
        item["error_kind"] = ""
        item["attempts"] = 0
        item["retry_delay"] = 0.0
        item["retry_until"] = ""
        item["retry_kind"] = ""
        item["started_at"] = ""
        item["finished_at"] = ""
        item["elapsed_ms"] = 0
        item["_started_mono"] = 0.0

    # ---- 逐项状态迁移 ----

    def queued_targets(self) -> list[tuple[int, str, str, str]]:
        """返回当前待删除项 (index, account, zone, zone_id)，按发现顺序。"""
        with self._lock:
            return [
                (
                    int(item["index"]),
                    str(item["account"]),
                    str(item["zone"]),
                    str(item["zone_id"]),
                )
                for item in self.items
                if item["status"] == "queued"
            ]

    def any_removed(self, indices: list[int]) -> bool:
        """指定项中是否存在已移除项，用于决定是否失效账号缓存。"""
        with self._lock:
            return any(
                0 <= index < len(self.items)
                and self.items[index]["status"] == "removed"
                for index in indices
            )

    def mark_in_flight(self, index: int) -> bool:
        with self._lock:
            if self._stop_event.is_set():
                return False
            if index < 0 or index >= len(self.items):
                return False
            item = self.items[index]
            if item["status"] != "queued":
                return False
            item["status"] = "in_flight"
            item["message"] = ""
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["started_at"] = utc_now()
            item["finished_at"] = ""
            item["elapsed_ms"] = 0
            item["_started_mono"] = time.monotonic()
            return True

    def note_retry(
        self,
        index: int | None,
        *,
        kind: str,
        delay: float,
        attempt: int,
        max_attempts: int,
        account: str = "",
    ) -> None:
        """记录一次引擎自动重试；index 为空表示账号级请求。"""
        kind = kind if kind in RETRY_LABELS else "server_error"
        label = RETRY_LABELS[kind]
        wait = max(0.0, float(delay))
        attempt = max(1, int(attempt))
        max_attempts = max(attempt, int(max_attempts))
        with self._lock:
            if index is not None and 0 <= index < len(self.items):
                item = self.items[index]
                if item["status"] in ITEM_ACTIVE_STATUSES:
                    item["status"] = "retrying"
                    item["attempts"] = max(int(item["attempts"]), attempt)
                    item["retry_delay"] = wait
                    item["retry_until"] = iso_after(wait)
                    item["retry_kind"] = kind
                    item["message"] = (
                        f"{label}：{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）"
                    )
                    self._append_event_unlocked(
                        "warning",
                        f"{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
                        account=str(item["account"]),
                        zone=str(item["zone"]),
                    )
                    return
            prefix = "读取账号域名时" if index is None else ""
            self._append_event_unlocked(
                "warning",
                f"{prefix}{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
                account=account or self.current_account,
            )

    def mark_removed(self, index: int) -> None:
        with self._lock:
            item = self.items[index]
            elapsed = self._elapsed_since_started_unlocked(item)
            attempts = int(item["attempts"])
            message = (
                f"已移除（重试 {attempts} 次后成功）"
                if attempts > 0
                else "已移除"
            )
            item["status"] = "removed"
            item["message"] = message
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            self._append_event_unlocked(
                "success",
                f"已移除（Zone {item['zone_id']}）",
                account=str(item["account"]),
                zone=str(item["zone"]),
            )

    def mark_skipped(
        self,
        index: int,
        message: str,
        *,
        zone_status: str = "",
    ) -> None:
        with self._lock:
            item = self.items[index]
            elapsed = self._elapsed_since_started_unlocked(item)
            raw = (str(message or "").strip() or "已跳过")[:MAX_ERROR_CHARS]
            if zone_status:
                item["zone_status"] = zone_status
            item["status"] = "skipped"
            item["message"] = raw
            item["error_kind"] = ""
            item["retryable"] = False
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            self._append_event_unlocked(
                "warning",
                f"已跳过：{raw}",
                account=str(item["account"]),
                zone=str(item["zone"]),
            )

    def mark_error(
        self,
        index: int,
        message: str,
        error_kind: str,
        retryable: bool,
    ) -> None:
        with self._lock:
            item = self.items[index]
            elapsed = self._elapsed_since_started_unlocked(item)
            raw = (str(message or "").strip() or "移除失败")[:MAX_ERROR_CHARS]
            item["status"] = "error"
            item["message"] = raw
            item["error_kind"] = error_kind
            item["retryable"] = bool(retryable)
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            label = ERROR_KIND_LABELS.get(error_kind, "需人工处理")
            self._append_event_unlocked(
                "error",
                f"移除失败（{label}）：{raw}",
                account=str(item["account"]),
                zone=str(item["zone"]),
            )

    def mark_cancelled(
        self,
        index: int,
        message: str = "已取消：请求未完成",
        *,
        emit_event: bool = True,
    ) -> None:
        with self._lock:
            item = self.items[index]
            elapsed = self._elapsed_since_started_unlocked(item)
            item["status"] = "cancelled"
            item["message"] = message
            item["error_kind"] = ""
            item["retryable"] = False
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            if emit_event:
                self._append_event_unlocked(
                    "warning",
                    message,
                    account=str(item["account"]),
                    zone=str(item["zone"]),
                )

    @staticmethod
    def _elapsed_since_started_unlocked(item: dict[str, Any]) -> int:
        started = float(item.get("_started_mono") or 0.0)
        if started <= 0:
            return 0
        return max(0, int((time.monotonic() - started) * 1000))

    # ---- 取消 ----

    def request_cancel(self) -> bool:
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return False
            if self.status == "awaiting_confirm":
                now_iso = utc_now()
                for item in self.items:
                    if item["status"] == "available":
                        item["status"] = "cancelled"
                        item["message"] = "任务已取消，未执行"
                        item["error_kind"] = ""
                        item["retryable"] = False
                        item["finished_at"] = now_iso
                        item["elapsed_ms"] = 0
                self._stop_event.set()
                self.status = "cancelled"
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "warning", "任务已取消：未执行任何删除"
                )
                return True
            if self.status == "cancelling":
                return True
            if self.status in {"pending", "scanning", "deleting"}:
                self._stop_event.set()
                self.status = "cancelling"
                self._append_event_unlocked(
                    "warning",
                    "已请求取消，等待进行中的请求返回；已移除的域名不会恢复",
                )
                return True
            return False

    # ---- 收尾 ----

    def _accumulate_elapsed_unlocked(self) -> None:
        if self._run_started_mono:
            self._elapsed_base_ms += max(
                0, int((time.monotonic() - self._run_started_mono) * 1000)
            )
            self._run_started_mono = 0.0

    def finish(self, *, cancelled: bool = False, fatal_error: str = "") -> dict[str, Any]:
        """删除阶段收敛终态并返回摘要；可重复调用时保持幂等。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return {
                    "task_id": self.id,
                    "run_seq": self.run_seq,
                    "status": self.status,
                    **self._counts_unlocked(),
                }

            self._accumulate_elapsed_unlocked()
            self.current_account = ""
            now_iso = utc_now()
            stopping = cancelled or self._stop_event.is_set()

            if stopping:
                for item in self.items:
                    if item["status"] in {"queued", "available"}:
                        item["status"] = "cancelled"
                        item["message"] = "任务已取消，未执行"
                        item["error_kind"] = ""
                        item["retryable"] = False
                        item["retry_delay"] = 0.0
                        item["retry_until"] = ""
                        item["retry_kind"] = ""
                        item["started_at"] = ""
                        item["finished_at"] = now_iso
                        item["elapsed_ms"] = 0
                    elif item["status"] in ITEM_ACTIVE_STATUSES:
                        elapsed = self._elapsed_since_started_unlocked(item)
                        item["status"] = "cancelled"
                        item["message"] = "已取消：请求未完成"
                        item["error_kind"] = ""
                        item["retryable"] = False
                        item["retry_delay"] = 0.0
                        item["retry_until"] = ""
                        item["retry_kind"] = ""
                        item["finished_at"] = now_iso
                        item["elapsed_ms"] = elapsed
                        item["_started_mono"] = 0.0

            counts = self._counts_unlocked()
            removed = counts["removed"]
            skipped = counts["skipped"]
            failed = counts["failed"]
            cancelled_count = counts["cancelled"]
            retryable_failed = counts["retryable_failed"]
            scan_failed = len(self.account_errors)

            if stopping:
                self.status = "cancelled"
                self.error = ""
                level = "warning"
                message = (
                    f"任务已取消：已移除 {removed}，跳过 {skipped}，失败 {failed}，"
                    f"已取消 {cancelled_count}；已移除的域名不会恢复"
                )
            elif fatal_error:
                self.error = str(fatal_error)[:MAX_ERROR_CHARS]
                self.status = "partial" if (removed + skipped) > 0 else "failed"
                level = "error"
                message = (
                    f"任务失败：{self.error}（已移除 {removed}，跳过 {skipped}，"
                    f"失败 {failed}，已取消 {cancelled_count}）"
                )
            elif failed == 0 and scan_failed == 0:
                self.status = "done"
                level = "success"
                if removed > 0:
                    message = f"移除完成：已移除 {removed}，跳过 {skipped}"
                else:
                    message = f"移除完成：没有域名被移除（跳过 {skipped}）"
            elif (removed + skipped) > 0:
                self.status = "partial"
                level = "warning"
                suffix = f"，另有 {scan_failed} 个账号扫描失败" if scan_failed else ""
                message = (
                    f"移除部分完成：已移除 {removed}，跳过 {skipped}，"
                    f"失败 {failed}（其中 {retryable_failed} 项可重试）{suffix}"
                )
            else:
                self.status = "failed"
                level = "error"
                suffix = f"，另有 {scan_failed} 个账号扫描失败" if scan_failed else ""
                message = (
                    f"移除失败：已移除 0，跳过 0，失败 {failed}"
                    f"（其中 {retryable_failed} 项可重试）{suffix}"
                )

            self.finished_at = now_iso
            self._append_event_unlocked(level, message)
            return {
                "task_id": self.id,
                "run_seq": self.run_seq,
                "status": self.status,
                **counts,
            }

    def audit_summaries(self) -> list[dict[str, Any]]:
        """返回有选中/重试目标的账号级审计摘要。"""
        with self._lock:
            rows: list[dict[str, Any]] = []
            for account in self._audit_accounts:
                counts = {"removed": 0, "skipped": 0, "failed": 0, "cancelled": 0}
                for item in self.items:
                    if (
                        item["account"] != account
                        or int(item["index"]) not in self._audit_indices
                    ):
                        continue
                    status = item["status"]
                    if status == "removed":
                        counts["removed"] += 1
                    elif status == "skipped":
                        counts["skipped"] += 1
                    elif status == "error":
                        counts["failed"] += 1
                    elif status == "cancelled":
                        counts["cancelled"] += 1
                rows.append(
                    {
                        "account": account,
                        "task_id": self.id,
                        "run_seq": self.run_seq,
                        "status": self.status,
                        **counts,
                    }
                )
            return rows

    def _counts_unlocked(self) -> dict[str, Any]:
        available = queued = removed = skipped = failed = cancelled = 0
        retrying = retryable_failed = 0
        in_flight: list[str] = []
        for item in self.items:
            status = item["status"]
            if status == "available":
                available += 1
            elif status == "queued":
                queued += 1
            elif status == "removed":
                removed += 1
            elif status == "skipped":
                skipped += 1
            elif status == "error":
                failed += 1
                if item["retryable"]:
                    retryable_failed += 1
            elif status == "cancelled":
                cancelled += 1
            elif status in ITEM_ACTIVE_STATUSES:
                in_flight.append(f"{item['account']}/{item['zone']}")
                if status == "retrying":
                    retrying += 1
        return {
            "available": available,
            "queued": queued,
            "removed": removed,
            "skipped": skipped,
            "failed": failed,
            "cancelled": cancelled,
            "retryable_failed": retryable_failed,
            "retrying": retrying,
            "in_flight": in_flight,
            "processed": removed + skipped + failed + cancelled,
        }

    # ---- 快照 ----

    def snapshot(self) -> dict[str, Any]:
        """线程安全地输出公开契约快照。"""
        with self._lock:
            now_mono = time.monotonic()
            counts = self._counts_unlocked()
            elapsed_ms = self._elapsed_base_ms
            if self._run_started_mono:
                elapsed_ms += max(
                    0, int((now_mono - self._run_started_mono) * 1000)
                )

            items: list[dict[str, Any]] = []
            for item in self.items:
                data: dict[str, Any] = {}
                for key, value in item.items():
                    if key.startswith("_"):
                        continue
                    data[key] = list(value) if isinstance(value, list) else value
                if item["status"] in ITEM_ACTIVE_STATUSES and item["_started_mono"]:
                    data["elapsed_ms"] = self._elapsed_since_started_unlocked(item)
                items.append(data)

            account_scans: list[dict[str, Any]] = []
            for row in self.account_scans:
                data = {}
                for key, value in row.items():
                    if key.startswith("_"):
                        continue
                    data[key] = value
                if row["status"] == "scanning" and row["_started_mono"]:
                    started = float(row["_started_mono"])
                    data["elapsed_ms"] = max(0, int((now_mono - started) * 1000))
                account_scans.append(data)

            terminal = self.status in TERMINAL_STATUSES
            return {
                "task_id": self.id,
                "status": self.status,
                "scope": self.scope,
                "account": self.account,
                "params": self.params,
                "accounts_total": int(self.accounts_total),
                "accounts_scanned": int(self.accounts_scanned),
                "current_account": self.current_account,
                "total": len(self.items),
                **counts,
                "can_confirm": self.status == "awaiting_confirm"
                and counts["available"] > 0,
                "can_cancel": self.status
                in {"pending", "scanning", "awaiting_confirm", "deleting"},
                "can_retry": terminal
                and any(
                    item["status"] == "error" and bool(item["retryable"])
                    for item in self.items
                ),
                "items": items,
                "account_scans": account_scans,
                "account_errors": [dict(row) for row in self.account_errors],
                "events": [dict(event) for event in self.events],
                "error": self.error,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": max(0, elapsed_ms),
                "run_seq": self.run_seq,
            }
