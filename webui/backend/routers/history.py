# -*- coding: utf-8 -*-
"""历史与审计查询路由。"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import db
from ..auth import require_auth

router = APIRouter(dependencies=[Depends(require_auth)])


class HistoryItem(BaseModel):
    id: Optional[str] = None
    mode: Optional[str] = None
    status: Optional[str] = None
    label: Optional[str] = None
    accounts: Optional[str] = None
    exit_code: Optional[int] = None
    created_at: Optional[str] = None
    finished_at: Optional[str] = None


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    total: int
    limit: int
    offset: int


class AuditItem(BaseModel):
    id: int
    ts: Optional[str] = None
    kind: Optional[str] = None
    account: Optional[str] = None
    detail: Optional[str] = None


class AuditResponse(BaseModel):
    items: list[AuditItem]
    total: int
    limit: int
    offset: int


@router.get("/api/v1/history", response_model=HistoryResponse)
def history(limit: int = 50, offset: int = 0) -> dict[str, Any]:
    limit = max(1, min(200, limit))
    offset = max(0, offset)
    try:
        return {
            "items": db.list_history(limit, offset),
            "total": db.count_history(),
            "limit": limit,
            "offset": offset,
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/api/v1/audit", response_model=AuditResponse)
def audit(limit: int = 50, offset: int = 0) -> dict[str, Any]:
    limit = max(1, min(200, limit))
    offset = max(0, offset)
    try:
        return {
            "items": db.list_audit(limit, offset),
            "total": db.count_audit(),
            "limit": limit,
            "offset": offset,
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc
