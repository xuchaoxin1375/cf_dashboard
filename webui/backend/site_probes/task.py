# -*- coding: utf-8 -*-
"""拨测轮次内存状态机：逐项进度、计数、取消与终态快照。

线程安全地维护待测、执行中、完成与取消项；执行器只通过本类的方法更新状态。
轮次快照严格按 webui/API_CONTRACT.md 输出，不包含代理地址或响应正文。
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from threading import Event, RLock
from typing import Any, Optional, cast

from .contracts import (
    ACTIVE_RUN_STATUSES,
    CANCELLED_ITEM_REASON,
    DEFAULT_OK_STANDARD,
    DEFAULT_PROBE_CONCURRENCY,
    DEFAULT_PROBE_MODE,
    DEFAULT_PROBE_PATH,
    OK_STANDARDS,
    TERMINAL_RUN_STATUSES,
    VERDICTS,
    DoHProvider,
    EgressMode,
    EgressOverride,
    OkStandard,
    ProbeMode,
    ProbeResultView,
    RunLane,
    RunScope,
    RunStatus,
    Trigger,
)
from .egress import EgressSnapshot

MAX_RUN_ERROR_CHARS = 500


def _normalize_ok_standard(value: object) -> OkStandard:
    text = str(value or "")
    return text if text in OK_STANDARDS else DEFAULT_OK_STANDARD  # type: ignore[return-value]


def utc_now_ms() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class ProbeRun:
    """一次拨测轮次的可轮询状态。"""

    def __init__(
        self,
        *,
        run_id: str,
        targets: list[dict[str, Any]],
        trigger: Trigger,
        scope: RunScope,
        egress: EgressSnapshot,
        doh_provider: str,
        started_at: str = "",
        egress_override: EgressOverride = "inherit",
        retry_of: str = "",
        concurrency: int = DEFAULT_PROBE_CONCURRENCY,
        lane: RunLane = "batch",
        ok_standard: str = DEFAULT_OK_STANDARD,
    ) -> None:
        self.run_id = run_id
        self.trigger: Trigger = trigger
        self.scope: RunScope = scope
        self.lane: RunLane = lane if lane in {"batch", "single"} else "batch"
        self.egress = egress
        self.egress_override: EgressOverride = egress_override
        self.retry_of = str(retry_of or "")
        self.doh_provider = doh_provider
        self.ok_standard: OkStandard = _normalize_ok_standard(
            ok_standard or egress.ok_standard
        )
        self.concurrency = max(1, int(concurrency))
        self.status: RunStatus = "running"
        self.started_at = started_at or utc_now_ms()
        self.finished_at = ""
        self.error = ""
        self.items: list[dict[str, Any]] = []
        for target in targets:
            raw_site_id = target.get("site_id", target.get("id"))
            site_id: Optional[int] = (
                int(raw_site_id) if raw_site_id is not None else None
            )
            egress_mode = str(
                target.get("egress_mode") or egress.mode or "direct"
            )
            if egress_mode not in {"direct", "proxy"}:
                egress_mode = "direct"
            probe_mode = str(
                target.get("probe_mode") or egress.probe_mode or DEFAULT_PROBE_MODE
            )
            if probe_mode not in {"standard", "head", "minimal"}:
                probe_mode = DEFAULT_PROBE_MODE
            probe_path = (
                str(target.get("probe_path") or "").strip()
                or egress.probe_path
                or DEFAULT_PROBE_PATH
            )
            item_standard = _normalize_ok_standard(
                target.get("ok_standard") or self.ok_standard
            )
            self.items.append(
                {
                    "site_id": site_id,
                    "host": str(target["host"]),
                    "status": "pending",
                    "verdict": "",
                    "result": None,
                    "egress_mode": egress_mode,
                    "probe_mode": probe_mode,
                    "probe_path": probe_path,
                    "ok_standard": item_standard,
                    "proxy_url": str(target.get("proxy_url") or ""),
                    "incomplete_reason": "",
                }
            )
        self._stop_event = Event()
        self._lock = RLock()
        self._started_mono = time.monotonic()
        self._elapsed_ms = 0

    @property
    def stop_event(self) -> Event:
        return self._stop_event

    @property
    def total(self) -> int:
        return len(self.items)

    def is_active(self) -> bool:
        with self._lock:
            return self.status in ACTIVE_RUN_STATUSES

    def is_terminal(self) -> bool:
        with self._lock:
            return self.status in TERMINAL_RUN_STATUSES

    def stop_requested(self) -> bool:
        return self._stop_event.is_set()

    def targets(self) -> list[tuple[int, Optional[int], str]]:
        """返回 (索引, site_id 或 None, host) 列表，供执行器调度。"""
        return [
            (
                index,
                int(item["site_id"])
                if item.get("site_id") is not None
                else None,
                str(item["host"]),
            )
            for index, item in enumerate(self.items)
        ]

    def occupying_hosts(self) -> list[str]:
        """返回状态为 pending/running 的运行项主机名（主机占用判定）。"""
        with self._lock:
            return [
                str(item["host"])
                for item in self.items
                if str(item["status"]) in {"pending", "running"}
            ]

    def item_egress(self, index: int) -> EgressSnapshot:
        """返回指定运行项冻结的生效出口与探测方式快照。"""
        with self._lock:
            item = self.items[index]
            mode: EgressMode = (
                "proxy" if item.get("egress_mode") == "proxy" else "direct"
            )
            proxy_url = str(item.get("proxy_url") or "")
            return EgressSnapshot(
                mode=mode,
                proxy_urls=(proxy_url,)
                if mode == "proxy" and proxy_url
                else (),
                doh_provider=cast(DoHProvider, self.doh_provider),
                probe_mode=cast(
                    ProbeMode,
                    str(item.get("probe_mode") or DEFAULT_PROBE_MODE),
                ),
                probe_path=str(item.get("probe_path") or DEFAULT_PROBE_PATH),
                ok_standard=cast(
                    OkStandard,
                    _normalize_ok_standard(
                        item.get("ok_standard") or self.ok_standard
                    ),
                ),
            )

    def item_state(self, index: int) -> dict[str, Any]:
        """返回运行项内部状态副本（供持久化使用，含代理地址）。"""
        with self._lock:
            return dict(self.items[index])

    def mark_running(self, index: int) -> bool:
        with self._lock:
            if self._stop_event.is_set() or self.status != "running":
                return False
            if index < 0 or index >= len(self.items):
                return False
            item = self.items[index]
            if item["status"] != "pending":
                return False
            item["status"] = "running"
            return True

    def mark_done(self, index: int, result: ProbeResultView) -> bool:
        """记录完成结果；已请求取消或状态变化时丢弃结果并返回 False。"""
        with self._lock:
            if self._stop_event.is_set() or self.status != "running":
                return False
            if index < 0 or index >= len(self.items):
                return False
            item = self.items[index]
            if item["status"] != "running":
                return False
            item["status"] = "done"
            item["verdict"] = result.verdict
            item["result"] = result.model_dump()
            item["incomplete_reason"] = ""
            return True

    def request_cancel(self) -> bool:
        """请求取消；终态返回 False，取消中重复调用保持幂等返回 True。"""
        with self._lock:
            if self.status in TERMINAL_RUN_STATUSES:
                return False
            if self.status == "cancelling":
                return True
            if self.status == "running":
                self.status = "cancelling"
                self._stop_event.set()
                return True
            return False

    def _elapsed_unlocked(self) -> int:
        if self.finished_at:
            return max(0, int(self._elapsed_ms))
        return max(0, int((time.monotonic() - self._started_mono) * 1000))

    def finish(self, fatal_error: str = "") -> dict[str, Any]:
        """收敛终态并返回快照；重复调用保持幂等。"""
        with self._lock:
            if self.status in TERMINAL_RUN_STATUSES:
                return self.snapshot()
            self._elapsed_ms = self._elapsed_unlocked()
            self.finished_at = utc_now_ms()
            reason = "未执行"
            if fatal_error:
                self.status = "failed"
                self.error = str(fatal_error).strip()[:MAX_RUN_ERROR_CHARS]
                reason = "轮次执行异常，未执行"
            elif self._stop_event.is_set() or self.status == "cancelling":
                self.status = "cancelled"
                self.error = ""
                reason = CANCELLED_ITEM_REASON
            else:
                self.status = "done"
                self.error = ""
            for item in self.items:
                if item["status"] in {"pending", "running"}:
                    item["status"] = "cancelled"
                    item["verdict"] = ""
                    item["result"] = None
                    item["incomplete_reason"] = reason
            return self.snapshot()

    def mark_storage_failed(self, error: str) -> dict[str, Any]:
        """写库失败时把轮次记为 failed 并保留错误，不伪造历史。"""
        with self._lock:
            if not self.finished_at:
                self._elapsed_ms = self._elapsed_unlocked()
                self.finished_at = utc_now_ms()
            self.status = "failed"
            self.error = (
                str(error).strip() or "写入轮次历史失败"
            )[:MAX_RUN_ERROR_CHARS]
            return self.snapshot()

    @staticmethod
    def _item_retryable(status: str, verdict: str) -> bool:
        if status == "cancelled":
            return True
        return status == "done" and verdict == "probe_error"

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            counts = {verdict: 0 for verdict in VERDICTS}
            processed = 0
            retryable_count = 0
            current_hosts: list[str] = []
            items: list[dict[str, Any]] = []
            for item in self.items:
                status = str(item["status"])
                result = item.get("result")
                verdict = str(item.get("verdict") or "")
                if status == "done" and isinstance(result, dict):
                    processed += 1
                    result_verdict = str(result.get("verdict") or verdict)
                    if result_verdict in counts:
                        counts[result_verdict] += 1
                    verdict = result_verdict
                elif status == "running":
                    current_hosts.append(str(item["host"]))
                retryable = self._item_retryable(status, verdict)
                if retryable:
                    retryable_count += 1
                incomplete_reason = (
                    str(item.get("incomplete_reason") or "")
                    if status != "done"
                    else ""
                )
                items.append(
                    {
                        "site_id": item.get("site_id"),
                        "host": str(item["host"]),
                        "status": status,
                        "verdict": verdict if status == "done" else "",
                        "result": result if status == "done" else None,
                        "egress_mode": str(item.get("egress_mode") or "direct"),
                        "probe_mode": str(
                            item.get("probe_mode") or DEFAULT_PROBE_MODE
                        ),
                        "probe_path": str(
                            item.get("probe_path") or DEFAULT_PROBE_PATH
                        ),
                        "ok_standard": _normalize_ok_standard(
                            item.get("ok_standard") or self.ok_standard
                        ),
                        "incomplete_reason": incomplete_reason,
                        "retryable": retryable,
                    }
                )
            elapsed_ms = self._elapsed_unlocked()
            return {
                "run_id": self.run_id,
                "trigger": self.trigger,
                "status": self.status,
                "scope": self.scope,
                "lane": self.lane,
                "egress_mode": self.egress.mode,
                "egress_override": self.egress_override,
                "retry_of": self.retry_of,
                "doh_provider": self.doh_provider,
                "probe_mode": self.egress.probe_mode,
                "ok_standard": self.ok_standard,
                "concurrency": self.concurrency,
                "total": len(self.items),
                "processed": processed,
                "counts": counts,
                "retryable_count": retryable_count,
                "current_hosts": current_hosts,
                "items": items,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": elapsed_ms,
                "error": self.error,
                "can_cancel": self.status == "running",
            }

    def summary_snapshot(self) -> dict[str, Any]:
        snapshot = self.snapshot()
        for key in ("items", "current_hosts", "processed", "can_cancel"):
            snapshot.pop(key, None)
        return snapshot

    def done_results(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                item["result"]
                for item in self.items
                if item["status"] == "done" and isinstance(item.get("result"), dict)
            ]
