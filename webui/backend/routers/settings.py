# -*- coding: utf-8 -*-
"""全局设置路由：域名目录自动拉取设置读取与保存。

业务校验和持久化策略在 zone_directory/store.py；契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .. import deps
from ..auth import require_auth
from ..errors import InvalidInputError
from ..zone_directory.contracts import (
    ZoneDirectorySettings,
    ZoneDirectorySettingsUpdate,
)

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get(
    "/api/v1/settings/zone-directory", response_model=ZoneDirectorySettings
)
def get_zone_directory_settings() -> dict[str, Any]:
    """读取目录自动拉取设置；无持久化记录时返回默认值。"""
    try:
        return deps.get_zone_directory_store().settings_view()
    except Exception as exc:  # noqa: BLE001 - 本地设置读取失败转 502
        raise HTTPException(status_code=502, detail=f"读取域名目录设置失败: {exc}") from exc


@router.put(
    "/api/v1/settings/zone-directory", response_model=ZoneDirectorySettings
)
def put_zone_directory_settings(
    payload: ZoneDirectorySettingsUpdate,
) -> dict[str, Any]:
    """校验并保存目录自动拉取与同步速度设置。"""
    try:
        return deps.get_zone_directory_store().save_settings(
            auto_sync_enabled=payload.auto_sync_enabled,
            auto_sync_interval_minutes=payload.auto_sync_interval_minutes,
            sync_account_workers=payload.sync_account_workers,
            sync_request_interval=payload.sync_request_interval,
        )
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 本地设置写入失败转 502
        raise HTTPException(status_code=502, detail=f"保存域名目录设置失败: {exc}") from exc
