# -*- coding: utf-8 -*-
"""跨账号域名目录与同步的 API 契约模型。

字段、枚举与错误文案以 webui/API_CONTRACT.md 为准；本文件只负责请求/响应
模型与常量，不包含状态机、SQLite 读写或引擎调用。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TTL_SECONDS = 300
ACCOUNT_WORKERS = 4
INTERVAL = 0.5
MAX_RETRIES = 5
MAX_EVENTS = 400

SyncStatus = Literal[
    "idle",
    "pending",
    "running",
    "cancelling",
    "done",
    "partial",
    "failed",
    "cancelled",
]
AccountSyncStatus = Literal["pending", "syncing", "done", "error", "cancelled"]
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


class DirectorySyncRequest(BaseModel):
    """触发同步的请求体；省略时强制同步全部已配置账号。"""

    accounts: list[str] = Field(default_factory=list)
    stale_only: bool = False


class DirectoryZoneItem(BaseModel):
    """目录视图中的单个域名条目。"""

    account: str
    name: str
    status: str
    id: str
    name_servers: list[str] = Field(default_factory=list)


class DirectoryAccountSummary(BaseModel):
    """目录视图中单个账号的摘要与新鲜度状态。"""

    account: str
    zone_count: int = 0
    active_count: int = 0
    pending_count: int = 0
    moved_count: int = 0
    synced_at: str = ""
    last_attempt_at: str = ""
    last_error: str = ""
    stale: bool = True
    needs_sync: bool = True
    syncing: bool = False


class ZoneDirectorySnapshot(BaseModel):
    """聚合后的跨账号域名目录视图。"""

    revision: int
    generated_at: str
    ttl_seconds: int = TTL_SECONDS
    syncing: bool = False
    accounts: list[DirectoryAccountSummary] = Field(default_factory=list)
    total: int = 0
    items: list[DirectoryZoneItem] = Field(default_factory=list)


class DirectorySyncParams(BaseModel):
    """同步运行生效的并发与限流参数。"""

    account_workers: int = ACCOUNT_WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES


class DirectorySyncAccount(BaseModel):
    """单个账号在同步运行中的状态与重试信息。"""

    account: str
    status: AccountSyncStatus
    zones_total: int = 0
    error: str = ""
    error_kind: ErrorKind = ""
    retryable: bool = False
    attempts: int = 0
    retry_delay: float = 0.0
    retry_until: str = ""
    retry_kind: RetryKind = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0


class DirectorySyncEvent(BaseModel):
    """同步运行的结构化事件。"""

    ts: str
    level: EventLevel
    account: str = ""
    message: str


class DirectorySyncSnapshot(BaseModel):
    """同步运行的可轮询快照。"""

    sync_id: str
    status: SyncStatus
    stale_only: bool = False
    params: DirectorySyncParams = Field(default_factory=DirectorySyncParams)
    accounts_total: int = 0
    accounts_finished: int = 0
    accounts_done: int = 0
    accounts_failed: int = 0
    accounts_cancelled: int = 0
    zones_total: int = 0
    retryable_failed: int = 0
    in_flight: list[str] = Field(default_factory=list)
    can_cancel: bool = False
    can_retry: bool = False
    accounts: list[DirectorySyncAccount] = Field(default_factory=list)
    events: list[DirectorySyncEvent] = Field(default_factory=list)
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    revision: int = 0
