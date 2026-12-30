import {
  ArrowRight,
  Eye,
  History,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  X,
} from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { useSiteProbeRuns } from "../../api/hooks";
import type { ApiSiteProbeRun, ApiSiteProbeRunSummary } from "../../types";
import { apiErrorText } from "../../shared/errors";
import { formatElapsed } from "../../shared/format";
import {
  formatSiteProbeTime,
  siteProbeDohLabel,
  siteProbeEgressLabel,
  siteProbeEgressOverrideLabel,
  siteProbeModeLabel,
  siteProbeOkStandardLabel,
  siteProbeRunStatusLabel,
  siteProbeScopeLabel,
  siteProbeTriggerLabel,
} from "../../shared/siteProbes";
import {
  EMPTY_SITE_PROBE_RUN_CONDITION_STATE,
  SITE_PROBE_RUN_CONDITION_SPEC,
  siteProbeRunStatusOfConditions,
} from "../../shared/siteProbeRunFilterSpec";
import { ActiveFilterBar, type ActiveFilterChipItem } from "../table/ActiveFilterBar";
import { DataTableHead, type DataTableColumn } from "../table/DataTableHead";
import { FilterConditionChips } from "../table/FilterConditionChips";
import { FilterConditionsPanel } from "../table/FilterConditionsPanel";
import { FilterConditionsTrigger } from "../table/FilterConditionsTrigger";
import { normalizeFilterConditionState } from "../table/filter-condition-model";
import { ReasonTooltipButton } from "../table/ReasonTooltipButton";
import { ResizableColgroup } from "../table/TableParts";
import { TableDisplayControl } from "../table/TableDisplayControl";
import { TableFooter } from "../table/TableFooter";
import { TablePagination } from "../table/TablePagination";
import { headerSafeMinWidth, tableMinWidth } from "../table/table-geometry";
import { useTablePreferences } from "../table/table-preferences";
import { useColumnAutoFit } from "../table/useColumnAutoFit";
import { useColumnOrderDrag } from "../table/useColumnOrderDrag";
import { useColumnWidthPreview } from "../table/useColumnWidthPreview";
import { useFilterConditions } from "../table/useFilterConditions";

const RUN_PAGE_SIZES = [10, 20, 50, 100] as const;
const RUN_ACTION_W = 196;
const RUN_FILLER_MIN = 30;
const RUN_COLS_STORAGE_KEY = "cf-site-probe-runs-cols";

type RunColumnId =
  | "started_at"
  | "finished_at"
  | "trigger"
  | "retry_of"
  | "status"
  | "scope"
  | "total"
  | "ok"
  | "suspected_suspended"
  | "dns_error"
  | "web_unreachable"
  | "http_status_error"
  | "probe_error"
  | "egress_mode"
  | "egress_override"
  | "probe_mode"
  | "ok_standard"
  | "concurrency"
  | "doh_provider"
  | "elapsed_ms"
  | "retryable_count";
type RunSortKey = RunColumnId;
type RunOptionalColumn = Exclude<RunColumnId, "started_at" | "status">;

function runColumn(
  key: RunColumnId,
  label: string,
  width: number,
  minBase: number,
  max: number,
  options: {
    required?: boolean;
    sortable?: boolean;
    align?: "left" | "right" | "center";
  } = {},
): DataTableColumn<RunColumnId> {
  const sortable = options.sortable ?? true;
  const min = Math.max(minBase, headerSafeMinWidth(label, sortable));
  return {
    key,
    label,
    width: Math.min(max, Math.max(width, min)),
    min,
    max,
    required: options.required,
    sortable,
    align: options.align,
  };
}

