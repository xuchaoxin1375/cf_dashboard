import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type {
  Account,
  ApiFindBatchSnapshot,
  ApiFindDomainsPreview,
  ApiFindHit,
  RuntimeSettings,
} from "../types";
import { ApiError } from "../api/client";
import {
  useCancelFindBatch,
  useContinueFindBatch,
  useFindBatchScan,
  usePreviewFindDomains,
  useStartFindBatch,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import {
  clearStoredFindBatchId,
  findBatchAllHits,
  isFindBatchActiveStatus,
  isFindBatchTerminalStatus,
  readStoredFindBatchId,
  storeFindBatchId,
} from "../shared/findScan";
import { formatElapsed } from "../shared/format";
import { useDialogFocus } from "../shared/useDialogFocus";
import FindDetailDialog from "./FindDetailDialog";
import {
  FindDomainSummaryTable,
  FindErrorDetails,
  FindHitTable,
  FindUncheckedDetails,
} from "./FindResultTables";
import { ProgressLog } from "./ZoneRemovalShared";

const MAX_LIST_BYTES = 2 * 1024 * 1024;
const STOP_ON_FIRST_KEY = "cf-find-stop-on-first";

function readStopOnFirst(): boolean {
  try {
    return localStorage.getItem(STOP_ON_FIRST_KEY) !== "false";
  } catch {
    return true;
  }
}

function byteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}

function isExpiredError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

function errorText(error: unknown): string {
  if (isExpiredError(error)) {
    return "查找任务已失效（WebUI 服务可能已重启），请重新查找";
  }
  return apiErrorText(error);
}

function batchStatusLabel(status: string): string {
  if (status === "pending") return "等待开始";
  if (status === "running") return "正在查找";
  if (status === "cancelling") return "正在取消";
  if (status === "done") return "查找完成";
  if (status === "partial") return "部分读取失败";
  if (status === "failed") return "查找失败";
  if (status === "cancelled") return "已取消";
  return status || "等待开始";
}

function outcomeMeta(scan: ApiFindBatchSnapshot): {
  tone: "is-done" | "is-warning" | "is-failed";
  icon: ReactNode;
  title: string;
  description: string;
  barTone: string;
} {
  const hitDomains = scan.domains.filter((item) => item.hits > 0).length;
  if (scan.status === "done") {
    const uncheckedNote =
      scan.unchecked > 0
        ? `已检查 ${scan.checked}/${scan.total} 项，${scan.unchecked} 项未检查（命中即停）；可继续查询剩余账号，或打开命中结果。`
        : `已检查全部 ${scan.total} 项（${scan.domains_total} 个域名 × ${scan.accounts_total} 个账号）。`;
    return {
      tone: "is-done",
      icon: <CheckCircle2 size={18} aria-hidden="true" />,
      title:
        hitDomains > 0
          ? `查找完成：${hitDomains} 个域名命中`
          : "查找完成：未找到匹配域名",
      description:
        scan.hits > 0
          ? `共命中 ${scan.hits} 个账号。${uncheckedNote}`
          : uncheckedNote,
      barTone: "done",
    };
  }
  if (scan.status === "partial") {
    return {
      tone: "is-warning",
      icon: <AlertTriangle size={18} aria-hidden="true" />,
      title: `查找完成，部分账号读取失败${
        hitDomains > 0 ? `（命中 ${hitDomains} 个域名）` : ""
      }`,
      description: `${scan.failed} 项读取失败，未被判定为未找到；${
        scan.unchecked > 0 ? `另有 ${scan.unchecked} 项未检查。` : ""
      }请查看读取失败账号后重试或继续查询。`,
      barTone: "partial",
    };
  }
  if (scan.status === "failed") {
    return {
      tone: "is-failed",
      icon: <XCircle size={18} aria-hidden="true" />,
      title: "查找失败：所有账号均未能读取",
      description:
        "这不能判定为“域名不存在”。请检查网络/代理、账号 Token 的 Zone:Read 权限后重试。",
      barTone: "failed",
    };
  }
  return {
    tone: "is-warning",
    icon: <XCircle size={18} aria-hidden="true" />,
    title: "查找已取消",
    description: `已完成 ${scan.domains_completed}/${scan.domains_total} 个域名，已检查 ${scan.checked}/${scan.total} 项；已完成域名的结果保留，可继续查询剩余账号。`,
    barTone: "cancelled",
  };
}

export default function FindDialog({
  accounts,
  runtime,
  onClose,
  onOpenWorkspace,
  onNotify,
}: {
  accounts: Account[];
  runtime: RuntimeSettings;
  onClose: () => void;
  onOpenWorkspace: (account: string, zone: string) => void;
  onNotify: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const [scanId, setScanId] = useState<string | null>(() =>
    readStoredFindBatchId(),
  );
  const [scan, setScan] = useState<ApiFindBatchSnapshot | null>(null);
  const [listText, setListText] = useState("");
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<ApiFindDomainsPreview | null>(null);
  const [previewText, setPreviewText] = useState("");
  const [stopOnFirst, setStopOnFirst] = useState(readStopOnFirst);
  const [error, setError] = useState("");
  const [expired, setExpired] = useState(false);
  const [detailHit, setDetailHit] = useState<ApiFindHit | null>(null);
  const [blockedNotice, setBlockedNotice] = useState("");

  const fileRef = useRef<HTMLInputElement>(null);
  const summaryRef = useRef<HTMLDivElement>(null);
  const footerPrimaryRef = useRef<HTMLButtonElement>(null);
  const actionLockRef = useRef(false);
  const parseLockRef = useRef(false);
  const startLockRef = useRef(false);
  const terminalFocusedRef = useRef(false);
  const busyRef = useRef(false);

  const previewMutation = usePreviewFindDomains();
  const startMutation = useStartFindBatch();
  const cancelMutation = useCancelFindBatch();
  const continueMutation = useContinueFindBatch();
  const scanQuery = useFindBatchScan(scanId);

  const currentTask = scanQuery.data ?? scan;
  const taskLoadError =
    scanId &&
    scanQuery.isError &&
    !isExpiredError(scanQuery.error)
      ? apiErrorText(scanQuery.error)
      : "";
  const loadingRestored =
    Boolean(scanId) &&
    scanQuery.isPending &&
    !currentTask &&
    !expired &&
    !taskLoadError;
  const active = Boolean(
    currentTask &&
      isFindBatchActiveStatus(currentTask.status) &&
      !expired &&
      scanId,
  );
  const terminal = Boolean(
    currentTask &&
      isFindBatchTerminalStatus(currentTask.status) &&
      !expired &&
      scanId,
  );
  const actionPending = cancelMutation.isPending || continueMutation.isPending;
  const parsing = previewMutation.isPending;
  const starting = startMutation.isPending || loadingRestored;
  const modalBusy = active || starting || actionPending;
  busyRef.current = modalBusy;

  const previewCurrent =
    preview && previewText === listText ? preview : null;
  const setupBusy = parsing || startMutation.isPending;
  const canStart =
    Boolean(listText.trim()) &&
    accounts.length > 0 &&
    !setupBusy &&
    (!previewCurrent || previewCurrent.domains_total > 0);

  const hitRows = useMemo(
    () =>
      currentTask
        ? findBatchAllHits(currentTask).map(({ hit, domainIndex }) => ({
            hit,
            domain: currentTask.domains[domainIndex]?.domain || hit.zone,
          }))
        : [],
    [currentTask],
  );

  const outcome =
    currentTask &&
    (terminal ||
      (expired && isFindBatchTerminalStatus(currentTask.status)))
      ? outcomeMeta(currentTask)
      : null;
  const concurrency = currentTask
    ? Math.max(
        1,
        Math.min(
          currentTask.params.account_workers,
          currentTask.accounts_total || 1,
        ),
      )
    : 1;
  const activeSlots = currentTask
    ? Math.min(currentTask.in_flight.length, concurrency)
    : 0;
  const progressPercent =
    currentTask && currentTask.domains_total > 0
      ? Math.min(
          100,
          Math.round(
            (currentTask.domains_completed / currentTask.domains_total) * 100,
          ),
        )
      : 0;

  useEffect(() => {
    if (scanQuery.data) setScan(scanQuery.data);
  }, [scanQuery.data]);

  useEffect(() => {
    if (!scanId) return;
    if (isExpiredError(scanQuery.error)) {
      clearStoredFindBatchId();
      setExpired(true);
      setScanId(null);
      setError("");
      setBlockedNotice("");
    }
  }, [scanId, scanQuery.error]);

  useEffect(() => {
    try {
      if (scanId) storeFindBatchId(scanId);
      else clearStoredFindBatchId();
    } catch {
      // 本机浏览器禁用 sessionStorage 时不影响当前弹窗。
    }
  }, [scanId]);

  useEffect(() => {
    try {
      localStorage.setItem(STOP_ON_FIRST_KEY, String(stopOnFirst));
    } catch {
      // 偏好保存失败不影响本次查找。
    }
  }, [stopOnFirst]);

  useEffect(() => {
    if (!modalBusy) setBlockedNotice("");
  }, [modalBusy]);

  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => summaryRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [active, currentTask?.scan_id]);

  useEffect(() => {
    if (!terminal) {
      terminalFocusedRef.current = false;
      return;
    }
    if (terminalFocusedRef.current) return;
    terminalFocusedRef.current = true;
    const timer = window.setTimeout(
      () => footerPrimaryRef.current?.focus(),
      0,
    );
    return () => window.clearTimeout(timer);
  }, [terminal]);

  function requestClose() {
    if (busyRef.current || actionLockRef.current) {
      setBlockedNotice(
        active
          ? "查找进行中，暂不能关闭弹窗；请等待完成或点击“取消查找”。"
          : "正在提交或读取状态，暂不能关闭弹窗。",
      );
      return;
    }
    clearStoredFindBatchId();
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

  function handleExpired() {
    clearStoredFindBatchId();
    setExpired(true);
    setScanId(null);
    setError("");
    setBlockedNotice("");
  }

  async function parseText(
    text: string,
    silentEmpty = false,
  ): Promise<ApiFindDomainsPreview | null> {
    if (parseLockRef.current) return null;
    const trimmed = text.trim();
    if (!trimmed) {
      if (!silentEmpty) setError("请提供域名清单");
      return null;
    }
    if (byteLength(text) > MAX_LIST_BYTES) {
      setError("清单内容过大（上限 2MB）");
      return null;
    }
    parseLockRef.current = true;
    setError("");
    try {
      const data = await previewMutation.mutateAsync(text);
      setPreview(data);
      setPreviewText(text);
      if (!silentEmpty && data.domains_total <= 0) {
        setError("清单中没有有效域名");
      }
      return data;
    } catch (err) {
      setPreview(null);
      setPreviewText("");
      setError(errorText(err));
      return null;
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
      await parseText(text);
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

  async function launch() {
    if (startLockRef.current || setupBusy) return;
    const text = listText;
    if (!text.trim()) {
      setError("请提供域名清单");
      return;
    }
    if (!accounts.length) {
      setError("当前没有可用账号。请先检查账号配置后再查找。");
      return;
    }
    startLockRef.current = true;
    setError("");
    try {
      let parsed = previewCurrent;
      if (!parsed) {
        parsed = await parseText(text, true);
        if (!parsed) return;
      }
      if (parsed.domains_total <= 0) {
        setError("清单中没有有效域名，请修正后重试");
        return;
      }
      const data = await startMutation.mutateAsync({
        text,
        speed: runtime.speed,
        max_retries: runtime.maxRetries,
        stop_on_first: stopOnFirst,
      });
      queryClient.setQueryData(["find-batch-scan", data.scan_id], data);
      setScan(data);
      setScanId(data.scan_id);
      setExpired(false);
      setDetailHit(null);
      setBlockedNotice("");
      onNotify(
        `开始查找 ${data.domains_total} 个域名（${data.accounts_total} 个账号）`,
      );
    } catch (err) {
      setError(errorText(err));
    } finally {
      startLockRef.current = false;
    }
  }

  async function handleCancel() {
    if (
      !scanId ||
      actionLockRef.current ||
      !currentTask?.can_cancel ||
      currentTask.status === "cancelling"
    ) {
      return;
    }
    actionLockRef.current = true;
    setError("");
    setBlockedNotice("");
    try {
      const data = await cancelMutation.mutateAsync(scanId);
      setScan(data);
      onNotify("已请求取消查找");
    } catch (err) {
      if (isExpiredError(err)) handleExpired();
      else setError(apiErrorText(err));
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleContinue() {
    if (!scanId || actionLockRef.current || !currentTask?.can_continue) return;
    actionLockRef.current = true;
    setError("");
    setBlockedNotice("");
    try {
      const data = await continueMutation.mutateAsync(scanId);
      setScan(data);
      queryClient.setQueryData(["find-batch-scan", scanId], data);
      onNotify(
        `继续查询剩余 ${data.unchecked} 项未检查账号`,
      );
    } catch (err) {
      if (isExpiredError(err)) handleExpired();
      else setError(apiErrorText(err));
    } finally {
      actionLockRef.current = false;
    }
  }

  function resetToSetup() {
    if (modalBusy || actionLockRef.current) return;
    const current = currentTask;
    if (current && !listText.trim()) {
      setListText(current.domains.map((item) => item.domain).join("\n"));
    }
    clearStoredFindBatchId();
    setScanId(null);
    setScan(null);
    setExpired(false);
    setError("");
    setDetailHit(null);
    setPreview(null);
    setPreviewText("");
    setFileName("");
    setBlockedNotice("");
    terminalFocusedRef.current = false;
    if (fileRef.current) fileRef.current.value = "";
  }

  function openDetail(hit: ApiFindHit) {
    setDetailHit(hit);
  }

  function openWorkspaceFromFind(account: string, zone: string) {
    // 终态结果在打开工作台后视为结束本次查找；活跃任务保留标识以便返回时恢复进度。
    if (currentTask && isFindBatchTerminalStatus(currentTask.status)) {
      clearStoredFindBatchId();
    }
    setDetailHit(null);
    onOpenWorkspace(account, zone);
  }

  function renderSetup() {
    return (
      <div className="list-removal-setup find-setup" data-find-setup>
        <div className="inline-warning remove-zones-warning" role="note">
          <Info size={16} aria-hidden="true" />
          <div>
            <strong>
              扫描全部 {accounts.length} 个已配置账号，按域名汇总命中账号
            </strong>
            <p>
              只读检查域名是否为某个账号下的 Cloudflare zone（不限制 zone
              状态），不读取 DNS 记录，也不修改目录缓存。命中可在弹窗查看 Zone
              信息与 DNS 记录，或打开工作台。
            </p>
          </div>
        </div>

        <section className="list-removal-input" aria-label="域名清单">
          <label className="field">
            <span className="field-label">域名清单（单域名或多域名）</span>
            <textarea
              rows={6}
              value={listText}
              onChange={(event) => handleListTextChange(event.target.value)}
              placeholder={
                "每行一个根域名或 URL，例如 example.com\nhttps://www.example.net/path"
              }
              aria-describedby="find-list-hint"
              spellCheck={false}
              autoComplete="off"
              data-dialog-initial
              data-find-input
              disabled={setupBusy}
            />
            <span className="field-hint" id="find-list-hint">
              每行一个根域名、URL 或通配符；支持 `#`
              注释，自动去重并提示无效行。最多 200 个有效域名，不自动把子域名截成根域名；清单内容上限
              2MB。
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
                disabled={setupBusy}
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
              onClick={() => void parseText(listText)}
              disabled={setupBusy || !listText.trim()}
              aria-busy={parsing || undefined}
              data-find-parse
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
                previewCurrent.domains_total > 0 &&
                previewCurrent.invalid_total === 0
                  ? "is-done"
                  : "is-warning"
              }`}
              role="status"
              data-find-preview
            >
              {previewCurrent.domains_total > 0 &&
              previewCurrent.invalid_total === 0 ? (
                <CheckCircle2 size={16} aria-hidden="true" />
              ) : (
                <AlertTriangle size={16} aria-hidden="true" />
              )}
              <div>
                <strong>
                  清单解析完成：有效 {previewCurrent.domains_total} 个域名
                </strong>
                <p>
                  忽略重复 {previewCurrent.duplicate_total} 条，无效{" "}
                  {previewCurrent.invalid_total} 条
                  {previewCurrent.domains_total === 0
                    ? "；请修正清单后再查找。"
                    : previewCurrent.invalid_total > 0
                      ? "；无效行不会参与查找。"
                      : "；可以开始跨区域账号查找。"}
                </p>
              </div>
            </div>
          )}
          {previewCurrent && previewCurrent.invalid_items.length > 0 && (
            <details
              className="moved-removal-events moved-removal-errors find-details"
              data-find-invalid
            >
              <summary>
                查看无效行（
                {previewCurrent.invalid_items.length <
                previewCurrent.invalid_total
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
          {previewCurrent && previewCurrent.preview_domains.length > 0 && (
            <details className="find-details" data-find-preview-domains>
              <summary>
                查看有效域名（
                {previewCurrent.preview_domains.length <
                previewCurrent.domains_total
                  ? `前 ${previewCurrent.preview_domains.length} 个 / 共 ${previewCurrent.domains_total} 个`
                  : `共 ${previewCurrent.domains_total} 个`}
                ）
              </summary>
              <div className="chip-row">
                {previewCurrent.preview_domains.map((domain, index) => (
                  <span className="step-chip" key={`${domain}-${index}`}>
                    {domain}
                  </span>
                ))}
              </div>
            </details>
          )}
        </section>

        <div className="find-options">
          <label className="checkbox-line">
            <input
              type="checkbox"
              checked={stopOnFirst}
              onChange={(event) => setStopOnFirst(event.target.checked)}
              disabled={setupBusy}
              data-find-stop-first
            />
            找到第一个就停止（推荐）
          </label>
          <span className="form-hint">
            {stopOnFirst
              ? "每个域名命中一个账号后停止；剩余账号显示为未检查，可稍后继续查询。"
              : "扫描每个域名的全部账号；结果更完整，耗时更长。"}
          </span>
        </div>

        <p className="form-hint find-runtime-hint">
          扫描全部已配置账号；运行参数：速度档位 {runtime.speed}、最大重试{" "}
          {runtime.maxRetries} 次。批量查找按账号复用客户端与限速器。
        </p>
        {accounts.length === 0 && (
          <div className="inline-warning" role="alert" data-find-no-accounts>
            <AlertTriangle size={14} aria-hidden="true" />
            <span>当前没有可用账号，请先检查账号配置后再查找。</span>
          </div>
        )}
      </div>
    );
  }

  function renderTaskView(current: ApiFindBatchSnapshot) {
    const activeNow = active && isFindBatchActiveStatus(current.status);
    const hitDomains = current.domains.filter((item) => item.hits > 0).length;
    const statusLabel = expired
      ? "上次任务已失效"
      : batchStatusLabel(current.status);
    const summaryTone = expired
      ? "is-cancelled"
      : `is-${current.status}`;
    return (
      <>
        <div
          className="zone-refresh-summary find-summary"
          ref={summaryRef}
          tabIndex={-1}
          data-find-summary
          data-find-status={expired ? "expired" : current.status}
          data-find-scan-id={current.scan_id}
        >
          <div className="zone-directory-sync-title-row">
            <span
              className={`zone-directory-sync-title zone-refresh-title find-summary-title ${summaryTone}`}
            >
              {activeNow ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : current.status === "done" ? (
                <CheckCircle2 size={14} aria-hidden="true" />
              ) : current.status === "failed" ? (
                <XCircle size={14} aria-hidden="true" />
              ) : current.status === "partial" ||
                current.status === "cancelled" ? (
                <AlertTriangle size={14} aria-hidden="true" />
              ) : (
                <Info size={14} aria-hidden="true" />
              )}
              {statusLabel}
            </span>
            <span className="zone-directory-sync-id">{current.scan_id}</span>
            <span className="zone-directory-sync-tag">
              {current.stop_on_first ? "命中即停" : "扫描全部账号"}
            </span>
          </div>

          <div className="zone-directory-sync-progress-row">
            <div
              className={`progress-track remove-zones-progress zone-directory-sync-progress ${
                outcome?.barTone ?? ""
              }`}
              role="progressbar"
              aria-label="按域名查找进度"
              aria-valuemin={0}
              aria-valuemax={Math.max(1, current.domains_total)}
              aria-valuenow={current.domains_completed}
              aria-valuetext={`已完成 ${current.domains_completed}/${current.domains_total} 个域名`}
            >
              <span style={{ width: `${progressPercent}%` }} />
            </div>
            <span className="zone-directory-sync-count">
              已完成 {current.domains_completed}/{current.domains_total} 个域名
            </span>
          </div>

          <div className="remove-zones-live zone-refresh-live">
            <div className="remove-zones-live-head">
              <span className="remove-zones-live-title">
                {activeNow ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <Info size={14} aria-hidden="true" />
                )}
                {activeNow
                  ? current.status === "cancelling"
                    ? "正在取消查找"
                    : "正在跨账号查找"
                  : "查找概览"}
              </span>
              <span className="remove-zones-concurrency-badge">
                并发 {concurrency}
              </span>
            </div>
            <div
              className="remove-zones-slots"
              aria-label={`查找并发槽位 ${activeSlots}/${concurrency}`}
              data-find-slots
              data-find-slots-active={activeSlots}
            >
              {Array.from({ length: concurrency }).map((_, index) => {
                const slot = current.in_flight[index];
                return (
                  <span
                    key={index}
                    className={`remove-zones-slot${
                      index < activeSlots ? " is-active" : ""
                    }`}
                    data-find-slot={index < activeSlots ? "active" : "idle"}
                    title={
                      slot
                        ? `${slot.domain} / ${slot.account}`
                        : "空闲槽位"
                    }
                    aria-label={
                      slot
                        ? `${slot.domain} / ${slot.account}`
                        : "空闲槽位"
                    }
                  />
                );
              })}
              <span className="remove-zones-live-count">
                {activeNow ? "进行中" : "活跃"} {activeSlots}/{concurrency}
              </span>
            </div>
            <div className="remove-zones-live-stats" data-find-stats>
              <span>
                已检查{" "}
                <strong>
                  {current.checked}/{current.total}
                </strong>{" "}
                项
              </span>
              <span>
                命中 <strong>{current.hits}</strong> 个账号
              </span>
              <span>
                未找到 <strong>{current.misses}</strong> 个账号
              </span>
              <span>
                失败{" "}
                <strong className={current.failed > 0 ? "is-danger" : undefined}>
                  {current.failed}
                </strong>{" "}
                个账号
              </span>
              {current.unchecked > 0 && (
                <span>
                  未检查 <strong>{current.unchecked}</strong> 项
                </span>
              )}
              <span>
                用时 <strong>{formatElapsed(current.elapsed_ms)}</strong>
              </span>
            </div>
            {current.in_flight.length > 0 && (
              <p
                className="moved-removal-current zone-refresh-active"
                data-find-active
              >
                正在检查：
                {current.in_flight
                  .slice(0, concurrency)
                  .map((slot) => `${slot.domain} / ${slot.account}`)
                  .join("、")}
              </p>
            )}
          </div>

          {(current.duplicate_total > 0 || current.invalid_total > 0) && (
            <p className="form-hint find-summary-note">
              清单解析：忽略重复 {current.duplicate_total} 条、无效{" "}
              {current.invalid_total} 条。
            </p>
          )}

          {outcome && (
            <div
              className={`remove-zones-result ${outcome.tone}`}
              role="status"
              data-find-outcome={current.status}
            >
              {outcome.icon}
              <div>
                <strong>{outcome.title}</strong>
                <p>{outcome.description}</p>
              </div>
            </div>
          )}
        </div>

        <section
          className="moved-removal-section"
          aria-label="按域名查找汇总"
        >
          <div className="moved-removal-section-head">
            <strong>按域名汇总</strong>
            <span>
              命中 {hitDomains} 个域名 · 共 {current.domains_total} 个域名
            </span>
          </div>
          <FindDomainSummaryTable domains={current.domains} />
        </section>

        <section className="moved-removal-section" aria-label="命中明细">
          <div className="moved-removal-section-head">
            <strong>命中明细</strong>
            <span>
              {hitRows.length > 0
                ? `共 ${hitRows.length} 个账号命中，点击行查看详情`
                : activeNow
                  ? "发现命中后会实时列出"
                  : "暂无命中"}
            </span>
          </div>
          {hitRows.length > 0 ? (
            <FindHitTable
              rows={hitRows}
              onOpenDetail={openDetail}
              onOpenWorkspace={openWorkspaceFromFind}
            />
          ) : (
            <div className="moved-removal-live-empty" role="status">
              {activeNow ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <Info size={14} aria-hidden="true" />
              )}
              <span>
                {activeNow
                  ? "正在查询账号域名，发现命中的域名后会实时列在这里…"
                  : current.status === "failed"
                    ? "全部账号均未能读取，无法确认命中结果。"
                    : "本次查找未命中任何账号。"}
              </span>
            </div>
          )}
        </section>

        <FindErrorDetails domains={current.domains} />
        <FindUncheckedDetails domains={current.domains} />
        <ProgressLog
          title="查找进度日志"
          kind="scan"
          events={current.events}
          live={activeNow}
        />
      </>
    );
  }

  function renderBody() {
    if (currentTask) {
      return renderTaskView(currentTask);
    }
    if (loadingRestored) {
      return (
        <div className="moved-removal-loading" role="status" aria-live="polite">
          <Loader2 size={16} className="spin" aria-hidden="true" />
          正在恢复查找任务 {scanId} 的状态…
        </div>
      );
    }
    if (taskLoadError) {
      return (
        <div
          className="inline-warning remove-zones-warning"
          role="alert"
          data-find-load-error
        >
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>查找任务状态读取失败</strong>
            <p>{taskLoadError}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => void scanQuery.refetch()}
              disabled={scanQuery.isFetching}
            >
              {scanQuery.isFetching ? (
                <Loader2 size={13} className="spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={13} aria-hidden="true" />
              )}
              {scanQuery.isFetching ? "重试中…" : "重试"}
            </button>
          </div>
        </div>
      );
    }
    return renderSetup();
  }

  function renderFooter() {
    if (expired && currentTask) {
      return (
        <>
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
            disabled={actionPending}
          >
            关闭
          </button>
          <button
            ref={footerPrimaryRef}
            type="button"
            className="button primary"
            onClick={resetToSetup}
            data-find-reset
          >
            <RotateCcw size={15} aria-hidden="true" />
            重新查找
          </button>
        </>
      );
    }
    if (currentTask && active) {
      const cancelling = currentTask.status === "cancelling";
      return (
        <>
          <span
            className="remove-zones-running-hint find-footer-hint"
            role={blockedNotice ? "status" : undefined}
            data-find-close-hint
          >
            {blockedNotice ||
              (cancelling
                ? "正在取消，等待进行中的查询返回…"
                : "查找进行中，完成后可关闭弹窗；需要提前结束请点击“取消查找”。")}
          </span>
          <span className="modal-action-spacer" />
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
            disabled
            title="查找进行中，暂不能关闭弹窗"
          >
            <X size={14} aria-hidden="true" />
            关闭
          </button>
          <button
            type="button"
            className="button ghost danger-text"
            onClick={() => void handleCancel()}
            disabled={
              actionPending || !currentTask.can_cancel || cancelling
            }
            aria-busy={cancelMutation.isPending || undefined}
            data-find-cancel
          >
            {cancelMutation.isPending || cancelling ? (
              <Loader2 size={14} className="spin" aria-hidden="true" />
            ) : (
              <XCircle size={14} aria-hidden="true" />
            )}
            {cancelling ? "取消中…" : "取消查找"}
          </button>
        </>
      );
    }
    if (currentTask && terminal) {
      const canContinue = currentTask.can_continue;
      return (
        <>
          <span className="find-footer-hint" data-find-close-hint>
            {blockedNotice}
          </span>
          <span className="modal-action-spacer" />
          <button
            type="button"
            className="button ghost"
            onClick={resetToSetup}
            disabled={actionPending}
            data-find-reset
          >
            <RotateCcw size={14} aria-hidden="true" />
            重新查找
          </button>
          {canContinue && (
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={actionPending}
            >
              <X size={14} aria-hidden="true" />
              关闭
            </button>
          )}
          <button
            ref={footerPrimaryRef}
            type="button"
            className="button primary"
            onClick={() =>
              canContinue ? void handleContinue() : requestClose()
            }
            disabled={actionPending}
            aria-busy={continueMutation.isPending || undefined}
            data-find-primary-action={
              canContinue ? "continue" : "close"
            }
          >
            {continueMutation.isPending ? (
              <Loader2 size={14} className="spin" aria-hidden="true" />
            ) : canContinue ? (
              <RotateCcw size={14} aria-hidden="true" />
            ) : (
              <X size={14} aria-hidden="true" />
            )}
            {continueMutation.isPending
              ? "提交中…"
              : canContinue
                ? `继续查询剩余（${currentTask.unchecked} 项）`
                : "关闭"}
          </button>
        </>
      );
    }
    if (loadingRestored) {
      return (
        <>
          <span
            className="remove-zones-running-hint find-footer-hint"
            role="status"
          >
            正在恢复任务状态，暂不能关闭弹窗。
          </span>
          <span className="modal-action-spacer" />
          <button type="button" className="button ghost" disabled>
            <X size={14} aria-hidden="true" />
            关闭
          </button>
        </>
      );
    }
    if (taskLoadError) {
      return (
        <>
          <button
            type="button"
            className="button ghost"
            onClick={requestClose}
          >
            关闭
          </button>
          <button
            type="button"
            className="button primary"
            onClick={() => void scanQuery.refetch()}
            disabled={scanQuery.isFetching}
          >
            <RefreshCw size={14} aria-hidden="true" />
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
          onClick={requestClose}
          disabled={setupBusy}
        >
          {expired ? "关闭" : "取消"}
        </button>
        <button
          type="button"
          className="button primary"
          onClick={() => void launch()}
          disabled={!canStart}
          aria-busy={starting || undefined}
          data-find-start
        >
          {setupBusy ? (
            <Loader2 size={15} className="spin" aria-hidden="true" />
          ) : (
            <Search size={15} aria-hidden="true" />
          )}
          {parsing
            ? "解析中…"
            : startMutation.isPending
              ? "提交中…"
              : starting
                ? "处理中…"
                : previewCurrent
                  ? `开始查找 ${previewCurrent.domains_total} 个域名`
                  : "开始查找"}
        </button>
      </>
    );
  }

  return (
    <>
      <div
        className="modal-backdrop remove-zones-backdrop"
        role="presentation"
        onClick={requestClose}
      >
        <div
          className="modal remove-zones-modal find-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="find-dialog-title"
          ref={dialogRef}
          onClick={(event) => event.stopPropagation()}
          data-find-dialog
          data-find-scan-id={scanId ?? ""}
          aria-busy={modalBusy || undefined}
        >
          <header className="modal-head">
            <div className="modal-head-copy">
              <h2 id="find-dialog-title">跨账号查找</h2>
              <p className="modal-subtitle">
                输入一个或多个域名清单，扫描全部已配置账号并汇总命中；命中后查看 Zone
                信息与 DNS 记录
              </p>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={requestClose}
              disabled={active || loadingRestored || actionPending}
              aria-label={
                active || loadingRestored || actionPending
                  ? "查找进行中，暂不能关闭弹窗"
                  : "关闭跨账号查找弹窗"
              }
              title={
                active || loadingRestored || actionPending
                  ? "查找进行中，暂不能关闭弹窗"
                  : "关闭"
              }
            >
              <X size={18} aria-hidden="true" />
            </button>
          </header>

          <div className="modal-body remove-zones-body find-body">
            {expired && (
              <div
                className="inline-warning remove-zones-warning"
                role="alert"
                data-find-expired
              >
                <AlertTriangle size={16} aria-hidden="true" />
                <div>
                  <strong>上次查找记录已失效（WebUI 服务可能已重启）</strong>
                  <p>
                    {currentTask
                      ? "下方保留最后一次可见进度；请重新输入域名清单查找，不会自动重复提交。"
                      : "请重新输入域名清单查找。"}
                  </p>
                </div>
              </div>
            )}
            {error && (
              <div className="inline-warning" role="alert" data-find-error>
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
            {taskLoadError && currentTask && scanId && (
              <div
                className="inline-warning"
                role="alert"
                data-find-load-error
              >
                <AlertTriangle size={16} aria-hidden="true" />
                <div>
                  <strong>查找进度读取失败</strong>
                  <p>{taskLoadError}</p>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void scanQuery.refetch()}
                    disabled={scanQuery.isFetching}
                  >
                    <RefreshCw size={13} aria-hidden="true" />
                    重试
                  </button>
                </div>
              </div>
            )}
            {renderBody()}
          </div>

          <footer className="modal-actions remove-zones-actions find-actions">
            {renderFooter()}
          </footer>
        </div>
      </div>

      {detailHit && (
        <FindDetailDialog
          hit={detailHit}
          onClose={() => setDetailHit(null)}
          onOpenWorkspace={(account, zone) => {
            openWorkspaceFromFind(account, zone);
          }}
        />
      )}
    </>
  );
}
