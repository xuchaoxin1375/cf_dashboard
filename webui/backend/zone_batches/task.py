# -*- coding: utf-8 -*-
"""批量建域任务状态机。

线程安全地维护逐项状态、计数、事件、执行参数与时间统计。执行器只通过
本类的方法更新状态，快照严格按 webui/API_CONTRACT.md 输出，不泄漏内部字段。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Event, RLock
from typing import Any, Callable

from . import gateway

MAX_EVENTS = 400
MAX_ERROR_CHARS = 500
ACTIVE_STATUSES = frozenset({"pending", "running", "cancelling"})
TERMINAL_STATUSES = frozenset({"done", "partial", "failed", "cancelled"})
ITEM_ACTIVE_STATUSES = frozenset({"in_flight", "retrying"})

RETRY_LABELS = {
    "rate_limit": "触发 Cloudflare 限流",
    "server_error": "服务端临时错误",
    "network_error": "网络错误",
}
ERROR_KIND_LABELS = {
    "invalid_domain": "域名格式无效",
    "already_exists": "域名已存在于账号中",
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


def _new_item(
    index: int,
    domain: str,
    *,
    status: str = "queued",
    message: str = "",
    finished_at: str = "",
    error_kind: str = "",
) -> dict[str, Any]:
    return {
        "index": index,
        "domain": domain,
        "status": status,
        "message": message,
        "zone_id": "",
        "zone_status": "",
        "nameservers": [],
        "retryable": False,
        "error_kind": error_kind,
        "attempts": 0,
        "retry_delay": 0.0,
        "retry_until": "",
        "retry_kind": "",
        "started_at": "",
        "finished_at": finished_at,
        "elapsed_ms": 0,
        "_started_mono": 0.0,
    }


def build_initial_items(raw_domains: list[str]) -> list[dict[str, Any]]:
    """规范化输入域名并预先标记无效项、批内重复项。"""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    now = utc_now()
    for index, raw in enumerate(raw_domains):
        text = str(raw or "").strip()
        domain = gateway.normalize_domain(text)
        if not domain:
            items.append(
                _new_item(
                    index,
                    text,
                    status="error",
                    message="域名格式无效，请填写根域名，例如 example.com",
                    finished_at=now,
                    error_kind="invalid_domain",
                )
            )
            continue
        if domain in seen:
            items.append(
                _new_item(
                    index,
                    domain,
                    status="skipped",
                    message="列表内重复，已跳过",
                    finished_at=now,
                )
            )
            continue
        seen.add(domain)
        items.append(_new_item(index, domain))
    return items


@dataclass
class ZoneBatchTask:
    """一次批量建域任务的可轮询状态。"""

    id: str
    account_name: str
    params: dict[str, Any]
    items: list[dict[str, Any]]
    skip_existing: bool = True
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "pending"
    phase: str = "queued"
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    run_seq: int = 0
    _elapsed_base_ms: int = 0
    _run_started_mono: float = 0.0
    _create_total: int = 0
    _create_done: int = 0
    _create_started_mono: float = 0.0
    _create_elapsed_last_ms: int = 0
    _stop_event: Event = field(default_factory=Event)
    _lock: RLock = field(default_factory=RLock)
    _thread_local: threading.local = field(default_factory=threading.local)

    # ---- 只读状态 ----

    @property
    def stop_event(self) -> Event:
        return self._stop_event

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
        self, level: str, message: str, domain: str = ""
    ) -> None:
        self.events.append(
            {
                "ts": utc_now(),
                "level": level,
                "domain": domain,
                "message": message,
            }
        )
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def append_event(self, level: str, message: str, domain: str = "") -> None:
        with self._lock:
            self._append_event_unlocked(level, message, domain)

    # ---- 轮次生命周期 ----

    def start_run(self, mode: str) -> None:
        """进入新一轮执行；pending -> running。"""
        with self._lock:
            self.run_seq += 1
            self._run_started_mono = time.monotonic()
            self._create_total = 0
            self._create_done = 0
            self._create_started_mono = 0.0
            self._create_elapsed_last_ms = 0
            stopping = self._stop_event.is_set()
            self.status = "cancelling" if stopping else "running"
            self.phase = "cancelling" if stopping else "checking_existing"
            self.error = ""
            self.finished_at = ""
            if not self.started_at:
                self.started_at = utc_now()
            queued = sum(1 for item in self.items if item["status"] == "queued")
            params = self.params
            suffix = (
                f"（并发 {params['workers']}，间隔 {params['interval']:g} 秒，"
                f"最大重试 {params['max_retries']} 次）"
            )
            if stopping:
                self._append_event_unlocked(
                    "warning", "已请求取消，任务未开始执行；排队项将标记为已取消"
                )
                return
            if queued <= 0:
                self._append_event_unlocked(
                    "info", "开始执行批量建域：没有待创建的域名"
                )
                return
            if mode == "continue":
                text = f"继续处理剩余 {queued} 个域名{suffix}"
            elif mode == "retry":
                text = f"重试 {queued} 个可重试失败项{suffix}"
            else:
                text = f"开始创建 {queued} 个域名{suffix}"
            self._append_event_unlocked("info", text)

    def apply_existing(
        self,
        existing_zones: dict[str, dict[str, Any]],
        skip_existing: bool,
        to_payload: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> list[tuple[int, str]]:
        """预检已有域名并标记跳过/失败，返回待并发创建的目标。"""
        targets: list[tuple[int, str]] = []
        now = utc_now()
        with self._lock:
            for item in self.items:
                if item["status"] != "queued":
                    continue
                zone = existing_zones.get(str(item["domain"]).lower())
                if zone is None:
                    targets.append((int(item["index"]), str(item["domain"])))
                    continue
                payload = to_payload(zone)
                item["zone_id"] = str(payload.get("zone_id") or "")
                item["zone_status"] = str(payload.get("zone_status") or "")
                item["nameservers"] = [
                    str(ns) for ns in (payload.get("nameservers") or []) if str(ns)
                ]
                item["started_at"] = ""
                item["finished_at"] = now
                item["elapsed_ms"] = 0
                if skip_existing:
                    item["status"] = "skipped"
                    item["message"] = "域名已在该账号中，已跳过"
                    item["error_kind"] = ""
                    item["retryable"] = False
                    self._append_event_unlocked(
                        "info", "已存在，已跳过", item["domain"]
                    )
                else:
                    item["status"] = "error"
                    item["message"] = "域名已在该账号中"
                    item["error_kind"] = "already_exists"
                    item["retryable"] = False
                    self._append_event_unlocked(
                        "error", "域名已在该账号中", item["domain"]
                    )
        return targets

    def begin_create_phase(self, count: int) -> None:
        with self._lock:
            stopping = self._stop_event.is_set()
            self.phase = "cancelling" if stopping else "creating"
            self._create_total = max(0, int(count))
            self._create_done = 0
            self._create_started_mono = time.monotonic()
            if count > 0 and not stopping:
                params = self.params
                self._append_event_unlocked(
                    "info",
                    f"开始并发创建 {count} 个域名（并发 {params['workers']}，"
                    f"间隔 {params['interval']:g} 秒，最大重试 {params['max_retries']} 次）",
                )

    def _note_create_done_unlocked(self) -> None:
        if self._create_total > 0 and self._create_done < self._create_total:
            self._create_done += 1

    # ---- 逐项状态迁移 ----

    def mark_in_flight(self, index: int) -> bool:
        with self._lock:
            if self._stop_event.is_set():
                return False
            item = self.items[index]
            if item["status"] != "queued":
                return False
            now_mono = time.monotonic()
            item["status"] = "in_flight"
            item["message"] = ""
            item["zone_id"] = ""
            item["zone_status"] = ""
            item["nameservers"] = []
            item["retryable"] = False
            item["error_kind"] = ""
            item["attempts"] = 0
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["started_at"] = utc_now()
            item["finished_at"] = ""
            item["elapsed_ms"] = 0
            item["_started_mono"] = now_mono
            return True

    def note_retry(
        self,
        index: int | None,
        *,
        kind: str,
        delay: float,
        attempt: int,
        max_attempts: int,
    ) -> None:
        """记录一次引擎自动重试；index 为空表示预检阶段的任务级请求。"""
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
                        str(item["domain"]),
                    )
                    return
            prefix = "读取账号域名时" if index is None else ""
            self._append_event_unlocked(
                "warning",
                f"{prefix}{label}，{wait:g} 秒后重试（第 {attempt}/{max_attempts} 次）",
            )

    def mark_created(self, index: int, payload: dict[str, Any]) -> None:
        with self._lock:
            item = self.items[index]
            elapsed = self._elapsed_since_started_unlocked(item)
            attempts = int(item["attempts"])
            if attempts > 0:
                message = (
                    f"已创建（重试 {attempts} 次后成功）；"
                    "请在注册商把 NS 改为下方地址"
                )
            else:
                message = "已创建；请在注册商把 NS 改为下方地址"
            item["status"] = "created"
            item["message"] = message
            item["zone_id"] = str(payload.get("zone_id") or "")
            item["zone_status"] = str(payload.get("zone_status") or "")
            item["nameservers"] = [
                str(ns) for ns in (payload.get("nameservers") or []) if str(ns)
            ]
            item["retryable"] = False
            item["error_kind"] = ""
            item["retry_delay"] = 0.0
            item["retry_until"] = ""
            item["retry_kind"] = ""
            item["finished_at"] = utc_now()
            item["elapsed_ms"] = elapsed
            item["_started_mono"] = 0.0
            self._note_create_done_unlocked()
            zone_id = item["zone_id"] or "—"
            zone_status = item["zone_status"] or "未知"
            self._append_event_unlocked(
                "success",
                f"已创建（Zone {zone_id}，状态 {zone_status}）",
                str(item["domain"]),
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
            raw = (str(message or "").strip() or "创建失败")[:MAX_ERROR_CHARS]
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
            self._note_create_done_unlocked()
            label = ERROR_KIND_LABELS.get(error_kind, "需人工处理")
            self._append_event_unlocked(
                "error", f"创建失败（{label}）：{raw}", str(item["domain"])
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
            self._note_create_done_unlocked()
            if emit_event:
                self._append_event_unlocked("warning", message, str(item["domain"]))

    @staticmethod
    def _elapsed_since_started_unlocked(item: dict[str, Any]) -> int:
        started = float(item.get("_started_mono") or 0.0)
        if started <= 0:
            return 0
        return max(0, int((time.monotonic() - started) * 1000))

    # ---- 取消 / 继续 / 重试 ----

    def request_cancel(self) -> bool:
        with self._lock:
            if self.status not in ACTIVE_STATUSES:
                return False
            if self._stop_event.is_set():
                return True
            self._stop_event.set()
            if self.status in {"pending", "running"}:
                self.status = "cancelling"
                self.phase = "cancelling"
            self._append_event_unlocked(
                "warning", "已请求取消，等待进行中的请求返回；已创建的域名会保留"
            )
            return True

    def _reset_targets_unlocked(
        self, targets: list[dict[str, Any]], active_error: str, empty_error: str
    ) -> int:
        if self.status in ACTIVE_STATUSES:
            raise ValueError(active_error)
        if not targets:
            raise ValueError(empty_error)
        for item in targets:
            item["status"] = "queued"
            item["message"] = ""
            item["zone_id"] = ""
            item["zone_status"] = ""
            item["nameservers"] = []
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
        self.status = "pending"
        self.phase = "queued"
        self.error = ""
        self.finished_at = ""
        self._create_total = 0
        self._create_done = 0
        self._create_started_mono = 0.0
        self._create_elapsed_last_ms = 0
        self._stop_event = Event()
        return len(targets)

    def reset_for_continue(self) -> int:
        with self._lock:
            targets = [
                item
                for item in self.items
                if item["status"] in {"queued", "cancelled"}
            ]
            return self._reset_targets_unlocked(
                targets, "任务仍在运行，不能继续", "没有未处理的域名"
            )

    def reset_for_retry(self) -> int:
        with self._lock:
            targets = [
                item
                for item in self.items
                if item["status"] == "error" and bool(item["retryable"])
            ]
            return self._reset_targets_unlocked(
                targets, "任务仍在运行，不能重试", "没有可重试的失败项"
            )

    # ---- 收尾 ----

    def _counts_unlocked(self) -> dict[str, Any]:
        created = skipped = failed = cancelled = queued = retrying = 0
        retryable_failed = 0
        in_flight: list[str] = []
        for item in self.items:
            status = item["status"]
            if status == "created":
                created += 1
            elif status == "skipped":
                skipped += 1
            elif status == "error":
                failed += 1
                if item["retryable"]:
                    retryable_failed += 1
            elif status == "cancelled":
                cancelled += 1
            elif status == "queued":
                queued += 1
            elif status in ITEM_ACTIVE_STATUSES:
                in_flight.append(str(item["domain"]))
                if status == "retrying":
                    retrying += 1
        return {
            "created": created,
            "skipped": skipped,
            "failed": failed,
            "cancelled": cancelled,
            "retryable_failed": retryable_failed,
            "queued": queued,
            "retrying": retrying,
            "in_flight": in_flight,
            "processed": created + skipped + failed + cancelled,
        }

    def finish(
        self, *, cancelled: bool = False, fatal_error: str = ""
    ) -> dict[str, Any]:
        """收敛终态并返回审计摘要；可重复调用时保持幂等。"""
        with self._lock:
            if self.status in TERMINAL_STATUSES:
                summary = {
                    "batch_id": self.id,
                    "account": self.account_name,
                    "run_seq": self.run_seq,
                    "status": self.status,
                    **self._counts_unlocked(),
                }
                return summary

            now_mono = time.monotonic()
            now_iso = utc_now()
            if self._create_started_mono:
                self._create_elapsed_last_ms = max(
                    0, int((now_mono - self._create_started_mono) * 1000)
                )
                self._create_started_mono = 0.0
            if self._run_started_mono:
                self._elapsed_base_ms += max(
                    0, int((now_mono - self._run_started_mono) * 1000)
                )
                self._run_started_mono = 0.0

            if cancelled:
                for item in self.items:
                    if item["status"] == "queued":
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
                        self._note_create_done_unlocked()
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
                        self._note_create_done_unlocked()

            self._create_done = min(self._create_done, self._create_total)
            counts = self._counts_unlocked()
            created = counts["created"]
            skipped = counts["skipped"]
            failed = counts["failed"]
            cancelled_count = counts["cancelled"]
            queued = counts["queued"]
            retryable_failed = counts["retryable_failed"]

            if cancelled:
                self.status = "cancelled"
            elif fatal_error:
                self.error = fatal_error[:MAX_ERROR_CHARS]
                self.status = "partial" if (created + skipped) > 0 else "failed"
            elif failed > 0:
                self.status = "partial" if (created + skipped) > 0 else "failed"
            else:
                self.status = "done"
            self.finished_at = now_iso
            self.phase = "finished"

            if self.status == "cancelled":
                level = "warning"
                message = (
                    f"任务已取消：创建 {created}，跳过 {skipped}，失败 {failed}，"
                    f"已取消 {cancelled_count}；已创建的域名保留在账号中"
                )
            elif self.error:
                level = "error"
                message = (
                    f"任务失败：{self.error}（创建 {created}，跳过 {skipped}，"
                    f"失败 {failed}，未处理 {queued}）"
                )
            elif self.status == "partial":
                level = "warning"
                message = (
                    f"建域部分完成：创建 {created}，跳过 {skipped}，失败 {failed}；"
                    f"其中 {retryable_failed} 项可重试"
                )
            elif self.status == "failed":
                level = "error"
                message = f"建域失败：创建 {created}，跳过 {skipped}，失败 {failed}"
            else:
                level = "success"
                message = f"建域完成：创建 {created}，跳过 {skipped}，失败 0"
            self._append_event_unlocked(level, message)

            return {
                "batch_id": self.id,
                "account": self.account_name,
                "run_seq": self.run_seq,
                "status": self.status,
                **counts,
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
            if self._create_started_mono:
                create_elapsed_ms = max(
                    0, int((now_mono - self._create_started_mono) * 1000)
                )
            else:
                create_elapsed_ms = self._create_elapsed_last_ms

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

            terminal = self.status in TERMINAL_STATUSES
            return {
                "batch_id": self.id,
                "account": self.account_name,
                "status": self.status,
                "phase": self.phase,
                "params": {
                    "workers": int(self.params["workers"]),
                    "interval": float(self.params["interval"]),
                    "max_retries": int(self.params["max_retries"]),
                },
                "skip_existing": bool(self.skip_existing),
                "total": len(self.items),
                **counts,
                "can_cancel": self.status in {"pending", "running"},
                "can_continue": terminal
                and any(
                    item["status"] in {"queued", "cancelled"} for item in self.items
                ),
                "can_retry": terminal
                and any(
                    item["status"] == "error" and bool(item["retryable"])
                    for item in self.items
                ),
                "items": items,
                "events": [dict(event) for event in self.events],
                "error": self.error,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": max(0, elapsed_ms),
                "run_seq": self.run_seq,
                "create_total": self._create_total,
                "create_done": self._create_done,
                "create_elapsed_ms": max(0, create_elapsed_ms),
            }
