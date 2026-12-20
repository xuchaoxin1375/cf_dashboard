# -*- coding: utf-8 -*-
"""批量建域的 API 契约模型与请求预校验。

字段、枚举与错误文案以 webui/API_CONTRACT.md 为准。
请求体只做类型与结构校验；业务范围校验集中在 prepare_batch_create，
以便统一返回 400 + 可读 detail，而不是 Pydantic 的 422 数组。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

MAX_BATCH_CREATE = 50
MIN_WORKERS = 1
MAX_WORKERS = 20
MAX_INTERVAL_SECONDS = 60.0
MAX_RETRIES_LIMIT = 10

TaskStatus = Literal[
    "pending",
    "running",
    "cancelling",
    "done",
    "partial",
    "failed",
    "cancelled",
]
TaskPhase = Literal[
    "queued",
    "checking_existing",
    "creating",
    "cancelling",
    "finished",
]
ItemStatus = Literal[
    "queued",
    "in_flight",
    "retrying",
    "created",
    "skipped",
    "error",
    "cancelled",
]
EventLevel = Literal["info", "success", "warning", "error"]
ErrorKind = Literal[
    "",
    "invalid_domain",
    "already_exists",
    "rate_limit",
    "server_error",
    "network_error",
    "cancelled",
    "manual",
]
RetryKind = Literal["", "rate_limit", "server_error", "network_error"]


class ZoneBatchTaskCreate(BaseModel):
    """创建批量建域任务的请求体。"""

    account: str = ""
    domains: list[str] = Field(default_factory=list)
    skip_existing: bool = True
    workers: int = 2
    interval: float = 0.5
    max_retries: int = 5


class ZoneBatchParams(BaseModel):
    """任务实际生效的并发与限流参数。"""

    workers: int
    interval: float
    max_retries: int


class ZoneBatchItem(BaseModel):
    """单个域名的处理状态。"""

    index: int
    domain: str
    status: ItemStatus
    message: str = ""
    zone_id: str = ""
    zone_status: str = ""
    nameservers: list[str] = Field(default_factory=list)
    retryable: bool = False
    error_kind: ErrorKind = ""
    attempts: int = 0
    retry_delay: float = 0.0
    retry_until: str = ""
    retry_kind: RetryKind = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0


class ZoneBatchEvent(BaseModel):
    """结构化执行事件，用于进度时间线。"""

    ts: str
    level: EventLevel
    domain: str = ""
    message: str


class ZoneBatchSnapshot(BaseModel):
    """批量建域任务的可轮询快照。"""

    batch_id: str
    account: str
    status: TaskStatus
    phase: TaskPhase
    params: ZoneBatchParams
    skip_existing: bool
    total: int
    processed: int
    created: int
    skipped: int
    failed: int
    cancelled: int
    retryable_failed: int
    queued: int
    retrying: int
    in_flight: list[str] = Field(default_factory=list)
    can_cancel: bool
    can_continue: bool
    can_retry: bool
    items: list[ZoneBatchItem] = Field(default_factory=list)
    events: list[ZoneBatchEvent] = Field(default_factory=list)
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    run_seq: int = 0
    create_total: int = 0
    create_done: int = 0
    create_elapsed_ms: int = 0


@dataclass(frozen=True)
class PreparedZoneBatch:
    """通过业务校验后的创建参数。"""

    account: str
    domains: tuple[str, ...]
    skip_existing: bool
    workers: int
    interval: float
    max_retries: int


def prepare_batch_create(payload: ZoneBatchTaskCreate) -> PreparedZoneBatch:
    """校验创建请求；失败抛出 ValueError，由路由统一映射 400。"""
    account_name = (payload.account or "").strip()
    if not account_name:
        raise ValueError("请选择目标账号")

    domains = [str(item).strip() for item in payload.domains if str(item).strip()]
    if not domains:
        raise ValueError("至少填写一个域名")
    if len(domains) > MAX_BATCH_CREATE:
        raise ValueError(f"单次最多添加 {MAX_BATCH_CREATE} 个域名，请分批提交")

    workers = int(payload.workers)
    if workers < MIN_WORKERS or workers > MAX_WORKERS:
        raise ValueError(f"并发数需为 {MIN_WORKERS}~{MAX_WORKERS} 的整数")

    try:
        interval = float(payload.interval)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"请求间隔需为 0~{MAX_INTERVAL_SECONDS:g} 秒") from exc
    if not math.isfinite(interval) or interval < 0 or interval > MAX_INTERVAL_SECONDS:
        raise ValueError(f"请求间隔需为 0~{MAX_INTERVAL_SECONDS:g} 秒")

    max_retries = int(payload.max_retries)
    if max_retries < 0 or max_retries > MAX_RETRIES_LIMIT:
        raise ValueError(f"最大重试次数需为 0~{MAX_RETRIES_LIMIT} 的整数")

    return PreparedZoneBatch(
        account=account_name,
        domains=tuple(domains),
        skip_existing=bool(payload.skip_existing),
        workers=workers,
        interval=interval,
        max_retries=max_retries,
    )
