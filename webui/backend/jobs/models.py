# -*- coding: utf-8 -*-
"""任务状态模型与失败/异常清单 CSV 文本生成。"""

from __future__ import annotations

import csv
import io
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event, Lock
from typing import Any, Optional

from .. import engine_adapter

MAX_RESULTS = 2000
MAX_LOGS = 2000


@dataclass
class Job:
    """单个批量任务（含预览任务）。"""

    id: str
    label: str
    kind: str  # preview / execute / export
    mode: str = "update"
    account_names: list[str] = field(default_factory=list)
    status: str = "pending"  # pending/running/done/failed/cancelled
    accounts_done: int = 0
    current_account: str = ""
    results: list[dict[str, Any]] = field(default_factory=list)
    failure_rows: list[dict[str, Any]] = field(default_factory=list)
    anomalies: list[dict[str, Any]] = field(default_factory=list)
    verdict_lines: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    speed: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = True
    exit_code: Optional[int] = None
    error: str = ""
    created_at: str = ""
    finished_at: str = ""
    stop_event: Event = field(default_factory=Event)
    account_status: dict[str, str] = field(default_factory=dict)
    zone_order: dict[str, list[str]] = field(default_factory=dict)
    zone_states: dict[str, dict[str, str]] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock, repr=False)
    _logs: Any = field(default_factory=lambda: deque(maxlen=MAX_LOGS), repr=False)
    _log_entries: Any = field(
        default_factory=lambda: deque(maxlen=MAX_LOGS), repr=False
    )

    def append_log(self, text: str) -> None:
        with self._lock:
            self._logs.append(text)
            self._log_entries.append(
                {
                    "ts": datetime.now().astimezone().isoformat(
                        timespec="seconds"
                    ),
                    "text": text,
                }
            )

    def read_logs(self, offset: int = 0, limit: int = 500) -> tuple[int, list[str]]:
        with self._lock:
            lines = list(self._logs)
        total = len(lines)
        start = max(0, offset)
        return total, lines[start : start + max(1, limit)]

    def read_log_entries(
        self, offset: int = 0, limit: int = 500
    ) -> tuple[int, list[dict[str, Any]]]:
        """读取带时间戳的原始行，供结构化事件解析。"""
        with self._lock:
            entries = list(self._log_entries)
        total = len(entries)
        start = max(0, offset)
        return total, entries[start : start + max(1, limit)]

    def set_account_status(self, account: str, status: str) -> None:
        with self._lock:
            self.account_status[account] = status

    def record_zone(self, account: str, zone: str, state: str) -> None:
        with self._lock:
            states = self.zone_states.setdefault(account, {})
            states[zone] = state
            order = self.zone_order.setdefault(account, [])
            if zone not in order:
                order.append(zone)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            total = len(self.account_names)
            zone_summary = {
                account: {
                    "total": len(self.zone_order.get(account, [])),
                    "done": sum(
                        1
                        for zone in self.zone_order.get(account, [])
                        if self.zone_states.get(account, {}).get(zone)
                        in {"done", "error", "cancelled"}
                    ),
                }
                for account in self.account_names
            }
            return {
                "job_id": self.id,
                "id": self.id,
                "label": self.label,
                "kind": self.kind,
                "mode": self.mode,
                "status": self.status,
                "accounts_done": self.accounts_done,
                "accounts_total": total,
                "current_account": self.current_account,
                "account_status": dict(self.account_status),
                "zone_summary": zone_summary,
                "result_count": len(self.results),
                "failure_count": len(self.failure_rows),
                "anomaly_count": len(self.anomalies),
                "dry_run": self.dry_run,
                "scope": {
                    "accounts": list(self.account_names),
                    "domains": list(self.params.get("domains") or []),
                    "whitelist_count": len(self.params.get("whitelist") or []),
                    "record_ids_count": len(self.params.get("record_ids") or []),
                    "zone_targets_count": len(
                        self.params.get("zone_targets") or []
                    ),
                    "add_domain": self.params.get("add_domain"),
                    "delete_ip": self.params.get("delete_ip"),
                },
                "exit_code": self.exit_code,
                "error": self.error,
                "created_at": self.created_at,
                "finished_at": self.finished_at,
                "verdict": list(self.verdict_lines),
            }

    def zone_detail(self, account: str, limit: int = 500) -> dict[str, Any]:
        with self._lock:
            order = list(self.zone_order.get(account, []))
            states = dict(self.zone_states.get(account, {}))
        rows = [{"zone": zone, "state": states.get(zone, "pending")} for zone in order]
        truncated = len(rows) > limit
        return {"rows": rows[:limit], "truncated": truncated, "total": len(rows)}

    def snapshot_results(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self.results]

    def snapshot_failures(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self.failure_rows]

    def snapshot_anomalies(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self.anomalies]


def failures_csv_text(job: Job) -> str:
    """失败清单 CSV 文本（无 BOM，调用方按需加 BOM 下发）。"""
    fieldnames = engine_adapter.failure_csv_fieldnames()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    rows = job.snapshot_failures()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buf.getvalue()


def anomalies_csv_text(job: Job) -> str:
    """请求异常 CSV 文本（无 BOM，调用方按需加 BOM 下发）。"""
    fieldnames = engine_adapter.retry_csv_fieldnames()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    rows = job.snapshot_anomalies()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buf.getvalue()
