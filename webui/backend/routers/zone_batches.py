# -*- coding: utf-8 -*-
"""批量建域任务路由：只做鉴权、校验、查找账号与响应映射。

执行细节在 webui/backend/zone_batches/ 领域模块；契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .. import deps, engine_adapter
from ..auth import require_auth
from ..zone_batches.contracts import (
    ZoneBatchSnapshot,
    ZoneBatchTaskCreate,
    prepare_batch_create,
)
from ..zone_batches.task import ZoneBatchTask

router = APIRouter(dependencies=[Depends(require_auth)])


def _task_or_404(batch_id: str) -> ZoneBatchTask:
    task = deps.get_zone_batch_manager().get(batch_id)
    if task is None:
        raise HTTPException(
            status_code=404, detail=f"批量建域任务不存在: {batch_id}"
        )
    return task


def _snapshot(task: ZoneBatchTask) -> ZoneBatchSnapshot:
    return ZoneBatchSnapshot.model_validate(task.snapshot())


def _account_or_400(name: str) -> dict[str, Any]:
    try:
        accounts = deps.get_accounts()
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    for account in accounts:
        account_name = account.get("name") or account.get("email") or "unknown"
        if account_name == name:
            return account
    raise HTTPException(status_code=400, detail=f"未知账号: {name}")


@router.post("/api/v1/zones/batch-tasks", response_model=ZoneBatchSnapshot)
def create_zone_batch_task(payload: ZoneBatchTaskCreate) -> ZoneBatchSnapshot:
    """创建批量建域任务，立即返回初始快照。"""
    try:
        prepared = prepare_batch_create(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    account = _account_or_400(prepared.account)
    try:
        task = deps.get_zone_batch_manager().start(
            account, prepared, deps.get_proxy_pool()
        )
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _snapshot(task)


@router.get(
    "/api/v1/zones/batch-tasks/{batch_id}", response_model=ZoneBatchSnapshot
)
def get_zone_batch_task(batch_id: str) -> ZoneBatchSnapshot:
    """读取任务快照，供前端轮询进度。"""
    return _snapshot(_task_or_404(batch_id))


@router.post(
    "/api/v1/zones/batch-tasks/{batch_id}/cancel",
    response_model=ZoneBatchSnapshot,
)
def cancel_zone_batch_task(batch_id: str) -> ZoneBatchSnapshot:
    """请求取消任务；终态返回 409，取消中重复调用保持幂等。"""
    task = _task_or_404(batch_id)
    if not deps.get_zone_batch_manager().cancel(batch_id):
        raise HTTPException(status_code=409, detail="任务已结束，不能取消")
    return _snapshot(task)


@router.post(
    "/api/v1/zones/batch-tasks/{batch_id}/continue",
    response_model=ZoneBatchSnapshot,
)
def continue_zone_batch_task(batch_id: str) -> ZoneBatchSnapshot:
    """把未处理项重新入队，继续同一任务。"""
    task = _task_or_404(batch_id)
    account = _account_or_400(task.account_name)
    try:
        updated = deps.get_zone_batch_manager().continue_task(
            batch_id, account, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail=f"批量建域任务不存在: {batch_id}"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _snapshot(updated)


@router.post(
    "/api/v1/zones/batch-tasks/{batch_id}/retry",
    response_model=ZoneBatchSnapshot,
)
def retry_zone_batch_task(batch_id: str) -> ZoneBatchSnapshot:
    """只重试可重试失败项，复用同一任务。"""
    task = _task_or_404(batch_id)
    account = _account_or_400(task.account_name)
    try:
        updated = deps.get_zone_batch_manager().retry_task(
            batch_id, account, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail=f"批量建域任务不存在: {batch_id}"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _snapshot(updated)
