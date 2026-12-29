# -*- coding: utf-8 -*-
"""记录领域：读取缓存、名称归一化、记录校验与请求/响应模型。"""

from __future__ import annotations

import time
from threading import Lock
from typing import Any, Optional

from pydantic import BaseModel, Field

from .. import engine_adapter
from ..pagination import Page

# 排序/筛选/翻页不应反复向 Cloudflare 拉取同一 zone 的全量记录。
# 缓存只驻内存，写入与任务结束由调用方失效；显式刷新可绕过。
_CACHE_TTL = 30.0
_cache: dict[tuple[str, str, str], tuple[float, list[dict[str, Any]]]] = {}
_lock = Lock()

RECORD_TYPES = {
    "A",
    "AAAA",
    "CNAME",
    "TXT",
    "MX",
    "NS",
    "CAA",
    "SRV",
    "PTR",
    "HTTPS",
    "SVCB",
}

PROXIABLE_TYPES = {"A", "AAAA", "CNAME"}


class RecordPatch(BaseModel):
    """单条 PATCH：省略字段沿用原值（与 Cloudflare 网页版对齐）。"""

    account: str = ""
    zone: str = ""
    id: str = ""
    name: Optional[str] = None
    type: Optional[str] = None
    content: Optional[str] = None
    proxied: Optional[bool] = None
    ttl: Optional[int] = None
    comment: Optional[str] = None
    priority: Optional[int] = None


class SingleRecord(BaseModel):
    account: str = ""
    zone: str = ""
    name: str = ""
    type: str = "A"
    content: str = ""
    proxied: bool = False
    ttl: int = 1
    comment: str = ""
    priority: Optional[int] = None


class RecordBody(BaseModel):
    """批量恢复与导入的单条载荷（不含账号域名，目标由路径参数给出）。"""

    name: str = ""
    type: str = "A"
    content: str = ""
    proxied: bool = False
    ttl: int = 1
    comment: str = ""
    priority: Optional[int] = None


class BulkDelete(BaseModel):
    account: str = ""
    zone: str = ""
    ids: list[str] = Field(default_factory=list)


class BulkUpdate(BaseModel):
    """按记录 ID 批量改属性或内容；content 为选中记录精确改写。"""

    account: str = ""
    zone: str = ""
    ids: list[str] = Field(default_factory=list)
    proxied: Optional[bool] = None
    ttl: Optional[int] = None
    content: Optional[str] = None


class RecordExport(BaseModel):
    """记录导出：有 ids 导出选中项，否则按筛选条件导出当前范围。"""

    account: str = ""
    zone: str = ""
    ids: list[str] = Field(default_factory=list)
    type: str = "ALL"
    search: str = ""
    proxied: str = "all"
    conditions: list[str] = Field(default_factory=list)
    match: str = "all"


class BulkRestore(BaseModel):
    account: str = ""
    zone: str = ""
    records: list[RecordBody] = Field(default_factory=list)


class RecordImport(BaseModel):
    account: str = ""
    zone: str = ""
    records: list[RecordBody] = Field(default_factory=list)
    dry_run: bool = True


class RecordRefreshRequest(BaseModel):
    account: str = ""
    zone: str = ""


class SlimRecord(BaseModel):
    id: str
    type: str
    name: str
    content: str
    ttl: int = 1
    proxied: bool = False
    comment: str = ""
    priority: Optional[int] = None


class RecordListResponse(Page[SlimRecord]):
    account: str
    zone: str


class RecordAllResponse(RecordListResponse):
    truncated: bool


class RecordSelectionResponse(BaseModel):
    """服务端分页记录表的选择快照：当前筛选全部匹配精简记录与总数。"""

    account: str
    zone: str
    total: int
    items: list[SlimRecord]


class RecordRefreshResponse(BaseModel):
    account: str
    zone: str
    refreshed: bool


class RecordUpsertResponse(BaseModel):
    status: str
    message: str


class RecordPatchResponse(BaseModel):
    status: str
    message: str
    record: SlimRecord


class RecordDeleteResponse(BaseModel):
    status: str


class BulkItemError(BaseModel):
    id: str
    error: str


class BulkDeleteResponse(BaseModel):
    deleted: list[SlimRecord]
    failed: list[BulkItemError]
    total: int


class BulkUpdateResponse(BaseModel):
    updated: list[str]
    prev: list[SlimRecord]
    failed: list[BulkItemError]
    total: int


class RestoreItem(BaseModel):
    index: int
    id: str


class RestoreFailed(BaseModel):
    index: int
    error: str


