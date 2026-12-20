import type {
  ApiZoneBatchPhase,
  ApiZoneBatchSnapshot,
  ApiZoneBatchTaskStatus,
} from "../api/types";

const STORAGE_KEY = "cfv2-zone-batch";
const PARAMS_KEY = "cfv2-zone-batch-params";

export type ZoneBatchParamText = {
  workers: string;
  interval: string;
  maxRetries: string;
};

export type ZoneBatchParamValues = {
  workers: number;
  interval: number;
  maxRetries: number;
};

export function isZoneBatchActiveStatus(status: string): boolean {
  return status === "pending" || status === "running" || status === "cancelling";
}

export function isZoneBatchTerminalStatus(status: string): boolean {
  return (
    status === "done" ||
    status === "partial" ||
    status === "failed" ||
    status === "cancelled"
  );
}

export function readStoredZoneBatchId(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function storeZoneBatchId(batchId: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, batchId);
  } catch {
    // 会话存储不可用时仍可在当前弹窗内查看进度。
  }
}

export function clearStoredZoneBatchId(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略隐私模式下的存储异常。
  }
}

export function loadZoneBatchParams(): ZoneBatchParamValues | null {
  try {
    const raw = localStorage.getItem(PARAMS_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ZoneBatchParamValues>;
    const workers = Number(parsed.workers);
    const interval = Number(parsed.interval);
    const maxRetries = Number(parsed.maxRetries);
    if (
      !Number.isInteger(workers) ||
      workers < 1 ||
      workers > 20 ||
      !Number.isFinite(interval) ||
      interval < 0 ||
      interval > 60 ||
      !Number.isInteger(maxRetries) ||
      maxRetries < 0 ||
      maxRetries > 10
    ) {
      return null;
    }
    return { workers, interval, maxRetries };
  } catch {
    return null;
  }
}

export function saveZoneBatchParams(values: ZoneBatchParamValues): void {
  try {
    localStorage.setItem(PARAMS_KEY, JSON.stringify(values));
  } catch {
    // 保存偏好失败不影响本次任务。
  }
}

export function parseZoneBatchParams(
  input: ZoneBatchParamText,
): { ok: true; values: ZoneBatchParamValues } | { ok: false; error: string } {
  const workersText = input.workers.trim();
  const workers = Number(workersText);
  if (
    !workersText ||
    !Number.isInteger(workers) ||
    workers < 1 ||
    workers > 20
  ) {
    return { ok: false, error: "并发数需为 1~20 的整数" };
  }

  const intervalText = input.interval.trim();
  const interval = Number(intervalText);
  if (
    !intervalText ||
    !Number.isFinite(interval) ||
    interval < 0 ||
    interval > 60
  ) {
    return { ok: false, error: "请求间隔需为 0~60 秒" };
  }

  const retriesText = input.maxRetries.trim();
  const maxRetries = Number(retriesText);
  if (
    !retriesText ||
    !Number.isInteger(maxRetries) ||
    maxRetries < 0 ||
    maxRetries > 10
  ) {
    return { ok: false, error: "最大重试次数需为 0~10 的整数" };
  }

  return { ok: true, values: { workers, interval, maxRetries } };
}

export function formatBatchElapsed(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return "00:00";
  const totalSeconds = Math.floor(ms / 1000);
  const seconds = totalSeconds % 60;
  const minutes = Math.floor(totalSeconds / 60) % 60;
  const hours = Math.floor(totalSeconds / 3600);
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  }
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

export function formatBatchSeconds(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "不到 1 秒";
  const rounded = Math.max(1, Math.round(seconds));
  if (rounded < 60) return `${rounded} 秒`;
  const totalMinutes = Math.floor(rounded / 60);
  const secs = rounded % 60;
  if (totalMinutes < 60) {
    return `${totalMinutes} 分 ${String(secs).padStart(2, "0")} 秒`;
  }
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return `${hours} 小时 ${mins} 分`;
}

export function formatBatchTime(ts: string): string {
  if (!ts) return "";
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleTimeString("zh-CN", { hour12: false });
}

export function formatBatchInterval(seconds: number): string {
  if (!Number.isFinite(seconds)) return "—";
  return `${Number(seconds.toFixed(2))} 秒`;
}

/** 基于本轮创建阶段吞吐估算剩余毫秒；数据不足时返回 null，不显示假进度。 */
export function estimateZoneBatchRemaining(
  task: Pick<
    ApiZoneBatchSnapshot,
    | "status"
    | "phase"
    | "create_total"
    | "create_done"
    | "create_elapsed_ms"
  >,
): number | null {
  if (!isZoneBatchActiveStatus(task.status) || task.phase !== "creating") {
    return null;
  }
  const remaining = task.create_total - task.create_done;
  if (remaining <= 0 || task.create_done < 1 || task.create_elapsed_ms < 800) {
    return null;
  }
  const eta = Math.round(
    (task.create_elapsed_ms / task.create_done) * remaining,
  );
  return Math.min(Math.max(1000, eta), 6 * 3600 * 1000);
}

export function phaseLabel(
  phase: ApiZoneBatchPhase,
  status: ApiZoneBatchTaskStatus,
): string {
  if (status === "cancelling" || phase === "cancelling") {
    return "正在取消，等待进行中的请求返回";
  }
  if (phase === "checking_existing") return "正在读取账号已有域名";
  if (phase === "creating") return "并发创建中";
  if (phase === "queued") return "排队待执行";
  return "已结束";
}
