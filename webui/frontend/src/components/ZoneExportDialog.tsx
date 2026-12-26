import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Info,
  Loader2,
  RefreshCw,
  RotateCcw,
  X,
  XCircle,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type {
  ApiZoneExportAccount,
  ApiZoneExportItem,
  ApiZoneExportSnapshot,
} from "../types";
import { ApiError } from "../api/client";
import {
  downloadZoneExportTask,
  isZoneExportActive,
  isZoneExportTerminal,
  useCancelZoneExportTask,
  useRetryZoneExportTask,
  useZoneExportTask,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import { clearStoredZoneExportId } from "../shared/zoneExport";
import { formatCacheTime, formatEventTime } from "../shared/zoneDirectory";
import { useDialogFocus } from "../shared/useDialogFocus";

function exportStatusLabel(status: string): string {
  if (status === "pending") return "等待导出";
  if (status === "discovering") return "正在读取账号域名列表";
  if (status === "running") return "正在导出域名信息";
  if (status === "cancelling") return "正在取消导出";
  if (status === "done") return "导出完成";
  if (status === "partial") return "部分完成";
  if (status === "failed") return "导出失败";
  if (status === "cancelled") return "已取消";
  return "正在读取导出状态";
}

function discoveryActive(task: ApiZoneExportSnapshot): boolean {
  return (
    task.status === "discovering" ||
    (task.status === "cancelling" &&
      task.accounts.some((row) => row.status === "discovering"))
  );
}

function itemStatusLabel(
  item: ApiZoneExportItem,
  terminal: boolean,
): string {
  if (item.status === "running") return "导出中…";
  if (item.status === "done") return item.kind === "account" ? "已恢复" : "已读取";
  if (item.status === "error") return "失败";
  if (item.status === "cancelled") return "已取消";
  return terminal ? "未执行" : "等待";
}

function itemStatusTone(item: ApiZoneExportItem): string {
  if (item.status === "running") return "running";
  if (item.status === "done") return "done";
  if (item.status === "error") return "failed";
  if (item.status === "cancelled") return "warning";
  return "muted";
}

function itemRowClass(item: ApiZoneExportItem): string {
  if (item.status === "running") return "is-active";
  if (item.status === "done") return "is-removed";
  if (item.status === "error") return "is-error";
  return "is-muted";
}

function ItemStatusIcon({ item }: { item: ApiZoneExportItem }) {
  if (item.status === "running") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (item.status === "done") {
    return <CheckCircle2 size={11} aria-hidden="true" />;
  }
  if (item.status === "error") {
    return <AlertTriangle size={11} aria-hidden="true" />;
  }
  if (item.status === "cancelled") {
    return <XCircle size={11} aria-hidden="true" />;
  }
  return <Clock size={11} aria-hidden="true" />;
}

function itemMessage(item: ApiZoneExportItem, terminal: boolean): string {
  if (item.status === "pending") return terminal ? "未执行" : "等待读取";
  if (item.status === "running") {
    if (item.retry_kind) {
      return item.message || `等待 ${item.retry_delay} 秒后重试`;
    }
    return "正在读取域名详情与邮箱转发摘要…";
  }
  if (item.status === "error") {
    return `${item.message || "导出失败"}${item.retryable ? "（可重试）" : ""}`;
  }
  if (item.status === "cancelled") {
    return item.message || "已取消，未完成导出";
  }
  return item.message || "已读取域名信息";
}

function accountStatusLabel(status: string): string {
  if (status === "pending") return "等待读取";
  if (status === "discovering") return "读取中…";
  if (status === "done") return "已读取";
  if (status === "error") return "失败";
  if (status === "cancelled") return "已取消";
  return status;
}

function accountTone(status: string): string {
  if (status === "discovering") return "running";
  if (status === "done") return "done";
  if (status === "error") return "failed";
  if (status === "cancelled") return "warning";
  return "muted";
}

function accountMessage(row: ApiZoneExportAccount): string {
  if (row.status === "discovering") {
    if (row.retry_kind) {
      return `等待 ${row.retry_delay} 秒后重试`;
    }
    return "正在读取该账号的域名列表…";
  }
  if (row.status === "error") {
    return `${row.error || "读取域名列表失败"}${row.retryable ? "（可重试）" : ""}`;
  }
  if (row.status === "done") return `已读取 ${row.zones_total} 个域名`;
  if (row.status === "cancelled") return "已取消";
  return "等待读取";
}

function outcomeMeta(task: ApiZoneExportSnapshot): {
  tone: "is-done" | "is-warning" | "is-failed";
  icon: ReactNode;
  title: string;
  description: string;
  barTone: string;
} {
  if (task.status === "done") {
    return {
      tone: "is-done",
      icon: <CheckCircle2 size={18} aria-hidden="true" />,
      title: `导出完成（${task.done} 个条目）`,
      description:
        "CSV 已生成；每行包含数据读取时间 synced_at 与文件生成时间 exported_at，请以这两个时间判断数据新鲜度。",
      barTone: "done",
    };
  }
  if (task.status === "partial") {
    return {
      tone: "is-warning",
      icon: <AlertTriangle size={18} aria-hidden="true" />,
      title: `部分完成：成功 ${task.done} 个，失败 ${task.failed} 个`,
      description:
        task.retryable_failed > 0
          ? `失败项中有 ${task.retryable_failed} 个可重试；失败项会作为显式错误行写入 CSV（error 列），可重试后再下载。`
          : "失败项会作为显式错误行写入 CSV（error 列），请查看说明后处理。",
      barTone: "partial",
    };
  }
  if (task.status === "failed") {
    return {
      tone: "is-failed",
      icon: <XCircle size={18} aria-hidden="true" />,
      title: task.error ? `导出失败：${task.error}` : "导出失败",
      description:
        task.failed > 0
          ? "失败项会作为显式错误行写入 CSV（error 列）；可查看说明后重试或重新发起导出。"
          : "没有生成可下载的数据，请查看错误说明后重试或重新发起导出。",
      barTone: "failed",
    };
  }
  return {
    tone: "is-warning",
    icon: <XCircle size={18} aria-hidden="true" />,
    title: "导出已取消",
    description: `已完成 ${task.done} 个，已取消 ${task.cancelled} 个，失败 ${task.failed} 个；取消任务不提供下载，请关闭后重新发起导出。`,
    barTone: "cancelled",
  };
}

export default function ZoneExportDialog({
  taskId,
  onClose,
  onNotify,
}: {
  taskId: string;
  onClose: () => void;
  onNotify: (message: string) => void;
}) {
  const taskQuery = useZoneExportTask(taskId);
  const cancelTask = useCancelZoneExportTask();
  const retryTask = useRetryZoneExportTask();
  const [task, setTask] = useState<ApiZoneExportSnapshot | null>(
    () => taskQuery.data ?? null,
  );
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
  const [downloadNote, setDownloadNote] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [blockedNotice, setBlockedNotice] = useState("");
  const actionLockRef = useRef(false);
  const footerCloseRef = useRef<HTMLButtonElement>(null);
  const terminalFocusedRef = useRef(false);

  useEffect(() => {
    if (taskQuery.data) setTask(taskQuery.data);
  }, [taskQuery.data]);

  useEffect(() => {
    if (expired) return;
    if (
      taskQuery.error instanceof ApiError &&
      taskQuery.error.status === 404
    ) {
      clearStoredZoneExportId();
      setExpired(true);
      setError("");
    }
  }, [expired, taskQuery.error]);

  const currentTask = taskQuery.data ?? task;
  const taskLoadError =
    taskId &&
    taskQuery.isError &&
    !(taskQuery.error instanceof ApiError && taskQuery.error.status === 404)
      ? apiErrorText(taskQuery.error)
      : "";
  const loadingRestored =
    Boolean(taskId) &&
    taskQuery.isPending &&
    !currentTask &&
    !expired &&
    !taskLoadError;
  const active = Boolean(
    currentTask && isZoneExportActive(currentTask.status) && !expired,
  );
  const terminal = Boolean(
    currentTask && isZoneExportTerminal(currentTask.status) && !expired,
  );
  const actionPending = cancelTask.isPending || retryTask.isPending;
  const modalBusy = active || loadingRestored || actionPending || downloading;
  const busyRef = useRef(false);
  busyRef.current = modalBusy;

  useEffect(() => {
    if (!modalBusy) setBlockedNotice("");
  }, [modalBusy]);

  useEffect(() => {
    if (!terminal) {
      terminalFocusedRef.current = false;
      return;
    }
    if (terminalFocusedRef.current) return;
    terminalFocusedRef.current = true;
    const timer = window.setTimeout(() => footerCloseRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [terminal]);

  function requestClose() {
    if (busyRef.current || actionLockRef.current) {
      setBlockedNotice(
        downloading
          ? "正在下载导出文件，请稍候。"
          : "导出进行中，暂不能关闭弹窗；请等待完成或取消导出。",
      );
      return;
    }
    clearStoredZoneExportId();
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

  function handleExpired() {
    clearStoredZoneExportId();
    setExpired(true);
    setError("");
  }

  async function handleCancel() {
    if (!taskId || actionLockRef.current || !currentTask?.can_cancel) return;
    actionLockRef.current = true;
    setError("");
    setBlockedNotice("");
    try {
      const data = await cancelTask.mutateAsync(taskId);
      setTask(data);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) {
        handleExpired();
      } else {
        setError(apiErrorText(cause));
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleRetry() {
    if (!taskId || actionLockRef.current || !currentTask?.can_retry) return;
    actionLockRef.current = true;
    setError("");
    setDownloadNote("");
    setBlockedNotice("");
    try {
      const data = await retryTask.mutateAsync(taskId);
      setTask(data);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) {
        handleExpired();
      } else {
        setError(apiErrorText(cause));
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleDownload() {
    if (!taskId || actionLockRef.current || !currentTask?.can_download) return;
    actionLockRef.current = true;
    setDownloading(true);
    setError("");
    setBlockedNotice("");
    try {
      const meta = await downloadZoneExportTask(taskId);
      const suffix =
        meta.errors > 0 ? `，含 ${meta.errors} 行错误行` : "";
      const note = `已下载 ${meta.filename}（${meta.rows} 行${suffix}）`;
      setDownloadNote(note);
      onNotify(note);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) {
        handleExpired();
      } else if (cause instanceof ApiError && cause.status === 409) {
        setError(apiErrorText(cause));
      } else {
        setError("下载失败：" + apiErrorText(cause));
      }
    } finally {
      setDownloading(false);
      actionLockRef.current = false;
    }
  }

  const outcome = currentTask && terminal ? outcomeMeta(currentTask) : null;
  const discovering = Boolean(currentTask && discoveryActive(currentTask));
  const statusLabel = expired
    ? "任务已失效"
    : currentTask
      ? exportStatusLabel(currentTask.status)
      : loadingRestored
        ? "正在读取导出状态…"
        : taskLoadError
          ? "导出状态读取失败"
          : exportStatusLabel("pending");
  const concurrency = Math.max(1, currentTask?.params.workers ?? 4);
  const inFlight = currentTask?.in_flight ?? [];
  const activeCount = Math.min(inFlight.length, concurrency);
  const usingAccounts = Boolean(
    currentTask &&
      currentTask.scope === "all" &&
      (discovering || currentTask.items.length === 0),
  );
  const progressDone =
    currentTask && usingAccounts
      ? currentTask.accounts_finished
      : (currentTask?.finished ?? 0);
  const progressTotal =
    currentTask && usingAccounts
      ? currentTask.accounts_total
      : (currentTask?.total ?? 0);
  const progressPercent =
    currentTask && progressTotal > 0
      ? Math.min(100, Math.round((progressDone / progressTotal) * 100))
      : 0;
  const progressUnit = usingAccounts ? "个账号" : "个域名";
  const scopeTitle =
    currentTask?.scope === "all"
      ? `全部已配置账号（${currentTask.accounts_total} 个）`
      : `所选 ${currentTask?.total ?? 0} 个域名`;
  const closeHint = active
    ? "导出进行中，完成后可关闭弹窗；需要提前结束请点击“取消导出”。"
    : loadingRestored
      ? "正在读取导出任务状态，暂不能关闭弹窗。"
      : downloading
        ? "正在下载导出文件，请稍候。"
        : actionPending
          ? "正在提交操作，请稍候。"
          : "";

  return (
    <div
      className="modal-backdrop remove-zones-backdrop"
      role="presentation"
      onClick={requestClose}
    >
      <div
        className="modal remove-zones-modal zone-refresh-modal zone-export-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="zone-export-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
        data-zone-export-dialog
        data-zone-export-id={taskId}
        data-zone-export-status={
          expired ? "expired" : (currentTask?.status ?? "loading")
        }
        aria-busy={modalBusy || undefined}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="zone-export-title">详细导出域名 CSV</h2>
            <p className="modal-subtitle">
              实时读取 Cloudflare 域名详情与邮箱转发摘要，不修改目录快照；CSV 包含每行读取时间与文件生成时间
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={modalBusy}
            aria-label={
              modalBusy ? "导出进行中，暂不能关闭弹窗" : "关闭导出弹窗"
            }
            title={modalBusy ? "导出进行中，暂不能关闭弹窗" : "关闭"}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="modal-body remove-zones-body zone-refresh-body zone-export-body">
          <div className="zone-export-info" data-zone-export-live-note>
            <Info size={14} aria-hidden="true" />
            <span>
              {currentTask?.scope === "selected"
                ? `实时读取所选 ${currentTask.total} 个域名的 zone 详情与邮箱转发摘要（单次最多 1000 个）；数据源标记为 online_live，synced_at 为逐行读取时间，exported_at 为文件生成时间。`
                : "实时读取全部已配置账号的域名列表、zone 详情与邮箱转发摘要，忽略当前搜索与状态筛选；数据源标记为 online_live，synced_at 为逐行读取时间，exported_at 为文件生成时间。"}
            </span>
          </div>

          {expired && (
            <div
              className="inline-warning remove-zones-warning"
              role="alert"
              data-zone-export-expired
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <div>
                <strong>导出任务已失效（WebUI 服务可能已重启）</strong>
                <p>
                  {currentTask
                    ? "下方保留最后一次可见的任务状态；导出不写入目录快照，请关闭后重新发起导出。"
                    : "任务标识已清理；请关闭后重新发起导出。"}
                </p>
              </div>
            </div>
          )}

          {error && (
            <div className="inline-warning" role="alert" data-zone-export-error>
              <AlertTriangle size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {taskLoadError && !currentTask && (
            <div
              className="inline-warning remove-zones-warning"
              role="alert"
              data-zone-export-load-error
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <div>
                <strong>导出任务状态读取失败</strong>
                <p>{taskLoadError}</p>
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => void taskQuery.refetch()}
                  disabled={taskQuery.isFetching}
                >
                  {taskQuery.isFetching ? (
                    <Loader2 size={13} className="spin" aria-hidden="true" />
                  ) : (
                    <RefreshCw size={13} aria-hidden="true" />
                  )}
                  {taskQuery.isFetching ? "重试中…" : "重试"}
                </button>
              </div>
            </div>
          )}

          {loadingRestored && (
            <div
              className="moved-removal-loading"
              role="status"
              aria-live="polite"
              data-zone-export-loading
            >
              <Loader2 size={16} className="spin" aria-hidden="true" />
              正在恢复导出任务 {taskId} 的状态…
            </div>
          )}

          {currentTask && (
            <>
              <div className="zone-directory-sync-summary zone-refresh-summary">
                <div className="zone-directory-sync-title-row">
                  <span
                    className={`zone-directory-sync-title zone-refresh-title is-${currentTask.status}`}
                  >
                    {active ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : currentTask.status === "done" ? (
                      <CheckCircle2 size={14} aria-hidden="true" />
                    ) : currentTask.status === "failed" ? (
                      <XCircle size={14} aria-hidden="true" />
                    ) : currentTask.status === "partial" ||
                      currentTask.status === "cancelled" ? (
                      <AlertTriangle size={14} aria-hidden="true" />
                    ) : (
                      <Info size={14} aria-hidden="true" />
                    )}
                    {statusLabel}
                  </span>
                  <span className="zone-directory-sync-id">
                    {currentTask.task_id}
                  </span>
                  <span className="zone-directory-sync-tag">
                    {scopeTitle}
                  </span>
                  <span className="zone-directory-sync-tag">
                    第 {currentTask.run_seq} 轮
                  </span>
                </div>

                <div className="zone-directory-sync-progress-row">
                  <div
                    className={`progress-track remove-zones-progress zone-directory-sync-progress ${
                      outcome?.barTone ?? ""
                    }`}
                    role="progressbar"
                    aria-label="域名详细导出进度"
                    aria-valuemin={0}
                    aria-valuemax={Math.max(1, progressTotal)}
                    aria-valuenow={progressDone}
                    aria-valuetext={`已完成 ${progressDone}/${progressTotal} ${progressUnit}`}
                    data-zone-export-progress
                  >
                    <span style={{ width: `${progressPercent}%` }} />
                  </div>
                  <span className="zone-directory-sync-count">
                    {usingAccounts
                      ? `已读取 ${progressDone}/${progressTotal} 个账号`
                      : `已完成 ${progressDone}/${progressTotal} 个域名`}
                  </span>
                </div>

                <div className="remove-zones-live zone-refresh-live">
                  <div className="remove-zones-live-head">
                    <span className="remove-zones-live-title">
                      {active ? (
                        <Loader2
                          size={14}
                          className="spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Info size={14} aria-hidden="true" />
                      )}
                      {active && currentTask.status === "cancelling"
                        ? "正在取消导出"
                        : discovering
                          ? "正在读取账号域名列表"
                          : active
                            ? "正在导出域名详细信息"
                            : `导出${exportStatusLabel(currentTask.status).replace(/^导出/, "") || "结果"}`}
                    </span>
                    <span className="remove-zones-concurrency-badge">
                      并发 {concurrency}
                    </span>
                  </div>
                  <div
                    className="remove-zones-slots"
                    aria-label={`导出并发槽位 ${activeCount}/${concurrency}`}
                    data-zone-export-slots
                  >
                    {Array.from({ length: concurrency }).map((_, index) => (
                      <span
                        key={index}
                        className={`remove-zones-slot${
                          index < activeCount ? " is-active" : ""
                        }`}
                        data-zone-export-slot={
                          index < activeCount ? "active" : "idle"
                        }
                        title={inFlight[index] || "空闲槽位"}
                        aria-label={inFlight[index] || "空闲槽位"}
                      />
                    ))}
                    <span className="remove-zones-live-count">
                      进行中 {activeCount}/{concurrency}
                    </span>
                  </div>
                  <div className="remove-zones-live-stats" data-zone-export-stats>
                    {usingAccounts && (
                      <span>
                        账号{" "}
                        <strong>
                          {currentTask.accounts_finished}/
                          {currentTask.accounts_total}
                        </strong>
                      </span>
                    )}
                    {currentTask.scope === "all" && currentTask.accounts_failed > 0 && (
                      <span>
                        失败账号{" "}
                        <strong className="is-danger">
                          {currentTask.accounts_failed}
                        </strong>
                      </span>
                    )}
                    <span>
                      完成 <strong>{currentTask.done}</strong>
                    </span>
                    <span>
                      失败{" "}
                      <strong
                        className={
                          currentTask.failed > 0 ? "is-danger" : undefined
                        }
                      >
                        {currentTask.failed}
                      </strong>
                    </span>
                    {currentTask.retryable_failed > 0 && (
                      <span>
                        可重试{" "}
                        <strong>{currentTask.retryable_failed}</strong>
                      </span>
                    )}
                    <span>
                      取消 <strong>{currentTask.cancelled}</strong>
                    </span>
                    <span>
                      总条目 <strong>{currentTask.total}</strong>
                    </span>
                    <span>
                      用时{" "}
                      <strong>{formatElapsed(currentTask.elapsed_ms)}</strong>
                    </span>
                  </div>
                  {inFlight.length > 0 && (
                    <p
                      className="moved-removal-current zone-refresh-active"
                      data-zone-export-active
                    >
                      {usingAccounts ? "正在读取：" : "当前导出："}
                      {inFlight.slice(0, concurrency).join("、")}
                    </p>
                  )}
                </div>

                {outcome && (
                  <div
                    className={`remove-zones-result ${outcome.tone}`}
                    role="status"
                    data-zone-export-outcome={currentTask.status}
                  >
                    {outcome.icon}
                    <div>
                      <strong>{outcome.title}</strong>
                      <p>{outcome.description}</p>
                      {currentTask.exported_at && (
                        <p data-zone-export-exported-at>
                          文件生成时间：
                          {formatCacheTime(currentTask.exported_at)}（
                          {currentTask.exported_at}）
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {downloadNote && (
                  <p
                    className="form-hint"
                    role="status"
                    data-zone-export-download-note
                  >
                    {downloadNote}
                  </p>
                )}

                {currentTask.error && !outcome && (
                  <p className="zone-directory-sync-error" role="alert">
                    {currentTask.error}
                  </p>
                )}
              </div>

              {currentTask.scope === "all" &&
                currentTask.accounts.length > 0 &&
                (discovering || currentTask.items.length === 0) && (
                  <section
                    className="moved-removal-section"
                    aria-label="账号域名列表读取明细"
                  >
                    <div className="moved-removal-section-head">
                      <strong>账号读取明细</strong>
                      <span>
                        已读取 {currentTask.accounts_finished}/
                        {currentTask.accounts_total} 个账号 · 失败{" "}
                        {currentTask.accounts_failed}
                      </span>
                    </div>
                    <div
                      className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-progress zone-refresh-table-wrap"
                      role="region"
                      aria-label="账号域名列表读取明细表"
                      tabIndex={0}
                      data-zone-export-accounts-wrap
                    >
                      <table className="zone-result-table moved-removal-table zone-refresh-table">
                        <thead>
                          <tr>
                            <th scope="col" className="moved-removal-col-seq">
                              序号
                            </th>
                            <th scope="col" className="moved-removal-col-account">
                              账号
                            </th>
                            <th scope="col" className="moved-removal-col-status">
                              状态
                            </th>
                            <th scope="col" className="moved-removal-col-domain">
                              域名数
                            </th>
                            <th scope="col" className="moved-removal-col-message">
                              说明
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {currentTask.accounts.map((row, index) => {
                            const message = accountMessage(row);
                            return (
                              <tr
                                key={row.account}
                                className={
                                  row.status === "discovering"
                                    ? "is-active"
                                    : row.status === "error"
                                      ? "is-error"
                                      : row.status === "done"
                                        ? "is-removed"
                                        : "is-muted"
                                }
                                data-zone-export-account={row.account}
                                data-zone-export-account-state={row.status}
                              >
                                <td className="moved-removal-seq">
                                  {index + 1}
                                </td>
                                <td
                                  className="moved-removal-account"
                                  title={row.account}
                                >
                                  {row.account}
                                </td>
                                <td className="moved-removal-status">
                                  <span
                                    className={`status-pill ${accountTone(row.status)}`}
                                  >
                                    {row.status === "discovering" && (
                                      <Loader2
                                        size={11}
                                        className="spin"
                                        aria-hidden="true"
                                      />
                                    )}
                                    {row.status === "done" && (
                                      <CheckCircle2
                                        size={11}
                                        aria-hidden="true"
                                      />
                                    )}
                                    {row.status === "error" && (
                                      <AlertTriangle
                                        size={11}
                                        aria-hidden="true"
                                      />
                                    )}
                                    {row.status === "cancelled" && (
                                      <XCircle
                                        size={11}
                                        aria-hidden="true"
                                      />
                                    )}
                                    {row.status === "pending" && (
                                      <Clock size={11} aria-hidden="true" />
                                    )}
                                    {accountStatusLabel(row.status)}
                                  </span>
                                </td>
                                <td className="moved-removal-domain">
                                  {row.status === "done"
                                    ? row.zones_total
                                    : "—"}
                                </td>
                                <td
                                  className={`moved-removal-message${
                                    row.status === "error" ? " is-error" : ""
                                  }`}
                                  title={message}
                                >
                                  {message}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </section>
                )}

              {currentTask.items.length > 0 && (
                <section
                  className="moved-removal-section"
                  aria-label="域名详细导出明细"
                >
                  <div className="moved-removal-section-head">
                    <strong>导出明细</strong>
                    <span>
                      完成 {currentTask.done} · 失败 {currentTask.failed} · 取消{" "}
                      {currentTask.cancelled} · 共 {currentTask.total} 个条目
                    </span>
                  </div>
                  <div
                    className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-progress zone-refresh-table-wrap"
                    role="region"
                    aria-label="域名详细导出明细表"
                    tabIndex={0}
                    data-zone-export-table-wrap
                  >
                    <table className="zone-result-table moved-removal-table zone-refresh-table">
                      <thead>
                        <tr>
                          <th scope="col" className="moved-removal-col-seq">
                            序号
                          </th>
                          <th scope="col" className="moved-removal-col-account">
                            账号
                          </th>
                          <th scope="col" className="moved-removal-col-domain">
                            域名
                          </th>
                          <th scope="col" className="moved-removal-col-status">
                            状态
                          </th>
                          <th scope="col" className="moved-removal-col-message">
                            说明
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {currentTask.items.map((item) => {
                          const terminalForItem =
                            expired || isZoneExportTerminal(currentTask.status);
                          const message = itemMessage(item, terminalForItem);
                          const zoneLabel =
                            item.kind === "account"
                              ? "账号域名列表"
                              : item.zone || item.zone_id;
                          return (
                            <tr
                              key={`${item.index}:${item.account}:${item.zone_id}:${item.kind}`}
                              className={itemRowClass(item)}
                              data-zone-export-item={`${item.account}/${item.zone_id}`}
                              data-zone-export-item-kind={item.kind}
                              data-zone-export-account={item.account}
                              data-zone-export-state={item.status}
                            >
                              <td className="moved-removal-seq">
                                {item.index + 1}
                              </td>
                              <td
                                className="moved-removal-account"
                                title={item.account}
                              >
                                {item.account}
                              </td>
                              <td
                                className="moved-removal-domain"
                                title={
                                  item.kind === "account"
                                    ? "账号级域名列表读取"
                                    : `${item.zone || item.zone_id}（${item.zone_id}）`
                                }
                              >
                                {zoneLabel}
                              </td>
                              <td className="moved-removal-status">
                                <span
                                  className={`status-pill ${itemStatusTone(item)}`}
                                >
                                  <ItemStatusIcon item={item} />
                                  {itemStatusLabel(item, terminalForItem)}
                                </span>
                              </td>
                              <td
                                className={`moved-removal-message${
                                  item.status === "error" ? " is-error" : ""
                                }`}
                                title={message}
                              >
                                {message}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {currentTask.events.length > 0 && (
                <details
                  className="moved-removal-events"
                  data-zone-export-events
                >
                  <summary>执行记录（{currentTask.events.length}）</summary>
                  <ol className="scan-events">
                    {currentTask.events.map((event, index) => (
                      <li
                        className={`scan-event ${event.level}`}
                        key={`${event.ts}-${index}`}
                      >
                        <time>{formatEventTime(event.ts)}</time>
                        {event.account && (
                          <span className="step-chip">{event.account}</span>
                        )}
                        <span>{event.message}</span>
                      </li>
                    ))}
                  </ol>
                </details>
              )}
            </>
          )}
        </div>

        <footer className="modal-actions zone-refresh-actions">
          <span
            className="field-hint zone-refresh-close-hint"
            role={blockedNotice ? "status" : undefined}
            data-zone-export-close-hint
          >
            {modalBusy ? blockedNotice || closeHint : ""}
          </span>
          <span className="modal-action-spacer" />
          {active && currentTask && (
            <button
              type="button"
              className="button ghost"
              onClick={() => void handleCancel()}
              disabled={
                actionPending ||
                !currentTask.can_cancel ||
                currentTask.status === "cancelling"
              }
              data-zone-export-cancel
            >
              {actionPending ||
              currentTask.status === "cancelling" ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <XCircle size={14} aria-hidden="true" />
              )}
              {currentTask.status === "cancelling"
                ? "正在取消…"
                : actionPending
                  ? "取消中…"
                  : "取消导出"}
            </button>
          )}
          {terminal && currentTask?.can_retry && (
            <button
              type="button"
              className="button ghost"
              onClick={() => void handleRetry()}
              disabled={actionPending || downloading}
              data-zone-export-retry
            >
              {actionPending ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <RotateCcw size={14} aria-hidden="true" />
              )}
              {actionPending
                ? "提交中…"
                : `重试失败项（${currentTask.retryable_failed}）`}
            </button>
          )}
          {terminal && currentTask?.can_download && (
            <button
              type="button"
              className="button primary"
              onClick={() => void handleDownload()}
              disabled={downloading || actionPending}
              data-zone-export-download
            >
              {downloading ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <Download size={14} aria-hidden="true" />
              )}
              {downloading ? "下载中…" : "下载 CSV"}
            </button>
          )}
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
            disabled={modalBusy}
            ref={footerCloseRef}
            title={
              modalBusy ? "导出进行中，暂不能关闭弹窗" : "关闭弹窗"
            }
            data-zone-export-close
          >
            <X size={14} aria-hidden="true" />
            关闭
          </button>
        </footer>
      </div>
    </div>
  );
}
