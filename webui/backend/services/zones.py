# -*- coding: utf-8 -*-
"""zone 解析与目录快照门面。

单账号接口、记录/邮箱转发解析与删除接口都复用跨账号域名目录的快照存储；
本模块保留原有函数签名，不维护第二份 zone 缓存。
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel

from .. import db, deps, engine_adapter
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..pagination import Page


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
    zone_id: str = ""


class ZoneDeleteResponse(BaseModel):
    account: str
    zone: str
    zone_id: str
    deleted: bool


def get_zones(account: dict) -> list[dict]:
    """读取账号 zone 列表；复用目录快照，新鲜命中，缺失或过期时单飞回源。"""
    return deps.get_zone_directory_store().get_zones(account)


def invalidate(account: Optional[str] = None) -> None:
    """失效单个账号或全部目录快照（内存与 SQLite）。"""
    deps.get_zone_directory_store().invalidate(account)


def resolve_zone(account: dict, zone: str) -> tuple[str, str]:
    """在账号内按域名精确匹配 zone；不存在抛 NotFoundError，由应用层映射为 404。"""
    all_zones = get_zones(account)
    for item in all_zones:
        if str(item.get("name", "")).lower() == zone.strip().lower():
            return str(item.get("id", "")), str(item.get("name", zone))
    raise NotFoundError(f"域名不在该账号中: {zone}")


def remove_zone(
    account: dict[str, Any], zone: str, zone_id: str = ""
) -> dict[str, Any]:
    """从账号永久删除单个 zone；成功后精确移除快照项并写审计。"""
    zone_name = (zone or "").strip()
    if not zone_name:
        raise InvalidInputError("请选择要移除的域名")
    account_name = str(
        account.get("name") or account.get("email") or "unknown"
    )
    resolved_id, resolved = resolve_zone(account, zone_name)
    expected_id = (zone_id or "").strip()
    if expected_id and expected_id != resolved_id:
        raise StateConflictError("域名信息已变化，请刷新列表后重试")
    try:
        updater = engine_adapter.build_updater(account)
        updater.delete_zone(resolved_id)
    except Exception as exc:  # noqa: BLE001 - 上游失败统一转 502
        raise engine_adapter.EngineError(f"移除域名失败: {exc}") from exc
    deps.get_zone_directory_store().remove_zone_from_snapshot(
        account_name, resolved_id, resolved
    )
    try:
        db.audit(
            "single_delete",
            account=account_name,
            detail=f"zone {resolved} {resolved_id}",
        )
    except Exception:  # noqa: BLE001 - 审计失败不影响删除结果
        pass
    return {
        "account": account_name,
        "zone": resolved,
        "zone_id": resolved_id,
        "deleted": True,
    }
