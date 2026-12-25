import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, ReactNode } from "react";
import type {
  ApiListRemovalPreview,
  ApiListRemovalSnapshot,
  ApiListRemovalUnmatchedEntry,
  ApiListRemovalItem,
} from "../types";
import { ApiError } from "../api/client";
import {
  useCancelListRemovalTask,
  useConfirmListRemovalTask,
  useListRemovalTask,
  usePreviewListRemoval,
  useRetryListRemovalTask,
  useStartListRemovalTask,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import {
  clearStoredListRemovalId,
  isListRemovalActiveStatus,
  isListRemovalTerminalStatus,
  listRemovalItemKey,
  listRemovalUnmatchedReasonLabel,
  readStoredListRemovalId,
  storeListRemovalId,
} from "../shared/listRemoval";
import { useDialogFocus } from "../shared/useDialogFocus";
import {
  AccountErrors,
  EventRows,
  MovedAccountScanTable,
  MovedItemsTable,
  ProgressLog,
} from "./ZoneRemovalShared";

const MAX_LIST_BYTES = 2 * 1024 * 1024;

type Group = { account: string; items: ApiListRemovalItem[] };

function groupByAccount(items: ApiListRemovalItem[]): Group[] {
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

function UnmatchedTable({
  entries,
  total,
}: {
  entries: ApiListRemovalUnmatchedEntry[];
  total: number;
}) {
  if (total <= 0) return null;
  const shown = entries.length < total
    ? `显示前 ${entries.length} 条`
    : `共 ${total} 条`;
  return (
    <details className="moved-removal-events list-removal-unmatched">
      <summary>
        未匹配清单条目 {total} 条（{shown}，查看原因）
      </summary>
      <div
        className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-account"
        role="region"
        aria-label="未匹配清单条目"
        tabIndex={0}
      >
        <table className="zone-result-table moved-removal-table">
          <thead>
            <tr>
              <th scope="col" className="moved-removal-col-seq">
                序号
              </th>
              <th scope="col" className="moved-removal-col-account">
                账号
              </th>
              <th scope="col" className="moved-removal-col-domain">
                清单域名
              </th>
              <th scope="col" className="moved-removal-col-message">
                原因
              </th>
            </tr>
          </thead>
          <tbody>
            {entries.map((row, index) => (
              <tr
                key={`${row.account}/${row.zone}/${index}`}
                className="is-muted"
                data-list-unmatched={`${row.account || ""}/${row.zone}`}
              >
                <td className="moved-removal-seq">{index + 1}</td>
                <td
                  className="moved-removal-account"
                  title={row.account || "未限定账号"}
                >
                  {row.account || "—"}
                </td>
                <td className="moved-removal-domain" title={row.zone}>
                  {row.zone}
                </td>
                <td className="moved-removal-message">
                  {listRemovalUnmatchedReasonLabel(row.reason)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function outcomeMeta(task: ApiListRemovalSnapshot): {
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
        title: "清单未匹配到可移除域名",
        description:
          task.unmatched_entries_total > 0
            ? `全部账号扫描完成，清单中 ${task.unmatched_entries_total} 条未匹配到同名 zone，没有需要移除的域名。`
            : "全部账号扫描完成，清单未匹配到同名 zone。",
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
      description: "选中的清单 zone 已从 Cloudflare 移除，列表已同步刷新。",
      barTone: "done",
    };
  }
  if (task.status === "partial") {
    if (task.total === 0) {
      return {
        tone: "is-warning",
        icon: <AlertTriangle size={18} aria-hidden="true" />,
        title: "扫描完成，但部分账号读取失败",
        description: `${task.account_errors.length} 个账号读取失败，未能确认这些账号中的清单域名；请查看失败原因后重新扫描。`,
        barTone: "partial",
      };
    }
    if (task.failed === 0 && task.account_errors.length > 0) {
      return {
        tone: "is-warning",
        icon: <AlertTriangle size={18} aria-hidden="true" />,
        title: `已移除 ${task.removed} 个，跳过 ${task.skipped} 个，${task.account_errors.length} 个账号扫描失败`,
        description:
          "部分账号读取失败，扫描结果可能不完整；请查看失败账号后重新扫描。已移除的域名不会回滚。",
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
    description: `已移除 ${task.removed} 个，跳过 ${task.skipped} 个，已取消 ${task.cancelled} 个；已移除的域名不会恢复，需要继续时请重新提供清单并确认。`,
    barTone: "cancelled",
  };
}

function byteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}

export default function ListRemovalDialog({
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
    readStoredListRemovalId(),
  );
  const [task, setTask] = useState<ApiListRemovalSnapshot | null>(null);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [scopeChoice, setScopeChoice] = useState<"account" | "all">(() =>
    account ? "account" : "all",
  );
  const [listText, setListText] = useState("");
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<ApiListRemovalPreview | null>(null);
  const [previewText, setPreviewText] = useState("");

  const fileRef = useRef<HTMLInputElement>(null);
  const startInFlightRef = useRef(false);
  const parseLockRef = useRef(false);
  const actionLockRef = useRef(false);
  const selectionInitRef = useRef<string | null>(null);
  const terminalHandledRef = useRef<string | null>(null);
  const resultFocusedRef = useRef<string | null>(null);
  const completeRef = useRef<HTMLButtonElement>(null);

  const taskQuery = useListRemovalTask(taskId);
  const previewList = usePreviewListRemoval();
  const startTask = useStartListRemovalTask();
  const confirmTask = useConfirmListRemovalTask();
  const cancelTask = useCancelListRemovalTask();
  const retryTask = useRetryListRemovalTask();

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
    currentTask && isListRemovalActiveStatus(currentTask.status) && !expired,
  );
  const terminal = Boolean(
    currentTask && isListRemovalTerminalStatus(currentTask.status) && !expired,
  );
  const actionPending =
    confirmTask.isPending || cancelTask.isPending || retryTask.isPending;
  const starting = startTask.isPending || loadingRestored;
  const previewCurrent = preview && previewText === listText ? preview : null;
  const parsing = previewList.isPending;
  const modalBusy = taskActive || starting || actionPending || parsing;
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
        selected.has(listRemovalItemKey(item)),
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

  async function parseListText(text: string) {
    if (parseLockRef.current) return;
    const trimmed = text.trim();
    if (!trimmed) {
      setError("请提供域名清单");
      setPreview(null);
      setPreviewText("");
      return;
    }
    if (byteLength(text) > MAX_LIST_BYTES) {
      setError("清单内容过大（上限 2MB）");
      setPreview(null);
      setPreviewText("");
      return;
    }
    parseLockRef.current = true;
    setError("");
    try {
      const data = await previewList.mutateAsync(text);
      setPreview(data);
      setPreviewText(text);
    } catch (err) {
      setPreview(null);
      setPreviewText("");
      setError(apiErrorText(err));
    } finally {
      parseLockRef.current = false;
    }
  }

  async function handleChooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > MAX_LIST_BYTES) {
      setError("清单内容过大（上限 2MB）");
      return;
    }
    try {
      const text = (await file.text()).replace(/^\ufeff/, "");
      if (byteLength(text) > MAX_LIST_BYTES) {
        setError("清单内容过大（上限 2MB）");
        return;
      }
      setListText(text);
      setFileName(file.name);
      setPreview(null);
      setPreviewText("");
      setError("");
      await parseListText(text);
    } catch (err) {
      setError(
        "读取文件失败：" + (err instanceof Error ? err.message : String(err)),
      );
    }
  }

  function handleListTextChange(value: string) {
    setListText(value);
    setFileName("");
    setPreview(null);
    setPreviewText("");
    setError("");
  }

  function launchTask() {
    if (startInFlightRef.current) return;
    if (scopeChoice === "account" && !account) {
      setError("请先在域名管理页选择账号，或改用全部账号");
      return;
    }
    if (!previewCurrent) {
      setError("请先解析清单并确认有效条目");
      return;
    }
    if (previewCurrent.entries_total <= 0) {
      setError("清单中没有有效域名");
      return;
    }
    startInFlightRef.current = true;
    setError("");
    const payload = {
      scope: scopeChoice,
      account: scopeChoice === "account" ? account : "",
      text: listText,
    };
    void (async () => {
      try {
        const data = await startTask.mutateAsync(payload);
        setTask(data);
        setTaskId(data.task_id);
        storeListRemovalId(data.task_id);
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
    clearStoredListRemovalId();
    onClose();
  }

  const dialogRef = useDialogFocus(closeIfIdle);

  useEffect(() => {
    if (taskQuery.data) setTask(taskQuery.data);
  }, [taskQuery.data]);

  useEffect(() => {
    if (!taskId) return;
    if (taskQuery.error instanceof ApiError && taskQuery.error.status === 404) {
      clearStoredListRemovalId();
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
          .map(listRemovalItemKey),
      ),
    );
  }, [currentTask]);

  useEffect(() => {
    if (!currentTask || expired) return;
    if (!isListRemovalTerminalStatus(currentTask.status)) return;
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
          ? `扫描完成：清单未匹配到可移除域名（未匹配 ${currentTask.unmatched_entries_total} 条）`
          : `清单域名移除完成：已移除 ${currentTask.removed}，跳过 ${currentTask.skipped}`,
      );
    } else if (currentTask.status === "partial") {
      onNotify(
        currentTask.total === 0
          ? `扫描完成，${currentTask.account_errors.length} 个账号读取失败`
          : `清单域名移除部分完成：已移除 ${currentTask.removed}，跳过 ${currentTask.skipped}，失败 ${currentTask.failed}`,
      );
    } else if (currentTask.status === "failed") {
      onNotify(
        currentTask.error
          ? `清单域名移除失败：${currentTask.error}`
          : `清单域名移除失败：${currentTask.failed} 项失败`,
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
    if (!isListRemovalTerminalStatus(currentTask.status)) {
      resultFocusedRef.current = null;
      return;
    }
    const key = `${currentTask.task_id}:${currentTask.run_seq}:${currentTask.status}`;
    if (resultFocusedRef.current === key) return;
    resultFocusedRef.current = key;
    const timer = window.setTimeout(() => completeRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [currentTask, expired]);

  function toggleItem(item: ApiListRemovalItem) {
    setSelected((current) => {
      const next = new Set(current);
      const key = listRemovalItemKey(item);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
    setError("");
  }

  function toggleGroup(items: ApiListRemovalItem[]) {
    setSelected((current) => {
      const next = new Set(current);
      const all = items.every((item) => current.has(listRemovalItemKey(item)));
      for (const item of items) {
        const key = listRemovalItemKey(item);
        if (all) next.delete(key);
        else next.add(key);
      }
      return next;
    });
    setError("");
  }

  function selectAll() {
    setSelected(new Set(availableItems.map(listRemovalItemKey)));
    setError("");
  }

  function clearSelection() {
    setSelected(new Set());
    setError("");
  }

  function changeToSetup() {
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
    clearStoredListRemovalId();
    setTaskId(null);
    setTask(null);
    setExpired(false);
    setError("");
    setSelected(new Set());
    setScopeChoice(nextScope);
    setListText("");
    setFileName("");
    setPreview(null);
    setPreviewText("");
    selectionInitRef.current = null;
    terminalHandledRef.current = null;
    resultFocusedRef.current = null;
    if (fileRef.current) fileRef.current.value = "";
  }

  function handleTaskGone() {
    clearStoredListRemovalId();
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
      <div className="list-removal-setup">
        <div className="inline-warning remove-zones-warning" role="note">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>清单中的域名是本次删除目标</strong>
            <p>
              将永久移除匹配并被确认勾选的 Cloudflare zone，同时删除 DNS
              记录与配置，无法恢复；不会删除注册商处的域名。删除前会重新读取账号
              zone 列表，已不存在或域名信息变化的项自动跳过。
            </p>
            <p>
              扫描只读取所选账号的 zone
              列表，不会删除任何内容；下一步实时列出匹配结果与未匹配清单条目，确认勾选后才开始移除。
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
              name="list-removal-scope"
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
                  ? "只匹配该账号中的清单域名；清单限定其它账号的条目会列为未匹配"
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
              name="list-removal-scope"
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
              <span>
                匹配全部已配置账号中的清单域名；未写账号的条目对所有账号生效
              </span>
            </span>
          </label>
        </fieldset>
        <section className="list-removal-input" aria-label="域名清单">
          <label className="field">
            <span className="field-label">域名清单</span>
            <textarea
              rows={6}
              value={listText}
              onChange={(event) => handleListTextChange(event.target.value)}
              placeholder={
                "每行一个域名或 URL，例如 example.com\nCSV 表头：account,zone（account 可留空）"
              }
              aria-describedby="list-removal-hint"
              spellCheck={false}
              autoComplete="off"
              data-dialog-initial
            />
            <span className="field-hint" id="list-removal-hint">
              每行一个域名/URL 或 CSV（表头含 `zone` 列，可选 `account`
              列）；2MB 内。account 为空表示对所选范围内所有账号生效；清单内域名仅作为删除目标。
            </span>
          </label>
          <div className="list-removal-file-row">
            <label className="button ghost list-removal-file-button">
              <Upload size={14} aria-hidden="true" />
              选择 .txt / .csv 文件
              <input
                ref={fileRef}
                type="file"
                accept=".txt,.csv"
                aria-label="选择域名清单文件"
                onChange={(event) => void handleChooseFile(event)}
                disabled={parsing || starting}
              />
            </label>
            {fileName && (
              <span className="list-removal-file-name" title={fileName}>
                {fileName}
              </span>
            )}
            <span className="list-removal-toolbar-spacer" />
            <button
              type="button"
              className="button ghost"
              onClick={() => void parseListText(listText)}
              disabled={parsing || !listText.trim()}
              aria-busy={parsing || undefined}
              data-list-parse
            >
              {parsing ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <Search size={14} aria-hidden="true" />
              )}
              {parsing ? "解析中…" : "解析清单"}
            </button>
          </div>
          {previewCurrent && (
            <div
              className={`remove-zones-result ${
                previewCurrent.entries_total > 0 &&
                previewCurrent.invalid_total === 0
                  ? "is-done"
                  : "is-warning"
              }`}
              role="status"
              data-list-preview
            >
              {previewCurrent.entries_total > 0 &&
              previewCurrent.invalid_total === 0 ? (
                <CheckCircle2 size={16} aria-hidden="true" />
              ) : (
                <AlertTriangle size={16} aria-hidden="true" />
              )}
              <div>
                <strong>
                  清单解析完成：有效 {previewCurrent.entries_total} 条
                  {previewCurrent.account_entries_total > 0
                    ? `（其中 ${previewCurrent.account_entries_total} 条限定账号）`
                    : ""}
                </strong>
                <p>
                  忽略重复 {previewCurrent.duplicate_total} 条，无效{" "}
                  {previewCurrent.invalid_total} 条
                  {previewCurrent.entries_total === 0
                    ? "；请修正清单后再扫描。"
                    : previewCurrent.invalid_total > 0
                      ? "；无效行不会参与匹配。"
                      : "；可以开始扫描匹配账号域名。"}
                </p>
              </div>
            </div>
          )}
          {previewCurrent && previewCurrent.invalid_items.length > 0 && (
            <details className="moved-removal-events moved-removal-errors">
              <summary>
                查看无效行（
                {previewCurrent.invalid_items.length < previewCurrent.invalid_total
                  ? `显示前 ${previewCurrent.invalid_items.length} 条 / 共 ${previewCurrent.invalid_total} 条`
                  : `共 ${previewCurrent.invalid_total} 条`}
                ）
              </summary>
              <ul>
                {previewCurrent.invalid_items.map((item, index) => (
                  <li key={`${item.line}-${index}`}>
                    <strong>第 {item.line} 行</strong>
                    <span>{item.reason}</span>
                    <span title={item.raw}>{item.raw || "（空）"}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {previewCurrent && previewCurrent.preview_items.length > 0 && (
            <details className="moved-removal-events">
              <summary>
                查看有效条目（
                {previewCurrent.preview_items.length < previewCurrent.entries_total
                  ? `前 ${previewCurrent.preview_items.length} 条 / 共 ${previewCurrent.entries_total} 条`
                  : `共 ${previewCurrent.entries_total} 条`}
                ）
              </summary>
              <div className="chip-row">
                {previewCurrent.preview_items.map((item, index) => (
                  <span
                    className="step-chip"
                    key={`${item.account}/${item.zone}/${index}`}
                  >
                    {item.account ? `${item.account}/` : ""}
                    {item.zone}
                  </span>
                ))}
              </div>
            </details>
          )}
        </section>
      </div>
    );
  }

  function renderScanning(current: ApiListRemovalSnapshot) {
    const totalAccounts = Math.max(0, current.accounts_total);
    const scanned = Math.min(totalAccounts, current.accounts_scanned);
    const barWidth =
      totalAccounts > 0 ? Math.round((scanned / totalAccounts) * 100) : 0;
    const concurrency = Math.max(1, current.params.scan_workers || 4);
    const scanningAccounts = current.account_scans
      .filter((row) => row.status === "scanning")
      .map((row) => row.account);
    const activeCount = Math.min(scanningAccounts.length, concurrency);
    return (
      <>
        <div
          className="remove-zones-live moved-removal-scan"
          data-list-scan
          data-list-scan-concurrency={concurrency}
          data-list-scan-active={activeCount}
          role="status"
          aria-live="polite"
        >
          <div className="remove-zones-live-head">
            <span className="remove-zones-live-title">
              <Loader2 size={15} className="spin" aria-hidden="true" />
              {current.scope === "account"
                ? `正在按清单匹配当前账号 ${current.account} 的域名`
                : "正在按清单匹配全部账号的域名"}
            </span>
            <span className="remove-zones-concurrency-badge">
              并发 {concurrency}
            </span>
          </div>
          <div
            className="remove-zones-slots"
            aria-label={`扫描并发槽位 ${activeCount}/${concurrency}`}
            data-list-scan-slots
          >
            {Array.from({ length: concurrency }).map((_, index) => (
              <span
                key={index}
                className={`remove-zones-slot${index < activeCount ? " is-active" : ""}`}
                data-list-scan-slot={index < activeCount ? "active" : "idle"}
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
              清单有效 <strong>{current.entries_total}</strong> 条
            </span>
            <span>
              已匹配 <strong>{current.total}</strong>
            </span>
            <span>
              扫描中 <strong>{scanningAccounts.length}</strong> 个账号
            </span>
            <span className="remove-zones-live-step">
              {formatElapsed(current.elapsed_ms)}
            </span>
          </div>
        </div>
        <AccountErrors errors={current.account_errors} mode="list" />
        <section
          className="moved-removal-section moved-removal-account-scan-section"
          aria-label="账号扫描明细"
          data-list-account-scans
        >
          <div className="moved-removal-section-head">
            <strong>账号扫描明细</strong>
            <span>
              已扫描 {scanned}/{totalAccounts} 个账号 · 匹配{" "}
              {current.total} 个
              {current.invalid_total > 0
                ? ` · 清单无效 ${current.invalid_total} 条已忽略`
                : ""}
            </span>
          </div>
          {current.account_scans.length > 0 ? (
            <MovedAccountScanTable
              accounts={current.account_scans}
              mode="list"
            />
          ) : (
            <p className="moved-removal-log-empty">暂无账号扫描信息</p>
          )}
        </section>
        {current.items.length > 0 ? (
          <div className="moved-removal-live-found" data-list-found>
            <div className="moved-removal-live-found-head">
              <span>
                已匹配 <strong>{current.total}</strong> 个清单域名
              </span>
              <span>按账号实时列出，扫描完成后可统一勾选确认</span>
            </div>
            <MovedItemsTable
              items={current.items}
              mode="scanning"
              label="实时匹配的清单域名"
              zoneStatusFallback=""
            />
          </div>
        ) : (
          <div className="moved-removal-live-empty" role="status">
            <Loader2 size={14} className="spin" aria-hidden="true" />
            <span>
              正在读取账号 zone
              列表，匹配清单中的域名后会实时列在这里…
            </span>
          </div>
        )}
        <ProgressLog
          title="扫描进度日志"
          kind="scan"
          events={current.events}
          live
        />
        <p className="form-hint moved-removal-hint">
          扫描只读取账号 zone 列表并按清单匹配，不会删除任何内容；完成后会列出匹配结果、未匹配条目并等待确认。
        </p>
      </>
    );
  }

  function renderPreview(current: ApiListRemovalSnapshot) {
    return (
      <>
        <div className="inline-warning remove-zones-warning" role="note">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>
              匹配到 {current.available} 个清单域名，分布在{" "}
              {groupedAvailable.length} 个账号
              {current.unmatched_entries_total > 0
                ? `；另有 ${current.unmatched_entries_total} 条清单未匹配`
                : ""}
            </strong>
            <p>
              将永久移除选中的 Cloudflare zone，同时删除 DNS
              记录与配置，无法恢复；不会删除注册商处的域名。删除前会重新读取账号
              zone 列表，已不存在或域名信息变化的项自动跳过。
            </p>
            <p>
              清单有效 {current.entries_total} 条
              {current.invalid_total > 0
                ? `（无效 ${current.invalid_total} 条已忽略）`
                : ""}
              ；未匹配条目不会被删除。请确认列表并点击下方移除按钮；已移除的项不会因后续失败回滚，此操作不写本地快照，如需备份请先导出。
            </p>
          </div>
        </div>
        <AccountErrors errors={current.account_errors} mode="list" />
        <div className="moved-removal-toolbar">
          <span className="moved-removal-count">
            已选 <strong>{selectedCount}</strong> / {current.available} 个域名
          </span>
          <span className="moved-removal-toolbar-actions">
            <button
              type="button"
              className="button ghost"
              onClick={changeToSetup}
              disabled={actionPending}
              data-list-change-scope
            >
              <RefreshCw size={13} aria-hidden="true" />
              更换清单/范围
            </button>
            <button
              type="button"
              className="button ghost"
              onClick={selectAll}
              disabled={
                selectedCount === availableItems.length || actionPending
              }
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
              selected.has(listRemovalItemKey(item)),
            ).length;
            const allSelected = chosen === group.items.length;
            const partiallySelected = chosen > 0 && !allSelected;
            return (
              <label
                className={`moved-removal-account-pick${
                  allSelected ? " is-selected" : ""
                }`}
                key={group.account}
                data-list-account={group.account}
              >
                <input
                  type="checkbox"
                  checked={allSelected}
                  ref={(element) => {
                    if (element) element.indeterminate = partiallySelected;
                  }}
                  onChange={() => toggleGroup(group.items)}
                  disabled={actionPending}
                  aria-label={`选择账号 ${group.account} 的全部匹配域名`}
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
          label="待移除清单域名列表"
          selected={selected}
          onToggleItem={toggleItem}
          disabled={actionPending}
          zoneStatusFallback=""
        />
        <UnmatchedTable
          entries={current.unmatched_entries}
          total={current.unmatched_entries_total}
        />
      </>
    );
  }

  function renderRunning(current: ApiListRemovalSnapshot) {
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
          data-list-live
          data-list-concurrency={concurrency}
          data-list-active={activeCount}
        >
          <div className="remove-zones-live-head">
            <span className="remove-zones-live-title">
              <Loader2 size={15} className="spin" aria-hidden="true" />
              {cancelling ? "正在取消任务" : "正在移除清单域名"}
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
                data-list-slot={index < activeCount ? "active" : "idle"}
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
          zoneStatusFallback=""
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

  function renderResult(current: ApiListRemovalSnapshot) {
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
        <AccountErrors errors={current.account_errors} mode="list" />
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
            zoneStatusFallback=""
          />
        )}
        <UnmatchedTable
          entries={current.unmatched_entries}
          total={current.unmatched_entries_total}
        />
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
                ? "下方保留最后一次任务状态，无法确认未完成域名是否已移除；请刷新域名管理页核对后重新选择清单与范围。"
                : "请重新选择清单与范围并扫描。"}
            </span>
          </div>
          {currentTask && currentTask.total > 0 && (
            <MovedItemsTable
              items={currentTask.items}
              mode="result"
              label="最后任务状态明细"
              terminal
              zoneStatusFallback=""
            />
          )}
          {currentTask && (
            <UnmatchedTable
              entries={currentTask.unmatched_entries}
              total={currentTask.unmatched_entries_total}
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
            : "正在创建任务并按清单匹配账号域名…"}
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
            onClick={changeToSetup}
            data-dialog-initial
          >
            <RefreshCw size={15} aria-hidden="true" />
            重新选择清单与范围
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
    if (currentTask && isListRemovalActiveStatus(currentTask.status)) {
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
          {loadingRestored ? "正在读取任务状态…" : "正在创建任务并匹配…"}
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
    const canScan =
      Boolean(previewCurrent) &&
      previewCurrent!.entries_total > 0 &&
      !parsing &&
      (scopeChoice !== "account" || Boolean(account));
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
          disabled={!canScan || startTask.isPending}
          aria-busy={startTask.isPending || undefined}
        >
          {startTask.isPending ? (
            <Loader2 size={15} className="spin" aria-hidden="true" />
          ) : (
            <Search size={15} aria-hidden="true" />
          )}
          扫描匹配域名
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
        className="modal remove-zones-modal moved-removal-modal list-removal-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="list-removal-title"
        aria-busy={modalBusy || undefined}
        ref={dialogRef}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="list-removal-title">按清单移除域名</h2>
            <p className="modal-subtitle">
              {activeScopeLabel
                ? `${activeScopeLabel} · `
                : "选择范围并提供清单 · "}
              清单内域名为删除目标，永久删除 Cloudflare zone，不可恢复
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
