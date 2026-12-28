# -*- coding: utf-8 -*-
"""所选域名刷新任务状态机。

线程安全地维护条目刷新状态、计数、重试字段、事件与时间统计；执行器只通过
本类的方法更新状态，快照严格按 webui/API_CONTRACT.md 输出。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Event, RLock
from typing import Any

from ..errors import InvalidInputError, StateConflictError
from .contracts import (
    INTERVAL,
    MAX_EVENTS,
    MAX_REFRESH_ITEMS,
    MAX_RETRIES,
    REFRESH_WORKERS,
    ZoneRefreshTaskCreate,
)

MAX_ERROR_CHARS = 500
ACTIVE_STATUSES = frozenset({"pending", "running", "cancelling"})
TERMINAL_STATUSES = frozenset({"done", "partial", "failed", "cancelled"})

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


def account_name_of(account: dict[str, Any]) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def prepare_refresh_targets(
    accounts: list[dict[str, Any]], payload: ZoneRefreshTaskCreate
) -> list[tuple[str, str]]:
    """校验创建请求并返回按请求顺序排列的 (account, zone_id)。"""
    raw_items = list(payload.items or [])
    if not raw_items:
        raise InvalidInputError("至少选择一个要刷新的域名")
    if len(raw_items) > MAX_REFRESH_ITEMS:
        raise InvalidInputError(
            f"单次最多刷新 {MAX_REFRESH_ITEMS} 个域名，请分批提交"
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
            raise InvalidInputError(f"存在重复的刷新目标: {account}/{zone_id}")
        seen.add(key)
        targets.append(key)
    if unknown:
        raise InvalidInputError(f"未知账号: {unknown}")
    return targets


def _new_item(
    index: int, account: str, zone_id: str, zone_name: str
) -> dict[str, Any]:
    return {
        "index": index,
        "account": account,
        "zone_id": zone_id,
        "zone": zone_name,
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
        "_started_mono": 0.0,
    }


@dataclass
class ZoneRefreshTask:
    """一次所选域名刷新任务的可轮询状态。"""

    id: str
    targets: list[tuple[str, str, str]] = field(default_factory=list)
    workers: int = REFRESH_WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES
    items: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    run_seq: int = 1
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    _elapsed_base_ms: int = 0
    _run_started_mono: float = 0.0
    _stop_event: Event = field(default_factory=Event)
    _lock: RLock = field(default_factory=RLock)

    def __post_init__(self) -> None:
        if not self.items and self.targets:
            self.items = [
                _new_item(index, account, zone_id, zone_name)
                for index, (account, zone_id, zone_name) in enumerate(self.targets)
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

    def pending_indices(self) -> list[int]:
        with self._lock:
            return [
                int(item["index"])
                for item in self.items
                if item["status"] == "pending"
            ]

    def pending_targets(self) -> list[tuple[int, str, str]]:
        with self._lock:
            return [
                (
                    int(item["index"]),
                    str(item["account"]),
                    str(item["zone_id"]),
                )
                for item in self.items
                if item["status"] == "pending"
            ]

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
        """pending -> running；已请求取消时保持取消中。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            if self._stop_event.is_set() or self.status == "cancelling":
                self.status = "cancelling"
                return
            self.status = "running"
            self.started_at = utc_now()
            self.finished_at = ""
            self._elapsed_base_ms = 0
            self._run_started_mono = time.monotonic()
            pending = sum(
                1 for item in self.items if item["status"] == "pending"
            )
            concurrency = max(1, min(int(self.workers), max(1, pending)))
            self._append_event_unlocked(
                "info",
                f"开始刷新 {pending} 个域名（并发 {concurrency}）",
            )

    def prepare_retry(self) -> int:
        """只重置可重试失败项为 pending，递增 run_seq 并进入新一轮。"""
        with self._lock:
            if self.status not in TERMINAL_STATUSES:
                raise StateConflictError("刷新任务已在进行中，不能重试")
            targets = [
                item
                for item in self.items
                if item["status"] == "error" and bool(item["retryable"])
            ]
            if not targets:
                raise StateConflictError("没有可重试的失败项")
            for item in targets:
                self._reset_retry_item_unlocked(item)
                item["status"] = "pending"
            self.status = "pending"
            self.error = ""
            self.started_at = ""
            self.finished_at = ""
            self._elapsed_base_ms = 0
            self._run_started_mono = 0.0
            self.run_seq += 1
            self._stop_event = Event()
            self._append_event_unlocked(
                "info",
                f"重试 {len(targets)} 个可重试失败项（第 {self.run_seq} 轮）",
            )
            return len(targets)

    @staticmethod
    def _reset_retry_item_unlocked(item: dict[str, Any]) -> None:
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

    # ---- 条目状态迁移 ----

    def begin_item(self, index: int) -> bool:
        """标记条目开始刷新；已取消、非运行中或条目非 pending 返回 False。"""
        with self._lock:
            if self._stop_event.is_set() or self.status != "running":
                return False
            if index < 0 or index >= len(self.items):
                return False
            item = self.items[index]
            if item["status"] != "pending":
                return False
            item["status"] = "refreshing"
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
            item["_started_mono"] = time.monotonic()
            return True

    @staticmethod
    def _elapsed_since_started_unlocked(item: dict[str, Any]) -> int:
        started = float(item.get("_started_mono") or 0.0)
        if started <= 0:
            return 0
        return max(0, int((time.monotonic() - started) * 1000))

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
        """记录一次引擎自动重试；等待期间条目仍处于 refreshing。"""
        kind = kind if kind in RETRY_LABELS else "server_error"
        label = RETRY_LABELS[kind]
        wait = max(0.0, float(delay))
        attempt = max(1, int(attempt))
        max_attempts = max(attempt, int(max_attempts))
        with self._lock:
            if index is not None and 0 <= index < len(self.items):
                item = self.items[index]
                if item["status"] != "refreshing":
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

    def mark_done(self, index: int, zone: dict[str, Any]) -> None:
        with self._lock:
            item = self.items[index]
            if item["status"] != "refreshing":
                return
            elapsed = self._elapsed_since_started_unlocked(item)
            name = str(zone.get("name") or item.get("zone") or "")
            if name:
                item["zone"] = name
            attempts = int(item["attempts"])
            item["status"] = "done"
            item["message"] = (
                f"已更新域名信息（重试 {attempts} 次后成功）"
                if attempts > 0
                else "已更新域名信息"
            )
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            status = str(zone.get("status") or "未知")
            self._append_event_unlocked(
                "success",
                f"刷新完成：{name or item['zone_id']}（状态 {status}）",
                account=str(item["account"]),
                zone_id=str(item["zone_id"]),
            )

    def mark_removed(self, index: int) -> None:
        """刷新确认该账号已无此域名并从目录移除；属于收敛终态，不计失败。"""
        with self._lock:
            item = self.items[index]
            if item["status"] != "refreshing":
                return
            elapsed = self._elapsed_since_started_unlocked(item)
            attempts = int(item["attempts"])
            base_message = "该账号已无此域名（可能已迁移或删除），已从目录移除"
            item["message"] = (
                f"{base_message}（重试 {attempts} 次后确认）"
                if attempts > 0
                else base_message
            )
            item["status"] = "removed"
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            self._append_event_unlocked(
                "warning",
                f"已移除失效条目：{item['zone'] or item['zone_id']}"
                "（该账号已无此域名）",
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
    ) -> None:
        with self._lock:
            item = self.items[index]
            if item["status"] not in {"refreshing"}:
                return
            elapsed = self._elapsed_since_started_unlocked(item)
            raw = (str(message or "").strip() or "刷新域名信息失败")[
                :MAX_ERROR_CHARS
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
            item["_started_mono"] = 0.0
            label = ERROR_KIND_LABELS.get(error_kind, "需人工处理")
            self._append_event_unlocked(
                "error",
                f"刷新失败（{label}）：{raw}",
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
            if item["status"] not in {"pending", "refreshing"}:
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
            item["_started_mono"] = 0.0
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
            if self.status in {"pending", "running"}:
                self._stop_event.set()
                self.status = "cancelling"
                self._append_event_unlocked(
                    "warning", "已请求取消刷新任务，等待进行中的请求返回"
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
        for item in self.items:
            if item["status"] == "pending":
                item["status"] = "cancelled"
                item["message"] = pending_message
                item["error_kind"] = ""
                item["retryable"] = False
                item["retry_delay"] = 0.0
                item["retry_until"] = ""
                item["retry_kind"] = ""
                item["finished_at"] = now_iso
                item["elapsed_ms"] = 0
                item["_started_mono"] = 0.0
            elif item["status"] == "refreshing":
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
                item["_started_mono"] = 0.0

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
            removed = counts["removed"]
            succeeded = done + removed
            failed = counts["failed"]
            cancelled_count = counts["cancelled"]
            if stopping:
                self.status = "cancelled"
                self.error = ""
                self.finished_at = now_iso
                summary = (
                    f"刷新已取消：已完成 {succeeded}/{total} 个域名，"
                    f"失败 {failed} 个，已取消 {cancelled_count} 个"
                )
                if removed > 0:
                    summary = (
                        f"刷新已取消：已完成 {succeeded}/{total} 个域名"
                        f"（更新 {done}，移除 {removed}），失败 {failed} 个，"
                        f"已取消 {cancelled_count} 个"
                    )
                self._append_event_unlocked("warning", summary)
                return
            if fatal_error:
                raw = str(fatal_error).strip() or "刷新任务异常终止"
                self.status = "failed"
                self.error = raw[:MAX_ERROR_CHARS]
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "error", f"刷新失败：{self.error}"
                )
                return
            if succeeded == total and failed == 0 and cancelled_count == 0:
                self.status = "done"
                self.error = ""
                self.finished_at = now_iso
                message = (
                    f"刷新完成：已更新 {done} 个域名，移除 {removed} 个失效条目"
                    if removed > 0
                    else f"刷新完成：已更新 {done} 个域名"
                )
                self._append_event_unlocked("success", message)
            elif succeeded > 0:
                self.status = "partial"
                self.error = ""
                self.finished_at = now_iso
                if removed > 0:
                    message = (
                        f"刷新部分完成：成功 {done}，移除 {removed}，"
                        f"失败 {failed}，已取消 {cancelled_count}"
                    )
                else:
                    message = (
                        f"刷新部分完成：成功 {done}，失败 {failed}，"
                        f"已取消 {cancelled_count}"
                    )
                self._append_event_unlocked("warning", message)
            else:
                self.status = "failed"
                self.error = f"全部 {total} 个域名刷新失败"
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "error", f"刷新失败：{self.error}（失败 {failed} 个）"
                )

    # ---- 计数与快照 ----

    def _counts_unlocked(self) -> dict[str, Any]:
        done = failed = retryable_failed = cancelled = removed = 0
        in_flight: list[str] = []
        for item in self.items:
            status = item["status"]
            if status == "done":
                done += 1
            elif status == "removed":
                removed += 1
            elif status == "error":
                failed += 1
                if item["retryable"]:
                    retryable_failed += 1
            elif status == "cancelled":
                cancelled += 1
            elif status == "refreshing":
                in_flight.append(f"{item['account']}/{item['zone_id']}")
        return {
            "done": done,
            "removed": removed,
            "failed": failed,
            "retryable_failed": retryable_failed,
            "cancelled": cancelled,
            "in_flight": in_flight,
        }

    def snapshot(self, revision: int) -> dict[str, Any]:
        """线程安全地输出公开契约快照。"""
        with self._lock:
            counts = self._counts_unlocked()
            elapsed_ms = self._elapsed_base_ms
            if self._run_started_mono:
                elapsed_ms += max(
                    0, int((time.monotonic() - self._run_started_mono) * 1000)
                )
            items: list[dict[str, Any]] = []
            for row in self.items:
                data = {
                    key: value
                    for key, value in row.items()
                    if not key.startswith("_")
                }
                if row["status"] == "refreshing" and row["_started_mono"]:
                    data["elapsed_ms"] = self._elapsed_since_started_unlocked(
                        row
                    )
                items.append(data)
            terminal = self.status in TERMINAL_STATUSES
            total = len(self.items)
            done = counts["done"]
            removed = counts["removed"]
            failed = counts["failed"]
            cancelled = counts["cancelled"]
            return {
                "task_id": self.id,
                "status": self.status,
                "run_seq": int(self.run_seq),
                "params": self.params,
                "total": total,
                "finished": done + removed + failed + cancelled,
                "done": done,
                "removed": removed,
                "failed": failed,
                "retryable_failed": counts["retryable_failed"],
                "cancelled": cancelled,
                "in_flight": counts["in_flight"],
                "items": items,
                "events": [dict(event) for event in self.events],
                "revision": int(revision),
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": max(0, elapsed_ms),
                "can_cancel": self.status in {"pending", "running"},
                "can_retry": bool(
                    terminal and counts["retryable_failed"] > 0
                ),
                "error": self.error,
            }
