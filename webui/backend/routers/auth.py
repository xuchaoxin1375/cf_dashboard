# -*- coding: utf-8 -*-
"""WebUI 访问口令修改路由。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import deps
from ..auth import require_auth
from ..auth_store import AuthFileError

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_auth)])


class PasswordChange(BaseModel):
    """修改 WebUI 访问口令：必须同时提供当前口令与新口令。"""

    current_password: str = Field(default="", max_length=256)
    new_password: str = Field(default="", max_length=256)


class PasswordChangeResponse(BaseModel):
    ok: bool
    requires_auth: bool


@router.post("/api/v1/auth/password", response_model=PasswordChangeResponse)
def change_access_password(body: PasswordChange) -> dict[str, bool]:
    """校验当前口令后持久化新口令；其他设备旧口令立即失效。"""
    try:
        deps.change_password(body.current_password, body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (AuthFileError, OSError) as exc:
        logger.exception("写入口令文件失败")
        raise HTTPException(
            status_code=500,
            detail="口令文件写入失败，请检查用户配置目录权限",
        ) from exc
    return {"ok": True, "requires_auth": True}