const RUN_COLUMNS: Array<DataTableColumn<RunColumnId>> = [
  runColumn("started_at", "开始时间", 132, 116, 260, {
    required: true,
    sortable: true,
  }),
  runColumn("finished_at", "结束时间", 132, 116, 260),
  runColumn("trigger", "触发", 88, 76, 180),
  runColumn("retry_of", "重试来源", 168, 116, 320),
  runColumn("status", "状态", 120, 112, 220, { required: true }),
  runColumn("scope", "范围", 152, 112, 320),
  runColumn("total", "目标数", 88, 80, 160, { align: "right" }),
  runColumn("ok", "正常", 88, 68, 180, { align: "right" }),
  runColumn("suspected_suspended", "疑似停止解析", 124, 116, 220, {
    align: "right",
  }),
  runColumn("dns_error", "解析异常", 100, 92, 200, { align: "right" }),
  runColumn("web_unreachable", "无法访问", 100, 92, 200, { align: "right" }),
  runColumn("http_status_error", "HTTP 状态异常", 136, 126, 240, {
    align: "right",
  }),
  runColumn("probe_error", "探测失败", 100, 92, 200, { align: "right" }),
  runColumn("egress_mode", "出口", 112, 84, 260),
  runColumn("egress_override", "出口覆盖", 140, 96, 280),
  runColumn("probe_mode", "探测方式", 176, 120, 340),
  runColumn("ok_standard", "判定标准", 172, 120, 340),
  runColumn("concurrency", "并发", 80, 68, 160, { align: "right" }),
  runColumn("doh_provider", "DoH", 116, 84, 220),
  runColumn("elapsed_ms", "耗时", 100, 92, 220, {
    sortable: true,
    align: "right",
  }),
  runColumn("retryable_count", "可重试", 108, 96, 220, {
    sortable: true,
    align: "right",
  }),
];

const RUN_OPTIONAL_COLUMNS: ReadonlyArray<RunOptionalColumn> = RUN_COLUMNS.filter(
  (column) => !column.required,
).map((column) => column.key as RunOptionalColumn);

const RUN_SORT_KEYS: ReadonlyArray<RunSortKey> = RUN_COLUMNS.map(
  (column) => column.key,
);

function runStatusTone(status: string): string {
  if (status === "done") return "done";
  if (status === "interrupted") return "warning";
  if (status === "failed") return "danger";
  return "muted";
}

function isRunSortKey(key: string): key is RunSortKey {
  return RUN_SORT_KEYS.includes(key as RunSortKey);
}

