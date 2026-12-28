# -*- coding: utf-8 -*-
"""跨账号域名目录与同步的 API 契约模型。

字段、枚举与错误文案以 webui/API_CONTRACT.md 为准；本文件只负责请求/响应
模型与常量，不包含状态机、SQLite 读写或引擎调用。
"""

from __future__ import annotations

import math
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

DEFAULT_AUTO_SYNC_ENABLED = False
DEFAULT_AUTO_SYNC_INTERVAL_MINUTES = 60
MIN_AUTO_SYNC_INTERVAL_MINUTES = 5
MAX_AUTO_SYNC_INTERVAL_MINUTES = 1440
TTL_SECONDS = DEFAULT_AUTO_SYNC_INTERVAL_MINUTES * 60
DEFAULT_SYNC_ACCOUNT_WORKERS = 8
MIN_SYNC_ACCOUNT_WORKERS = 1
MAX_SYNC_ACCOUNT_WORKERS = 20
DEFAULT_SYNC_REQUEST_INTERVAL = 0.5
MIN_SYNC_REQUEST_INTERVAL = 0.1
MAX_SYNC_REQUEST_INTERVAL = 5.0
ZONE_PAGE_WORKERS = 4
INTERVAL = 0.5
MAX_RETRIES = 5
MAX_EVENTS = 400
REFRESH_WORKERS = 4
MAX_REFRESH_ITEMS = 1000
MAX_RETAINED_REFRESH_TASKS = 20
EXPORT_WORKERS = 4
MAX_EXPORT_SELECTED = 1000
MAX_OFFLINE_SELECTED = 5000
MAX_RETAINED_EXPORT_TASKS = 20
MATCH_MAX_TEXT_BYTES = 2 * 1024 * 1024
MATCH_MAX_ENTRIES = 500
MATCH_DETAIL_LIMIT = 200
MATCH_MAX_RAW_CHARS = 200
MATCH_MAX_ENTRY_CHARS = 300

DirectoryMatchScope = Literal["all", "account"]
DirectoryMatchMissingReason = Literal[
    "unknown_account",
    "out_of_scope",
    "account_unsynced",
    "not_found",
]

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
    cf_account_id: str = ""
    cf_account_name: str = ""
    plan_name: str = ""
    zone_type: str = ""
    paused: Optional[bool] = None
    development_mode: str = ""
    created_on: str = ""
    activated_on: str = ""
    modified_on: str = ""
    original_name_servers: list[str] = Field(default_factory=list)
    synced_at: str = ""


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


class ZoneDirectoryMatchRequest(BaseModel):
    """按清单勾选目录域名的匹配请求体。"""

    scope: DirectoryMatchScope = "all"
    account: str = ""
    text: str
    normalize: bool = True


class ZoneDirectoryMatchInvalidItem(BaseModel):
    """清单中无法解析的行，line 从 1 起。"""

    line: int
    raw: str
    reason: str


class ZoneDirectoryMatchMissingItem(BaseModel):
    """清单中未命中目录缓存的条目。"""

    account: str = ""
    zone: str
    reason: DirectoryMatchMissingReason


class ZoneDirectoryMatchResponse(BaseModel):
    """按清单匹配目录缓存的只读响应。"""

    revision: int
    scope: DirectoryMatchScope
    account: str = ""
    normalize: bool
    accounts_total: int
    accounts_cached_total: int
    unsynced_accounts: list[str] = Field(default_factory=list)
    entries_total: int
    account_entries_total: int
    duplicate_total: int
    invalid_total: int
    invalid_items: list[ZoneDirectoryMatchInvalidItem] = Field(default_factory=list)
    matched_entries_total: int
    matched_total: int
    items: list[DirectoryZoneItem] = Field(default_factory=list)
    missing: list[ZoneDirectoryMatchMissingItem] = Field(default_factory=list)


class DirectorySyncParams(BaseModel):
    """同步运行生效的并发与限流参数。"""

    account_workers: int = DEFAULT_SYNC_ACCOUNT_WORKERS
    interval: float = DEFAULT_SYNC_REQUEST_INTERVAL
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


class ZoneDirectorySettings(BaseModel):
    """域名目录自动拉取与同步速度设置。"""

    auto_sync_enabled: bool = DEFAULT_AUTO_SYNC_ENABLED
    auto_sync_interval_minutes: int = DEFAULT_AUTO_SYNC_INTERVAL_MINUTES
    sync_account_workers: int = DEFAULT_SYNC_ACCOUNT_WORKERS
    sync_request_interval: float = DEFAULT_SYNC_REQUEST_INTERVAL
    updated_at: str = ""


