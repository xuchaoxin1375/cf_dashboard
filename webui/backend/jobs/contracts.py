# -*- coding: utf-8 -*-
"""任务领域请求/响应模型与提交参数校验。"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from ..pagination import Page

RECORD_ACTION_MODES = {"update", "set_attrs", "delete_wildcard", "delete_ip"}
MAX_ZONE_TARGETS = 1000


class JobZoneTarget(BaseModel):
    """记录级任务目标：zone 为空表示该账号全部域名。"""

    account: str
    zone: str = ""


class JobSubmit(BaseModel):
    """提交任务请求体（字段与操作表单同源）。"""

    mode: str = "update"
    accounts: list[str] = Field(default_factory=list)
    record_type: str = "auto"
    old_content: Optional[str] = None
    new_content: Optional[str] = None
    delete_ip: Optional[str] = None
    record_ids: list[str] = Field(default_factory=list)
    delete_zone_mode: str = "dns"
    set_proxied: Optional[str] = None
    set_ttl: Optional[int] = None
    include_subdomains: bool = True
    whitelist: list[str] = Field(default_factory=list)
    whitelist_file: Optional[str] = None
    domains: list[str] = Field(default_factory=list)
    zone_targets: list[JobZoneTarget] = Field(default_factory=list)
    resume_csv: Optional[str] = None
    backup_dir: Optional[str] = None
    confirm: Optional[str] = None
    add_domain: Optional[str] = None
    add_records: list[str] = Field(default_factory=list)
    proxied: bool = True
    ttl: int = 1
    allow_multi_value: bool = False
    export_fmt: str = "json"
    export_dir: str = ""
    server_ip: str = ""
    forward_email: str = ""
    ssl_mode: str = ""
    create_zone: bool = False
    activation_timeout: Optional[float] = None
    activation_interval: Optional[float] = None
    do_dns: bool = True
    do_activation: bool = True
    do_email: bool = True
    do_ssl: bool = True
    do_security: bool = True
    do_optimize: bool = True
    speed: str = "eco"
    scope: str = "account"
    max_retries: int = 5
    workers: Optional[int] = None
    account_workers: Optional[int] = None
    request_interval: Optional[float] = None
    retry_base: Optional[float] = None
    retry_max: Optional[float] = None
    dry_run: bool = True
    label: Optional[str] = None


def _non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def normalize_zone_targets(raw_targets: Any) -> tuple[list[dict[str, str]], Optional[str]]:
    """归一化跨域名目标：(account, zone) 去重保序；zone 为空表示账号全部域名。"""
    if raw_targets is None:
        return [], None
    if not isinstance(raw_targets, (list, tuple)):
        return [], "zone_targets 必须是目标数组"
    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    account_has_all: set[str] = set()
    account_has_named: set[str] = set()
    for item in raw_targets:
        if isinstance(item, JobZoneTarget):
            account_raw = item.account
            zone_raw = item.zone
        elif isinstance(item, dict):
            account_raw = item.get("account")
            zone_raw = item.get("zone", "")
        else:
            return [], "zone_targets 每项必须包含账号与域名"
        account = account_raw.strip() if isinstance(account_raw, str) else ""
        zone = zone_raw.strip().lower() if isinstance(zone_raw, str) else ""
        if not account:
            return [], "zone_targets 每项必须包含账号"
        if zone:
            account_has_named.add(account)
        else:
            account_has_all.add(account)
        if account in account_has_all and account in account_has_named:
            return [], f"同一账号不能同时指定全部域名与具体域名: {account}"
        key = (account, zone)
        if key in seen:
            continue
        seen.add(key)
        normalized.append({"account": account, "zone": zone})
        if len(normalized) > MAX_ZONE_TARGETS:
            return [], f"zone_targets 单次最多 {MAX_ZONE_TARGETS} 项"
    return normalized, None


def validate_job_params(params: dict[str, Any], accounts: list[str]) -> Optional[str]:
    """返回错误信息，无错误返回 None。params 与 runner.run_operation_job 同源。"""
    if not accounts:
        return "至少选择一个账号"
    mode = str(params.get("mode", "update"))
    domains = list(params.get("domains") or [])
    whitelist = list(params.get("whitelist") or [])
    resume_entries = params.get("resume_entries")
    zone_targets, zone_target_error = normalize_zone_targets(
        params.get("zone_targets") or []
    )
    if zone_target_error:
        return zone_target_error
    has_zone_targets = bool(zone_targets)
    has_scope = bool(domains or whitelist or resume_entries or zone_targets)
    record_ids = list(params.get("record_ids") or [])
    if record_ids:
        if mode not in RECORD_ACTION_MODES:
            return "record_ids 仅支持记录级动作"
        if has_zone_targets:
            return "record_ids 不能与 zone_targets 同时使用"
        if not domains:
            return "record_ids 必须同时指定域名范围"
        if len(record_ids) > 500:
            return "record_ids 单次最多 500 条"
    if has_zone_targets:
        if mode not in RECORD_ACTION_MODES:
            return "zone_targets 仅支持记录级动作"
        if domains:
            return "zone_targets 不能与 domains 同时使用"
        target_accounts = {item["account"] for item in zone_targets}
        selected_accounts = {
            str(name).strip() for name in accounts if str(name).strip()
        }
        if target_accounts != selected_accounts:
            return "zone_targets 的账号必须与 accounts 一致"

    if mode == "update":
        if not _non_empty_str(params.get("new_content")):
            return "更新模式必须提供 new_content"
    elif mode == "delete_wildcard":
        if not has_scope:
            return "删除类必须限定范围：请指定域名或白名单"
    elif mode == "delete_ip":
        if not _non_empty_str(params.get("delete_ip")):
            return "删除指定 IP 模式必须提供 delete_ip"
        if not has_scope:
            return "删除类必须限定范围：请指定域名或白名单"
    elif mode == "delete_zone":
        if not has_scope:
            return "删除类必须限定范围：请指定域名或白名单"
        if not _non_empty_str(params.get("backup_dir")):
            return "删域名必须填写快照目录（backup_dir）"
        if str(params.get("confirm", "")) != "DELETE":
            return "删域名二次确认须输入 DELETE"
    elif mode == "add":
        if not _non_empty_str(params.get("add_domain")) and not domains:
            return "添加模式必须有目标：新域名或指定域名首个"
        records = list(params.get("add_records") or [])
        if not _non_empty_str(params.get("add_domain")) and not records:
            return "添加模式必须提供 add_domain 或 add_records"
    elif mode == "set_attrs":
        if params.get("set_proxied") is None and params.get("set_ttl") is None:
            return "属性设置必须指定 set_proxied 或 set_ttl"
    elif mode == "export":
        if not _non_empty_str(params.get("export_dir")):
            return "导出模式必须提供 export_dir"
    elif mode == "provision":
        if not domains:
            return "配置模式必须指定域名（domains）"
        ssl_mode = str(params.get("ssl_mode", "") or "")
        if ssl_mode and ssl_mode not in {"flexible", "full", "strict", "off"}:
            return f"不支持的 SSL 模式: {ssl_mode}"
        for key in ("activation_timeout", "activation_interval"):
            val = params.get(key)
            if val is not None:
                try:
                    if float(val) <= 0:
                        return f"{key} 必须大于 0"
                except (TypeError, ValueError):
                    return f"{key} 无效"
    else:
        return f"不支持的模式: {mode}"
    return None


class JobScope(BaseModel):
    accounts: list[str]
    domains: list[str]
    whitelist_count: int
    record_ids_count: int = 0
    zone_targets_count: int = 0
    add_domain: Optional[str] = None
    delete_ip: Optional[str] = None


class JobZoneSummary(BaseModel):
    total: int
    done: int


class JobSnapshot(BaseModel):
    job_id: str
    id: str
    label: str
    kind: str
    mode: str
    status: str
    accounts_done: int
    accounts_total: int
    current_account: str
    account_status: dict[str, str]
    zone_summary: dict[str, JobZoneSummary]
    result_count: int
    failure_count: int
    anomaly_count: int
    dry_run: bool
    scope: JobScope
    exit_code: Optional[int] = None
    error: str
    created_at: str
    finished_at: str
    verdict: list[str]


class JobListResponse(BaseModel):
    jobs: list[JobSnapshot]


class JobIdResponse(BaseModel):
    job_id: str


class JobZoneRow(BaseModel):
    zone: str
    state: str


class JobZonesResponse(BaseModel):
    job_id: str
    account: str
    rows: list[JobZoneRow]
    truncated: bool
    total: int


class JobResultRow(BaseModel):
    account: str
    zone: str
    name: str
    type: str
    old: Optional[str] = None
    new: Optional[str] = None
    status: str
    message: str


class JobResultsResponse(Page[JobResultRow]):
    job_id: str


class JobLogsResponse(BaseModel):
    job_id: str
    total: int
    offset: int
    logs: list[str]
    events: list[dict[str, Any]]


class JobFailureRow(BaseModel):
    account: str = ""
    zone: str = ""
    record_id: str = ""
    name: str = ""
    type: str = ""
    old_content: Optional[str] = ""
    new_content: Optional[str] = ""
    action: str = "batch"
    status: str = ""
    attempts: int = 1
    error: str = ""
    timestamp: str = ""


class JobFailuresResponse(Page[JobFailureRow]):
    job_id: str


class JobAnomalyRow(BaseModel):
    account: str = ""
    zone: str = ""
    zone_id: str = ""
    method: str = ""
    endpoint: str = ""
    kind: str = ""
    http_status: str = ""
    attempts: int = 1
    resolved: str = "no"
    error: str = ""
    timestamp: str = ""


class JobAnomaliesResponse(Page[JobAnomalyRow]):
    job_id: str


class JobExportItem(BaseModel):
    index: int
    zone: str
    path: str


class JobExportsResponse(BaseModel):
    job_id: str
    total: int
    items: list[JobExportItem]


class JobCancelResponse(BaseModel):
    job_id: str
    cancelled: bool
