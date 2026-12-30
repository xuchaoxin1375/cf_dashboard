# -*- coding: utf-8 -*-
"""网站拨测路由：鉴权、请求模型、response_model 与响应映射。

领域逻辑在 webui/backend/site_probes/，契约见 webui/API_CONTRACT.md。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from .. import deps
from ..auth import require_auth
from ..site_probes.contracts import (
    BulkDeleteRequest,
    BulkDeleteResponse,
    BulkStatusRequest,
    BulkStatusResponse,
    ProbeProxyConfigResponse,
    ProbeProxyDiscoverResponse,
    ProbeProxyTestRequest,
    ProbeProxyTestResponse,
    ProbeProxyUpdateRequest,
    RunCreateRequest,
    RunListResponse,
    RunSnapshot,
    SiteBulkRequest,
    SiteBulkResponse,
    SiteCreateRequest,
    SiteDeleteResponse,
    SiteHistoryResponse,
    SiteListResponse,
    SiteProbeAnalyticsResponse,
    SiteProbeAnalyticsRunListResponse,
    SiteProbeAnalyticsRunSitesResponse,
    SiteProbeSettingsUpdate,
    SiteProbeSettingsView,
    SiteUpdateRequest,
    SiteView,
)

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get("/api/v1/site-probes/sites", response_model=SiteListResponse)
def list_site_probe_sites() -> dict[str, Any]:
    return deps.get_site_probe_manager().list_overview()


@router.post("/api/v1/site-probes/sites", response_model=SiteView)
def add_site_probe_site(payload: SiteCreateRequest) -> dict[str, Any]:
    return deps.get_site_probe_manager().add_site(payload.host, payload.note)


@router.post("/api/v1/site-probes/sites/bulk", response_model=SiteBulkResponse)
def bulk_add_site_probe_sites(payload: SiteBulkRequest) -> dict[str, Any]:
    return deps.get_site_probe_manager().bulk_add(
        payload.content,
        source=payload.source,
        source_label=payload.source_label,
    )


@router.post(
    "/api/v1/site-probes/sites/bulk-status", response_model=BulkStatusResponse
)
def bulk_update_site_probe_status(
    payload: BulkStatusRequest,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().bulk_set_status(
        payload.site_ids, payload.enabled
    )


@router.post(
    "/api/v1/site-probes/sites/bulk-delete", response_model=BulkDeleteResponse
)
def bulk_delete_site_probe_sites(payload: BulkDeleteRequest) -> dict[str, Any]:
    return deps.get_site_probe_manager().bulk_delete(payload.site_ids)


@router.patch("/api/v1/site-probes/sites/{site_id}", response_model=SiteView)
def update_site_probe_site(
    site_id: int, payload: SiteUpdateRequest
) -> dict[str, Any]:
    return deps.get_site_probe_manager().update_site(
        site_id,
        note=payload.note,
        enabled=payload.enabled,
        probe_mode_override=payload.probe_mode_override,
        probe_path_override=payload.probe_path_override,
        ok_standard_override=payload.ok_standard_override,
        egress_override=payload.egress_override,
    )


@router.delete(
    "/api/v1/site-probes/sites/{site_id}", response_model=SiteDeleteResponse
)
def delete_site_probe_site(site_id: int) -> dict[str, Any]:
    return deps.get_site_probe_manager().delete_site(site_id)


@router.get(
    "/api/v1/site-probes/sites/{site_id}/history",
    response_model=SiteHistoryResponse,
)
def get_site_probe_history(
    site_id: int, limit: int = 50
) -> dict[str, Any]:
    return deps.get_site_probe_manager().history(site_id, limit)


@router.post("/api/v1/site-probes/runs", response_model=RunSnapshot)
def start_site_probe_run(
    payload: RunCreateRequest | None = None,
) -> dict[str, Any]:
    request = payload or RunCreateRequest()
    return deps.get_site_probe_manager().start_run(
        scope=request.scope,
        site_ids=request.site_ids,
        hosts=request.hosts,
        egress_override=request.egress_override,
        trigger="manual",
    )


@router.get("/api/v1/site-probes/runs", response_model=RunListResponse)
def list_site_probe_runs(
    status: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    sort: str = "",
    order: str = "",
) -> dict[str, Any]:
    return deps.get_site_probe_manager().list_runs(
        status=status, q=q, limit=limit, offset=offset, sort=sort, order=order
    )


@router.get("/api/v1/site-probes/runs/{run_id}", response_model=RunSnapshot)
def get_site_probe_run(run_id: str) -> dict[str, Any]:
    return deps.get_site_probe_manager().get_run(run_id)


@router.post(
    "/api/v1/site-probes/runs/{run_id}/cancel", response_model=RunSnapshot
)
def cancel_site_probe_run(run_id: str) -> dict[str, Any]:
    return deps.get_site_probe_manager().cancel_run(run_id)


@router.post(
    "/api/v1/site-probes/runs/{run_id}/retry", response_model=RunSnapshot
)
def retry_site_probe_run(run_id: str) -> dict[str, Any]:
    return deps.get_site_probe_manager().retry_run(run_id)


@router.get(
    "/api/v1/site-probes/analytics/availability",
    response_model=SiteProbeAnalyticsResponse,
)
def get_site_probe_analytics_availability(
    range_value: str = Query("24h", alias="range"),
    trigger: str = "all",
    tz_offset_minutes: str = "",
) -> dict[str, Any]:
    return deps.get_site_probe_manager().analytics_availability(
        range_value=range_value,
        trigger=trigger,
        tz_offset_minutes=tz_offset_minutes,
    )


@router.get(
    "/api/v1/site-probes/analytics/runs",
    response_model=SiteProbeAnalyticsRunListResponse,
)
def list_site_probe_analytics_runs(
    range_value: str = Query("24h", alias="range"),
    trigger: str = "all",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().analytics_runs(
        range_value=range_value,
        trigger=trigger,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/api/v1/site-probes/analytics/runs/{run_id}/sites",
    response_model=SiteProbeAnalyticsRunSitesResponse,
)
def get_site_probe_analytics_run_sites(run_id: str) -> dict[str, Any]:
    return deps.get_site_probe_manager().analytics_run_sites(run_id)


@router.get(
    "/api/v1/site-probes/settings", response_model=SiteProbeSettingsView
)
def get_site_probe_settings() -> dict[str, Any]:
    return deps.get_site_probe_manager().get_settings_view()


@router.put(
    "/api/v1/site-probes/settings", response_model=SiteProbeSettingsView
)
def update_site_probe_settings(
    payload: SiteProbeSettingsUpdate,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().update_settings(
        schedule_enabled=payload.schedule_enabled,
        schedule_interval_minutes=payload.schedule_interval_minutes,
        egress_mode=payload.egress_mode,
        doh_provider=payload.doh_provider,
        probe_mode=payload.probe_mode,
        ok_standard=payload.ok_standard,
        probe_concurrency=payload.probe_concurrency,
        single_probe_concurrency=payload.single_probe_concurrency,
    )


@router.get(
    "/api/v1/site-probes/proxy", response_model=ProbeProxyConfigResponse
)
def get_site_probe_proxy_config() -> dict[str, Any]:
    return deps.get_site_probe_manager().get_proxy_config()


@router.put(
    "/api/v1/site-probes/proxy", response_model=ProbeProxyConfigResponse
)
def update_site_probe_proxy_config(
    payload: ProbeProxyUpdateRequest,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().update_proxies(
        [item.model_dump() for item in payload.entries]
    )


@router.get(
    "/api/v1/site-probes/proxy/discover",
    response_model=ProbeProxyDiscoverResponse,
)
def discover_site_probe_proxies(
    doh_provider: str = "cloudflare",
    verify_connectivity: bool = False,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().discover_proxies(
        doh_provider, verify_connectivity=verify_connectivity
    )


@router.post(
    "/api/v1/site-probes/proxy/test", response_model=ProbeProxyTestResponse
)
def test_site_probe_proxy_connectivity(
    payload: ProbeProxyTestRequest,
) -> dict[str, Any]:
    return deps.get_site_probe_manager().test_proxies(
        [item.model_dump() for item in payload.entries],
        payload.doh_provider,
    )
