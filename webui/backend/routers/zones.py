# -*- coding: utf-8 -*-
"""zone 列表、CSV 与激活检查路由。"""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from .. import engine_adapter
from ..auth import require_auth
from ..errors import InvalidInputError
from ..pagination import paginate
from ..services.accounts import lookup_accounts
from ..services.condition_filters import (
    ZONE_FILTER_SPEC,
    ConditionQuery,
    matches_condition_query,
    parse_condition_query,
    zone_condition_values,
)
from ..services.zones import (
    ZoneActivationCheckRequest,
    ZoneActivationCheckResponse,
    ZoneDeleteRequest,
    ZoneDeleteResponse,
    ZoneListResponse,
    get_zones,
    remove_zone,
    resolve_zone,
)

router = APIRouter(dependencies=[Depends(require_auth)])


def _parse_zone_conditions(
    conditions: list[str] | None, match: str
) -> ConditionQuery:
    try:
        return parse_condition_query(conditions, match, ZONE_FILTER_SPEC)
    except ValueError as exc:
        raise InvalidInputError(str(exc)) from exc


@router.get("/api/v1/zones", response_model=ZoneListResponse)
def zones(
    account: str,
    filter: str = "",  # noqa: A002 - 查询参数名与接口契约一致
    status: str = "all",
    condition: list[str] | None = Query(default=None),
    match: str = "all",
    page: int = 1,
    per_page: int = 50,
) -> dict[str, Any]:
    condition_query = _parse_zone_conditions(condition, match)
    matched = lookup_accounts([account])
    try:
        all_zones = get_zones(matched[0])
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    keyword = (filter or "").strip().lower()
    want_status = (status or "all").strip().lower()
    rows = []
    for z in all_zones:
        if keyword and keyword not in str(z.get("name", "")).lower():
            continue
        if want_status != "all" and str(z.get("status", "")) != want_status:
            continue
        if not matches_condition_query(
            zone_condition_values(z, account=account), condition_query
        ):
            continue
        rows.append(
            {
                "name": z.get("name", ""),
                "status": z.get("status", ""),
                "id": z.get("id", ""),
                "name_servers": [
                    str(item)
                    for item in (z.get("name_servers") or [])
                    if str(item)
                ],
            }
        )
    data = paginate(rows, page, per_page)
    data.update({"account": account})
    return data


@router.get("/api/v1/zones.csv")
def zones_csv(
    account: str,
    filter: str = "",  # noqa: A002 - 与 zones 查询同名保持一致
    status: str = "all",
    condition: list[str] | None = Query(default=None),
    match: str = "all",
) -> Response:
    condition_query = _parse_zone_conditions(condition, match)
    matched = lookup_accounts([account])
    try:
        all_zones = get_zones(matched[0])
    except engine_adapter.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    keyword = (filter or "").strip().lower()
    want_status = (status or "all").strip().lower()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=engine_adapter.zones_csv_fieldnames())
    writer.writeheader()
    count = 0
    for z in all_zones:
        if keyword and keyword not in str(z.get("name", "")).lower():
            continue
        if want_status != "all" and str(z.get("status", "")) != want_status:
            continue
        if not matches_condition_query(
            zone_condition_values(z, account=account), condition_query
        ):
            continue
        writer.writerow(
            {
                "account": account,
                "name": z.get("name", ""),
                "status": z.get("status", ""),
                "zone_id": z.get("id", ""),
                "nameservers": ";".join(z.get("name_servers") or []),
            }
        )
        count += 1
        if count >= 5000:
            break
    return Response(
        content="\ufeff" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=zones_{account}.csv"},
    )


@router.post("/api/v1/zones/activation-check", response_model=ZoneActivationCheckResponse)
def activation_check(payload: ZoneActivationCheckRequest) -> dict[str, Any]:
    matched = lookup_accounts([payload.account])
    zone_id, zone_name = resolve_zone(matched[0], payload.zone)
    try:
        updater = engine_adapter.build_updater(matched[0])
        updater.trigger_activation_check(zone_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"催激活失败: {exc}") from exc
    return {"account": payload.account, "zone": zone_name, "triggered": True}


@router.post("/api/v1/zones/delete", response_model=ZoneDeleteResponse)
def delete_zone(payload: ZoneDeleteRequest) -> dict[str, Any]:
    account_name = (payload.account or "").strip()
    if not account_name:
        raise HTTPException(status_code=400, detail="请选择目标账号")
    matched = lookup_accounts([account_name])
    return remove_zone(matched[0], payload.zone, payload.zone_id)
