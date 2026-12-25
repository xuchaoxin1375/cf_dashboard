# -*- coding: utf-8 -*-
"""按清单移除域名任务路由：清单预览、创建、确认、取消与重试。

清单解析与任务状态机位于 webui/backend/zone_removals/ 领域包；契约见
webui/API_CONTRACT.md 与 webui/ZONE_LIST_REMOVAL_DESIGN.md。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from .. import deps
from ..auth import require_auth
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..zone_removals import list_parse
from ..zone_removals.list_contracts import (
    ListRemovalConfirmRequest,
    ListRemovalPreviewResponse,
    ListRemovalSnapshot,
    ListRemovalTaskCreate,
)
from ..zone_removals.list_task import ListRemovalTask

router = APIRouter(dependencies=[Depends(require_auth)])


def _task_or_404(task_id: str) -> ListRemovalTask:
    task = deps.get_list_removal_manager().get(task_id)
    if task is None:
        raise NotFoundError(f"按清单移除任务不存在: {task_id}")
    return task


def _snapshot(task: ListRemovalTask) -> ListRemovalSnapshot:
    return ListRemovalSnapshot.model_validate(task.snapshot())


def _account_name(account: dict[str, Any]) -> str:
    return str(account.get("name") or account.get("email") or "unknown")


def _preview_payload(parsed: dict[str, Any]) -> dict[str, Any]:
    return {
        "entries_total": parsed["entries_total"],
        "account_entries_total": parsed["account_entries_total"],
        "duplicate_total": parsed["duplicate_total"],
        "invalid_total": parsed["invalid_total"],
        "invalid_items": list(parsed["invalid_items"])[: list_parse.DETAIL_LIMIT],
        "preview_items": list(parsed["entries"])[: list_parse.DETAIL_LIMIT],
    }


@router.post(
    "/api/v1/zones/list-removal-preview",
    response_model=ListRemovalPreviewResponse,
)
async def preview_list_removal(request: Request) -> ListRemovalPreviewResponse:
    """解析原始清单文本并返回有效/重复/无效统计与样例。"""
    data = await request.body()
    if len(data) > list_parse.MAX_TEXT_BYTES:
        raise InvalidInputError("清单内容过大（上限 2MB）")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidInputError(f"清单解码失败: {exc}") from exc
    parsed = list_parse.parse_list_text(text)
    return ListRemovalPreviewResponse.model_validate(_preview_payload(parsed))


@router.post(
    "/api/v1/zones/list-removal-tasks",
    response_model=ListRemovalSnapshot,
)
def create_list_removal_task(
    payload: ListRemovalTaskCreate,
) -> ListRemovalSnapshot:
    """创建任务并开始按清单匹配所选账号中的 zone。"""
    parsed = list_parse.parse_list_text(payload.text)
    if not parsed["entries_total"]:
        raise InvalidInputError("清单中没有有效域名")
    accounts = deps.get_accounts()
    request_scope = payload.scope
    account = ""
    if request_scope == "account":
        account = (payload.account or "").strip()
        if not account:
            raise InvalidInputError("请选择目标账号")
        selected = [
            item for item in accounts if _account_name(item) == account
        ]
        if not selected:
            raise InvalidInputError(f"未知账号: {account}")
    else:
        if not accounts:
            raise InvalidInputError("当前没有可用账号")
        selected = accounts
    account_names = [_account_name(item) for item in accounts]
    entries = list_parse.canonicalize_entries(parsed["entries"], account_names)
    task = deps.get_list_removal_manager().start(
        selected,
        deps.get_proxy_pool(),
        scope=request_scope,
        account=account,
        entries=entries,
        configured_accounts=account_names,
        duplicate_total=int(parsed["duplicate_total"]),
        invalid_total=int(parsed["invalid_total"]),
    )
    return _snapshot(task)


@router.get(
    "/api/v1/zones/list-removal-tasks/{task_id}",
    response_model=ListRemovalSnapshot,
)
def get_list_removal_task(task_id: str) -> ListRemovalSnapshot:
    """读取任务快照，供前端轮询扫描、等待确认或删除进度。"""
    return _snapshot(_task_or_404(task_id))


@router.post(
    "/api/v1/zones/list-removal-tasks/{task_id}/confirm",
    response_model=ListRemovalSnapshot,
)
def confirm_list_removal_task(
    task_id: str, payload: ListRemovalConfirmRequest
) -> ListRemovalSnapshot:
    """确认勾选目标并开始删除阶段。"""
    task = _task_or_404(task_id)
    accounts = deps.get_accounts()
    targets = [(target.account, target.zone_id) for target in payload.targets]
    try:
        updated = deps.get_list_removal_manager().confirm(
            task_id, targets, accounts, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise NotFoundError(f"按清单移除任务不存在: {task_id}") from exc
    return _snapshot(updated)


@router.post(
    "/api/v1/zones/list-removal-tasks/{task_id}/cancel",
    response_model=ListRemovalSnapshot,
)
def cancel_list_removal_task(task_id: str) -> ListRemovalSnapshot:
    """请求取消任务；终态返回 409，取消中重复调用保持幂等。"""
    task = _task_or_404(task_id)
    if not deps.get_list_removal_manager().cancel(task_id):
        raise StateConflictError("任务已结束，不能取消")
    return _snapshot(task)


@router.post(
    "/api/v1/zones/list-removal-tasks/{task_id}/retry",
    response_model=ListRemovalSnapshot,
)
def retry_list_removal_task(task_id: str) -> ListRemovalSnapshot:
    """只重试可重试失败项，删除前重新复核。"""
    _task_or_404(task_id)
    accounts = deps.get_accounts()
    try:
        updated = deps.get_list_removal_manager().retry_task(
            task_id, accounts, deps.get_proxy_pool()
        )
    except KeyError as exc:
        raise NotFoundError(f"按清单移除任务不存在: {task_id}") from exc
    return _snapshot(updated)
