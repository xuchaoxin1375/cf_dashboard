# -*- coding: utf-8 -*-
"""批处理结果、统计与请求异常模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Optional


def utc_now_iso() -> str:
    """返回当前 UTC 时间的 ISO8601 字符串，用于失败清单。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def infer_action_from_status(status: str) -> str:
    """从结果状态推断失败清单的 action 列。"""
    mapping = {
        "updated": "update",
        "updated_full": "full_replace",
        "created": "migrate",
        "deleted": "delete",
        "deleted_ip": "delete_ip",
        "deleted_old_after_migrate": "migrate",
        "deleted_old_full_migrate": "full_replace",
        "deleted_zone": "delete_zone",
        "cleared_dns": "delete_zone",
        "added_domain": "add",
        "added_record": "add",
        "updated_attrs": "set_attrs",
        "exported": "export",
        "error": "batch",
        "error_delete_old_after_migrate": "migrate",
        "cancelled": "batch",
        "deleted_duplicate_full": "full_replace",
        "dry_run_full_dedupe": "full_replace",
        "merged_duplicate": "update",
    }
    return mapping.get(status, "batch")


@dataclass
class DNSOperationResult:
    """单条 DNS 记录操作结果，可直接导出为失败清单 CSV。"""

    zone: str
    name: str
    record_type: str
    old_content: Optional[str]
    new_content: Optional[str]
    # updated / created / deleted / dry_run_* / skipped / error /
    # error_delete_old_after_migrate / cancelled
    status: str
    message: str = ""
    account: str = ""
    attempts: int = 1
    record_id: str = ""
    # 失败清单的 action 列；为空时由状态推断，避免全部退化成 "batch"。
    action: str = ""

    def to_failure_row(self, action: str) -> dict[str, Any]:
        """转换为失败清单 CSV 行；调用方保证 status 已属于失败集合。"""
        return {
            "account": self.account,
            "zone": self.zone,
            "record_id": self.record_id,
            "name": self.name,
            "type": self.record_type,
            "old_content": self.old_content or "",
            "new_content": self.new_content or "",
            "action": self.action or action or infer_action_from_status(self.status),
            "status": self.status,
            "attempts": self.attempts,
            "error": self.message,
            "timestamp": utc_now_iso(),
        }


@dataclass
class RequestAnomaly:
    """一次 Cloudflare API 请求的异常记录。

    只要某个请求出现过失败尝试（429/5xx/网络等）就记录一条，并标注最终是否
    恢复；供大批量账号复盘“当时出过错但重试后成功”的情况。
    """

    account: str
    method: str
    endpoint: str
    zone_id: str
    zone: str
    kind: str
    http_status: str
    attempts: int
    resolved: bool
    error: str
    timestamp: str

    def to_row(self) -> dict[str, Any]:
        return {
            "account": self.account,
            "zone": self.zone,
            "zone_id": self.zone_id,
            "method": self.method,
            "endpoint": self.endpoint,
            "kind": self.kind,
            "http_status": self.http_status,
            "attempts": self.attempts,
            "resolved": "yes" if self.resolved else "no",
            "error": self.error,
            "timestamp": self.timestamp,
        }


@dataclass
class OperationStats:
    """线程安全统计信息。多个 zone 并发处理时统一累加。

    cancelled 统计因中断/取消而未执行的条目，与 errors 并列为
    “需要重跑”信号；skipped 仅表示本次按规则跳过，无需重跑。
    """

    updated: int = 0
    created: int = 0
    deleted: int = 0
    dry_run: int = 0
    skipped: int = 0
    errors: int = 0
    cancelled: int = 0
    _lock: Lock = field(default_factory=Lock, repr=False)

    def inc_updated(self) -> None:
        with self._lock:
            self.updated += 1

    def inc_created(self) -> None:
        with self._lock:
            self.created += 1

    def inc_deleted(self, count: int = 1) -> None:
        with self._lock:
            self.deleted += count

    def inc_dry_run(self) -> None:
        with self._lock:
            self.dry_run += 1

    def inc_skipped(self) -> None:
        with self._lock:
            self.skipped += 1

    def inc_errors(self) -> None:
        with self._lock:
            self.errors += 1

    def inc_cancelled(self, count: int = 1) -> None:
        with self._lock:
            self.cancelled += count

    def summary(self) -> str:
        with self._lock:
            return (
                f"updated={self.updated}, created={self.created}, "
                f"deleted={self.deleted}, dry_run={self.dry_run}, "
                f"skipped={self.skipped}, errors={self.errors}, "
                f"cancelled={self.cancelled}"
            )


@dataclass
class BatchRunResult:
    """单账号批处理结果（含对账字段）。"""

    results: list[DNSOperationResult]
    stats: OperationStats
    expected_zones: int = 0
    completed_zones: int = 0
    cancelled_zones: int = 0

    def reconcile_text(self) -> str:
        return (
            f"zones expected={self.expected_zones}, "
            f"completed={self.completed_zones}, "
            f"cancelled={self.cancelled_zones}"
        )
