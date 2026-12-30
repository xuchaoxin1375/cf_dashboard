import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  ChartLine,
  Check,
  Eye,
  History,
  Info,
  ListFilter,
  Loader2,
  RefreshCw,
  Search,
  Table2,
  X,
} from "lucide-react";
import {
  Component,
  Suspense,
  lazy,
  useCallback,
  useDeferredValue,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ErrorInfo,
  type ReactNode,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  useSiteProbeAnalytics,
  useSiteProbeAnalyticsRuns,
  useSiteProbeAnalyticsRunSites,
} from "../../api/hooks";
import { ApiError } from "../../api/client";
import type {
  ApiSiteProbeAnalyticsPoint,
  ApiSiteProbeAnalyticsRange,
  ApiSiteProbeAnalyticsResponse,
  ApiSiteProbeAnalyticsRunItem,
  ApiSiteProbeAnalyticsSiteItem,
  ApiSiteProbeAnalyticsTrigger,
  ApiSiteProbeVerdict,
} from "../../types";
import { apiErrorText } from "../../shared/errors";
import { formatElapsed } from "../../shared/format";
import { recoverFromStaleChunkError } from "../../shared/staleChunkReload";
import {
  SITE_PROBE_ANALYTICS_RANGES,
  SITE_PROBE_ANALYTICS_RANGE_LABELS,
  SITE_PROBE_ANALYTICS_TRIGGERS,
  SITE_PROBE_ANALYTICS_TRIGGER_LABELS,
  analyticsCompletedSample,
  analyticsGranularityLabel,
  analyticsPointRangeText,
  analyticsWindowText,
  buildSiteProbeAnalyticsSearch,
  formatAnalyticsClock,
  formatAnalyticsDateTime,
  formatAnalyticsPercent,
  readSiteProbeAnalyticsSearch,
  type SiteProbeAnalyticsUrlState,
} from "../../shared/siteProbeAnalytics";
import {
  SITE_PROBE_VERDICTS,
  SITE_PROBE_VERDICT_LABELS,
  formatSiteProbeTime,
  siteProbeOkStandardLabel,
  siteProbeTriggerLabel,
  siteProbeVerdictLabel,
  siteProbeVerdictTone,
} from "../../shared/siteProbes";
import { AnchoredPopover } from "../table/AnchoredPopover";
import { ActiveFilterBar, type ActiveFilterChipItem } from "../table/ActiveFilterBar";
import { TableFooter } from "../table/TableFooter";
import { TablePagination } from "../table/TablePagination";
import { SiteProbeStatusBadge } from "./SiteProbeStatusBadge";

const SiteProbeAnalyticsChart = lazy(() => import("./SiteProbeAnalyticsChart"));

const RUN_PAGE_SIZES = [10, 20, 50, 100] as const;
const SITE_PAGE_SIZES = [50, 100, 200] as const;

type ChartMode = "trend" | "composition" | "table";

const VERDICT_FILTERS = [
  { value: "all", label: "全部结论" },
  { value: "ok", label: "正常" },
  { value: "abnormal", label: "站点异常" },
  { value: "http_status_error", label: "HTTP 状态异常" },
  { value: "probe_error", label: "探测失败" },
] as const;

type SiteVerdictFilter = (typeof VERDICT_FILTERS)[number]["value"];

const ABNORMAL_VERDICTS = new Set([
  "suspected_suspended",
  "dns_error",
  "web_unreachable",
  "http_status_error",
]);

function isAbnormalVerdict(verdict: string): boolean {
  return ABNORMAL_VERDICTS.has(verdict);
}

function reasonText(item: ApiSiteProbeAnalyticsSiteItem): string {
  return item.reasons
    .map((reason) => reason.message)
    .filter(Boolean)
    .join("；");
}

function siteStatusLabel(item: ApiSiteProbeAnalyticsSiteItem): string {
  if (item.status === "done") return siteProbeVerdictLabel(item.verdict);
  if (item.status === "cancelled") return "已取消";
  if (item.status === "running") return "正在拨测";
  return "等待拨测中";
}

function siteStatusTone(item: ApiSiteProbeAnalyticsSiteItem): string {
  if (item.status === "done") return siteProbeVerdictTone(item.verdict);
  if (item.status === "cancelled") return "cancelled";
  if (item.status === "running") return "running";
  return "pending";
}

function emptyVerdictCounts() {
  return {
    ok: 0,
    suspected_suspended: 0,
    dns_error: 0,
    web_unreachable: 0,
    http_status_error: 0,
    probe_error: 0,
  };
}

function chartSummarySentence(
  data: ApiSiteProbeAnalyticsResponse,
): string {
  const summary = data.summary;
  const rangeLabel = SITE_PROBE_ANALYTICS_RANGE_LABELS[data.range];
  if (summary.run_count === 0) {
    return `最近 ${rangeLabel}内没有符合口径的已完成全量批量轮次。`;
  }
  const completed = analyticsCompletedSample(summary.counts);
  if (summary.availability === null) {
    return `最近 ${rangeLabel}内共 ${summary.run_count} 轮符合口径，但均无完成样本（六类计数合计为 0），可用率显示 —。`;
  }
  return (
    `最近 ${rangeLabel}内共 ${summary.run_count} 轮符合口径（有效轮次 ${summary.valid_run_count}）；` +
    `区间可用率 ${formatAnalyticsPercent(summary.availability)}（正常 ${summary.counts.ok} / 完成样本 ${completed}）；` +
    `站点异常 ${summary.site_abnormal}（疑似停止解析 ${summary.counts.suspected_suspended}、` +
    `解析异常 ${summary.counts.dns_error}、无法访问 ${summary.counts.web_unreachable}、` +
    `HTTP 状态异常 ${summary.counts.http_status_error}），` +
    `探测失败 ${summary.counts.probe_error}。`
  );
}

