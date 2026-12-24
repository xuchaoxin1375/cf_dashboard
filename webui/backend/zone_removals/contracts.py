# -*- coding: utf-8 -*-
"""待迁移域名跨账号移除任务的 API 契约模型。

字段、枚举与错误文案以 webui/API_CONTRACT.md 为准；任务状态机与执行细节
在 task.py 与 runner.py，本文件只负责请求/响应模型与校验辅助。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SCAN_WORKERS = 4
WORKERS = 4
INTERVAL = 0.5
MAX_RETRIES = 5

TaskStatus = Literal[
    "pending",
    "scanning",
    "awaiting_confirm",
    "deleting",
    "cancelling",
    "done",
    "partial",
    "failed",
    "cancelled",
]
ItemStatus = Literal[
    "available",
    "queued",
    "in_flight",
    "retrying",
    "removed",
    "skipped",
    "error",
    "cancelled",
]
AccountScanStatus = Literal["pending", "scanning", "done", "error", "cancelled"]
EventLevel = Literal["info", "success", "warning", "error"]
ErrorKind = Literal[
    "",
    "rate_limit",
    "server_error",
    "network_error",
    "cancelled",
    "manual",
]
RetryKind = Literal["", "rate_limit", "server_error", "network_error"]
Scope = Literal["account", "all"]


class MovedRemovalTaskCreate(BaseModel):
    """创建任务的请求体；省略时默认扫描全部账号。"""

    scope: Scope = "all"
    account: str = ""


class MovedRemovalConfirmTarget(BaseModel):
    """确认删除时提交的单个目标。"""

    account: str = ""
    zone_id: str = ""


class MovedRemovalConfirmRequest(BaseModel):
    """确认删除请求体；targets 为空由任务层返回 400。"""

    targets: list[MovedRemovalConfirmTarget] = Field(default_factory=list)


class MovedRemovalParams(BaseModel):
    """任务实际生效的并发与限流参数。"""

    scan_workers: int = SCAN_WORKERS
    workers: int
    interval: float
    max_retries: int


class MovedRemovalAccountScan(BaseModel):
    """单个账号的扫描状态与目标数量。"""

    account: str
    status: AccountScanStatus
    zones_total: int = 0
    moved_total: int = 0
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0


class MovedRemovalAccountError(BaseModel):
    """单个账号扫描失败记录。"""

    account: str
    error: str


class MovedRemovalItem(BaseModel):
    """单个待迁移域名的处理状态。"""

    index: int
    account: str
    zone: str
    zone_id: str
    zone_status: str = "moved"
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


class MovedRemovalEvent(BaseModel):
    """结构化执行事件，用于弹窗时间线展示。"""

    ts: str
    level: EventLevel
    account: str = ""
    zone: str = ""
    message: str


class MovedRemovalSnapshot(BaseModel):
    """待迁移域名移除任务的可轮询快照。"""

    task_id: str
    status: TaskStatus
    scope: Scope
    account: str = ""
    params: MovedRemovalParams
    accounts_total: int
    accounts_scanned: int
    current_account: str = ""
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
    items: list[MovedRemovalItem] = Field(default_factory=list)
    account_scans: list[MovedRemovalAccountScan] = Field(default_factory=list)
    account_errors: list[MovedRemovalAccountError] = Field(default_factory=list)
    events: list[MovedRemovalEvent] = Field(default_factory=list)
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    run_seq: int = 0
