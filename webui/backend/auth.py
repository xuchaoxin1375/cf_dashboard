# -*- coding: utf-8 -*-
"""鉴权依赖：口令走 X-Auth-Token；未配置口令时保持本机免认证。"""

from __future__ import annotations

from typing import Optional

from fastapi import Header, HTTPException

from . import deps


def check_token(token: Optional[str]) -> None:
    """校验请求头；口令文件或运行时口令任一启用都要求匹配。"""
    if not deps.has_password():
        return
    if not deps.verify_token(token):
        raise HTTPException(status_code=401, detail="未授权")


def require_auth(
    x_auth_token: Optional[str] = Header(default=None, alias="X-Auth-Token"),
) -> None:
    """FastAPI 依赖：按当前口令来源校验请求。"""
    check_token(x_auth_token)
