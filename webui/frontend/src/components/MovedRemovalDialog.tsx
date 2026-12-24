import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import type {
  ApiMovedRemovalAccountError,
  ApiMovedRemovalAccountScan,
  ApiMovedRemovalEvent,
  ApiMovedRemovalItem,
  ApiMovedRemovalSnapshot,
} from "../types";
import { ApiError } from "../api/client";
import {
  useCancelMovedRemovalTask,
  useConfirmMovedRemovalTask,
  useMovedRemovalTask,
  useRetryMovedRemovalTask,
  useStartMovedRemovalTask,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import {
  clearStoredMovedRemovalId,
  isMovedRemovalActiveStatus,
  isMovedRemovalTerminalStatus,
  movedRemovalItemKey,
  readStoredMovedRemovalId,
  storeMovedRemovalId,
} from "../shared/movedRemoval";
import { useDialogFocus } from "../shared/useDialogFocus";
import { zoneListStatusLabel } from "../shared/zoneStatus";

type Group = { account: string; items: ApiMovedRemovalItem[] };

function groupByAccount(items: ApiMovedRemovalItem[]): Group[] {
  const groups: Group[] = [];
  const index = new Map<string, Group>();
  for (const item of items) {
    let group = index.get(item.account);
    if (!group) {
      group = { account: item.account, items: [] };
      index.set(item.account, group);
      groups.push(group);
    }
    group.items.push(item);
  }
  return groups;
}

function formatEventTime(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString("zh-CN", { hour12: false });
}

function EventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

function EventRows({ events }: { events: ApiMovedRemovalEvent[] }) {
  return (
    <>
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
    </>
  );
}

function ProgressLog({
  title,
  kind,
  events,
  live = false,
}: {
  title: string;
  kind: "scan" | "delete";
  events: ApiMovedRemovalEvent[];
  live?: boolean;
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
      className="moved-removal-log-panel"
      data-moved-log={kind}
      data-moved-log-count={events.length}
      aria-label={title}
    >
      <div className="moved-removal-log-head">
        <span className="moved-removal-log-title">
          {live ? (
            <Loader2 size={12} className="spin" aria-hidden="true" />
          ) : (
            <Info size={12} aria-hidden="true" />
          )}
          {title}
        </span>
        <span className="moved-removal-log-count">{events.length} 条</span>
      </div>
      {events.length > 0 ? (
        <ol
          className="scan-events moved-removal-log"
          ref={listRef}
          tabIndex={0}
          aria-label={`${title}内容`}
          onScroll={(event) => {
            const list = event.currentTarget;
            followRef.current =
              list.scrollHeight - list.scrollTop - list.clientHeight < 32;
          }}
        >
          <EventRows events={events} />
        </ol>
      ) : (
        <p className="moved-removal-log-empty">暂无进度日志</p>
      )}
    </section>
  );
}

function accountScanStatusText(
  status: ApiMovedRemovalAccountScan["status"],
): string {
  if (status === "scanning") return "扫描中…";
  if (status === "done") return "已完成";
  if (status === "error") return "读取失败";
  if (status === "cancelled") return "已取消";
  return "等待扫描";
}

function accountScanTone(status: ApiMovedRemovalAccountScan["status"]): string {
  if (status === "scanning") return "running";
  if (status === "done") return "done";
  if (status === "error") return "failed";
  return "muted";
}

function accountScanRowClass(
  status: ApiMovedRemovalAccountScan["status"],
): string {
  if (status === "scanning") return "is-active";
  if (status === "done") return "is-removed";
  if (status === "error") return "is-error";
  if (status === "cancelled") return "is-muted";
  return "";
}

function AccountScanIcon({
  status,
}: {
  status: ApiMovedRemovalAccountScan["status"];
}) {
  if (status === "scanning") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (status === "done") return <CheckCircle2 size={11} aria-hidden="true" />;
  if (status === "error") return <XCircle size={11} aria-hidden="true" />;
  if (status === "cancelled") return <XCircle size={11} aria-hidden="true" />;
  return <Clock size={11} aria-hidden="true" />;
}

function accountScanMessage(row: ApiMovedRemovalAccountScan): string {
  if (row.status === "pending") return "等待扫描";
  if (row.status === "scanning") {
    return row.moved_total > 0
      ? `已发现 ${row.moved_total} 个待迁移域名`
      : "正在读取账号 zone 列表…";
  }
  if (row.status === "done") {
    return row.moved_total > 0
      ? `发现 ${row.moved_total} 个待迁移域名`
      : "未发现待迁移域名";
  }
  if (row.status === "error") return row.error || "读取账号域名失败";
  return "扫描已取消，未继续读取";
}

function MovedAccountScanTable({
  accounts,
}: {
  accounts: ApiMovedRemovalAccountScan[];
}) {
  return (
    <div
      className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-account"
      role="region"
      aria-label="账号扫描明细"
      tabIndex={0}
    >
      <table className="zone-result-table moved-removal-table moved-removal-account-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            <th scope="col" className="moved-removal-col-scan-account">
              账号
            </th>
            <th scope="col" className="moved-removal-col-status">
              状态
            </th>
            <th scope="col" className="moved-removal-col-total">
              Zone 总数
            </th>
            <th scope="col" className="moved-removal-col-moved">
              待迁移
            </th>
            <th scope="col" className="moved-removal-col-message">
              说明
            </th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((row, index) => (
            <tr
              key={row.account}
              className={accountScanRowClass(row.status)}
              data-moved-account-scan={row.account}
              data-moved-account-state={row.status}
              data-moved-account-moved={row.moved_total}
            >
              <td className="moved-removal-seq">{index + 1}</td>
              <td className="moved-removal-account" title={row.account}>
                {row.account}
              </td>
              <td className="moved-removal-status">
                <span className={`status-pill ${accountScanTone(row.status)}`}>
                  <AccountScanIcon status={row.status} />
                  {accountScanStatusText(row.status)}
                </span>
              </td>
              <td className="moved-removal-count">
                {row.status === "done" || row.zones_total > 0
                  ? row.zones_total
                  : "—"}
              </td>
              <td
                className={`moved-removal-moved${
                  row.moved_total > 0 ? " has-moved" : ""
                }`}
              >
                {row.status === "pending" ? "—" : row.moved_total}
              </td>
              <td
                className={`moved-removal-message${
                  row.status === "error" ? " is-error" : ""
                }`}
                title={accountScanMessage(row)}
              >
                {accountScanMessage(row)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccountErrors({
  errors,
}: {
  errors: ApiMovedRemovalAccountError[];
}) {
  if (!errors.length) return null;
  return (
    <div
      className="inline-warning moved-removal-account-warning"
      role="status"
    >
      <AlertTriangle size={14} aria-hidden="true" />
      <div>
        <strong>
          {errors.length} 个账号扫描失败：
          {errors
            .slice(0, 3)
            .map((item) => item.account)
            .join("、")}
          {errors.length > 3 ? " 等" : ""}
        </strong>
        <p>
          这些账号中的待迁移域名未能确认，其他账号不受影响；需要处理时可重新扫描。
        </p>
        <details className="moved-removal-errors">
          <summary>查看失败账号</summary>
          <ul>
            {errors.map((item) => (
              <li key={item.account}>
                <strong>{item.account}</strong>
                <span>{item.error}</span>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </div>
  );
}

function itemIcon(item: ApiMovedRemovalItem) {
  if (item.status === "in_flight" || item.status === "retrying") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (item.status === "removed") {
    return <CheckCircle2 size={11} aria-hidden="true" />;
  }
  if (item.status === "error" || item.status === "skipped") {
    return <AlertTriangle size={11} aria-hidden="true" />;
  }
  if (item.status === "cancelled") {
    return <XCircle size={11} aria-hidden="true" />;
  }
  return <Clock size={11} aria-hidden="true" />;
}

function itemStatusText(item: ApiMovedRemovalItem, terminal: boolean): string {
  if (item.status === "in_flight") return "移除中…";
  if (item.status === "retrying") return "重试等待";
  if (item.status === "removed") return "已移除";
  if (item.status === "skipped") return "已跳过";
  if (item.status === "error") return "失败";
  if (item.status === "cancelled") return "已取消";
  if (item.status === "available") return "待确认";
  return terminal ? "未执行" : "等待";
}

function itemStatusTone(item: ApiMovedRemovalItem): string {
  if (item.status === "in_flight") return "running";
  if (item.status === "retrying") return "warning";
  if (item.status === "removed") return "done";
  if (item.status === "error") return "failed";
  return "muted";
}

function itemRowClass(item: ApiMovedRemovalItem): string {
  if (item.status === "in_flight" || item.status === "retrying") {
    return "is-active";
  }
  if (item.status === "removed") return "is-removed";
  if (item.status === "error") return "is-error";
  if (item.status === "skipped" || item.status === "cancelled") return "is-muted";
  return "";
}

type MovedItemsTableMode = "scanning" | "preview" | "progress" | "result";

function MovedItemsTable({
  items,
  mode,
  label,
  selected,
  onToggleItem,
  disabled = false,
  terminal = false,
}: {
  items: ApiMovedRemovalItem[];
  mode: MovedItemsTableMode;
  label: string;
  selected?: Set<string>;
  onToggleItem?: (item: ApiMovedRemovalItem) => void;
  disabled?: boolean;
  terminal?: boolean;
}) {
  const isPreview = mode === "preview";
  const showZoneStatus = mode === "scanning" || mode === "preview";
  const showMessage = mode === "progress" || mode === "result";
  return (
    <div
      className={`zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-${mode}`}
      role="region"
      aria-label={label}
      tabIndex={0}
    >
      <table className="zone-result-table moved-removal-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            {isPreview && (
              <th scope="col" className="moved-removal-col-check">
                <span className="sr-only">选择</span>
              </th>
            )}
            <th scope="col" className="moved-removal-col-domain">
              域名
            </th>
            <th scope="col" className="moved-removal-col-account">
              账号
            </th>
            <th scope="col" className="moved-removal-col-zoneid">
              Zone ID
            </th>
            <th scope="col" className="moved-removal-col-status">
              状态
            </th>
            {showMessage && (
              <th scope="col" className="moved-removal-col-message">
                说明
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const key = movedRemovalItemKey(item);
            return (
              <tr
                key={`${key}/${item.index}`}
                className={itemRowClass(item)}
                data-moved-row={showMessage ? item.zone_id : undefined}
                data-moved-status={showMessage ? item.status : undefined}
                data-moved-found-item={
                  mode === "scanning" ? item.zone_id : undefined
                }
                data-moved-found-account={
                  mode === "scanning" ? item.account : undefined
                }
                data-moved-item={isPreview ? item.zone_id : undefined}
              >
                <td className="moved-removal-seq">{item.index + 1}</td>
                {isPreview && (
                  <td className="moved-removal-check">
                    <input
                      type="checkbox"
                      checked={selected?.has(key) ?? false}
                      onChange={() => onToggleItem?.(item)}
                      disabled={disabled}
                      aria-label={`选择 ${item.account} / ${item.zone}`}
                    />
                  </td>
                )}
                <td className="moved-removal-domain" title={item.zone}>
                  {item.zone}
                </td>
                <td className="moved-removal-account" title={item.account}>
                  {item.account}
                </td>
                <td className="moved-removal-zoneid">
                  <code title={item.zone_id}>{item.zone_id || "—"}</code>
                </td>
                <td className="moved-removal-status">
                  {showZoneStatus ? (
                    <em
                      className={`status-badge ${item.zone_status || "moved"}`}
                      title={item.zone_status || "moved"}
                    >
                      {zoneListStatusLabel(item.zone_status || "moved")}
                    </em>
                  ) : (
                    <span className={`status-pill ${itemStatusTone(item)}`}>
                      {itemIcon(item)}
                      {itemStatusText(item, terminal)}
                    </span>
                  )}
                </td>
                {showMessage && (
                  <td
                    className={`moved-removal-message${
                      item.status === "error" ? " is-error" : ""
                    }`}
                  >
                    {item.message || "—"}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function outcomeMeta(task: ApiMovedRemovalSnapshot): {
  tone: "is-done" | "is-warning" | "is-failed";
  icon: ReactNode;
  title: string;
  description: string;
  barTone: string;
} {
  if (task.status === "done") {
    if (task.total === 0) {
      return {
        tone: "is-done",
        icon: <CheckCircle2 size={18} aria-hidden="true" />,
        title: "没有发现待迁移域名",
        description: "全部账号扫描完成，没有需要移除的待迁移域名。",
        barTone: "done",
      };
    }
    return {
      tone: "is-done",
      icon: <CheckCircle2 size={18} aria-hidden="true" />,
      title:
        task.skipped > 0
          ? `已移除 ${task.removed} 个域名，跳过 ${task.skipped} 个`
          : `已移除 ${task.removed} 个域名`,
      description: "选中的待迁移 zone 已从 Cloudflare 移除，列表已同步刷新。",
      barTone: "done",
    };
  }
  if (task.status === "partial") {
    if (task.total === 0) {
      return {
        tone: "is-warning",
        icon: <AlertTriangle size={18} aria-hidden="true" />,
        title: "扫描完成，但部分账号读取失败",
        description: `${task.account_errors.length} 个账号读取失败，未发现待迁移域名；请查看失败原因后重新扫描。`,
        barTone: "partial",
      };
    }
    if (task.failed === 0 && task.account_errors.length > 0) {
      return {
        tone: "is-warning",
        icon: <AlertTriangle size={18} aria-hidden="true" />,
        title: `已移除 ${task.removed} 个，跳过 ${task.skipped} 个，${task.account_errors.length} 个账号扫描失败`,
        description:
          "部分账号读取失败，扫描结果不完整；请查看失败账号后重新扫描。已移除的域名不会回滚。",
        barTone: "partial",
      };
    }
    return {
      tone: "is-warning",
      icon: <AlertTriangle size={18} aria-hidden="true" />,
      title: `已移除 ${task.removed} 个，跳过 ${task.skipped} 个，失败 ${task.failed} 个`,
      description:
        task.retryable_failed > 0
          ? `失败项中有 ${task.retryable_failed} 个可重试；已移除的域名不会回滚。`
          : "部分域名未完成移除，请查看逐项状态；已移除的域名不会回滚。",
      barTone: "partial",
    };
  }
  if (task.status === "failed") {
    return {
      tone: "is-failed",
      icon: <XCircle size={18} aria-hidden="true" />,
      title: task.error ? `移除失败：${task.error}` : "移除失败",
      description:
        task.total === 0
          ? `${task.account_errors.length} 个账号读取失败，请检查账号配置或网络后重新扫描。`
          : `失败 ${task.failed} 个，已移除 ${task.removed} 个，跳过 ${task.skipped} 个；已移除的域名不会回滚。`,
      barTone: "failed",
    };
  }
  return {
    tone: "is-warning",
    icon: <XCircle size={18} aria-hidden="true" />,
    title: "任务已取消",
    description: `已移除 ${task.removed} 个，跳过 ${task.skipped} 个，已取消 ${task.cancelled} 个；已移除的域名不会恢复，需要继续时请重新扫描并确认。`,
    barTone: "cancelled",
  };
}

export default function MovedRemovalDialog({
  account,
  accounts,
  onClose,
  onZonesChanged,
  onNotify,
}: {
  account: string;
  accounts: string[];
  onClose: () => void;
  onZonesChanged: (accounts: string[]) => void;
  onNotify: (message: string) => void;
}) {
  const [taskId, setTaskId] = useState<string | null>(() =>
    readStoredMovedRemovalId(),
  );
  const [task, setTask] = useState<ApiMovedRemovalSnapshot | null>(null);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [scopeChoice, setScopeChoice] = useState<"account" | "all">(() =>
    account ? "account" : "all",
  );

  const startInFlightRef = useRef(false);
  const actionLockRef = useRef(false);
  const selectionInitRef = useRef<string | null>(null);
  const terminalHandledRef = useRef<string | null>(null);
  const resultFocusedRef = useRef<string | null>(null);
  const completeRef = useRef<HTMLButtonElement>(null);

  const taskQuery = useMovedRemovalTask(taskId);
  const startTask = useStartMovedRemovalTask();
  const confirmTask = useConfirmMovedRemovalTask();
  const cancelTask = useCancelMovedRemovalTask();
  const retryTask = useRetryMovedRemovalTask();

  const currentTask = taskQuery.data ?? task;
  const taskLoadError =
    taskId &&
    taskQuery.isError &&
    !(taskQuery.error instanceof ApiError && taskQuery.error.status === 404)
      ? apiErrorText(taskQuery.error)
      : "";
  const shownError = error || taskLoadError;
  const loadingRestored =
    Boolean(taskId) &&
    taskQuery.isPending &&
    !currentTask &&
    !expired &&
    !shownError;
  const taskActive = Boolean(
    currentTask &&
      isMovedRemovalActiveStatus(currentTask.status) &&
      !expired,
  );
  const terminal = Boolean(
    currentTask &&
      isMovedRemovalTerminalStatus(currentTask.status) &&
      !expired,
  );
  const actionPending =
    confirmTask.isPending || cancelTask.isPending || retryTask.isPending;
  const starting = startTask.isPending || loadingRestored;
  const modalBusy = taskActive || starting || actionPending;
  const activeScopeLabel = currentTask
    ? currentTask.scope === "account"
      ? `当前账号 ${currentTask.account}`
      : `全部账号（${currentTask.accounts_total} 个）`
    : "";

  const availableItems = useMemo(
    () =>
      currentTask
        ? currentTask.items.filter((item) => item.status === "available")
        : [],
    [currentTask],
  );
  const groupedAvailable = useMemo(
    () => groupByAccount(availableItems),
    [availableItems],
  );
  const selectedAvailable = useMemo(
    () =>
      availableItems.filter((item) =>
        selected.has(movedRemovalItemKey(item)),
      ),
    [availableItems, selected],
  );
  const selectedCount = selectedAvailable.length;

  const phaseKey = expired
    ? "expired"
    : currentTask
      ? currentTask.status
      : loadingRestored || startTask.isPending
        ? "loading"
        : taskLoadError
          ? "error"
          : "setup";

  const busyRef = useRef(false);
  busyRef.current = modalBusy;

  function launchTask() {
    if (startInFlightRef.current) return;
    if (scopeChoice === "account" && !account) {
      setError("请先在域名管理页选择账号，或改用全部账号");
      return;
    }
    startInFlightRef.current = true;
    setError("");
    const payload = {
      scope: scopeChoice,
      account: scopeChoice === "account" ? account : "",
    };
    void (async () => {
      try {
        const data = await startTask.mutateAsync(payload);
        setTask(data);
        setTaskId(data.task_id);
        storeMovedRemovalId(data.task_id);
        setExpired(false);
      } catch (err) {
        setError(apiErrorText(err));
      } finally {
        startInFlightRef.current = false;
      }
    })();
  }

  function closeIfIdle() {
    if (busyRef.current || actionLockRef.current) return;
    if (currentTask?.status === "awaiting_confirm" && taskId) {
      void cancelTask.mutateAsync(taskId).catch(() => {});
    }
    clearStoredMovedRemovalId();
    onClose();
  }

  const dialogRef = useDialogFocus(closeIfIdle);

  useEffect(() => {
    if (taskQuery.data) setTask(taskQuery.data);
  }, [taskQuery.data]);

  useEffect(() => {
    if (!taskId) return;
    if (taskQuery.error instanceof ApiError && taskQuery.error.status === 404) {
      clearStoredMovedRemovalId();
      setExpired(true);
      setTaskId(null);
      setError("");
    }
  }, [taskId, taskQuery.error]);

  useEffect(() => {
    if (!currentTask || currentTask.status !== "awaiting_confirm") return;
    const marker = `${currentTask.task_id}:${currentTask.run_seq}`;
    if (selectionInitRef.current === marker) return;
    selectionInitRef.current = marker;
    setSelected(
      new Set(
        currentTask.items
          .filter((item) => item.status === "available")
          .map(movedRemovalItemKey),
      ),
    );
  }, [currentTask]);

  useEffect(() => {
    if (!currentTask || expired) return;
    if (!isMovedRemovalTerminalStatus(currentTask.status)) return;
    const key = `${currentTask.task_id}:${currentTask.run_seq}:${currentTask.status}`;
    if (terminalHandledRef.current === key) return;
    terminalHandledRef.current = key;
    const affected = Array.from(
      new Set(
        currentTask.items
          .filter((item) => item.status === "removed")
          .map((item) => item.account),
      ),
    );
    if (affected.length) onZonesChanged(affected);
    if (currentTask.status === "done") {
      onNotify(
        currentTask.total === 0
          ? "扫描完成：没有发现待迁移域名"
          : `待迁移域名移除完成：已移除 ${currentTask.removed}，跳过 ${currentTask.skipped}`,
      );
    } else if (currentTask.status === "partial") {
      onNotify(
        currentTask.total === 0
          ? `扫描完成，${currentTask.account_errors.length} 个账号读取失败`
          : `待迁移域名移除部分完成：已移除 ${currentTask.removed}，跳过 ${currentTask.skipped}，失败 ${currentTask.failed}`,
      );
    } else if (currentTask.status === "failed") {
      onNotify(
        currentTask.error
          ? `待迁移域名移除失败：${currentTask.error}`
          : `待迁移域名移除失败：${currentTask.failed} 项失败`,
      );
    } else {
      onNotify(
        `任务已取消：已移除 ${currentTask.removed}，已取消 ${currentTask.cancelled}`,
      );
    }
  }, [currentTask, expired, onNotify, onZonesChanged]);

  useEffect(() => {
    const root = dialogRef.current;
    if (!root) return;
    const target =
      root.querySelector<HTMLElement>("[data-dialog-initial]") ?? root;
    target.focus();
  }, [phaseKey, dialogRef]);

  useEffect(() => {
    if (!currentTask || expired) return;
    if (!isMovedRemovalTerminalStatus(currentTask.status)) {
      resultFocusedRef.current = null;
      return;
    }
    const key = `${currentTask.task_id}:${currentTask.run_seq}:${currentTask.status}`;
    if (resultFocusedRef.current === key) return;
    resultFocusedRef.current = key;
    const timer = window.setTimeout(() => completeRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [currentTask, expired]);

  function toggleItem(item: ApiMovedRemovalItem) {
    setSelected((current) => {
      const next = new Set(current);
      const key = movedRemovalItemKey(item);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
    setError("");
  }

  function toggleGroup(items: ApiMovedRemovalItem[]) {
    setSelected((current) => {
      const next = new Set(current);
      const all = items.every((item) => current.has(movedRemovalItemKey(item)));
      for (const item of items) {
        const key = movedRemovalItemKey(item);
        if (all) next.delete(key);
        else next.add(key);
      }
      return next;
    });
    setError("");
  }

  function selectAll() {
    setSelected(new Set(availableItems.map(movedRemovalItemKey)));
    setError("");
  }

  function clearSelection() {
    setSelected(new Set());
    setError("");
  }

  function changeScopeToSetup() {
    if (actionLockRef.current) return;
    const nextScope: "account" | "all" =
      currentTask?.scope === "account" && account
        ? "account"
        : currentTask?.scope === "all"
          ? "all"
          : account
            ? "account"
            : "all";
    if (taskId && currentTask?.status === "awaiting_confirm") {
      void cancelTask.mutateAsync(taskId).catch(() => {});
    }
    clearStoredMovedRemovalId();
    setTaskId(null);
    setTask(null);
    setExpired(false);
    setError("");
    setSelected(new Set());
    setScopeChoice(nextScope);
    selectionInitRef.current = null;
    terminalHandledRef.current = null;
    resultFocusedRef.current = null;
  }

  function handleTaskGone() {
    clearStoredMovedRemovalId();
    setExpired(true);
    setTaskId(null);
    setError("");
  }

  async function handleConfirm() {
    if (!taskId || !currentTask || actionLockRef.current) return;
    const targets = selectedAvailable.map((item) => ({
      account: item.account,
      zone_id: item.zone_id,
    }));
    if (!targets.length) {
      setError("请至少选择一个待移除域名");
      return;
    }
    actionLockRef.current = true;
    setError("");
    try {
      const data = await confirmTask.mutateAsync({ taskId, targets });
      setTask(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError(apiErrorText(err));
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleCancelTask() {
    if (!taskId || actionLockRef.current) return;
    actionLockRef.current = true;
    setError("");
    try {
      const data = await cancelTask.mutateAsync(taskId);
      setTask(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError(apiErrorText(err));
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleRetry() {
    if (!taskId || actionLockRef.current) return;
    actionLockRef.current = true;
    setError("");
    try {
      const data = await retryTask.mutateAsync(taskId);
      setTask(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError(apiErrorText(err));
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  function renderSetup() {
    const accountAvailable = Boolean(account);
    return (
      <>
        <div className="inline-warning remove-zones-warning" role="note">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>先选择扫描范围，再实时查看发现的待迁移域名</strong>
            <p>
              将永久移除确认选中的 Cloudflare zone，同时删除 DNS 记录与配置，无法恢复；不会删除注册商处的域名。删除前会重新读取账号状态，已不是待迁移或不存在的域名自动跳过。
            </p>
            <p>
              扫描只读取账号的 zone 列表，不会删除任何内容；下一步会实时列出发现的域名，确认勾选后才开始移除。
            </p>
          </div>
        </div>
        <fieldset className="moved-removal-scope">
          <legend>扫描范围</legend>
          <label
            className={`moved-removal-scope-option${
              scopeChoice === "account" ? " is-selected" : ""
            }${accountAvailable ? "" : " is-disabled"}`}
          >
            <input
              type="radio"
              name="moved-removal-scope"
              value="account"
              checked={scopeChoice === "account"}
              disabled={!accountAvailable}
              onChange={() => {
                setScopeChoice("account");
                setError("");
              }}
            />
            <span className="moved-removal-scope-copy">
              <strong>当前账号{account ? `：${account}` : ""}</strong>
              <span>
                {accountAvailable
                  ? "只扫描该账号中状态为待迁移（moved）的域名"
                  : "请先在域名管理页选择账号，或改用全部账号"}
              </span>
            </span>
          </label>
          <label
            className={`moved-removal-scope-option${
              scopeChoice === "all" ? " is-selected" : ""
            }`}
          >
            <input
              type="radio"
              name="moved-removal-scope"
              value="all"
              checked={scopeChoice === "all"}
              onChange={() => {
                setScopeChoice("all");
                setError("");
              }}
            />
            <span className="moved-removal-scope-copy">
              <strong>
                全部账号{accounts.length > 0 ? `（${accounts.length} 个）` : ""}
              </strong>
              <span>扫描全部已配置账号，结果按账号分组实时列出</span>
            </span>
          </label>
        </fieldset>
      </>
    );
  }

  function renderScanning(current: ApiMovedRemovalSnapshot) {
    const totalAccounts = Math.max(0, current.accounts_total);
    const scanned = Math.min(totalAccounts, current.accounts_scanned);
    const barWidth =
      totalAccounts > 0 ? Math.round((scanned / totalAccounts) * 100) : 0;
    const concurrency = Math.max(1, current.params.scan_workers || 4);
    const scanningAccounts = current.account_scans
      .filter((row) => row.status === "scanning")
      .map((row) => row.account);
    const activeCount = Math.min(scanningAccounts.length, concurrency);
    const accountRows = current.account_scans;
    return (
      <>
        <div
          className="remove-zones-live moved-removal-scan"
          data-moved-scan
          data-moved-scan-concurrency={concurrency}
          data-moved-scan-active={activeCount}
          role="status"
          aria-live="polite"
        >
          <div className="remove-zones-live-head">
            <span className="remove-zones-live-title">
              <Loader2 size={15} className="spin" aria-hidden="true" />
              {current.scope === "account"
                ? `正在扫描当前账号 ${current.account} 中的待迁移域名`
                : "正在扫描全部账号中的待迁移域名"}
            </span>
            <span className="remove-zones-concurrency-badge">
              并发 {concurrency}
            </span>
          </div>
          <div
            className="remove-zones-slots"
            aria-label={`扫描并发槽位 ${activeCount}/${concurrency}`}
            data-moved-scan-slots
          >
            {Array.from({ length: concurrency }).map((_, index) => (
              <span
                key={index}
                className={`remove-zones-slot${index < activeCount ? " is-active" : ""}`}
                data-moved-scan-slot={index < activeCount ? "active" : "idle"}
                aria-hidden="true"
              />
            ))}
            <span className="remove-zones-live-count">
              正在扫描 {activeCount}/{concurrency}
            </span>
          </div>
          <div
            className="progress-track remove-zones-progress"
            role="progressbar"
            aria-label="账号扫描进度"
            aria-valuemin={0}
            aria-valuemax={totalAccounts}
            aria-valuenow={scanned}
            aria-valuetext={`已扫描 ${scanned}/${totalAccounts} 个账号`}
          >
            <span style={{ width: `${barWidth}%` }} />
          </div>
          <div className="remove-zones-live-stats">
            <span>
              已扫描{" "}
              <strong>
                {scanned}/{totalAccounts}
              </strong>
            </span>
            <span>
              发现待迁移 <strong>{current.total}</strong>
            </span>
            <span>
              扫描中 <strong>{scanningAccounts.length}</strong> 个账号
            </span>
            <span className="remove-zones-live-step">
              {formatElapsed(current.elapsed_ms)}
            </span>
          </div>
        </div>
        <AccountErrors errors={current.account_errors} />
        <section
          className="moved-removal-section moved-removal-account-scan-section"
          aria-label="账号扫描明细"
          data-moved-account-scans
        >
          <div className="moved-removal-section-head">
            <strong>账号扫描明细</strong>
            <span>
              已扫描 {scanned}/{totalAccounts} 个账号 · 待迁移{" "}
              {current.total} 个
            </span>
          </div>
          {accountRows.length > 0 ? (
            <MovedAccountScanTable accounts={accountRows} />
          ) : (
            <p className="moved-removal-log-empty">暂无账号扫描信息</p>
          )}
        </section>
        {current.items.length > 0 ? (
          <div className="moved-removal-live-found" data-moved-found>
            <div className="moved-removal-live-found-head">
              <span>
                已发现 <strong>{current.total}</strong> 个待迁移域名
              </span>
              <span>按账号实时列出，扫描完成后可统一勾选确认</span>
            </div>
            <MovedItemsTable
              items={current.items}
              mode="scanning"
              label="实时发现的待迁移域名"
            />
          </div>
        ) : (
          <div className="moved-removal-live-empty" role="status">
            <Loader2 size={14} className="spin" aria-hidden="true" />
            <span>正在读取账号域名列表，发现待迁移域名后会实时列在这里…</span>
          </div>
        )}
        <ProgressLog
          title="扫描进度日志"
          kind="scan"
          events={current.events}
          live
        />
        <p className="form-hint moved-removal-hint">
          扫描只读取账号 zone 列表与并发状态，不会删除任何内容；完成后会列出全部待迁移域名等待确认。
        </p>
      </>
    );
  }

  function renderPreview(current: ApiMovedRemovalSnapshot) {
    return (
      <>
        <div className="inline-warning remove-zones-warning" role="note">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>
              发现 {current.available} 个待迁移域名，分布在{" "}
              {groupedAvailable.length} 个账号
            </strong>
            <p>
              将永久移除选中的 Cloudflare zone，同时删除 DNS 记录与配置，无法恢复；不会删除注册商处的域名。删除前会重新读取账号状态，已不是待迁移或不存在的域名自动跳过。
            </p>
            <p>
              请先确认列表并点击下方移除按钮；已移除的项不会因后续失败回滚，此操作不写本地快照，如需备份请先导出。
            </p>
          </div>
        </div>
        <AccountErrors errors={current.account_errors} />
        <div className="moved-removal-toolbar">
          <span className="moved-removal-count">
            已选 <strong>{selectedCount}</strong> / {current.available} 个域名
          </span>
          <span className="moved-removal-toolbar-actions">
            <button
              type="button"
              className="button ghost"
              onClick={changeScopeToSetup}
              disabled={actionPending}
              data-moved-change-scope
            >
              <RefreshCw size={13} aria-hidden="true" />
              更换范围
            </button>
            <button
              type="button"
              className="button ghost"
              onClick={selectAll}
              disabled={selectedCount === availableItems.length || actionPending}
            >
              全选
            </button>
            <button
              type="button"
              className="button ghost"
              onClick={clearSelection}
              disabled={selectedCount === 0 || actionPending}
            >
              清除选择
            </button>
          </span>
        </div>
        <div
          className="moved-removal-account-picks"
          role="group"
          aria-label="按账号勾选"
        >
          <span className="moved-removal-account-picks-label">按账号勾选</span>
          {groupedAvailable.map((group) => {
            const chosen = group.items.filter((item) =>
              selected.has(movedRemovalItemKey(item)),
            ).length;
            const allSelected = chosen === group.items.length;
            const partiallySelected = chosen > 0 && !allSelected;
            return (
              <label
                className={`moved-removal-account-pick${
                  allSelected ? " is-selected" : ""
                }`}
                key={group.account}
                data-moved-account={group.account}
              >
                <input
                  type="checkbox"
                  checked={allSelected}
                  ref={(element) => {
                    if (element) element.indeterminate = partiallySelected;
                  }}
                  onChange={() => toggleGroup(group.items)}
                  disabled={actionPending}
                  aria-label={`选择账号 ${group.account} 的全部待迁移域名`}
                />
                <strong>{group.account}</strong>
                <span>
                  {chosen}/{group.items.length}
                </span>
              </label>
            );
          })}
        </div>
        <MovedItemsTable
          items={availableItems}
          mode="preview"
          label="待移除域名列表"
          selected={selected}
          onToggleItem={toggleItem}
          disabled={actionPending}
        />
      </>
    );
  }

  function renderRunning(current: ApiMovedRemovalSnapshot) {
    const concurrency = Math.max(1, current.params.workers || 4);
    const activeCount = Math.min(current.in_flight.length, concurrency);
    const barWidth =
      current.total > 0
        ? Math.min(100, Math.round((current.processed / current.total) * 100))
        : 0;
    const cancelling = current.status === "cancelling";
    return (
      <>
        <div
          className="remove-zones-live moved-removal-live"
          data-moved-live
          data-moved-concurrency={concurrency}
          data-moved-active={activeCount}
        >
          <div className="remove-zones-live-head">
            <span className="remove-zones-live-title">
              <Loader2 size={15} className="spin" aria-hidden="true" />
              {cancelling ? "正在取消任务" : "正在移除待迁移域名"}
            </span>
            <span className="remove-zones-concurrency-badge">
              并发 {concurrency}
            </span>
          </div>
          <div
            className="remove-zones-slots"
            aria-label={`并发槽位 ${activeCount}/${concurrency}`}
          >
            {Array.from({ length: concurrency }).map((_, index) => (
              <span
                key={index}
                className={`remove-zones-slot${index < activeCount ? " is-active" : ""}`}
                data-moved-slot={index < activeCount ? "active" : "idle"}
                aria-hidden="true"
              />
            ))}
            <span className="remove-zones-live-count">
              进行中 {activeCount}/{concurrency}
            </span>
          </div>
          <div
            className="progress-track remove-zones-progress"
            role="progressbar"
            aria-label="移除进度"
            aria-valuemin={0}
            aria-valuemax={current.total}
            aria-valuenow={current.processed}
            aria-valuetext={`已处理 ${current.processed}/${current.total}`}
          >
            <span style={{ width: `${barWidth}%` }} />
          </div>
          <div
            className="remove-zones-live-stats"
            role="status"
            aria-live="polite"
          >
            <span>
              已移除 <strong>{current.removed}</strong>
            </span>
            <span>
              等待 <strong>{current.queued}</strong>
            </span>
            <span>
              跳过 <strong>{current.skipped}</strong>
            </span>
            <span>
              失败{" "}
              <strong className={current.failed > 0 ? "is-danger" : undefined}>
                {current.failed}
              </strong>
            </span>
            <span className="remove-zones-live-step">
              {current.processed}/{current.total}
            </span>
          </div>
          {current.current_account && (
            <p className="moved-removal-current">
              当前账号：{current.current_account}
            </p>
          )}
        </div>
        <MovedItemsTable
          items={current.items}
          mode="progress"
          label="移除进度明细"
        />
        <ProgressLog
          title="删除进度日志"
          kind="delete"
          events={current.events}
          live
        />
      </>
    );
  }

  function renderResult(current: ApiMovedRemovalSnapshot) {
    const outcome = outcomeMeta(current);
    return (
      <>
        <div className={`remove-zones-result ${outcome.tone}`} role="status">
          {outcome.icon}
          <div>
            <strong>{outcome.title}</strong>
            <p>{outcome.description}</p>
          </div>
        </div>
        <AccountErrors errors={current.account_errors} />
        <div
          className={`progress-track remove-zones-progress ${outcome.barTone}`}
          role="progressbar"
          aria-label="移除结果进度"
          aria-valuemin={0}
          aria-valuemax={current.total}
          aria-valuenow={current.processed}
        >
          <span style={{ width: "100%" }} />
        </div>
        {current.total > 0 && (
          <MovedItemsTable
            items={current.items}
            mode="result"
            label="移除结果明细"
            terminal
          />
        )}
        {current.events.length > 0 && (
          <details className="moved-removal-events">
            <summary>执行记录（{current.events.length}）</summary>
            <ol className="scan-events">
              <EventRows events={current.events} />
            </ol>
          </details>
        )}
      </>
    );
  }

  function renderBody() {
    if (expired) {
      return (
        <div className="moved-removal-expired">
          <div className="inline-warning" role="status">
            <AlertTriangle size={14} aria-hidden="true" />
            <span>
              上次任务已失效（WebUI 服务可能已重启）。
              {currentTask
                ? "下方保留最后一次任务状态，无法确认未完成域名是否已移除；请刷新域名管理页核对后重新选择范围。"
                : "请重新选择范围并扫描。"}
            </span>
          </div>
          {currentTask && currentTask.total > 0 && (
            <MovedItemsTable
              items={currentTask.items}
              mode="result"
              label="最后任务状态明细"
              terminal
            />
          )}
        </div>
      );
    }
    if (currentTask) {
      if (
        currentTask.status === "pending" ||
        currentTask.status === "scanning"
      ) {
        return renderScanning(currentTask);
      }
      if (currentTask.status === "awaiting_confirm") {
        return renderPreview(currentTask);
      }
      if (
        currentTask.status === "deleting" ||
        currentTask.status === "cancelling"
      ) {
        return renderRunning(currentTask);
      }
      return renderResult(currentTask);
    }
    if (starting) {
      return (
        <div className="moved-removal-loading" role="status" aria-live="polite">
          <Loader2 size={16} className="spin" aria-hidden="true" />
          {loadingRestored
            ? "正在读取任务状态…"
            : "正在创建任务并扫描待迁移域名…"}
        </div>
      );
    }
    if (taskLoadError) return null;
    return renderSetup();
  }

  function renderFooter() {
    if (expired) {
      return (
        <>
          <button type="button" className="button ghost" onClick={closeIfIdle}>
            关闭
          </button>
          <button
            type="button"
            className="button primary"
            onClick={changeScopeToSetup}
            data-dialog-initial
          >
            <RefreshCw size={15} aria-hidden="true" />
            重新选择范围
          </button>
        </>
      );
    }
    if (currentTask?.status === "awaiting_confirm") {
      return (
        <>
          <button
            type="button"
            className="button ghost"
            onClick={closeIfIdle}
            disabled={actionPending}
            data-dialog-initial
          >
            取消
          </button>
          <button
            type="button"
            className="button danger-solid"
            onClick={() => void handleConfirm()}
            disabled={selectedCount === 0 || actionPending}
            aria-busy={confirmTask.isPending || undefined}
          >
            {confirmTask.isPending ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <Trash2 size={15} aria-hidden="true" />
            )}
            {confirmTask.isPending
              ? "提交中…"
              : `移除所选 ${selectedCount} 个域名`}
          </button>
        </>
      );
    }
    if (currentTask && isMovedRemovalActiveStatus(currentTask.status)) {
      return (
        <>
          <span className="remove-zones-running-hint" role="status">
            {currentTask.status === "cancelling"
              ? "正在取消，等待进行中的请求返回…"
              : "任务进行中，请保持页面打开…"}
          </span>
          <button
            type="button"
            className="button ghost danger-text"
            onClick={() => void handleCancelTask()}
            disabled={!currentTask.can_cancel || actionPending}
            aria-busy={cancelTask.isPending || undefined}
          >
            {currentTask.status === "cancelling" ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <XCircle size={15} aria-hidden="true" />
            )}
            {currentTask.status === "cancelling" ? "取消中…" : "取消任务"}
          </button>
        </>
      );
    }
    if (terminal && currentTask) {
      if (currentTask.retryable_failed > 0) {
        return (
          <>
            <button type="button" className="button ghost" onClick={closeIfIdle}>
              关闭
            </button>
            <button
              ref={completeRef}
              type="button"
              className="button primary"
              onClick={() => void handleRetry()}
              disabled={actionPending}
              data-dialog-initial
            >
              {retryTask.isPending ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <RotateCcw size={15} aria-hidden="true" />
              )}
              重试失败项（{currentTask.retryable_failed}）
            </button>
          </>
        );
      }
      return (
        <button
          ref={completeRef}
          type="button"
          className="button primary"
          onClick={closeIfIdle}
          data-dialog-initial
        >
          完成
        </button>
      );
    }
    if (starting) {
      return (
        <span className="remove-zones-running-hint" role="status">
          {loadingRestored ? "正在读取任务状态…" : "正在创建任务并扫描…"}
        </span>
      );
    }
    if (taskLoadError) {
      return (
        <>
          <button type="button" className="button ghost" onClick={closeIfIdle}>
            关闭
          </button>
          <button
            type="button"
            className="button primary"
            disabled={taskQuery.isFetching}
            onClick={() => void taskQuery.refetch()}
            data-dialog-initial
          >
            <RefreshCw size={15} aria-hidden="true" />
            重试
          </button>
        </>
      );
    }
    return (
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
          className="button primary"
          onClick={launchTask}
          disabled={(scopeChoice === "account" && !account) || startTask.isPending}
          aria-busy={startTask.isPending || undefined}
        >
          {startTask.isPending ? (
            <Loader2 size={15} className="spin" aria-hidden="true" />
          ) : (
            <Search size={15} aria-hidden="true" />
          )}
          扫描待迁移域名
        </button>
      </>
    );
  }

  return (
    <div
      className="modal-backdrop remove-zones-backdrop"
      role="presentation"
      onClick={closeIfIdle}
    >
      <div
        className="modal remove-zones-modal moved-removal-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="moved-removal-title"
        aria-busy={modalBusy || undefined}
        ref={dialogRef}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="moved-removal-title">移除待迁移域名</h2>
            <p className="modal-subtitle">
              {activeScopeLabel
                ? `${activeScopeLabel} · `
                : "选择扫描范围 · "}
              永久删除 Cloudflare zone，不可恢复
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={closeIfIdle}
            disabled={modalBusy}
            aria-label="关闭"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body remove-zones-body moved-removal-body">
          {shownError && (
            <div className="inline-warning moved-removal-error" role="alert">
              <AlertTriangle size={14} aria-hidden="true" />
              <span>{shownError}</span>
            </div>
          )}
          {renderBody()}
        </div>
        <footer className="modal-actions remove-zones-actions">
          {renderFooter()}
        </footer>
      </div>
    </div>
  );
}
