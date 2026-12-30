import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { useSiteProbeRun } from "../../api/hooks";
import { downloadCsv } from "../../shared/csv";
import { apiErrorText } from "../../shared/errors";
import { formatElapsed, timestamp } from "../../shared/format";
import {
  formatSiteProbeTime,
  SITE_PROBE_VERDICT_RANK,
  siteProbeDnsDetail,
  siteProbeDnsSummary,
  siteProbeDohLabel,
  siteProbeEgressLabel,
  siteProbeEgressOverrideLabel,
  siteProbeHttpDetail,
  siteProbeHttpSummary,
  siteProbeModeLabel,
  siteProbeOkStandardLabel,
  siteProbeResultReason,
  siteProbeRunStatusLabel,
  siteProbeScopeLabel,
  siteProbeTimingBreakdown,
  siteProbeTotalElapsedLabel,
  siteProbeTotalElapsedMs,
  siteProbeTriggerLabel,
  siteProbeVerdictLabel,
  siteProbeVerdictTone,
} from "../../shared/siteProbes";
import { useDialogFocus } from "../../shared/useDialogFocus";
import type { ApiSiteProbeRun, ApiSiteProbeRunItem } from "../../types";
import { DataTableHead, type DataTableColumn } from "../table/DataTableHead";
import { FillerBodyCell, ResizableColgroup } from "../table/TableParts";
import { headerSafeMinWidth, tableMinWidth } from "../table/table-geometry";
import { useTablePreferences } from "../table/table-preferences";
import { useColumnAutoFit } from "../table/useColumnAutoFit";
import { useColumnWidthPreview } from "../table/useColumnWidthPreview";
import { SiteProbeStatusBadge } from "./SiteProbeStatusBadge";

type RunItemColumnId =
  | "seq"
  | "host"
  | "status"
  | "reason"
  | "elapsed_ms"
  | "config";
type RunItemSortKey = RunItemColumnId;

const RUN_ITEM_CHECK_W = 44;
const RUN_ITEM_FILLER_MIN = 24;
const RUN_ITEM_COLS_STORAGE_KEY = "cf-site-probe-run-items-cols";

function runItemColumn(
  key: RunItemColumnId,
  label: string,
  width: number,
  minBase: number,
  max: number,
  options: { align?: "left" | "right" | "center" } = {},
): DataTableColumn<RunItemColumnId> {
  const sortable = true;
  const min = Math.max(minBase, headerSafeMinWidth(label, sortable));
  return {
    key,
    label,
    width: Math.min(max, Math.max(width, min)),
    min,
    max,
    sortable,
    align: options.align,
  };
}

const RUN_ITEM_COLUMNS: Array<DataTableColumn<RunItemColumnId>> = [
  runItemColumn("seq", "序号", 82, 60, 140, { align: "right" }),
  runItemColumn("host", "站点", 168, 120, 420),
  runItemColumn("status", "状态", 132, 116, 260),
  runItemColumn("reason", "结论与原因", 212, 160, 520),
  runItemColumn("elapsed_ms", "耗时", 92, 84, 180, { align: "right" }),
  runItemColumn("config", "生效出口 / 方式 / 判定标准", 240, 180, 520),
];

function runItemStatusLabel(item: ApiSiteProbeRunItem): string {
  if (item.status === "done") return siteProbeVerdictLabel(item.verdict);
  if (item.status === "cancelled") return "未完成";
  if (item.status === "running") return "正在拨测";
  return "等待拨测中";
}

function runItemDetail(item: ApiSiteProbeRunItem): string {
  if (item.status === "done") return siteProbeResultReason(item.result);
  if (item.status === "cancelled") return item.incomplete_reason || "未完成";
  if (item.status === "running") return "正在拨测，结果尚未返回";
  return "本轮已排队，等待调度拨测";
}

function runItemReason(item: ApiSiteProbeRunItem): string {
  if (item.status === "done") return siteProbeResultReason(item.result);
  if (item.status === "cancelled") return item.incomplete_reason || "未完成";
  return "—";
}

function runItemTone(item: ApiSiteProbeRunItem): string {
  if (item.status === "done") return siteProbeVerdictTone(item.verdict);
  if (item.status === "cancelled") return "cancelled";
  if (item.status === "running") return "running";
  return "pending";
}