class ZoneDirectorySettingsUpdate(BaseModel):
    """保存域名目录自动拉取与同步速度设置的请求体。"""

    auto_sync_enabled: bool
    auto_sync_interval_minutes: int
    sync_account_workers: int
    sync_request_interval: float

    @field_validator(
        "sync_account_workers", "sync_request_interval", mode="before"
    )
    @classmethod
    def _reject_bool_and_non_finite(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("必须为数值，不能为布尔值")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("必须为有限数值")
        return value


RefreshTaskStatus = Literal[
    "pending",
    "running",
    "cancelling",
    "done",
    "partial",
    "failed",
    "cancelled",
]
RefreshItemStatus = Literal[
    "pending",
    "refreshing",
    "done",
    "removed",
    "error",
    "cancelled",
]


class ZoneRefreshTarget(BaseModel):
    """单个待刷新的域名目标。"""

    account: str
    zone_id: str


class ZoneRefreshTaskCreate(BaseModel):
    """创建所选域名刷新任务的请求体。"""

    items: list[ZoneRefreshTarget] = Field(default_factory=list)


class ZoneRefreshParams(BaseModel):
    """刷新任务生效的并发与限流参数。"""

    workers: int = REFRESH_WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES


class ZoneRefreshItem(BaseModel):
    """单个域名的刷新状态。"""

    index: int
    account: str
    zone_id: str
    zone: str = ""
    status: RefreshItemStatus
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


class ZoneRefreshEvent(BaseModel):
    """刷新任务的结构化事件。"""

    ts: str
    level: EventLevel
    account: str = ""
    zone_id: str = ""
    message: str


class ZoneRefreshSnapshot(BaseModel):
    """所选域名刷新任务的可轮询快照。"""

    task_id: str
    status: RefreshTaskStatus
    run_seq: int = 0
    params: ZoneRefreshParams = Field(default_factory=ZoneRefreshParams)
    total: int = 0
    finished: int = 0
    done: int = 0
    removed: int = 0
    failed: int = 0
    retryable_failed: int = 0
    cancelled: int = 0
    in_flight: list[str] = Field(default_factory=list)
    items: list[ZoneRefreshItem] = Field(default_factory=list)
    events: list[ZoneRefreshEvent] = Field(default_factory=list)
    revision: int = 0
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    can_cancel: bool = False
    can_retry: bool = False
    error: str = ""


ExportScope = Literal["all", "selected"]
ExportTaskStatus = Literal[
    "pending",
    "discovering",
    "running",
    "cancelling",
    "done",
    "partial",
    "failed",
    "cancelled",
]
ExportItemStatus = Literal["pending", "running", "done", "error", "cancelled"]
ExportItemKind = Literal["zone", "account"]
ExportAccountStatus = Literal[
    "pending", "discovering", "done", "error", "cancelled"
]


class ZoneExportTarget(BaseModel):
    """单个待导出的域名目标。"""

    account: str
    zone_id: str


class ZoneExportTaskCreate(BaseModel):
    """创建在线详细导出任务的请求体。"""

    scope: ExportScope = "all"
    items: list[ZoneExportTarget] = Field(default_factory=list)


class ZoneExportTargetsRequest(BaseModel):
    """离线导出所选域名的请求体。"""

    items: list[ZoneExportTarget] = Field(default_factory=list)


class ZoneExportParams(BaseModel):
    """导出任务生效的并发与限流参数。"""

    workers: int = EXPORT_WORKERS
    interval: float = INTERVAL
    max_retries: int = MAX_RETRIES


class ZoneExportAccount(BaseModel):
    """账号发现阶段单个账号的状态与重试信息。"""

    account: str
    status: ExportAccountStatus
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


class ZoneExportItem(BaseModel):
    """单个导出条目的状态与结果摘要。"""

    index: int
    account: str
    zone_id: str
    zone: str = ""
    kind: ExportItemKind = "zone"
    status: ExportItemStatus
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
    synced_at: str = ""


class ZoneExportEvent(BaseModel):
    """导出任务的结构化事件。"""

    ts: str
    level: EventLevel
    account: str = ""
    zone_id: str = ""
    message: str


class ZoneExportSnapshot(BaseModel):
    """在线详细导出任务的可轮询快照。"""

    task_id: str
    scope: ExportScope = "all"
    status: ExportTaskStatus
    run_seq: int = 1
    params: ZoneExportParams = Field(default_factory=ZoneExportParams)
    accounts_total: int = 0
    accounts_finished: int = 0
    accounts_failed: int = 0
    total: int = 0
    finished: int = 0
    done: int = 0
    failed: int = 0
    retryable_failed: int = 0
    cancelled: int = 0
    in_flight: list[str] = Field(default_factory=list)
    accounts: list[ZoneExportAccount] = Field(default_factory=list)
    items: list[ZoneExportItem] = Field(default_factory=list)
    events: list[ZoneExportEvent] = Field(default_factory=list)
    exported_at: str = ""
    filename: str = ""
    can_cancel: bool = False
    can_retry: bool = False
    can_download: bool = False
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
