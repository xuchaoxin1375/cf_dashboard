# -*- coding: utf-8 -*-
"""待迁移域名跨账号移除任务路由：鉴权、账号读取与响应映射。

执行细节在 webui/backend/zone_removals/ 领域模块；契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .. import deps, engine_adapter
from ..auth import require_auth
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..zone_removals.contracts import (
    MovedRemovalConfirmRequest,
    MovedRemovalSnapshot,
    MovedRemovalTaskCreate,
)
from ..zone_removals.task import MovedRemovalTask

router = APIRouter(dependencies=[Depends(require_auth)])


def _task_or_404(task_id: str) -> MovedRemovalTask:
    task = deps.get_moved_removal_manager().get(task_id)
    if task is None:
        raise NotFoundError(f"待迁移域名移除任务不存在: {task_id}")
    return task


def _snapshot(task: MovedRemovalTask) -> MovedRemovalSnapshot:
    return MovedRemovalSnapshot.model_validate(task.snapshot())


def _accounts_or_502() -> list[dict[str, Any]]:
    try:
        return deps.get_accounts()
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post(
    "/api/v1/zones/moved-removal-tasks",
    response_model=MovedRemovalSnapshot,
)
def create_moved_removal_task(
    payload: MovedRemovalTaskCreate | None = None,
) -> MovedRemovalSnapshot:
    """创建任务并开始扫描当前账号或全部账号中的待迁移域名。"""
    request = payload or MovedRemovalTaskCreate()
    accounts = _accounts_or_502()
    if request.scope == "account":
        account_name = (request.account or "").strip()
        if not account_name:
            raise InvalidInputError("请选择目标账号")
        selected = [
            account
            for account in accounts
            if str(
                account.get("name") or account.get("email") or "unknown"
            )
            == account_name
        ]
        if not selected:
            raise InvalidInputError(f"未知账号: {account_name}")
        task = deps.get_moved_removal_manager().start(
            selected,
            deps.get_proxy_pool(),
            scope="account",
            account=account_name,
        )
        return _snapshot(task)
    if not accounts:
        raise HTTPException(status_code=400, detail="当前没有可用账号")
    task = deps.get_moved_removal_manager().start(
        accounts,
        deps.get_proxy_pool(),
        scope="all",
        account="",
    )
    return _snapshot(task)


@router.get(
    "/api/v1/zones/moved-removal-tasks/{task_id}",
    response_model=MovedRemovalSnapshot,
)
def get_moved_removal_task(task_id: str) -> MovedRemovalSnapshot:
    """读取任务快照，供前端轮询扫描、等待确认或删除进度。"""
    return _snapshot(_task_or_404(task_id))


@router.post(
    "/api/v1/zones/moved-removal-tasks/{task_id}/confirm",
    response_model=MovedRemovalSnapshot,
)
def confirm_moved_removal_task(
    task_id: str, payload: MovedRemovalConfirmRequest
) -> MovedRemovalSnapshot:
    """确认勾选目标并开始删除阶段。"""
    task = _task_or_404(task_id)
    accounts = _accounts_or_502()
    targets = [(target.account, target.zone_id) for target in payload.targets]
    try:
        updated = deps.get_moved_removal_manager().confirm(
            task_id, targets, accounts, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise NotFoundError(f"待迁移域名移除任务不存在: {task_id}") from exc
    return _snapshot(updated)


@router.post(
    "/api/v1/zones/moved-removal-tasks/{task_id}/cancel",
    response_model=MovedRemovalSnapshot,
)
def cancel_moved_removal_task(task_id: str) -> MovedRemovalSnapshot:
    """请求取消任务；终态返回 409，取消中重复调用保持幂等。"""
    task = _task_or_404(task_id)
    if not deps.get_moved_removal_manager().cancel(task_id):
        raise StateConflictError("任务已结束，不能取消")
    return _snapshot(task)


@router.post(
    "/api/v1/zones/moved-removal-tasks/{task_id}/retry",
    response_model=MovedRemovalSnapshot,
)
def retry_moved_removal_task(task_id: str) -> MovedRemovalSnapshot:
    """只重试可重试失败项，删除前重新复核状态。"""
    _task_or_404(task_id)
    accounts = _accounts_or_502()
    try:
        updated = deps.get_moved_removal_manager().retry_task(
            task_id, accounts, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise NotFoundError(f"待迁移域名移除任务不存在: {task_id}") from exc
    return _snapshot(updated)
