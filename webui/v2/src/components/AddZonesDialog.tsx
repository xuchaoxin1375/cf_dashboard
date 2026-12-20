import {
  AlertTriangle,
  Copy,
  Download,
  Gauge,
  Globe2,
  Loader2,
  Play,
  RotateCcw,
  X,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { Account } from "../types";
import type { ApiZoneBatchSnapshot } from "../api/types";
import { ApiError } from "../api/client";
import {
  useCancelZoneBatchTask,
  useContinueZoneBatchTask,
  useMeta,
  useRetryZoneBatchTask,
  useStartZoneBatchTask,
  useZoneBatchTask,
} from "../api/hooks";
import { copyText } from "../shared/clipboard";
import { downloadCsv } from "../shared/csv";
import { useDialogFocus } from "../shared/useDialogFocus";
import {
  clearStoredZoneBatchId,
  isZoneBatchActiveStatus,
  isZoneBatchTerminalStatus,
  loadZoneBatchParams,
  parseZoneBatchParams,
  readStoredZoneBatchId,
  saveZoneBatchParams,
  storeZoneBatchId,
} from "../shared/zoneBatch";
import type { ZoneBatchParamText } from "../shared/zoneBatch";
import ZoneBatchTaskView from "./ZoneBatchTaskView";

const MAX_DOMAINS = 50;
const FILE_LIMIT = 512 * 1024;
const DEFAULT_PARAMS: ZoneBatchParamText = {
  workers: "2",
  interval: "0.5",
  maxRetries: "5",
};
const PRESET_LABELS: Record<string, string> = {
  eco: "保守",
  balanced: "均衡",
  fast: "快速",
  turbo: "极限",
  custom: "自定义",
};

function parseDomains(text: string): string[] {
  const out: string[] = [];
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.replace(/^\uFEFF/, "").trim();
    if (!line || line.startsWith("#")) continue;
    const first =
      line.split(/[\s,;\t]+/)[0]?.replace(/^["']|["']$/g, "") ?? "";
    if (!first || /^(domain|域名)$/i.test(first)) continue;
    out.push(first);
  }
  return out;
}

function timestamp(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(
    now.getHours(),
  )}${pad(now.getMinutes())}`;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function detectPreset(
  workersText: string,
  intervalText: string,
  presets: Record<string, Record<string, number>>,
): string {
  const workers = Number(workersText);
  const interval = Number(intervalText);
  if (!Number.isFinite(workers) || !Number.isFinite(interval)) return "custom";
  for (const [name, preset] of Object.entries(presets)) {
    const presetWorkers = Number(preset.workers);
    const presetInterval = Number(preset.request_interval);
    if (
      Math.abs(presetWorkers - workers) < 1e-9 &&
      Math.abs(presetInterval - interval) < 1e-9
    ) {
      return name;
    }
  }
  return "custom";
}

export default function AddZonesDialog({
  accounts,
  account,
  onAccount,
  onClose,
  onNotify,
}: {
  accounts: Account[];
  account: string;
  onAccount: (name: string) => void;
  onClose: () => void;
  onNotify: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const metaQuery = useMeta();
  const presets = useMemo(
    () => metaQuery.data?.speed_presets ?? {},
    [metaQuery.data],
  );

  const [targetAccount, setTargetAccount] = useState(account);
  const [domainsText, setDomainsText] = useState("");
  const [skipExisting, setSkipExisting] = useState(true);
  const [paramsText, setParamsText] = useState<ZoneBatchParamText>(DEFAULT_PARAMS);
  const [preset, setPreset] = useState("eco");
  const [error, setError] = useState("");
  const [batchId, setBatchId] = useState<string | null>(() =>
    readStoredZoneBatchId(),
  );
  const [task, setTask] = useState<ApiZoneBatchSnapshot | null>(null);
  const [expired, setExpired] = useState(false);
  const [itemFilter, setItemFilter] = useState<"all" | "attention">("all");
  const [now, setNow] = useState(() => Date.now());

  const fileRef = useRef<HTMLInputElement>(null);
  const completeRef = useRef<HTMLButtonElement>(null);
  const busyRef = useRef(false);
  const submitLockRef = useRef(false);
  const actionLockRef = useRef(false);
  const paramsInitializedRef = useRef(false);
  const paramsTouchedRef = useRef(false);
  const terminalHandledRef = useRef<string | null>(null);
  const resultFocusedRef = useRef<string | null>(null);

  const batchQuery = useZoneBatchTask(batchId);
  const startTask = useStartZoneBatchTask();
  const cancelTask = useCancelZoneBatchTask();
  const continueTask = useContinueZoneBatchTask();
  const retryTask = useRetryZoneBatchTask();

  const currentTask = batchQuery.data ?? task;
  const taskActive = Boolean(
    currentTask &&
      isZoneBatchActiveStatus(currentTask.status) &&
      !expired,
  );
  const terminalView = Boolean(
    currentTask && isZoneBatchTerminalStatus(currentTask.status),
  );
  const actionPending =
    cancelTask.isPending || continueTask.isPending || retryTask.isPending;
  const modalBusy = taskActive || startTask.isPending || actionPending;

  const parsed = useMemo(() => parseDomains(domainsText), [domainsText]);
  const uniqueDomains = useMemo(
    () => [...new Set(parsed.map((item) => item.toLowerCase()))],
    [parsed],
  );
  const tooMany = uniqueDomains.length > MAX_DOMAINS;
  const composeBusy = startTask.isPending;
  const canSubmit =
    Boolean(targetAccount) &&
    uniqueDomains.length > 0 &&
    !tooMany &&
    !composeBusy &&
    !modalBusy;

  // 用最近一次快照兜底：batchId 置空后（404 失效）仍可在界面上查看最后进度。
  useEffect(() => {
    if (batchQuery.data) setTask(batchQuery.data);
  }, [batchQuery.data]);

  useEffect(() => {
    if (!batchId) return;
    if (batchQuery.error instanceof ApiError && batchQuery.error.status === 404) {
      clearStoredZoneBatchId();
      setExpired(true);
      setBatchId(null);
    }
  }, [batchId, batchQuery.error]);

  useEffect(() => {
    busyRef.current = modalBusy;
  }, [modalBusy]);

  useEffect(() => {
    if (!taskActive) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, [taskActive]);

  // 初始化执行参数：优先沿用上次成功提交的值，否则读取后端 eco 档位与默认重试次数。
  useEffect(() => {
    if (paramsInitializedRef.current) return;
    if (paramsTouchedRef.current) {
      paramsInitializedRef.current = true;
      return;
    }
    const saved = loadZoneBatchParams();
    if (saved) {
      setParamsText({
        workers: String(saved.workers),
        interval: String(saved.interval),
        maxRetries: String(saved.maxRetries),
      });
      if (Object.keys(presets).length > 0) {
        setPreset(
          detectPreset(String(saved.workers), String(saved.interval), presets),
        );
        paramsInitializedRef.current = true;
      }
      return;
    }
    if (metaQuery.isError) {
      paramsInitializedRef.current = true;
      return;
    }
    if (!metaQuery.data) return;
    const eco = presets.eco;
    const defaultRetries = Number(metaQuery.data.defaults?.max_retries);
    setParamsText((current) => ({
      workers:
        typeof eco?.workers === "number"
          ? String(eco.workers)
          : current.workers,
      interval:
        typeof eco?.request_interval === "number"
          ? String(eco.request_interval)
          : current.interval,
      maxRetries: Number.isFinite(defaultRetries)
        ? String(defaultRetries)
        : current.maxRetries,
    }));
    setPreset(eco ? "eco" : "custom");
    paramsInitializedRef.current = true;
  }, [metaQuery.data, metaQuery.isError, presets]);

  // 终态：刷新域名数据、按需切换目标账号，并给出一次汇总提示。
  useEffect(() => {
    if (!currentTask || expired) return;
    if (!isZoneBatchTerminalStatus(currentTask.status)) return;
    const key = `${currentTask.batch_id}:${currentTask.run_seq}:${currentTask.status}`;
    if (terminalHandledRef.current === key) return;
    terminalHandledRef.current = key;
    void queryClient.invalidateQueries({
      queryKey: ["zones", currentTask.account],
    });
    void queryClient.invalidateQueries({ queryKey: ["accounts"] });
    if (currentTask.account !== account) onAccount(currentTask.account);
    if (currentTask.status === "done") {
      onNotify(
        `建域完成：创建 ${currentTask.created}，跳过 ${currentTask.skipped}，失败 0`,
      );
    } else if (currentTask.status === "partial") {
      onNotify(
        `建域部分完成：创建 ${currentTask.created}，跳过 ${currentTask.skipped}，失败 ${currentTask.failed}`,
      );
    } else if (currentTask.status === "failed") {
      onNotify(
        currentTask.error
          ? `建域失败：${currentTask.error}`
          : `建域失败：${currentTask.failed} 项未创建成功`,
      );
    } else {
      onNotify(
        `任务已取消：创建 ${currentTask.created}，已取消 ${currentTask.cancelled}`,
      );
    }
  }, [currentTask, expired, account, onAccount, onNotify, queryClient]);

  // 终态把焦点移到“完成/关闭”，避免焦点留在已消失的取消按钮上。
  useEffect(() => {
    if (!currentTask || expired) return;
    if (!isZoneBatchTerminalStatus(currentTask.status)) {
      resultFocusedRef.current = null;
      return;
    }
    const key = `${currentTask.batch_id}:${currentTask.run_seq}:${currentTask.status}`;
    if (resultFocusedRef.current === key) return;
    resultFocusedRef.current = key;
    const timer = window.setTimeout(() => completeRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [currentTask, expired]);

  function closeIfIdle() {
    if (
      busyRef.current ||
      modalBusy ||
      submitLockRef.current ||
      actionLockRef.current
    ) {
      return;
    }
    clearStoredZoneBatchId();
    onClose();
  }
  const dialogRef = useDialogFocus(closeIfIdle);

  function resetToCompose(message = "") {
    clearStoredZoneBatchId();
    setBatchId(null);
    setTask(null);
    setExpired(false);
    setError(message);
    setItemFilter("all");
    setNow(Date.now());
    terminalHandledRef.current = null;
    resultFocusedRef.current = null;
  }

  function handleTaskGone() {
    clearStoredZoneBatchId();
    setExpired(true);
    setBatchId(null);
    setError("");
  }

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > FILE_LIMIT) {
      setError("域名文件超过 512KB，请先裁剪");
      return;
    }
    try {
      const text = (await file.text()).replace(/^\uFEFF/, "");
      const count = parseDomains(text).length;
      if (!count) {
        setError("文件里没有识别到域名；请确认每行第一个字段是域名");
        return;
      }
      setDomainsText(text);
      setError("");
      onNotify(`已导入 ${file.name}：${count} 行`);
    } catch (err) {
      setError(
        "读取文件失败：" + (err instanceof Error ? err.message : String(err)),
      );
    }
  }

  function applyPreset(name: string) {
    paramsTouchedRef.current = true;
    setPreset(name);
    if (name === "custom") return;
    const picked = presets[name];
    if (!picked) return;
    setParamsText((current) => ({
      ...current,
      workers:
        typeof picked.workers === "number"
          ? String(picked.workers)
          : current.workers,
      interval:
        typeof picked.request_interval === "number"
          ? String(picked.request_interval)
          : current.interval,
    }));
  }

  function changeParam(key: keyof ZoneBatchParamText, value: string) {
    paramsTouchedRef.current = true;
    const next = { ...paramsText, [key]: value };
    setParamsText(next);
    if (key !== "maxRetries") {
      setPreset(detectPreset(next.workers, next.interval, presets));
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitLockRef.current || composeBusy) return;
    if (!targetAccount) {
      setError("请选择目标账号");
      return;
    }
    if (!uniqueDomains.length) {
      setError("至少填写一个域名");
      return;
    }
    if (tooMany) {
      setError(`单次最多添加 ${MAX_DOMAINS} 个域名，请分批提交`);
      return;
    }
    const parsedParams = parseZoneBatchParams(paramsText);
    if (!parsedParams.ok) {
      setError(parsedParams.error);
      return;
    }
    setError("");
    submitLockRef.current = true;
    try {
      const data = await startTask.mutateAsync({
        account: targetAccount,
        domains: uniqueDomains,
        skip_existing: skipExisting,
        workers: parsedParams.values.workers,
        interval: parsedParams.values.interval,
        max_retries: parsedParams.values.maxRetries,
      });
      saveZoneBatchParams(parsedParams.values);
      setTask(data);
      setBatchId(data.batch_id);
      storeZoneBatchId(data.batch_id);
      setExpired(false);
      setItemFilter("all");
      setNow(Date.now());
      terminalHandledRef.current = null;
      resultFocusedRef.current = null;
      onNotify(
        `已开始创建 ${data.total} 个域名（并发 ${data.params.workers} · 间隔 ${data.params.interval} 秒）`,
      );
    } catch (err) {
      setError("创建任务失败：" + messageOf(err));
    } finally {
      submitLockRef.current = false;
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function handleCancel() {
    if (!batchId || actionLockRef.current || actionPending) return;
    actionLockRef.current = true;
    setError("");
    try {
      const data = await cancelTask.mutateAsync(batchId);
      setTask(data);
      onNotify("已请求取消，等待进行中的请求返回");
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError("取消失败：" + messageOf(err));
        void batchQuery.refetch();
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleContinue() {
    if (!batchId || !currentTask || actionLockRef.current || actionPending) {
      return;
    }
    actionLockRef.current = true;
    setError("");
    const count = currentTask.queued + currentTask.cancelled;
    try {
      const data = await continueTask.mutateAsync(batchId);
      setTask(data);
      setExpired(false);
      setItemFilter("all");
      setNow(Date.now());
      onNotify(`已继续处理剩余 ${count} 个域名`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError("继续失败：" + messageOf(err));
        void batchQuery.refetch();
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  async function handleRetry() {
    if (!batchId || !currentTask || actionLockRef.current || actionPending) {
      return;
    }
    actionLockRef.current = true;
    setError("");
    const count = currentTask.retryable_failed;
    try {
      const data = await retryTask.mutateAsync(batchId);
      setTask(data);
      setExpired(false);
      setItemFilter("all");
      setNow(Date.now());
      onNotify(`已提交重试：${count} 个可重试失败项`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        handleTaskGone();
      } else {
        setError("重试失败：" + messageOf(err));
        void batchQuery.refetch();
      }
    } finally {
      actionLockRef.current = false;
    }
  }

  function finishAndClose() {
    if (
      busyRef.current ||
      modalBusy ||
      submitLockRef.current ||
      actionLockRef.current
    ) {
      return;
    }
    clearStoredZoneBatchId();
    onClose();
  }

  async function copyAllNameservers() {
    if (!currentTask) return;
    const nameservers = [
      ...new Set(currentTask.items.flatMap((row) => row.nameservers)),
    ];
    if (!nameservers.length) {
      onNotify("没有可复制的 nameserver");
      return;
    }
    const ok = await copyText(nameservers.join("\n"));
    onNotify(
      ok
        ? `已复制 ${nameservers.length} 个 nameserver`
        : "复制失败，请手动选择",
    );
  }

  function exportResult() {
    if (!currentTask) return;
    downloadCsv(
      `zones_add_${currentTask.account}_${timestamp()}.csv`,
      [
        "domain",
        "status",
        "zone_id",
        "zone_status",
        "nameserver1",
        "nameserver2",
        "message",
        "error_kind",
        "retryable",
        "attempts",
        "elapsed_ms",
      ],
      currentTask.items.map((row) => [
        row.domain,
        row.status,
        row.zone_id,
        row.zone_status,
        row.nameservers[0] ?? "",
        row.nameservers[1] ?? "",
        row.message,
        row.error_kind,
        row.retryable ? "true" : "false",
        row.attempts,
        row.elapsed_ms,
      ]),
    );
    onNotify("已导出建域结果 CSV");
  }

  const headerTitle =
    currentTask && !expired
      ? taskActive
        ? currentTask.status === "cancelling"
          ? "正在取消批量建域"
          : "正在批量添加域名"
        : "添加域名结果"
      : expired && currentTask
        ? "批量建域结果（已失效）"
        : "添加域名";
  const headerSubtitle = currentTask
    ? `目标账号 ${currentTask.account} · 共 ${currentTask.total} 个域名`
    : "只创建 zone，不写 DNS 记录，也不修改注册商 NS";
  const hasNameservers = Boolean(
    currentTask?.items.some((row) => row.nameservers.length > 0),
  );
  const presetNames = Object.keys(presets);
  const presetOptions = presetNames.length ? presetNames : ["eco"];
  const recoveryPending = Boolean(
    currentTask && (currentTask.can_retry || currentTask.can_continue),
  );

  return (
    <div className="modal-backdrop" role="presentation" onClick={closeIfIdle}>
      <div
        className="modal zone-add-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-zones-title"
        aria-busy={modalBusy || undefined}
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="add-zones-title">{headerTitle}</h2>
            <p className="modal-subtitle">{headerSubtitle}</p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={closeIfIdle}
            disabled={modalBusy}
            aria-label="关闭"
            title={
              modalBusy
                ? "任务进行中，请先取消或等待完成"
                : undefined
            }
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        {currentTask ? (
          <>
            <ZoneBatchTaskView
              task={currentTask}
              now={now}
              expired={expired}
              errorText={error}
              filter={itemFilter}
              onFilterChange={setItemFilter}
            />
            <footer className="modal-actions zone-batch-footer">
              {taskActive ? (
                <>
                  <span className="zone-batch-footer-hint">
                    取消后已创建的域名会保留；任务可继续未处理项。
                  </span>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void handleCancel()}
                    disabled={
                      actionPending || currentTask.status === "cancelling"
                    }
                  >
                    {actionPending || currentTask.status === "cancelling" ? (
                      <Loader2 size={15} className="spin" aria-hidden="true" />
                    ) : (
                      <XCircle size={15} aria-hidden="true" />
                    )}
                    {actionPending || currentTask.status === "cancelling"
                      ? "正在取消…"
                      : "取消任务"}
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void copyAllNameservers()}
                    disabled={!hasNameservers}
                  >
                    <Copy size={15} aria-hidden="true" /> 复制全部 NS
                  </button>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={exportResult}
                    disabled={!currentTask.items.length}
                  >
                    <Download size={15} aria-hidden="true" /> 导出 CSV
                  </button>
                  <span className="modal-action-spacer" />
                  {expired ? (
                    <>
                      <button
                        type="button"
                        className="button ghost"
                        onClick={() => resetToCompose()}
                        disabled={actionPending}
                      >
                        <RotateCcw size={15} aria-hidden="true" /> 重新填写
                      </button>
                      <button
                        type="button"
                        className="button primary"
                        onClick={finishAndClose}
                        ref={completeRef}
                      >
                        关闭
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        className={`button ${
                          recoveryPending ? "ghost" : "primary"
                        }`}
                        onClick={finishAndClose}
                        ref={completeRef}
                      >
                        完成
                      </button>
                      {currentTask.can_retry && (
                        <button
                          type="button"
                          className={`button ${
                            currentTask.can_continue ? "" : "primary"
                          }`}
                          onClick={() => void handleRetry()}
                          disabled={actionPending}
                        >
                          {retryTask.isPending ? (
                            <Loader2
                              size={15}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <RotateCcw size={15} aria-hidden="true" />
                          )}
                          {retryTask.isPending
                            ? "正在提交…"
                            : `重试失败项（${currentTask.retryable_failed}）`}
                        </button>
                      )}
                      {currentTask.can_continue && (
                        <button
                          type="button"
                          className="button primary"
                          onClick={() => void handleContinue()}
                          disabled={actionPending}
                        >
                          {continueTask.isPending ? (
                            <Loader2
                              size={15}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <Play size={15} aria-hidden="true" />
                          )}
                          {continueTask.isPending
                            ? "正在提交…"
                            : `继续剩余（${
                                currentTask.queued + currentTask.cancelled
                              }）`}
                        </button>
                      )}
                    </>
                  )}
                </>
              )}
            </footer>
          </>
        ) : batchId && !expired ? (
          <>
            <div className="modal-body zone-batch-resume" role="status">
              {batchQuery.isError ? (
                <span className="zone-batch-resume-icon" aria-hidden="true">
                  <AlertTriangle size={18} />
                </span>
              ) : (
                <span className="zone-batch-resume-icon" aria-hidden="true">
                  <Loader2 size={18} className="spin" />
                </span>
              )}
              <div className="zone-batch-resume-copy">
                <p className="zone-batch-resume-title">
                  {batchQuery.isError
                    ? "读取任务进度失败"
                    : "正在恢复批量建域任务…"}
                </p>
                <p className="form-hint">
                  {batchQuery.isError
                    ? `无法读取任务 ${batchId}：${messageOf(batchQuery.error)}`
                    : `正在读取任务 ${batchId} 的最新快照。`}
                </p>
              </div>
              {batchQuery.isError && (
                <div className="error-inline zone-batch-resume-actions" role="alert">
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void batchQuery.refetch()}
                    disabled={batchQuery.isFetching}
                  >
                    {batchQuery.isFetching ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : (
                      <RotateCcw size={14} aria-hidden="true" />
                    )}
                    {batchQuery.isFetching ? "重试中…" : "重试"}
                  </button>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => resetToCompose()}
                  >
                    <XCircle size={14} aria-hidden="true" /> 放弃并重新填写
                  </button>
                </div>
              )}
            </div>
            <footer className="modal-actions">
              <span className="modal-action-spacer" />
              <button
                type="button"
                className="button ghost"
                onClick={() => resetToCompose()}
              >
                <RotateCcw size={15} aria-hidden="true" /> 重新填写
              </button>
            </footer>
          </>
        ) : (
          <form className="modal-form" onSubmit={submit} noValidate>
            <div className="modal-body">
              {expired && (
                <div className="inline-warning" role="status">
                  <AlertTriangle size={14} aria-hidden="true" />
                  <span>
                    上次批量建域任务已失效（WebUI 服务可能已重启）。请重新填写并提交。
                  </span>
                </div>
              )}

              <div className="form-grid">
                <label className="field">
                  <span className="field-label">目标账号</span>
                  <select
                    value={targetAccount}
                    onChange={(event) => setTargetAccount(event.target.value)}
                    disabled={composeBusy}
                    aria-label="目标账号"
                  >
                    <option value="">选择账号</option>
                    {accounts.map((item) => (
                      <option key={item.name} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                  <span className="field-hint">
                    域名会创建在这个 Cloudflare 账号下。
                  </span>
                </label>
                <label className="field">
                  <span className="field-label">从文件导入（可选）</span>
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".txt,.csv,.conf"
                    onChange={(event) => void chooseFile(event)}
                    disabled={composeBusy}
                    aria-label="导入域名文件"
                  />
                  <span className="field-hint">
                    每行第一列是域名；支持 txt / csv / conf，最大 512KB。
                  </span>
                </label>
              </div>

              <label className="field">
                <span className="field-label">域名（每行一个）</span>
                <textarea
                  rows={6}
                  value={domainsText}
                  onChange={(event) => setDomainsText(event.target.value)}
                  placeholder={"example.com\nexample.net"}
                  disabled={composeBusy}
                  data-dialog-initial
                  aria-describedby="add-zones-hint"
                  spellCheck={false}
                  autoComplete="off"
                />
                <span className="field-hint" id="add-zones-hint">
                  可直接粘贴 URL，自动取根域名并去掉 www.；单次最多{" "}
                  {MAX_DOMAINS} 个。
                </span>
              </label>

              <div className="zone-add-count">
                <span>
                  已识别 <strong>{parsed.length}</strong> 个，去重后{" "}
                  <strong>{uniqueDomains.length}</strong> 个
                </span>
                {tooMany && (
                  <span className="zone-add-over">
                    超过 {MAX_DOMAINS} 个，请分批提交
                  </span>
                )}
              </div>

              <fieldset className="zone-params-fieldset">
                <legend>
                  <Gauge size={14} aria-hidden="true" /> 执行参数
                </legend>
                <div className="zone-params-grid">
                  <label className="field">
                    <span className="field-label">档位</span>
                    <select
                      value={preset}
                      onChange={(event) => applyPreset(event.target.value)}
                      disabled={composeBusy}
                      aria-label="参数档位"
                    >
                      {presetOptions.map((name) => (
                        <option key={name} value={name}>
                          {PRESET_LABELS[name]
                            ? `${PRESET_LABELS[name]}（${name}）`
                            : name}
                        </option>
                      ))}
                      {preset === "custom" && (
                        <option value="custom">自定义</option>
                      )}
                    </select>
                  </label>
                  <label className="field">
                    <span className="field-label">并发数</span>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      step={1}
                      inputMode="numeric"
                      value={paramsText.workers}
                      onChange={(event) =>
                        changeParam("workers", event.target.value)
                      }
                      disabled={composeBusy}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">请求间隔（秒）</span>
                    <input
                      type="number"
                      min={0}
                      max={60}
                      step={0.1}
                      inputMode="decimal"
                      value={paramsText.interval}
                      onChange={(event) =>
                        changeParam("interval", event.target.value)
                      }
                      disabled={composeBusy}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">最大重试</span>
                    <input
                      type="number"
                      min={0}
                      max={10}
                      step={1}
                      inputMode="numeric"
                      value={paramsText.maxRetries}
                      onChange={(event) =>
                        changeParam("maxRetries", event.target.value)
                      }
                      disabled={composeBusy}
                    />
                  </label>
                </div>
                <p className="form-hint">
                  并发越高、间隔越短越容易触发 Cloudflare
                  限流；遇到 429 会按 Retry-After 或指数退避自动重试。默认保守档位：2
                  并发、0.5 秒间隔、5 次重试。执行中仍可随时取消。
                </p>
              </fieldset>

              <label className="checkbox-line">
                <input
                  type="checkbox"
                  checked={skipExisting}
                  onChange={(event) => setSkipExisting(event.target.checked)}
                  disabled={composeBusy}
                />
                已存在的域名跳过，不记为失败
              </label>

              <div className="inline-warning">
                <AlertTriangle size={14} aria-hidden="true" />
                <span>
                  只检查目标账号。若域名已在其他 Cloudflare
                  账号，创建会失败；域名成功后仍需到注册商修改 NS，zone 才会从
                  pending 变为 active。后台创建期间可查看实时进度并随时取消。
                </span>
              </div>

              {error && (
                <div className="error-inline" role="alert">
                  {error}
                </div>
              )}
            </div>
            <footer className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={closeIfIdle}
                disabled={modalBusy}
              >
                取消
              </button>
              <button
                type="submit"
                className="button primary"
                disabled={!canSubmit}
                aria-busy={composeBusy || undefined}
              >
                {composeBusy ? (
                  <>
                    <Loader2 size={15} className="spin" aria-hidden="true" />{" "}
                    正在提交…
                  </>
                ) : (
                  <>
                    <Globe2 size={15} aria-hidden="true" />{" "}
                    {uniqueDomains.length
                      ? `开始创建 ${uniqueDomains.length} 个域名`
                      : "开始创建"}
                  </>
                )}
              </button>
            </footer>
          </form>
        )}
      </div>
    </div>
  );
}
