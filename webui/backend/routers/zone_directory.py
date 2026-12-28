# -*- coding: utf-8 -*-
"""跨账号域名目录与同步路由：鉴权、账号读取、错误映射与 CSV 响应头。

缓存、同步状态机与执行细节在 webui/backend/zone_directory/ 领域模块；
契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from .. import deps, engine_adapter
from ..auth import require_auth
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..services.condition_filters import (
    ZONE_FILTER_SPEC,
    ConditionQuery,
    matches_condition_query,
    parse_condition_query,
    zone_condition_values,
)
from ..zone_directory import csv_export, gateway
from ..zone_directory.contracts import (
    MAX_OFFLINE_SELECTED,
    DirectorySyncRequest,
    DirectorySyncSnapshot,
    ZoneDirectoryMatchRequest,
    ZoneDirectoryMatchResponse,
    ZoneDirectorySnapshot,
    ZoneExportSnapshot,
    ZoneExportTargetsRequest,
    ZoneExportTaskCreate,
    ZoneRefreshSnapshot,
    ZoneRefreshTaskCreate,
)
from ..zone_directory.export_task import prepare_export_targets
from ..zone_directory.refresh_task import prepare_refresh_targets
from ..zone_directory.selection import match_directory_text

router = APIRouter(dependencies=[Depends(require_auth)])


def _parse_zone_conditions(
    conditions: list[str] | None, match: str
) -> ConditionQuery:
    try:
        return parse_condition_query(conditions, match, ZONE_FILTER_SPEC)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc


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


@router.post(
    "/api/v1/zones/directory/export-tasks",
    response_model=ZoneExportSnapshot,
)
def start_zone_export_task(
    payload: ZoneExportTaskCreate | None = None,
) -> dict[str, Any]:
    """创建在线详细导出任务并返回快照。"""
    request = payload or ZoneExportTaskCreate()
    accounts = _accounts_or_502()
    manager = deps.get_zone_export_manager()
    task = manager.start(
        accounts, request, proxy_pool=deps.get_proxy_pool()
    )
    return task.snapshot()


@router.get(
    "/api/v1/zones/directory/export-tasks/{task_id}",
    response_model=ZoneExportSnapshot,
)
def get_zone_export_task(task_id: str) -> dict[str, Any]:
    """读取在线导出任务快照；不存在或服务重启后返回 404。"""
    manager = deps.get_zone_export_manager()
    task = manager.get(task_id)
    if task is None:
        raise NotFoundError(f"导出任务不存在或已失效: {task_id}")
    return task.snapshot()


@router.post(
    "/api/v1/zones/directory/export-tasks/{task_id}/cancel",
    response_model=ZoneExportSnapshot,
)
def cancel_zone_export_task(task_id: str) -> dict[str, Any]:
    """取消活动导出任务；终态返回 409，cancelling 幂等。"""
    manager = deps.get_zone_export_manager()
    task = manager.cancel_task(task_id)
    return task.snapshot()


@router.post(
    "/api/v1/zones/directory/export-tasks/{task_id}/retry",
    response_model=ZoneExportSnapshot,
)
def retry_zone_export_task(task_id: str) -> dict[str, Any]:
    """只重试可重试失败项并沿同一任务标识重新执行。"""
    accounts = _accounts_or_502()
    manager = deps.get_zone_export_manager()
    task = manager.retry_task(
        task_id, accounts, proxy_pool=deps.get_proxy_pool()
    )
    return task.snapshot()


@router.get("/api/v1/zones/directory/export-tasks/{task_id}/download")
def download_zone_export(task_id: str) -> Response:
    """下载在线详细导出 CSV；仅终态且存在可输出行时允许。"""
    manager = deps.get_zone_export_manager()
    task = manager.get(task_id)
    if task is None:
        raise NotFoundError(f"导出任务不存在或已失效: {task_id}")
    snapshot = task.snapshot()
    if snapshot["status"] not in {"done", "partial", "failed"}:
        if snapshot["status"] == "cancelled":
            raise StateConflictError("导出任务已取消，不能下载")
        raise StateConflictError("导出任务尚未完成，暂不能下载")
    rows = task.export_rows()
    if not rows:
        raise StateConflictError("没有可导出的域名")
    content = csv_export.render_detail_csv(
        rows, exported_at=str(snapshot.get("exported_at") or "")
    )
    filename = str(snapshot.get("filename") or "") or csv_export.online_export_filename(
        str(snapshot.get("scope") or "all")
    )
    headers = {
        "Content-Disposition": f"attachment; filename={filename}",
        "X-Zone-Export-Rows": str(len(rows)),
        "X-Zone-Export-Errors": str(csv_export.error_count(rows)),
        "X-Zone-Export-Exported-At": str(snapshot.get("exported_at") or ""),
    }
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


def _utc_now_ms() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@router.get("/api/v1/zones/directory/export-offline.csv")
def export_offline_csv(
    account: str = "",
    filter: str = "",  # noqa: A002 - 查询参数名与目录查询一致
    status: str = "all",
    condition: list[str] | None = Query(default=None),
    match: str = "all",
) -> Response:
    """离线导出全部或当前范围缓存，不访问 Cloudflare。"""
    condition_query = _parse_zone_conditions(condition, match)
    accounts = _accounts_or_502()
    target_name = ""
    if account.strip():
        selected = _select_accounts(accounts, [account])
        target_name = gateway.account_name(selected[0])
    manager = deps.get_zone_directory_manager()
    snapshot, coverage_all = manager.store.directory_view(
        accounts,
        syncing=manager.has_active(),
        syncing_accounts=manager.syncing_accounts(),
    )
    account_rows = {
        row["account"]: row for row in snapshot.get("accounts") or []
    }
    if target_name:
        row = account_rows.get(target_name) or {}
        covered = 1 if str(row.get("synced_at") or "") else 0
        missing = 1 - covered
        stale = 1 if covered and bool(row.get("stale")) else 0
    else:
        covered = int(coverage_all["covered"])
        missing = int(coverage_all["missing"])
        stale = int(coverage_all["stale"])
    if covered == 0:
        raise StateConflictError("暂无可离线导出的域名快照，请先同步账号")
    keyword = (filter or "").strip().lower()
    want_status = (status or "all").strip().lower()
    exported_at = _utc_now_ms()
    account_meta = {
        gateway.account_name(account_item): account_item
        for account_item in accounts
    }
    rows: list[dict[str, Any]] = []
    for item in snapshot.get("items") or []:
        item_account = str(item.get("account") or "")
        if target_name and item_account != target_name:
            continue
        if keyword and keyword not in str(item.get("name", "")).lower():
            continue
        if want_status != "all" and str(item.get("status", "")) != want_status:
            continue
        if not matches_condition_query(
            zone_condition_values(item, account=item_account), condition_query
        ):
            continue
        meta = account_meta.get(item_account) or {
            "name": item_account,
            "email": "",
        }
        account_synced_at = str(
            (account_rows.get(item_account) or {}).get("synced_at") or ""
        )
        synced_at = str(item.get("synced_at") or "") or account_synced_at
        rows.append(
            csv_export.offline_row(
                meta,
                item,
                synced_at=synced_at,
                exported_at=exported_at,
            )
        )
    filename = csv_export.offline_export_filename(target_name)
    headers = {
        "Content-Disposition": f"attachment; filename={filename}",
        "X-Zone-Directory-Revision": str(snapshot.get("revision", 0)),
        "X-Zone-Directory-Covered-Count": str(covered),
        "X-Zone-Directory-Missing-Count": str(missing),
        "X-Zone-Directory-Stale-Count": str(stale),
        "X-Zone-Export-Rows": str(len(rows)),
        "X-Zone-Export-Errors": "0",
    }
    return Response(
        content=csv_export.render_detail_csv(rows),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


@router.post("/api/v1/zones/directory/export-offline-selected.csv")
def export_offline_selected_csv(payload: ZoneExportTargetsRequest) -> Response:
    """离线导出所选域名缓存；缺失所选行输出显式错误行。"""
    accounts = _accounts_or_502()
    targets = prepare_export_targets(
        accounts,
        payload,
        limit=MAX_OFFLINE_SELECTED,
        label="离线导出",
    )
    manager = deps.get_zone_directory_manager()
    snapshot, _coverage = manager.store.directory_view(
        accounts,
        syncing=manager.has_active(),
        syncing_accounts=manager.syncing_accounts(),
    )
    account_rows = {
        row["account"]: row for row in snapshot.get("accounts") or []
    }
    account_meta = {
        gateway.account_name(account_item): account_item
        for account_item in accounts
    }
    items_by_key = {
        (str(item.get("account") or ""), str(item.get("id") or "")): item
        for item in snapshot.get("items") or []
    }
    exported_at = _utc_now_ms()
    rows: list[dict[str, Any]] = []
    for account, zone_id in targets:
        meta = account_meta.get(account) or {"name": account, "email": ""}
        account_synced_at = str(
            (account_rows.get(account) or {}).get("synced_at") or ""
        )
        item = items_by_key.get((account, zone_id))
        if item is None:
            rows.append(
                csv_export.offline_error_row(
                    meta,
                    zone_id=zone_id,
                    error=csv_export.MISSING_OFFLINE_ROW_ERROR,
                    synced_at=account_synced_at,
                    exported_at=exported_at,
                )
            )
            continue
        rows.append(
            csv_export.offline_row(
                meta,
                item,
                synced_at=str(item.get("synced_at") or "")
                or account_synced_at,
                exported_at=exported_at,
            )
        )
    filename = csv_export.offline_selected_filename()
    headers = {
        "Content-Disposition": f"attachment; filename={filename}",
        "X-Zone-Directory-Revision": str(snapshot.get("revision", 0)),
        "X-Zone-Export-Rows": str(len(rows)),
        "X-Zone-Export-Errors": str(csv_export.error_count(rows)),
    }
    return Response(
        content=csv_export.render_detail_csv(rows),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


@router.get("/api/v1/zones/directory.csv")
def directory_csv(
    filter: str = "",  # noqa: A002 - 查询参数名与单账号 zones.csv 一致
    status: str = "all",
    condition: list[str] | None = Query(default=None),
    match: str = "all",
) -> Response:
    """导出全部已缓存账号的域名目录，不访问 Cloudflare。"""
    condition_query = _parse_zone_conditions(condition, match)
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
        if not matches_condition_query(
            zone_condition_values(item), condition_query
        ):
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
