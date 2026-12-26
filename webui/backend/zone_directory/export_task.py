# -*- coding: utf-8 -*-
"""在线详细导出任务状态机：账号发现、逐项读取、取消、重试与快照。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from threading import Event, RLock
from typing import Any, Optional

from ..errors import InvalidInputError, StateConflictError
from . import csv_export
from .contracts import (
    EXPORT_WORKERS,
    INTERVAL,
    MAX_EVENTS,
    MAX_EXPORT_SELECTED,
    MAX_RETRIES,
    ZoneExportTaskCreate,
)
from .refresh_task import (
    ERROR_KIND_LABELS,
    RETRY_LABELS,
    account_name_of,
    iso_after,
    utc_now,
)

ACTIVE_STATUSES = frozenset(
    {"pending", "discovering", "running", "cancelling"}
)
TERMINAL_STATUSES = frozenset({"done", "partial", "failed", "cancelled"})
MAX_CHARS = 500


def prepare_export_targets(
    accounts: list[dict[str, Any]],
    payload: ZoneExportTaskCreate | Any,
    *,
    limit: int = MAX_EXPORT_SELECTED,
    label: str = "在线导出",
) -> list[tuple[str, str]]:
    """校验所选导出目标并返回按请求顺序排列的 (account, zone_id)。"""
    raw_items = list(getattr(payload, "items", None) or [])
    if not raw_items:
        raise InvalidInputError("至少选择一个要导出的域名")
    if len(raw_items) > limit:
        raise InvalidInputError(
            f"单次最多{label} {limit} 个域名，请分批提交"
        )
    known = {account_name_of(account) for account in accounts}
    targets: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    unknown: list[str] = []
    for position, target in enumerate(raw_items):
        account = str(target.account or "").strip()
        zone_id = str(target.zone_id or "").strip()
        if not account or not zone_id:
            raise InvalidInputError(f"第 {position + 1} 项缺少账号或 Zone ID")
        if account not in known:
            if account not in unknown:
                unknown.append(account)
            continue
        key = (account, zone_id)
        if key in seen:
            raise InvalidInputError(
                f"存在重复的导出目标: {account}/{zone_id}"
            )
        seen.add(key)
        targets.append(key)
    if unknown:
        raise InvalidInputError(f"未知账号: {unknown}")
    return targets


def _new_account(name: str) -> dict[str, Any]:
    return {
        "account": name,
        "status": "pending",
        "zones_total": 0,
        "error": "",
        "error_kind": "",
        "retryable": False,
        "attempts": 0,
        "retry_delay": 0.0,
        "retry_until": "",
        "retry_kind": "",
        "started_at": "",
        "finished_at": "",
        "elapsed_ms": 0,
        "_started_mono": 0.0,
        "_item_index": None,
        "_import_pending": False,
        "_zones": [],
    }


def _new_item(
    index: int,
    account: str,
    zone_id: str,
    zone_name: str,
    *,
    kind: str = "zone",
) -> dict[str, Any]:
    return {
        "index": index,
        "account": account,
        "zone_id": zone_id,
        "zone": zone_name,
        "kind": kind,
        "status": "pending",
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
        "synced_at": "",
        "_started_mono": 0.0,
        "_row": None,
        "_seed": None,
    }


def _reset_progress_fields(row: dict[str, Any]) -> None:
    row["message"] = ""
    row["retryable"] = False
    row["error_kind"] = ""
    row["attempts"] = 0
    row["retry_delay"] = 0.0
    row["retry_until"] = ""
    row["retry_kind"] = ""
    row["started_at"] = ""
    row["finished_at"] = ""
    row["elapsed_ms"] = 0
    row["_started_mono"] = 0.0


@dataclass
class ZoneExportTask:
    """一次在线详细导出任务的可轮询状态。"""

    id: str
    scope: str = "all"
    account_names: list[str] = field(default_factory=list)
    account_emails: dict[str, str] = field(default_factory=dict)
    targets: list[tuple[str, str, str]] = field(default_factory=list)
    workers: int = EXPORT_WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES
    accounts: list[dict[str, Any]] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    run_seq: int = 1
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    exported_at: str = ""
    filename: str = ""
    _elapsed_base_ms: int = 0
    _run_started_mono: float = 0.0
    _stop_event: Event = field(default_factory=Event)
    _lock: RLock = field(default_factory=RLock)

    def __post_init__(self) -> None:
        if self.scope == "all":
            if not self.accounts:
                self.accounts = [
                    _new_account(name) for name in self.account_names
                ]
        else:
            if not self.items and self.targets:
                self.items = [
                    _new_item(index, account, zone_id, zone_name)
                    for index, (account, zone_id, zone_name) in enumerate(
                        self.targets
                    )
                ]

    # ---- 只读状态 ----

    @property
    def stop_event(self) -> Event:
        return self._stop_event

    @property
    def params(self) -> dict[str, Any]:
        return {
            "workers": int(self.workers),
            "interval": float(self.interval),
            "max_retries": int(self.max_retries),
        }

    def is_terminal(self) -> bool:
        with self._lock:
            return self.status in TERMINAL_STATUSES

    def is_active(self) -> bool:
        with self._lock:
            return self.status in ACTIVE_STATUSES

    def stop_requested(self) -> bool:
        return self._stop_event.is_set()

    def pending_account_names(self) -> list[str]:
        with self._lock:
            return [
                str(row["account"])
                for row in self.accounts
                if row["status"] == "pending"
            ]

    def pending_item_targets(self) -> list[tuple[int, str, str]]:
        with self._lock:
            return [
                (
                    int(item["index"]),
                    str(item["account"]),
                    str(item["zone_id"]),
                )
                for item in self.items
                if item["kind"] == "zone" and item["status"] == "pending"
            ]

    def item_seed(self, index: int) -> Optional[dict[str, Any]]:
        with self._lock:
            if 0 <= index < len(self.items):
                seed = self.items[index].get("_seed")
                if isinstance(seed, dict):
                    return dict(seed)
            return None

    def item_zone_name(self, index: int) -> str:
        with self._lock:
            if 0 <= index < len(self.items):
                return str(self.items[index].get("zone") or "")
            return ""

    def _find_account_unlocked(self, account: str) -> Optional[dict[str, Any]]:
        for row in self.accounts:
            if str(row["account"]) == account:
                return row
        return None

    # ---- 事件 ----

    def _append_event_unlocked(
        self,
        level: str,
        message: str,
        *,
        account: str = "",
        zone_id: str = "",
    ) -> None:
        self.events.append(
            {
                "ts": utc_now(),
                "level": level,
                "account": account,
                "zone_id": zone_id,
                "message": message,
            }
        )
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def append_event(
        self,
        level: str,
        message: str,
        *,
        account: str = "",
        zone_id: str = "",
    ) -> None:
        with self._lock:
            self._append_event_unlocked(
                level, message, account=account, zone_id=zone_id
            )

    # ---- 生命周期 ----

    def start(self) -> None:
        """pending -> discovering / running；已请求取消时保持取消中。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            if self._stop_event.is_set() or self.status == "cancelling":
                self.status = "cancelling"
                return
            self.started_at = utc_now()
            self.finished_at = ""
            self.exported_at = ""
            self.filename = ""
            self._elapsed_base_ms = 0
            self._run_started_mono = time.monotonic()
            pending_accounts = [
                row for row in self.accounts if row["status"] == "pending"
            ]
            if pending_accounts:
                self.status = "discovering"
                concurrency = max(
                    1, min(int(self.workers), len(pending_accounts))
                )
                self._append_event_unlocked(
                    "info",
                    f"开始读取 {len(pending_accounts)} 个账号的域名列表"
                    f"（并发 {concurrency}）",
                )
                return
            pending_items = [
                item
                for item in self.items
                if item["kind"] == "zone" and item["status"] == "pending"
            ]
            self.status = "running"
            concurrency = max(1, min(int(self.workers), max(1, len(pending_items))))
            self._append_event_unlocked(
                "info",
                f"开始导出 {len(pending_items)} 个域名（并发 {concurrency}）",
            )

    def begin_running_phase(self) -> bool:
        """账号发现结束，discovering -> running。"""
        with self._lock:
            if self._stop_event.is_set() or self.status != "discovering":
                return False
            self.status = "running"
            pending_items = [
                item
                for item in self.items
                if item["kind"] == "zone" and item["status"] == "pending"
            ]
            self._append_event_unlocked(
                "info",
                f"域名列表读取完成：开始导出 {len(pending_items)} 个域名",
            )
            return True

    def finalize_discovery(self) -> int:
        """按账号顺序生成本轮域名条目与账号错误条目，保持序号稳定。"""
        with self._lock:
            if self.status != "discovering":
                return 0
            added = 0
            for row in self.accounts:
                import_pending = bool(row.pop("_import_pending", False))
                seeds = row.pop("_zones", []) or []
                account = str(row["account"])
                if row["status"] == "done" and import_pending:
                    for seed in seeds:
                        if not isinstance(seed, dict):
                            continue
                        zone_id = str(seed.get("id") or "").strip()
                        name = str(seed.get("name") or "").strip()
                        if not zone_id or not name:
                            continue
                        item = _new_item(
                            len(self.items),
                            account,
                            zone_id,
                            name,
                        )
                        item["_seed"] = seed
                        self.items.append(item)
                        added += 1
                    continue
                if row["status"] != "error":
                    continue
                item_index = row.get("_item_index")
                if item_index is not None and 0 <= int(item_index) < len(self.items):
                    item = self.items[int(item_index)]
                else:
                    item = _new_item(len(self.items), account, "", "", kind="account")
                    item["index"] = len(self.items)
                    self.items.append(item)
                    row["_item_index"] = item["index"]
                raw = str(row.get("error") or "读取域名列表失败")
                item_message = f"读取账号域名列表失败: {raw}"
                item["status"] = "error"
                item["message"] = item_message
                item["retryable"] = bool(row["retryable"])
                item["error_kind"] = str(row["error_kind"])
                item["attempts"] = int(row["attempts"])
                item["retry_delay"] = 0.0
                item["retry_until"] = ""
                item["retry_kind"] = ""
                item["started_at"] = str(row["started_at"])
                item["finished_at"] = str(row["finished_at"])
                item["elapsed_ms"] = int(row["elapsed_ms"])
                item["synced_at"] = str(row["finished_at"])
                item["_started_mono"] = 0.0
                item["_row"] = csv_export.online_error_row(
                    {"name": account, "email": self.account_emails.get(account, "")},
                    zone_id="",
                    zone_name="",
                    error=item_message,
                    synced_at=str(row["finished_at"]),
                )
            if added:
                self._append_event_unlocked(
                    "info", f"账号域名列表解析完成：新增 {added} 个待导出域名"
                )
            return added

    def prepare_retry(self) -> int:
        """只重置可重试失败项为 pending，递增 run_seq 并进入新一轮。"""
        with self._lock:
            if self.status not in TERMINAL_STATUSES:
                raise StateConflictError("导出任务已在进行中，不能重试")
            targets = [
                item
                for item in self.items
                if item["status"] == "error" and bool(item["retryable"])
            ]
            if not targets:
                raise StateConflictError("没有可重试的失败项")
            for item in targets:
                _reset_progress_fields(item)
                item["status"] = "pending"
                item["synced_at"] = ""
                item["_row"] = None
                if item["kind"] == "account":
                    row = self._find_account_unlocked(str(item["account"]))
                    if row is not None:
                        _reset_progress_fields(row)
                        row["status"] = "pending"
                        row["error"] = ""
                        row["zones_total"] = 0
                        row["_import_pending"] = False
                        row["_zones"] = []
            self.status = "pending"
            self.error = ""
            self.started_at = ""
            self.finished_at = ""
            self.exported_at = ""
            self.filename = ""
            self._elapsed_base_ms = 0
            self._run_started_mono = 0.0
            self.run_seq += 1
            self._stop_event = Event()
            self._append_event_unlocked(
                "info",
                f"重试 {len(targets)} 个可重试失败项（第 {self.run_seq} 轮）",
            )
            return len(targets)

    # ---- 账号发现状态迁移 ----

    @staticmethod
    def _elapsed_since_started_unlocked(row: dict[str, Any]) -> int:
        started = float(row.get("_started_mono") or 0.0)
        if started <= 0:
            return 0
        return max(0, int((time.monotonic() - started) * 1000))

    def begin_account(self, account: str) -> bool:
        with self._lock:
            if self._stop_event.is_set() or self.status != "discovering":
                return False
            row = self._find_account_unlocked(account)
            if row is None or row["status"] != "pending":
                return False
            _reset_progress_fields(row)
            row["status"] = "discovering"
            row["error"] = ""
            row["zones_total"] = 0
            row["started_at"] = utc_now()
            row["_started_mono"] = time.monotonic()
            row["_import_pending"] = False
            row["_zones"] = []
            self._append_event_unlocked(
                "info", f"开始读取账号 {account} 的域名列表", account=account
            )
            return True

    def note_account_retry(
        self,
        account: str,
        *,
        kind: str,
        delay: float,
        attempt: int,
        max_attempts: int,
    ) -> None:
        kind = kind if kind in RETRY_LABELS else "server_error"
        label = RETRY_LABELS[kind]
        wait = max(0.0, float(delay))
        attempt = max(1, int(attempt))
        max_attempts = max(attempt, int(max_attempts))
        with self._lock:
            row = self._find_account_unlocked(account)
            if row is not None:
                if row["status"] != "discovering":
                    return
                row["attempts"] = max(int(row["attempts"]), attempt)
                row["retry_delay"] = wait
                row["retry_until"] = iso_after(wait)
                row["retry_kind"] = kind
            self._append_event_unlocked(
                "warning",
                f"{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
                account=account,
            )

    def finish_account_success(
        self, account: str, zones: list[dict[str, Any]]
    ) -> None:
        with self._lock:
            row = self._find_account_unlocked(account)
            if row is None or row["status"] != "discovering":
                return
            elapsed = self._elapsed_since_started_unlocked(row)
            now = utc_now()
            row["status"] = "done"
            row["zones_total"] = len(zones)
            row["error"] = ""
            row["error_kind"] = ""
            row["retryable"] = False
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["finished_at"] = now
            row["elapsed_ms"] = elapsed
            row["_started_mono"] = 0.0
            row["_import_pending"] = True
            row["_zones"] = list(zones)
            item_index = row.get("_item_index")
            if item_index is not None and 0 <= int(item_index) < len(self.items):
                item = self.items[int(item_index)]
                if item["kind"] == "account":
                    item["zone"] = ""
                    item["status"] = "done"
                    item["message"] = (
                        f"账号读取已恢复：发现 {len(zones)} 个域名"
                    )
                    item["retryable"] = False
                    item["error_kind"] = ""
                    item["attempts"] = int(row["attempts"])
                    item["retry_delay"] = 0.0
                    item["retry_until"] = ""
                    item["retry_kind"] = ""
                    item["finished_at"] = now
                    item["elapsed_ms"] = elapsed
                    item["synced_at"] = now
                    item["_started_mono"] = 0.0
                    item["_row"] = None
            self._append_event_unlocked(
                "success",
                f"读取账号 {account} 完成：{len(zones)} 个域名",
                account=account,
            )

    def finish_account_error(
        self,
        account: str,
        message: str,
        error_kind: str,
        retryable: bool,
    ) -> None:
        with self._lock:
            row = self._find_account_unlocked(account)
            if row is None or row["status"] != "discovering":
                return
            elapsed = self._elapsed_since_started_unlocked(row)
            now = utc_now()
            raw = (str(message or "").strip() or "读取域名列表失败")[
                :MAX_CHARS
            ]
            row["status"] = "error"
            row["zones_total"] = 0
            row["error"] = raw
            row["error_kind"] = error_kind
            row["retryable"] = bool(retryable)
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["finished_at"] = now
            row["elapsed_ms"] = elapsed
            row["_started_mono"] = 0.0
            row["_import_pending"] = False
            row["_zones"] = []
            label = ERROR_KIND_LABELS.get(error_kind, "需人工处理")
            self._append_event_unlocked(
                "error",
                f"读取账号 {account} 域名列表失败（{label}）：{raw}",
                account=account,
            )

    # ---- 条目状态迁移 ----

    def begin_item(self, index: int) -> bool:
        with self._lock:
            if self._stop_event.is_set() or self.status != "running":
                return False
            if index < 0 or index >= len(self.items):
                return False
            item = self.items[index]
            if item["kind"] != "zone" or item["status"] != "pending":
                return False
            item["status"] = "running"
            item["message"] = ""
            item["retryable"] = False
            item["error_kind"] = ""
            item["attempts"] = 0
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["started_at"] = utc_now()
            item["finished_at"] = ""
            item["elapsed_ms"] = 0
            item["synced_at"] = ""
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
        zone_id: str = "",
    ) -> None:
        kind = kind if kind in RETRY_LABELS else "server_error"
        label = RETRY_LABELS[kind]
        wait = max(0.0, float(delay))
        attempt = max(1, int(attempt))
        max_attempts = max(attempt, int(max_attempts))
        with self._lock:
            if index is not None and 0 <= index < len(self.items):
                item = self.items[index]
                if item["status"] != "running":
                    return
                item["attempts"] = max(int(item["attempts"]), attempt)
                item["retry_delay"] = wait
                item["retry_until"] = iso_after(wait)
                item["retry_kind"] = kind
                item["message"] = (
                    f"{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）"
                )
                self._append_event_unlocked(
                    "warning",
                    f"{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
                    account=str(item["account"]),
                    zone_id=str(item["zone_id"]),
                )
                return
            self._append_event_unlocked(
                "warning",
                f"{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
                account=account,
                zone_id=zone_id,
            )

    def mark_done(
        self,
        index: int,
        *,
        row: dict[str, Any],
        synced_at: str,
        zone_name: str = "",
        warning: str = "",
        message: str = "",
    ) -> None:
        with self._lock:
            item = self.items[index]
            if item["status"] != "running":
                return
            elapsed = self._elapsed_since_started_unlocked(item)
            if zone_name:
                item["zone"] = zone_name
            attempts = int(item["attempts"])
            base_message = message or (
                f"已读取域名信息（重试 {attempts} 次后成功）"
                if attempts > 0
                else "已读取域名信息"
            )
            if warning:
                base_message = f"{base_message}；邮箱转发读取失败：{warning}"
            item["status"] = "done"
            item["message"] = base_message
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["synced_at"] = synced_at or item["finished_at"]
            item["_started_mono"] = 0.0
            item["_row"] = dict(row)
            name = str(item["zone"] or item["zone_id"])
            if warning:
                self._append_event_unlocked(
                    "warning",
                    f"导出完成：{name}（邮箱转发读取失败：{warning}）",
                    account=str(item["account"]),
                    zone_id=str(item["zone_id"]),
                )
            else:
                status_text = str(row.get("status") or "未知")
                self._append_event_unlocked(
                    "success",
                    f"导出完成：{name}（状态 {status_text}）",
                    account=str(item["account"]),
                    zone_id=str(item["zone_id"]),
                )

    def mark_error(
        self,
        index: int,
        message: str,
        error_kind: str,
        retryable: bool,
        *,
        zone_name: str = "",
        row: Optional[dict[str, Any]] = None,
        synced_at: str = "",
    ) -> None:
        with self._lock:
            item = self.items[index]
            if item["status"] != "running":
                return
            elapsed = self._elapsed_since_started_unlocked(item)
            raw = (str(message or "").strip() or "导出域名信息失败")[
                :MAX_CHARS
            ]
            if zone_name:
                item["zone"] = zone_name
            item["status"] = "error"
            item["message"] = raw
            item["error_kind"] = error_kind
            item["retryable"] = bool(retryable)
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["synced_at"] = synced_at or item["finished_at"]
            item["_started_mono"] = 0.0
            item["_row"] = dict(row) if isinstance(row, dict) else None
            label = ERROR_KIND_LABELS.get(error_kind, "需人工处理")
            self._append_event_unlocked(
                "error",
                f"导出失败（{label}）：{raw}",
                account=str(item["account"]),
                zone_id=str(item["zone_id"]),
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
            if item["status"] not in {"pending", "running"}:
                return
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
            item["synced_at"] = ""
            item["_started_mono"] = 0.0
            item["_row"] = None
            if emit_event:
                self._append_event_unlocked(
                    "warning",
                    message,
                    account=str(item["account"]),
                    zone_id=str(item["zone_id"]),
                )

    # ---- 取消与收尾 ----

    def request_cancel(self) -> bool:
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return False
            if self.status == "cancelling":
                return True
            if self.status in {"pending", "discovering", "running"}:
                self._stop_event.set()
                self.status = "cancelling"
                self._append_event_unlocked(
                    "warning", "已请求取消导出任务，等待进行中的请求返回"
                )
                return True
            return False

    def _accumulate_elapsed_unlocked(self) -> None:
        if self._run_started_mono:
            self._elapsed_base_ms += max(
                0, int((time.monotonic() - self._run_started_mono) * 1000)
            )
            self._run_started_mono = 0.0

    def _cancel_unfinished_unlocked(
        self, *, pending_message: str, active_message: str
    ) -> None:
        now_iso = utc_now()
        for row in self.accounts:
            status = row["status"]
            if status == "pending":
                row["status"] = "cancelled"
                row["error"] = ""
                row["error_kind"] = ""
                row["retryable"] = False
                row["retry_delay"] = 0.0
                row["retry_until"] = ""
                row["retry_kind"] = ""
                row["finished_at"] = now_iso
                row["elapsed_ms"] = 0
                row["zones_total"] = 0
                row["_started_mono"] = 0.0
            elif status == "discovering":
                elapsed = self._elapsed_since_started_unlocked(row)
                row["status"] = "cancelled"
                row["error"] = ""
                row["error_kind"] = ""
                row["retryable"] = False
                row["retry_delay"] = 0.0
                row["retry_until"] = ""
                row["retry_kind"] = ""
                row["finished_at"] = now_iso
                row["elapsed_ms"] = elapsed
                row["zones_total"] = 0
                row["_started_mono"] = 0.0
            row["_import_pending"] = False
            row["_zones"] = []
        for item in self.items:
            status = item["status"]
            if status == "pending":
                item["status"] = "cancelled"
                item["message"] = pending_message
                item["error_kind"] = ""
                item["retryable"] = False
                item["retry_delay"] = 0.0
                item["retry_until"] = ""
                item["retry_kind"] = ""
                item["finished_at"] = now_iso
                item["elapsed_ms"] = 0
                item["synced_at"] = ""
                item["_started_mono"] = 0.0
                item["_row"] = None
            elif status == "running":
                elapsed = self._elapsed_since_started_unlocked(item)
                item["status"] = "cancelled"
                item["message"] = active_message
                item["error_kind"] = ""
                item["retryable"] = False
                item["retry_delay"] = 0.0
                item["retry_until"] = ""
                item["retry_kind"] = ""
                item["finished_at"] = now_iso
                item["elapsed_ms"] = elapsed
                item["synced_at"] = ""
                item["_started_mono"] = 0.0
                item["_row"] = None

    def finish(self, *, cancelled: bool = False, fatal_error: str = "") -> None:
        """收敛终态并写入汇总事件；可重复调用保持幂等。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            self._accumulate_elapsed_unlocked()
            now_iso = utc_now()
            stopping = (
                cancelled
                or self._stop_event.is_set()
                or self.status == "cancelling"
            )
            if fatal_error:
                self._cancel_unfinished_unlocked(
                    pending_message="任务异常终止，未执行",
                    active_message="任务异常终止，未完成",
                )
            elif stopping:
                self._cancel_unfinished_unlocked(
                    pending_message="任务已取消，未执行",
                    active_message="已取消：请求未完成",
                )
            counts = self._counts_unlocked()
            total = len(self.items)
            done = counts["done"]
            failed = counts["failed"]
            cancelled_count = counts["cancelled"]
            if stopping:
                self.status = "cancelled"
                self.error = ""
                self.finished_at = now_iso
                self.exported_at = ""
                self.filename = ""
                self._append_event_unlocked(
                    "warning",
                    f"导出已取消：已完成 {done}/{total} 个域名，"
                    f"失败 {failed} 个，已取消 {cancelled_count} 个",
                )
                return
            if fatal_error:
                raw = str(fatal_error).strip() or "导出任务异常终止"
                self.status = "failed"
                self.error = raw[:MAX_CHARS]
                self.finished_at = now_iso
                self.exported_at = now_iso
                self.filename = csv_export.online_export_filename(self.scope)
                self._append_event_unlocked(
                    "error", f"导出失败：{self.error}"
                )
                return
            self.finished_at = now_iso
            self.exported_at = now_iso
            self.filename = csv_export.online_export_filename(self.scope)
            if done == total and failed == 0 and cancelled_count == 0:
                self.status = "done"
                self.error = ""
                rows = len(self._exportable_rows_unlocked())
                self._append_event_unlocked(
                    "success",
                    f"导出完成：已完成 {done} 个条目，可下载 {rows} 行",
                )
            elif done > 0:
                self.status = "partial"
                self.error = ""
                self._append_event_unlocked(
                    "warning",
                    f"导出部分完成：成功 {done}，失败 {failed}，"
                    f"已取消 {cancelled_count}",
                )
            else:
                self.status = "failed"
                self.error = f"全部 {total} 个域名导出失败"
                self._append_event_unlocked(
                    "error",
                    f"导出失败：{self.error}（失败 {failed} 个）",
                )

    # ---- 计数与快照 ----

    def _counts_unlocked(self) -> dict[str, Any]:
        done = failed = retryable_failed = cancelled = 0
        for item in self.items:
            status = item["status"]
            if status == "done":
                done += 1
            elif status == "error":
                failed += 1
                if item["retryable"]:
                    retryable_failed += 1
            elif status == "cancelled":
                cancelled += 1
        accounts_finished = sum(
            1
            for row in self.accounts
            if row["status"] in {"done", "error", "cancelled"}
        )
        accounts_failed = sum(
            1 for row in self.accounts if row["status"] == "error"
        )
        discovering_accounts = [
            str(row["account"])
            for row in self.accounts
            if row["status"] == "discovering"
        ]
        running_items = [
            f"{item['account']}/{item['zone_id']}"
            for item in self.items
            if item["status"] == "running"
        ]
        return {
            "done": done,
            "failed": failed,
            "retryable_failed": retryable_failed,
            "cancelled": cancelled,
            "accounts_finished": accounts_finished,
            "accounts_failed": accounts_failed,
            "in_flight": discovering_accounts or running_items,
        }

    def _exportable_rows_unlocked(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for item in self.items:
            if item["kind"] == "zone":
                if item["status"] in {"done", "error"} and isinstance(
                    item.get("_row"), dict
                ):
                    rows.append(item["_row"])
            elif item["kind"] == "account":
                if item["status"] == "error" and isinstance(
                    item.get("_row"), dict
                ):
                    rows.append(item["_row"])
        return rows

    def export_rows(self) -> list[dict[str, Any]]:
        """返回可写入 CSV 的行，并统一补上文件生成时间。"""
        with self._lock:
            rows: list[dict[str, Any]] = []
            for row in self._exportable_rows_unlocked():
                data = dict(row)
                data["exported_at"] = self.exported_at
                rows.append(data)
            return rows

    def snapshot(self) -> dict[str, Any]:
        """线程安全地输出公开契约快照。"""
        with self._lock:
            counts = self._counts_unlocked()
            elapsed_ms = self._elapsed_base_ms
            if self._run_started_mono:
                elapsed_ms += max(
                    0, int((time.monotonic() - self._run_started_mono) * 1000)
                )
            accounts: list[dict[str, Any]] = []
            for row in self.accounts:
                data = {
                    key: value
                    for key, value in row.items()
                    if not key.startswith("_")
                }
                if row["status"] == "discovering" and row["_started_mono"]:
                    data["elapsed_ms"] = self._elapsed_since_started_unlocked(
                        row
                    )
                accounts.append(data)
            items: list[dict[str, Any]] = []
            for row in self.items:
                data = {
                    key: value
                    for key, value in row.items()
                    if not key.startswith("_")
                }
                if row["status"] == "running" and row["_started_mono"]:
                    data["elapsed_ms"] = self._elapsed_since_started_unlocked(
                        row
                    )
                items.append(data)
            terminal = self.status in TERMINAL_STATUSES
            total = len(self.items)
            done = counts["done"]
            failed = counts["failed"]
            cancelled = counts["cancelled"]
            discoverable_rows = bool(self._exportable_rows_unlocked())
            return {
                "task_id": self.id,
                "scope": self.scope,
                "status": self.status,
                "run_seq": int(self.run_seq),
                "params": self.params,
                "accounts_total": len(self.accounts),
                "accounts_finished": counts["accounts_finished"],
                "accounts_failed": counts["accounts_failed"],
                "total": total,
                "finished": done + failed + cancelled,
                "done": done,
                "failed": failed,
                "retryable_failed": counts["retryable_failed"],
                "cancelled": cancelled,
                "in_flight": counts["in_flight"],
                "accounts": accounts,
                "items": items,
                "events": [dict(event) for event in self.events],
                "exported_at": self.exported_at,
                "filename": self.filename,
                "can_cancel": self.status in {"pending", "discovering", "running"},
                "can_retry": bool(terminal and counts["retryable_failed"] > 0),
                "can_download": bool(
                    self.status in {"done", "partial", "failed"}
                    and discoverable_rows
                ),
                "error": self.error,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": max(0, elapsed_ms),
            }
