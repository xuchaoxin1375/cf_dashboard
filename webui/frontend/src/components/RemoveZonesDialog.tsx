import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { requestZoneDelete } from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { useDialogFocus } from "../shared/useDialogFocus";
import { zoneListStatusLabel } from "../shared/zoneStatus";

const REMOVE_CONCURRENCY = 4;

export type RemoveZoneTarget = {
  account: string;
  name: string;
  status: string;
  zone_id: string;
};

type RemoveStatus = "queued" | "running" | "removed" | "error";

type RemoveItem = RemoveZoneTarget & {
  key: string;
  status: RemoveStatus;
  message: string;
};

type RemovePhase = "confirm" | "running" | "done";

function targetKey(target: RemoveZoneTarget): string {
  return `${target.account}\u0000${target.zone_id || target.name}`;
}

export default function RemoveZonesDialog({
  targets,
  onClose,
  onRemoved,
  onNotify,
}: {
  targets: RemoveZoneTarget[];
  onClose: (changed: boolean) => void;
  onRemoved: (target: RemoveZoneTarget) => void;
  onNotify: (message: string) => void;
}) {
  const [phase, setPhase] = useState<RemovePhase>("confirm");
  const [items, setItems] = useState<RemoveItem[]>(() =>
    targets.map((target) => ({
      ...target,
      key: targetKey(target),
      status: "queued" as RemoveStatus,
      message: "",
    })),
  );
  const [runProgress, setRunProgress] = useState({
    done: 0,
    total: 0,
    concurrency: 0,
  });
  const busyRef = useRef(false);
  const removedRef = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  const dialogRef = useDialogFocus(() => closeIfIdle());

  const busy = phase === "running";
  const removedCount = items.filter((item) => item.status === "removed").length;
  const failedItems = items.filter((item) => item.status === "error");
  const failedCount = failedItems.length;
  const runningCount = items.filter((item) => item.status === "running").length;
  const queuedCount = items.filter((item) => item.status === "queued").length;
  const accountCount = new Set(targets.map((item) => item.account)).size;
  const singleAccount = accountCount <= 1;
  const singleAccountName = targets[0]?.account ?? "";
  const progressPercent =
    runProgress.total > 0
      ? Math.min(100, Math.round((runProgress.done / runProgress.total) * 100))
      : phase === "done"
        ? 100
        : 0;

  function closeIfIdle() {
    if (!busyRef.current) onClose(removedRef.current);
  }

  useEffect(
    () => () => {
      abortRef.current?.abort();
    },
    [],
  );

  useEffect(() => {
    if (phase === "confirm") return;
    const root = dialogRef.current;
    if (!root) return;
    const target =
      root.querySelector<HTMLElement>("[data-dialog-initial]") ?? root;
    target.focus();
  }, [phase, dialogRef]);

  function updateItem(key: string, patch: Partial<RemoveItem>) {
    setItems((current) =>
      current.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    );
  }

  async function runRemove(targetKeys: string[]) {
    if (busyRef.current || targetKeys.length === 0) return;
    const targetItems = items.filter((item) => targetKeys.includes(item.key));
    if (targetItems.length === 0) return;
    busyRef.current = true;
    setPhase("running");
    const controller = new AbortController();
    abortRef.current = controller;
    const targetSet = new Set(targetKeys);
    setItems((current) =>
      current.map((item) =>
        targetSet.has(item.key)
          ? { ...item, status: "queued", message: "" }
          : item,
      ),
    );
    const concurrency = Math.min(REMOVE_CONCURRENCY, targetItems.length);
    setRunProgress({ done: 0, total: targetItems.length, concurrency });
    let succeeded = 0;
    let failed = 0;
    let settled = 0;
    let cursor = 0;

    async function worker() {
      while (!controller.signal.aborted) {
        const index = cursor;
        cursor += 1;
        if (index >= targetItems.length) return;
        const target = targetItems[index];
        updateItem(target.key, { status: "running", message: "" });
        try {
          await requestZoneDelete(
            {
              account: target.account,
              zone: target.name,
              zone_id: target.zone_id,
            },
            controller.signal,
          );
          if (controller.signal.aborted) return;
          succeeded += 1;
          removedRef.current = true;
          updateItem(target.key, { status: "removed", message: "" });
          onRemoved({
            account: target.account,
            name: target.name,
            status: target.status,
            zone_id: target.zone_id,
          });
        } catch (error) {
          if (controller.signal.aborted) return;
          failed += 1;
          updateItem(target.key, {
            status: "error",
            message: apiErrorText(error),
          });
        }
        settled += 1;
        setRunProgress((current) => ({ ...current, done: settled }));
      }
    }

    await Promise.all(
      Array.from({ length: concurrency }, () => worker()),
    );
    busyRef.current = false;
    if (controller.signal.aborted) return;
    abortRef.current = null;
    setPhase("done");
    if (failed > 0) {
      onNotify(`已移除 ${succeeded} 个域名，${failed} 个失败`);
    } else if (succeeded > 0) {
      onNotify(`已移除 ${succeeded} 个域名`);
    }
  }

  function statusIcon(item: RemoveItem) {
    if (item.status === "running") {
      return <Loader2 size={15} className="spin" aria-hidden="true" />;
    }
    if (item.status === "removed") {
      return <CheckCircle2 size={15} aria-hidden="true" />;
    }
    if (item.status === "error") {
      return <AlertTriangle size={15} aria-hidden="true" />;
    }
    return <Clock size={15} aria-hidden="true" />;
  }

  function statusText(item: RemoveItem): string {
    if (item.status === "running") return "移除中…";
    if (item.status === "removed") return "已移除";
    if (item.status === "error") return "失败";
    return "等待";
  }

  return (
    <div
      className="modal-backdrop remove-zones-backdrop"
      role="presentation"
      onClick={closeIfIdle}
    >
      <div
        className="modal remove-zones-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="remove-zones-title"
        aria-busy={busy || undefined}
        ref={dialogRef}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="remove-zones-title">
              {singleAccount ? "从账号移除域名" : "跨账号移除域名"}
            </h2>
            <p className="modal-subtitle">
              {singleAccount
                ? `${singleAccountName} · 永久删除 Cloudflare zone，不可恢复`
                : `跨 ${accountCount} 个账号、共 ${targets.length} 个域名 · 永久删除 Cloudflare zone，不可恢复`}
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={closeIfIdle}
            disabled={busy}
            aria-label="关闭"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body remove-zones-body">
          {phase === "confirm" ? (
            <>
              <div className="inline-warning remove-zones-warning" role="note">
                <AlertTriangle size={16} aria-hidden="true" />
                <div>
                  <strong>将永久移除 {targets.length} 个域名 zone</strong>
                  <p>
                    会同时删除这些域名在 Cloudflare 中的 DNS 记录与配置，无法恢复；不会删除注册商处的域名。此操作不写本地快照，如需备份请先导出。
                  </p>
                  <p>
                    {singleAccount
                      ? ""
                      : `范围覆盖 ${accountCount} 个账号；`}
                    确认后最多同时移除{" "}
                    {Math.min(REMOVE_CONCURRENCY, targets.length)}{" "}
                    个域名；已成功的项不会因后续失败回滚。
                  </p>
                </div>
              </div>
              <div
                className="dialog-list remove-zones-list"
                aria-label="待移除域名"
              >
                {targets.map((target) => (
                  <span
                    key={targetKey(target)}
                    className="remove-zones-name-row"
                  >
                    <strong>{target.name}</strong>
                    <span className="remove-zones-account-tag">
                      {target.account}
                    </span>
                    <code className="remove-zones-zone-id">
                      {target.zone_id || "—"}
                    </code>
                    <em
                      className={`status-badge ${target.status}`}
                      title={target.status}
                    >
                      {zoneListStatusLabel(target.status)}
                    </em>
                  </span>
                ))}
              </div>
            </>
          ) : (
            <>
              {phase === "running" ? (
                <div
                  className="remove-zones-live"
                  data-remove-live
                  data-remove-concurrency={runProgress.concurrency}
                  data-remove-active={runningCount}
                >
                  <div className="remove-zones-live-head">
                    <span className="remove-zones-live-title">
                      <Loader2 size={15} className="spin" aria-hidden="true" />
                      正在并发移除
                    </span>
                    <span className="remove-zones-concurrency-badge">
                      并发 {runProgress.concurrency}
                    </span>
                  </div>
                  <div
                    className="remove-zones-slots"
                    aria-label={`并发槽位 ${runningCount}/${runProgress.concurrency}`}
                  >
                    {Array.from({ length: runProgress.concurrency }).map(
                      (_, index) => (
                        <span
                          key={index}
                          className={`remove-zones-slot${index < runningCount ? " is-active" : ""}`}
                          data-remove-slot={
                            index < runningCount ? "active" : "idle"
                          }
                          aria-hidden="true"
                        />
                      ),
                    )}
                    <span className="remove-zones-live-count">
                      进行中 {runningCount}/{runProgress.concurrency}
                    </span>
                  </div>
                  <div
                    className="remove-zones-live-stats"
                    role="status"
                    aria-live="polite"
                  >
                    <span>
                      已移除 <strong>{removedCount}</strong>
                    </span>
                    <span>
                      等待 <strong>{queuedCount}</strong>
                    </span>
                    <span>
                      失败{" "}
                      <strong className={failedCount > 0 ? "is-danger" : undefined}>
                        {failedCount}
                      </strong>
                    </span>
                    <span className="remove-zones-live-step">
                      {runProgress.done}/{runProgress.total}
                    </span>
                  </div>
                </div>
              ) : (
                <div
                  className={`remove-zones-result ${failedItems.length ? "is-warning" : "is-done"}`}
                  role="status"
                >
                  {failedItems.length ? (
                    <AlertTriangle size={18} aria-hidden="true" />
                  ) : (
                    <CheckCircle2 size={18} aria-hidden="true" />
                  )}
                  <div>
                    <strong>
                      {failedItems.length
                        ? `已移除 ${removedCount} 个，${failedItems.length} 个失败`
                        : `已移除 ${removedCount} 个域名`}
                    </strong>
                    <p>
                      {failedItems.length
                        ? "失败项保留在列表中，可重试失败项或关闭后再次选择。"
                        : "域名已从 Cloudflare 账号移除，列表已同步更新。"}
                    </p>
                  </div>
                </div>
              )}
              <div
                className={`progress-track remove-zones-progress${
                  phase === "done"
                    ? failedItems.length > 0
                      ? " failed"
                      : " done"
                    : ""
                }`}
                role="progressbar"
                aria-label="移除域名进度"
                aria-valuemin={0}
                aria-valuemax={runProgress.total}
                aria-valuenow={runProgress.done}
              >
                <span style={{ width: `${progressPercent}%` }} />
              </div>
              <div
                className="remove-zones-items"
                aria-label="移除明细"
                aria-live="polite"
              >
                {items.map((item) => (
                  <div
                    key={item.key}
                    className={`remove-zones-item is-${item.status}`}
                    data-remove-item={item.name}
                    data-remove-account={item.account}
                    data-remove-status={item.status}
                  >
                    <span className="remove-zones-item-icon" aria-hidden="true">
                      {statusIcon(item)}
                    </span>
                    <div className="remove-zones-item-copy">
                      <strong>
                        {!singleAccount && (
                          <span className="remove-zones-account-tag">
                            {item.account}
                          </span>
                        )}
                        {item.name}
                      </strong>
                      {item.status === "error" && (
                        <span className="remove-zones-item-error">
                          {item.message}
                        </span>
                      )}
                    </div>
                    <span className="remove-zones-item-state">
                      {statusText(item)}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
        <footer className="modal-actions remove-zones-actions">
          {phase === "confirm" && (
            <>
              <button
                type="button"
                className="button ghost"
                onClick={closeIfIdle}
                data-dialog-initial
              >
                取消
              </button>
              <button
                type="button"
                className="button danger-solid"
                onClick={() =>
                  void runRemove(items.map((item) => item.key))
                }
              >
                <Trash2 size={15} aria-hidden="true" />
                移除 {targets.length} 个域名
              </button>
            </>
          )}
          {phase === "running" && (
            <span className="remove-zones-running-hint" role="status">
              操作进行中，请保持页面打开…
            </span>
          )}
          {phase === "done" && (
            <>
              <button type="button" className="button ghost" onClick={closeIfIdle}>
                关闭
              </button>
              {failedItems.length > 0 ? (
                <button
                  type="button"
                  className="button primary"
                  onClick={() =>
                    void runRemove(failedItems.map((item) => item.key))
                  }
                  data-dialog-initial
                >
                  <RotateCcw size={15} aria-hidden="true" />
                  重试失败项（{failedItems.length}）
                </button>
              ) : (
                <button
                  type="button"
                  className="button primary"
                  onClick={closeIfIdle}
                  data-dialog-initial
                >
                  完成
                </button>
              )}
            </>
          )}
        </footer>
      </div>
    </div>
  );
}
