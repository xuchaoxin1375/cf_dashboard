# -*- coding: utf-8 -*-
"""邮箱转发（Cloudflare Email Routing）编排。

目标地址是账号级资源：先添加并验证，验证通过后才允许对 zone 启用路由并
设置 catch-all。这里不复制引擎的 HTTP 细节，只组合适配层与引擎方法。
"""

from __future__ import annotations

import re
from typing import Any, Optional

from pydantic import BaseModel

from .. import engine_adapter
from ..errors import InvalidInputError, NotFoundError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_RULE_ADDRESS_MAX = 90


class EmailRoutingAddressBody(BaseModel):
    """添加邮箱转发目标。"""

    account: str = ""
    email: str = ""


class EmailRoutingCompleteBody(BaseModel):
    """验证通过后启用路由并设置 catch-all。"""

    account: str = ""
    zone: str = ""
    email: str = ""


class EmailRoutingAddressItem(BaseModel):
    id: str
    email: str
    verified: bool
    created: str
    modified: str


class EmailRoutingAddressesResponse(BaseModel):
    account: str
    account_email: str = ""
    total: int
    items: list[EmailRoutingAddressItem]
    target: Optional[EmailRoutingAddressItem] = None


class EmailRoutingAddAddressResponse(BaseModel):
    email: str
    found: bool
    verified: bool
    created: bool
    message: str
    account: str = ""


class EmailRoutingCatchAll(BaseModel):
    enabled: bool
    forward_to: list[str]
    name: str
    action_type: str = ""


class EmailRoutingRequiredRecord(BaseModel):
    type: str
    name: str
    content: str
    priority: Optional[int] = None


class EmailRoutingMXRecord(BaseModel):
    name: str
    content: str
    priority: Optional[int] = None


class EmailRoutingRule(BaseModel):
    id: str
    name: str
    enabled: bool
    matcher_type: str
    address: str
    action_type: str
    forward_to: list[str]
    source: str
    priority: Optional[int] = None
    editable: bool
    read_only_reason: str


class EmailRoutingStatusResponse(BaseModel):
    zone: str
    zone_id: str
    zone_status: str
    routing_enabled: bool
    settings_status: str
    support_subaddress: bool
    settings_error: str
    catch_all: EmailRoutingCatchAll
    catch_all_error: str
    required_records: list[EmailRoutingRequiredRecord]
    mx_records: list[EmailRoutingMXRecord]
    non_cloudflare_mx: list[str]
    records_error: str
    rules: list[EmailRoutingRule]
    rules_error: str
    account: str = ""


class EmailRoutingCompleteResponse(BaseModel):
    email: str
    status: str
    message: str
    records: list[str]
    account: str = ""
    zone: str = ""


class EmailRoutingDisableBody(BaseModel):
    account: str = ""
    zone: str = ""


class EmailRoutingDisableResponse(BaseModel):
    account: str
    zone: str
    changed: bool
    message: str


class EmailRoutingSettingsBody(BaseModel):
    account: str = ""
    zone: str = ""
    support_subaddress: bool


class EmailRoutingSettingsResponse(BaseModel):
    account: str
    zone: str
    enabled: bool
    support_subaddress: bool
    settings_status: str


class EmailRoutingCatchAllBody(BaseModel):
    account: str = ""
    zone: str = ""
    enabled: bool = True
    email: str = ""


class EmailRoutingCatchAllUpdateResponse(BaseModel):
    account: str
    zone: str
    catch_all: EmailRoutingCatchAll
    message: str


class EmailRoutingRuleCreateBody(BaseModel):
    account: str = ""
    zone: str = ""
    address: str = ""
    forward_to: str = ""
    enabled: bool = True
    name: str = ""


class EmailRoutingRuleUpdateBody(BaseModel):
    account: str = ""
    zone: str = ""
    address: Optional[str] = None
    forward_to: Optional[str] = None
    enabled: Optional[bool] = None