class AnalyticsChartBoundary extends Component<
  { children: ReactNode; resetKey: string },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("历史分析图表渲染失败", error, info);
    recoverFromStaleChunkError(error);
  }

  componentDidUpdate(previous: { resetKey: string }) {
    if (previous.resetKey !== this.props.resetKey && this.state.failed) {
      this.setState({ failed: false });
    }
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div
        className="empty-state site-probe-analytics-chart-error"
        role="alert"
        data-analytics-chart-error
      >
        <AlertTriangle size={24} aria-hidden="true" />
        <p className="empty-title">图表加载或渲染失败</p>
        <p className="empty-copy">
          图表组件未能加载或渲染，轮次列表与站点明细仍可使用；可重试或刷新页面。
        </p>
        <div className="site-probe-analytics-empty-actions">
          <button
            type="button"
            className="button ghost"
            onClick={() => this.setState({ failed: false })}
            data-analytics-chart-retry
          >
            <RefreshCw size={14} aria-hidden="true" />
            重试
          </button>
          <button
            type="button"
            className="button ghost"
            onClick={() => window.location.reload()}
          >
            刷新页面
          </button>
        </div>
      </div>
    );
  }
}

function AnalyticsLoading({ label }: { label: string }) {
  return (
    <div className="site-probe-loading" aria-busy="true">
      <div className="site-probe-dialog-loading" role="status">
        <Loader2 size={16} className="spin" aria-hidden="true" />
        {label}
      </div>
      <div className="site-probe-analytics-skeleton" aria-hidden="true">
        <span className="skeleton-line skeleton-w-55" />
        <span className="skeleton-line skeleton-w-70 skeleton-second" />
        <span className="skeleton-line skeleton-w-45 skeleton-second" />
      </div>
    </div>
  );
}

function SummaryMetric({
  label,
  value,
  note,
  metricKey,
}: {
  label: string;
  value: string;
  note: string;
  metricKey: string;
}) {
  return (
    <div
      className="site-probe-metric site-probe-analytics-metric"
      data-analytics-metric={metricKey}
    >
      <span>{label}</span>
      <strong>{value}</strong>
      <small title={note}>{note}</small>
    </div>
  );
}

