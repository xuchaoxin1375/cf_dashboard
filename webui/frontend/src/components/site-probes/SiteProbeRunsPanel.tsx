import {
  AlertTriangle,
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
import { TableFooter } from "../table/TableFooter";
import { TablePagination } from "../table/TablePagination";

const RUN_PAGE_SIZES = [10, 20, 50, 100] as const;

function runStatusTone(status: string): string {
  if (status === "done") return "done";
  if (status === "interrupted") return "warning";
  if (status === "failed") return "danger";
  return "muted";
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
  const [status, setStatus] = useState("");
  const [limit, setLimit] = useState(20);
  const [page, setPage] = useState(1);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const offset = (page - 1) * limit;
  const query = useSiteProbeRuns({
    status,
    q: deferredSearch,
    limit,
    offset,
  });
  const data = query.data;
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  useEffect(() => {
    setPage(1);
  }, [status, deferredSearch, limit]);

  useEffect(() => {
    if (refreshingSignal > 0) void query.refetch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshingSignal]);

  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(total, offset + limit);
  const items = useMemo(() => data?.items ?? [], [data?.items]);

  async function retryRun(run: ApiSiteProbeRunSummary) {
    if (retryingId) return;
    setRetryingId(run.run_id);
    try {
      await onRetry(run);
    } finally {
      setRetryingId(null);
    }
  }

  return (
    <section className="panel wide site-probe-runs-panel" aria-label="拨测记录">
      <div className="site-probe-tab-head">
        <div>
          <h2>拨测记录</h2>
          <p className="page-sub">
            保留最近 30 天的手动、定时、一次性与重试轮次快照；终态轮次不可修改，探测失败与未完成项可重试。
          </p>
        </div>
        <button
          type="button"
          className="button ghost"
          onClick={() => void query.refetch()}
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
            className="link-button"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? "重试中…" : "重试"}
          </button>
        </div>
      )}
      <div className="site-probe-toolbar site-probe-runs-toolbar">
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
        <label className="field zones-status">
          <span className="field-label">状态</span>
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            aria-label="状态筛选"
          >
            <option value="">全部状态</option>
            <option value="done">已完成</option>
            <option value="cancelled">已取消</option>
            <option value="interrupted">已中断</option>
            <option value="failed">失败</option>
          </select>
        </label>
        <span className="zones-toolbar-spacer" />
        <span className="zones-count">
          {query.isPending && !data
            ? "读取中…"
            : `共 ${total} 条记录`}
        </span>
      </div>

      {query.isPending && !data ? (
        <div className="site-probe-loading" aria-busy="true">
          <div className="site-probe-dialog-loading" role="status">
            <Loader2 size={16} className="spin" aria-hidden="true" />
            正在读取拨测记录…
          </div>
        </div>
      ) : query.isError && !data ? (
        <div className="empty-state">
          <p className="empty-title">拨测记录读取失败</p>
          <p className="empty-copy">{apiErrorText(query.error)}</p>
          <button
            type="button"
            className="button ghost"
            onClick={() => void query.refetch()}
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
            {status || deferredSearch.trim()
              ? "没有匹配的拨测记录"
              : "还没有拨测记录"}
          </p>
          <p className="empty-copy">
            {status || deferredSearch.trim()
              ? "调整状态筛选或搜索关键字后重试。"
              : "完成一次手动、定时、一次性或重试轮次后会在这里保留快照（最近 30 天）。"}
          </p>
          {(status || deferredSearch.trim()) && (
            <button
              type="button"
              className="button ghost"
              onClick={() => {
                setStatus("");
                setSearch("");
              }}
            >
              <X size={14} aria-hidden="true" />
              清除筛选
            </button>
          )}
        </div>
      ) : (
        <>
          <div
            className="zone-result-scroll site-probe-runs-scroll"
            role="region"
            aria-label="拨测记录列表"
            tabIndex={0}
          >
            <table className="records-table site-probe-runs-table">
              <caption className="sr-only">
                拨测记录列表，按开始时间倒序排列
              </caption>
              <thead>
                <tr>
                  <th scope="col">开始时间</th>
                  <th scope="col">触发 / 范围</th>
                  <th scope="col">状态</th>
                  <th scope="col">结论计数</th>
                  <th scope="col">出口 / 方式</th>
                  <th scope="col">耗时</th>
                  <th scope="col">可重试</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {items.map((run) => (
                  <tr key={run.run_id} data-run-row={run.run_id}>
                    <td>
                      <div className="site-probe-failure-cell">
                        <span title={run.started_at}>
                          {formatSiteProbeTime(run.started_at)}
                        </span>
                        <span title={run.finished_at}>
                          {run.finished_at
                            ? `结束 ${formatSiteProbeTime(run.finished_at)}`
                            : "—"}
                        </span>
                      </div>
                    </td>
                    <td>
                      <div className="site-probe-failure-cell">
                        <span>
                          <strong>
                            {siteProbeTriggerLabel(run.trigger)}
                            {run.retry_of ? " · 重试" : ""}
                          </strong>
                        </span>
                        <span title={run.scope}>
                          {siteProbeScopeLabel(run.scope)}（{run.total} 个）
                        </span>
                      </div>
                    </td>
                    <td>
                      <span
                        className={`status-pill ${runStatusTone(run.status)}`}
                        data-run-status={run.status}
                      >
                        {siteProbeRunStatusLabel(run.status)}
                      </span>
                      {run.retry_of && (
                        <div className="site-probe-run-sub">
                          重试自 {run.retry_of}
                        </div>
                      )}
                    </td>
                    <td>
                      <div className="site-probe-run-counts is-compact">
                        <span>
                          正常 <strong>{run.counts.ok}</strong>
                        </span>
                        <span>
                          疑似{" "}
                          <strong>{run.counts.suspected_suspended}</strong>
                        </span>
                        <span>
                          解析 <strong>{run.counts.dns_error}</strong>
                        </span>
                        <span>
                          不可达{" "}
                          <strong>{run.counts.web_unreachable}</strong>
                        </span>
                        <span>
                          HTTP 状态异常{" "}
                          <strong>{run.counts.http_status_error}</strong>
                        </span>
                        <span>
                          探测失败{" "}
                          <strong>{run.counts.probe_error}</strong>
                        </span>
                      </div>
                    </td>
                    <td>
                      <div className="site-probe-failure-cell">
                        <span>{siteProbeEgressLabel(run.egress_mode)}</span>
                        <span>
                          {siteProbeModeLabel(run.probe_mode)} ·{" "}
                          {siteProbeOkStandardLabel(run.ok_standard)} · 并发{" "}
                          {run.concurrency ?? 4} ·{" "}
                          {siteProbeDohLabel(run.doh_provider)}
                        </span>
                        {run.egress_override !== "inherit" && (
                          <span>
                            {siteProbeEgressOverrideLabel(run.egress_override)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>{formatElapsed(run.elapsed_ms)}</td>
                    <td>
                      {run.retryable_count > 0 ? (
                        <span className="status-pill warning">
                          可重试 {run.retryable_count}
                        </span>
                      ) : (
                        <span className="zone-muted">—</span>
                      )}
                    </td>
                    <td>
                      <div className="zone-actions site-probe-actions">
                        <button
                          type="button"
                          className="table-action"
                          onClick={() => onOpenRun(run)}
                          data-run-open={run.run_id}
                        >
                          <Eye size={13} aria-hidden="true" />
                          详情
                        </button>
                        {run.retryable_count > 0 && (
                          <button
                            type="button"
                            className="table-action"
                            onClick={() => void retryRun(run)}
                            disabled={Boolean(retryingId) || Boolean(activeRun)}
                            title={
                              activeRun
                                ? "已有拨测轮次进行中，暂不能重试"
                                : "仅重试探测失败与未完成项"
                            }
                            data-run-list-retry={run.run_id}
                          >
                            <RotateCcw size={13} aria-hidden="true" />
                            重试
                          </button>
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
            summary={`第 ${pageStart}–${pageEnd} 条，共 ${total} 条记录`}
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
