# -*- coding: utf-8 -*-
"""跨账号域名目录与同步路由：鉴权、账号读取、错误映射与 CSV 响应头。

缓存、同步状态机与执行细节在 webui/backend/zone_directory/ 领域模块；
契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from .. import deps, engine_adapter
from ..auth import require_auth
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..zone_directory import gateway
from ..zone_directory.contracts import (
    DirectorySyncRequest,
    DirectorySyncSnapshot,
    ZoneDirectoryMatchRequest,
    ZoneDirectoryMatchResponse,
    ZoneDirectorySnapshot,
    ZoneRefreshSnapshot,
    ZoneRefreshTaskCreate,
)
from ..zone_directory.refresh_task import prepare_refresh_targets
from ..zone_directory.selection import match_directory_text

router = APIRouter(dependencies=[Depends(require_auth)])


def _accounts_or_502() -> list[dict[str, Any]]:
    try:
        return deps.get_accounts()
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _select_accounts(
    accounts: list[dict[str, Any]], requested: list[str]
) -> list[dict[str, Any]]:
    if not accounts:
        raise InvalidInputError("当前没有可用账号")
    if not requested:
        return list(accounts)
    names = [str(item).strip() for item in requested]
    by_name = {gateway.account_name(account): account for account in accounts}
    missing = list(dict.fromkeys(name for name in names if name not in by_name))
    if missing:
        raise InvalidInputError(f"未知账号: {missing}")
    wanted = set(names)
    return [
        account
        for account in accounts
        if gateway.account_name(account) in wanted
    ]


@router.get("/api/v1/zones/directory", response_model=ZoneDirectorySnapshot)
def zone_directory() -> dict[str, Any]:
    """读取聚合目录视图；只读缓存并按当前账号配置对账。"""
    accounts = _accounts_or_502()
    manager = deps.get_zone_directory_manager()
    snapshot, _coverage = manager.store.directory_view(
        accounts,
        syncing=manager.has_active(),
        syncing_accounts=manager.syncing_accounts(),
    )
    return snapshot


@router.post(
    "/api/v1/zones/directory/match",
    response_model=ZoneDirectoryMatchResponse,
)
def match_zone_directory(
    payload: ZoneDirectoryMatchRequest,
) -> dict[str, Any]:
    """按清单只读匹配目录缓存；不访问 Cloudflare，不修改缓存。"""
    accounts = _accounts_or_502()
    manager = deps.get_zone_directory_manager()
    return match_directory_text(
        payload.text,
        scope=payload.scope,
        account=payload.account,
        normalize=payload.normalize,
        accounts=accounts,
        store=manager.store,
        syncing=manager.has_active(),
        syncing_accounts=manager.syncing_accounts(),
    )


@router.get(
    "/api/v1/zones/directory/sync", response_model=DirectorySyncSnapshot
)
def get_directory_sync() -> dict[str, Any]:
    """读取当前或最近一次同步运行快照；无运行时返回 idle。"""
    return deps.get_zone_directory_manager().snapshot()


@router.post(
    "/api/v1/zones/directory/sync", response_model=DirectorySyncSnapshot
)
def start_directory_sync(
    payload: DirectorySyncRequest | None = None,
) -> dict[str, Any]:
    """创建或幂等返回活动同步运行。"""
    request = payload or DirectorySyncRequest()
    accounts = _accounts_or_502()
    targets = _select_accounts(accounts, request.accounts)
    manager = deps.get_zone_directory_manager()
    if manager.has_active():
        return manager.snapshot()
    if request.stale_only and not manager.store.auto_sync_enabled:
        return manager.snapshot()
    manager.store.reconcile(accounts)
    if request.stale_only:
        candidates = manager.store.needs_sync_accounts(targets)
        if not candidates:
            return manager.snapshot()
        targets = candidates
    manager.start(
        targets,
        stale_only=request.stale_only,
        proxy_pool=deps.get_proxy_pool(),
    )
    return manager.snapshot()


@router.post(
    "/api/v1/zones/directory/sync/cancel",
    response_model=DirectorySyncSnapshot,
)
def cancel_directory_sync() -> dict[str, Any]:
    """取消活动同步运行；无运行或已终态返回 409。"""
    manager = deps.get_zone_directory_manager()
    if not manager.cancel():
        raise StateConflictError("当前没有可取消的同步任务")
    return manager.snapshot()


@router.post(
    "/api/v1/zones/directory/refresh-tasks",
    response_model=ZoneRefreshSnapshot,
)
def start_zone_refresh_task(
    payload: ZoneRefreshTaskCreate | None = None,
) -> dict[str, Any]:
    """创建所选域名刷新任务并提交后台执行。"""
    request = payload or ZoneRefreshTaskCreate()
    accounts = _accounts_or_502()
    targets = prepare_refresh_targets(accounts, request)
    manager = deps.get_zone_refresh_manager()
    task = manager.start(
        accounts,
        targets,
        proxy_pool=deps.get_proxy_pool(),
    )
    return task.snapshot(manager.store.revision)


@router.get(
    "/api/v1/zones/directory/refresh-tasks/{task_id}",
    response_model=ZoneRefreshSnapshot,
)
def get_zone_refresh_task(task_id: str) -> dict[str, Any]:
    """读取刷新任务快照；不存在或服务重启后返回 404。"""
    manager = deps.get_zone_refresh_manager()
    task = manager.get(task_id)
    if task is None:
        raise NotFoundError(f"刷新任务不存在或已失效: {task_id}")
    return task.snapshot(manager.store.revision)


@router.post(
    "/api/v1/zones/directory/refresh-tasks/{task_id}/cancel",
    response_model=ZoneRefreshSnapshot,
)
def cancel_zone_refresh_task(task_id: str) -> dict[str, Any]:
    """取消活动刷新任务；终态返回 409，cancelling 重复调用幂等。"""
    manager = deps.get_zone_refresh_manager()
    task = manager.cancel_task(task_id)
    return task.snapshot(manager.store.revision)


@router.post(
    "/api/v1/zones/directory/refresh-tasks/{task_id}/retry",
    response_model=ZoneRefreshSnapshot,
)
def retry_zone_refresh_task(task_id: str) -> dict[str, Any]:
    """只重试可重试失败项并沿同一任务标识重新执行。"""
    accounts = _accounts_or_502()
    manager = deps.get_zone_refresh_manager()
    task = manager.retry_task(
        task_id,
        accounts,
        proxy_pool=deps.get_proxy_pool(),
    )
    return task.snapshot(manager.store.revision)


@router.get("/api/v1/zones/directory.csv")
def directory_csv(
    filter: str = "",  # noqa: A002 - 查询参数名与单账号 zones.csv 一致
    status: str = "all",
) -> Response:
    """导出全部已缓存账号的域名目录，不访问 Cloudflare。"""
    accounts = _accounts_or_502()
    manager = deps.get_zone_directory_manager()
    snapshot, coverage = manager.store.directory_view(
        accounts,
        syncing=manager.has_active(),
        syncing_accounts=manager.syncing_accounts(),
    )
    if coverage["covered"] == 0:
        raise HTTPException(
            status_code=409, detail="暂无可导出的域名快照，请先同步账号"
        )
    keyword = (filter or "").strip().lower()
    want_status = (status or "all").strip().lower()
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=engine_adapter.zones_csv_fieldnames()
    )
    writer.writeheader()
    for item in snapshot["items"]:
        if keyword and keyword not in str(item.get("name", "")).lower():
            continue
        if want_status != "all" and str(item.get("status", "")) != want_status:
            continue
        writer.writerow(
            {
                "account": item.get("account", ""),
                "name": item.get("name", ""),
                "status": item.get("status", ""),
                "zone_id": item.get("id", ""),
                "nameservers": ";".join(item.get("name_servers") or []),
            }
        )
    filename = f"zones_all_{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv"
    headers = {
        "Content-Disposition": f"attachment; filename={filename}",
        "X-Zone-Directory-Revision": str(coverage["revision"]),
        "X-Zone-Directory-Covered-Count": str(coverage["covered"]),
        "X-Zone-Directory-Missing-Count": str(coverage["missing"]),
        "X-Zone-Directory-Stale-Count": str(coverage["stale"]),
    }
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )
