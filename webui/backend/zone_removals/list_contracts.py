# -*- coding: utf-8 -*-
"""按清单移除域名任务的 API 契约模型。

字段与错误语义见 webui/API_CONTRACT.md 与 webui/ZONE_LIST_REMOVAL_DESIGN.md。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .contracts import (
    AccountScanStatus,
    ErrorKind,
    EventLevel,
    ItemStatus,
    RetryKind,
    Scope,
    TaskStatus,
)

UnmatchedReason = Literal[
    "unknown_account",
    "out_of_scope",
    "not_found",
    "account_unverified",
]


class ListRemovalTaskCreate(BaseModel):
    """创建按清单移除任务的请求体。"""

    scope: Scope = "all"
    account: str = ""
    text: str


class ListRemovalPreviewItem(BaseModel):
    account: str = ""
    zone: str


class ListRemovalInvalidItem(BaseModel):
    line: int
    raw: str
    reason: str


class ListRemovalPreviewResponse(BaseModel):
    entries_total: int
    account_entries_total: int
    duplicate_total: int
    invalid_total: int
    invalid_items: list[ListRemovalInvalidItem] = Field(default_factory=list)
    preview_items: list[ListRemovalPreviewItem] = Field(default_factory=list)


class ListRemovalUnmatchedEntry(BaseModel):
    account: str = ""
    zone: str
    reason: UnmatchedReason


class ListRemovalConfirmTarget(BaseModel):
    account: str = ""
    zone_id: str = ""


class ListRemovalConfirmRequest(BaseModel):
    targets: list[ListRemovalConfirmTarget] = Field(default_factory=list)


class ListRemovalParams(BaseModel):
    scan_workers: int
    workers: int
    interval: float
    max_retries: int


class ListRemovalAccountScan(BaseModel):
    account: str
    status: AccountScanStatus
    zones_total: int = 0
    matched_total: int = 0
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0


class ListRemovalAccountError(BaseModel):
    account: str
    error: str


class ListRemovalItem(BaseModel):
    index: int
    account: str
    zone: str
    zone_id: str
    zone_status: str = ""
    status: ItemStatus
    message: str = ""
    retryable: bool = False
    error_kind: ErrorKind = ""
    attempts: int = 0
    retry_delay: float = 0.0
    retry_until: str = ""
    retry_kind: RetryKind = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0


class ListRemovalEvent(BaseModel):
    ts: str
    level: EventLevel
    account: str = ""
    zone: str = ""
    message: str


class ListRemovalSnapshot(BaseModel):
    task_id: str
    status: TaskStatus
    scope: Scope
    account: str = ""
    params: ListRemovalParams
    accounts_total: int
    accounts_scanned: int
    current_account: str = ""
    entries_total: int
    duplicate_total: int
    invalid_total: int
    unmatched_entries_total: int
    unmatched_entries: list[ListRemovalUnmatchedEntry] = Field(default_factory=list)
    total: int
    processed: int
    available: int
    queued: int
    retrying: int
    in_flight: list[str] = Field(default_factory=list)
    removed: int
    skipped: int
    failed: int
    cancelled: int
    retryable_failed: int
    can_confirm: bool
    can_cancel: bool
    can_retry: bool
    items: list[ListRemovalItem] = Field(default_factory=list)
    account_scans: list[ListRemovalAccountScan] = Field(default_factory=list)
    account_errors: list[ListRemovalAccountError] = Field(default_factory=list)
    events: list[ListRemovalEvent] = Field(default_factory=list)
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    run_seq: int = 0