class BulkRestoreResponse(BaseModel):
    restored: list[RestoreItem]
    failed: list[RestoreFailed]
    total: int


class ImportPreviewResponse(BaseModel):
    checked: int
    errors: list[str]


class ImportFailed(BaseModel):
    index: int
    error: str


class RecordImportResponse(BaseModel):
    added: int
    updated: int
    unchanged: int
    failed: list[ImportFailed]
    total: int


def _account_key(account: dict[str, Any]) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def load_records(
    account: dict[str, Any],
    zone_id: str,
    record_type: str = "ALL",
    *,
    refresh: bool = False,
) -> list[dict[str, Any]]:
    """读取 zone 记录；30 秒内命中缓存，失败不缓存。"""
    key = (_account_key(account), str(zone_id), (record_type or "ALL").upper())
    if not refresh:
        with _lock:
            hit = _cache.get(key)
            if hit is not None and time.monotonic() - hit[0] < _CACHE_TTL:
                return [dict(item) for item in hit[1]]
    records = engine_adapter.get_records(account, zone_id, record_type)
    with _lock:
        _cache[key] = (time.monotonic(), [dict(item) for item in records])
    return records


def invalidate(
    account: Optional[dict[str, Any]] = None,
    zone_id: Optional[str] = None,
) -> None:
    """失效指定账号/域名的缓存；不传账号时清空全部。"""
    if account is None:
        with _lock:
            _cache.clear()
        return
    account_key = _account_key(account)
    wanted_zone = str(zone_id) if zone_id is not None else None
    with _lock:
        for key in list(_cache):
            if key[0] != account_key:
                continue
            if wanted_zone is not None and key[1] != wanted_zone:
                continue
            _cache.pop(key, None)


def canon_name(name: str, zone_name: str) -> str:
    """写路径名称归一化为完整域名。

    编辑器按参考稿使用短名（`@` 表根域名）；接口写入统一转完整域名，
    与读取路径的原始格式一致，避免改名语义漂移。
    """
    short = (name or "").strip()
    zone = (zone_name or "").strip()
    if not short or short == "@":
        return zone
    if not zone:
        return short
    low, zlow = short.lower(), zone.lower()
    if low == zlow or low.endswith("." + zlow):
        return short
    if "." not in short:
        return f"{short}.{zone}"
    return short


def validate_single_record(payload: dict[str, Any]) -> Optional[str]:
    """单条记录校验，返回错误信息；与 Cloudflare 网页版对齐。"""
    rtype = str(payload.get("type", "")).upper().strip()
    if rtype not in RECORD_TYPES:
        return f"不支持的记录类型: {rtype or '(空)'}"
    content = str(payload.get("content", "") or "").strip()
    if not content:
        return "记录内容不能为空"
    try:
        proxied = bool(payload.get("proxied", False))
    except Exception:
        return "proxied 必须为布尔值"
    if proxied and rtype not in PROXIABLE_TYPES:
        return f"{rtype} 不可开代理，仅 A/AAAA/CNAME 可开"
    try:
        ttl = int(payload.get("ttl", 1) or 1)
    except (TypeError, ValueError):
        return "TTL 必须为整数"
    if proxied and ttl != 1:
        return "代理开时 TTL 锁定为 1（自动）"
    if ttl != 1 and not 60 <= ttl <= 86400:
        return "TTL 仅允许 1（自动）或 60~86400"
    comment = payload.get("comment", "")
    if comment is None:
        comment = ""
    if not isinstance(comment, str):
        return "备注必须为文本"
    if len(comment) > 100:
        return f"备注至多 100 字（当前 {len(comment)} 字）：请删减后重试"
    prio = payload.get("priority", None)
    if prio is not None:
        try:
            prio = int(prio)
        except (TypeError, ValueError):
            return "优先级必须为整数"
        if not 0 <= prio <= 65535:
            return f"优先级须为 0~65535（当前 {prio}）"
        if rtype != "MX":
            return f"优先级仅 MX 记录可用，{rtype} 记录请勿填写"
    return None


def import_item_error(index: int, item: Any) -> Optional[str]:
    """导入/恢复条目的单条校验；返回错误文本或 None。"""
    name = (item.name or "").strip()
    if not name:
        return f"第{index}条：名称必填"
    err = validate_single_record(
        {
            "type": (item.type or "").upper().strip(),
            "content": item.content,
            "proxied": bool(item.proxied),
            "ttl": int(item.ttl or 1),
            "comment": item.comment or "",
            "priority": item.priority,
        }
    )
    return f"第{index}条：{err}" if err else None
