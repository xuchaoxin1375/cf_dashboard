import {
  AlertTriangle,
  ArrowRightLeft,
  ChartLine,
  CheckCircle2,
  ChevronRight,
  Clock,
  Columns3,
  Download,
  Eye,
  ExternalLink,
  Filter,
  History,
  ListChecks,
  Loader2,
  MoreHorizontal,
  Pause,
  Play,
  Plus,
  Radar,
  RefreshCw,
  RotateCcw,
  Search,
  Settings2,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  type CSSProperties,
  Fragment,
  type FocusEvent as ReactFocusEvent,
  type KeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  Suspense,
  lazy,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type {
  ApiSiteProbeResult,
  ApiSiteProbeRun,
  ApiSiteProbeRunItem,
  ApiSiteProbeRunStatus,
  ApiSiteProbeRunSummary,
  ApiSiteProbeSite,
  ApiSiteProbeVerdict,
} from "../types";
import { ApiError } from "../api/client";
import {
  SITE_PROBE_RUNS_KEY,
  SITE_PROBES_KEY,
  isSiteProbeRunActive,
  isSiteProbeRunTerminal,
  useAddSiteProbe,
  useBulkAddSiteProbes,
  useBulkDeleteSiteProbes,
  useBulkSiteProbeStatus,
  useCancelSiteProbeRun,
  useDeleteSiteProbe,
  useRetrySiteProbeRun,
  useSiteProbeRun,
  useSiteProbes,
  useSiteProbeRuns,
  useStartSiteProbeRun,
  useUpdateSiteProbe,
  useUpdateSiteProbeSettings,
} from "../api/hooks";
import {
  SiteAddDialog,
  SiteRemoveDialog,
  SiteSettingsDialog,
} from "../components/SiteProbeDialogs";
import {
  SiteProbeSiteDetailDialog,
  type SiteDetailSavePayload,
} from "../components/site-probes/SiteProbeSiteDetailDialog";
import { SiteProbeRunDetailDialog } from "../components/site-probes/SiteProbeRunDetailDialog";
import { SiteProbeRunsPanel } from "../components/site-probes/SiteProbeRunsPanel";
import { SiteProbeEgressPanel } from "../components/site-probes/SiteProbeEgressPanel";
import { SiteProbeStatusBadge } from "../components/site-probes/SiteProbeStatusBadge";
import { SiteProbeRunLiveMetrics } from "../components/site-probes/SiteProbeRunLiveMetrics";
import {
  SiteProbeScheduleCard,
  type SiteProbeScheduleToggleError,
} from "../components/site-probes/SiteProbeScheduleCard";

const SiteProbeAnalyticsPanel = lazy(
  () => import("../components/site-probes/SiteProbeAnalyticsPanel"),
);
import { DataTableHead, type DataTableColumn } from "../components/table/DataTableHead";
import { ResizableColgroup } from "../components/table/TableParts";
import { TableDisplayControl } from "../components/table/TableDisplayControl";
import { TableFooter } from "../components/table/TableFooter";
import { TablePagination } from "../components/table/TablePagination";
import { TABLE_PAGE_SIZES } from "../components/table/pagination";
import {
  ActiveFilterBar,
  type ActiveFilterChipItem,
} from "../components/table/ActiveFilterBar";
import { BottomSheetDialog } from "../components/table/BottomSheetDialog";
import { CardListOptions } from "../components/table/CardListOptions";
import { FilterConditionChips } from "../components/table/FilterConditionChips";
import { FilterConditionsPanel } from "../components/table/FilterConditionsPanel";
import { FilterConditionsTrigger } from "../components/table/FilterConditionsTrigger";
import { ReasonTooltipButton } from "../components/table/ReasonTooltipButton";
import {
  RowActionMenu,
  focusRowActionEdge,
  type RowActionCloseReason,
  type RowActionItem,
  type RowActionOpenFocus,
} from "../components/table/RowActionMenu";
import { SelectionScopeControl } from "../components/table/SelectionScopeControl";
import {
  SideSummaryDrawer,
  type SideDrawerField,
  type SideSummaryCloseReason,
} from "../components/table/SideSummaryDrawer";
import {
  ToolbarMoreSheet,
  type ToolbarMoreSheetItem,
} from "../components/table/ToolbarMoreSheet";
import {
  buildSelectionScopeActions,
  formatSelectionBreakdown,
  invert as invertSelection,
  replace as replaceSelection,
  summarize as summarizeSelection,
  toggle as toggleSelection,
} from "../components/table/selection";
import { normalizeFilterConditionState } from "../components/table/filter-condition-model";
import { useCardDisplayMode } from "../components/table/useCardDisplayMode";
import { useFilterConditions } from "../components/table/useFilterConditions";
import { useToolbarTier } from "../components/table/useToolbarTier";
import type { ListViewMode } from "../components/table/view-mode";
import { ViewModeToggle } from "../components/table/ViewModeToggle";
import { useViewMode } from "../components/table/useViewMode";
import {
  headerSafeMinWidth,
  tableMinWidth,
} from "../components/table/table-geometry";
import { useTablePreferences } from "../components/table/table-preferences";
import { useColumnAutoFit } from "../components/table/useColumnAutoFit";
import { useColumnWidthPreview } from "../components/table/useColumnWidthPreview";
import { useColumnOrderDrag } from "../components/table/useColumnOrderDrag";
import { useStickyFooterHeight } from "../components/table/useStickyFooterHeight";
import { downloadCsv } from "../shared/csv";
import { apiErrorText } from "../shared/errors";
import { formatElapsed, timestamp } from "../shared/format";
import {
  applyLiveResultsToSites,
  collectLiveDoneResults,
  deriveSiteProbeOverviewCounts,
  isSiteProbeStorageFailedRun,
  summarizeSiteProbeRuns,
} from "../shared/siteProbeLive";
import {
  DEFAULT_SITE_PROBE_PATH,
  SITE_PROBE_VERDICT_RANK,
  formatSiteProbeRelativeTime,
  formatSiteProbeTime,
  siteProbeDnsDetail,
  siteProbeDnsSummary,
  siteProbeDohLabel,
  siteProbeEffectiveEgress,
  siteProbeEffectiveOkStandard,
  siteProbeEffectivePath,
  siteProbeEffectiveProbeMode,
  siteProbeEgressLabel,
  siteProbeEgressOverrideFieldLabel,
  siteProbeHomeTone,
  siteProbeHttpDetail,
  siteProbeHttpSummary,
  siteProbeModeLabel,
  siteProbeModeOverrideLabel,
  siteProbeOkStandardLabel,
  siteProbeOkStandardOverrideLabel,
  siteProbePathError,
  siteProbeResultReason,
  siteProbeRunStatusLabel,
  siteProbeScopeLabel,
  siteProbeSourceLabel,
  siteProbeTimingBreakdown,
  siteProbeTotalElapsedLabel,
  siteProbeTotalElapsedMs,
  siteProbeTriggerLabel,
  siteProbeVerdictLabel,
  siteProbeVerdictTone,
} from "../shared/siteProbes";
import {
  EMPTY_SITE_PROBE_CONDITION_STATE,
  SITE_PROBE_CONDITION_SPEC,
  matchesSiteProbeConditions,
  siteProbeVerdictOfConditions,
  withSiteProbeVerdictCondition,
  type SiteProbeConditionState,
  type SiteProbeVerdictFilterValue,
} from "../shared/siteProbeFilterSpec";
import {
  SITE_PROBE_TABS,
  buildSiteProbeTabSearch,
  readSiteProbeTabFromSearch,
  readStoredSiteProbeTab,
  writeStoredSiteProbeTab,
  type SiteProbeTab as ProbeTab,
} from "../shared/siteProbeTabs";

const CHECK_W = 44;
const ACTION_W = 76;
const FILLER_MIN = 30;
const PROBE_COLS_STORAGE_KEY = "cf-site-probes-cols";
const PROBE_VIEW_MODE_KEY = "cf-site-probes-view-mode";
const PROBE_CARD_DISPLAY_MODE_KEY = "cf-site-probes-card-display-mode";
const PROBE_SEARCH_SHEET_ID = "site-probe-search-sheet";
const PROBE_QUICK_MENU_ID = "site-probe-row-quick-menu";
const PROBE_QUICK_OPEN_DELAY = 150;
const PROBE_QUICK_CLOSE_GRACE = 180;
const PROBE_QUICK_CONTEXT_EXCLUDE =
  "input, textarea, select, option, a[href], button, label, [contenteditable='true'], [role='button'], [role='menuitem']";
/** 站点清单工具栏按实际标签与搜索框实测校准的容器宽度分档阈值。 */
const PROBE_TOOLBAR_THRESHOLDS = { medium: 620, wide: 840 } as const;
const LIVE_OVERVIEW_HINT =
  "上方 KPI 为“站点最近结论”：按最近一次已完成结果统计，本轮已完成项立即计入；等待、正在拨测或本轮未完成的站点沿用上次结论（从未拨测则计入“未拨测”）。本轮等待拨测、正在拨测与已完成结果见本轮实时进度。";

type QuickMenuVariant = "bubble" | "context";
type QuickMenuSource =
  | "hover"
  | "focus"
  | "button"
  | "context-pointer"
  | "context-keyboard";
type QuickMenuTriggerKind = "host" | "button" | "item";

interface QuickMenuState {
  openId: number;
  siteId: number;
  site: ApiSiteProbeSite;
  variant: QuickMenuVariant;
  source: QuickMenuSource;
  triggerKind: QuickMenuTriggerKind;
  triggerEl: HTMLElement;
  anchorEl: HTMLElement | null;
  returnEl: HTMLElement | null;
  point: { x: number; y: number } | null;
  focusMode: RowActionOpenFocus;
}

type SortKey = "host" | "verdict" | "last_checked" | "failures";
type ProbeColumnId =
  | "host"
  | "verdict"
  | "reason"
  | "dns"
  | "robots"
  | "home"
  | "elapsed"
  | "egress"
  | "mode"
  | "standard"
  | "failures"
  | "last_checked"
  | "enabled"
  | "source"
  | "note";
type ProbeOptionalColumn = Exclude<ProbeColumnId, "host">;

function probeColumn(
  key: ProbeColumnId,
  label: string,
  width: number,
  minBase: number,
  max: number,
  options: { required?: boolean; sortable?: boolean } = {},
): DataTableColumn<ProbeColumnId> {
  return {
    key,
    label,
    width,
    min: Math.max(minBase, headerSafeMinWidth(label, options.sortable)),
    max,
    required: options.required,
    sortable: options.sortable,
  };
}

const PROBE_COLUMNS: Array<DataTableColumn<ProbeColumnId>> = [
  probeColumn("host", "站点", 180, 140, 400, { required: true, sortable: true }),
  probeColumn("verdict", "拨测状态", 128, 120, 220, { sortable: true }),
  probeColumn("reason", "原因", 160, 120, 360),
  probeColumn("last_checked", "最近拨测", 112, 112, 220, { sortable: true }),
  probeColumn("elapsed", "耗时", 82, 82, 180),
  probeColumn("dns", "DNS 解析", 132, 120, 320),
  probeColumn("robots", "探测路径", 112, 108, 280),
  probeColumn("home", "首页（可选）", 112, 100, 280),
  probeColumn("egress", "生效出口", 104, 92, 260),
  probeColumn("mode", "探测方式", 136, 120, 320),
  probeColumn("standard", "判定标准", 156, 120, 280),
  probeColumn("failures", "连续异常", 112, 112, 220, { sortable: true }),
  probeColumn("enabled", "自动拨测", 88, 88, 160),
  probeColumn("source", "来源", 100, 90, 260),
  probeColumn("note", "备注", 128, 100, 320),
];

const OPTIONAL_PROBE_COLUMNS: ReadonlyArray<ProbeOptionalColumn> = [
  "verdict",
  "reason",
  "last_checked",
  "elapsed",
  "dns",
  "robots",
  "home",
  "egress",
  "mode",
  "standard",
  "failures",
  "enabled",
  "source",
  "note",
];

/** 旧列偏好（结论与原因 / 异常 / 最近 合并列）升级后，新列插入到对应语义列之后。 */
const PROBE_COLUMN_INSERT_AFTER = {
  reason: "verdict",
  last_checked: "reason",
  mode: "egress",
  standard: "mode",
  enabled: "failures",
  source: "enabled",
  note: "source",
} as const;

const SORT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "默认顺序" },
  { value: "host", label: "站点 A → Z" },
  { value: "-host", label: "站点 Z → A" },
  { value: "verdict", label: "状态优先异常" },
  { value: "-verdict", label: "状态优先正常" },
  { value: "last_checked", label: "最近拨测最早" },
  { value: "-last_checked", label: "最近拨测最新" },
  { value: "failures", label: "连续异常少 → 多" },
  { value: "-failures", label: "连续异常多 → 少" },
];

type SiteRowStatusKey =
  | "pending"
  | "running"
  | "cancelled"
  | "untested"
  | ApiSiteProbeVerdict;

type SiteRowStatus = {
  key: SiteRowStatusKey;
  label: string;
  tone: string;
  title: string;
  result: ApiSiteProbeResult | null;
};

/**
 * 站点行实时状态：活动轮次运行项优先（等待/正在/完成项即时结论），
 * 否则回退到最近一次持久化结果；运行结束后自然回到最近结论。
 */
function previousVerdictHint(latest: ApiSiteProbeResult | null): string {
  if (!latest?.verdict) return "尚无历史结论（仍计入“未拨测”）";
  return `上次结论：${siteProbeVerdictLabel(latest.verdict)}（仍计入“站点最近结论”）`;
}

function resolveSiteRowStatus(
  liveItem: ApiSiteProbeRunItem | undefined,
  latest: ApiSiteProbeResult | null,
): SiteRowStatus {
  if (liveItem) {
    const previousHint = previousVerdictHint(latest);
    if (liveItem.status === "pending") {
      return {
        key: "pending",
        label: "等待拨测中",
        tone: "pending",
        title: `本轮已排队，等待调度拨测；${previousHint}`,
        result: null,
      };
    }
    if (liveItem.status === "running") {
      return {
        key: "running",
        label: "正在拨测",
        tone: "running",
        title: `正在拨测，结果尚未返回；${previousHint}`,
        result: null,
      };
    }
    if (liveItem.status === "cancelled") {
      return {
        key: "cancelled",
        label: "未完成",
        tone: "cancelled",
        title: `${
          liveItem.incomplete_reason || "本轮未完成"
        }；${previousHint}`,
        result: null,
      };
    }
    const doneResult = liveItem.result;
    const verdict = doneResult?.verdict || liveItem.verdict || "";
    if (verdict) {
      return {
        key: verdict as ApiSiteProbeVerdict,
        label: siteProbeVerdictLabel(verdict),
        tone: siteProbeVerdictTone(verdict),
        title: siteProbeResultReason(doneResult),
        result: doneResult,
      };
    }
  }
  return {
    key: (latest?.verdict ?? "untested") as SiteRowStatusKey,
    label: siteProbeVerdictLabel(latest?.verdict),
    tone: siteProbeVerdictTone(latest?.verdict),
    title: siteProbeResultReason(latest),
    result: latest,
  };
}

const EMPTY_SITES: ApiSiteProbeSite[] = [];
const EMPTY_RUNS: ApiSiteProbeRun[] = [];

function isInteractiveProbeTarget(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    Boolean(
      target.closest(
        "a, button, input, label, select, textarea, [role='button'], .checkbox-hit",
      ),
    )
  );
}

function hasTextSelection(): boolean {
  const selection = window.getSelection();
  return Boolean(selection && selection.toString().trim().length > 0);
}

function compareProbeSites(
  a: ApiSiteProbeSite,
  b: ApiSiteProbeSite,
  key: SortKey,
): number {
  const hostCompare = a.host.toLowerCase().localeCompare(b.host.toLowerCase());
  if (key === "host") return hostCompare;
  if (key === "verdict") {
    const rankA = SITE_PROBE_VERDICT_RANK[a.latest_result?.verdict ?? ""] ?? 9;
    const rankB = SITE_PROBE_VERDICT_RANK[b.latest_result?.verdict ?? ""] ?? 9;
    return rankA !== rankB ? rankA - rankB : hostCompare;
  }
  if (key === "last_checked") {
    const valueA = a.latest_result?.checked_at ?? "";
    const valueB = b.latest_result?.checked_at ?? "";
    return valueA !== valueB
      ? valueA.localeCompare(valueB)
      : hostCompare;
  }
  if (a.consecutive_failures !== b.consecutive_failures) {
    return a.consecutive_failures - b.consecutive_failures;
  }
  return hostCompare;
}

