# -*- coding: utf-8 -*-
"""邮箱转发目标与 zone 路由状态路由。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .. import deps, engine_adapter
from ..auth import require_auth
from ..services import email_routing
from ..services import records as records_service
from ..services.accounts import lookup_accounts
from ..services.email_routing import (
    EmailRoutingAddAddressResponse,
    EmailRoutingAddressBody,
    EmailRoutingAddressesResponse,
    EmailRoutingCatchAllBody,
    EmailRoutingCatchAllUpdateResponse,
    EmailRoutingCompleteBody,
    EmailRoutingCompleteResponse,
    EmailRoutingDisableBody,
    EmailRoutingDisableResponse,
    EmailRoutingRuleCreateBody,
    EmailRoutingRuleDeleteResponse,
    EmailRoutingRuleMutationResponse,
    EmailRoutingRuleUpdateBody,
    EmailRoutingSettingsBody,
    EmailRoutingSettingsResponse,
    EmailRoutingStatusResponse,
)
from ..services.zones import resolve_zone

router = APIRouter(dependencies=[Depends(require_auth)])


def _updater(account: dict[str, Any]) -> Any:
    return engine_adapter.build_updater(
        account,
        proxy_pool=deps.get_proxy_pool(),
    )


@router.get(
    "/api/v1/email-routing/addresses",
    response_model=EmailRoutingAddressesResponse,
)
def addresses(account: str, email: str = "") -> dict[str, Any]:
    """账号级目标地址；email 可选，用于返回单条目标的验证状态。"""
    matched = lookup_accounts([account])
    try:
        updater = _updater(matched[0])
        items = email_routing.list_addresses(updater)
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    target = email_routing.find_address(items, email) if email else None
    return {
        "account": account,
        "account_email": email_routing.account_email_of(matched[0]),
        "total": len(items),
        "items": items,
        "target": target,
    }


@router.get(
    "/api/v1/email-routing/status",
    response_model=EmailRoutingStatusResponse,
)
def status(account: str, zone: str) -> dict[str, Any]:
    """zone 的路由开关、catch-all、所需记录与 MX 冲突。"""
    matched = lookup_accounts([account])
    zone_id, zone_name = resolve_zone(matched[0], zone)
    try:
        updater = _updater(matched[0])
        data = email_routing.zone_status(updater, zone_id, zone_name)
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    data["account"] = account
    return data


@router.post(
    "/api/v1/email-routing/addresses",
    response_model=EmailRoutingAddAddressResponse,
)
def add_address(payload: EmailRoutingAddressBody) -> dict[str, Any]:
    """添加目标地址；新地址会触发 Cloudflare 验证邮件。"""
    matched = lookup_accounts([payload.account])
    try:
        updater = _updater(matched[0])
        result = email_routing.add_address(updater, payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    result["account"] = payload.account
    return result


@router.post(
    "/api/v1/email-routing/complete",
    response_model=EmailRoutingCompleteResponse,
)
def complete(payload: EmailRoutingCompleteBody) -> dict[str, Any]:
    """目标邮箱验证通过后，启用路由并设置 catch-all。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    try:
        updater = _updater(matched[0])
        result = email_routing.complete(updater, zone_id, zone_name, payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    records_service.invalidate(matched[0], zone_id)
    result["account"] = payload.account
    result["zone"] = zone_name
    return result


@router.post(
    "/api/v1/email-routing/disable",
    response_model=EmailRoutingDisableResponse,
)
def disable(payload: EmailRoutingDisableBody) -> dict[str, Any]:
    """停用域名 Email Routing；已停用时幂等返回 changed=false。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    updater = _updater(matched[0])
    result = email_routing.disable_email_routing(updater, zone_id)
    if result.get("changed"):
        records_service.invalidate(matched[0], zone_id)
    return {
        "account": payload.account,
        "zone": zone_name,
        **result,
    }


@router.put(
    "/api/v1/email-routing/settings",
    response_model=EmailRoutingSettingsResponse,
)
def update_settings(payload: EmailRoutingSettingsBody) -> dict[str, Any]:
    """更新域名子地址开关；enabled 不作为设置开关。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    updater = _updater(matched[0])
    result = email_routing.update_settings(
        updater, zone_id, support_subaddress=payload.support_subaddress
    )
    return {
        "account": payload.account,
        "zone": zone_name,
        **result,
    }


@router.put(
    "/api/v1/email-routing/catch-all",
    response_model=EmailRoutingCatchAllUpdateResponse,
)
def set_catch_all(payload: EmailRoutingCatchAllBody) -> dict[str, Any]:
    """启用 catch-all 并转发到已验证目标，或停用并保留现有动作。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    updater = _updater(matched[0])
    result = email_routing.set_catch_all(
        updater,
        zone_id,
        enabled=payload.enabled,
        email=payload.email,
    )
    return {
        "account": payload.account,
        "zone": zone_name,
        **result,
    }


@router.post(
    "/api/v1/email-routing/rules",
    response_model=EmailRoutingRuleMutationResponse,
)
def create_rule(payload: EmailRoutingRuleCreateBody) -> dict[str, Any]:
    """创建按前缀的 literal 转发规则。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    updater = _updater(matched[0])
    result = email_routing.create_rule(
        updater,
        zone_id,
        zone_name,
        address=payload.address,
        forward_to=payload.forward_to,
        enabled=payload.enabled,
        name=payload.name,
    )
    return {
        "account": payload.account,
        "zone": zone_name,
        **result,
    }


@router.put(
    "/api/v1/email-routing/rules/{rule_id}",
    response_model=EmailRoutingRuleMutationResponse,
)
def update_rule(
    rule_id: str, payload: EmailRoutingRuleUpdateBody
) -> dict[str, Any]:
    """修改规则收件地址、转发目标与启停状态。"""
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    updater = _updater(matched[0])
    result = email_routing.update_rule(
        updater,
        zone_id,
        zone_name,
        rule_id,
        address=payload.address,
        forward_to=payload.forward_to,
        enabled=payload.enabled,
    )
    return {
        "account": payload.account,
        "zone": zone_name,
        **result,
    }


@router.delete(
    "/api/v1/email-routing/rules/{rule_id}",
    response_model=EmailRoutingRuleDeleteResponse,
)
def delete_rule(
    rule_id: str, account: str, zone: str
) -> dict[str, Any]:
    """删除可编辑的转发规则。"""
    matched = lookup_accounts([account])
    zone_id, zone_name = resolve_zone(matched[0], zone)
    updater = _updater(matched[0])
    result = email_routing.delete_rule(updater, zone_id, rule_id)
    return {
        "account": account,
        "zone": zone_name,
        **result,
    }
