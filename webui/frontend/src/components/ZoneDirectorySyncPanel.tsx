import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Info,
  Loader2,
  RefreshCw,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type {
  Account,
  ApiDirectorySyncAccount,
  ApiDirectorySyncEvent,
  ApiDirectorySyncSnapshot,
} from "../types";
import {
  isDirectorySyncActive,
  useCancelDirectorySync,
  useStartDirectorySync,
  useZoneDirectory,
  useZoneDirectorySettings,
  useZoneDirectorySync,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import {
  ALL_ACCOUNTS,
  formatCacheTime,
  formatEventTime,
  isAllAccounts,
  syncAccountStatusLabel,
  syncStatusLabel,
} from "../shared/zoneDirectory";

function EventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

function AccountStatusIcon({
  status,
}: {
  status: ApiDirectorySyncAccount["status"];
}) {
  if (status === "syncing") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (status === "done") return <CheckCircle2 size={11} aria-hidden="true" />;
  if (status === "error") return <XCircle size={11} aria-hidden="true" />;
  if (status === "cancelled") return <XCircle size={11} aria-hidden="true" />;
  return <Clock size={11} aria-hidden="true" />;
}

function accountStatusTone(status: ApiDirectorySyncAccount["status"]): string {
  if (status === "syncing") return "running";
  if (status === "done") return "done";
  if (status === "error") return "failed";
  return "muted";
}

function accountRowClass(status: ApiDirectorySyncAccount["status"]): string {
  if (status === "syncing") return "is-active";
  if (status === "done") return "is-removed";
  if (status === "error") return "is-error";
  return "is-muted";
}

function accountMessage(row: ApiDirectorySyncAccount): string {
  if (row.status === "pending") return "等待同步";
  if (row.status === "syncing") {
    if (row.retry_kind) {
      return `第 ${row.attempts} 次重试，等待 ${row.retry_delay} 秒`;
    }
    return "正在读取账号 zone 列表";
  }
  if (row.status === "done") return `读取 ${row.zones_total} 个域名`;
  if (row.status === "error") {
    return `${row.error || "读取账号域名失败"}${row.retryable ? "（可重试）" : ""}`;
  }
  return "账号已取消，未完成读取";
}

function SyncLog({
  events,
  live,
}: {
  events: ApiDirectorySyncEvent[];
  live: boolean;
}) {
  const listRef = useRef<HTMLOListElement>(null);
  const followRef = useRef(true);
  const lastCountRef = useRef(0);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    if (events.length < lastCountRef.current) followRef.current = true;
    if (followRef.current) list.scrollTop = list.scrollHeight;
    lastCountRef.current = events.length;
  }, [events]);

  return (
    <section
      className="moved-removal-log-panel zone-directory-sync-log"
      data-directory-sync-log
      data-directory-sync-log-count={events.length}
      aria-label="同步日志"
    >
      <div className="moved-removal-log-head">
        <span className="moved-removal-log-title">
          {live ? (
            <Loader2 size={12} className="spin" aria-hidden="true" />
          ) : (
            <Info size={12} aria-hidden="true" />
          )}
          同步日志
        </span>
        <span className="moved-removal-log-count">{events.length} 条</span>
      </div>
      {events.length > 0 ? (
        <ol
          className="scan-events moved-removal-log"
          ref={listRef}
          tabIndex={0}
          aria-label="同步日志内容"
          onScroll={(event) => {
            const list = event.currentTarget;
            followRef.current =
              list.scrollHeight - list.scrollTop - list.clientHeight < 32;
          }}
        >
          {events.map((event, index) => (
            <li
              className={`scan-event ${event.level}`}
              key={`${event.ts}-${index}`}
            >
              <span className="scan-event-icon">
                <EventIcon level={event.level} />
              </span>
              <time>{formatEventTime(event.ts)}</time>
              {event.account && (
                <span className="step-chip">{event.account}</span>
              )}
              <span>{event.message}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="moved-removal-log-empty">暂无同步日志</p>
      )}
    </section>
  );
}

function scopedCounts(
  sync: ApiDirectorySyncSnapshot | undefined,
  rows: ApiDirectorySyncAccount[],
  allScope: boolean,
) {
  if (allScope && sync) {
    return {
      done: sync.accounts_done,
      failed: sync.accounts_failed,
      cancelled: sync.accounts_cancelled,
      finished: sync.accounts_finished,
      total: sync.accounts_total,
      zonesTotal: sync.zones_total,
      retryableFailed: sync.retryable_failed,
      inFlight: sync.in_flight,
    };
  }
  const done = rows.filter((row) => row.status === "done").length;
  const failed = rows.filter((row) => row.status === "error").length;
  const cancelled = rows.filter((row) => row.status === "cancelled").length;
  return {
    done,
    failed,
    cancelled,
    finished: done + failed + cancelled,
    total: rows.length,
    zonesTotal: rows
      .filter((row) => row.status === "done")
      .reduce((sum, row) => sum + row.zones_total, 0),
    retryableFailed: rows.filter(
      (row) => row.status === "error" && row.retryable,
    ).length,
    inFlight: rows
      .filter((row) => row.status === "syncing")
      .map((row) => row.account),
  };
}

export default function ZoneDirectorySyncPanel({
  scope,
  accounts,
  onNotify,
}: {
  scope: string;
  accounts: Account[];
  onNotify: (message: string) => void;
}) {
  const directoryQuery = useZoneDirectory();
  const syncQuery = useZoneDirectorySync();
  const settingsQuery = useZoneDirectorySettings();
  const startSync = useStartDirectorySync();
  const cancelSync = useCancelDirectorySync();
  const [expanded, setExpanded] = useState(false);

  const allScope = isAllAccounts(scope);
  const directory = directoryQuery.data;
  const sync = syncQuery.data;
  const scopeRows = useMemo(
    () =>
      sync
        ? allScope
          ? sync.accounts
          : sync.accounts.filter((row) => row.account === scope)
        : [],
    [sync, allScope, scope],
  );
  const scopeAccount = directory?.accounts.find(
    (row) => row.account === scope,
  );
  const hasCache = allScope
    ? Boolean(directory?.accounts.some((row) => Boolean(row.synced_at)))
    : Boolean(scopeAccount?.synced_at);
  const hasScopeRow = allScope || scopeRows.length > 0;
  const displayStatus = hasScopeRow && sync ? sync.status : "idle";
  const scopeActive =
    isDirectorySyncActive(displayStatus) &&
    (allScope || scopeRows.length > 0);
  const counts = scopedCounts(sync, scopeRows, allScope);
  const workers = sync?.params.account_workers ?? 4;
  const activeSlots = counts.inFlight.slice(0, workers);
  const failedAccounts = scopeRows
    .filter((row) => row.status === "error")
    .map((row) => row.account);
  const retryWaiting = scopeRows.filter(
    (row) => row.status === "syncing" && Boolean(row.retry_kind),
  );
  const lastSyncAt = allScope
    ? (directory?.accounts
        .map((row) => row.synced_at)
        .filter(Boolean)
        .sort()
        .at(-1) ?? "")
    : (scopeAccount?.synced_at ?? "");
  const progressPercent =
    counts.total > 0
      ? Math.min(100, Math.round((counts.finished / counts.total) * 100))
      : 0;
  const autoSyncEnabled = settingsQuery.data?.auto_sync_enabled === true;
  const manualMode = !autoSyncEnabled && !settingsQuery.isPending;
  const statusText = manualMode && displayStatus === "idle"
    ? hasCache
      ? "已加载缓存 · 手动模式"
      : "等待手动同步"
    : sync
      ? syncStatusLabel(displayStatus, hasCache)
      : "读取同步状态…";
  const tone = scopeActive
    ? "running"
    : displayStatus === "done"
      ? "done"
      : displayStatus === "failed"
        ? "failed"
        : displayStatus === "partial" || displayStatus === "cancelled"
          ? "warning"
          : "muted";
  const scopeLabel = allScope
    ? `全部账号（${accounts.length} 个）`
    : scope;
  const events = useMemo(() => {
    if (!sync) return [];
    if (allScope) return sync.events;
    return sync.events.filter(
      (event) => !event.account || event.account === scope,
    );
  }, [sync, allScope, scope]);
  const startLabel = allScope ? "同步全部" : "同步当前账号";
  const retryLabel = allScope ? "重新同步全部" : "重新同步当前账号";
  const actionBusy = startSync.isPending || cancelSync.isPending;

  useEffect(() => {
    if (scopeActive || ["partial", "failed", "cancelled"].includes(displayStatus)) {
      setExpanded(true);
    } else if (displayStatus === "done") {
      setExpanded(false);
    }
  }, [displayStatus, sync?.sync_id, scope, scopeActive]);

  function runManualSync() {
    if (actionBusy || scopeActive) return;
    void startSync
      .mutateAsync({
        accounts: allScope ? [] : [scope],
        stale_only: false,
      })
      .catch((error) => onNotify("同步失败：" + apiErrorText(error)));
  }

  function runRetryFailed() {
    if (actionBusy || failedAccounts.length === 0) return;
    void startSync
      .mutateAsync({ accounts: failedAccounts, stale_only: false })
      .then(() => onNotify(`已开始重试 ${failedAccounts.length} 个失败账号`))
      .catch((error) => onNotify("重试失败：" + apiErrorText(error)));
  }

  const canCancel = displayStatus === "pending" || displayStatus === "running";

  function runCancel() {
    if (actionBusy || !canCancel) return;
    void cancelSync
      .mutateAsync()
      .catch((error) => onNotify("取消失败：" + apiErrorText(error)));
  }

  return (
    <section
      className={`zone-directory-sync-panel is-${tone}${
        expanded ? "" : " is-collapsed"
      }`}
      data-zone-directory-sync-panel
      data-sync-status={displayStatus}
      data-sync-scope={allScope ? ALL_ACCOUNTS : scope}
      data-sync-expanded={expanded ? "true" : "false"}
      aria-label="域名目录同步"
      aria-busy={scopeActive || undefined}
    >
      <div className="zone-directory-sync-summary">
        <div className="zone-directory-sync-head">
          <div className="zone-directory-sync-title-row">
            <span className="zone-directory-sync-title">
              {scopeActive ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : displayStatus === "done" ? (
                <CheckCircle2 size={14} aria-hidden="true" />
              ) : displayStatus === "failed" ? (
                <XCircle size={14} aria-hidden="true" />
              ) : displayStatus === "partial" ||
                displayStatus === "cancelled" ? (
                <AlertTriangle size={14} aria-hidden="true" />
              ) : (
                <Info size={14} aria-hidden="true" />
              )}
              {statusText}
            </span>
            {expanded && (
              <>
                <span className="zone-directory-sync-scope">{scopeLabel}</span>
                {sync?.sync_id && (
                  <span className="zone-directory-sync-id">{sync.sync_id}</span>
                )}
                {sync?.stale_only && (
                  <span
                    className="zone-directory-sync-tag"
                    data-directory-sync-tag="auto"
                  >
                    自动同步
                  </span>
                )}
                {sync?.sync_id && !sync.stale_only && (
                  <span
                    className="zone-directory-sync-tag is-manual"
                    data-directory-sync-tag="manual"
                  >
                    手动同步
                  </span>
                )}
              </>
            )}
          </div>
          <div className="zone-directory-sync-actions">
            {scopeActive ? (
              <>
                <button
                  type="button"
                  className="button ghost"
                  onClick={runCancel}
                  disabled={actionBusy || !canCancel}
                  data-directory-sync-cancel
                >
                  {cancelSync.isPending || displayStatus === "cancelling" ? (
                    <Loader2 size={14} className="spin" aria-hidden="true" />
                  ) : (
                    <XCircle size={14} aria-hidden="true" />
                  )}
                  {cancelSync.isPending
                    ? "取消中…"
                    : displayStatus === "cancelling"
                      ? "正在取消…"
                      : "取消同步"}
                </button>
                <button
                  type="button"
                  className="button ghost"
                  disabled
                  data-directory-sync-start
                >
                  <RefreshCw size={14} aria-hidden="true" />
                  {startLabel}
                </button>
              </>
            ) : counts.failed > 0 ? (
              <button
                type="button"
                className="button primary"
                onClick={runRetryFailed}
                disabled={actionBusy}
                data-directory-sync-retry
              >
                {startSync.isPending ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <RotateCcw size={14} aria-hidden="true" />
                )}
                {startSync.isPending
                  ? "提交中…"
                  : `重试失败账号（${counts.failed}）`}
              </button>
            ) : (
              <button
                type="button"
                className="button ghost"
                onClick={runManualSync}
                disabled={actionBusy}
                data-directory-sync-start
              >
                {startSync.isPending ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <RefreshCw size={14} aria-hidden="true" />
                )}
                {startSync.isPending
                  ? "提交中…"
                  : displayStatus === "cancelled"
                    ? retryLabel
                    : startLabel}
              </button>
            )}
            <button
              type="button"
              className="button ghost zone-directory-sync-toggle"
              onClick={() => setExpanded((value) => !value)}
              aria-expanded={expanded}
              data-directory-sync-toggle
            >
              {expanded ? (
                <ChevronUp size={14} aria-hidden="true" />
              ) : (
                <ChevronDown size={14} aria-hidden="true" />
              )}
              {expanded ? "收起详情" : "查看详情"}
            </button>
          </div>
        </div>
        {expanded && (
          <>
            <div className="zone-directory-sync-progress-row">
              <div
                className={`progress-track zone-directory-sync-progress${
                  displayStatus === "done"
                    ? " done"
                    : displayStatus === "failed"
                      ? " failed"
                      : ""
                }`}
                role="progressbar"
                aria-label="账号同步进度"
                aria-valuemin={0}
                aria-valuemax={Math.max(1, counts.total)}
                aria-valuenow={counts.finished}
                aria-valuetext={`已完成 ${counts.finished}/${counts.total} 个账号`}
              >
                <span style={{ width: `${progressPercent}%` }} />
              </div>
              <span className="zone-directory-sync-count">
                已完成 {counts.finished}/{counts.total} 个账号
              </span>
            </div>
            <div className="zone-directory-sync-meta">
              <span className="remove-zones-concurrency-badge">
                并发 {workers}
              </span>
              <span
                className="remove-zones-slots zone-directory-sync-slots"
                aria-label={`并发槽位 ${activeSlots.length}/${workers}`}
              >
                {Array.from({ length: workers }).map((_, index) => {
                  const accountName = activeSlots[index];
                  return (
                    <span
                      key={index}
                      className={`remove-zones-slot${accountName ? " is-active" : ""}`}
                      data-sync-slot={accountName ? "active" : "idle"}
                      title={accountName || "空闲槽位"}
                      aria-label={accountName || "空闲槽位"}
                    />
                  );
                })}
              </span>
              <span>
                已读取 <strong>{counts.zonesTotal}</strong> 个域名
              </span>
              <span>用时 {formatElapsed(sync?.elapsed_ms ?? 0)}</span>
              {lastSyncAt && (
                <span>上次同步 {formatCacheTime(lastSyncAt)}</span>
              )}
              {retryWaiting.length > 0 && (
                <span className="zone-directory-sync-retry-note">
                  <AlertTriangle size={12} aria-hidden="true" />
                  {retryWaiting
                    .map(
                      (row) =>
                        `${row.account} 等待 ${row.retry_delay} 秒重试`,
                    )
                    .join("；")}
                </span>
              )}
            </div>
            {sync?.error && (
              <p className="zone-directory-sync-error" role="alert">
                {sync.error}
              </p>
            )}
          </>
        )}
        {syncQuery.error && (
          <div className="error-inline zone-directory-sync-error" role="alert">
            <span>同步状态读取失败：{apiErrorText(syncQuery.error)}</span>
            <button
              type="button"
              className="link-button"
              onClick={() => void syncQuery.refetch()}
              disabled={syncQuery.isFetching}
            >
              {syncQuery.isFetching ? "重试中…" : "重试"}
            </button>
          </div>
        )}
      </div>

      {expanded && (
        <div className="zone-directory-sync-details">
          {scopeRows.length > 0 ? (
            <div
              className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-account zone-directory-sync-table-wrap"
              role="region"
              aria-label="账号同步明细"
              tabIndex={0}
            >
              <table className="zone-result-table moved-removal-table zone-directory-sync-table">
                <thead>
                  <tr>
                    <th scope="col" className="moved-removal-col-seq">
                      序号
                    </th>
                    <th scope="col" className="zone-directory-sync-col-account">
                      账号
                    </th>
                    <th scope="col" className="moved-removal-col-status">
                      状态
                    </th>
                    <th scope="col" className="moved-removal-col-total">
                      Zone 总数
                    </th>
                    <th scope="col" className="zone-directory-sync-col-elapsed">
                      耗时
                    </th>
                    <th scope="col" className="moved-removal-col-message">
                      说明
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {scopeRows.map((row, index) => (
                    <tr
                      key={row.account}
                      className={accountRowClass(row.status)}
                      data-directory-sync-account={row.account}
                      data-directory-sync-state={row.status}
                    >
                      <td className="moved-removal-seq">{index + 1}</td>
                      <td
                        className="moved-removal-account"
                        title={row.account}
                      >
                        {row.account}
                      </td>
                      <td className="moved-removal-status">
                        <span
                          className={`status-pill ${accountStatusTone(row.status)}`}
                        >
                          <AccountStatusIcon status={row.status} />
                          {syncAccountStatusLabel(row.status)}
                        </span>
                      </td>
                      <td className="moved-removal-count">
                        {row.status === "done" ? row.zones_total : "—"}
                      </td>
                      <td className="zone-directory-sync-elapsed">
                        {row.status === "pending"
                          ? "—"
                          : formatElapsed(row.elapsed_ms)}
                      </td>
                      <td
                        className={`moved-removal-message${
                          row.status === "error" ? " is-error" : ""
                        }`}
                        title={accountMessage(row)}
                      >
                        {accountMessage(row)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="zone-directory-sync-empty">
              当前范围暂无同步明细；点击“{startLabel}”读取账号域名。
            </p>
          )}
          <SyncLog events={events} live={scopeActive} />
        </div>
      )}
    </section>
  );
}