function RunVerdictFilterControl({
  value,
  onChange,
  disabled,
}: {
  value: SiteVerdictFilter;
  onChange: (value: SiteVerdictFilter) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const menuId = useId();
  const current =
    VERDICT_FILTERS.find((item) => item.value === value) ?? VERDICT_FILTERS[0];

  useEffect(() => {
    if (!open) return;
    const index = Math.max(
      0,
      VERDICT_FILTERS.findIndex((item) => item.value === value),
    );
    const target = itemRefs.current[index] ?? itemRefs.current[0];
    window.requestAnimationFrame(() => target?.focus());
  }, [open, value]);

  function closeMenu(restoreFocus: boolean) {
    setOpen(false);
    if (restoreFocus) {
      window.requestAnimationFrame(() => triggerRef.current?.focus());
    }
  }

  function handleMenuKeyDown(
    event: React.KeyboardEvent<HTMLDivElement>,
  ) {
    const items = itemRefs.current.filter(
      (item): item is HTMLButtonElement => Boolean(item),
    );
    if (!items.length) return;
    const activeIndex = items.indexOf(
      document.activeElement as HTMLButtonElement,
    );
    let nextIndex: number | null = null;
    if (event.key === "ArrowDown") {
      nextIndex = activeIndex < 0 ? 0 : (activeIndex + 1) % items.length;
    } else if (event.key === "ArrowUp") {
      nextIndex = activeIndex <= 0 ? items.length - 1 : activeIndex - 1;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = items.length - 1;
    } else if (event.key === "Tab") {
      closeMenu(false);
      return;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    items[nextIndex]?.focus();
  }

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="button ghost filter-trigger site-probe-analytics-filter-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        disabled={disabled}
        onClick={() => setOpen((currentOpen) => !currentOpen)}
        data-analytics-verdict-filter-trigger
      >
        <ListFilter size={14} aria-hidden="true" />
        结论：{current.label}
      </button>
      {open && (
        <AnchoredPopover
          id={menuId}
          anchorRef={triggerRef}
          maxWidth={240}
          role="menu"
          label="结论筛选"
          className="site-probe-analytics-filter-menu"
          tabIndex={-1}
          onDismiss={(reason) => closeMenu(reason === "escape")}
          onKeyDown={handleMenuKeyDown}
        >
          {VERDICT_FILTERS.map((option, index) => (
            <button
              key={option.value}
              ref={(node) => {
                itemRefs.current[index] = node;
              }}
              type="button"
              role="menuitemradio"
              aria-checked={value === option.value}
              className={`site-probe-analytics-menu-item ${
                value === option.value ? "is-active" : ""
              }`}
              onClick={() => {
                onChange(option.value);
                closeMenu(true);
              }}
              data-analytics-verdict-option={option.value}
            >
              <span>{option.label}</span>
              {value === option.value && (
                <Check size={14} aria-hidden="true" />
              )}
            </button>
          ))}
        </AnchoredPopover>
      )}
    </>
  );
}

function AnalyticsPointsTable({
  data,
}: {
  data: ApiSiteProbeAnalyticsResponse;
}) {
  const granularityLabel = analyticsGranularityLabel(
    data.granularity,
    data.bucket_seconds,
  );
  return (
    <div
      className="site-probe-analytics-table-scroll"
      role="region"
      aria-label="可用率与结论构成数据表"
      tabIndex={0}
      data-analytics-points-table
    >
      <table className="records-table site-probe-analytics-points-table">
        <caption className="sr-only">
          历史分析数据表，按时间升序；可用率为正常除以完成样本，完成样本包含站点异常与探测失败
        </caption>
        <thead>
          <tr>
            <th scope="col">开始时间</th>
            <th scope="col">粒度 / 轮次</th>
            <th scope="col">可用率</th>
            <th scope="col">正常</th>
            <th scope="col">疑似停止解析</th>
            <th scope="col">解析异常</th>
            <th scope="col">无法访问</th>
            <th scope="col">HTTP 状态异常</th>
            <th scope="col">探测失败</th>
            <th scope="col">样本量（完成 / 目标）</th>
          </tr>
        </thead>
        <tbody>
          {data.points.map((point, index) => (
            <tr
              key={`${point.start}-${index}`}
              data-analytics-point-row={point.run_id || point.start}
            >
              <td title={analyticsPointRangeText(point, data.granularity)}>
                <div className="site-probe-analytics-time-cell">
                  <span>{formatAnalyticsDateTime(point.start)}</span>
                  <small>
                    至 {formatAnalyticsClock(point.end)}
                  </small>
                </div>
              </td>
              <td>
                {data.granularity === "run" ? (
                  <div className="site-probe-analytics-time-cell">
                    <span>
                      逐轮 · {siteProbeTriggerLabel(point.trigger)}
                    </span>
                    <small>{point.run_id}</small>
                  </div>
                ) : (
                  <div className="site-probe-analytics-time-cell">
                    <span>{granularityLabel}</span>
                    <small>
                      {point.run_count > 0
                        ? `${point.run_count} 轮`
                        : "无拨测轮次"}
                    </small>
                  </div>
                )}
              </td>
              <td>
                <strong>
                  {data.granularity === "bucket" && point.run_count === 0
                    ? "—"
                    : formatAnalyticsPercent(point.availability)}
                </strong>
              </td>
              <td>{point.counts.ok}</td>
              <td>{point.counts.suspected_suspended}</td>
              <td>{point.counts.dns_error}</td>
              <td>{point.counts.web_unreachable}</td>
              <td>{point.counts.http_status_error}</td>
              <td>{point.counts.probe_error}</td>
              <td>
                {point.completed} / {point.total}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RunSitesDetail({
  runId,
  analytics,
  refreshSignal,
  onBack,
  onOpenRun,
  onOutOfRange,
}: {
  runId: string;
  analytics: ApiSiteProbeAnalyticsResponse | undefined;
  refreshSignal: number;
  onBack: () => void;
  onOpenRun: (runId: string) => void;
  onOutOfRange: () => void;
}) {
  const query = useSiteProbeAnalyticsRunSites(runId);
  const data = query.data;
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [verdictFilter, setVerdictFilter] = useState<SiteVerdictFilter>("all");
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(50);
  const refreshRef = useRef(refreshSignal);

  useEffect(() => {
    if (refreshSignal > 0 && refreshSignal !== refreshRef.current) {
      refreshRef.current = refreshSignal;
      void query.refetch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshSignal]);

  useEffect(() => {
    if (!data || !analytics) return;
    const started = Date.parse(data.run.started_at);
    const start = Date.parse(analytics.window_start);
    const end = Date.parse(analytics.window_end);
    const triggerMatches =
      analytics.trigger === "all" || data.run.trigger === analytics.trigger;
    if (
      !Number.isFinite(started) ||
      !Number.isFinite(start) ||
      !Number.isFinite(end) ||
      started < start ||
      started > end ||
      !triggerMatches
    ) {
      onOutOfRange();
    }
  }, [data, analytics, onOutOfRange]);

  const items = data?.items ?? [];
  const filtered = useMemo(() => {
    const keyword = deferredSearch.trim().toLowerCase();
    return items.filter((item) => {
      if (keyword && !item.host.toLowerCase().includes(keyword)) return false;
      if (verdictFilter === "ok") {
        return item.status === "done" && item.verdict === "ok";
      }
      if (verdictFilter === "abnormal") {
        return item.status === "done" && isAbnormalVerdict(item.verdict);
      }
      if (verdictFilter === "http_status_error") {
        return item.status === "done" && item.verdict === "http_status_error";
      }
      if (verdictFilter === "probe_error") {
        return item.status === "done" && item.verdict === "probe_error";
      }
      return true;
    });
  }, [items, deferredSearch, verdictFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / limit));
  const safePage = Math.min(page, totalPages);
  const offset = (safePage - 1) * limit;
  const paged = filtered.slice(offset, offset + limit);
  const pageStart = filtered.length === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(filtered.length, offset + limit);

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  useEffect(() => {
    setPage(1);
  }, [deferredSearch, verdictFilter, limit]);

  const hasActiveFilters = Boolean(search.trim()) || verdictFilter !== "all";
  const filterLabel =
    VERDICT_FILTERS.find((option) => option.value === verdictFilter)?.label ??
    "全部结论";

  const chips: ActiveFilterChipItem[] = [];
  if (search.trim()) {
    chips.push({
      key: "search",
      layer: "search",
      summary: `主机包含“${search.trim()}”`,
      onRemove: () => {
        setSearch("");
        setPage(1);
      },
    });
  }
  if (verdictFilter !== "all") {
    chips.push({
      key: "verdict",
      layer: "status",
      summary: `结论：${filterLabel}`,
      onRemove: () => {
        setVerdictFilter("all");
        setPage(1);
      },
    });
  }

  function clearFilters() {
    setSearch("");
    setVerdictFilter("all");
    setPage(1);
  }

  const runNotFound =
    query.error instanceof ApiError && query.error.status === 404;
  const runData: ApiSiteProbeAnalyticsRunItem | null = data?.run ?? null;
  const runCounts = runData?.counts ?? emptyVerdictCounts();
  const runCompleted = analyticsCompletedSample(runCounts);

  return (
    <section
      className="panel wide site-probe-analytics-runs-card"
      aria-label="轮次站点明细"
      data-analytics-run-detail={runId}
    >
      <div className="site-probe-analytics-detail-head">
        <button
          type="button"
          className="button ghost"
          onClick={onBack}
          data-analytics-back
        >
          <ArrowLeft size={14} aria-hidden="true" />
          返回轮次列表
        </button>
        <div className="site-probe-analytics-detail-title">
          <h2>轮次站点明细</h2>
          <p className="page-sub">
            轮次 <code>{runId}</code>
          </p>
        </div>
        <button
          type="button"
          className="button ghost"
          onClick={() => onOpenRun(runId)}
          data-analytics-open-run-detail
        >
          <Eye size={14} aria-hidden="true" />
          查看完整轮次详情
        </button>
      </div>

      {query.isError && data && (
        <div className="error-inline site-probe-error-inline" role="alert">
          <span>
            刷新站点明细失败，显示上次结果：{apiErrorText(query.error)}
          </span>
          <button
            type="button"
            className="link-button"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? "重试中…" : "重试"}
          </button>
        </div>
      )}

      {query.isPending && !data ? (
        <AnalyticsLoading label="正在读取轮次站点明细…" />
      ) : query.isError && !data ? (
        <div className="empty-state" role="alert">
          <AlertTriangle size={24} aria-hidden="true" />
          <p className="empty-title">
            {runNotFound ? "轮次不可查看" : "轮次站点明细读取失败"}
          </p>
          <p className="empty-copy">
            {runNotFound
              ? apiErrorText(query.error) ||
                "轮次不存在或不符合历史分析口径（仅统计已完成的全量批量轮次）。"
              : apiErrorText(query.error)}
          </p>
          <div className="site-probe-analytics-empty-actions">
            {!runNotFound && (
              <button
                type="button"
                className="button ghost"
                onClick={() => void query.refetch()}
                disabled={query.isFetching}
              >
                <RefreshCw size={14} aria-hidden="true" />
                重试
              </button>
            )}
            <button type="button" className="button ghost" onClick={onBack}>
              <ArrowLeft size={14} aria-hidden="true" />
              返回轮次列表
            </button>
          </div>
        </div>
      ) : data && runData ? (
        <>
          <div className="site-probe-analytics-run-summary">
            <div className="site-probe-analytics-run-facts">
              <div>
                <span>开始时间</span>
                <strong>{formatSiteProbeTime(runData.started_at)}</strong>
              </div>
              <div>
                <span>触发</span>
                <strong>{siteProbeTriggerLabel(runData.trigger)}</strong>
              </div>
              <div>
                <span>判定标准</span>
                <strong>
                  {siteProbeOkStandardLabel(runData.ok_standard)}
                </strong>
              </div>
              <div>
                <span>耗时</span>
                <strong>{formatElapsed(runData.elapsed_ms)}</strong>
              </div>
              <div>
                <span>可用率</span>
                <strong data-analytics-run-availability>
                  {formatAnalyticsPercent(runData.availability)}
                </strong>
              </div>
              <div>
                <span>正常 / 完成样本</span>
                <strong>
                  {runCounts.ok} / {runCompleted}
                </strong>
              </div>
              <div>
                <span>样本量（完成 / 目标）</span>
                <strong>
                  {runData.completed} / {runData.total}
                </strong>
              </div>
            </div>
            <div className="site-probe-run-counts" data-analytics-run-counts>
              <span>
                正常 <strong>{runCounts.ok}</strong>
              </span>
              <span>
                疑似停止解析{" "}
                <strong>{runCounts.suspected_suspended}</strong>
              </span>
              <span>
                解析异常 <strong>{runCounts.dns_error}</strong>
              </span>
              <span>
                无法访问 <strong>{runCounts.web_unreachable}</strong>
              </span>
              <span>
                HTTP 状态异常{" "}
                <strong>{runCounts.http_status_error}</strong>
              </span>
              <span>
                探测失败 <strong>{runCounts.probe_error}</strong>
              </span>
            </div>
          </div>

          <div className="site-probe-toolbar site-probe-analytics-detail-toolbar">
            <label className="field zones-search site-probe-runs-search">
              <span className="field-label">搜索主机</span>
              <span className="zones-search-input">
                <Search size={14} aria-hidden="true" />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="按站点主机名筛选"
                  aria-label="搜索站点主机"
                  autoComplete="off"
                  spellCheck={false}
                />
                {search && (
                  <button
                    type="button"
                    className="icon-button site-probe-search-clear"
                    onClick={() => setSearch("")}
                    aria-label="清空站点搜索"
                  >
                    <X size={13} aria-hidden="true" />
                  </button>
                )}
              </span>
            </label>
            <RunVerdictFilterControl
              value={verdictFilter}
              onChange={setVerdictFilter}
            />
            <span className="zones-toolbar-spacer" />
            <span className="zones-count">
              {query.isFetching || query.isPlaceholderData
                ? "刷新中…"
                : `全部 ${items.length} 个站点`}
            </span>
          </div>

          {chips.length > 0 && (
            <ActiveFilterBar
              className="site-probe-analytics-chips"
              chips={chips}
              summary={`筛选后 ${filtered.length} / 全部 ${items.length}`}
              onClearAll={clearFilters}
              ariaLabel="站点明细生效筛选"
            />
          )}

          {items.length === 0 ? (
            <div className="empty-state">
              <Info size={24} aria-hidden="true" />
              <p className="empty-title">本轮没有站点明细</p>
              <p className="empty-copy">
                该轮次快照未记录站点项，可打开完整轮次详情查看或返回轮次列表。
              </p>
            </div>
          ) : filtered.length === 0 ? (
            <div className="empty-state" data-analytics-site-empty>
              <Search size={24} aria-hidden="true" />
              <p className="empty-title">没有匹配的站点</p>
              <p className="empty-copy">
                当前主机搜索或结论筛选没有命中；可清除筛选后重试。
              </p>
              <button
                type="button"
                className="button ghost"
                onClick={clearFilters}
                data-analytics-clear-filters
              >
                <X size={14} aria-hidden="true" />
                清除筛选
              </button>
            </div>
          ) : (
            <>
              <div
                className="site-probe-analytics-table-scroll"
                role="region"
                aria-label="轮次站点明细列表"
                tabIndex={0}
              >
                <table className="records-table site-probe-analytics-sites-table">
                  <caption className="sr-only">
                    轮次站点明细，按运行项顺序排列，共 {filtered.length} 条
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">站点</th>
                      <th scope="col">结论</th>
                      <th scope="col">判定标准</th>
                      <th scope="col">原因</th>
                      <th scope="col">耗时</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paged.map((item, index) => {
                      const fullReason = reasonText(item);
                      return (
                        <tr
                          key={`${item.site_id ?? "none"}-${item.host}-${offset + index}`}
                          data-analytics-site-row={item.host}
                          data-site-verdict={item.verdict || item.status}
                        >
                          <td>
                            <div className="site-probe-analytics-site-cell">
                              <code>{item.host}</code>
                              {!item.in_sites && (
                                <span
                                  className="site-probe-analytics-removed-tag"
                                  title="该站点已不在当前站点清单，仍保留历史轮次快照"
                                >
                                  已移出清单
                                </span>
                              )}
                            </div>
                          </td>
                          <td>
                            <SiteProbeStatusBadge
                              tone={siteStatusTone(item)}
                              label={siteStatusLabel(item)}
                            />
                          </td>
                          <td>
                            {siteProbeOkStandardLabel(item.ok_standard)}
                          </td>
                          <td>
                            <span
                              className="site-probe-analytics-reason"
                              title={fullReason || "无附加原因"}
                            >
                              {fullReason || "—"}
                            </span>
                          </td>
                          <td>{formatElapsed(item.elapsed_ms)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <TableFooter
                className="records-footer site-probe-analytics-detail-footer"
                sticky={false}
                summary={`第 ${pageStart}–${pageEnd} 条，共 ${filtered.length} 条${
                  filtered.length !== items.length
                    ? `（筛选前 ${items.length} 条）`
                    : ""
                }`}
                pageSize={{
                  value: limit,
                  options: SITE_PAGE_SIZES,
                  onChange: setLimit,
                }}
                pagination={
                  <TablePagination
                    page={safePage}
                    totalPages={totalPages}
                    onPageChange={setPage}
                    label="站点明细分页"
                  />
                }
              />
            </>
          )}
        </>
      ) : null}
    </section>
  );
}

export default function SiteProbeAnalyticsPanel({
  onOpenRun,
  onGoSites,
}: {
  onOpenRun: (runId: string) => void;
  onGoSites: () => void;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const urlState = useMemo(
    () => readSiteProbeAnalyticsSearch(location.search),
    [location.search],
  );
  const { range, trigger, runId } = urlState;
  const [runsPage, setRunsPage] = useState(1);
  const [runsLimit, setRunsLimit] = useState(20);
  const [chartMode, setChartMode] = useState<ChartMode>("trend");
  const [hiddenSeries, setHiddenSeries] = useState<
    Record<string, boolean>
  >({});
  const [chartRetry, setChartRetry] = useState(0);
  const [detailRefreshSignal, setDetailRefreshSignal] = useState(0);

  const updateSearch = useCallback(
    (patch: Partial<SiteProbeAnalyticsUrlState>) => {
      const nextState = { ...urlState, ...patch };
      const nextSearch = buildSiteProbeAnalyticsSearch(location.search, nextState);
      if (nextSearch === location.search) return;
      navigate(
        {
          pathname: location.pathname,
          search: nextSearch,
          hash: location.hash,
        },
        { replace: true, state: location.state },
      );
    },
    [
      location.hash,
      location.pathname,
      location.search,
      location.state,
      navigate,
      urlState,
    ],
  );

  // 非法查询参数回退默认并规范化，保留 tab 等其他参数。
  useEffect(() => {
    const canonical = buildSiteProbeAnalyticsSearch(location.search, urlState);
    if (canonical === location.search) return;
    navigate(
      {
        pathname: location.pathname,
        search: canonical,
        hash: location.hash,
      },
      { replace: true, state: location.state },
    );
  }, [
    location.hash,
    location.pathname,
    location.search,
    location.state,
    navigate,
    urlState,
  ]);

  useEffect(() => {
    setRunsPage(1);
  }, [range, trigger]);

  const analyticsQuery = useSiteProbeAnalytics({ range, trigger });
  const analytics = analyticsQuery.data;
  const runsQuery = useSiteProbeAnalyticsRuns({
    range,
    trigger,
    limit: runsLimit,
    offset: (runsPage - 1) * runsLimit,
  });
  const runsData = runsQuery.data;
  const runs = runsData?.items ?? [];
  const runsTotal = runsData?.total ?? 0;
  const runsTotalPages = Math.max(1, Math.ceil(runsTotal / runsLimit));

  useEffect(() => {
    if (runsPage > runsTotalPages) setRunsPage(runsTotalPages);
  }, [runsPage, runsTotalPages]);

  const refreshing =
    analyticsQuery.isFetching ||
    runsQuery.isFetching ||
    Boolean(analyticsQuery.isPlaceholderData || runsQuery.isPlaceholderData);
  const summary = analytics?.summary;

  function changeRange(nextRange: ApiSiteProbeAnalyticsRange) {
    if (nextRange === range) return;
    setRunsPage(1);
    updateSearch({ range: nextRange, runId: "" });
  }

  function changeTrigger(nextTrigger: ApiSiteProbeAnalyticsTrigger) {
    if (nextTrigger === trigger) return;
    setRunsPage(1);
    updateSearch({ trigger: nextTrigger, runId: "" });
  }

  function refreshAll() {
    void analyticsQuery.refetch();
    void runsQuery.refetch();
    if (runId) setDetailRefreshSignal((value) => value + 1);
  }

  function selectRun(nextRunId: string) {
    if (!nextRunId) return;
    updateSearch({ runId: nextRunId });
  }

  function backToList() {
    updateSearch({ runId: "" });
  }

  function toggleSeries(key: ApiSiteProbeVerdict) {
    setHiddenSeries((current) => ({
      ...current,
      [key]: !current[key],
    }));
  }

  const allSeriesHidden = SITE_PROBE_VERDICTS.every(
    (key) => Boolean(hiddenSeries[key]),
  );
  const analyticsLoading = analyticsQuery.isPending && !analytics;
  const analyticsErrorNoData = analyticsQuery.isError && !analytics;
  const granularityLabel = analytics
    ? analyticsGranularityLabel(analytics.granularity, analytics.bucket_seconds)
    : "—";
  const completedSample = summary
    ? analyticsCompletedSample(summary.counts)
    : 0;
  const runsPageStart = runsTotal === 0 ? 0 : (runsPage - 1) * runsLimit + 1;
  const runsPageEnd = Math.min(runsTotal, runsPage * runsLimit);

  const emptyActions = (
    <div className="site-probe-analytics-empty-actions">
      {range !== "30d" && (
        <button
          type="button"
          className="button ghost"
          onClick={() => changeRange("30d")}
          data-analytics-switch-30d
        >
          查看 30 天
        </button>
      )}
      <button
        type="button"
        className="button primary"
        onClick={onGoSites}
        data-analytics-go-sites
      >
        前往站点清单
      </button>
    </div>
  );

  return (
    <div className="site-probe-analytics-panel" data-site-probe-analytics>
      <section
        className="panel wide site-probe-analytics-overview"
        aria-label="历史分析筛选与摘要"
      >
        <div className="site-probe-analytics-controls">
          <div className="site-probe-analytics-heading">
            <h2>历史分析</h2>
            <p className="page-sub">
              仅统计已完成的全量批量轮次（定时或手动“全部启用”）；可用率 =
              正常 ÷ 完成样本（含站点异常与探测失败）。
            </p>
          </div>
          <div className="site-probe-analytics-control-row">
            <div className="field site-probe-analytics-range">
              <span className="field-label">时间范围</span>
              <div
                className="site-probe-segmented"
                role="group"
                aria-label="时间范围"
              >
                {SITE_PROBE_ANALYTICS_RANGES.map((item) => (
                  <button
                    key={item}
                    type="button"
                    className={`site-probe-segment ${
                      range === item ? "is-active" : ""
                    }`}
                    aria-pressed={range === item}
                    onClick={() => changeRange(item)}
                    data-analytics-range={item}
                  >
                    {SITE_PROBE_ANALYTICS_RANGE_LABELS[item]}
                  </button>
                ))}
              </div>
            </div>
            <label className="field site-probe-analytics-trigger">
              <span className="field-label">触发来源</span>
              <select
                value={trigger}
                onChange={(event) =>
                  changeTrigger(
                    event.target.value as ApiSiteProbeAnalyticsTrigger,
                  )
                }
                aria-label="触发筛选"
                data-analytics-trigger
              >
                {SITE_PROBE_ANALYTICS_TRIGGERS.map((item) => (
                  <option key={item} value={item}>
                    {SITE_PROBE_ANALYTICS_TRIGGER_LABELS[item]}
                  </option>
                ))}
              </select>
            </label>
            <span className="site-probe-analytics-refresh-state">
              {refreshing && (
                <span className="resource-refreshing" role="status">
                  <Loader2 size={13} className="spin" aria-hidden="true" />
                  刷新中…
                </span>
              )}
              {analytics && (
                <span data-analytics-generated-at>
                  数据截至 {formatSiteProbeTime(analytics.generated_at)}
                </span>
              )}
            </span>
            <button
              type="button"
              className="button ghost site-probe-analytics-refresh"
              onClick={refreshAll}
              disabled={refreshing}
              aria-label="刷新历史分析"
              data-analytics-refresh
            >
              <RefreshCw
                size={14}
                className={refreshing ? "spin" : undefined}
                aria-hidden="true"
              />
              刷新
            </button>
          </div>
        </div>

        <div className="site-probe-metrics site-probe-analytics-metrics">
          <SummaryMetric
            metricKey="availability"
            label="区间可用率"
            value={
              analyticsLoading
                ? "…"
                : summary
                  ? formatAnalyticsPercent(summary.availability)
                  : "—"
            }
            note={
              analyticsLoading
                ? "读取中…"
                : summary
                  ? completedSample > 0
                    ? `正常 ${summary.counts.ok} / 完成样本 ${completedSample}`
                    : "暂无完成样本"
                  : "读取失败"
            }
          />
          <SummaryMetric
            metricKey="valid-runs"
            label="有效轮次"
            value={
              analyticsLoading
                ? "…"
                : summary
                  ? `${summary.valid_run_count} / ${summary.run_count}`
                  : "—"
            }
            note={
              analyticsLoading
                ? "读取中…"
                : "有效轮次 / 全部轮次；无完成样本轮次不计入"
            }
          />
          <SummaryMetric
            metricKey="latest"
            label="最新轮次可用率"
            value={
              analyticsLoading
                ? "…"
                : summary
                  ? formatAnalyticsPercent(summary.latest_availability)
                  : "—"
            }
            note={
              analyticsLoading
                ? "读取中…"
                : summary?.latest_run_at
                  ? formatSiteProbeTime(summary.latest_run_at)
                  : "暂无轮次"
            }
          />
        </div>
      </section>

      <section
        className="panel wide site-probe-analytics-chart-card"
        aria-label="总体站点可用率"
      >
        <div className="site-probe-analytics-card-head">
          <div>
            <h2>总体站点可用率</h2>
            <p className="page-sub">
              可用率 = 正常 ÷ 完成样本（含站点异常与探测失败）；仅统计已完成的全量批量轮次。
            </p>
          </div>
          <div
            className="site-probe-analytics-view-switch"
            role="group"
            aria-label="图表视图与数据表"
          >
            <button
              type="button"
              className={`site-probe-segment ${
                chartMode === "trend" ? "is-active" : ""
              }`}
              aria-pressed={chartMode === "trend"}
              onClick={() => setChartMode("trend")}
              data-analytics-view="trend"
            >
              <ChartLine size={14} aria-hidden="true" />
              可用率趋势
            </button>
            <button
              type="button"
              className={`site-probe-segment ${
                chartMode === "composition" ? "is-active" : ""
              }`}
              aria-pressed={chartMode === "composition"}
              onClick={() => setChartMode("composition")}
              data-analytics-view="composition"
            >
              <BarChart3 size={14} aria-hidden="true" />
              结论构成
            </button>
            <button
              type="button"
              className={`site-probe-segment ${
                chartMode === "table" ? "is-active" : ""
              }`}
              aria-pressed={chartMode === "table"}
              onClick={() => setChartMode("table")}
              data-analytics-view="table"
            >
              <Table2 size={14} aria-hidden="true" />
              数据表
            </button>
          </div>
        </div>

        {analytics && (
          <div className="site-probe-analytics-chart-meta">
            <span data-analytics-granularity={analytics.granularity}>
              粒度：{granularityLabel}
            </span>
            <span>
              触发：{SITE_PROBE_ANALYTICS_TRIGGER_LABELS[analytics.trigger]}
            </span>
            <span>窗口：{analyticsWindowText(analytics)}</span>
            <span>单位：% / 站点数</span>
            <span>保留：最近 {analytics.retention_days} 天</span>
          </div>
        )}

        {analyticsQuery.isError && analytics && (
          <div className="error-inline site-probe-error-inline" role="alert">
            <span>
              刷新历史分析失败，显示上次结果：{apiErrorText(analyticsQuery.error)}
            </span>
            <button
              type="button"
              className="link-button"
              onClick={() => void analyticsQuery.refetch()}
              disabled={analyticsQuery.isFetching}
            >
              {analyticsQuery.isFetching ? "重试中…" : "重试"}
            </button>
          </div>
        )}

        {analyticsLoading ? (
          <AnalyticsLoading label="正在读取历史分析…" />
        ) : analyticsErrorNoData ? (
          <div className="empty-state" role="alert">
            <AlertTriangle size={24} aria-hidden="true" />
            <p className="empty-title">历史分析读取失败</p>
            <p className="empty-copy">{apiErrorText(analyticsQuery.error)}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => void analyticsQuery.refetch()}
              disabled={analyticsQuery.isFetching}
            >
              <RefreshCw size={14} aria-hidden="true" />
              重试
            </button>
          </div>
        ) : analytics && summary ? (
          <>
            {summary.run_count === 0 ? (
              <div className="empty-state" data-analytics-empty>
                <Activity size={26} aria-hidden="true" />
                <p className="empty-title">当前范围没有符合口径的轮次</p>
                <p className="empty-copy">
                  仅纳入已完成的全量批量轮次；取消、中断、重试、所选站点与单站轮次可在“拨测记录”查看。可切换到 30 天，或前往站点清单开启定时拨测。
                </p>
                {emptyActions}
              </div>
            ) : (
              <>
                {summary.valid_run_count === 0 && (
                  <div
                    className="site-probe-analytics-notice"
                    role="status"
                    data-analytics-no-samples
                  >
                    <AlertTriangle size={15} aria-hidden="true" />
                    <span>
                      所选范围内 {summary.run_count}{" "}
                      轮均无完成样本（五类计数合计为 0），可用率显示
                      —，不绘制趋势；下方仍可查看每轮计数。
                    </span>
                  </div>
                )}
                {chartMode === "table" ? (
                  <AnalyticsPointsTable data={analytics} />
                ) : summary.valid_run_count === 0 ? null : (
                  <>
                    <div
                      className="site-probe-analytics-legend"
                      aria-label="图例与系列显隐"
                    >
                      {chartMode === "trend" ? (
                        <span className="site-probe-analytics-legend-item is-static">
                          <i
                            className="site-probe-analytics-swatch is-line"
                            aria-hidden="true"
                          />
                          站点可用率
                        </span>
                      ) : (
                        SITE_PROBE_VERDICTS.map((key) => {
                          const hidden = Boolean(hiddenSeries[key]);
                          const label =
                            SITE_PROBE_VERDICT_LABELS[key] ?? key;
                          return (
                            <button
                              key={key}
                              type="button"
                              className={`site-probe-analytics-legend-item ${
                                hidden ? "is-hidden" : ""
                              }`}
                              aria-pressed={!hidden}
                              title={
                                hidden
                                  ? `显示${label}系列`
                                  : `隐藏${label}系列`
                              }
                              onClick={() => toggleSeries(key)}
                              data-analytics-legend={key}
                            >
                              <i
                                className={`site-probe-analytics-swatch verdict-${key}`}
                                aria-hidden="true"
                              />
                              {label}
                            </button>
                          );
                        })
                      )}
                    </div>
                    {chartMode === "composition" && allSeriesHidden && (
                      <p
                        className="site-probe-analytics-legend-note"
                        role="status"
                      >
                        已隐藏全部结论系列，点击上方图例按钮恢复显示。
                      </p>
                    )}
                    <AnalyticsChartBoundary
                      resetKey={`${chartRetry}-${chartMode}-${analytics.range}-${analytics.trigger}`}
                    >
                      <Suspense
                        fallback={<AnalyticsLoading label="正在加载图表…" />}
                      >
                        <SiteProbeAnalyticsChart
                          data={analytics}
                          view={chartMode}
                          hiddenSeries={hiddenSeries}
                          selectedRunId={runId}
                          onSelectRun={selectRun}
                        />
                      </Suspense>
                    </AnalyticsChartBoundary>
                  </>
                )}
                <p
                  className="site-probe-analytics-chart-summary"
                  data-analytics-chart-summary
                >
                  文字摘要：{chartSummarySentence(analytics)}
                </p>
                <div className="site-probe-analytics-chart-foot">
                  <span>
                    {analytics.granularity === "run"
                      ? "逐轮模式：点击折线上的轮次点可查看该轮站点明细。"
                      : "聚合模式：按时间桶汇总站点观测，桶内可用率为 Σ正常 / Σ完成样本（包含站点异常与探测失败），仅展示悬停信息。"}
                  </span>
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => setChartRetry((value) => value + 1)}
                    data-analytics-chart-remount
                  >
                    重载图表
                  </button>
                </div>
              </>
            )}
          </>
        ) : null}
      </section>

      {runId ? (
        <RunSitesDetail
          key={runId}
          runId={runId}
          analytics={analytics}
          refreshSignal={detailRefreshSignal}
          onBack={backToList}
          onOpenRun={onOpenRun}
          onOutOfRange={backToList}
        />
      ) : (
        <section
          className="panel wide site-probe-analytics-runs-card"
          aria-label="每次拨测"
        >
          <div className="site-probe-tab-head">
            <div>
              <h2>每次拨测</h2>
              <p className="page-sub">
                按开始时间倒序，最新在前；仅含已完成的全量批量轮次（定时或手动“全部启用”）。
              </p>
            </div>
            <span className="zones-count" data-analytics-runs-count>
              {runsQuery.isPending && !runsData
                ? "读取中…"
                : `共 ${runsTotal} 轮`}
            </span>
          </div>

          {runsQuery.isError && runsData && (
            <div className="error-inline site-probe-error-inline" role="alert">
              <span>
                刷新轮次列表失败，显示上次结果：{apiErrorText(runsQuery.error)}
              </span>
              <button
                type="button"
                className="link-button"
                onClick={() => void runsQuery.refetch()}
                disabled={runsQuery.isFetching}
              >
                {runsQuery.isFetching ? "重试中…" : "重试"}
              </button>
            </div>
          )}

          {runsQuery.isPending && !runsData ? (
            <AnalyticsLoading label="正在读取分析轮次…" />
          ) : runsQuery.isError && !runsData ? (
            <div className="empty-state" role="alert">
              <AlertTriangle size={24} aria-hidden="true" />
              <p className="empty-title">轮次列表读取失败</p>
              <p className="empty-copy">{apiErrorText(runsQuery.error)}</p>
              <button
                type="button"
                className="button ghost"
                onClick={() => void runsQuery.refetch()}
                disabled={runsQuery.isFetching}
              >
                <RefreshCw size={14} aria-hidden="true" />
                重试
              </button>
            </div>
          ) : runs.length === 0 ? (
            <div className="empty-state" data-analytics-runs-empty>
              <History size={26} aria-hidden="true" />
              <p className="empty-title">当前范围没有符合条件的轮次</p>
              <p className="empty-copy">
                仅统计已完成的全量批量轮次；取消、中断、重试、所选站点与单站轮次请在“拨测记录”查看。可切换到 30 天，或前往站点清单开启定时拨测。
              </p>
              {emptyActions}
            </div>
          ) : (
            <>
              <div
                className="site-probe-analytics-table-scroll"
                role="region"
                aria-label="分析轮次列表"
                tabIndex={0}
              >
                <table className="records-table site-probe-analytics-runs-table">
                  <caption className="sr-only">
                    分析轮次列表，按开始时间倒序排列
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">开始时间</th>
                      <th scope="col">触发</th>
                      <th scope="col">状态</th>
                      <th scope="col">可用率</th>
                      <th scope="col">正常</th>
                      <th scope="col">站点异常</th>
                      <th scope="col">探测失败</th>
                      <th scope="col">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.map((run) => {
                      const completed = analyticsCompletedSample(run.counts);
                      const abnormalTitle = `疑似停止解析 ${run.counts.suspected_suspended} · 解析异常 ${run.counts.dns_error} · 无法访问 ${run.counts.web_unreachable} · HTTP 状态异常 ${run.counts.http_status_error}`;
                      return (
                        <tr
                          key={run.run_id}
                          className="site-probe-analytics-run-row"
                          onClick={() => selectRun(run.run_id)}
                          data-analytics-run-row={run.run_id}
                        >
                          <td>
                            <div className="site-probe-analytics-time-cell">
                              <span>{formatSiteProbeTime(run.started_at)}</span>
                              <small>耗时 {formatElapsed(run.elapsed_ms)}</small>
                            </div>
                          </td>
                          <td>
                            <div className="site-probe-analytics-time-cell">
                              <span>
                                {siteProbeTriggerLabel(run.trigger)}
                              </span>
                              <small>
                                {siteProbeOkStandardLabel(run.ok_standard)}
                              </small>
                            </div>
                          </td>
                          <td>
                            <span className="status-pill done">已完成</span>
                          </td>
                          <td
                            title={`正常 ${run.counts.ok} / 完成样本 ${completed}`}
                          >
                            <strong>
                              {formatAnalyticsPercent(run.availability)}
                            </strong>
                          </td>
                          <td>{run.counts.ok}</td>
                          <td title={abnormalTitle}>{run.site_abnormal}</td>
                          <td>{run.counts.probe_error}</td>
                          <td>
                            <button
                              type="button"
                              className="table-action"
                              onClick={(event) => {
                                event.stopPropagation();
                                selectRun(run.run_id);
                              }}
                              data-analytics-run-open={run.run_id}
                            >
                              <Eye size={13} aria-hidden="true" />
                              查看站点
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <TableFooter
                className="records-footer site-probe-analytics-runs-footer"
                sticky={false}
                summary={`第 ${runsPageStart}–${runsPageEnd} 条，共 ${runsTotal} 条轮次`}
                pageSize={{
                  value: runsLimit,
                  options: RUN_PAGE_SIZES,
                  onChange: setRunsLimit,
                }}
                pagination={
                  <TablePagination
                    page={runsPage}
                    totalPages={runsTotalPages}
                    onPageChange={setRunsPage}
                    label="分析轮次分页"
                  />
                }
              />
            </>
          )}
        </section>
      )}
    </div>
  );
}
