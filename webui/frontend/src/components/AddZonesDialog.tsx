import { X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { Account, ApiZoneBatchSnapshot } from "../types";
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
import { timestamp } from "../shared/format";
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
import ComposeForm from "./add-zones/ComposeForm";
import ResumeSection from "./add-zones/ResumeSection";
import TaskFooter from "./add-zones/TaskFooter";
import {
  DEFAULT_PARAMS,
  FILE_LIMIT,
  MAX_DOMAINS,
  detectPreset,
  messageOf,
  parseDomains,
} from "./add-zones/helpers";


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
    void queryClient.invalidateQueries({ queryKey: ["zone-directory"] });
    void queryClient.invalidateQueries({ queryKey: ["zone-directory-sync"] });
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
            <TaskFooter
              taskActive={taskActive}
              actionPending={actionPending}
              currentTask={currentTask}
              handleCancel={handleCancel}
              copyAllNameservers={copyAllNameservers}
              hasNameservers={hasNameservers}
              exportResult={exportResult}
              expired={expired}
              resetToCompose={resetToCompose}
              finishAndClose={finishAndClose}
              completeRef={completeRef}
              recoveryPending={recoveryPending}
              handleRetry={handleRetry}
              handleContinue={handleContinue}
              retryPending={retryTask.isPending}
              continuePending={continueTask.isPending}
            />
          </>
        ) : batchId && !expired ? (
          <ResumeSection
            batchId={batchId}
            batchQuery={batchQuery}
            resetToCompose={resetToCompose}
          />
        ) : (
          <ComposeForm
            accounts={accounts}
            targetAccount={targetAccount}
            onTargetAccountChange={setTargetAccount}
            composeBusy={composeBusy}
            fileRef={fileRef}
            onChooseFile={chooseFile}
            domainsText={domainsText}
            onDomainsTextChange={setDomainsText}
            parsed={parsed}
            uniqueDomains={uniqueDomains}
            tooMany={tooMany}
            preset={preset}
            presetOptions={presetOptions}
            onApplyPreset={applyPreset}
            paramsText={paramsText}
            onChangeParam={changeParam}
            skipExisting={skipExisting}
            onSkipExistingChange={setSkipExisting}
            expired={expired}
            error={error}
            onCloseIfIdle={closeIfIdle}
            modalBusy={modalBusy}
            canSubmit={canSubmit}
            onSubmit={submit}
          />
        )}
      </div>
    </div>
  );
}