function ProbeLoadingSkeleton({ viewMode }: { viewMode: "table" | "card" }) {
  if (viewMode === "card") {
    return (
      <div className="zones-loading" aria-busy="true">
        <div
          className="zones-card-grid zones-card-grid-skeleton site-probe-cards"
          aria-hidden="true"
        >
          {Array.from({ length: 3 }).map((_, index) => (
            <div
              className="zone-card zones-card-skeleton zone-card-skeleton"
              key={index}
            >
              <div className="zone-skeleton-card-head">
                <span className="skeleton-line skeleton-w-55" />
                <span className="skeleton-line skeleton-pill" />
              </div>
              <span className="skeleton-line skeleton-w-45" />
              <span className="skeleton-line skeleton-w-70" />
            </div>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="zones-loading site-probe-loading" aria-busy="true">
      <div className="table-wrap zones-table-wrap" aria-hidden="true">
        <table className="records-table zones-table zones-skeleton-table">
          <DataTableHead
            columns={PROBE_COLUMNS}
            interactive={false}
            selection={{
              allSelected: false,
              disabled: true,
              label: "全选当前页站点",
            }}
          />
          <tbody>
            {Array.from({ length: 5 }).map((_, index) => (
              <tr className="zone-skeleton-row" key={index}>
                <td className="check-cell">
                  <span className="skeleton-line skeleton-dot" />
                </td>
                {PROBE_COLUMNS.map((column) => (
                  <td key={column.key}>
                    <span
                      className={`skeleton-line ${
                        column.key === "host"
                          ? "skeleton-w-60"
                          : column.key === "verdict"
                            ? "skeleton-w-70"
                            : "skeleton-w-45"
                      }`}
                    />
                  </td>
                ))}
                <td className="filler-cell" aria-hidden="true" />
                <td className="sticky-action zone-action-cell">
                  <span className="skeleton-line skeleton-dot" />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function siteProbeRunLane(run: ApiSiteProbeRun): "batch" | "single" {
  return run.lane === "single" ? "single" : "batch";
}

/**
 * 单站轮次是否已有可观察的站点行：lane=single、仅 1 项且站点仍在清单中。
 * 有行可观察时隐藏运行面板与开始通知，反馈集中在行内状态与短暂错误提示。
 */
function isObservableSingleRun(
  run: ApiSiteProbeRun,
  sites: ApiSiteProbeSite[],
): boolean {
  if (siteProbeRunLane(run) !== "single" || run.total !== 1) return false;
  const siteItem = run.items.find((item) => item.site_id !== null);
  if (!siteItem || siteItem.site_id === null) return false;
  return sites.some((site) => site.id === siteItem.site_id);
}

function SingleRunTracker({
  runId,
  onError,
  onTerminal,
}: {
  runId: string;
  onError: (runId: string, message: string) => void;
  onTerminal: (run: ApiSiteProbeRun) => void;
}) {
  const query = useSiteProbeRun(runId);
  const settledRef = useRef(false);
  const errorMarkerRef = useRef("");

  useEffect(() => {
    const data = query.data;
    if (!data || settledRef.current) return;
    if (!isSiteProbeRunTerminal(data.status)) return;
    settledRef.current = true;
    onTerminal(data);
  }, [query.data, onTerminal]);

  useEffect(() => {
    const error = query.error;
    if (!error || (error instanceof ApiError && error.status === 404)) return;
    const message = apiErrorText(error);
    if (errorMarkerRef.current === message) return;
    errorMarkerRef.current = message;
    onError(runId, message);
  }, [query.error, runId, onError]);

  return null;
}

function RunProgressPanel({
  run,
  runError,
  retrying,
  canceling,
  onCancel,
  onRetryQuery,
  onDismiss,
  onViewRecord,
  onRetryRun,
}: {
  run: ApiSiteProbeRun;
  runError: string;
  retrying: boolean;
  canceling: boolean;
  onCancel: () => void;
  onRetryQuery: () => void;
  onDismiss: () => void;
  onViewRecord: () => void;
  onRetryRun: () => void;
}) {
  const active = isSiteProbeRunActive(run.status);
  const percent =
    run.total > 0 ? Math.min(100, Math.round((run.processed / run.total) * 100)) : 0;
  const statusClass: ApiSiteProbeRunStatus = run.status;
  const liveSummary = summarizeSiteProbeRuns([run]);
  return (
    <section
      className={`site-probe-run-panel is-${statusClass} ${
        active ? "is-active" : ""
      }`}
      data-site-probe-run
      data-run-status={run.status}
      aria-live="polite"
      aria-label="当前拨测进度"
    >
      <div className="site-probe-run-head">
        <div className="site-probe-run-title-row">
          {active || run.status === "cancelling" ? (
            <Loader2 size={15} className="spin" aria-hidden="true" />
          ) : run.status === "failed" || run.status === "interrupted" ? (
            <AlertTriangle size={15} aria-hidden="true" />
          ) : (
            <CheckCircle2 size={15} aria-hidden="true" />
          )}
          <strong>{siteProbeRunStatusLabel(run.status)}</strong>
          <span className="site-probe-run-tag">
            {siteProbeTriggerLabel(run.trigger)} ·{" "}
            {siteProbeScopeLabel(run.scope)}
          </span>
          {run.retry_of && (
            <span className="site-probe-run-tag">重试自 {run.retry_of}</span>
          )}
          <span className="site-probe-run-meta">
            <Clock size={12} aria-hidden="true" /> 已用时{" "}
            {formatElapsed(run.elapsed_ms)}
          </span>
        </div>
        <div className="site-probe-run-actions">
          {active && run.can_cancel && (
            <button
              type="button"
              className="button ghost danger-text"
              onClick={onCancel}
              disabled={canceling}
              aria-busy={canceling || undefined}
            >
              {canceling ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <X size={14} aria-hidden="true" />
              )}
              {canceling ? "取消中…" : "取消本轮"}
            </button>
          )}
          {!active && (
            <>
              {run.retryable_count > 0 && (
                <button
                  type="button"
                  className="button primary"
                  onClick={onRetryRun}
                  disabled={retrying}
                  data-site-probe-run-retry
                >
                  <RotateCcw size={14} aria-hidden="true" />
                  重试失败/未完成（{run.retryable_count}）
                </button>
              )}
              <button
                type="button"
                className="button"
                onClick={onViewRecord}
                data-site-probe-run-view
              >
                <History size={14} aria-hidden="true" />
                查看记录
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={onDismiss}
              >
                关闭
              </button>
            </>
          )}
        </div>
      </div>
      <div className="site-probe-progress-row">
        <div
          className={`progress-track site-probe-progress is-${statusClass}`}
          role="progressbar"
          aria-label="拨测进度"
          aria-valuemin={0}
          aria-valuemax={run.total}
          aria-valuenow={run.processed}
        >
          <span style={{ width: `${percent}%` }} />
        </div>
        <span className="site-probe-progress-count">
          已完成 {run.processed}/{run.total}
        </span>
      </div>
      <SiteProbeRunLiveMetrics
        summary={liveSummary}
        label="本轮实时"
        variant="batch"
      />
      {(run.current_hosts.length > 0 || run.status === "cancelled") && (
        <div className="site-probe-run-meta-line">
          {run.current_hosts.length > 0 && (
            <span className="site-probe-current-hosts">
              当前处理：
              <code title={run.current_hosts.join("、")}>
                {run.current_hosts.slice(0, 4).join("、")}
                {run.current_hosts.length > 4
                  ? ` 等 ${run.current_hosts.length} 个`
                  : ""}
              </code>
            </span>
          )}
          {run.status === "cancelled" && (
            <span className="site-probe-run-note">
              已完成结果已保留；未完成项不写入站点最新结果。
            </span>
          )}
        </div>
      )}
      {run.error && (
        <div className="inline-warning site-probe-run-error" role="alert">
          <AlertTriangle size={15} aria-hidden="true" />
          <span>{run.error}</span>
        </div>
      )}
      {runError && (
        <div className="inline-warning site-probe-run-error" role="alert">
          <AlertTriangle size={15} aria-hidden="true" />
          <span>
            读取轮次进度失败：{runError}
            <button
              type="button"
              className="button ghost"
              onClick={onRetryQuery}
              disabled={retrying}
            >
              {retrying ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={14} aria-hidden="true" />
              )}
              {retrying ? "重试中…" : "重试"}
            </button>
          </span>
        </div>
      )}
    </section>
  );
}

export default function SiteProbesPage({
  onNotify,
}: {
  onNotify: (message: string) => void;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const overviewQuery = useSiteProbes();
  const overview = overviewQuery.data;
  const sites = overview?.items ?? EMPTY_SITES;
  const settings = overview?.settings;
  const scheduleEnabled = settings?.schedule_enabled ?? false;
  const scheduleNextRunAt = settings?.next_run_at ?? "";
  const overviewLoaded = overview !== undefined;
  const runsCountQuery = useSiteProbeRuns({ limit: 1 });

  const addSite = useAddSiteProbe();
  const bulkAdd = useBulkAddSiteProbes();
  const updateSite = useUpdateSiteProbe();
  const bulkStatus = useBulkSiteProbeStatus();
  const bulkDelete = useBulkDeleteSiteProbes();
  const deleteSite = useDeleteSiteProbe();
  const startRun = useStartSiteProbeRun();
  const cancelRun = useCancelSiteProbeRun();
  const retryRunMutation = useRetrySiteProbeRun();
  const updateSettings = useUpdateSiteProbeSettings();

  // 页签状态：URL 查询参数优先（刷新/深链），无参数时回退到上次记住的页签。
  const [storedTab, setStoredTab] = useState<ProbeTab | null>(() =>
    readStoredSiteProbeTab(),
  );
  const urlTab = readSiteProbeTabFromSearch(location.search);
  const activeTab: ProbeTab = urlTab ?? storedTab ?? "sites";
  const activeTabRef = useRef<ProbeTab>(activeTab);
  activeTabRef.current = activeTab;

  const selectTab = useCallback(
    (tab: ProbeTab) => {
      activeTabRef.current = tab;
      setStoredTab(tab);
      writeStoredSiteProbeTab(tab);
      const nextSearch = buildSiteProbeTabSearch(location.search, tab);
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
    ],
  );

  useEffect(() => {
    const search = location.search;
    const fromUrl = readSiteProbeTabFromSearch(search);
    if (fromUrl) {
      activeTabRef.current = fromUrl;
      writeStoredSiteProbeTab(fromUrl);
      setStoredTab((current) => (current === fromUrl ? current : fromUrl));
    }
    const target = fromUrl ?? activeTabRef.current;
    const canonical = buildSiteProbeTabSearch(search, target);
    if (canonical === search) return;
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
  ]);

  function handleTabKeyDown(
    event: KeyboardEvent<HTMLButtonElement>,
    current: ProbeTab,
  ) {
    const index = SITE_PROBE_TABS.indexOf(current);
    if (index < 0) return;
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % SITE_PROBE_TABS.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + SITE_PROBE_TABS.length) % SITE_PROBE_TABS.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = SITE_PROBE_TABS.length - 1;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    const nextTab = SITE_PROBE_TABS[nextIndex];
    if (!nextTab) return;
    selectTab(nextTab);
    window.requestAnimationFrame(() => {
      document.getElementById(`site-probe-tab-${nextTab}`)?.focus();
    });
  }

  const [search, setSearch] = useState("");
  const [onlyIssues, setOnlyIssues] = useState(false);
  const [conditions, setConditions] = useState<SiteProbeConditionState>(
    EMPTY_SITE_PROBE_CONDITION_STATE,
  );
  const [sortKey, setSortKey] = useState<SortKey | null>(null);
  const [sortDesc, setSortDesc] = useState(false);
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState<number>(50);
  const [setFooterRef, stickyFooterHeight] = useStickyFooterHeight();
  const pageStyle = {
    "--sticky-footer-height": `${stickyFooterHeight}px`,
  } as CSSProperties;
  const { viewMode, setViewMode, isNarrow } = useViewMode(PROBE_VIEW_MODE_KEY);
  const { cardDisplayMode, setCardDisplayMode } = useCardDisplayMode(
    PROBE_CARD_DISPLAY_MODE_KEY,
  );
  const toolbarRef = useRef<HTMLDivElement>(null);
  const toolbarTier = useToolbarTier(toolbarRef, PROBE_TOOLBAR_THRESHOLDS);
  const effectiveToolbarTier = isNarrow ? "compact" : toolbarTier;
  const showInlineToolbarActions = effectiveToolbarTier !== "compact";
  const showInlineViewSwitch = effectiveToolbarTier === "wide";
  const cardView = viewMode === "card";
  const [moreOpen, setMoreOpen] = useState(false);
  const moreTriggerRef = useRef<HTMLButtonElement>(null);
  const [searchPanelOpen, setSearchPanelOpen] = useState(false);
  const searchTriggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [displayOpen, setDisplayOpen] = useState(false);
  const [inlineSelectionOpen, setInlineSelectionOpen] = useState(false);
  const [moreSelectionOpen, setMoreSelectionOpen] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [scheduleBusy, setScheduleBusy] = useState(false);
  const [scheduleError, setScheduleError] =
    useState<SiteProbeScheduleToggleError | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [detailSiteId, setDetailSiteId] = useState<number | null>(null);
  const [summarySiteId, setSummarySiteId] = useState<number | null>(null);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [summarySnapshot, setSummarySnapshot] =
    useState<ApiSiteProbeSite | null>(null);
  const summaryReturnRef = useRef<HTMLElement | null>(null);
  const summaryRestoreFocusRef = useRef(true);
  const summaryHandoffRef = useRef<
    | { kind: "detail"; siteId: number; host: string }
    | { kind: "remove"; siteId: number; host: string }
    | null
  >(null);
  const [quickMenu, setQuickMenu] = useState<QuickMenuState | null>(null);
  const quickMenuRef = useRef<QuickMenuState | null>(null);
  quickMenuRef.current = quickMenu;
  const quickMenuOpenIdRef = useRef(0);
  const quickOpenTimerRef = useRef<number | null>(null);
  const quickCloseTimerRef = useRef<number | null>(null);
  const quickPendingElRef = useRef<HTMLElement | null>(null);
  const quickPendingSiteIdRef = useRef<number | null>(null);
  const suppressFocusOpenRef = useRef<HTMLElement | null>(null);
  const pendingRemovalIdsRef = useRef<Set<number> | null>(null);
  const [removeSites, setRemoveSites] = useState<
    Array<{ id: number; host: string }> | null
  >(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [observedRun, setObservedRun] = useState<ApiSiteProbeRun | null>(null);
  const [discardedRunId, setDiscardedRunId] = useState<string | null>(null);
  const [runDialog, setRunDialog] = useState<{
    runId: string;
    initialRun?: ApiSiteProbeRun | null;
  } | null>(null);
  const [runsRefreshSignal, setRunsRefreshSignal] = useState(0);
  const [trackedSingleRunIds, setTrackedSingleRunIds] = useState<string[]>([]);
  const singleRunNotifiedRef = useRef<Set<string>>(new Set());
  const runQuery = useSiteProbeRun(runId);
  const runNotFound =
    runQuery.error instanceof ApiError && runQuery.error.status === 404;
  const runErrorText =
    runQuery.error && !runNotFound ? apiErrorText(runQuery.error) : "";
  const activeOverview = overview?.active_run ?? null;
  const activeSingles = overview?.active_single_runs ?? EMPTY_RUNS;
  const activeSingleFallback = useMemo(
    () =>
      activeSingles.find((run) => !isObservableSingleRun(run, sites)) ?? null,
    [activeSingles, sites],
  );
  const panelActiveOverview = activeOverview ?? activeSingleFallback;
  const displayRun =
    observedRun ?? runQuery.data ?? activeOverview ?? activeSingleFallback;
  const panelRun =
    displayRun && !isObservableSingleRun(displayRun, sites) ? displayRun : null;
  const liveDisplayRun =
    displayRun && isSiteProbeRunActive(displayRun.status) ? displayRun : null;
  const liveRuns = useMemo(() => {
    const byId = new Map<string, ApiSiteProbeRun>();
    for (const run of activeSingles) byId.set(run.run_id, run);
    if (activeOverview) byId.set(activeOverview.run_id, activeOverview);
    if (liveDisplayRun) byId.set(liveDisplayRun.run_id, liveDisplayRun);
    return Array.from(byId.values());
  }, [activeSingles, activeOverview, liveDisplayRun]);
  const activeLiveRuns = useMemo(
    () => liveRuns.filter((run) => isSiteProbeRunActive(run.status)),
    [liveRuns],
  );
  const activeBatchRun = useMemo(
    () =>
      liveRuns.find(
        (run) =>
          siteProbeRunLane(run) === "batch" &&
          isSiteProbeRunActive(run.status),
      ) ?? null,
    [liveRuns],
  );
  const hasActiveRun = activeLiveRuns.length > 0;
  const activeSingleLiveRuns = useMemo(
    () =>
      liveRuns.filter(
        (run) =>
          siteProbeRunLane(run) === "single" &&
          isSiteProbeRunActive(run.status),
      ),
    [liveRuns],
  );
  const singleLiveSummary = useMemo(
    () => summarizeSiteProbeRuns(activeSingleLiveRuns),
    [activeSingleLiveRuns],
  );
  const occupiedHosts = useMemo(() => {
    const hosts = new Set<string>();
    for (const run of activeLiveRuns) {
      for (const item of run.items) {
        if (item.status === "pending" || item.status === "running") {
          hosts.add(item.host.toLowerCase());
        }
      }
    }
    return hosts;
  }, [activeLiveRuns]);
  const liveItemsBySiteId = useMemo(() => {
    const items = new Map<number, ApiSiteProbeRunItem>();
    const ranks = new Map<number, number>();
    const rank = (item: ApiSiteProbeRunItem) =>
      item.status === "running"
        ? 3
        : item.status === "pending"
          ? 2
          : item.status === "done"
            ? 1
            : 0;
    for (const run of liveRuns) {
      for (const item of run.items) {
        if (item.site_id === null) continue;
        const priority = rank(item);
        const current = ranks.get(item.site_id);
        if (current === undefined || priority > current) {
          items.set(item.site_id, item);
          ranks.set(item.site_id, priority);
        }
      }
    }
    return items;
  }, [liveRuns]);
  const projectionRuns = useMemo(() => {
    const byId = new Map<string, ApiSiteProbeRun>();
    for (const run of activeSingles) byId.set(run.run_id, run);
    if (activeOverview) byId.set(activeOverview.run_id, activeOverview);
    if (liveDisplayRun) byId.set(liveDisplayRun.run_id, liveDisplayRun);
    if (
      displayRun &&
      !liveDisplayRun &&
      isSiteProbeRunTerminal(displayRun.status) &&
      !isSiteProbeStorageFailedRun(displayRun)
    ) {
      byId.set(displayRun.run_id, displayRun);
    }
    return Array.from(byId.values());
  }, [activeSingles, activeOverview, liveDisplayRun, displayRun]);
  const liveDoneResultsBySiteId = useMemo(
    () => collectLiveDoneResults(projectionRuns),
    [projectionRuns],
  );
  const displaySites = useMemo(
    () => applyLiveResultsToSites(sites, liveDoneResultsBySiteId),
    [sites, liveDoneResultsBySiteId],
  );
  const displayCounts = useMemo(
    () => deriveSiteProbeOverviewCounts(displaySites),
    [displaySites],
  );
  const liveOverviewState = useMemo(() => {
    const singlesCount = activeSingles.length;
    if (activeBatchRun && isSiteProbeRunActive(activeBatchRun.status)) {
      const singlesSuffix = singlesCount > 0 ? ` · 单站 ${singlesCount}` : "";
      const label =
        activeBatchRun.status === "cancelling"
          ? `取消中${singlesSuffix}`
          : `实时同步中${singlesSuffix}`;
      return {
        mode: "batch" as const,
        status: activeBatchRun.status,
        label,
      };
    }
    if (singlesCount > 0) {
      return {
        mode: "single" as const,
        status: "running",
        label: `实时同步中 · 单站拨测 ${singlesCount} 项`,
      };
    }
    return null;
  }, [activeBatchRun, activeSingles.length]);

  const notifySingleOnce = useCallback(
    (marker: string, message: string) => {
      if (singleRunNotifiedRef.current.has(marker)) return;
      singleRunNotifiedRef.current.add(marker);
      onNotify(message);
    },
    [onNotify],
  );
  const trackSingleRun = useCallback((trackedRunId: string) => {
    setTrackedSingleRunIds((current) =>
      current.includes(trackedRunId) ? current : [...current, trackedRunId],
    );
  }, []);
  const handleTrackedSingleError = useCallback(
    (failedRunId: string, message: string) => {
      notifySingleOnce(
        `${failedRunId}:error:${message}`,
        "读取单站拨测进度失败：" + message,
      );
    },
    [notifySingleOnce],
  );
  const handleTrackedSingleTerminal = useCallback(
    (run: ApiSiteProbeRun) => {
      if (run.status === "failed") {
        notifySingleOnce(
          `${run.run_id}:failed:${run.error || "failed"}`,
          "单站拨测失败：" +
            (run.error || "未完成，请稍后在拨测记录查看"),
        );
      }
      setTrackedSingleRunIds((current) =>
        current.filter((id) => id !== run.run_id),
      );
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
      void queryClient.invalidateQueries({ queryKey: ["site-probe-history"] });
      setRunsRefreshSignal((value) => value + 1);
    },
    [notifySingleOnce, queryClient],
  );

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!overviewLoaded || !scheduleEnabled || !scheduleNextRunAt) return;
    const target = new Date(scheduleNextRunAt).getTime();
    if (Number.isNaN(target)) return;
    const remaining = target - Date.now();
    if (remaining > 24 * 60 * 60 * 1000 + 60_000) return;
    const delay = remaining > 0 ? remaining + 1500 : 2500;
    const timer = window.setTimeout(() => {
      void overviewQuery.refetch();
    }, delay);
    return () => window.clearTimeout(timer);
  }, [
    overviewLoaded,
    overviewQuery.refetch,
    scheduleEnabled,
    scheduleNextRunAt,
  ]);

  const prefs = useTablePreferences({
    storageKey: PROBE_COLS_STORAGE_KEY,
    columns: PROBE_COLUMNS,
    optionalColumns: OPTIONAL_PROBE_COLUMNS,
    insertMissingAfter: PROBE_COLUMN_INSERT_AFTER,
  });
  const columns = prefs.visibleColumns;
  const visibleColumnKeys = new Set(columns.map((column) => column.key));
  const drag = useColumnOrderDrag<ProbeColumnId>({
    getLabel: (key) =>
      PROBE_COLUMNS.find((column) => column.key === key)?.label ?? key,
    onMove: (key, targetKey, edge) =>
      prefs.moveColumnTo(key, targetKey, edge),
  });
  const fixedWidth = CHECK_W + FILLER_MIN + ACTION_W;
  const { tableRef, preview: previewWidth } = useColumnWidthPreview({
    columns,
    widths: prefs.prefs.widths,
    fixedWidth,
  });
  const fit = useColumnAutoFit({
    tableRef,
    columns: PROBE_COLUMNS,
    setWidth: prefs.setWidth,
  });
  const columnFitUnavailableReason =
    overviewQuery.isPending && !overview
      ? "正在读取站点，加载完成后可用"
      : viewMode === "card"
        ? "当前为卡片视图，切换到表格视图后可用"
        : null;
  const tableWidth = tableMinWidth(columns, prefs.prefs.widths, fixedWidth);
  const normalizedConditions = useMemo(
    () => normalizeFilterConditionState(conditions, SITE_PROBE_CONDITION_SPEC),
    [conditions],
  );
  const conditionCount = normalizedConditions.conditions.length;
  const verdictFilter = siteProbeVerdictOfConditions(normalizedConditions);
  const conditionFilter = useFilterConditions({
    spec: SITE_PROBE_CONDITION_SPEC,
    applied: conditions,
    onChange: (next) => {
      setConditions(next);
      setPage(1);
    },
  });

  const liveSummarySite = useMemo(
    () =>
      summarySiteId === null
        ? null
        : displaySites.find((site) => site.id === summarySiteId) ?? null,
    [displaySites, summarySiteId],
  );
  const summarySite = liveSummarySite ?? summarySnapshot;
  const quickMenuSite = useMemo(
    () =>
      quickMenu
        ? displaySites.find((site) => site.id === quickMenu.siteId) ?? null
        : null,
    [displaySites, quickMenu],
  );

  useEffect(() => {
    if (!quickMenu || quickMenuSite) return;
    closeQuickMenu("replace", false);
  }, [quickMenu, quickMenuSite]);

  useEffect(() => {
    const clearSuppressFocusOpen = () => {
      if (document.querySelector("dialog[open], .modal-backdrop")) return;
      suppressFocusOpenRef.current = null;
    };
    document.addEventListener("keydown", clearSuppressFocusOpen, true);
    document.addEventListener("pointerdown", clearSuppressFocusOpen, true);
    return () => {
      document.removeEventListener("keydown", clearSuppressFocusOpen, true);
      document.removeEventListener("pointerdown", clearSuppressFocusOpen, true);
      clearQuickTimers();
    };
  }, []);

  useEffect(() => {
    if (!summaryOpen || summarySiteId === null) return;
    if (!liveSummarySite) {
      summaryHandoffRef.current = null;
      setSummaryOpen(false);
    }
  }, [summaryOpen, summarySiteId, liveSummarySite]);

  useEffect(() => {
    if (isNarrow) return;
    setSearchPanelOpen(false);
  }, [isNarrow]);

  useEffect(() => {
    if (activeTab === "sites") return;
    closeQuickMenu("replace", false);
    clearQuickTimers();
    suppressFocusOpenRef.current = null;
    summaryHandoffRef.current = null;
    summaryRestoreFocusRef.current = false;
    setSummaryOpen(false);
    setSummarySiteId(null);
    setSummarySnapshot(null);
    setMoreOpen(false);
    setSearchPanelOpen(false);
    setDisplayOpen(false);
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    conditionFilter.closePanel("outside");
  }, [activeTab, conditionFilter.closePanel]);

  useEffect(() => {
    const removedIds = pendingRemovalIdsRef.current;
    if (!removedIds || removeSites) return;
    const stillPresent = displaySites.some((site) => removedIds.has(site.id));
    if (stillPresent) return;
    pendingRemovalIdsRef.current = null;
    const frame = window.requestAnimationFrame(() => {
      const active = document.activeElement;
      const usable =
        active instanceof HTMLElement &&
        active !== document.body &&
        active.isConnected &&
        active.getClientRects().length > 0;
      if (usable) return;
      const target =
        document.querySelector<HTMLButtonElement>(
          "[data-site-row] .site-probe-host-button, [data-site-card] .site-probe-host-button",
        ) ??
        document.querySelector<HTMLElement>("[data-focus-fallback]");
      if (target) {
        suppressFocusOpenRef.current = target;
        target.focus({ preventScroll: true });
      }
    });
    return () => window.cancelAnimationFrame(frame);
  }, [displaySites, removeSites]);

  // 运行中的批量/无行可观察的单站轮次跟随面板快照；终态落库后刷新总览与记录。
  useEffect(() => {
    if (!panelActiveOverview) return;
    if (discardedRunId && panelActiveOverview.run_id === discardedRunId) return;
    const localActive = Boolean(
      observedRun && isSiteProbeRunActive(observedRun.status),
    );
    if (localActive) {
      if (
        observedRun &&
        observedRun.run_id === panelActiveOverview.run_id &&
        observedRun.processed < panelActiveOverview.processed
      ) {
        setObservedRun(panelActiveOverview);
      }
      return;
    }
    if (!observedRun || observedRun.run_id !== panelActiveOverview.run_id) {
      setRunId(panelActiveOverview.run_id);
      setObservedRun(panelActiveOverview);
    }
  }, [panelActiveOverview, observedRun, discardedRunId]);

  useEffect(() => {
    const data = runQuery.data;
    if (!data) return;
    setObservedRun(data);
    if (isSiteProbeRunTerminal(data.status)) {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
      void queryClient.invalidateQueries({ queryKey: ["site-probe-history"] });
      setRunsRefreshSignal((value) => value + 1);
    }
  }, [runQuery.data, queryClient]);

  useEffect(() => {
    if (!runNotFound) return;
    setObservedRun(null);
    setRunId(null);
    void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
  }, [runNotFound, queryClient]);

  useEffect(() => {
    if (!overview) return;
    const valid = new Set(sites.map((site) => site.id));
    setSelected((current) => {
      if (!current.size) return current;
      const next = new Set([...current].filter((id) => valid.has(id)));
      return next.size === current.size ? current : next;
    });
    if (detailSiteId !== null && !valid.has(detailSiteId)) {
      setDetailSiteId(null);
    }
  }, [overview, sites, detailSiteId]);

  useEffect(() => {
    setPage(1);
  }, [search, onlyIssues, conditions, sortKey, sortDesc, perPage]);

  const filtered = useMemo(() => {
    const keyword = search.trim().toLowerCase();
    const rows = displaySites.filter((site) => {
      if (
        keyword &&
        !site.host.toLowerCase().includes(keyword) &&
        !site.note.toLowerCase().includes(keyword) &&
        !site.source_label.toLowerCase().includes(keyword) &&
        !siteProbeSourceLabel(site).toLowerCase().includes(keyword)
      ) {
        return false;
      }
      if (onlyIssues && (!site.latest_result || site.latest_result.verdict === "ok")) {
        return false;
      }
      if (!matchesSiteProbeConditions(site, normalizedConditions)) return false;
      return true;
    });
    if (!sortKey) return rows;
    const sorted = [...rows].sort((a, b) => compareProbeSites(a, b, sortKey));
    return sortDesc ? sorted.reverse() : sorted;
  }, [displaySites, search, onlyIssues, normalizedConditions, sortKey, sortDesc]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / perPage));
  const currentPage = Math.min(page, pageCount);
  const pageStart = filtered.length === 0 ? 0 : (currentPage - 1) * perPage + 1;
  const pageEnd = Math.min(filtered.length, currentPage * perPage);
  const pagedSites = filtered.slice(
    (currentPage - 1) * perPage,
    currentPage * perPage,
  );

  const allPagedSelected =
    pagedSites.length > 0 && pagedSites.every((site) => selected.has(site.id));
  const somePagedSelected =
    !allPagedSelected && pagedSites.some((site) => selected.has(site.id));
  const pageSelectedCount = pagedSites.filter((site) =>
    selected.has(site.id),
  ).length;
  const selectedSites = useMemo(
    () => displaySites.filter((site) => selected.has(site.id)),
    [displaySites, selected],
  );
  const filteredSiteIds = useMemo(
    () => filtered.map((site) => site.id),
    [filtered],
  );
  const selectionSummary = useMemo(
    () => summarizeSelection(selected, filteredSiteIds),
    [selected, filteredSiteIds],
  );
  const hasActiveFilters =
    search.trim() !== "" ||
    onlyIssues ||
    conditionCount > 0;
  const activeFilterChips: ActiveFilterChipItem[] = [
    ...(search.trim()
      ? [
          {
            key: "search",
            layer: "search" as const,
            summary: `搜索 ${search.trim()}`,
            display: `搜索：${search.trim()}`,
            onRemove: () => setSearch(""),
          },
        ]
      : []),
    ...(onlyIssues
      ? [
          {
            key: "issues",
            layer: "status" as const,
            summary: "仅看异常",
            onRemove: () => setOnlyIssues(false),
          },
        ]
      : []),
  ];
  const showActiveFilterBar =
    hasActiveFilters && displaySites.length > 0;
  const showSelectionBreakdown =
    hasActiveFilters || selectionSummary.outsideSelected > 0;
  const pageSelectionLabel = allPagedSelected
    ? `取消本页已选 ${pagedSites.length} 个站点`
    : `选择本页全部 ${pagedSites.length} 个站点`;

  const batchBusy = bulkStatus.isPending || bulkDelete.isPending;
  const enabledTotal = displayCounts.enabled;
  const enabledSites = useMemo(
    () => displaySites.filter((site) => site.enabled),
    [displaySites],
  );
  const enabledOccupiedHosts = enabledSites
    .filter((site) => occupiedHosts.has(site.host.toLowerCase()))
    .map((site) => site.host);
  const selectedOccupiedHosts = selectedSites
    .filter((site) => occupiedHosts.has(site.host.toLowerCase()))
    .map((site) => site.host);
  const selectedSingleMode = selectedSites.length === 1;
  const selectedLaunchDisabled =
    startRun.isPending ||
    selectedSites.length === 0 ||
    selectedOccupiedHosts.length > 0 ||
    (!selectedSingleMode && activeBatchRun !== null);
  const allLaunchDisabled =
    startRun.isPending ||
    enabledTotal === 0 ||
    !overview ||
    activeBatchRun !== null ||
    enabledOccupiedHosts.length > 0;
  const allLaunchTitle =
    enabledTotal === 0
      ? "没有启用的拨测站点"
      : activeBatchRun
        ? "已有拨测轮次正在运行，请等待完成或先取消"
        : enabledOccupiedHosts.length > 0
          ? `以下启用站点正在拨测中，请稍候：${enabledOccupiedHosts
              .slice(0, 3)
              .join("、")}${
              enabledOccupiedHosts.length > 3
                ? ` 等 ${enabledOccupiedHosts.length} 个`
                : ""
            }`
          : "拨测全部启用站点";
  const selectedLaunchTitle = selectedSingleMode
    ? selectedOccupiedHosts.length > 0
      ? "该站点正在拨测中"
      : "立即手动拨测该站点（含暂停站点，不受自动拨测暂停影响）"
    : activeBatchRun
      ? "已有拨测轮次正在运行，请等待完成或先取消"
      : selectedOccupiedHosts.length > 0
        ? `以下所选站点正在拨测中，请稍候：${selectedOccupiedHosts
            .slice(0, 3)
            .join("、")}${
            selectedOccupiedHosts.length > 3
              ? ` 等 ${selectedOccupiedHosts.length} 个`
              : ""
          }`
        : "拨测所选全部站点（包含已暂停自动拨测的站点）";
  const selectionLockedReason =
    overviewQuery.isPending && !overview
      ? "正在读取站点清单…"
      : overviewQuery.isError && !overview
        ? "站点清单读取失败，请重试"
        : batchBusy
          ? "批量操作进行中，暂不能调整选择"
          : null;
  const selectionScopeActions = buildSelectionScopeActions({
    summary: selectionSummary,
    pageCount: pagedSites.length,
    pageSelectedCount,
    lockedReason: selectionLockedReason,
    emptyFilteredReason: "当前筛选结果为 0 个站点",
    emptyPageReason: "当前页没有可选择站点",
    onToggleFiltered: toggleFilteredSelection,
    onInvertPage: invertPageSelection,
    onInvertFiltered: invertFilteredSelection,
    onOnlyFiltered: onlyFilteredSelection,
  });
  const pageSelectionDisabledReason =
    selectionLockedReason ??
    (pagedSites.length === 0 ? "当前页没有可选择站点" : null);
  const pageInvertDisabledReason = pageSelectionDisabledReason;
  const selectedPausedCount = selectedSites.filter(
    (site) => !site.enabled,
  ).length;
  const selectedCountLabel = `已选 ${selectedSites.length} 个站点${
    selectedPausedCount > 0 ? `（含暂停 ${selectedPausedCount}）` : ""
  }${
    showSelectionBreakdown
      ? `（${formatSelectionBreakdown(selectionSummary)}）`
      : ""
  }`;
  const startSelectedDisabledReason = selectedLaunchDisabled
    ? startRun.isPending
      ? "正在启动拨测…"
      : selectedSites.length === 0
        ? "请先选择站点"
        : selectedOccupiedHosts.length > 0 || activeBatchRun
          ? selectedLaunchTitle
          : "暂不能启动拨测"
    : null;
  const removeSelectedDisabledReason = startRun.isPending
    ? "正在启动拨测…"
    : hasActiveRun
      ? "拨测进行中，暂不可移出站点"
      : batchBusy
        ? "批量操作进行中，暂不可移出站点"
        : null;
  const detailSite =
    detailSiteId === null
      ? null
      : displaySites.find((site) => site.id === detailSiteId) ?? null;
  const detailSiteLivePending =
    detailSite !== null &&
    liveDoneResultsBySiteId.get(detailSite.id) === detailSite.latest_result;

  function isSiteOccupied(site: ApiSiteProbeSite): boolean {
    return occupiedHosts.has(site.host.toLowerCase());
  }

  const counts = displayCounts;
  const issueCount =
    counts.verdicts.suspected_suspended +
    counts.verdicts.dns_error +
    counts.verdicts.web_unreachable +
    counts.verdicts.http_status_error +
    counts.verdicts.probe_error;

  const launchRun = useCallback(
    async (
      payload: Parameters<typeof startRun.mutateAsync>[0],
      successMessage: (snapshot: ApiSiteProbeRun) => string,
    ): Promise<ApiSiteProbeRun | null> => {
      if (startRun.isPending) return null;
      const scope = payload.scope ?? "all";
      const siteIdCount = new Set(payload.site_ids ?? []).size;
      const hostCount = new Set(
        (payload.hosts ?? []).map((host) => host.trim().toLowerCase()),
      ).size;
      const singleTarget =
        scope === "selected"
          ? siteIdCount === 1
          : scope === "hosts"
            ? hostCount === 1
            : false;
      if (!singleTarget && activeBatchRun) return null;
      try {
        const snapshot = await startRun.mutateAsync(payload);
        selectTab("sites");
        if (
          siteProbeRunLane(snapshot) === "single" &&
          isObservableSingleRun(snapshot, sites)
        ) {
          // 单站轮次在行内显示等待/正在/结论；无页面运行面板与开始通知。
          if (!activeBatchRun) {
            setDiscardedRunId(null);
            setRunId(null);
            setObservedRun(null);
          }
          trackSingleRun(snapshot.run_id);
          return snapshot;
        }
        setDiscardedRunId(null);
        setRunId(snapshot.run_id);
        setObservedRun(snapshot);
        onNotify(successMessage(snapshot));
        return snapshot;
      } catch (cause) {
        onNotify("启动拨测失败：" + apiErrorText(cause));
        if (cause instanceof ApiError && cause.status === 409) {
          void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
        }
        return null;
      }
    },
    [
      activeBatchRun,
      startRun,
      sites,
      selectTab,
      trackSingleRun,
      onNotify,
      queryClient,
    ],
  );

  const startAll = useCallback(async () => {
    await launchRun({ scope: "all" }, (snapshot) => {
      return `已开始拨测全部启用站点（${snapshot.total} 个）`;
    });
  }, [launchRun]);

  async function startSelected() {
    if (selectedSites.length === 0) return;
    const snapshot = await launchRun(
      {
        scope: "selected",
        site_ids: selectedSites.map((site) => site.id),
      },
      (snap) => `已开始拨测所选站点（${snap.total} 个，含暂停站点）`,
    );
    if (snapshot) setSelected(new Set());
  }

  async function startSingleSite(site: ApiSiteProbeSite) {
    setDetailSiteId(null);
    await launchRun(
      { scope: "selected", site_ids: [site.id] },
      (snap) => `已开始拨测 ${site.host}（共 ${snap.total} 个）`,
    );
  }

  async function handleCancelRun() {
    if (!displayRun || cancelRun.isPending) return;
    try {
      const snapshot = await cancelRun.mutateAsync(displayRun.run_id);
      setObservedRun(snapshot);
    } catch (cause) {
      onNotify("取消拨测失败：" + apiErrorText(cause));
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void runQuery.refetch();
    }
  }

  function dismissRunPanel() {
    if (displayRun) setDiscardedRunId(displayRun.run_id);
    setRunId(null);
    setObservedRun(null);
    void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
  }

  async function handleAddSite(host: string, note: string) {
    await addSite.mutateAsync({ host, note });
    setAddOpen(false);
    selectTab("sites");
    onNotify(
      `已添加站点 ${host.trim() || host}，可在列表中查看并立即拨测`,
    );
  }

  async function handleBulkAdd(content: string) {
    const result = await bulkAdd.mutateAsync({ content });
    selectTab("sites");
    onNotify(
      `批量导入完成：新增 ${result.added} 个，已存在 ${result.existing} 个，无效 ${result.invalid} 个`,
    );
    return result;
  }

  async function handleSaveSite(payload: SiteDetailSavePayload) {
    if (!detailSite) return;
    const pathError = siteProbePathError(payload.probe_path_override);
    if (pathError) throw new Error(pathError);
    await updateSite.mutateAsync({
      siteId: detailSite.id,
      note: payload.note,
      enabled: payload.enabled,
      probe_mode_override: payload.probe_mode_override,
      probe_path_override: payload.probe_path_override,
      ok_standard_override: payload.ok_standard_override,
      egress_override: payload.egress_override,
    });
    onNotify(`已保存站点 ${detailSite.host} 的设置`);
  }

  async function handleSaveSettings(payload: {
    schedule_enabled: boolean;
    schedule_interval_minutes: number;
    egress_mode: "direct" | "proxy";
    doh_provider: "cloudflare" | "google";
    probe_mode: "standard" | "head" | "minimal";
    ok_standard?: "any_http" | "http_200";
    probe_concurrency: number;
    single_probe_concurrency: number;
  }) {
    await updateSettings.mutateAsync(payload);
    setScheduleError(null);
    setSettingsOpen(false);
    onNotify("拨测设置已保存");
  }

  async function handleScheduleToggle(nextEnabled: boolean) {
    if (!settings || scheduleBusy) return;
    setScheduleBusy(true);
    setScheduleError(null);
    try {
      await updateSettings.mutateAsync({
        schedule_enabled: nextEnabled,
        schedule_interval_minutes: settings.schedule_interval_minutes,
        egress_mode: settings.egress_mode,
        doh_provider: settings.doh_provider,
        probe_mode: settings.probe_mode,
        ok_standard: settings.ok_standard ?? "any_http",
        probe_concurrency: settings.probe_concurrency ?? 32,
        single_probe_concurrency: settings.single_probe_concurrency ?? 4,
      });
      onNotify(
        nextEnabled
          ? `已开启自动拨测（每 ${settings.schedule_interval_minutes} 分钟）`
          : "已关闭自动拨测",
      );
    } catch (cause) {
      const message = apiErrorText(cause);
      setScheduleError({ enabled: nextEnabled, message });
      onNotify(`自动拨测切换失败：${message}`);
    } finally {
      setScheduleBusy(false);
    }
  }

  async function handleRetryRun(target: ApiSiteProbeRun | ApiSiteProbeRunSummary) {
    if (retryRunMutation.isPending) return;
    try {
      const snapshot = await retryRunMutation.mutateAsync(target.run_id);
      const observableSingle =
        siteProbeRunLane(snapshot) === "single" &&
        isObservableSingleRun(snapshot, sites);
      setRunDialog(null);
      selectTab("sites");
      setRunsRefreshSignal((value) => value + 1);
      if (observableSingle) {
        if (!activeBatchRun) {
          setDiscardedRunId(null);
          setRunId(null);
          setObservedRun(null);
        }
        trackSingleRun(snapshot.run_id);
        return;
      }
      setDiscardedRunId(null);
      setRunId(snapshot.run_id);
      setObservedRun(snapshot);
      onNotify(
        `已创建重试轮次（${snapshot.total} 个可重试项），原轮次快照保持不变`,
      );
    } catch (cause) {
      onNotify("重试失败：" + apiErrorText(cause));
      if (cause instanceof ApiError && cause.status === 409) {
        void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
        void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
      }
    }
  }

  async function handleBulkStatus(enabled: boolean) {
    if (!selected.size || batchBusy) return;
    try {
      const result = await bulkStatus.mutateAsync({
        site_ids: [...selected],
        enabled,
      });
      onNotify(
        `已${enabled ? "启用" : "暂停"} ${result.updated} 个站点的自动拨测${
          result.updated < selected.size ? "（其余站点不存在）" : ""
        }`,
      );
    } catch (cause) {
      onNotify(`批量操作失败：${apiErrorText(cause)}`);
    }
  }

  async function handleRemoveConfirm(ids: number[]) {
    if (ids.length === 1) {
      await deleteSite.mutateAsync(ids[0]);
    } else {
      await bulkDelete.mutateAsync(ids);
    }
    pendingRemovalIdsRef.current = new Set(ids);
    setSelected((current) => {
      const next = new Set(current);
      ids.forEach((id) => next.delete(id));
      return next;
    });
    if (detailSiteId !== null && ids.includes(detailSiteId)) {
      setDetailSiteId(null);
    }
    if (summarySiteId !== null && ids.includes(summarySiteId)) {
      summaryHandoffRef.current = null;
      setSummaryOpen(false);
    }
    setRemoveSites(null);
    onNotify(`已移出 ${ids.length} 个站点及其站点历史结果；轮次快照保留`);
  }

  function toggleSite(siteId: number) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(siteId)) next.delete(siteId);
      else next.add(siteId);
      return next;
    });
  }

  function toggleAllPaged() {
    setSelected((current) =>
      toggleSelection(
        current,
        pagedSites.map((site) => site.id),
      ),
    );
  }

  function toggleFilteredSelection() {
    if (selectionLockedReason) return;
    setSelected((current) => toggleSelection(current, filteredSiteIds));
  }

  function invertPageSelection() {
    if (selectionLockedReason) return;
    setSelected((current) =>
      invertSelection(
        current,
        pagedSites.map((site) => site.id),
      ),
    );
  }

  function invertFilteredSelection() {
    if (selectionLockedReason) return;
    setSelected((current) => invertSelection(current, filteredSiteIds));
  }

  function onlyFilteredSelection() {
    if (selectionLockedReason) return;
    setSelected(() => replaceSelection(filteredSiteIds));
  }

  function changeSort(key: SortKey) {
    if (sortKey !== key) {
      setSortKey(key);
      setSortDesc(false);
    } else {
      setSortDesc((value) => !value);
    }
  }

  function handleOverviewTotalClick() {
    if (verdictFilter !== "all") {
      setConditions(withSiteProbeVerdictCondition(normalizedConditions, "all"));
    }
    if (onlyIssues) setOnlyIssues(false);
    if (verdictFilter !== "all" || onlyIssues) setPage(1);
  }

  function handleOverviewIssuesClick() {
    if (onlyIssues) {
      setOnlyIssues(false);
      setPage(1);
      return;
    }
    if (verdictFilter !== "all") {
      setConditions(withSiteProbeVerdictCondition(normalizedConditions, "all"));
    }
    setOnlyIssues(true);
    setPage(1);
  }

  function handleOverviewVerdictClick(value: SiteProbeVerdictFilterValue) {
    if (verdictFilter !== value) {
      setConditions(withSiteProbeVerdictCondition(normalizedConditions, value));
    }
    if (onlyIssues) setOnlyIssues(false);
    if (verdictFilter !== value || onlyIssues) setPage(1);
  }

  function clearFilters() {
    setSearch("");
    setOnlyIssues(false);
    setConditions(EMPTY_SITE_PROBE_CONDITION_STATE);
    setPage(1);
  }

  function exportCsv() {
    if (!filtered.length || !settings) return;
    const rows = filtered.map((site) => {
      const latest = site.latest_result;
      const effectiveEgress = siteProbeEffectiveEgress(site, settings.egress_mode);
      const effectiveProbeMode = siteProbeEffectiveProbeMode(
        site,
        settings.probe_mode,
      );
      const effectiveOkStandard = siteProbeEffectiveOkStandard(
        site,
        settings.ok_standard,
      );
      return [
        site.host,
        site.source,
        site.source_label,
        site.note,
        site.enabled ? "true" : "false",
        latest ? siteProbeVerdictLabel(latest.verdict) : "未拨测",
        latest ? latest.reasons.map((reason) => reason.message).join("；") : "",
        latest ? siteProbeDnsSummary(latest.dns) : "",
        latest ? latest.dns.a.join(";") : "",
        latest ? latest.dns.aaaa.join(";") : "",
        latest ? latest.dns.cname.join(";") : "",
        latest ? siteProbeDohLabel(latest.dns.provider) : "",
        latest ? siteProbeHttpSummary(latest.robots) : "",
        latest ? siteProbeHttpDetail(latest.robots).replace(/\n/g, " ") : "",
        latest ? siteProbeHttpSummary(latest.home) : "",
        latest ? siteProbeHttpDetail(latest.home).replace(/\n/g, " ") : "",
        latest && latest.dns.status !== "skipped" ? latest.dns.elapsed_ms : "",
        latest && !latest.robots.skipped ? latest.robots.elapsed_ms : "",
        latest && !latest.home.skipped ? latest.home.elapsed_ms : "",
        latest ? siteProbeTotalElapsedMs(latest) : "",
        latest ? siteProbeTimingBreakdown(latest) : "",
        site.consecutive_failures,
        latest ? latest.checked_at : "",
        site.first_failure_at,
        latest ? siteProbeTriggerLabel(latest.trigger) : "",
        latest ? latest.egress_mode : "",
        latest ? latest.probe_mode : "",
        site.egress_override,
        site.probe_mode_override,
        effectiveEgress,
        effectiveProbeMode,
        latest ? latest.ok_standard : "",
        site.ok_standard_override,
        effectiveOkStandard,
        site.probe_path_override,
        siteProbeEffectivePath(site),
        latest ? latest.probe_path || DEFAULT_SITE_PROBE_PATH : "",
      ];
    });
    downloadCsv(
      `site_probe_latest_${timestamp()}.csv`,
      [
        "host",
        "source",
        "source_label",
        "note",
        "enabled",
        "verdict",
        "reasons",
        "dns_summary",
        "dns_a",
        "dns_aaaa",
        "dns_cname",
        "dns_provider",
        "robots",
        "robots_detail",
        "home",
        "home_detail",
        "dns_elapsed_ms",
        "robots_elapsed_ms",
        "home_elapsed_ms",
        "total_elapsed_ms",
        "timing_summary",
        "consecutive_failures",
        "last_checked_at",
        "first_failure_at",
        "trigger",
        "egress_mode",
        "probe_mode",
        "egress_override",
        "probe_mode_override",
        "effective_egress_mode",
        "effective_probe_mode",
        "ok_standard",
        "ok_standard_override",
        "effective_ok_standard",
        "probe_path_override",
        "effective_probe_path",
        "last_probe_path",
      ],
      rows,
    );
    onNotify(`已导出 ${filtered.length} 个站点的最新结果 CSV`);
  }

  function buildSiteActions(site: ApiSiteProbeSite): RowActionItem[] {
    const siteOccupied = isSiteOccupied(site);
    const runBusy = startRun.isPending;
    const runDisabled = siteOccupied || runBusy;
    const removeDisabled = hasActiveRun || runBusy;
    return [
      {
        key: "detail",
        label: "查看完整详情",
        icon: <Eye size={14} aria-hidden="true" />,
        primary: true,
        ariaLabel: "查看完整详情",
        title: "打开完整站点详情",
        onClick: () => handleSiteDetailAction(site),
        data: { "data-open-site": site.host },
      },
      {
        key: "run",
        label: "立即拨测",
        icon: runBusy ? (
          <Loader2 size={14} className="spin" aria-hidden="true" />
        ) : (
          <Play size={14} aria-hidden="true" />
        ),
        ariaLabel: "立即拨测",
        title: siteOccupied
          ? "该站点正在拨测中"
          : runBusy
            ? "正在启动拨测…"
            : site.enabled
              ? "立即拨测该站点"
              : "该站点已暂停自动拨测，手动拨测仍可执行",
        disabled: runDisabled,
        busy: runBusy,
        disabledReason: siteOccupied
          ? "正在拨测"
          : runBusy
            ? "启动中"
            : undefined,
        onClick: () => {
          if (runDisabled) return;
          void startSingleSite(site);
        },
        data: { "data-run-site": site.host },
      },
      {
        key: "open-site",
        label: "打开网站",
        icon: <ExternalLink size={14} aria-hidden="true" />,
        href: `https://${site.host}/`,
        target: "_blank",
        rel: "noopener noreferrer",
        ariaLabel: `打开网站 ${site.host}（新标签页）`,
        title: "在浏览器新标签页打开网站（不作为检测项）",
      },
      {
        key: "remove",
        label: "移出清单",
        icon: <Trash2 size={14} aria-hidden="true" />,
        danger: true,
        ariaLabel: `移出 ${site.host}`,
        title: removeDisabled
          ? "拨测进行中，暂不可移出站点"
          : "移出拨测清单",
        disabled: removeDisabled,
        disabledReason: removeDisabled
          ? runBusy
            ? "启动中"
            : "拨测进行中"
          : undefined,
        onClick: () => handleSiteRemoveAction(site),
        data: { "data-remove-site": site.host },
      },
    ];
  }

  function quickTrigger(site: ApiSiteProbeSite) {
    const expanded =
      quickMenu?.variant === "bubble" &&
      quickMenu.siteId === site.id &&
      quickMenu.triggerKind === "button";
    return (
      <button
        type="button"
        className="row-quick-trigger"
        aria-label={`操作 ${site.host}`}
        title="操作"
        aria-haspopup="menu"
        aria-expanded={expanded}
        aria-controls={expanded ? PROBE_QUICK_MENU_ID : undefined}
        data-site-quick-trigger={site.host}
        onClick={(event) => handleQuickTriggerClick(site, event)}
        onKeyDown={(event) => handleQuickTriggerKeyDown(site, event)}
      >
        <MoreHorizontal size={16} aria-hidden="true" />
      </button>
    );
  }

  function siteHostButton(site: ApiSiteProbeSite, inspected: boolean) {
    const bubbleOpen =
      quickMenu?.variant === "bubble" &&
      quickMenu.siteId === site.id &&
      quickMenu.triggerKind === "host";
    return (
      <button
        type="button"
        className="site-probe-host-button zone-domain-name"
        title={site.host}
        aria-haspopup="dialog"
        aria-expanded={inspected || undefined}
        aria-controls={bubbleOpen ? PROBE_QUICK_MENU_ID : undefined}
        onPointerEnter={(event) => handleHostPointerEnter(site, event)}
        onPointerLeave={handleHostPointerLeave}
        onFocus={(event) => handleHostFocus(site, event)}
        onBlur={handleHostBlur}
        onKeyDown={(event) => handleHostKeyDown(site, event)}
        onClick={(event) => {
          event.stopPropagation();
          openSiteSummary(site, event.currentTarget);
        }}
      >
        {site.host}
      </button>
    );
  }

  function siteRowView(site: ApiSiteProbeSite) {
    const latest = site.latest_result;
    const liveItem = liveItemsBySiteId.get(site.id);
    const status = resolveSiteRowStatus(liveItem, latest);
    const result = status.result;
    const effectiveEgress = settings
      ? siteProbeEffectiveEgress(site, settings.egress_mode)
      : "direct";
    const effectiveProbeMode = settings
      ? siteProbeEffectiveProbeMode(site, settings.probe_mode)
      : "minimal";
    const effectiveOkStandard = settings
      ? siteProbeEffectiveOkStandard(site, settings.ok_standard)
      : "any_http";
    const effectivePath = siteProbeEffectivePath(site);
    const checkedAt = result?.checked_at || latest?.checked_at || "";
    const checkedMode = result?.probe_mode || latest?.probe_mode;
    const lastCheckedLabel = checkedAt
      ? formatSiteProbeRelativeTime(checkedAt, nowMs)
      : "尚未拨测";
    const lastCheckedTitle = checkedAt
      ? `${formatSiteProbeTime(checkedAt)}${
          checkedMode ? ` · ${siteProbeModeLabel(checkedMode)}` : ""
        }`
      : "尚未拨测";
    const pendingTitle = liveItem ? status.title : "尚未拨测";
    const reasonText = result ? siteProbeResultReason(result) : "—";
    const reasonTitle = result ? siteProbeResultReason(result) : pendingTitle;
    const egressTitle = `生效出口：${siteProbeEgressLabel(
      effectiveEgress,
    )}（${siteProbeEgressOverrideFieldLabel(
      site.egress_override,
    )}）；生效探测方式：${siteProbeModeLabel(
      effectiveProbeMode,
    )}（${siteProbeModeOverrideLabel(
      site.probe_mode_override,
    )}）；生效探测路径：${effectivePath}`;
    const modeTitle = `生效探测方式：${siteProbeModeLabel(
      effectiveProbeMode,
    )}（${siteProbeModeOverrideLabel(
      site.probe_mode_override,
    )}）；生效探测路径：${effectivePath}`;
    const standardTitle = `生效判定标准：${siteProbeOkStandardLabel(
      effectiveOkStandard,
    )}（${siteProbeOkStandardOverrideLabel(
      site.ok_standard_override,
    )}）${
      latest ? `；最近结果判定标准：${siteProbeOkStandardLabel(latest.ok_standard)}` : ""
    }`;
    const sourceLabel = siteProbeSourceLabel(site);
    const resultVerdict = result?.verdict ?? latest?.verdict ?? "untested";
    return {
      latest,
      liveItem,
      status,
      result,
      effectiveEgress,
      effectiveProbeMode,
      effectiveOkStandard,
      effectivePath,
      lastCheckedLabel,
      lastCheckedTitle,
      pendingTitle,
      reasonText,
      reasonTitle,
      egressTitle,
      modeTitle,
      standardTitle,
      sourceLabel,
      resultVerdict,
    };
  }

  function probeFieldContent(
    site: ApiSiteProbeSite,
    row: ReturnType<typeof siteRowView>,
    key: ProbeColumnId,
  ): ReactNode {
    switch (key) {
      case "host":
        return site.host;
      case "verdict":
        return (
          <SiteProbeStatusBadge
            tone={row.status.tone}
            label={row.status.label}
            title={row.status.title}
          />
        );
      case "reason":
        return (
          <span
            className={`site-probe-value ${row.result ? "" : "is-muted"}`}
            title={row.reasonTitle}
          >
            {row.reasonText}
          </span>
        );
      case "dns":
        return (
          <span
            className={
              row.result?.dns.status === "ok"
                ? "site-probe-value"
                : "site-probe-value is-muted"
            }
            title={
              row.result
                ? siteProbeDnsDetail(row.result.dns)
                : row.pendingTitle
            }
          >
            {row.result ? siteProbeDnsSummary(row.result.dns) : "—"}
          </span>
        );
      case "robots":
        return (
          <span
            className={`site-probe-value ${
              row.result
                ? row.result.robots.reachable
                  ? row.result.robots.status_code !== null &&
                    row.result.robots.status_code >= 500
                    ? "is-warn"
                    : ""
                  : row.result.robots.skipped
                    ? "is-muted"
                    : "is-warn"
                : "is-muted"
            }`}
            title={
              row.result
                ? `当前生效探测路径：${row.effectivePath}${
                    row.result.probe_path &&
                    row.result.probe_path !== row.effectivePath
                      ? `；最近探测路径：${row.result.probe_path}`
                      : ""
                  }\n${siteProbeHttpDetail(row.result.robots)}`
                : row.pendingTitle
            }
          >
            {row.result ? siteProbeHttpSummary(row.result.robots) : "—"}
          </span>
        );
      case "home": {
        const tone = row.result
          ? siteProbeHomeTone(row.result.home)
          : "muted";
        return (
          <span
            className={`site-probe-value${
              tone === "warn"
                ? " is-warn"
                : tone === "muted"
                  ? " is-muted"
                  : ""
            }`}
            title={
              row.result
                ? siteProbeHttpDetail(row.result.home)
                : row.pendingTitle
            }
          >
            {row.result ? siteProbeHttpSummary(row.result.home) : "—"}
          </span>
        );
      }
      case "elapsed":
        return (
          <span
            className={`site-probe-value ${row.result ? "" : "is-muted"}`}
            title={
              row.result
                ? siteProbeTimingBreakdown(row.result)
                : row.pendingTitle
            }
          >
            {row.result ? siteProbeTotalElapsedLabel(row.result) : "—"}
          </span>
        );
      case "egress":
        return (
          <span className="site-probe-value" title={row.egressTitle}>
            {siteProbeEgressLabel(row.effectiveEgress)}
          </span>
        );
      case "mode":
        return (
          <span className="site-probe-value" title={row.modeTitle}>
            {siteProbeModeLabel(row.effectiveProbeMode)}
          </span>
        );
      case "standard":
        return (
          <span className="site-probe-value" title={row.standardTitle}>
            {siteProbeOkStandardLabel(row.effectiveOkStandard)}
          </span>
        );
      case "failures":
        return (
          <span
            className={`site-probe-value ${
              site.consecutive_failures > 0
                ? "site-probe-failure-count is-bad"
                : "site-probe-failure-count"
            }`}
          >
            {site.consecutive_failures > 0
              ? `连续异常 ${site.consecutive_failures} 次`
              : "无连续异常"}
          </span>
        );
      case "last_checked":
        return (
          <span
            className={`site-probe-value ${
              row.lastCheckedLabel === "尚未拨测" ? "is-muted" : ""
            }`}
            title={row.lastCheckedTitle}
          >
            {row.lastCheckedLabel}
          </span>
        );
      case "enabled":
        return site.enabled ? (
          <span className="site-probe-value">启用</span>
        ) : (
          <span className="site-probe-state-tag is-paused">已暂停</span>
        );
      case "source":
        return (
          <span className="site-probe-value" title={row.sourceLabel}>
            {row.sourceLabel}
          </span>
        );
      case "note":
        return (
          <span
            className={`site-probe-value ${site.note ? "" : "is-muted"}`}
            title={site.note || "无备注"}
          >
            {site.note || "—"}
          </span>
        );
      default:
        return null;
    }
  }

  function hasModalDialogOpen(): boolean {
    return Boolean(document.querySelector("dialog[open], .modal-backdrop"));
  }

  function clearQuickOpenTimer() {
    if (quickOpenTimerRef.current !== null) {
      window.clearTimeout(quickOpenTimerRef.current);
      quickOpenTimerRef.current = null;
    }
    quickPendingElRef.current = null;
    quickPendingSiteIdRef.current = null;
  }

  function clearQuickCloseTimer() {
    if (quickCloseTimerRef.current !== null) {
      window.clearTimeout(quickCloseTimerRef.current);
      quickCloseTimerRef.current = null;
    }
  }

  function clearQuickTimers() {
    clearQuickOpenTimer();
    clearQuickCloseTimer();
  }

  function showQuickMenu(next: Omit<QuickMenuState, "openId">) {
    clearQuickTimers();
    quickMenuOpenIdRef.current += 1;
    const state: QuickMenuState = {
      ...next,
      openId: quickMenuOpenIdRef.current,
    };
    quickMenuRef.current = state;
    setQuickMenu(state);
  }

  function closeQuickMenu(
    _reason: RowActionCloseReason | "replace",
    restoreFocus: boolean,
  ) {
    const current = quickMenuRef.current;
    clearQuickTimers();
    if (!current) return;
    quickMenuRef.current = null;
    setQuickMenu(null);
    if (!restoreFocus) return;
    const target = current.triggerEl ?? current.returnEl;
    if (!target || !target.isConnected || target.getClientRects().length === 0) {
      return;
    }
    suppressFocusOpenRef.current = target;
    target.focus({ preventScroll: true });
  }

  function openBubbleNow(
    site: ApiSiteProbeSite,
    el: HTMLElement,
    triggerKind: "host" | "button",
    source: QuickMenuSource,
    focusMode: RowActionOpenFocus,
  ) {
    if (hasModalDialogOpen()) return;
    const items = buildSiteActions(site);
    if (!items.some((item) => !item.disabled)) return;
    showQuickMenu({
      siteId: site.id,
      site,
      variant: "bubble",
      source,
      triggerKind,
      triggerEl: el,
      anchorEl: el,
      returnEl: el,
      point: null,
      focusMode,
    });
  }

  function scheduleQuickOpen(
    site: ApiSiteProbeSite,
    el: HTMLElement,
    triggerKind: "host" | "button",
    source: "hover" | "focus",
  ) {
    if (hasModalDialogOpen()) return;
    const existing = quickMenuRef.current;
    if (existing?.variant === "context") return;
    if (
      existing?.variant === "bubble" &&
      existing.siteId === site.id &&
      existing.triggerEl === el
    ) {
      return;
    }
    clearQuickOpenTimer();
    clearQuickCloseTimer();
    quickPendingElRef.current = el;
    quickPendingSiteIdRef.current = site.id;
    quickOpenTimerRef.current = window.setTimeout(() => {
      quickOpenTimerRef.current = null;
      quickPendingElRef.current = null;
      quickPendingSiteIdRef.current = null;
      if (!el.isConnected) return;
      if (hasModalDialogOpen()) return;
      const current = quickMenuRef.current;
      if (current?.variant === "context") return;
      if (
        current?.variant === "bubble" &&
        current.siteId === site.id &&
        current.triggerEl === el
      ) {
        return;
      }
      openBubbleNow(site, el, triggerKind, source, "none");
    }, PROBE_QUICK_OPEN_DELAY);
  }

  function scheduleQuickHoverClose() {
    clearQuickCloseTimer();
    quickCloseTimerRef.current = window.setTimeout(() => {
      quickCloseTimerRef.current = null;
      const current = quickMenuRef.current;
      if (!current || current.variant !== "bubble" || current.source !== "hover") {
        return;
      }
      const menuEl = document.getElementById(PROBE_QUICK_MENU_ID);
      const active = document.activeElement;
      if (
        active instanceof Node &&
        (menuEl?.contains(active) || current.triggerEl.contains(active))
      ) {
        return;
      }
      closeQuickMenu("hover-leave", false);
    }, PROBE_QUICK_CLOSE_GRACE);
  }

  function handleHostPointerEnter(
    site: ApiSiteProbeSite,
    event: ReactPointerEvent<HTMLButtonElement>,
  ) {
    if (event.pointerType === "touch") return;
    clearQuickCloseTimer();
    const el = event.currentTarget;
    const source = document.activeElement === el ? "focus" : "hover";
    scheduleQuickOpen(site, el, "host", source);
  }

  function handleHostPointerLeave(event: ReactPointerEvent<HTMLButtonElement>) {
    const el = event.currentTarget;
    if (quickPendingElRef.current === el) clearQuickOpenTimer();
    const current = quickMenuRef.current;
    if (
      current?.variant === "bubble" &&
      current.source === "hover" &&
      current.triggerEl === el
    ) {
      scheduleQuickHoverClose();
    }
  }

  function handleHostFocus(
    site: ApiSiteProbeSite,
    event: ReactFocusEvent<HTMLButtonElement>,
  ) {
    const el = event.currentTarget;
    if (suppressFocusOpenRef.current === el) return;
    if (!el.matches(":focus-visible")) return;
    scheduleQuickOpen(site, el, "host", "focus");
  }

  function handleHostBlur(event: ReactFocusEvent<HTMLButtonElement>) {
    const el = event.currentTarget;
    if (quickPendingElRef.current === el) clearQuickOpenTimer();
  }

  function handleHostKeyDown(
    site: ApiSiteProbeSite,
    event: KeyboardEvent<HTMLButtonElement>,
  ) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    event.stopPropagation();
    suppressFocusOpenRef.current = null;
    const el = event.currentTarget;
    const edge = event.key === "ArrowDown" ? "first" : "last";
    const current = quickMenuRef.current;
    if (
      current?.variant === "bubble" &&
      current.siteId === site.id &&
      current.triggerEl === el
    ) {
      if (!focusRowActionEdge(PROBE_QUICK_MENU_ID, edge)) {
        openBubbleNow(site, el, "host", "focus", edge);
      }
      return;
    }
    openBubbleNow(site, el, "host", "focus", edge);
  }

  function handleQuickTriggerClick(
    site: ApiSiteProbeSite,
    event: ReactMouseEvent<HTMLButtonElement>,
  ) {
    event.stopPropagation();
    const el = event.currentTarget;
    clearQuickOpenTimer();
    const current = quickMenuRef.current;
    if (current?.variant === "bubble" && current.triggerEl === el) {
      closeQuickMenu("toggle", false);
      return;
    }
    suppressFocusOpenRef.current = null;
    openBubbleNow(site, el, "button", "button", "none");
  }

  function handleQuickTriggerKeyDown(
    site: ApiSiteProbeSite,
    event: KeyboardEvent<HTMLButtonElement>,
  ) {
    const isOpenKey = event.key === "Enter" || event.key === " ";
    const isArrow = event.key === "ArrowDown" || event.key === "ArrowUp";
    if (!isOpenKey && !isArrow) return;
    event.preventDefault();
    event.stopPropagation();
    const el = event.currentTarget;
    suppressFocusOpenRef.current = null;
    const current = quickMenuRef.current;
    const same = current?.variant === "bubble" && current.triggerEl === el;
    if (isOpenKey) {
      if (same) closeQuickMenu("toggle", false);
      else openBubbleNow(site, el, "button", "button", "first");
      return;
    }
    const edge = event.key === "ArrowDown" ? "first" : "last";
    if (same) {
      if (!focusRowActionEdge(PROBE_QUICK_MENU_ID, edge)) {
        openBubbleNow(site, el, "button", "button", edge);
      }
      return;
    }
    openBubbleNow(site, el, "button", "button", edge);
  }

  function handleQuickMenuClose(
    reason: RowActionCloseReason,
    restoreFocus: boolean,
  ) {
    closeQuickMenu(reason, restoreFocus);
  }

  function handleQuickMenuSelect(item: RowActionItem) {
    closeQuickMenu("select", true);
    item.onClick?.();
  }

  function handleQuickMenuPointerEnter() {
    clearQuickCloseTimer();
    clearQuickOpenTimer();
  }

  function handleQuickMenuPointerLeave() {
    const current = quickMenuRef.current;
    if (current?.variant === "bubble" && current.source === "hover") {
      scheduleQuickHoverClose();
    }
  }

  function handleSiteContextMenu(
    event: ReactMouseEvent<HTMLElement>,
    site: ApiSiteProbeSite,
  ) {
    if (event.defaultPrevented) return;
    const target = event.target;
    if (target instanceof Element && target.closest(PROBE_QUICK_CONTEXT_EXCLUDE)) {
      return;
    }
    if (hasTextSelection()) return;
    if (hasModalDialogOpen()) return;
    const items = buildSiteActions(site);
    if (!items.some((item) => !item.disabled)) return;
    event.preventDefault();
    const rowEl = event.currentTarget;
    const active = document.activeElement;
    const returnEl =
      active instanceof HTMLElement && rowEl.contains(active) ? active : rowEl;
    suppressFocusOpenRef.current = null;
    clearQuickOpenTimer();
    showQuickMenu({
      siteId: site.id,
      site,
      variant: "context",
      source: "context-pointer",
      triggerKind: "item",
      triggerEl: rowEl,
      anchorEl: null,
      returnEl,
      point: { x: event.clientX, y: event.clientY },
      focusMode: "container",
    });
  }

  function handleSiteItemKeyDown(
    event: KeyboardEvent<HTMLElement>,
    site: ApiSiteProbeSite,
  ) {
    if (
      event.key !== "ContextMenu" &&
      !(event.shiftKey && event.key === "F10")
    ) {
      return;
    }
    const target = event.target;
    if (target instanceof Element && target.closest("textarea, [contenteditable='true']")) {
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      target.type !== "checkbox" &&
      target.type !== "radio"
    ) {
      return;
    }
    if (hasModalDialogOpen()) return;
    const items = buildSiteActions(site);
    if (!items.some((item) => !item.disabled)) return;
    event.preventDefault();
    event.stopPropagation();
    const rowEl = event.currentTarget;
    const focused =
      target instanceof HTMLElement && rowEl.contains(target) ? target : rowEl;
    const rect = focused.getBoundingClientRect();
    const viewportWidth =
      document.documentElement.clientWidth || window.innerWidth;
    const viewportHeight = window.innerHeight;
    suppressFocusOpenRef.current = null;
    clearQuickOpenTimer();
    showQuickMenu({
      siteId: site.id,
      site,
      variant: "context",
      source: "context-keyboard",
      triggerKind: "item",
      triggerEl: focused,
      anchorEl: null,
      returnEl: focused,
      point: {
        x: Math.max(10, Math.min(rect.left + 20, viewportWidth - 258)),
        y: Math.max(10, Math.min(rect.bottom + 4, viewportHeight - 10)),
      },
      focusMode: "first",
    });
  }

  function handleSiteDetailAction(site: ApiSiteProbeSite) {
    if (summaryOpen && summarySiteId === site.id) {
      handoffFromSummary(site, "detail");
      return;
    }
    setDetailSiteId(site.id);
  }

  function handleSiteRemoveAction(site: ApiSiteProbeSite) {
    if (hasActiveRun || startRun.isPending) return;
    if (summaryOpen && summarySiteId === site.id) {
      handoffFromSummary(site, "remove");
      return;
    }
    setRemoveSites([{ id: site.id, host: site.host }]);
  }

  function findSiteTrigger(siteId: number): HTMLButtonElement | null {
    const holder = document.querySelector<HTMLElement>(
      `[data-site-row][data-site-id="${siteId}"], [data-site-card][data-site-id="${siteId}"]`,
    );
    return (
      holder?.querySelector<HTMLButtonElement>(".site-probe-host-button") ?? null
    );
  }

  function openSiteSummary(
    site: ApiSiteProbeSite,
    trigger: HTMLElement | null,
  ) {
    closeQuickMenu("replace", false);
    summaryHandoffRef.current = null;
    summaryReturnRef.current = trigger ?? findSiteTrigger(site.id);
    summaryRestoreFocusRef.current = true;
    setSummarySnapshot(site);
    setSummarySiteId(site.id);
    setSummaryOpen(true);
  }

  function closeSiteSummary(reason?: SideSummaryCloseReason) {
    summaryHandoffRef.current = null;
    summaryRestoreFocusRef.current = reason !== "outside" || isNarrow;
    setSummaryOpen(false);
  }

  function handoffFromSummary(
    site: ApiSiteProbeSite,
    kind: "detail" | "remove",
  ) {
    if (kind === "remove" && (hasActiveRun || startRun.isPending)) return;
    summaryHandoffRef.current = { kind, siteId: site.id, host: site.host };
    summaryRestoreFocusRef.current = false;
    setSummaryOpen(false);
  }

  function handleSummaryExited() {
    const handoff = summaryHandoffRef.current;
    summaryHandoffRef.current = null;
    const siteId = summarySiteId;
    const stored = summaryReturnRef.current;
    const restoreFocus = summaryRestoreFocusRef.current;
    summaryRestoreFocusRef.current = true;
    summaryReturnRef.current = null;
    const fallback = siteId !== null ? findSiteTrigger(siteId) : null;
    const target =
      stored &&
      stored.isConnected &&
      stored.getClientRects().length > 0
        ? stored
        : fallback;
    setSummaryOpen(false);
    setSummarySiteId(null);
    setSummarySnapshot(null);
    if (handoff) {
      if (target && target.isConnected && target.getClientRects().length > 0) {
        suppressFocusOpenRef.current = target;
        target.focus({ preventScroll: true });
      }
      if (handoff.kind === "detail") {
        setDetailSiteId(handoff.siteId);
      } else {
        pendingRemovalIdsRef.current = null;
        setRemoveSites([{ id: handoff.siteId, host: handoff.host }]);
      }
      return;
    }
    if (!restoreFocus) return;
    window.requestAnimationFrame(() => {
      const current = siteId !== null ? findSiteTrigger(siteId) : null;
      const targetNow =
        target && target.isConnected && target.getClientRects().length > 0
          ? target
          : current ?? stored;
      if (
        targetNow &&
        targetNow.isConnected &&
        targetNow.getClientRects().length > 0
      ) {
        suppressFocusOpenRef.current = targetNow;
        targetNow.focus({ preventScroll: true });
      } else {
        document
          .querySelector<HTMLElement>("[data-focus-fallback]")
          ?.focus({ preventScroll: true });
      }
    });
  }

  function handleSiteItemClick(
    event: ReactMouseEvent<HTMLElement>,
    site: ApiSiteProbeSite,
  ) {
    if (isInteractiveProbeTarget(event.target) || hasTextSelection()) return;
    const trigger =
      event.currentTarget.querySelector<HTMLButtonElement>(
        ".site-probe-host-button",
      );
    openSiteSummary(site, trigger);
  }

  function applySortValue(value: string) {
    if (!value) {
      setSortKey(null);
      setSortDesc(false);
      return;
    }
    const desc = value.startsWith("-");
    setSortKey((desc ? value.slice(1) : value) as SortKey);
    setSortDesc(desc);
  }

  function handleViewModeChange(mode: ListViewMode) {
    closeQuickMenu("replace", false);
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    setViewMode(mode);
    setMoreOpen(false);
    setSearchPanelOpen(false);
    setDisplayOpen(false);
    conditionFilter.closePanel("outside");
  }

  function handleInlineSelectionOpenChange(next: boolean) {
    if (next) {
      closeQuickMenu("replace", false);
      setMoreOpen(false);
      setSearchPanelOpen(false);
      setDisplayOpen(false);
      setMoreSelectionOpen(false);
      conditionFilter.closePanel("outside");
    }
    setInlineSelectionOpen(next);
  }

  function handleDisplayOpenChange(next: boolean) {
    if (next) {
      closeQuickMenu("replace", false);
      setMoreOpen(false);
      setSearchPanelOpen(false);
      setInlineSelectionOpen(false);
      setMoreSelectionOpen(false);
      conditionFilter.closePanel("outside");
    }
    setDisplayOpen(next);
  }

  function handleConditionTriggerClick() {
    if (conditionFilter.open) {
      conditionFilter.closePanel("close");
      return;
    }
    closeQuickMenu("replace", false);
    setMoreOpen(false);
    setSearchPanelOpen(false);
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    setDisplayOpen(false);
    conditionFilter.openPanel();
  }

  const sortValue = sortKey ? `${sortDesc ? "-" : ""}${sortKey}` : "";
  const runsCount = runsCountQuery.data?.total ?? 0;
  const moreSummary = `显示 ${filtered.length}/${displaySites.length} 个站点${
    selected.size > 0 ? ` · 已选 ${selected.size}` : ""
  }`;
  const moreItems: ToolbarMoreSheetItem[] = [];
  if (!showInlineToolbarActions) {
    moreItems.push({
      id: "condition-filter",
      label: "条件筛选",
      icon: <Filter size={17} aria-hidden="true" />,
      description: "按字段、操作符和值组合筛选站点",
      badge: conditionCount,
      ariaLabel:
        conditionCount > 0
          ? `条件筛选，${conditionCount} 条条件已生效`
          : "条件筛选",
      onSelect: () => {
        setDisplayOpen(false);
        setInlineSelectionOpen(false);
        setMoreSelectionOpen(false);
        conditionFilter.triggerRef.current = moreTriggerRef.current;
        conditionFilter.openPanel();
      },
    });
    moreItems.push({
      id: "display-options",
      label: "显示选项",
      icon: <Columns3 size={17} aria-hidden="true" />,
      description: "列显隐、列顺序与列宽",
      ariaLabel: "显示选项",
      onSelect: () => {
        conditionFilter.closePanel("outside");
        setInlineSelectionOpen(false);
        setMoreSelectionOpen(false);
        setDisplayOpen(true);
      },
    });
    moreItems.push({
      id: "selection-scope",
      label: "选择范围",
      icon: <ListChecks size={17} aria-hidden="true" />,
      description: "全选/反选当前筛选结果或仅选当前筛选结果",
      ariaLabel: `选择范围，已选 ${selectionSummary.total} 项，当前筛选内 ${selectionSummary.filteredSelected} 项，筛选外 ${selectionSummary.outsideSelected} 项`,
      dataAttribute: "data-selection-scope-more-trigger",
      onSelect: () => {
        conditionFilter.closePanel("outside");
        setDisplayOpen(false);
        setInlineSelectionOpen(false);
        setMoreSelectionOpen(true);
      },
    });
  }
  moreItems.push({
    id: "only-issues",
    label: "仅看异常",
    icon: <AlertTriangle size={17} aria-hidden="true" />,
    description: onlyIssues
      ? "退出仅看异常，显示全部站点"
      : "只显示存在异常结论的站点",
    pressed: onlyIssues,
    ariaLabel: onlyIssues ? "仅看异常，当前已开启" : "仅看异常",
    dataAttribute: "data-site-probe-only-issues",
    onSelect: () => setOnlyIssues((value) => !value),
  });
  if (sortKey) {
    moreItems.push({
      id: "reset-sort",
      label: "重置排序",
      icon: <RotateCcw size={17} aria-hidden="true" />,
      description: "恢复站点清单默认顺序",
      ariaLabel: "重置排序",
      onSelect: () => {
        setSortKey(null);
        setSortDesc(false);
      },
    });
  }
  if (cardView && pagedSites.length > 0) {
    moreItems.push({
      id: "select-page",
      label: pageSelectionLabel,
      icon: <ListChecks size={17} aria-hidden="true" />,
      description: `当前页 ${pagedSites.length} 个站点，不影响其他页与筛选外已选`,
      ariaLabel: pageSelectionLabel,
      disabled: Boolean(pageSelectionDisabledReason),
      dataAttribute: "data-site-probe-card-select-page",
      onSelect: toggleAllPaged,
    });
  }
  moreItems.push({
    id: "refresh",
    label: "刷新",
    icon: (
      <RefreshCw
        size={17}
        className={overviewQuery.isFetching ? "spin" : undefined}
        aria-hidden="true"
      />
    ),
    description: "重新读取站点清单与拨测设置",
    ariaLabel: "刷新站点列表",
    disabled: overviewQuery.isFetching,
    dataAttribute: "data-site-probe-refresh",
    onSelect: () => void overviewQuery.refetch(),
  });
  moreItems.push({
    id: "export",
    label: "导出 CSV",
    icon: <Download size={17} aria-hidden="true" />,
    description: "导出当前筛选结果的最新结果 CSV",
    ariaLabel: "导出 CSV",
    disabled: filtered.length === 0 || !settings,
    dataAttribute: "data-site-probe-export",
    onSelect: exportCsv,
  });

  const summaryRow = summarySite ? siteRowView(summarySite) : null;
  const summaryFields: SideDrawerField[] =
    summarySite && summaryRow
      ? columns
          .filter((column) => column.key !== "host" && column.key !== "verdict")
          .map((column) => ({
            key: column.key,
            label: column.label,
            content: probeFieldContent(summarySite, summaryRow, column.key),
          }))
      : [];
  const summaryActions: RowActionItem[] = summarySite
    ? buildSiteActions(summarySite)
    : [];

  return (
    <div
      className="site-probes-page"
      data-site-probes-page
      data-view-mode={viewMode}
      style={pageStyle}
    >
      <header className="page-head site-probes-head site-probes-workspace-head">
        <div className="page-head-copy">
          <div className="eyebrow">UPTIME &amp; DNS · 独立模块</div>
          <h1>网站拨测</h1>
          <p className="page-sub">
            长期监测清单优先：维护站点、策略与独立出口，围绕清单发起手动/定时批量拨测；一次性拨测保留轮次记录，不建立持续同步。
          </p>
        </div>
        <div className="page-actions">
          <button
            type="button"
            className="button"
            onClick={() => setSettingsOpen(true)}
            disabled={!settings}
            data-site-probe-settings-trigger
          >
            <Settings2 size={15} aria-hidden="true" />
            拨测设置
          </button>
          <button
            type="button"
            className="button primary"
            onClick={() => setAddOpen(true)}
            data-site-probe-add-trigger
            data-focus-fallback
          >
            <Plus size={15} aria-hidden="true" />
            添加站点
          </button>
        </div>
      </header>

      <nav
        className="site-probe-tabs"
        role="tablist"
        aria-label="拨测工作区"
        aria-orientation="horizontal"
      >
        <button
          type="button"
          role="tab"
          id="site-probe-tab-sites"
          aria-selected={activeTab === "sites"}
          aria-controls="site-probe-panel-sites"
          tabIndex={activeTab === "sites" ? 0 : -1}
          className={`site-probe-tab ${activeTab === "sites" ? "active" : ""}`}
          onClick={() => selectTab("sites")}
          onKeyDown={(event) => handleTabKeyDown(event, "sites")}
          data-site-probe-tab="sites"
        >
          <Radar size={15} aria-hidden="true" />
          站点清单
        </button>
        <button
          type="button"
          role="tab"
          id="site-probe-tab-runs"
          aria-selected={activeTab === "runs"}
          aria-controls="site-probe-panel-runs"
          tabIndex={activeTab === "runs" ? 0 : -1}
          className={`site-probe-tab ${activeTab === "runs" ? "active" : ""}`}
          onClick={() => selectTab("runs")}
          onKeyDown={(event) => handleTabKeyDown(event, "runs")}
          data-site-probe-tab="runs"
        >
          <History size={15} aria-hidden="true" />
          拨测记录
          {runsCount > 0 && (
            <span className="site-probe-tab-count">{runsCount}</span>
          )}
        </button>
        <button
          type="button"
          role="tab"
          id="site-probe-tab-analytics"
          aria-selected={activeTab === "analytics"}
          aria-controls="site-probe-panel-analytics"
          tabIndex={activeTab === "analytics" ? 0 : -1}
          className={`site-probe-tab ${activeTab === "analytics" ? "active" : ""}`}
          onClick={() => selectTab("analytics")}
          onKeyDown={(event) => handleTabKeyDown(event, "analytics")}
          data-site-probe-tab="analytics"
        >
          <ChartLine size={15} aria-hidden="true" />
          历史分析
        </button>
        <button
          type="button"
          role="tab"
          id="site-probe-tab-egress"
          aria-selected={activeTab === "egress"}
          aria-controls="site-probe-panel-egress"
          tabIndex={activeTab === "egress" ? 0 : -1}
          className={`site-probe-tab ${activeTab === "egress" ? "active" : ""}`}
          onClick={() => selectTab("egress")}
          onKeyDown={(event) => handleTabKeyDown(event, "egress")}
          data-site-probe-tab="egress"
        >
          <ShieldCheck size={15} aria-hidden="true" />
          出口配置
        </button>
      </nav>

      {overviewQuery.isError && overview && (
        <div className="error-inline site-probe-error-inline" role="alert">
          <span>
            刷新列表失败，显示上次结果：{apiErrorText(overviewQuery.error)}
          </span>
          <button
            type="button"
            className="link-button"
            onClick={() => void overviewQuery.refetch()}
            disabled={overviewQuery.isFetching}
          >
            {overviewQuery.isFetching ? "重试中…" : "重试"}
          </button>
        </div>
      )}

      {activeTab === "sites" && (
        <div
          id="site-probe-panel-sites"
          role="tabpanel"
          aria-labelledby="site-probe-tab-sites"
          className="site-probe-tab-panel"
        >
          {overview && (
            <section
              className={`site-probe-overview ${
                liveOverviewState ? "is-live" : ""
              }`}
              aria-label="拨测摘要"
              data-site-probe-overview
              data-overview-live={liveOverviewState?.mode}
              data-overview-live-status={liveOverviewState?.status}
            >
              {panelRun && (
                <RunProgressPanel
                  run={panelRun}
                  runError={runErrorText}
                  retrying={retryRunMutation.isPending}
                  canceling={cancelRun.isPending}
                  onCancel={() => void handleCancelRun()}
                  onRetryQuery={() => void runQuery.refetch()}
                  onDismiss={dismissRunPanel}
                  onViewRecord={() =>
                    setRunDialog({
                      runId: panelRun.run_id,
                      initialRun: panelRun,
                    })
                  }
                  onRetryRun={() => void handleRetryRun(panelRun)}
                />
              )}
              <div className="site-probe-overview-top">
                <SiteProbeScheduleCard
                  settings={overview.settings}
                  latestRun={overview.latest_run}
                  activeStartedAt={
                    activeBatchRun?.started_at ||
                    activeSingles[0]?.started_at ||
                    ""
                  }
                  busy={scheduleBusy}
                  error={scheduleError}
                  onToggle={(nextEnabled) =>
                    void handleScheduleToggle(nextEnabled)
                  }
                  liveBadge={
                    liveOverviewState ? (
                      <span
                        className={`site-probe-live-badge is-${liveOverviewState.mode}`}
                        data-site-probe-live={liveOverviewState.mode}
                        data-live-status={liveOverviewState.status}
                        title={LIVE_OVERVIEW_HINT}
                      >
                        <span
                          className="site-probe-live-dot"
                          aria-hidden="true"
                        />
                        {liveOverviewState.label}
                      </span>
                    ) : null
                  }
                  runAllAction={
                    <button
                      type="button"
                      className="button primary"
                      onClick={() => void startAll()}
                      disabled={allLaunchDisabled}
                      aria-busy={startRun.isPending || undefined}
                      title={allLaunchTitle}
                      data-site-probe-run-all
                    >
                      {startRun.isPending ? (
                        <Loader2
                          size={15}
                          className="spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Play size={14} aria-hidden="true" />
                      )}
                      {startRun.isPending ? "启动中…" : "立即拨测全部启用"}
                    </button>
                  }
                />
              </div>
              {singleLiveSummary.total > 0 && (
                <section
                  className="site-probe-single-live"
                  data-site-probe-single-live
                  aria-label="单站拨测实时进度"
                >
                  <SiteProbeRunLiveMetrics
                    summary={singleLiveSummary}
                    label={`单站拨测实时（${activeSingleLiveRuns.length} 项）`}
                    variant="single"
                  />
                </section>
              )}
              <div
                className="site-probe-metrics-head"
                data-site-probe-kpi-head
                title={LIVE_OVERVIEW_HINT}
              >
                <span className="site-probe-metrics-title">站点最近结论</span>
                <span className="site-probe-metrics-note">
                  按最近一次已完成结果统计；本轮未完成站点沿用上次结论
                </span>
              </div>
              <div
                className="site-probe-metrics"
                title={LIVE_OVERVIEW_HINT}
                data-site-probe-metrics
              >
                <button
                  type="button"
                  className="site-probe-metric is-filter"
                  aria-pressed={verdictFilter === "all" && !onlyIssues}
                  title="显示全部站点"
                  onClick={handleOverviewTotalClick}
                  data-site-probe-metric="total"
                >
                  <span>全部站点</span>
                  <strong>{displayCounts.total}</strong>
                </button>
                <div
                  className="site-probe-metric"
                  data-site-probe-metric="enabled"
                >
                  <span>已启用</span>
                  <strong>{displayCounts.enabled}</strong>
                </div>
                <button
                  type="button"
                  className="site-probe-metric is-issues is-filter"
                  aria-pressed={onlyIssues}
                  title={onlyIssues ? "取消仅看异常站点" : "仅看异常站点"}
                  onClick={handleOverviewIssuesClick}
                  data-site-probe-metric="issues"
                >
                  <span>需要关注</span>
                  <strong>{issueCount}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-filter"
                  aria-pressed={verdictFilter === "untested"}
                  title="筛选未拨测站点"
                  onClick={() => handleOverviewVerdictClick("untested")}
                  data-site-probe-metric="untested"
                >
                  <span>未拨测</span>
                  <strong>{displayCounts.untested}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-ok is-filter"
                  aria-pressed={verdictFilter === "ok"}
                  title="筛选正常站点"
                  onClick={() => handleOverviewVerdictClick("ok")}
                  data-site-probe-metric="ok"
                >
                  <span>正常</span>
                  <strong>{displayCounts.verdicts.ok}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-suspected is-filter"
                  aria-pressed={verdictFilter === "suspected_suspended"}
                  title="筛选疑似停止解析站点"
                  onClick={() =>
                    handleOverviewVerdictClick("suspected_suspended")
                  }
                  data-site-probe-metric="suspected_suspended"
                >
                  <span>疑似停止解析</span>
                  <strong>{displayCounts.verdicts.suspected_suspended}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-dns-error is-filter"
                  aria-pressed={verdictFilter === "dns_error"}
                  title="筛选解析异常站点"
                  onClick={() => handleOverviewVerdictClick("dns_error")}
                  data-site-probe-metric="dns_error"
                >
                  <span>解析异常</span>
                  <strong>{displayCounts.verdicts.dns_error}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-web-unreachable is-filter"
                  aria-pressed={verdictFilter === "web_unreachable"}
                  title="筛选无法访问站点"
                  onClick={() => handleOverviewVerdictClick("web_unreachable")}
                  data-site-probe-metric="web_unreachable"
                >
                  <span>无法访问</span>
                  <strong>{displayCounts.verdicts.web_unreachable}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-http-status-error is-filter"
                  aria-pressed={verdictFilter === "http_status_error"}
                  title="筛选 HTTP 状态异常站点"
                  onClick={() => handleOverviewVerdictClick("http_status_error")}
                  data-site-probe-metric="http_status_error"
                >
                  <span>HTTP 状态异常</span>
                  <strong>{displayCounts.verdicts.http_status_error}</strong>
                </button>
                <button
                  type="button"
                  className="site-probe-metric is-probe-error is-filter"
                  aria-pressed={verdictFilter === "probe_error"}
                  title="筛选探测失败站点"
                  onClick={() => handleOverviewVerdictClick("probe_error")}
                  data-site-probe-metric="probe_error"
                >
                  <span>探测失败</span>
                  <strong>{displayCounts.verdicts.probe_error}</strong>
                </button>
              </div>
              <div
                className="site-probe-status-lines"
                data-site-probe-status-lines
                data-status-scope={panelRun ? "run" : "default"}
                title={
                  panelRun
                    ? "本轮冻结参数；修改拨测设置只影响之后发起的轮次"
                    : undefined
                }
              >
                {panelRun ? (
                  <>
                    <span>
                      本轮出口：{siteProbeEgressLabel(panelRun.egress_mode)}
                      {panelRun.egress_override !== "inherit"
                        ? ` · ${siteProbeEgressOverrideFieldLabel(
                            panelRun.egress_override,
                          )}`
                        : ""}
                    </span>
                    <span>
                      本轮探测方式：
                      {siteProbeModeLabel(panelRun.probe_mode)}
                    </span>
                    <span>
                      本轮判定标准：
                      {siteProbeOkStandardLabel(panelRun.ok_standard)}
                    </span>
                    <span>本轮并发：{panelRun.concurrency ?? 4}</span>
                    <span>
                      单站并发：
                      {overview.settings.single_probe_concurrency ?? 4}
                    </span>
                    <span>
                      本轮 DoH：{siteProbeDohLabel(panelRun.doh_provider)}
                    </span>
                  </>
                ) : (
                  <>
                    <span
                      className={
                        overview.settings.egress_mode === "proxy" &&
                        !overview.settings.proxy.active
                          ? "is-warn"
                          : undefined
                      }
                    >
                      默认出口：
                      {overview.settings.egress_mode === "proxy"
                        ? overview.settings.proxy.active
                          ? `走拨测代理池（${overview.settings.proxy.enabled_count}/${overview.settings.proxy.total} 启用）`
                          : "走拨测代理池（当前不可用）"
                        : "直连"}
                    </span>
                    <span>
                      默认探测方式：
                      {siteProbeModeLabel(overview.settings.probe_mode)}
                    </span>
                    <span>
                      默认判定标准：
                      {siteProbeOkStandardLabel(overview.settings.ok_standard)}
                    </span>
                    <span>
                      每轮并发：
                      {overview.settings.probe_concurrency ?? 32}
                    </span>
                    <span>
                      单站并发：
                      {overview.settings.single_probe_concurrency ?? 4}
                    </span>
                    <span>
                      DoH 主解析器：
                      {siteProbeDohLabel(overview.settings.doh_provider)}
                    </span>
                  </>
                )}
                {overview.latest_run && (
                  <span>
                    最近轮次：
                    {siteProbeTriggerLabel(overview.latest_run.trigger)} ·{" "}
                    {siteProbeRunStatusLabel(overview.latest_run.status)} ·{" "}
                    {formatSiteProbeTime(
                      overview.latest_run.finished_at ||
                        overview.latest_run.started_at,
                    )}{" "}
                    · {overview.latest_run.total} 项
                    {overview.latest_run.retryable_count > 0
                      ? ` · 可重试 ${overview.latest_run.retryable_count}`
                      : ""}
                  </span>
                )}
              </div>
            </section>
          )}

          <section
            className="panel wide zones-panel records-panel site-probes-panel"
            aria-busy={
              overviewQuery.isFetching && !overview ? true : undefined
            }
            aria-label="站点清单"
          >
            <div
              ref={toolbarRef}
              className={`zones-toolbar zones-toolbar-single site-probe-toolbar${
                isNarrow ? " zones-toolbar-narrow" : ""
              }`}
              data-toolbar-tier={effectiveToolbarTier}
            >
              {isNarrow ? (
                <button
                  ref={searchTriggerRef}
                  type="button"
                  className="button ghost zones-search-trigger"
                  aria-label={
                    search ? "搜索站点，已有搜索条件" : "搜索站点"
                  }
                  aria-haspopup="dialog"
                  aria-expanded={searchPanelOpen}
                  aria-controls={
                    searchPanelOpen ? PROBE_SEARCH_SHEET_ID : undefined
                  }
                  title={
                    search ? `搜索站点（当前：${search}）` : "搜索站点"
                  }
                  data-active={search ? "true" : undefined}
                  data-site-probe-search-trigger
                  onClick={() => {
                    if (searchPanelOpen) {
                      setSearchPanelOpen(false);
                      return;
                    }
                    setMoreOpen(false);
                    setDisplayOpen(false);
                    setInlineSelectionOpen(false);
                    setMoreSelectionOpen(false);
                    conditionFilter.closePanel("outside");
                    setSearchPanelOpen(true);
                  }}
                >
                  <Search size={15} aria-hidden="true" />
                </button>
              ) : (
                <label className="zones-search">
                  <span className="sr-only">搜索站点</span>
                  <span className="zones-search-input">
                    <Search size={14} aria-hidden="true" />
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="过滤主机名、备注或来源"
                      aria-label="搜索站点"
                      autoComplete="off"
                      spellCheck={false}
                    />
                    {search && (
                      <button
                        type="button"
                        className="zones-search-clear"
                        onClick={() => setSearch("")}
                        aria-label="清空搜索"
                        title="清空搜索"
                      >
                        <X size={13} aria-hidden="true" />
                      </button>
                    )}
                  </span>
                </label>
              )}
              {showInlineToolbarActions ? (
                <>
                  <FilterConditionsTrigger
                    buttonRef={conditionFilter.triggerRef}
                    open={conditionFilter.open}
                    count={conditionCount}
                    onClick={handleConditionTriggerClick}
                    className="button ghost zones-toolbar-action toolbar-inline-action"
                  />
                  <TableDisplayControl
                    prefs={prefs}
                    columns={PROBE_COLUMNS}
                    optionalColumns={OPTIONAL_PROBE_COLUMNS}
                    fit={fit}
                    fitUnavailableReason={columnFitUnavailableReason}
                    className="button ghost zones-toolbar-action toolbar-inline-action"
                    open={displayOpen}
                    onOpenChange={handleDisplayOpenChange}
                  />
                  <SelectionScopeControl
                    summary={selectionSummary}
                    actions={selectionScopeActions}
                    open={inlineSelectionOpen}
                    onOpenChange={handleInlineSelectionOpenChange}
                    className="button ghost zones-toolbar-action toolbar-inline-action"
                  />
                </>
              ) : null}
              {showInlineViewSwitch ? (
                <ViewModeToggle
                  value={viewMode}
                  onChange={handleViewModeChange}
                  className="toolbar-inline-view-switch site-probe-view-switch"
                />
              ) : null}
              <span className="zones-toolbar-spacer" />
              <span className="sr-only" role="status" aria-live="polite">
                {drag.liveMessage}
              </span>
              <ToolbarMoreSheet
                open={moreOpen}
                onOpenChange={setMoreOpen}
                triggerRef={moreTriggerRef}
                title="更多操作"
                summary={moreSummary}
                onBeforeOpen={() => {
                  setSearchPanelOpen(false);
                  setDisplayOpen(false);
                  setInlineSelectionOpen(false);
                  setMoreSelectionOpen(false);
                  conditionFilter.closePanel("outside");
                }}
                items={moreItems}
              >
                {cardView ? (
                  <CardListOptions
                    sortValue={sortValue}
                    sortOptions={SORT_OPTIONS}
                    onSortChange={(value) => {
                      applySortValue(value);
                      setMoreOpen(false);
                    }}
                    cardDisplayMode={cardDisplayMode}
                    onCardDisplayModeChange={(mode) => {
                      setCardDisplayMode(mode);
                      setMoreOpen(false);
                    }}
                  />
                ) : (
                  <div className="toolbar-sheet-section">
                    <label
                      className="toolbar-sheet-section-label"
                      htmlFor="site-probe-more-sort"
                    >
                      排序
                    </label>
                    <select
                      id="site-probe-more-sort"
                      className="toolbar-sheet-select"
                      aria-label="排序"
                      value={sortValue}
                      onChange={(event) => {
                        applySortValue(event.target.value);
                        setMoreOpen(false);
                      }}
                    >
                      {SORT_OPTIONS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                {!showInlineViewSwitch ? (
                  <div className="toolbar-sheet-section">
                    <span className="toolbar-sheet-section-label">
                      列表视图
                    </span>
                    <ViewModeToggle
                      value={viewMode}
                      onChange={handleViewModeChange}
                      className="toolbar-sheet-view-switch site-probe-view-switch"
                    />
                  </div>
                ) : null}
              </ToolbarMoreSheet>
              {!showInlineToolbarActions ? (
                <>
                  <TableDisplayControl
                    prefs={prefs}
                    columns={PROBE_COLUMNS}
                    optionalColumns={OPTIONAL_PROBE_COLUMNS}
                    fit={fit}
                    fitUnavailableReason={columnFitUnavailableReason}
                    open={displayOpen}
                    onOpenChange={setDisplayOpen}
                    anchorRef={moreTriggerRef}
                    hideTrigger
                  />
                  <SelectionScopeControl
                    summary={selectionSummary}
                    actions={selectionScopeActions}
                    open={moreSelectionOpen}
                    onOpenChange={setMoreSelectionOpen}
                    anchorRef={moreTriggerRef}
                    restoreFocusRef={moreTriggerRef}
                    hideTrigger
                  />
                </>
              ) : null}
            </div>

            {isNarrow && searchPanelOpen ? (
              <BottomSheetDialog
                id={PROBE_SEARCH_SHEET_ID}
                title="搜索站点"
                closeLabel="关闭搜索"
                className="zones-search-sheet site-probe-search-sheet"
                initialFocusRef={searchInputRef}
                onClose={() => setSearchPanelOpen(false)}
                footer={
                  <>
                    <button
                      type="button"
                      className="button ghost"
                      disabled={!search}
                      onClick={() => {
                        setSearch("");
                        searchInputRef.current?.focus();
                      }}
                    >
                      清除搜索
                    </button>
                    <button
                      type="button"
                      className="button primary"
                      onClick={() => setSearchPanelOpen(false)}
                    >
                      完成
                    </button>
                  </>
                }
              >
                <p className="toolbar-sheet-hint">
                  输入主机名、备注或来源关键字，结果会随输入即时更新并保留为搜索条件。
                </p>
                <label className="zones-search zones-search-sheet-field">
                  <span className="sr-only">搜索站点</span>
                  <span className="zones-search-input">
                    <Search size={14} aria-hidden="true" />
                    <input
                      ref={searchInputRef}
                      type="search"
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="过滤主机名、备注或来源"
                      aria-label="搜索站点"
                      autoComplete="off"
                      spellCheck={false}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter") return;
                        event.preventDefault();
                        setSearchPanelOpen(false);
                      }}
                    />
                    {search ? (
                      <button
                        type="button"
                        className="zones-search-clear"
                        aria-label="清空搜索"
                        title="清空搜索"
                        onClick={() => {
                          setSearch("");
                          searchInputRef.current?.focus();
                        }}
                      >
                        <X size={13} aria-hidden="true" />
                      </button>
                    ) : null}
                  </span>
                </label>
              </BottomSheetDialog>
            ) : null}

            {showActiveFilterBar && (
              <ActiveFilterBar
                chips={activeFilterChips}
                summary={`筛选后 ${filtered.length} / 全部 ${displaySites.length} 个站点`}
                onClearAll={clearFilters}
              >
                {conditionCount > 0 && (
                  <FilterConditionChips
                    state={normalizedConditions}
                    spec={SITE_PROBE_CONDITION_SPEC}
                    onEdit={(index) => {
                      if (!showInlineToolbarActions) {
                        conditionFilter.triggerRef.current =
                          moreTriggerRef.current;
                      }
                      conditionFilter.openPanel(index);
                    }}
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
                spec={SITE_PROBE_CONDITION_SPEC}
                draft={conditionFilter.draft}
                appliedCount={conditionCount}
                focusConditionId={conditionFilter.focusConditionId}
                onChange={conditionFilter.setDraft}
                onApply={conditionFilter.apply}
                onClearAll={conditionFilter.clearAll}
                onClose={conditionFilter.closePanel}
              />
            )}

            {overviewQuery.isPending && !overview ? (
              <ProbeLoadingSkeleton viewMode={viewMode} />
            ) : overviewQuery.isError && !overview ? (
              <div className="empty-state">
                <p className="empty-title">拨测站点读取失败</p>
                <p className="empty-copy">{apiErrorText(overviewQuery.error)}</p>
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => void overviewQuery.refetch()}
                  disabled={overviewQuery.isFetching}
                >
                  <RefreshCw size={14} aria-hidden="true" />
                  重试
                </button>
              </div>
            ) : displaySites.length === 0 ? (
              <div className="empty-state">
                <Radar size={26} aria-hidden="true" />
                <p className="empty-title">还没有拨测站点</p>
                <p className="empty-copy">
                  从 Cloudflare 域名管理页发送到拨测，或手动粘贴域名创建长期监测清单；添加后可手动拨测、查看历史或开启定时拨测。
                </p>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => setAddOpen(true)}
                >
                  <Plus size={15} aria-hidden="true" /> 添加站点
                </button>
              </div>
            ) : filtered.length === 0 ? (
              <div className="empty-state">
                <p className="empty-title">没有匹配站点</p>
                <p className="empty-copy">
                  调整搜索关键字、结论筛选、条件筛选或仅看异常条件。
                </p>
                <button
                  type="button"
                  className="button ghost"
                  onClick={clearFilters}
                >
                  <RotateCcw size={14} aria-hidden="true" />
                  清除全部筛选
                </button>
              </div>
            ) : viewMode === "table" ? (
              <>
                <div
                  className="table-wrap zones-table-wrap site-probe-table-wrap"
                  role="region"
                  aria-label="拨测站点列表"
                  tabIndex={0}
                >
                  <table
                    ref={tableRef}
                    className="records-table zones-table site-probe-table"
                    style={{ minWidth: tableWidth }}
                  >
                    <caption className="sr-only">
                      网站拨测站点列表。拖动表头整格调整列顺序；拖动表头右缘的短分隔线或聚焦后使用方向键调整列宽；打开“显示选项”管理显示列、列顺序与列宽。
                    </caption>
                    <ResizableColgroup
                      columns={columns}
                      widths={prefs.prefs.widths}
                      leadingWidth={CHECK_W}
                      trailingWidth={ACTION_W}
                    />
                    <DataTableHead
                      columns={columns}
                      sortKey={sortKey}
                      sortDesc={sortDesc}
                      onSort={(key) => {
                        if (
                          key === "host" ||
                          key === "verdict" ||
                          key === "failures" ||
                          key === "last_checked"
                        ) {
                          changeSort(key);
                        }
                      }}
                      prefs={prefs}
                      onPreviewWidth={previewWidth}
                      onAutoFitColumn={fit.fitColumn}
                      drag={drag}
                      selection={{
                        allSelected: allPagedSelected,
                        partiallySelected: somePagedSelected,
                        disabled: Boolean(pageSelectionDisabledReason),
                        disabledReason:
                          pageSelectionDisabledReason ?? undefined,
                        busy: batchBusy,
                        onToggleAll: toggleAllPaged,
                        label: pageSelectionLabel,
                      }}
                    />
                    <tbody>
                      {pagedSites.map((site) => {
                        const selectedRow = selected.has(site.id);
                        const inspected = summarySiteId === site.id;
                        const quickOpen = quickMenu?.siteId === site.id;
                        const row = siteRowView(site);
                        return (
                          <tr
                            key={site.id}
                            className={
                              [
                                selectedRow ? "selected" : "",
                                inspected ? "site-probe-row-active" : "",
                                quickOpen ? "site-probe-quick-open" : "",
                              ]
                                .filter(Boolean)
                                .join(" ") || undefined
                            }
                            tabIndex={-1}
                            data-site-row={site.host}
                            data-site-id={site.id}
                            data-site-verdict={row.resultVerdict}
                            data-site-status={row.status.key}
                            data-active={inspected ? "true" : undefined}
                            data-quick-open={quickOpen ? "true" : undefined}
                            onClick={(event) =>
                              handleSiteItemClick(event, site)
                            }
                            onContextMenu={(event) =>
                              handleSiteContextMenu(event, site)
                            }
                            onKeyDown={(event) =>
                              handleSiteItemKeyDown(event, site)
                            }
                          >
                            <td className="check-cell">
                              <label className="checkbox-hit">
                                <input
                                  type="checkbox"
                                  checked={selectedRow}
                                  onChange={() => toggleSite(site.id)}
                                  aria-label={`选择 ${site.host}`}
                                />
                              </label>
                            </td>
                            {columns.map((column) => {
                              switch (column.key) {
                                case "host":
                                  return (
                                    <td key={column.key}>
                                      <div className="site-probe-host-cell">
                                        <span className="site-probe-host-row">
                                          {siteHostButton(site, inspected)}
                                          <a
                                            className="site-probe-open-site-link"
                                            href={`https://${site.host}/`}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            title="在浏览器新标签页打开网站（不作为检测项）"
                                            aria-label={`打开网站 ${site.host}（新标签页）`}
                                            data-site-probe-open-site={site.host}
                                          >
                                            <ExternalLink
                                              size={13}
                                              aria-hidden="true"
                                            />
                                          </a>
                                        </span>
                                      </div>
                                    </td>
                                  );
                                case "verdict":
                                  return (
                                    <td key={column.key}>
                                      <div className="site-probe-verdict-cell">
                                        <SiteProbeStatusBadge
                                          tone={row.status.tone}
                                          label={row.status.label}
                                          title={row.status.title}
                                        />
                                      </div>
                                    </td>
                                  );
                                case "reason":
                                  return (
                                    <td key={column.key} title={row.reasonTitle}>
                                      <span
                                        className={`site-probe-value ${
                                          row.result ? "" : "is-muted"
                                        }`}
                                      >
                                        {row.reasonText}
                                      </span>
                                    </td>
                                  );
                                case "dns":
                                  return (
                                    <td
                                      key={column.key}
                                      title={
                                        row.result
                                          ? siteProbeDnsDetail(row.result.dns)
                                          : row.pendingTitle
                                      }
                                    >
                                      <span
                                        className={
                                          row.result?.dns.status === "ok"
                                            ? "site-probe-value"
                                            : "site-probe-value is-muted"
                                        }
                                      >
                                        {row.result
                                          ? siteProbeDnsSummary(row.result.dns)
                                          : "—"}
                                      </span>
                                    </td>
                                  );
                                case "robots":
                                  return (
                                    <td
                                      key={column.key}
                                      title={
                                        row.result
                                          ? `当前生效探测路径：${row.effectivePath}${
                                              row.result.probe_path &&
                                              row.result.probe_path !==
                                                row.effectivePath
                                                ? `；最近探测路径：${row.result.probe_path}`
                                                : ""
                                            }\n${siteProbeHttpDetail(
                                              row.result.robots,
                                            )}`
                                          : row.pendingTitle
                                      }
                                    >
                                      <span
                                        className={`site-probe-value ${
                                          row.result
                                            ? row.result.robots.reachable
                                              ? row.result.robots
                                                  .status_code !== null &&
                                                row.result.robots
                                                  .status_code >= 500
                                                ? "is-warn"
                                                : ""
                                              : row.result.robots.skipped
                                                ? "is-muted"
                                                : "is-warn"
                                            : "is-muted"
                                        }`}
                                      >
                                        {row.result
                                          ? siteProbeHttpSummary(
                                              row.result.robots,
                                            )
                                          : "—"}
                                      </span>
                                    </td>
                                  );
                                case "home":
                                  return (
                                    <td
                                      key={column.key}
                                      className={`site-probe-home-cell ${
                                        row.result
                                          ? siteProbeHomeTone(row.result.home)
                                          : "muted"
                                      }`}
                                      title={
                                        row.result
                                          ? siteProbeHttpDetail(row.result.home)
                                          : row.pendingTitle
                                      }
                                    >
                                      <span className="site-probe-value">
                                        {row.result
                                          ? siteProbeHttpSummary(
                                              row.result.home,
                                            )
                                          : "—"}
                                      </span>
                                    </td>
                                  );
                                case "elapsed":
                                  return (
                                    <td
                                      key={column.key}
                                      title={
                                        row.result
                                          ? siteProbeTimingBreakdown(
                                              row.result,
                                            )
                                          : row.pendingTitle
                                      }
                                    >
                                      <span
                                        className={`site-probe-value ${
                                          row.result ? "" : "is-muted"
                                        }`}
                                      >
                                        {row.result
                                          ? siteProbeTotalElapsedLabel(
                                              row.result,
                                            )
                                          : "—"}
                                      </span>
                                    </td>
                                  );
                                case "egress":
                                  return (
                                    <td
                                      key={column.key}
                                      title={row.egressTitle}
                                    >
                                      <span className="site-probe-value">
                                        {siteProbeEgressLabel(
                                          row.effectiveEgress,
                                        )}
                                      </span>
                                    </td>
                                  );
                                case "mode":
                                  return (
                                    <td key={column.key} title={row.modeTitle}>
                                      <span className="site-probe-value">
                                        {siteProbeModeLabel(
                                          row.effectiveProbeMode,
                                        )}
                                      </span>
                                    </td>
                                  );
                                case "standard":
                                  return (
                                    <td
                                      key={column.key}
                                      title={row.standardTitle}
                                    >
                                      <span className="site-probe-value">
                                        {siteProbeOkStandardLabel(
                                          row.effectiveOkStandard,
                                        )}
                                      </span>
                                    </td>
                                  );
                                case "failures":
                                  return (
                                    <td key={column.key}>
                                      <span
                                        className={`site-probe-value ${
                                          site.consecutive_failures > 0
                                            ? "site-probe-failure-count is-bad"
                                            : "site-probe-failure-count"
                                        }`}
                                      >
                                        {site.consecutive_failures > 0
                                          ? `连续异常 ${site.consecutive_failures} 次`
                                          : "无连续异常"}
                                      </span>
                                    </td>
                                  );
                                case "last_checked":
                                  return (
                                    <td
                                      key={column.key}
                                      title={row.lastCheckedTitle}
                                    >
                                      <span
                                        className={`site-probe-value ${
                                          row.lastCheckedLabel === "尚未拨测"
                                            ? "is-muted"
                                            : ""
                                        }`}
                                      >
                                        {row.lastCheckedLabel}
                                      </span>
                                    </td>
                                  );
                                case "enabled":
                                  return (
                                    <td key={column.key}>
                                      {site.enabled ? (
                                        <span className="site-probe-value">
                                          启用
                                        </span>
                                      ) : (
                                        <span className="site-probe-state-tag is-paused">
                                          已暂停
                                        </span>
                                      )}
                                    </td>
                                  );
                                case "source":
                                  return (
                                    <td
                                      key={column.key}
                                      title={row.sourceLabel}
                                    >
                                      <span className="site-probe-value">
                                        {row.sourceLabel}
                                      </span>
                                    </td>
                                  );
                                case "note":
                                  return (
                                    <td
                                      key={column.key}
                                      title={site.note || "无备注"}
                                    >
                                      <span
                                        className={`site-probe-value ${
                                          site.note ? "" : "is-muted"
                                        }`}
                                      >
                                        {site.note || "—"}
                                      </span>
                                    </td>
                                  );
                                default:
                                  return null;
                              }
                            })}
                            <td className="filler-cell" aria-hidden="true" />
                            <td className="sticky-action zone-action-cell">
                              {quickTrigger(site)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <div
                className="zones-card-grid site-probe-cards"
                data-card-display-mode={cardDisplayMode}
              >
                {pagedSites.map((site) => {
                  const selectedRow = selected.has(site.id);
                  const inspected = summarySiteId === site.id;
                  const quickOpen = quickMenu?.siteId === site.id;
                  const row = siteRowView(site);
                  const detailed = cardDisplayMode === "detailed";
                  const compactFields = columns
                    .filter(
                      (column) =>
                        column.key === "reason" ||
                        column.key === "last_checked",
                    )
                    .map((column) => ({
                      key: column.key,
                      label: column.label,
                      content: probeFieldContent(site, row, column.key),
                    }));
                  const detailedFields = [
                    ...PROBE_COLUMNS.filter(
                      (column) => column.key !== "host",
                    ).map((column) => ({
                      key: column.key,
                      label: column.label,
                      content: probeFieldContent(site, row, column.key),
                    })),
                    {
                      key: "rawStatus",
                      label: "原始状态",
                      content: (
                        <code className="zone-raw-status">
                          {row.status.key}
                        </code>
                      ),
                    },
                  ];
                  const cardFields = detailed ? detailedFields : compactFields;
                  return (
                    <article
                      key={site.id}
                      className={[
                        "zone-card",
                        selectedRow ? "selected" : "",
                        inspected ? "zone-card-active" : "",
                        quickOpen ? "site-probe-quick-open" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      tabIndex={-1}
                      data-site-card={site.host}
                      data-site-id={site.id}
                      data-site-verdict={row.resultVerdict}
                      data-site-status={row.status.key}
                      data-active={inspected ? "true" : undefined}
                      data-quick-open={quickOpen ? "true" : undefined}
                      data-display-mode={cardDisplayMode}
                      onClick={(event) => handleSiteItemClick(event, site)}
                      onContextMenu={(event) =>
                        handleSiteContextMenu(event, site)
                      }
                      onKeyDown={(event) =>
                        handleSiteItemKeyDown(event, site)
                      }
                    >
                      <div className="zone-card-head">
                        <label className="checkbox-hit">
                          <input
                            type="checkbox"
                            checked={selectedRow}
                            onChange={() => toggleSite(site.id)}
                            aria-label={`选择 ${site.host}`}
                          />
                        </label>
                        {siteHostButton(site, inspected)}
                        <a
                          className="site-probe-open-site-link"
                          href={`https://${site.host}/`}
                          target="_blank"
                          rel="noopener noreferrer"
                          title="在浏览器新标签页打开网站（不作为检测项）"
                          aria-label={`打开网站 ${site.host}（新标签页）`}
                          data-site-probe-open-site={site.host}
                        >
                          <ExternalLink size={13} aria-hidden="true" />
                        </a>
                        {visibleColumnKeys.has("verdict") && (
                          <SiteProbeStatusBadge
                            tone={row.status.tone}
                            label={row.status.label}
                            title={row.status.title}
                          />
                        )}
                        {quickTrigger(site)}
                      </div>
                      {cardFields.length > 0 ? (
                        <dl className="zones-card-fields">
                          {cardFields.map((field) => (
                            <Fragment key={field.key}>
                              <dt data-card-field={field.key}>
                                {field.label}
                              </dt>
                              <dd data-card-field={field.key}>
                                {field.content}
                              </dd>
                            </Fragment>
                          ))}
                        </dl>
                      ) : null}
                      {!detailed ? (
                        <button
                          type="button"
                          className="zone-card-expand"
                          aria-haspopup="dialog"
                          aria-expanded={inspected || undefined}
                          onClick={(event) => {
                            event.stopPropagation();
                            openSiteSummary(site, event.currentTarget);
                          }}
                        >
                          <span>更多字段与操作</span>
                          <ChevronRight size={14} aria-hidden="true" />
                        </button>
                      ) : null}
                    </article>
                  );
                })}
              </div>
            )}

            {displaySites.length > 0 && filtered.length > 0 && (
              <TableFooter
                className="records-footer zones-pagination site-probe-footer"
                footerRef={setFooterRef}
                sticky={viewMode === "table"}
                summary={
                  <>
                    第 {pageStart}–{pageEnd} 条，共 {filtered.length} 条
                    {hasActiveFilters
                      ? `（筛选前 ${displaySites.length} 条）`
                      : ""}
                    {" · "}站点结果保留 30 天，轮次快照独立保留
                  </>
                }
                pageSize={{
                  value: perPage,
                  options: TABLE_PAGE_SIZES,
                  onChange: setPerPage,
                }}
                pagination={
                  <TablePagination
                    page={currentPage}
                    totalPages={pageCount}
                    onPageChange={setPage}
                    label="拨测站点分页"
                  />
                }
              />
            )}
          </section>
        </div>
      )}

      {activeTab === "runs" && (
        <div
          id="site-probe-panel-runs"
          role="tabpanel"
          aria-labelledby="site-probe-tab-runs"
          className="site-probe-tab-panel"
        >
          <SiteProbeRunsPanel
            activeRun={activeOverview}
            refreshingSignal={runsRefreshSignal}
            onShowActive={() => selectTab("sites")}
            onOpenRun={(run) =>
              setRunDialog({ runId: run.run_id, initialRun: null })
            }
            onRetry={(run) => handleRetryRun(run)}
          />
        </div>
      )}

      {activeTab === "analytics" && (
        <div
          id="site-probe-panel-analytics"
          role="tabpanel"
          aria-labelledby="site-probe-tab-analytics"
          className="site-probe-tab-panel"
        >
          <Suspense
            fallback={
              <div className="site-probe-loading" aria-busy="true">
                <div className="site-probe-dialog-loading" role="status">
                  <Loader2 size={16} className="spin" aria-hidden="true" />
                  正在加载历史分析…
                </div>
              </div>
            }
          >
            <SiteProbeAnalyticsPanel
              onOpenRun={(targetRunId) =>
                setRunDialog({ runId: targetRunId, initialRun: null })
              }
              onGoSites={() => selectTab("sites")}
            />
          </Suspense>
        </div>
      )}

      {activeTab === "egress" && settings && (
        <div
          id="site-probe-panel-egress"
          role="tabpanel"
          aria-labelledby="site-probe-tab-egress"
          className="site-probe-tab-panel"
        >
          <SiteProbeEgressPanel
            settings={settings}
            sites={sites}
            onNotify={onNotify}
          />
        </div>
      )}

      {activeTab === "egress" && !settings && (
        <section className="panel wide">
          <div className="empty-state">
            <p className="empty-title">出口配置读取中</p>
            <p className="empty-copy">
              {overviewQuery.isError
                ? apiErrorText(overviewQuery.error)
                : "正在读取拨测设置与代理配置…"}
            </p>
          </div>
        </section>
      )}

      {selected.size > 0 && activeTab === "sites" && (
        <div
          className="bulk-bar zones-bulk-bar site-probe-bulk-bar"
          role="toolbar"
          aria-label="网站拨测批量操作"
          aria-busy={batchBusy || startRun.isPending || undefined}
        >
          <span className="bulk-count">{selectedCountLabel}</span>
          <span className="bulk-divider" />
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={invertPageSelection}
            disabled={Boolean(pageInvertDisabledReason)}
            disabledReason={pageInvertDisabledReason}
            title={
              pageInvertDisabledReason
                ? undefined
                : "只切换当前页可选项，保留其他页与筛选外已选"
            }
            data-site-probe-invert-page=""
          >
            <ArrowRightLeft size={15} aria-hidden="true" />
            反选当前页（{pagedSites.length}）
          </ReasonTooltipButton>
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={() => void startSelected()}
            disabled={selectedLaunchDisabled}
            disabledReason={startSelectedDisabledReason}
            aria-busy={startRun.isPending || undefined}
            title={selectedLaunchDisabled ? undefined : selectedLaunchTitle}
            data-site-probe-run-selected=""
          >
            {startRun.isPending ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <Play size={15} aria-hidden="true" />
            )}
            {startRun.isPending
              ? "启动中…"
              : `立即拨测所选（${selected.size}）`}
          </ReasonTooltipButton>
          <button
            type="button"
            className="button ghost"
            onClick={() => void handleBulkStatus(true)}
            disabled={batchBusy}
          >
            <Play size={14} aria-hidden="true" />
            启用自动拨测
          </button>
          <button
            type="button"
            className="button ghost"
            onClick={() => void handleBulkStatus(false)}
            disabled={batchBusy}
          >
            <Pause size={14} aria-hidden="true" />
            暂停自动拨测
          </button>
          <ReasonTooltipButton
            type="button"
            className="button ghost danger-text"
            onClick={() =>
              setRemoveSites(
                selectedSites.map((site) => ({
                  id: site.id,
                  host: site.host,
                })),
              )
            }
            disabled={
              batchBusy || hasActiveRun || startRun.isPending
            }
            disabledReason={removeSelectedDisabledReason}
            title={
              removeSelectedDisabledReason ? undefined : "移出所选站点"
            }
          >
            <Trash2 size={15} aria-hidden="true" />
            移出清单
          </ReasonTooltipButton>
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={() => setSelected(new Set())}
            disabled={batchBusy}
            disabledReason={
              batchBusy ? "批量操作进行中，暂不能清除选择" : null
            }
          >
            <X size={15} aria-hidden="true" />
            清除选择
          </ReasonTooltipButton>
        </div>
      )}

      {addOpen && (
        <SiteAddDialog
          onClose={() => setAddOpen(false)}
          onAdd={handleAddSite}
          onBulk={handleBulkAdd}
        />
      )}
      {settingsOpen && settings && (
        <SiteSettingsDialog
          settings={settings}
          onClose={() => setSettingsOpen(false)}
          onSave={handleSaveSettings}
        />
      )}
      {summarySite && summaryRow && (
        <SideSummaryDrawer
          open={summaryOpen}
          summaryKind="site"
          title={summarySite.host}
          closeLabel="关闭站点摘要"
          badges={
            visibleColumnKeys.has("verdict") ? (
              <SiteProbeStatusBadge
                tone={summaryRow.status.tone}
                label={summaryRow.status.label}
                title={summaryRow.status.title}
              />
            ) : undefined
          }
          fields={summaryFields}
          actions={summaryActions}
          dataSite={summarySite.host}
          onClose={closeSiteSummary}
          onExited={handleSummaryExited}
        />
      )}
      {quickMenu && quickMenuSite && (
        <RowActionMenu
          key={quickMenu.openId}
          id={PROBE_QUICK_MENU_ID}
          variant={quickMenu.variant}
          anchorEl={quickMenu.anchorEl}
          point={quickMenu.point}
          focusMode={quickMenu.focusMode}
          trackFocus={
            quickMenu.focusMode !== "none" ||
            quickMenu.source === "focus" ||
            document.activeElement === quickMenu.triggerEl
          }
          contextScopeEl={quickMenu.triggerEl}
          ariaLabel={
            quickMenu.variant === "bubble"
              ? `快捷操作 ${quickMenuSite.host}`
              : `操作 ${quickMenuSite.host}`
          }
          hint={
            quickMenu.variant === "bubble" ? "点击主机名打开摘要" : undefined
          }
          targetLabel={
            quickMenu.variant === "context" ? quickMenuSite.host : undefined
          }
          items={buildSiteActions(quickMenuSite)}
          onClose={handleQuickMenuClose}
          onSelect={handleQuickMenuSelect}
          onPointerEnter={handleQuickMenuPointerEnter}
          onPointerLeave={handleQuickMenuPointerLeave}
        />
      )}
      {detailSite && settings && (
        <SiteProbeSiteDetailDialog
          site={detailSite}
          livePreview={detailSiteLivePending}
          settings={settings}
          siteBusy={isSiteOccupied(detailSite)}
          onClose={() => setDetailSiteId(null)}
          onSave={handleSaveSite}
          onRun={(site) => void startSingleSite(site)}
        />
      )}
      {runDialog && (
        <SiteProbeRunDetailDialog
          key={runDialog.runId}
          runId={runDialog.runId}
          initialRun={runDialog.initialRun ?? null}
          retrying={retryRunMutation.isPending}
          onClose={() => setRunDialog(null)}
          onRetry={(run) => handleRetryRun(run)}
          onNotify={onNotify}
        />
      )}
      {removeSites && (
        <SiteRemoveDialog
          sites={removeSites}
          onClose={() => setRemoveSites(null)}
          onConfirm={handleRemoveConfirm}
        />
      )}
      {trackedSingleRunIds.map((trackedRunId) => (
        <SingleRunTracker
          key={trackedRunId}
          runId={trackedRunId}
          onError={handleTrackedSingleError}
          onTerminal={handleTrackedSingleTerminal}
        />
      ))}
    </div>
  );
}