class EmailRoutingRuleMutationResponse(BaseModel):
    account: str
    zone: str
    rule: EmailRoutingRule
    message: str


class EmailRoutingRuleDeleteResponse(BaseModel):
    account: str
    zone: str
    id: str
    deleted: bool
    message: str


def normalize_email(raw: str) -> str:
    """校验并归一化目标邮箱；空值或格式错误抛 ValueError。"""
    email = (raw or "").strip()
    if not email:
        raise ValueError("请输入目标邮箱")
    if len(email) > 254 or ".." in email or not _EMAIL_RE.match(email):
        raise ValueError("目标邮箱格式不正确")
    return email.lower()


def account_email_of(account: dict[str, Any]) -> str:
    """返回规范化账号注册邮箱；未配置或格式无效时为空字符串。"""
    raw = str(account.get("account_email") or "").strip().lower()
    if not raw or len(raw) > 254 or ".." in raw or not _EMAIL_RE.match(raw):
        return ""
    return raw


def list_addresses(updater: Any) -> list[dict[str, Any]]:
    """读取账号下所有目标地址（已按适配层归一化）。"""
    return engine_adapter.list_email_routing_addresses(updater)


def find_address(items: list[dict[str, Any]], email: str) -> Optional[dict[str, Any]]:
    """在目标地址列表中按邮箱精确查找（忽略大小写）。"""
    target = (email or "").strip().lower()
    if not target:
        return None
    for item in items:
        if str(item.get("email", "")).strip().lower() == target:
            return item
    return None


def add_address(updater: Any, email: str) -> dict[str, Any]:
    """确保目标地址存在；新地址会触发 Cloudflare 验证邮件。"""
    target = normalize_email(email)
    items = list_addresses(updater)
    existing = find_address(items, target)
    if existing is not None:
        verified = bool(existing.get("verified"))
        return {
            "email": target,
            "found": True,
            "verified": verified,
            "created": False,
            "message": (
                "目标邮箱已验证，可以直接完成 catch-all 配置。"
                if verified
                else "目标邮箱已添加但尚未验证；请到收件箱（含垃圾箱）点击验证链接后刷新状态。"
            ),
        }
    try:
        updater.create_email_routing_address(target)
    except Exception as exc:  # noqa: BLE001
        # 并发创建时可能已被另一端添加；重读一次再判断，避免误报。
        try:
            items = list_addresses(updater)
            existing = find_address(items, target)
        except engine_adapter.EngineError:
            existing = None
        if existing is not None:
            return {
                "email": target,
                "found": True,
                "verified": bool(existing.get("verified")),
                "created": False,
                "message": "目标邮箱已存在；请检查验证状态。",
            }
        raise engine_adapter.EngineError(f"添加目标邮箱失败: {exc}") from exc
    try:
        items = list_addresses(updater)
        created = find_address(items, target)
    except engine_adapter.EngineError:
        created = None
    return {
        "email": target,
        "found": created is not None,
        "verified": bool(created.get("verified")) if created else False,
        "created": True,
        "message": (
            "已添加目标邮箱，Cloudflare 已发送验证邮件；"
            "请到收件箱（含垃圾箱）点击验证链接，然后刷新状态。"
        ),
    }


def _zone_data(updater: Any, zone_id: str) -> dict[str, Any]:
    raw = updater.get_zone(zone_id)
    if isinstance(raw, dict):
        result = raw.get("result", raw)
        if isinstance(result, dict):
            return result
    return {}


