# -*- coding: utf-8 -*-
"""跨账号查找域名：可轮询的后台扫描（进度、部分结果、取消与继续）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import deps, engine_adapter
from ..auth import require_auth
from ..errors import InvalidInputError, NotFoundError, StateConflictError
from ..services import find as find_service
from ..services.find import FindScanRequest, FindScanSnapshot
from ..services.find_batch import (
    MAX_TEXT_BYTES,
    FindBatchScanRequest,
    FindBatchSnapshot,
    FindDomainsPreviewResponse,
    parse_domain_list_text,
    preview_payload,
)

router = APIRouter(dependencies=[Depends(require_auth)])


def _accounts_or_502() -> list[dict]:
    try:
        return deps.get_accounts()
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _target_or_400(domain: str) -> str:
    try:
        target = find_service.normalize_domain(domain)
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not target:
        raise HTTPException(
            status_code=400,
            detail="域名无效：请填 Cloudflare zone 名（根域名），例如 example.com",
        )
    return target


def _speed_or_400(speed: str, max_retries: int) -> dict[str, Any]:
    try:
        return find_service.scan_speed(speed, max_retries)
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/v1/find/scans", response_model=FindScanSnapshot)
def start_find_scan(body: FindScanRequest) -> dict[str, Any]:
    """创建跨账号扫描，立即返回可轮询快照。"""
    target = _target_or_400(body.domain)
    accounts = _accounts_or_502()
    speed = _speed_or_400(body.speed, body.max_retries)
    scan = deps.get_find_manager().start(
        target,
        accounts,
        speed,
        deps.get_proxy_pool(),
        stop_on_first=body.stop_on_first,
    )
    return scan.snapshot()


@router.get("/api/v1/find/scans/{scan_id}", response_model=FindScanSnapshot)
def get_find_scan(scan_id: str) -> dict[str, Any]:
    """读取扫描进度与部分结果。"""
    scan = deps.get_find_manager().get(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail=f"扫描不存在: {scan_id}")
    return scan.snapshot()


@router.post("/api/v1/find/scans/{scan_id}/cancel", response_model=FindScanSnapshot)
def cancel_find_scan(scan_id: str) -> dict[str, Any]:
    """请求取消扫描；已结束时返回 409。"""
    manager = deps.get_find_manager()
    scan = manager.get(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail=f"扫描不存在: {scan_id}")
    if not scan.cancel():
        raise HTTPException(status_code=409, detail="扫描已结束，不能取消")
    return scan.snapshot()


@router.post("/api/v1/find/scans/{scan_id}/continue", response_model=FindScanSnapshot)
def continue_find_scan(scan_id: str) -> dict[str, Any]:
    """在命中即停或取消后，继续检查剩余未检查账号。"""
    accounts = _accounts_or_502()
    try:
        scan = deps.get_find_manager().continue_scan(
            scan_id,
            accounts,
            deps.get_proxy_pool(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"扫描不存在: {scan_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return scan.snapshot()


@router.post(
    "/api/v1/find/domains-preview",
    response_model=FindDomainsPreviewResponse,
)
async def preview_find_domains(request: Request) -> FindDomainsPreviewResponse:
    """解析原始域名清单文本并返回有效/重复/无效统计与预览。"""
    data = await request.body()
    if len(data) > MAX_TEXT_BYTES:
        raise InvalidInputError("清单内容过大（上限 2MB）")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidInputError(f"清单解码失败: {exc}") from exc
    parsed = parse_domain_list_text(text)
    return FindDomainsPreviewResponse.model_validate(preview_payload(parsed))


@router.post("/api/v1/find/batch-scans", response_model=FindBatchSnapshot)
def start_find_batch_scan(body: FindBatchScanRequest) -> dict[str, Any]:
    """解析域名清单并创建跨账号批量查找任务。"""
    parsed = parse_domain_list_text(body.text)
    if not parsed["domains"]:
        raise InvalidInputError("清单中没有有效域名")
    accounts = _accounts_or_502()
    if not accounts:
        raise InvalidInputError("当前没有可用账号")
    speed = _speed_or_400(body.speed, body.max_retries)
    try:
        scan = deps.get_find_batch_manager().start(
            parsed["domains"],
            accounts,
            speed,
            deps.get_proxy_pool(),
            stop_on_first=body.stop_on_first,
            duplicate_total=int(parsed["duplicate_total"]),
            invalid_total=int(parsed["invalid_total"]),
        )
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc
    return scan.snapshot()


@router.get("/api/v1/find/batch-scans/{scan_id}", response_model=FindBatchSnapshot)
def get_find_batch_scan(scan_id: str) -> dict[str, Any]:
    """读取批量查找任务进度与逐域名结果。"""
    scan = deps.get_find_batch_manager().get(scan_id)
    if scan is None:
        raise NotFoundError(f"扫描不存在: {scan_id}")
    return scan.snapshot()


@router.post(
    "/api/v1/find/batch-scans/{scan_id}/cancel",
    response_model=FindBatchSnapshot,
)
def cancel_find_batch_scan(scan_id: str) -> dict[str, Any]:
    """请求取消批量查找；已结束时返回 409。"""
    manager = deps.get_find_batch_manager()
    scan = manager.get(scan_id)
    if scan is None:
        raise NotFoundError(f"扫描不存在: {scan_id}")
    if not scan.cancel():
        raise StateConflictError("扫描已结束，不能取消")
    return scan.snapshot()


@router.post(
    "/api/v1/find/batch-scans/{scan_id}/continue",
    response_model=FindBatchSnapshot,
)
def continue_find_batch_scan(scan_id: str) -> dict[str, Any]:
    """在命中即停或取消后，继续补查未检查账号。"""
    accounts = _accounts_or_502()
    try:
        scan = deps.get_find_batch_manager().continue_scan(
            scan_id,
            accounts,
            deps.get_proxy_pool(),
        )
    except KeyError as exc:
        raise NotFoundError(f"扫描不存在: {scan_id}") from exc
    except ValueError as exc:
        raise StateConflictError(str(exc)) from exc
    return scan.snapshot()
