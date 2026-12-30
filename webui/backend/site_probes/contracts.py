# -*- coding: utf-8 -*-
"""网站拨测的 API 契约模型、枚举与领域常量。

字段与错误文案以 webui/API_CONTRACT.md 为准；本文件不读写 SQLite、不发起网络请求。
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

Verdict = Literal[
    "ok",
    "suspected_suspended",
    "dns_error",
    "web_unreachable",
    "http_status_error",
    "probe_error",
]
DnsStatus = Literal[
    "ok",
    "no_records",
    "nxdomain",
    "servfail",
    "refused",
    "error",
    "unavailable",
    "skipped",
]
HttpErrorKind = Literal[
    "", "timeout", "tls", "connection", "proxy", "redirect", "request"
]
Trigger = Literal["manual", "scheduled"]
RunStatus = Literal[
    "running", "cancelling", "done", "cancelled", "failed", "interrupted"
]
RunScope = Literal["all", "selected", "hosts"]
RunLane = Literal["batch", "single"]
EgressMode = Literal["direct", "proxy"]
EgressOverride = Literal["inherit", "direct", "proxy"]
DoHProvider = Literal["cloudflare", "google"]
ProbeMode = Literal["standard", "head", "minimal"]
ProbeModeOverride = Literal["inherit", "standard", "head", "minimal"]
OkStandard = Literal["any_http", "http_200"]
OkStandardOverride = Literal["inherit", "any_http", "http_200"]
HttpMethod = Literal["", "GET", "HEAD"]
RunItemStatus = Literal["pending", "running", "done", "cancelled"]
SignatureSource = Literal["url", "body"]
ProxyDiscoverySource = Literal["mihomo_api", "mihomo_config", "process"]
AnalyticsRange = Literal["24h", "7d", "30d"]
AnalyticsTrigger = Literal["all", "scheduled", "manual"]
AnalyticsGranularity = Literal["run", "bucket"]
AnalyticsPointTrigger = Literal["manual", "scheduled", ""]

VERDICTS: tuple[Verdict, ...] = (
    "ok",
    "suspected_suspended",
    "dns_error",
    "web_unreachable",
    "http_status_error",
    "probe_error",
)
TERMINAL_RUN_STATUSES = frozenset(
    {"done", "cancelled", "failed", "interrupted"}
)
ACTIVE_RUN_STATUSES = frozenset({"running", "cancelling"})

HISTORY_RETENTION_DAYS = 30
MAX_TERMINAL_RUNS = 20
DEFAULT_PROBE_CONCURRENCY = 32
MIN_PROBE_CONCURRENCY = 1
MAX_PROBE_CONCURRENCY = 200
LEGACY_PROBE_CONCURRENCY = 4
DEFAULT_SINGLE_PROBE_CONCURRENCY = 4
MIN_SINGLE_PROBE_CONCURRENCY = 1
MAX_SINGLE_PROBE_CONCURRENCY = 32
SITE_PROBE_WORKERS = DEFAULT_PROBE_CONCURRENCY
MAX_BULK_SITES = 2000
MAX_BULK_BYTES = 2 * 1024 * 1024
MAX_NOTE_CHARS = 200
DEFAULT_SCHEDULE_ENABLED = False
DEFAULT_SCHEDULE_INTERVAL_MINUTES = 60
MIN_SCHEDULE_INTERVAL_MINUTES = 5
MAX_SCHEDULE_INTERVAL_MINUTES = 1440
DEFAULT_EGRESS_MODE: EgressMode = "direct"
DEFAULT_DOH_PROVIDER: DoHProvider = "cloudflare"
DEFAULT_PROBE_MODE: ProbeMode = "minimal"
DEFAULT_PROBE_PATH = "/robots.txt"
DEFAULT_OK_STANDARD: OkStandard = "any_http"
MAX_PROBE_PATH_CHARS = 200
PROBE_MODES: tuple[ProbeMode, ...] = ("standard", "head", "minimal")
PROBE_MODE_OVERRIDES: tuple[ProbeModeOverride, ...] = (
    "inherit",
    "standard",
    "head",
    "minimal",
)
OK_STANDARDS: tuple[OkStandard, ...] = ("any_http", "http_200")
OK_STANDARD_OVERRIDES: tuple[OkStandardOverride, ...] = (
    "inherit",
    "any_http",
    "http_200",
)
OK_STANDARD_LABELS: dict[str, str] = {
    "any_http": "非 5xx HTTP 响应",
    "http_200": "仅 HTTP 200",
}
EGRESS_OVERRIDES: tuple[EgressOverride, ...] = ("inherit", "direct", "proxy")
DEFAULT_SOURCE = "manual"
MAX_SOURCE_CHARS = 60
MAX_SOURCE_LABEL_CHARS = 120
DEFAULT_RUN_LIST_LIMIT = 20
MAX_RUN_LIST_LIMIT = 100
INTERRUPTED_ITEM_REASON = "服务重启中断，未执行"
CANCELLED_ITEM_REASON = "已取消，未执行"
MAX_PROBE_PROXIES = 50
PROBE_PROXY_TEST_CONCURRENCY = 4
MAX_PROXY_DISCOVERY_CANDIDATES = 16
PROBE_PROXY_DISCOVERY_CONCURRENCY = 16
PROBE_PROXY_DISCOVERY_TIMEOUT = (3.0, 5.0)
DEFAULT_HISTORY_LIMIT = 50
MAX_HISTORY_LIMIT = 200
DEFAULT_ANALYTICS_RANGE: AnalyticsRange = "24h"
ANALYTICS_RANGE_SECONDS: dict[str, int] = {
    "24h": 24 * 60 * 60,
    "7d": 7 * 24 * 60 * 60,
    "30d": 30 * 24 * 60 * 60,
}
ANALYTICS_TRIGGERS: tuple[str, ...] = ("all", "scheduled", "manual")
ANALYTICS_MAX_RUN_POINTS = 240
ANALYTICS_BUCKET_SECONDS: tuple[int, ...] = (900, 3600, 21600, 86400)
MIN_TZ_OFFSET_MINUTES = -720
MAX_TZ_OFFSET_MINUTES = 840

DOH_ENDPOINTS: dict[DoHProvider, str] = {
    "cloudflare": "https://cloudflare-dns.com/dns-query",
    "google": "https://dns.google/resolve",
}
FALLBACK_DOH_PROVIDER: dict[DoHProvider, DoHProvider] = {
    "cloudflare": "google",
    "google": "cloudflare",
}

ROBOTS_TIMEOUT = (5.0, 8.0)
HOME_TIMEOUT = (10.0, 15.0)
DOH_TIMEOUT = (5.0, 8.0)
MAX_REDIRECTS = 5
BODY_PREFIX_BYTES = 64 * 1024
SLOW_HOME_MS = 3000

PARKING_HOSTS: tuple[str, ...] = (
    "sedoparking.com",
    "parkingcrew.net",
    "bodis.com",
    "above.com",
    "dan.com",
    "afternic.com",
    "hugedomains.com",
    "parklogic.com",
)
PARKING_KEYWORDS: tuple[str, ...] = (
    "domain is parked",
    "domain parking",
    "domain is for sale",
    "domain has expired",
    "domain suspended",
    "account suspended",
    "clienthold",
    "serverhold",
    "域名已过期",
    "域名已停用",
    "域名已停止解析",
)


class ReasonView(BaseModel):
    code: str
    message: str


class SignatureHit(BaseModel):
    code: str
    label: str
    source: SignatureSource


class DnsView(BaseModel):
    status: DnsStatus = "unavailable"
    rcode: str = ""
    a: list[str] = Field(default_factory=list)
    aaaa: list[str] = Field(default_factory=list)
    cname: list[str] = Field(default_factory=list)
    provider: DoHProvider = "cloudflare"
    fallback_used: bool = False
    elapsed_ms: int = 0
    error: str = ""


class HttpStageView(BaseModel):
    skipped: bool = False
    reachable: bool = False
    protocol: Literal["", "http", "https"] = ""
    method: HttpMethod = ""
    status_code: Optional[int] = None
    final_url: str = ""
    path: str = ""
    elapsed_ms: int = 0
    error_kind: HttpErrorKind = ""
    error: str = ""
    challenge: bool = False
    signatures: list[SignatureHit] = Field(default_factory=list)


def stage_total_elapsed_ms(
    dns: DnsView, robots: HttpStageView, home: HttpStageView
) -> int:
    """单站总耗时为各已执行阶段耗时之和；跳过阶段不计入。"""
    total = 0
    if dns.status != "skipped":
        total += max(0, int(dns.elapsed_ms))
    if not robots.skipped:
        total += max(0, int(robots.elapsed_ms))
    if not home.skipped:
        total += max(0, int(home.elapsed_ms))
    return total


class ProbeResultView(BaseModel):
    site_id: Optional[int] = None
    host: str
    run_id: str = ""
    trigger: Trigger = "manual"
    egress_mode: EgressMode = "direct"
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    probe_path: str = DEFAULT_PROBE_PATH
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    checked_at: str
    verdict: Verdict
    reasons: list[ReasonView] = Field(default_factory=list)
    dns: DnsView = Field(default_factory=DnsView)
    robots: HttpStageView = Field(default_factory=HttpStageView)
    home: HttpStageView = Field(default_factory=HttpStageView)
    signatures: list[SignatureHit] = Field(default_factory=list)
    elapsed_ms: int = 0

    @model_validator(mode="after")
    def _fill_elapsed_ms(self) -> "ProbeResultView":
        if self.elapsed_ms <= 0:
            self.elapsed_ms = stage_total_elapsed_ms(
                self.dns, self.robots, self.home
            )
        return self


class SiteView(BaseModel):
    id: int
    host: str
    note: str = ""
    enabled: bool = True
    source: str = "manual"
    source_label: str = ""
    probe_mode_override: ProbeModeOverride = "inherit"
    probe_path_override: str = ""
    probe_path: str = DEFAULT_PROBE_PATH
    ok_standard_override: OkStandardOverride = "inherit"
    egress_override: EgressOverride = "inherit"
    created_at: str = ""
    updated_at: str = ""
    latest_result: Optional[ProbeResultView] = None
    consecutive_failures: int = 0
    first_failure_at: str = ""


class VerdictCounts(BaseModel):
    ok: int = 0
    suspected_suspended: int = 0
    dns_error: int = 0
    web_unreachable: int = 0
    http_status_error: int = 0
    probe_error: int = 0


class SiteOverviewCounts(BaseModel):
    total: int = 0
    enabled: int = 0
    disabled: int = 0
    untested: int = 0
    verdicts: VerdictCounts


class RunItemView(BaseModel):
    site_id: Optional[int] = None
    host: str
    status: RunItemStatus
    verdict: str = ""
    result: Optional[ProbeResultView] = None
    egress_mode: EgressMode = "direct"
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    probe_path: str = DEFAULT_PROBE_PATH
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    incomplete_reason: str = ""
    retryable: bool = False


class RunSnapshot(BaseModel):
    run_id: str
    trigger: Trigger
    status: RunStatus
    scope: RunScope
    lane: RunLane = "batch"
    egress_mode: EgressMode
    egress_override: EgressOverride = "inherit"
    retry_of: str = ""
    doh_provider: DoHProvider
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    concurrency: int = DEFAULT_PROBE_CONCURRENCY
    total: int
    processed: int
    counts: VerdictCounts
    retryable_count: int = 0
    current_hosts: list[str] = Field(default_factory=list)
    items: list[RunItemView] = Field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    error: str = ""
    can_cancel: bool = False


class RunSummary(BaseModel):
    run_id: str
    trigger: Trigger
    status: RunStatus
    scope: RunScope
    lane: RunLane = "batch"
    egress_mode: EgressMode
    egress_override: EgressOverride = "inherit"
    retry_of: str = ""
    doh_provider: DoHProvider
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    concurrency: int = DEFAULT_PROBE_CONCURRENCY
    total: int
    counts: VerdictCounts
    retryable_count: int = 0
    started_at: str = ""
    finished_at: str = ""
    elapsed_ms: int = 0
    error: str = ""


class RunListResponse(BaseModel):
    items: list[RunSummary] = Field(default_factory=list)
    total: int = 0
    limit: int = DEFAULT_RUN_LIST_LIMIT
    offset: int = 0


class ProbeProxyAvailability(BaseModel):
    active: bool = False
    enabled_count: int = 0
    total: int = 0


class ProbeProxyEntryView(BaseModel):
    id: str
    url: str
    enabled: bool


class ProbeProxyConfigResponse(BaseModel):
    entries: list[ProbeProxyEntryView] = Field(default_factory=list)
    enabled_count: int = 0
    total: int = 0
    active: bool = False


class ProbeProxyEntryInput(BaseModel):
    id: Optional[str] = None
    url: Optional[str] = None
    enabled: bool = True


class ProbeProxyUpdateRequest(BaseModel):
    entries: list[ProbeProxyEntryInput] = Field(default_factory=list)


class ProbeProxyTestRequest(BaseModel):
    entries: list[ProbeProxyEntryInput] = Field(default_factory=list)
    doh_provider: DoHProvider = "cloudflare"


class ProbeProxyTestResult(BaseModel):
    index: int
    id: str = ""
    ok: bool
    elapsed_ms: int = 0
    error: str = ""


class ProbeProxyTestResponse(BaseModel):
    results: list[ProbeProxyTestResult] = Field(default_factory=list)
    checked_at: str


class ProbeProxyDiscoverCandidate(BaseModel):
    url: str
    source: ProxyDiscoverySource
    label: str
    group: str = ""
    name: str = ""
    elapsed_ms: int = 0


class ProbeProxyDiscoverResponse(BaseModel):
    candidates: list[ProbeProxyDiscoverCandidate] = Field(default_factory=list)
    discovered: int = 0
    skipped: int = 0
    verified: bool = False
    elapsed_ms: int = 0
    checked_at: str


class SiteProbeSettingsView(BaseModel):
    schedule_enabled: bool = False
    schedule_interval_minutes: int = 60
    egress_mode: EgressMode = "direct"
    doh_provider: DoHProvider = "cloudflare"
    probe_mode: ProbeMode = DEFAULT_PROBE_MODE
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    probe_concurrency: int = DEFAULT_PROBE_CONCURRENCY
    single_probe_concurrency: int = DEFAULT_SINGLE_PROBE_CONCURRENCY
    updated_at: str = ""
    next_run_at: str = ""
    proxy: ProbeProxyAvailability = Field(default_factory=ProbeProxyAvailability)


class SiteListResponse(BaseModel):
    items: list[SiteView] = Field(default_factory=list)
    counts: SiteOverviewCounts
    active_run: Optional[RunSnapshot] = None
    active_single_runs: list[RunSnapshot] = Field(default_factory=list)
    latest_run: Optional[RunSummary] = None
    settings: SiteProbeSettingsView


class SiteCreateRequest(BaseModel):
    host: str
    note: str = ""


class SiteUpdateRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=MAX_NOTE_CHARS)
    enabled: Optional[bool] = None
    probe_mode_override: Optional[ProbeModeOverride] = None
    probe_path_override: Optional[str] = None
    ok_standard_override: Optional[OkStandardOverride] = None
    egress_override: Optional[EgressOverride] = None


class SiteBulkRequest(BaseModel):
    content: str
    source: Optional[str] = None
    source_label: Optional[str] = None


class InvalidSiteItem(BaseModel):
    index: int
    raw: str
    reason: str


class SiteBulkResponse(BaseModel):
    added: int
    existing: int
    invalid: int
    invalid_items: list[InvalidSiteItem] = Field(default_factory=list)
    added_hosts: list[str] = Field(default_factory=list)
    existing_hosts: list[str] = Field(default_factory=list)


class BulkStatusRequest(BaseModel):
    site_ids: list[int]
    enabled: bool


class BulkStatusResponse(BaseModel):
    updated: int
    enabled: bool


class BulkDeleteRequest(BaseModel):
    site_ids: list[int]


class BulkDeleteResponse(BaseModel):
    deleted: int


class SiteDeleteResponse(BaseModel):
    deleted: bool


class RunCreateRequest(BaseModel):
    scope: RunScope = "all"
    site_ids: list[int] = Field(default_factory=list)
    hosts: list[str] = Field(default_factory=list)
    egress_override: EgressOverride = "inherit"


class SiteHistoryResponse(BaseModel):
    site_id: int
    host: str
    limit: int
    items: list[ProbeResultView] = Field(default_factory=list)


class SiteProbeAnalyticsPoint(BaseModel):
    start: str
    end: str
    run_id: str = ""
    trigger: AnalyticsPointTrigger = ""
    run_count: int = 0
    total: int = 0
    completed: int = 0
    counts: VerdictCounts
    site_abnormal: int = 0
    availability: Optional[float] = None


class SiteProbeAnalyticsSummary(BaseModel):
    run_count: int = 0
    valid_run_count: int = 0
    total: int = 0
    completed: int = 0
    counts: VerdictCounts
    site_abnormal: int = 0
    availability: Optional[float] = None
    latest_run_id: str = ""
    latest_run_at: str = ""
    latest_availability: Optional[float] = None


class SiteProbeAnalyticsResponse(BaseModel):
    range: AnalyticsRange
    trigger: AnalyticsTrigger
    window_start: str
    window_end: str
    generated_at: str
    timezone_offset_minutes: int
    granularity: AnalyticsGranularity
    bucket_seconds: int = 0
    retention_days: int = HISTORY_RETENTION_DAYS
    points: list[SiteProbeAnalyticsPoint] = Field(default_factory=list)
    summary: SiteProbeAnalyticsSummary


class SiteProbeAnalyticsRunItem(BaseModel):
    run_id: str
    trigger: Trigger
    started_at: str
    finished_at: str = ""
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    elapsed_ms: int = 0
    total: int = 0
    completed: int = 0
    counts: VerdictCounts
    site_abnormal: int = 0
    availability: Optional[float] = None


class SiteProbeAnalyticsRunListResponse(BaseModel):
    items: list[SiteProbeAnalyticsRunItem] = Field(default_factory=list)
    total: int = 0
    limit: int = DEFAULT_RUN_LIST_LIMIT
    offset: int = 0
    window_start: str
    window_end: str


class SiteProbeAnalyticsSiteItem(BaseModel):
    site_id: Optional[int] = None
    host: str
    in_sites: bool = False
    status: RunItemStatus
    verdict: str = ""
    ok_standard: OkStandard = DEFAULT_OK_STANDARD
    reasons: list[ReasonView] = Field(default_factory=list)
    elapsed_ms: int = 0


class SiteProbeAnalyticsRunSitesResponse(BaseModel):
    run: SiteProbeAnalyticsRunItem
    items: list[SiteProbeAnalyticsSiteItem] = Field(default_factory=list)


class SiteProbeSettingsUpdate(BaseModel):
    schedule_enabled: bool
    schedule_interval_minutes: int
    egress_mode: EgressMode
    doh_provider: DoHProvider
    probe_mode: ProbeMode
    ok_standard: Optional[OkStandard] = None
    probe_concurrency: int = DEFAULT_PROBE_CONCURRENCY
    single_probe_concurrency: int = DEFAULT_SINGLE_PROBE_CONCURRENCY

    @field_validator("single_probe_concurrency", mode="before")
    @classmethod
    def _single_probe_concurrency_must_be_int(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("单站并发必须为整数")
        return value
