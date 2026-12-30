import type {
  ApiSiteProbeAnalyticsGranularity,
  ApiSiteProbeAnalyticsPoint,
  ApiSiteProbeAnalyticsRange,
  ApiSiteProbeAnalyticsResponse,
  ApiSiteProbeAnalyticsTrigger,
  ApiSiteProbeVerdictCounts,
} from "../types";

export const SITE_PROBE_ANALYTICS_RANGES: readonly ApiSiteProbeAnalyticsRange[] =
  ["24h", "7d", "30d"];

export const SITE_PROBE_ANALYTICS_RANGE_LABELS: Record<
  ApiSiteProbeAnalyticsRange,
  string
> = {
  "24h": "24 小时",
  "7d": "7 天",
  "30d": "30 天",
};

export const SITE_PROBE_ANALYTICS_TRIGGERS: readonly ApiSiteProbeAnalyticsTrigger[] =
  ["all", "scheduled", "manual"];

export const SITE_PROBE_ANALYTICS_TRIGGER_LABELS: Record<
  ApiSiteProbeAnalyticsTrigger,
  string
> = {
  all: "全部",
  scheduled: "仅定时",
  manual: "仅手动",
};

export type SiteProbeAnalyticsUrlState = {
  range: ApiSiteProbeAnalyticsRange;
  trigger: ApiSiteProbeAnalyticsTrigger;
  runId: string;
};

export const DEFAULT_SITE_PROBE_ANALYTICS_URL_STATE: SiteProbeAnalyticsUrlState =
  {
    range: "24h",
    trigger: "all",
    runId: "",
  };

function isAnalyticsRange(
  value: string | null,
): value is ApiSiteProbeAnalyticsRange {
  return value !== null && SITE_PROBE_ANALYTICS_RANGES.includes(
    value as ApiSiteProbeAnalyticsRange,
  );
}

function isAnalyticsTrigger(
  value: string | null,
): value is ApiSiteProbeAnalyticsTrigger {
  return value !== null && SITE_PROBE_ANALYTICS_TRIGGERS.includes(
    value as ApiSiteProbeAnalyticsTrigger,
  );
}

/** 从查询串读取分析子参数；缺失或非法值回退默认，由面板写回规范化。 */
export function readSiteProbeAnalyticsSearch(
  search: string,
): SiteProbeAnalyticsUrlState {
  let params: URLSearchParams;
  try {
    params = new URLSearchParams(search);
  } catch {
    return { ...DEFAULT_SITE_PROBE_ANALYTICS_URL_STATE };
  }
  const rangeRaw = params.get("range");
  const triggerRaw = params.get("trigger");
  const runRaw = (params.get("run") ?? "").trim();
  return {
    range: isAnalyticsRange(rangeRaw)
      ? rangeRaw
      : DEFAULT_SITE_PROBE_ANALYTICS_URL_STATE.range,
    trigger: isAnalyticsTrigger(triggerRaw)
      ? triggerRaw
      : DEFAULT_SITE_PROBE_ANALYTICS_URL_STATE.trigger,
    runId: runRaw,
  };
}

/** 写回分析子参数：默认值省略，保留其他查询参数（如 tab）。 */
export function buildSiteProbeAnalyticsSearch(
  search: string,
  state: SiteProbeAnalyticsUrlState,
): string {
  const params = new URLSearchParams(search);
  if (state.range === "24h") params.delete("range");
  else params.set("range", state.range);
  if (state.trigger === "all") params.delete("trigger");
  else params.set("trigger", state.trigger);
  if (state.runId) params.set("run", state.runId);
  else params.delete("run");
  const next = params.toString();
  return next ? `?${next}` : "";
}

export function formatAnalyticsPercent(
  value: number | null | undefined,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(1)}%`;
}

export function analyticsCompletedSample(
  counts: ApiSiteProbeVerdictCounts,
): number {
  return (
    counts.ok +
    counts.suspected_suspended +
    counts.dns_error +
    counts.web_unreachable +
    counts.http_status_error +
    counts.probe_error
  );
}

export function analyticsGranularityLabel(
  granularity: ApiSiteProbeAnalyticsGranularity,
  bucketSeconds: number,
): string {
  if (granularity === "run") return "逐轮";
  if (bucketSeconds === 900) return "每 15 分钟聚合";
  if (bucketSeconds === 3600) return "每小时聚合";
  if (bucketSeconds === 21600) return "每 6 小时聚合";
  if (bucketSeconds === 86400) return "每天聚合";
  if (bucketSeconds > 0 && bucketSeconds % 3600 === 0) {
    return `每 ${bucketSeconds / 3600} 小时聚合`;
  }
  if (bucketSeconds > 0 && bucketSeconds % 60 === 0) {
    return `每 ${bucketSeconds / 60} 分钟聚合`;
  }
  return bucketSeconds > 0 ? `每 ${bucketSeconds} 秒聚合` : "聚合";
}

export function analyticsWindowText(
  data: Pick<
    ApiSiteProbeAnalyticsResponse,
    "window_start" | "window_end" | "range"
  >,
): string {
  return `${formatAnalyticsDateTime(data.window_start)} 至 ${
    formatAnalyticsDateTime(data.window_end)
  }`;
}

export function formatAnalyticsDateTime(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatAnalyticsClock(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function formatAnalyticsAxisTime(
  valueMs: number,
  range: ApiSiteProbeAnalyticsRange,
): string {
  const date = new Date(valueMs);
  if (Number.isNaN(date.getTime())) return "";
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  const hour = String(date.getHours()).padStart(2, "0");
  const minute = String(date.getMinutes()).padStart(2, "0");
  if (range === "24h") return `${hour}:${minute}`;
  if (range === "7d") return `${month}-${day} ${hour}:${minute}`;
  return `${month}-${day}`;
}

export function analyticsPointRangeText(
  point: ApiSiteProbeAnalyticsPoint,
  granularity: ApiSiteProbeAnalyticsGranularity,
): string {
  if (granularity === "run" || !point.run_id) {
    return `${formatAnalyticsDateTime(point.start)} 至 ${
      formatAnalyticsClock(point.end)
    }`;
  }
  return `${formatAnalyticsDateTime(point.start)} 至 ${
    formatAnalyticsClock(point.end)
  }`;
}
