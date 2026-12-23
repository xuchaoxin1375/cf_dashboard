# -*- coding: utf-8 -*-
"""zone 解析与短 TTL 缓存。

Cloudflare 的 zone 列表在首屏会被账号切换、域名过滤、统计多处读取；
缓存 30 秒可减少重复 API 调用，创建/删除 zone 后由调用方失效。
"""

from __future__ import annotations

import time
from threading import Lock
from typing import Any, Optional

from pydantic import BaseModel

from .. import db, engine_adapter
from ..errors import InvalidInputError, NotFoundError
from ..pagination import Page

_CACHE_TTL = 30.0


class ZoneItem(BaseModel):
    name: str
    status: str
    id: str
    name_servers: list[str]


class ZoneListResponse(Page[ZoneItem]):
    account: str


class ZoneActivationCheckRequest(BaseModel):
    account: str = ""
    zone: str = ""


class ZoneActivationCheckResponse(BaseModel):
    account: str
    zone: str
    triggered: bool


class ZoneDeleteRequest(BaseModel):
    account: str = ""
    zone: str = ""


class ZoneDeleteResponse(BaseModel):
    account: str
    zone: str
    zone_id: str
    deleted: bool
_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = Lock()


def _cache_key(account: dict) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def get_zones(account: dict) -> list[dict]:
    """读取账号 zone 列表；30 秒内命中缓存，失败不缓存。"""
    key = _cache_key(account)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit is not None and now - hit[0] < _CACHE_TTL:
            return list(hit[1])
    zones = engine_adapter.get_zones(account)
    with _lock:
        _cache[key] = (time.monotonic(), list(zones))
    return list(zones)


def invalidate(account: Optional[str] = None) -> None:
    """失效单个账号或全部 zone 缓存。"""
    with _lock:
        if account is None:
            _cache.clear()
        else:
            _cache.pop(account, None)


def resolve_zone(account: dict, zone: str) -> tuple[str, str]:
    """在账号内按域名精确匹配 zone；不存在抛 NotFoundError，由应用层映射为 404。"""
    all_zones = get_zones(account)
    for item in all_zones:
        if str(item.get("name", "")).lower() == zone.strip().lower():
            return str(item.get("id", "")), str(item.get("name", zone))
    raise NotFoundError(f"域名不在该账号中: {zone}")


def remove_zone(account: dict[str, Any], zone: str) -> dict[str, Any]:
    """从账号永久删除单个 zone；删除后失效缓存并写审计。"""
    zone_name = (zone or "").strip()
    if not zone_name:
        raise InvalidInputError("请选择要移除的域名")
    account_name = str(
        account.get("name") or account.get("email") or "unknown"
    )
    zone_id, resolved = resolve_zone(account, zone_name)
    try:
        updater = engine_adapter.build_updater(account)
        updater.delete_zone(zone_id)
    except Exception as exc:  # noqa: BLE001 - 上游失败统一转 502
        raise engine_adapter.EngineError(f"移除域名失败: {exc}") from exc
    invalidate(account_name)
    try:
        db.audit(
            "single_delete",
            account=account_name,
            detail=f"zone {resolved} {zone_id}",
        )
    except Exception:  # noqa: BLE001 - 审计失败不影响删除结果
        pass
    return {
        "account": account_name,
        "zone": resolved,
        "zone_id": zone_id,
        "deleted": True,
    }
