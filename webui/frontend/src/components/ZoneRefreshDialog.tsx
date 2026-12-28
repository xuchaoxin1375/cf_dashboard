import {
  AlertTriangle,
  CheckCircle2,
  Clock,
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
  ApiZoneRefreshItem,
  ApiZoneRefreshSnapshot,
} from "../types";
import { ApiError } from "../api/client";
import {
  isZoneRefreshActive,
  isZoneRefreshTerminal,
  useCancelZoneRefreshTask,
  useRetryZoneRefreshTask,
  useZoneRefreshTask,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import { clearStoredZoneRefreshId } from "../shared/zoneRefresh";
import { formatEventTime } from "../shared/zoneDirectory";
import { useDialogFocus } from "../shared/useDialogFocus";

function refreshStatusLabel(status: string): string {
  if (status === "pending") return "等待刷新";
  if (status === "running") return "正在刷新";
  if (status === "cancelling") return "正在取消";
  if (status === "done") return "刷新完成";
  if (status === "partial") return "部分完成";
  if (status === "failed") return "刷新失败";
  if (status === "cancelled") return "已取消";
  return "正在读取刷新状态";
}

function itemStatusLabel(
  item: ApiZoneRefreshItem,
  terminal: boolean,
): string {
  if (item.status === "refreshing") return "刷新中…";
  if (item.status === "done") return "已刷新";
  if (item.status === "removed") return "已移除";
  if (item.status === "error") return "失败";
  if (item.status === "cancelled") return "已取消";
  return terminal ? "未执行" : "等待";
}

function itemStatusTone(item: ApiZoneRefreshItem): string {
  if (item.status === "refreshing") return "running";
  if (item.status === "done" || item.status === "removed") return "done";
  if (item.status === "error") return "failed";
  if (item.status === "cancelled") return "warning";
  return "muted";
}

function itemRowClass(item: ApiZoneRefreshItem): string {
  if (item.status === "refreshing") return "is-active";
  if (item.status === "done" || item.status === "removed")
    return "is-removed";
  if (item.status === "error") return "is-error";
  return "is-muted";
}

function ItemStatusIcon({ item }: { item: ApiZoneRefreshItem }) {
  if (item.status === "refreshing") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (item.status === "done" || item.status === "removed") {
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

function itemMessage(item: ApiZoneRefreshItem, terminal: boolean): string {
  if (item.status === "pending") return terminal ? "未执行" : "等待刷新";
  if (item.status === "refreshing") {
    if (item.retry_kind) {
      return item.message || `等待 ${item.retry_delay} 秒后重试`;
    }
    return "正在读取 zone 信息…";
  }
  if (item.status === "removed") {
    return item.message || "该账号已无此域名，已从目录移除";
  }
  if (item.status === "error") {
    return `${item.message || "刷新失败"}${item.retryable ? "（可重试）" : ""}`;
  }
  if (item.status === "cancelled") {
    return item.message || "已取消，未完成刷新";
  }
  return item.message || "已更新域名信息";
}

function outcomeMeta(task: ApiZoneRefreshSnapshot): {
  tone: "is-done" | "is-warning" | "is-failed";
  icon: ReactNode;
  title: string;
  description: string;
  barTone: string;
} {
  if (task.status === "done") {
    const hasRemoved = task.removed > 0;
    const title = hasRemoved
      ? task.done > 0
        ? `已刷新 ${task.done} 个，移除 ${task.removed} 个失效条目`
        : `已移除 ${task.removed} 个失效条目`
      : `已刷新 ${task.done} 个域名`;
    const description = hasRemoved
      ? task.done > 0
        ? "已刷新域名的名称、状态与 nameservers 已更新到域名目录；确认已不在对应账号的失效条目已从目录移除，其他域名与账号同步时间保持不变。"
        : "所选域名已不在对应账号（可能已迁移或删除），失效条目已从目录移除；其他域名与账号同步时间保持不变。"
      : "所选域名的名称、状态与 nameservers 已更新到域名目录，其他域名与账号同步时间保持不变。";
    return {
      tone: "is-done",
      icon: <CheckCircle2 size={18} aria-hidden="true" />,
      title,
      description,
      barTone: "done",
    };
  }
  if (task.status === "partial") {
    const title =
      task.removed > 0
        ? `已刷新 ${task.done} 个，移除 ${task.removed} 个，失败 ${task.failed} 个`
        : `已刷新 ${task.done} 个，失败 ${task.failed} 个`;
    const base =
      task.removed > 0
        ? "失效条目已从目录移除；失败项保留原目录行"
        : "失败项保留原目录行";
    return {
      tone: "is-warning",
      icon: <AlertTriangle size={18} aria-hidden="true" />,
      title,
      description:
        task.retryable_failed > 0
          ? `${base}，其中 ${task.retryable_failed} 个可重试；可查看说明后重试或重新选择刷新。`
          : `${base}，可按说明处理后重新选择刷新。`,
      barTone: "partial",
    };
  }
  if (task.status === "failed") {
    return {
      tone: "is-failed",
      icon: <XCircle size={18} aria-hidden="true" />,
      title: task.error ? `刷新失败：${task.error}` : "刷新失败",
      description:
        task.done > 0
          ? `已刷新 ${task.done} 个，失败 ${task.failed} 个；已成功项已写入目录，失败项保留原目录行。`
          : "所选域名均未刷新成功；失败项保留原目录行，请查看说明后重试或重新选择刷新。",
      barTone: "failed",
    };
  }
  return {
    tone: "is-warning",
    icon: <XCircle size={18} aria-hidden="true" />,
    title: "刷新已取消",
    description:
      task.removed > 0
        ? `已刷新 ${task.done} 个，移除 ${task.removed} 个，已取消 ${task.cancelled} 个，失败 ${task.failed} 个；已完成的更新与移除已保留在域名目录。`
        : `已完成 ${task.done} 个，已取消 ${task.cancelled} 个，失败 ${task.failed} 个；已完成的更新已保留在域名目录。`,
    barTone: "cancelled",
  };
}

export default function ZoneRefreshDialog({
  taskId,
  onClose,
}: {
  taskId: string;
  onClose: () => void;
}) {
  const taskQuery = useZoneRefreshTask(taskId);
  const cancelTask = useCancelZoneRefreshTask();
  const retryTask = useRetryZoneRefreshTask();
  const [task, setTask] = useState<ApiZoneRefreshSnapshot | null>(
    () => taskQuery.data ?? null,
  );
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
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
      clearStoredZoneRefreshId();
      setExpired(true);
      setError("");
    }
  }, [taskQuery.error, expired]);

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
    currentTask && isZoneRefreshActive(currentTask.status) && !expired,
  );
  const terminal = Boolean(
    currentTask && isZoneRefreshTerminal(currentTask.status) && !expired,
  );
  const actionPending = cancelTask.isPending || retryTask.isPending;
  const modalBusy = active || loadingRestored || actionPending;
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
        "刷新进行中，暂不能关闭弹窗；请等待完成或取消刷新。",
      );
      return;
    }
    clearStoredZoneRefreshId();
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

  function handleExpired() {
    clearStoredZoneRefreshId();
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

  const outcome = currentTask && terminal ? outcomeMeta(currentTask) : null;
  const statusLabel = expired
    ? "任务已失效"
    : currentTask
      ? refreshStatusLabel(currentTask.status)
      : loadingRestored
        ? "正在读取刷新状态…"
        : taskLoadError
          ? "刷新状态读取失败"
          : refreshStatusLabel("pending");
  const concurrency = Math.max(1, currentTask?.params.workers ?? 4);
  const activeCount = currentTask
    ? Math.min(currentTask.in_flight.length, concurrency)
    : 0;
  const progressPercent =
    currentTask && currentTask.total > 0
      ? Math.min(
          100,
          Math.round((currentTask.finished / currentTask.total) * 100),
        )
      : 0;
  const activeItems = (currentTask?.items ?? []).filter(
    (item) => item.status === "refreshing",
  );
  const closeHint = active
    ? "刷新进行中，完成后可关闭弹窗；需要提前结束请点击“取消刷新”。"
    : loadingRestored
      ? "正在读取刷新任务状态，暂不能关闭弹窗。"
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
        className="modal remove-zones-modal zone-refresh-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="zone-refresh-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
        data-zone-refresh-dialog
        data-zone-refresh-id={taskId}
        data-zone-refresh-status={
          expired ? "expired" : (currentTask?.status ?? "loading")
        }
        aria-busy={modalBusy || undefined}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="zone-refresh-title">刷新所选域名</h2>
            <p className="modal-subtitle">
              只刷新所选域名的目录信息（名称、状态、Zone ID、nameservers），不刷新 DNS 记录或整账号
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={modalBusy}
            aria-label={
              modalBusy ? "刷新进行中，暂不能关闭弹窗" : "关闭刷新弹窗"
            }
            title={modalBusy ? "刷新进行中，暂不能关闭弹窗" : "关闭"}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="modal-body remove-zones-body zone-refresh-body">
          {expired && (
            <div
              className="inline-warning remove-zones-warning"
              role="alert"
              data-zone-refresh-expired
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <div>
                <strong>刷新任务已失效（WebUI 服务可能已重启）</strong>
                <p>
                  {currentTask
                    ? "下方保留最后一次可见的任务状态；已更新的域名条目仍保留在域名目录中，不会重复提交，请关闭后重新选择刷新。"
                    : "任务标识已清理；已更新的域名条目仍保留在域名目录中，请关闭后重新选择刷新。"}
                </p>
              </div>
            </div>
          )}

          {error && (
            <div className="inline-warning" role="alert" data-zone-refresh-error>
              <AlertTriangle size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {taskLoadError && !currentTask && (
            <div
              className="inline-warning remove-zones-warning"
              role="alert"
              data-zone-refresh-load-error
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <div>
                <strong>刷新任务状态读取失败</strong>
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
              data-zone-refresh-loading
            >
              <Loader2 size={16} className="spin" aria-hidden="true" />
              正在恢复刷新任务 {taskId} 的状态…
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
                    第 {currentTask.run_seq} 轮
                  </span>
                </div>

                <div className="zone-directory-sync-progress-row">
                  <div
                    className={`progress-track remove-zones-progress zone-directory-sync-progress ${
                      outcome?.barTone ?? ""
                    }`}
                    role="progressbar"
                    aria-label="所选域名刷新进度"
                    aria-valuemin={0}
                    aria-valuemax={Math.max(1, currentTask.total)}
                    aria-valuenow={currentTask.finished}
                    aria-valuetext={`已完成 ${currentTask.finished}/${currentTask.total} 个域名`}
                  >
                    <span style={{ width: `${progressPercent}%` }} />
                  </div>
                  <span className="zone-directory-sync-count">
                    已完成 {currentTask.finished}/{currentTask.total} 个域名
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
                        ? "正在取消刷新"
                        : active
                          ? "正在刷新所选域名"
                          : `刷新${refreshStatusLabel(currentTask.status).replace(/^刷新/, "") || "结果"}`}
                    </span>
                    <span className="remove-zones-concurrency-badge">
                      并发 {concurrency}
                    </span>
                  </div>
                  <div
                    className="remove-zones-slots"
                    aria-label={`刷新并发槽位 ${activeCount}/${concurrency}`}
                    data-zone-refresh-slots
                  >
                    {Array.from({ length: concurrency }).map((_, index) => (
                      <span
                        key={index}
                        className={`remove-zones-slot${
                          index < activeCount ? " is-active" : ""
                        }`}
                        data-zone-refresh-slot={
                          index < activeCount ? "active" : "idle"
                        }
                        title={
                          activeItems[index]
                            ? `${activeItems[index].account}/${activeItems[index].zone || activeItems[index].zone_id}`
                            : "空闲槽位"
                        }
                        aria-label={
                          activeItems[index]
                            ? `${activeItems[index].account}/${activeItems[index].zone || activeItems[index].zone_id}`
                            : "空闲槽位"
                        }
                      />
                    ))}
                    <span className="remove-zones-live-count">
                      进行中 {activeCount}/{concurrency}
                    </span>
                  </div>
                  <div className="remove-zones-live-stats" data-zone-refresh-stats>
                    <span>
                      成功 <strong>{currentTask.done}</strong>
                    </span>
                    {currentTask.removed > 0 && (
                      <span>
                        移除 <strong>{currentTask.removed}</strong>
                      </span>
                    )}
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
                      总数 <strong>{currentTask.total}</strong>
                    </span>
                    <span>
                      用时{" "}
                      <strong>{formatElapsed(currentTask.elapsed_ms)}</strong>
                    </span>
                  </div>
                  {activeItems.length > 0 && (
                    <p
                      className="moved-removal-current zone-refresh-active"
                      data-zone-refresh-active
                    >
                      当前刷新：
                      {activeItems
                        .slice(0, concurrency)
                        .map(
                          (item) =>
                            `${item.account}/${item.zone || item.zone_id}`,
                        )
                        .join("、")}
                    </p>
                  )}
                </div>

                {outcome && (
                  <div
                    className={`remove-zones-result ${outcome.tone}`}
                    role="status"
                    data-zone-refresh-outcome={currentTask.status}
                  >
                    {outcome.icon}
                    <div>
                      <strong>{outcome.title}</strong>
                      <p>{outcome.description}</p>
                    </div>
                  </div>
                )}

                {currentTask.error && !outcome && (
                  <p className="zone-directory-sync-error" role="alert">
                    {currentTask.error}
                  </p>
                )}
              </div>

              <section
                className="moved-removal-section"
                aria-label="所选域名刷新明细"
              >
                <div className="moved-removal-section-head">
                  <strong>刷新明细</strong>
                  <span>
                    成功 {currentTask.done} ·{" "}
                    {currentTask.removed > 0
                      ? `移除 ${currentTask.removed} · `
                      : ""}
                    失败 {currentTask.failed} · 取消 {currentTask.cancelled} ·
                    共 {currentTask.total} 个
                  </span>
                </div>
                <div
                  className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-progress zone-refresh-table-wrap"
                  role="region"
                  aria-label="所选域名刷新明细表"
                  tabIndex={0}
                  data-zone-refresh-table-wrap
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
                          expired || isZoneRefreshTerminal(currentTask.status);
                        const message = itemMessage(item, terminalForItem);
                        return (
                          <tr
                            key={`${item.index}:${item.account}:${item.zone_id}`}
                            className={itemRowClass(item)}
                            data-zone-refresh-item={`${item.account}/${item.zone_id}`}
                            data-zone-refresh-account={item.account}
                            data-zone-refresh-state={item.status}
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
                              title={`${item.zone || item.zone_id}（${item.zone_id}）`}
                            >
                              {item.zone || item.zone_id}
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

              {currentTask.events.length > 0 && (
                <details
                  className="moved-removal-events"
                  data-zone-refresh-events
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
            data-zone-refresh-close-hint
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
              data-zone-refresh-cancel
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
                  : "取消刷新"}
            </button>
          )}
          {terminal && currentTask?.can_retry && (
            <button
              type="button"
              className="button primary"
              onClick={() => void handleRetry()}
              disabled={actionPending}
              data-zone-refresh-retry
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
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
            disabled={modalBusy}
            ref={footerCloseRef}
            title={
              modalBusy ? "刷新进行中，暂不能关闭弹窗" : "关闭并保留后台任务快照"
            }
            data-zone-refresh-close
          >
            <X size={14} aria-hidden="true" />
            关闭
          </button>
        </footer>
      </div>
    </div>
  );
}
