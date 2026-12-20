# -*- coding: utf-8 -*-
"""账号查找与界面摘要。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from .. import deps, engine_adapter
from ..errors import InvalidInputError


class AccountItem(BaseModel):
    name: str
    auth: str
    email: str
    secret: str
    has_secret: bool


class AccountsResponse(BaseModel):
    items: list[AccountItem]


def lookup_accounts(names: list[str]) -> list[dict]:
    """按名称查找账号；缺失账号抛 InvalidInputError，由应用层映射为 400。"""
    accounts = deps.get_accounts()
    by_name = {(a.get("name") or a.get("email") or "unknown"): a for a in accounts}
    missing = [n for n in names if n not in by_name]
    if missing:
        raise InvalidInputError(f"未知账号: {missing}")
    return [by_name[n] for n in names]


def accounts_payload() -> dict[str, Any]:
    """返回脱敏账号列表；配置读取失败由应用层将 EngineError 映射为 502。"""
    accounts = deps.get_accounts()
    return {"items": engine_adapter.masked_accounts(accounts)}