function RunsLoadingSkeleton({
  columns,
  widths,
}: {
  columns: readonly DataTableColumn<RunColumnId>[];
  widths: Record<RunColumnId, number>;
}) {
  return (
    <div className="zones-loading site-probe-loading" aria-busy="true">
      <div className="table-wrap zones-table-wrap" aria-hidden="true">
        <table className="records-table zones-table site-probe-table site-probe-runs-table zones-skeleton-table">
          <ResizableColgroup
            columns={columns}
            widths={widths}
            trailingWidth={RUN_ACTION_W}
          />
          <DataTableHead columns={columns} interactive={false} />
          <tbody>
            {Array.from({ length: 5 }).map((_, index) => (
              <tr className="zone-skeleton-row" key={index}>
                {columns.map((column) => (
                  <td key={column.key}>
                    <span
                      className={`skeleton-line ${
                        column.key === "started_at"
                          ? "skeleton-w-55"
                          : column.key === "status"
                            ? "skeleton-w-70"
                            : "skeleton-w-45"
                      }`}
                    />
                  </td>
                ))}
                <td className="filler-cell" aria-hidden="true" />
                <td className="sticky-action">
                  <span className="zone-skeleton-actions">
                    <span className="skeleton-line skeleton-pill" />
                    <span className="skeleton-line skeleton-pill" />
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SiteProbeRunsPanel({
  activeRun,
  refreshingSignal,
  onShowActive,
  onOpenRun,
  onRetry,
}: {
  activeRun: ApiSiteProbeRun | null;
  refreshingSignal: number;
  onShowActive: () => void;
  onOpenRun: (run: ApiSiteProbeRunSummary) => void;
  onRetry: (run: ApiSiteProbeRunSummary) => Promise<void>;
}) {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [conditions, setConditions] = useState(
    EMPTY_SITE_PROBE_RUN_CONDITION_STATE,
  );
  const [limit, setLimit] = useState(20);
  const [page, setPage] = useState(1);
  const [sortKey, setSortKey] = useState<RunSortKey>("started_at");
  const [sortDesc, setSortDesc] = useState(true);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const offset = (page - 1) * limit;

  const normalizedConditions = useMemo(
    () => normalizeFilterConditionState(conditions, SITE_PROBE_RUN_CONDITION_SPEC),
    [conditions],
  );
  const conditionCount = normalizedConditions.conditions.length;
  const status = siteProbeRunStatusOfConditions(normalizedConditions);
  const conditionFilter = useFilterConditions({
    spec: SITE_PROBE_RUN_CONDITION_SPEC,
    applied: conditions,
    onChange: (next) => {
      setConditions(next);
      setPage(1);
    },
  });

  const query = useSiteProbeRuns({
    status,
    q: deferredSearch,
    limit,
    offset,
    sort: sortKey,
    order: sortDesc ? "desc" : "asc",
  });
  const totalQuery = useSiteProbeRuns({ limit: 1 });
  const data = query.data;
  const total = data?.total ?? 0;
  const allTotal = totalQuery.data?.total ?? total;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  useEffect(() => {
    setPage(1);
  }, [status, deferredSearch, limit, sortKey, sortDesc]);

  useEffect(() => {
    if (refreshingSignal > 0) void query.refetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshingSignal]);

  const prefs = useTablePreferences({
    storageKey: RUN_COLS_STORAGE_KEY,
    columns: RUN_COLUMNS,
    optionalColumns: RUN_OPTIONAL_COLUMNS,
  });
  const columns = prefs.visibleColumns;
  const drag = useColumnOrderDrag<RunColumnId>({
    getLabel: (key) =>
      RUN_COLUMNS.find((column) => column.key === key)?.label ?? key,
    onMove: (key, targetKey, edge) =>
      prefs.moveColumnTo(key, targetKey, edge),
  });
  const fixedWidth = RUN_FILLER_MIN + RUN_ACTION_W;
  const { tableRef, preview: previewWidth } = useColumnWidthPreview({
    columns,
    widths: prefs.prefs.widths,
    fixedWidth,
  });
  const fit = useColumnAutoFit({
    tableRef,
    columns: RUN_COLUMNS,
    setWidth: prefs.setWidth,
  });
  const fitUnavailableReason =
    query.isPending && !data ? "正在读取拨测记录，加载完成后可用" : null;
  const tableWidth = tableMinWidth(columns, prefs.prefs.widths, fixedWidth);

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(total, offset + limit);
  const items = useMemo(() => data?.items ?? [], [data?.items]);

  const hasActiveFilters = search.trim() !== "" || conditionCount > 0;
  const activeFilterChips: ActiveFilterChipItem[] = search.trim()
    ? [
        {
          key: "search",
          layer: "search",
          summary: `搜索 ${search.trim()}`,
          display: `搜索：${search.trim()}`,
          onRemove: () => setSearch(""),
        },
      ]
    : [];
  const showActiveFilterBar = hasActiveFilters && (allTotal > 0 || total > 0);
  const sortIsDefault = sortKey === "started_at" && sortDesc;

  function clearAllFilters() {
    setSearch("");
    conditionFilter.clearAll();
  }

  function changeSort(key: RunSortKey) {
    if (sortKey !== key) {
      setSortKey(key);
      setSortDesc(false);
    } else {
      setSortDesc((value) => !value);
    }
  }

  function resetSort() {
    setSortKey("started_at");
    setSortDesc(true);
  }

  async function refreshAll() {
    await Promise.all([query.refetch(), totalQuery.refetch()]);
  }

  async function retryRun(run: ApiSiteProbeRunSummary) {
    if (retryingId) return;
    setRetryingId(run.run_id);
    try {
      await onRetry(run);
    } finally {
      setRetryingId(null);
    }
  }

  function retryDisabledReason(run: ApiSiteProbeRunSummary): string | null {
    if (retryingId) {
      return retryingId === run.run_id
        ? "正在创建重试轮次…"
        : "正在创建另一条重试轮次，请稍候";
    }
    if (activeRun) return "已有拨测轮次进行中，暂不能重试";
    return null;
  }

  function renderRunCell(
    run: ApiSiteProbeRunSummary,
    column: DataTableColumn<RunColumnId>,
  ) {
    switch (column.key) {
      case "started_at":
        return formatSiteProbeTime(run.started_at);
      case "finished_at":
        return run.finished_at ? formatSiteProbeTime(run.finished_at) : "—";
      case "trigger":
        return siteProbeTriggerLabel(run.trigger);
      case "retry_of":
        return run.retry_of || "—";
      case "status":
        return (
          <span
            className={`status-pill ${runStatusTone(run.status)}`}
            data-run-status={run.status}
            title={siteProbeRunStatusLabel(run.status)}
          >
            {siteProbeRunStatusLabel(run.status)}
          </span>
        );
      case "scope":
        return siteProbeScopeLabel(run.scope);
      case "total":
        return String(run.total);
      case "ok":
        return String(run.counts.ok);
      case "suspected_suspended":
        return String(run.counts.suspected_suspended);
      case "dns_error":
        return String(run.counts.dns_error);
      case "web_unreachable":
        return String(run.counts.web_unreachable);
      case "http_status_error":
        return String(run.counts.http_status_error);
      case "retryable_count":
        return run.retryable_count > 0 ? (
          <span
            className="status-pill warning"
            title={`可重试 ${run.retryable_count} 条`}
          >
            可重试 {run.retryable_count}
          </span>
        ) : (
          <span className="zone-muted">—</span>
        );
      case "probe_error":
        return String(run.counts.probe_error);
      case "egress_mode":
        return siteProbeEgressLabel(run.egress_mode);
      case "egress_override":
        return siteProbeEgressOverrideLabel(run.egress_override);
      case "probe_mode":
        return siteProbeModeLabel(run.probe_mode);
      case "ok_standard":
        return siteProbeOkStandardLabel(run.ok_standard);
      case "concurrency":
        return String(run.concurrency ?? 4);
      case "doh_provider":
        return siteProbeDohLabel(run.doh_provider);
      case "elapsed_ms":
        return formatElapsed(run.elapsed_ms);
      default:
        return null;
    }
  }

  function cellTitle(
    run: ApiSiteProbeRunSummary,
    column: DataTableColumn<RunColumnId>,
  ): string | undefined {
    switch (column.key) {
      case "started_at":
        return run.started_at || undefined;
      case "finished_at":
        return run.finished_at || "尚未结束";
      case "trigger":
        return siteProbeTriggerLabel(run.trigger);
      case "retry_of":
        return run.retry_of || undefined;
      case "scope":
        return siteProbeScopeLabel(run.scope);
      case "total":
        return `目标数：${run.total}`;
      case "ok":
        return `正常：${run.counts.ok}`;
      case "suspected_suspended":
        return `疑似停止解析：${run.counts.suspected_suspended}`;
      case "dns_error":
        return `解析异常：${run.counts.dns_error}`;
      case "web_unreachable":
        return `无法访问：${run.counts.web_unreachable}`;
      case "http_status_error":
        return `HTTP 状态异常：${run.counts.http_status_error}`;
      case "probe_error":
        return `探测失败：${run.counts.probe_error}`;
      case "egress_mode":
        return siteProbeEgressLabel(run.egress_mode);
      case "egress_override":
        return siteProbeEgressOverrideLabel(run.egress_override);
      case "probe_mode":
        return siteProbeModeLabel(run.probe_mode);
      case "ok_standard":
        return siteProbeOkStandardLabel(run.ok_standard);
      case "concurrency":
        return `每轮并发：${run.concurrency ?? 4}`;
      case "doh_provider":
        return siteProbeDohLabel(run.doh_provider);
      case "elapsed_ms":
        return `耗时：${formatElapsed(run.elapsed_ms)}`;
      case "retryable_count":
        return run.retryable_count > 0
          ? `可重试 ${run.retryable_count} 条`
          : undefined;
      default:
        return undefined;
    }
  }

  return (
    <section
      className="panel wide zones-panel records-panel site-probe-runs-panel"
      aria-label="拨测记录"
    >
      <div className="site-probe-tab-head">
        <div>
          <h2>拨测记录</h2>
          <p className="page-sub">
            保留最近 30 天的手动、定时、一次性与重试轮次快照；终态轮次不可修改，可重试项可再次发起拨测。
          </p>
        </div>
        <button
          type="button"
          className="button ghost"
          onClick={() => void refreshAll()}
          disabled={query.isFetching}
          aria-label="刷新拨测记录"
        >
          <RefreshCw
            size={14}
            className={query.isFetching ? "spin" : undefined}
            aria-hidden="true"
          />
          刷新
        </button>
      </div>
      {activeRun && (
        <div className="site-probe-runs-active-note" role="status">
          <Loader2 size={15} className="spin" aria-hidden="true" />
          <span>
            已有拨测轮次进行中（{siteProbeScopeLabel(activeRun.scope)}，
            {activeRun.processed}/{activeRun.total}）；完成后将自动写入记录。
          </span>
          <button type="button" className="button ghost" onClick={onShowActive}>
            <ArrowRight size={14} aria-hidden="true" />
            查看进度
          </button>
        </div>
      )}
      {query.isError && data && (
        <div className="error-inline site-probe-error-inline" role="alert">
          <span>
            刷新拨测记录失败，显示上次结果：{apiErrorText(query.error)}
          </span>
          <button
            type="button"
            className="button ghost"
            onClick={() => void refreshAll()}
            disabled={query.isFetching}
          >
            {query.isFetching ? "重试中…" : "重试"}
          </button>
        </div>
      )}
      <div className="zones-toolbar site-probe-runs-toolbar">
        <label className="field zones-search site-probe-runs-search">
          <span className="field-label">搜索记录</span>
          <span className="zones-search-input">
            <Search size={14} aria-hidden="true" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="轮次编号或主机名"
              aria-label="搜索拨测记录"
              autoComplete="off"
              spellCheck={false}
            />
            {search && (
              <button
                type="button"
                className="icon-button site-probe-search-clear"
                onClick={() => setSearch("")}
                aria-label="清空记录搜索"
              >
                <X size={13} aria-hidden="true" />
              </button>
            )}
          </span>
        </label>
        {!sortIsDefault && (
          <button
            type="button"
            className="button ghost sort-reset"
            onClick={() => resetSort()}
            aria-label="重置排序"
          >
            <RotateCcw size={14} aria-hidden="true" />
            重置排序
          </button>
        )}
        <span className="zones-toolbar-spacer" />
        <span className="zones-count">
          {query.isPending && !data
            ? "读取中…"
            : hasActiveFilters
              ? `筛选后 ${total} / 全部 ${allTotal} 条`
              : `共 ${total} 条记录`}
        </span>
        <span className="sr-only" role="status" aria-live="polite">
          {drag.liveMessage}
        </span>
        <div className="site-probe-toolbar-actions">
          <FilterConditionsTrigger
            buttonRef={conditionFilter.triggerRef}
            open={conditionFilter.open}
            count={conditionCount}
            onClick={conditionFilter.toggle}
          />
          <TableDisplayControl
            prefs={prefs}
            columns={RUN_COLUMNS}
            optionalColumns={RUN_OPTIONAL_COLUMNS}
            fit={fit}
            fitUnavailableReason={fitUnavailableReason}
          />
        </div>
      </div>
      {showActiveFilterBar && (
        <ActiveFilterBar
          chips={activeFilterChips}
          summary={`筛选后 ${total} / 全部 ${allTotal} 条记录`}
          onClearAll={clearAllFilters}
        >
          {conditionCount > 0 && (
            <FilterConditionChips
              state={normalizedConditions}
              spec={SITE_PROBE_RUN_CONDITION_SPEC}
              onEdit={(index) => conditionFilter.openPanel(index)}
              onRemove={conditionFilter.removeAt}
              onClearAll={conditionFilter.clearAll}
              showClearAll={false}
            />
          )}
        </ActiveFilterBar>
      )}
      {conditionFilter.open && (
        <FilterConditionsPanel
          anchorRef={conditionFilter.triggerRef}
          spec={SITE_PROBE_RUN_CONDITION_SPEC}
          draft={conditionFilter.draft}
          appliedCount={conditionCount}
          focusConditionId={conditionFilter.focusConditionId}
          onChange={conditionFilter.setDraft}
          onApply={conditionFilter.apply}
          onClearAll={conditionFilter.clearAll}
          onClose={conditionFilter.closePanel}
        />
      )}
      {query.isPending && !data ? (
        <RunsLoadingSkeleton columns={columns} widths={prefs.prefs.widths} />
      ) : query.isError && !data ? (
        <div className="empty-state">
          <p className="empty-title">拨测记录加载失败</p>
          <p className="empty-copy">{apiErrorText(query.error)}</p>
          <button
            type="button"
            className="button ghost"
            onClick={() => void refreshAll()}
            disabled={query.isFetching}
          >
            <RefreshCw size={14} aria-hidden="true" />
            重试
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="empty-state">
          <History size={26} aria-hidden="true" />
          <p className="empty-title">
            {hasActiveFilters ? "没有匹配的拨测记录" : "还没有拨测记录"}
          </p>
          <p className="empty-copy">
            {hasActiveFilters
              ? "调整搜索关键字或状态条件后重试。"
              : "完成一次手动、定时、一次性或重试轮次后会在这里保留快照（最近 30 天）。"}
          </p>
          {hasActiveFilters && (
            <button
              type="button"
              className="button ghost"
              onClick={clearAllFilters}
            >
              <X size={14} aria-hidden="true" />
              清除全部筛选
            </button>
          )}
        </div>
      ) : (
        <>
          <div
            className="table-wrap zones-table-wrap"
            role="region"
            aria-label="拨测记录列表"
            tabIndex={0}
          >
            <table
              ref={tableRef}
              className="records-table zones-table site-probe-table site-probe-runs-table"
              style={{ minWidth: tableWidth }}
            >
              <caption className="sr-only">
                拨测记录列表，默认按开始时间倒序；表头可排序、调整列宽与列顺序，当前页按筛选与排序结果分页。
              </caption>
              <ResizableColgroup
                columns={columns}
                widths={prefs.prefs.widths}
                trailingWidth={RUN_ACTION_W}
              />
              <DataTableHead
                columns={columns}
                sortKey={sortKey}
                sortDesc={sortDesc}
                onSort={(key) => {
                  if (isRunSortKey(key)) changeSort(key);
                }}
                prefs={prefs}
                onPreviewWidth={previewWidth}
                onAutoFitColumn={fit.fitColumn}
                drag={drag}
              />
              <tbody>
                {items.map((run) => (
                  <tr key={run.run_id} data-run-row={run.run_id}>
                    {columns.map((column) => (
                      <td
                        key={column.key}
                        className={
                          column.align ? `align-${column.align}` : undefined
                        }
                        title={cellTitle(run, column)}
                      >
                        {renderRunCell(run, column)}
                      </td>
                    ))}
                    <td className="filler-cell" aria-hidden="true" />
                    <td className="sticky-action">
                      <div className="zone-actions site-probe-actions">
                        <button
                          type="button"
                          className="table-action"
                          onClick={() => onOpenRun(run)}
                          data-run-open={run.run_id}
                          title="查看轮次详情"
                        >
                          <Eye size={13} aria-hidden="true" />
                          详情
                        </button>
                        {run.retryable_count > 0 && (
                          <ReasonTooltipButton
                            type="button"
                            className="table-action"
                            onClick={() => void retryRun(run)}
                            disabled={
                              Boolean(retryingId) || Boolean(activeRun)
                            }
                            disabledReason={retryDisabledReason(run)}
                            title="仅重试探测失败与未完成项"
                            data-run-list-retry={run.run_id}
                          >
                            <RotateCcw size={13} aria-hidden="true" />
                            重试
                          </ReasonTooltipButton>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <TableFooter
            className="records-footer site-probe-runs-footer"
            summary={
              hasActiveFilters
                ? `第 ${pageStart}–${pageEnd} 条，共 ${total} 条记录（筛选前 ${allTotal} 条）`
                : `第 ${pageStart}–${pageEnd} 条，共 ${total} 条记录`
            }
            pageSize={{
              value: limit,
              options: RUN_PAGE_SIZES,
              onChange: setLimit,
            }}
            pagination={
              <TablePagination
                page={page}
                totalPages={totalPages}
                onPageChange={setPage}
                label="拨测记录分页"
              />
            }
          />
        </>
      )}
    </section>
  );
}
