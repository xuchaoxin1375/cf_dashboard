# -*- coding: utf-8 -*-
"""跨账号域名目录同步运行状态机。

线程安全地维护账号同步状态、计数、重试字段、事件与时间统计；执行器只
通过本类的方法更新状态，快照严格按 webui/API_CONTRACT.md 输出。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Event, RLock
from typing import Any

from .contracts import (
    DEFAULT_SYNC_ACCOUNT_WORKERS,
    DEFAULT_SYNC_REQUEST_INTERVAL,
    MAX_EVENTS,
    MAX_RETRIES,
)

MAX_ERROR_CHARS = 500
ACTIVE_STATUSES = frozenset({"pending", "running", "cancelling"})
TERMINAL_STATUSES = frozenset({"done", "partial", "failed", "cancelled"})

RETRY_LABELS = {
    "rate_limit": "触发 Cloudflare 限流",
    "server_error": "服务端临时错误",
    "network_error": "网络错误",
}


def utc_now() -> str:
    """UTC ISO 时间（毫秒精度），用于同步字段与事件。"""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def iso_after(seconds: float) -> str:
    """当前时间之后若干秒的 UTC ISO 时间。"""
    due = datetime.now(timezone.utc) + timedelta(seconds=max(0.0, float(seconds)))
    return due.isoformat(timespec="milliseconds")


def _new_account(account: str) -> dict[str, Any]:
    return {
        "account": account,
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
    }


def idle_snapshot(
    revision: int,
    *,
    account_workers: int = DEFAULT_SYNC_ACCOUNT_WORKERS,
    interval: float = DEFAULT_SYNC_REQUEST_INTERVAL,
    max_retries: int = MAX_RETRIES,
) -> dict[str, Any]:
    """本进程尚无同步运行时的 idle 快照。"""
    return {
        "sync_id": "",
        "status": "idle",
        "stale_only": False,
        "params": {
            "account_workers": int(account_workers),
            "interval": float(interval),
            "max_retries": int(max_retries),
        },
        "accounts_total": 0,
        "accounts_finished": 0,
        "accounts_done": 0,
        "accounts_failed": 0,
        "accounts_cancelled": 0,
        "zones_total": 0,
        "retryable_failed": 0,
        "in_flight": [],
        "can_cancel": False,
        "can_retry": False,
        "accounts": [],
        "events": [],
        "error": "",
        "started_at": "",
        "finished_at": "",
        "elapsed_ms": 0,
        "revision": int(revision),
    }


@dataclass
class DirectorySyncTask:
    """一次跨账号目录同步运行的可轮询状态。"""

    id: str
    account_names: list[str]
    stale_only: bool = False
    account_workers: int = DEFAULT_SYNC_ACCOUNT_WORKERS
    interval: float = DEFAULT_SYNC_REQUEST_INTERVAL
    max_retries: int = MAX_RETRIES
    accounts: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    _elapsed_base_ms: int = 0
    _run_started_mono: float = 0.0
    _stop_event: Event = field(default_factory=Event)
    _lock: RLock = field(default_factory=RLock)

    def __post_init__(self) -> None:
        if not self.accounts and self.account_names:
            self.accounts = [_new_account(name) for name in self.account_names]

    # ---- 只读状态 ----

    @property
    def stop_event(self) -> Event:
        return self._stop_event

    @property
    def params(self) -> dict[str, Any]:
        return {
            "account_workers": int(self.account_workers),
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

    def syncing_accounts(self) -> set[str]:
        with self._lock:
            return {
                str(row["account"])
                for row in self.accounts
                if row["status"] == "syncing"
            }

    # ---- 事件 ----

    def _append_event_unlocked(
        self, level: str, message: str, account: str = ""
    ) -> None:
        self.events.append(
            {
                "ts": utc_now(),
                "level": level,
                "account": account,
                "message": message,
            }
        )
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def append_event(self, level: str, message: str, account: str = "") -> None:
        with self._lock:
            self._append_event_unlocked(level, message, account)

    # ---- 运行生命周期 ----

    def start(self) -> None:
        """pending -> running；若启动前已请求取消则保持 cancelling。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            if self._stop_event.is_set() or self.status == "cancelling":
                self.status = "cancelling"
                return
            self.status = "running"
            self.started_at = utc_now()
            self._run_started_mono = time.monotonic()
            concurrency = max(
                1, min(int(self.account_workers), max(1, len(self.accounts)))
            )
            self._append_event_unlocked(
                "info",
                f"开始同步 {len(self.accounts)} 个账号（并发 {concurrency}）",
            )

    def _account_unlocked(self, account: str) -> dict[str, Any] | None:
        for row in self.accounts:
            if row["account"] == account:
                return row
        return None

    @staticmethod
    def _elapsed_since_started_unlocked(row: dict[str, Any]) -> int:
        started = float(row.get("_started_mono") or 0.0)
        if started <= 0:
            return 0
        return max(0, int((time.monotonic() - started) * 1000))

    def begin_account(self, account: str) -> bool:
        """标记账号开始读取；已取消、非运行中或不在范围内返回 False。"""
        with self._lock:
            if self._stop_event.is_set() or self.status != "running":
                return False
            row = self._account_unlocked(account)
            if row is None or row["status"] != "pending":
                return False
            row["status"] = "syncing"
            row["zones_total"] = 0
            row["error"] = ""
            row["error_kind"] = ""
            row["retryable"] = False
            row["attempts"] = 0
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["started_at"] = utc_now()
            row["finished_at"] = ""
            row["elapsed_ms"] = 0
            row["_started_mono"] = time.monotonic()
            self._append_event_unlocked(
                "info", f"开始读取账号 {account} 的 zone 列表", account=account
            )
            return True

    def note_retry(
        self,
        account: str,
        *,
        kind: str,
        delay: float,
        attempt: int,
        max_attempts: int,
    ) -> None:
        """记录一次引擎自动重试，等待期间账号仍占用并发槽位。"""
        kind = kind if kind in RETRY_LABELS else "server_error"
        label = RETRY_LABELS[kind]
        wait = max(0.0, float(delay))
        attempt = max(1, int(attempt))
        max_attempts = max(attempt, int(max_attempts))
        with self._lock:
            row = self._account_unlocked(account)
            if row is None or row["status"] != "syncing":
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

    def mark_done(self, account: str, zones_total: int) -> None:
        with self._lock:
            row = self._account_unlocked(account)
            if row is None or row["status"] != "syncing":
                return
            elapsed = self._elapsed_since_started_unlocked(row)
            row["status"] = "done"
            row["zones_total"] = max(0, int(zones_total))
            row["error"] = ""
            row["error_kind"] = ""
            row["retryable"] = False
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["finished_at"] = utc_now()
            row["elapsed_ms"] = elapsed
            row["_started_mono"] = 0.0
            self._append_event_unlocked(
                "success",
                f"读取完成：{row['zones_total']} 个域名",
                account=account,
            )

    def mark_error(
        self,
        account: str,
        message: str,
        error_kind: str,
        retryable: bool,
    ) -> None:
        with self._lock:
            row = self._account_unlocked(account)
            if row is None or row["status"] != "syncing":
                return
            elapsed = self._elapsed_since_started_unlocked(row)
            raw = (str(message or "").strip() or "读取账号域名失败")[
                :MAX_ERROR_CHARS
            ]
            row["status"] = "error"
            row["zones_total"] = 0
            row["error"] = raw
            row["error_kind"] = error_kind
            row["retryable"] = bool(retryable)
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["finished_at"] = utc_now()
            row["elapsed_ms"] = elapsed
            row["_started_mono"] = 0.0
            self._append_event_unlocked(
                "error", f"读取账号 {account} 失败：{raw}", account=account
            )

    def mark_cancelled(self, account: str, *, emit_event: bool = True) -> None:
        with self._lock:
            row = self._account_unlocked(account)
            if row is None or row["status"] not in {"pending", "syncing"}:
                return
            elapsed = self._elapsed_since_started_unlocked(row)
            row["status"] = "cancelled"
            row["zones_total"] = 0
            row["error"] = ""
            row["error_kind"] = ""
            row["retryable"] = False
            row["retry_delay"] = 0.0
            row["retry_until"] = ""
            row["retry_kind"] = ""
            row["finished_at"] = utc_now()
            row["elapsed_ms"] = elapsed
            row["_started_mono"] = 0.0
            if emit_event:
                self._append_event_unlocked(
                    "warning",
                    f"账号 {account} 已取消，未完成读取",
                    account=account,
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
                    "warning", "已请求取消，等待进行中的账号读取返回"
                )
                return True
            return False

    def _accumulate_elapsed_unlocked(self) -> None:
        if self._run_started_mono:
            self._elapsed_base_ms += max(
                0, int((time.monotonic() - self._run_started_mono) * 1000)
            )
            self._run_started_mono = 0.0

    def _cancel_unfinished_unlocked(self) -> None:
        for row in self.accounts:
            if row["status"] in {"pending", "syncing"}:
                elapsed = self._elapsed_since_started_unlocked(row)
                row["status"] = "cancelled"
                row["zones_total"] = 0
                row["error"] = ""
                row["error_kind"] = ""
                row["retryable"] = False
                row["retry_delay"] = 0.0
                row["retry_until"] = ""
                row["retry_kind"] = ""
                row["finished_at"] = utc_now()
                row["elapsed_ms"] = elapsed
                row["_started_mono"] = 0.0

    def finish(self, *, cancelled: bool = False, fatal_error: str = "") -> None:
        """收敛终态并写入汇总事件；可重复调用保持幂等。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                return
            self._accumulate_elapsed_unlocked()
            now_iso = utc_now()
            stopping = cancelled or self._stop_event.is_set() or self.status == "cancelling"
            if stopping or fatal_error:
                self._cancel_unfinished_unlocked()

            if stopping:
                self.status = "cancelled"
                self.error = ""
                self.finished_at = now_iso
                counts = self._counts_unlocked()
                self._append_event_unlocked(
                    "warning",
                    f"同步已取消：已完成 {counts['accounts_done']}/{len(self.accounts)} 个账号，"
                    f"已读取 {counts['zones_total']} 个域名，"
                    f"{counts['accounts_cancelled']} 个账号未完成",
                )
                return

            if fatal_error:
                self.status = "failed"
                self.error = str(fatal_error)[:MAX_ERROR_CHARS]
                self.finished_at = now_iso
                self._append_event_unlocked("error", f"同步失败：{self.error}")
                return

            counts = self._counts_unlocked()
            total = len(self.accounts)
            done = counts["accounts_done"]
            failed = counts["accounts_failed"]
            zones_total = counts["zones_total"]
            if total > 0 and failed == total:
                self.status = "failed"
                self.error = "所有账号读取失败"
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "error",
                    f"同步失败：全部 {total} 个账号读取失败",
                )
            elif done > 0 and failed > 0:
                self.status = "partial"
                self.error = ""
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "warning",
                    f"同步部分完成：成功 {done}，失败 {failed}，已读取 {zones_total} 个域名",
                )
            elif done > 0:
                self.status = "done"
                self.error = ""
                self.finished_at = now_iso
                self._append_event_unlocked(
                    "success",
                    f"同步完成：{done}/{total} 个账号，共 {zones_total} 个域名",
                )
            else:
                self.status = "failed"
                self.error = "没有账号完成同步"
                self.finished_at = now_iso
                self._append_event_unlocked("error", f"同步失败：{self.error}")

    # ---- 计数与快照 ----

    def _counts_unlocked(self) -> dict[str, Any]:
        done = failed = cancelled = 0
        retryable_failed = 0
        zones_total = 0
        in_flight: list[str] = []
        for row in self.accounts:
            status = row["status"]
            if status == "done":
                done += 1
                zones_total += int(row["zones_total"])
            elif status == "error":
                failed += 1
                if row["retryable"]:
                    retryable_failed += 1
            elif status == "cancelled":
                cancelled += 1
            elif status == "syncing":
                in_flight.append(str(row["account"]))
        return {
            "accounts_done": done,
            "accounts_failed": failed,
            "accounts_cancelled": cancelled,
            "accounts_finished": done + failed + cancelled,
            "zones_total": zones_total,
            "retryable_failed": retryable_failed,
            "in_flight": in_flight,
        }

    def snapshot(self, revision: int) -> dict[str, Any]:
        """线程安全地输出公开契约快照。"""
        with self._lock:
            now_mono = time.monotonic()
            counts = self._counts_unlocked()
            elapsed_ms = self._elapsed_base_ms
            if self._run_started_mono:
                elapsed_ms += max(
                    0, int((now_mono - self._run_started_mono) * 1000)
                )
            accounts: list[dict[str, Any]] = []
            for row in self.accounts:
                data: dict[str, Any] = {}
                for key, value in row.items():
                    if key.startswith("_"):
                        continue
                    data[key] = value
                if row["status"] == "syncing" and row["_started_mono"]:
                    data["elapsed_ms"] = self._elapsed_since_started_unlocked(row)
                accounts.append(data)
            terminal = self.status in TERMINAL_STATUSES
            return {
                "sync_id": self.id,
                "status": self.status,
                "stale_only": bool(self.stale_only),
                "params": self.params,
                "accounts_total": len(self.accounts),
                **counts,
                "can_cancel": self.status in {"pending", "running"},
                "can_retry": terminal and counts["accounts_failed"] > 0,
                "accounts": accounts,
                "events": [dict(event) for event in self.events],
                "error": self.error,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": max(0, elapsed_ms),
                "revision": int(revision),
            }