function runItemConfigLabel(
  item: ApiSiteProbeRunItem,
  runOkStandard: string,
): string {
  return [
    siteProbeEgressLabel(item.egress_mode),
    siteProbeModeLabel(item.probe_mode),
    siteProbeOkStandardLabel(item.ok_standard ?? runOkStandard),
    item.probe_path || "/robots.txt",
  ].join(" · ");
}

function runItemReasonTitle(item: ApiSiteProbeRunItem): string {
  const reason = runItemReason(item);
  if (item.status === "done" && item.result?.checked_at) {
    return `${reason} · 检查时间 ${formatSiteProbeTime(item.result.checked_at)}`;
  }
  return reason;
}

function runItemStatusRank(item: ApiSiteProbeRunItem): number {
  if (item.status === "pending") return 0;
  if (item.status === "running") return 1;
  if (item.status === "cancelled") return 2;
  if (item.status === "done") {
    return 3 + (SITE_PROBE_VERDICT_RANK[item.verdict] ?? 99);
  }
  return 9;
}

function compareRunItems(
  a: { item: ApiSiteProbeRunItem; index: number },
  b: { item: ApiSiteProbeRunItem; index: number },
  sortKey: RunItemSortKey,
  sortDesc: boolean,
  runOkStandard: string,
): number {
  let comparison = 0;
  switch (sortKey) {
    case "seq":
      comparison = a.index - b.index;
      break;
    case "host":
      comparison = a.item.host
        .toLowerCase()
        .localeCompare(b.item.host.toLowerCase(), "zh-CN");
      break;
    case "status": {
      comparison =
        runItemStatusRank(a.item) - runItemStatusRank(b.item);
      if (comparison === 0) {
        comparison = runItemStatusLabel(a.item).localeCompare(
          runItemStatusLabel(b.item),
          "zh-CN",
        );
      }
      break;
    }
    case "reason":
      comparison = runItemReason(a.item).localeCompare(
        runItemReason(b.item),
        "zh-CN",
      );
      break;
    case "elapsed_ms": {
      const aMs = a.item.result ? siteProbeTotalElapsedMs(a.item.result) : null;
      const bMs = b.item.result ? siteProbeTotalElapsedMs(b.item.result) : null;
      if (aMs === null && bMs === null) comparison = 0;
      else if (aMs === null) return 1;
      else if (bMs === null) return -1;
      else comparison = aMs - bMs;
      break;
    }
    case "config":
      comparison = runItemConfigLabel(a.item, runOkStandard).localeCompare(
        runItemConfigLabel(b.item, runOkStandard),
        "zh-CN",
      );
      break;
  }
  if (comparison !== 0) return sortDesc ? -comparison : comparison;
  return a.index - b.index;
}

function matchesRunItemFilter(
  item: ApiSiteProbeRunItem,
  keyword: string,
  filter: string,
): boolean {
  const q = keyword.trim().toLowerCase();
  if (
    q &&
    !item.host.toLowerCase().includes(q) &&
    !runItemDetail(item).toLowerCase().includes(q)
  ) {
    return false;
  }
  if (filter === "all") return true;
  if (filter === "retryable") return item.retryable;
  if (filter === "probe_error") {
    return item.status === "done" && item.verdict === "probe_error";
  }
  if (filter === "ok") return item.status === "done" && item.verdict === "ok";
  if (filter === "abnormal") {
    return item.status === "done" && item.verdict !== "ok";
  }
  if (filter === "unfinished") {
    return item.status === "cancelled" || item.status === "pending";
  }
  return true;
}