def _required_records(updater: Any, zone_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in updater.get_email_routing_required_records(zone_id):
        if not isinstance(record, dict):
            continue
        rows.append(
            {
                "type": str(record.get("type", "")),
                "name": str(record.get("name", "")),
                "content": str(record.get("content", "")),
                "priority": record.get("priority"),
            }
        )
    return rows


def zone_status(updater: Any, zone_id: str, zone_name: str) -> dict[str, Any]:
    """汇总 zone 的邮箱路由状态、catch-all、命名规则与现有 MX 冲突。"""
    try:
        zone = _zone_data(updater, zone_id)
    except Exception as exc:  # noqa: BLE001
        raise engine_adapter.EngineError(f"读取域名状态失败: {exc}") from exc
    settings_error = ""
    settings: dict[str, Any] = {}
    try:
        settings = engine_adapter.get_email_routing_settings(
            updater, zone_id, raise_errors=True
        )
    except Exception as exc:  # noqa: BLE001 - 单项失败保留其余字段
        settings_error = str(exc)
    catch_all_error = ""
    try:
        catch_all = engine_adapter.get_email_routing_catch_all(
            updater, zone_id, raise_errors=True
        )
    except Exception as exc:  # noqa: BLE001
        catch_all_error = str(exc)
        catch_all = engine_adapter.normalize_email_routing_catch_all({})
    rules_error = ""
    rules: list[dict[str, Any]] = []
    try:
        rules = engine_adapter.list_email_routing_rules(updater, zone_id)
    except Exception as exc:  # noqa: BLE001
        rules_error = str(exc)
    records_error = ""
    required: list[dict[str, Any]] = []
    try:
        required = _required_records(updater, zone_id)
    except Exception as exc:  # noqa: BLE001
        records_error = str(exc)
    mx_records: list[dict[str, Any]] = []
    try:
        for record in updater.get_dns_records(zone_id, "MX"):
            if not isinstance(record, dict):
                continue
            mx_records.append(
                {
                    "name": str(record.get("name", "")),
                    "content": str(record.get("content", "")),
                    "priority": record.get("priority"),
                }
            )
    except Exception as exc:  # noqa: BLE001
        records_error = records_error or str(exc)
    non_cloudflare_mx = [
        item["content"]
        for item in mx_records
        if "mx.cloudflare.net" not in str(item.get("content", "")).lower()
    ]
    return {
        "zone": zone_name,
        "zone_id": zone_id,
        "zone_status": str(zone.get("status", "")),
        "routing_enabled": bool(settings.get("enabled")),
        "settings_status": str(settings.get("status") or ""),
        "support_subaddress": bool(settings.get("support_subaddress")),
        "settings_error": settings_error,
        "catch_all": catch_all,
        "catch_all_error": catch_all_error,
        "required_records": required,
        "mx_records": mx_records,
        "non_cloudflare_mx": non_cloudflare_mx,
        "records_error": records_error,
        "rules": rules,
        "rules_error": rules_error,
    }


def complete(updater: Any, zone_id: str, zone_name: str, email: str) -> dict[str, Any]:
    """验证通过后启用路由并设置 catch-all（幂等）。"""
    target = normalize_email(email)
    items = list_addresses(updater)
    address = find_address(items, target)
    if address is None:
        raise ValueError("目标邮箱尚未添加；请先添加并完成验证")
    if not bool(address.get("verified")):
        raise ValueError(
            "目标邮箱尚未验证；请到收件箱点击 Cloudflare 验证链接后刷新状态"
        )
    try:
        zone = _zone_data(updater, zone_id)
    except Exception as exc:  # noqa: BLE001
        raise engine_adapter.EngineError(f"读取域名状态失败: {exc}") from exc
    zone_state = str(zone.get("status", ""))
    if zone_state != "active":
        raise ValueError(
            f"域名状态为 {zone_state or '未知'}；Email Routing 要求 zone 为 active"
        )
    try:
        status, message, records = updater.configure_email_routing(
            zone_id, zone_name, target
        )
    except Exception as exc:  # noqa: BLE001
        raise engine_adapter.EngineError(f"配置邮箱路由失败: {exc}") from exc
    if status == "error":
        raise engine_adapter.EngineError(message or "配置邮箱路由失败")
    if status == "pending_verification":
        raise ValueError(message or "目标邮箱尚未验证")
    return {"email": target, "status": status, "message": message, "records": records}


def disable_email_routing(
    updater: Any, zone_id: str
) -> dict[str, Any]:
    """停用当前域名 Email Routing；未启用时幂等返回 changed=false。"""
    settings = engine_adapter.get_email_routing_settings(
        updater, zone_id, raise_errors=True
    )
    if not bool(settings.get("enabled")):
        return {"changed": False, "message": "Email Routing 当前未启用，无需停用"}
    engine_adapter.disable_email_routing(updater, zone_id)
    return {
        "changed": True,
        "message": "已停用 Email Routing，并移除 Cloudflare 管理的路由 DNS 记录",
    }


def update_settings(
    updater: Any, zone_id: str, *, support_subaddress: bool
) -> dict[str, Any]:
    """更新域名子地址开关并返回归一化设置。"""
    return engine_adapter.update_email_routing_settings(
        updater, zone_id, support_subaddress=support_subaddress
    )


def _require_verified_target(updater: Any, raw: str) -> str:
    try:
        target = normalize_email(raw)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc
    items = list_addresses(updater)
    address = find_address(items, target)
    if address is None:
        raise InvalidInputError(
            f"转发目标邮箱尚未添加：{target}；请先添加并完成验证"
        )
    if not bool(address.get("verified")):
        raise InvalidInputError(
            f"转发目标邮箱尚未验证：{target}；请到收件箱点击验证链接后刷新状态"
        )
    return target


def normalize_rule_address(raw: str, zone_name: str) -> str:
    """规范化按前缀规则收件地址；仅接受当前域名或其子域名。"""
    text = (raw or "").strip().lower()
    if not text:
        raise InvalidInputError("请输入收件地址")
    zone = (zone_name or "").strip().lower()
    if not zone:
        raise InvalidInputError("当前域名无效，无法校验收件地址")
    if "@" in text:
        try:
            address = normalize_email(text)
        except ValueError as exc:
            raise InvalidInputError("收件地址格式不正确") from exc
        local, _, domain = address.partition("@")
    else:
        local = text
        if (
            not local
            or len(local) > 64
            or local.startswith(".")
            or local.endswith(".")
            or ".." in local
        ):
            raise InvalidInputError("收件地址本地部分格式不正确")
        address = f"{local}@{zone}"
        domain = zone
    if not local or not re.match(r"^[^@\s]+$", local):
        raise InvalidInputError("收件地址格式不正确")
    if len(address) > _RULE_ADDRESS_MAX:
        raise InvalidInputError(
            f"收件地址过长（最多 {_RULE_ADDRESS_MAX} 个字符）"
        )
    if domain != zone and not domain.endswith("." + zone):
        raise InvalidInputError("收件地址必须属于当前域名或其子域名")
    return address


def set_catch_all(
    updater: Any, zone_id: str, *, enabled: bool, email: str = ""
) -> dict[str, Any]:
    """启用并转发到已验证目标，或停用并保留现有动作。"""
    if enabled:
        target = _require_verified_target(updater, email)
        catch_all = engine_adapter.set_email_routing_catch_all(
            updater, zone_id, enabled=True, forward_email=target
        )
        return {
            "catch_all": catch_all,
            "message": f"catch-all 已启用并转发到 {target}",
        }
    catch_all = engine_adapter.set_email_routing_catch_all(
        updater, zone_id, enabled=False
    )
    return {
        "catch_all": catch_all,
        "message": "catch-all 已停用（保留现有动作）",
    }


def create_rule(
    updater: Any,
    zone_id: str,
    zone_name: str,
    *,
    address: str,
    forward_to: str,
    enabled: bool = True,
    name: str = "",
) -> dict[str, Any]:
    """创建 literal to + forward 命名规则。"""
    rule_address = normalize_rule_address(address, zone_name)
    rules = engine_adapter.list_email_routing_rules(updater, zone_id)
    for item in rules:
        if (
            str(item.get("address", "")).strip().lower()
            == rule_address.lower()
        ):
            raise InvalidInputError(f"该收件地址已存在转发规则：{rule_address}")
    target = _require_verified_target(updater, forward_to)
    rule = engine_adapter.create_email_routing_rule(
        updater,
        zone_id,
        address=rule_address,
        forward_email=target,
        name=name.strip(),
        enabled=bool(enabled),
    )
    return {
        "rule": rule,
        "message": f"已创建转发规则 {rule_address} → {target}",
    }


def update_rule(
    updater: Any,
    zone_id: str,
    zone_name: str,
    rule_id: str,
    *,
    address: Optional[str] = None,
    forward_to: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> dict[str, Any]:
    """修改规则收件地址、转发目标或启停状态，至少一项实际变更。"""
    identifier = (rule_id or "").strip()
    if not identifier:
        raise InvalidInputError("路由规则 ID 不能为空")
    rules = engine_adapter.list_email_routing_rules(updater, zone_id)
    current = next(
        (item for item in rules if item.get("id") == identifier), None
    )
    if current is None:
        raise NotFoundError(f"路由规则不存在: {identifier}")
    if not current.get("editable"):
        reason = str(current.get("read_only_reason") or "该规则只读")
        raise InvalidInputError(f"规则不可修改：{reason}")
    if address is None and forward_to is None and enabled is None:
        raise InvalidInputError("至少需要修改收件地址、转发目标或启停状态中的一项")
    current_address = str(current.get("address") or "")
    current_forward_list = current.get("forward_to") or []
    current_forward = (
        str(current_forward_list[0]) if current_forward_list else ""
    )
    current_enabled = bool(current.get("enabled"))
    new_address = (
        current_address
        if address is None
        else normalize_rule_address(address, zone_name)
    )
    new_forward = (
        current_forward
        if forward_to is None
        else _require_verified_target(updater, forward_to)
    )
    new_enabled = current_enabled if enabled is None else bool(enabled)
    address_changed = (
        new_address.strip().lower() != current_address.strip().lower()
    )
    forward_changed = (
        new_forward.strip().lower() != current_forward.strip().lower()
    )
    enabled_changed = new_enabled != current_enabled
    if not (address_changed or forward_changed or enabled_changed):
        raise InvalidInputError("没有需要保存的变更")
    if address_changed:
        for item in rules:
            if item.get("id") == identifier:
                continue
            if (
                str(item.get("address", "")).strip().lower()
                == new_address.lower()
            ):
                raise InvalidInputError(
                    f"该收件地址已存在转发规则：{new_address}"
                )
    rule = engine_adapter.update_email_routing_rule(
        updater,
        zone_id,
        identifier,
        enabled=new_enabled,
        address=new_address,
        forward_email=new_forward,
    )
    return {"rule": rule, "message": f"已保存转发规则 {new_address}"}


def delete_rule(updater: Any, zone_id: str, rule_id: str) -> dict[str, Any]:
    """删除可编辑的转发规则。"""
    identifier = (rule_id or "").strip()
    if not identifier:
        raise InvalidInputError("路由规则 ID 不能为空")
    rules = engine_adapter.list_email_routing_rules(updater, zone_id)
    current = next(
        (item for item in rules if item.get("id") == identifier), None
    )
    if current is None:
        raise NotFoundError(f"路由规则不存在: {identifier}")
    if not current.get("editable"):
        reason = str(current.get("read_only_reason") or "该规则只读")
        raise InvalidInputError(f"规则不可删除：{reason}")
    engine_adapter.delete_email_routing_rule(updater, zone_id, identifier)
    label = str(current.get("address") or identifier)
    return {
        "id": identifier,
        "deleted": True,
        "message": f"已删除转发规则 {label}",
    }
