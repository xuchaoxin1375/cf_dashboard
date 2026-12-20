import type { ZoneBatchParamText } from "../../shared/zoneBatch";

export const MAX_DOMAINS = 50;
export const FILE_LIMIT = 512 * 1024;
export const DEFAULT_PARAMS: ZoneBatchParamText = {
  workers: "2",
  interval: "0.5",
  maxRetries: "5",
};
export const PRESET_LABELS: Record<string, string> = {
  eco: "保守",
  balanced: "均衡",
  fast: "快速",
  turbo: "极限",
  custom: "自定义",
};

export function parseDomains(text: string): string[] {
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

export function timestamp(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(
    now.getHours(),
  )}${pad(now.getMinutes())}`;
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export function detectPreset(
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
