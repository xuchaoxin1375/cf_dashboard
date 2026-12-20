# -*- coding: utf-8 -*-
"""meta / accounts 路由。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import deps, engine_adapter
from ..auth import require_auth
from ..services.accounts import AccountsResponse, accounts_payload
from ..services.proxy import proxy_payload

router = APIRouter(dependencies=[Depends(require_auth)])


class SpeedPreset(BaseModel):
    account_workers: int
    workers: int
    request_interval: float


class MetaDefaults(BaseModel):
    dry_run: bool
    record_type: str
    speed: str
    scope: str
    max_retries: int
    export_fmt: str


class MetaDirs(BaseModel):
    backup_dir: str
    export_dir: str


class MetaProxy(BaseModel):
    mode: str
    count: int
    total: int
    enabled: bool
    enabled_count: int


class MetaResponse(BaseModel):
    version: str
    speed_presets: dict[str, SpeedPreset]
    defaults: MetaDefaults
    dirs: MetaDirs
    requires_auth: bool
    config_path: str
    proxy: MetaProxy


def _meta() -> dict[str, Any]:
    dirs = deps.default_dirs()
    proxy = proxy_payload()
    return {
        "version": engine_adapter.engine_version(),
        "speed_presets": engine_adapter.speed_presets(),
        "defaults": {
            "dry_run": True,
            "record_type": "auto",
            "speed": "eco",
            "scope": "account",
            "max_retries": engine_adapter.default_api_max_retries(),
            "export_fmt": "json",
        },
        "dirs": dirs,
        "requires_auth": deps.has_password(),
        "config_path": deps.get_config_path(),
        "proxy": {
            "mode": proxy["mode"],
            "count": proxy["count"],
            "total": proxy["total"],
            "enabled": proxy["enabled"],
            "enabled_count": proxy["enabled_count"],
        },
    }


@router.get("/api/v1/meta", response_model=MetaResponse)
def meta_v1() -> dict[str, Any]:
    return _meta()


@router.get("/api/v1/accounts", response_model=AccountsResponse)
def accounts_v1() -> dict[str, Any]:
    return accounts_payload()