export function SiteProbeRunDetailDialog({
  runId,
  initialRun = null,
  retrying,
  onClose,
  onRetry,
  onNotify,
}: {
  runId: string;
  initialRun?: ApiSiteProbeRun | null;
  retrying: boolean;
  onClose: () => void;
  onRetry: (run: ApiSiteProbeRun) => Promise<void>;
  onNotify: (message: string) => void;
}) {
  const query = useSiteProbeRun(runId);
  const run = query.data ?? initialRun;
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [sortKey, setSortKey] = useState<RunItemSortKey>("seq");
  const [sortDesc, setSortDesc] = useState(false);
  const retryingRef = useRef(retrying);
  retryingRef.current = retrying;

  useEffect(() => {
    setSelected(new Set());
    setSearch("");
    setTypeFilter("all");
    setSortKey("seq");
    setSortDesc(false);
  }, [runId]);

  const requestClose = () => {
    if (!retryingRef.current) onClose();
  };
  const dialogRef = useDialogFocus(requestClose);

  const prefs = useTablePreferences({
    storageKey: RUN_ITEM_COLS_STORAGE_KEY,
    columns: RUN_ITEM_COLUMNS,
    optionalColumns: [],
  });
  const fixedWidth = RUN_ITEM_CHECK_W + RUN_ITEM_FILLER_MIN;
  const { tableRef, preview: previewWidth } = useColumnWidthPreview({
    columns: RUN_ITEM_COLUMNS,
    widths: prefs.prefs.widths,
    fixedWidth,
  });
  const fit = useColumnAutoFit({
    tableRef,
    columns: RUN_ITEM_COLUMNS,
    setWidth: prefs.setWidth,
  });
  const tableWidth = tableMinWidth(
    RUN_ITEM_COLUMNS,
    prefs.prefs.widths,
    fixedWidth,
  );

  const items = useMemo(() => {
    const runOkStandard = run?.ok_standard ?? "any_http";
    const indexed = (run?.items ?? []).map((item, index) => ({
      item,
      index,
    }));
    return indexed
      .filter(({ item }) => matchesRunItemFilter(item, search, typeFilter))
      .sort((a, b) =>
        compareRunItems(a, b, sortKey, sortDesc, runOkStandard),
      );
  }, [run?.items, run?.ok_standard, search, typeFilter, sortKey, sortDesc]);

  const allVisibleSelected =
    items.length > 0 && items.every(({ index }) => selected.has(index));
  const someVisibleSelected =
    !allVisibleSelected && items.some(({ index }) => selected.has(index));
  const runActive = run?.status === "running" || run?.status === "cancelling";
  const canRetry =
    Boolean(run) &&
    !runActive &&
    (run?.retryable_count ?? 0) > 0;
  const sortIsDefault = sortKey === "seq" && !sortDesc;

  function changeSort(key: RunItemSortKey) {
    if (sortKey !== key) {
      setSortKey(key);
      setSortDesc(false);
    } else {
      setSortDesc((value) => !value);
    }
  }

  function resetSort() {
    setSortKey("seq");
    setSortDesc(false);
  }

  function toggleAllVisible() {
    setSelected((current) => {
      const next = new Set(current);
      if (allVisibleSelected) {
        items.forEach(({ index }) => next.delete(index));
      } else {
        items.forEach(({ index }) => next.add(index));
      }
      return next;
    });
  }

  function toggleItem(index: number) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  }

  function exportCsv(onlySelected: boolean) {
    if (!run) return;
    const chosen = onlySelected
      ? run.items
          .map((item, index) => ({ item, index }))
          .filter(({ index }) => selected.has(index))
      : run.items.map((item, index) => ({ item, index }));
    if (!chosen.length) return;
    const headers = [
      "run_id",
      "position",
      "host",
      "site_id",
      "item_status",
      "verdict",
      "verdict_label",
      "reasons",
      "incomplete_reason",
      "retryable",
      "egress_mode",
      "probe_mode",
      "ok_standard",
      "probe_path",
      "trigger",
      "checked_at",
      "dns_summary",
      "dns_detail",
      "robots_summary",
      "robots_detail",
      "home_summary",
      "home_detail",
      "dns_elapsed_ms",
      "robots_elapsed_ms",
      "home_elapsed_ms",
      "total_elapsed_ms",
      "timing_summary",
    ];
    const rows = chosen.map(({ item, index }) => {
      const result = item.result;
      return [
        run.run_id,
        index + 1,
        item.host,
        item.site_id ?? "",
        item.status,
        result?.verdict ?? item.verdict,
        item.status === "done"
          ? siteProbeVerdictLabel(result?.verdict ?? item.verdict)
          : runItemStatusLabel(item),
        result ? siteProbeResultReason(result) : "",
        item.incomplete_reason,
        item.retryable ? "true" : "false",
        item.egress_mode,
        item.probe_mode,
        result?.ok_standard ?? item.ok_standard ?? run.ok_standard ?? "",
        item.probe_path || "/robots.txt",
        run.trigger,
        result?.checked_at ?? "",
        result ? siteProbeDnsSummary(result.dns) : "",
        result ? siteProbeDnsDetail(result.dns).replace(/\n/g, " ") : "",
        result ? siteProbeHttpSummary(result.robots) : "",
        result
          ? siteProbeHttpDetail(result.robots).replace(/\n/g, " ")
          : "",
        result ? siteProbeHttpSummary(result.home) : "",
        result
          ? siteProbeHttpDetail(result.home).replace(/\n/g, " ")
          : "",
        result && result.dns.status !== "skipped"
          ? result.dns.elapsed_ms
          : "",
        result && !result.robots.skipped ? result.robots.elapsed_ms : "",
        result && !result.home.skipped ? result.home.elapsed_ms : "",
        result ? siteProbeTotalElapsedMs(result) : "",
        result ? siteProbeTimingBreakdown(result) : "",
      ];
    });
    const suffix = onlySelected ? "selected" : "all";
    downloadCsv(
      `site_probe_run_${run.run_id}_${suffix}_${timestamp()}.csv`,
      headers,
      rows,
    );
    onNotify(
      `已导出轮次 ${run.run_id} 的${onlySelected ? "所选" : "全部"}结果 CSV（${rows.length} 条）`,
    );
  }

  const notFound =
    query.error instanceof ApiError && query.error.status === 404;
  const loadError = query.error && !notFound ? apiErrorText(query.error) : "";
  const counts = run?.counts;

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal site-probe-run-detail-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-run-detail-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-run-detail-title">
              <Clock size={16} aria-hidden="true" /> 拨测记录详情
            </h2>
            <p className="modal-subtitle">
              轮次 {runId}
              {run?.retry_of ? ` · 重试自 ${run.retry_of}` : ""}
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={retrying}
            aria-label="关闭"
            data-dialog-initial
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body site-probe-run-detail-body">
          {query.isPending && !run ? (
            <div className="site-probe-dialog-loading" role="status">
              <Loader2 size={16} className="spin" aria-hidden="true" />
              正在读取轮次详情…
            </div>
          ) : notFound && !run ? (
            <div className="empty-state site-probe-history-empty">
              <AlertTriangle size={24} aria-hidden="true" />
              <p className="empty-title">拨测轮次不存在</p>
              <p className="empty-copy">该轮次可能已被清理或标识无效。</p>
            </div>
          ) : !run ? (
            <div className="inline-warning" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                读取轮次详情失败：{loadError || "未知错误"}
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => void query.refetch()}
                  disabled={query.isFetching}
                >
                  {query.isFetching ? (
                    <Loader2 size={14} className="spin" aria-hidden="true" />
                  ) : (
                    <RefreshCw size={14} aria-hidden="true" />
                  )}
                  {query.isFetching ? "重试中…" : "重试"}
                </button>
              </span>
            </div>
          ) : (
            <>
              {loadError && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>刷新轮次失败，显示上次结果：{loadError}</span>
                </div>
              )}
              {run.error && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>{run.error}</span>
                </div>
              )}
              <section
                className="site-probe-run-summary"
                aria-label="轮次元信息"
              >
                <div className="site-probe-run-summary-head">
                  <span
                    className={`status-pill run-${run.status}`}
                    data-run-detail-status={run.status}
                  >
                    {run.status === "done" ? (
                      <CheckCircle2 size={12} aria-hidden="true" />
                    ) : (
                      <Clock size={12} aria-hidden="true" />
                    )}
                    {siteProbeRunStatusLabel(run.status)}
                  </span>
                  <span className="field-hint">
                    {run.started_at
                      ? formatSiteProbeTime(run.started_at)
                      : "—"}
                    {run.finished_at
                      ? ` → ${formatSiteProbeTime(run.finished_at)}`
                      : ""}
                    {" · "}
                    耗时 {formatElapsed(run.elapsed_ms)}
                  </span>
                </div>
                <dl className="site-probe-run-meta-grid">
                  <div>
                    <dt>触发方式</dt>
                    <dd>
                      {siteProbeTriggerLabel(run.trigger)}
                      {run.retry_of ? " · 重试" : ""}
                    </dd>
                  </div>
                  <div>
                    <dt>拨测范围</dt>
                    <dd>
                      {siteProbeScopeLabel(run.scope)}（{run.total} 个）
                    </dd>
                  </div>
                  <div>
                    <dt>基准出口 / 方式</dt>
                    <dd>
                      {siteProbeEgressLabel(run.egress_mode)} ·{" "}
                      {siteProbeModeLabel(run.probe_mode)}
                    </dd>
                  </div>
                  <div>
                    <dt>基准判定标准</dt>
                    <dd>{siteProbeOkStandardLabel(run.ok_standard)}</dd>
                  </div>
                  <div>
                    <dt>每轮并发</dt>
                    <dd>{run.concurrency ?? 4}</dd>
                  </div>
                  <div>
                    <dt>单次出口选择</dt>
                    <dd>{siteProbeEgressOverrideLabel(run.egress_override)}</dd>
                  </div>
                  <div>
                    <dt>DoH 主解析器</dt>
                    <dd>{siteProbeDohLabel(run.doh_provider)}</dd>
                  </div>
                  <div>
                    <dt>重试来源</dt>
                    <dd>{run.retry_of || "—"}</dd>
                  </div>
                </dl>
                {counts && (
                  <div className="site-probe-run-counts">
                    <span>
                      正常 <strong>{counts.ok}</strong>
                    </span>
                    <span>
                      疑似停止解析{" "}
                      <strong>{counts.suspected_suspended}</strong>
                    </span>
                    <span>
                      解析异常 <strong>{counts.dns_error}</strong>
                    </span>
                    <span>
                      无法访问 <strong>{counts.web_unreachable}</strong>
                    </span>
                    <span>
                      HTTP 状态异常{" "}
                      <strong>{counts.http_status_error}</strong>
                    </span>
                    <span>
                      探测失败 <strong>{counts.probe_error}</strong>
                    </span>
                    <span>
                      已完成{" "}
                      <strong>
                        {run.processed}/{run.total}
                      </strong>
                    </span>
                    {run.retryable_count > 0 && (
                      <span className="is-warn">
                        可重试 <strong>{run.retryable_count}</strong> 个
                        （探测失败或未完成）
                      </span>
                    )}
                  </div>
                )}
              </section>

              <div className="site-probe-run-toolbar">
                <label className="field site-probe-run-search">
                  <span className="sr-only">搜索轮次项</span>
                  <span className="zones-search-input">
                    <Search size={14} aria-hidden="true" />
                    <input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="搜索主机名或原因"
                      aria-label="搜索轮次项"
                      autoComplete="off"
                      spellCheck={false}
                    />
                    {search && (
                      <button
                        type="button"
                        className="icon-button site-probe-search-clear"
                        onClick={() => setSearch("")}
                        aria-label="清空轮次项搜索"
                      >
                        <X size={13} aria-hidden="true" />
                      </button>
                    )}
                  </span>
                </label>
                <label className="field site-probe-run-filter">
                  <span className="sr-only">轮次项类型筛选</span>
                  <select
                    value={typeFilter}
                    onChange={(event) => setTypeFilter(event.target.value)}
                    aria-label="轮次项类型筛选"
                  >
                    <option value="all">全部项目</option>
                    <option value="retryable">可重试</option>
                    <option value="probe_error">探测失败</option>
                    <option value="unfinished">未完成</option>
                    <option value="abnormal">站点异常</option>
                    <option value="ok">正常</option>
                  </select>
                </label>
                <span className="site-probe-run-filter-count">
                  显示 {items.length}/{run.total} 项
                </span>
                {!sortIsDefault && (
                  <button
                    type="button"
                    className="button ghost"
                    onClick={resetSort}
                    aria-label="重置排序"
                    data-run-sort-reset
                  >
                    <RotateCcw size={14} aria-hidden="true" />
                    重置排序
                  </button>
                )}
                <span className="zones-toolbar-spacer" />
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => exportCsv(false)}
                  disabled={run.items.length === 0}
                  data-run-export-all
                >
                  <Download size={14} aria-hidden="true" />
                  导出全部
                </button>
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => exportCsv(true)}
                  disabled={selected.size === 0}
                  data-run-export-selected
                >
                  <Download size={14} aria-hidden="true" />
                  导出所选（{selected.size}）
                </button>
              </div>

              {items.length === 0 ? (
                <div className="empty-state site-probe-history-empty">
                  <p className="empty-title">没有匹配的轮次项</p>
                  <p className="empty-copy">
                    调整搜索关键字或类型筛选条件。
                  </p>
                </div>
              ) : (
                <div
                  className="table-wrap site-probe-run-items-wrap"
                  role="region"
                  aria-label="轮次逐项结果"
                  tabIndex={0}
                >
                  <table
                    ref={tableRef}
                    className="records-table site-probe-run-items-table"
                    style={{ minWidth: tableWidth }}
                  >
                    <caption className="sr-only">
                      轮次逐项结果；序号保持运行项原始顺序；表头可排序与调整列宽，列宽偏好保存在本机浏览器。
                    </caption>
                    <ResizableColgroup
                      columns={RUN_ITEM_COLUMNS}
                      widths={prefs.prefs.widths}
                      leadingWidth={RUN_ITEM_CHECK_W}
                    />
                    <DataTableHead
                      columns={RUN_ITEM_COLUMNS}
                      sortKey={sortKey}
                      sortDesc={sortDesc}
                      onSort={(key) => changeSort(key)}
                      prefs={prefs}
                      onPreviewWidth={previewWidth}
                      onAutoFitColumn={fit.fitColumn}
                      selection={{
                        allSelected: allVisibleSelected,
                        partiallySelected: someVisibleSelected,
                        onToggleAll: toggleAllVisible,
                        label: "全选当前筛选轮次项",
                      }}
                      showActionColumn={false}
                    />
                    <tbody>
                      {items.map(({ item, index }) => {
                        const detail = runItemReason(item);
                        const configLabel = runItemConfigLabel(
                          item,
                          run.ok_standard,
                        );
                        return (
                          <tr
                            key={`${index}-${item.host}`}
                            className={selected.has(index) ? "selected" : undefined}
                            data-run-item={item.host}
                            data-run-item-status={item.status}
                            data-run-item-verdict={item.verdict}
                          >
                            <td className="check-cell">
                              <label className="checkbox-hit">
                                <input
                                  type="checkbox"
                                  checked={selected.has(index)}
                                  onChange={() => toggleItem(index)}
                                  aria-label={`选择轮次项 ${item.host}`}
                                />
                              </label>
                            </td>
                            <td className="align-right site-probe-run-seq">
                              {index + 1}
                            </td>
                            <td>
                              <div className="site-probe-host-cell">
                                <strong title={item.host}>{item.host}</strong>
                                <span>
                                  {item.site_id === null
                                    ? "一次性主机（不在清单）"
                                    : `站点 #${item.site_id}`}
                                  {item.retryable ? " · 可重试" : ""}
                                </span>
                              </div>
                            </td>
                            <td>
                              <SiteProbeStatusBadge
                                tone={runItemTone(item)}
                                label={runItemStatusLabel(item)}
                                title={
                                  runItemDetail(item) || runItemStatusLabel(item)
                                }
                              />
                            </td>
                            <td title={runItemReasonTitle(item)}>{detail}</td>
                            <td
                              className="align-right"
                              title={
                                item.result
                                  ? siteProbeTimingBreakdown(item.result)
                                  : undefined
                              }
                            >
                              {item.result
                                ? siteProbeTotalElapsedLabel(item.result)
                                : "—"}
                            </td>
                            <td title={configLabel}>{configLabel}</td>
                            <FillerBodyCell />
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>
        <footer className="modal-actions">
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
            disabled={retrying}
          >
            关闭
          </button>
          {canRetry && run && (
            <button
              type="button"
              className="button primary"
              onClick={() => void onRetry(run)}
              disabled={retrying}
              data-run-retry
            >
              {retrying ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <RotateCcw size={14} aria-hidden="true" />
              )}
              {retrying
                ? "正在创建重试轮次…"
                : `重试失败/未完成（${run.retryable_count}）`}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
}
