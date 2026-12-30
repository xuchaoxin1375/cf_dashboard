import type {
  ApiSiteProbeDns,
  ApiSiteProbeDohProvider,
  ApiSiteProbeEgressMode,
  ApiSiteProbeHttpStage,
  ApiSiteProbeOkStandard,
  ApiSiteProbeProbeMode,
  ApiSiteProbeResult,
  ApiSiteProbeRunStatus,
  ApiSiteProbeSite,
  ApiSiteProbeTrigger,
  ApiSiteProbeVerdict,
} from "../types";
import { formatElapsed } from "./format";

export const DEFAULT_SITE_PROBE_PATH = "/robots.txt";
export const DEFAULT_SITE_PROBE_OK_STANDARD: ApiSiteProbeOkStandard = "any_http";

export const SITE_PROBE_OK_STANDARDS: Array<{
  value: ApiSiteProbeOkStandard;
  label: string;
  hint: string;
}> = [
  {
    value: "any_http",
    label: "非 5xx HTTP 响应（宽泛）",
    hint: "探测路径收到非 5xx HTTP 响应且未命中停放/投诉特征即视为正常；无明确挑战信号的 5xx 会补查 DNS 并判为“HTTP 状态异常”，不再判为正常",
  },
  {
    value: "http_200",
    label: "仅 HTTP 200（严格）",
    hint: "探测路径最终状态码必须为 200 才视为正常；其他状态码（含 3xx/4xx/5xx 与挑战响应）判为“HTTP 状态异常”并计入统计",
  },
];

export const SITE_PROBE_MODES: Array<{
  value: ApiSiteProbeProbeMode;
  label: string;
  hint: string;
}> = [
  {
    value: "minimal",
    label: "快速（仅探测路径 HEAD）",
    hint: "默认基础方式：直接 HEAD 探测路径（默认 /robots.txt，或单站健康路径），非 5xx HTTP 响应即视为正常；成功时不查 DNS、不请求首页、不读取正文；5xx 或完全无响应时补查 DoH 归因",
  },
  {
    value: "head",
    label: "进阶：含首页参考（HEAD）",
    hint: "进阶方式：先 DoH 解析，再 HEAD 探测路径与首页参考；不读取正文，慢站与反爬挑战只作参考、不改变结论",
  },
  {
    value: "standard",
    label: "进阶：含首页正文（GET 前 64KB）",
    hint: "进阶方式：先 DoH 解析，GET 探测路径与首页并读取正文前 64KB 检测停放或投诉关键词，流量与耗时最高",
  },
];

export const SITE_PROBE_VERDICTS: ApiSiteProbeVerdict[] = [
  "ok",
  "suspected_suspended",
  "dns_error",
  "web_unreachable",
  "http_status_error",
  "probe_error",
];

export const SITE_PROBE_VERDICT_LABELS: Record<string, string> = {
  ok: "正常",
  suspected_suspended: "疑似停止解析",
  dns_error: "解析异常",
  web_unreachable: "无法访问",
  http_status_error: "HTTP 状态异常",
  probe_error: "探测失败",
};

export const SITE_PROBE_VERDICT_RANK: Record<string, number> = {
  suspected_suspended: 0,
  web_unreachable: 1,
  http_status_error: 2,
  dns_error: 3,
  probe_error: 4,
  ok: 5,
};

export function siteProbeVerdictLabel(verdict: string | null | undefined): string {
  if (!verdict) return "未拨测";
  return SITE_PROBE_VERDICT_LABELS[verdict] ?? verdict;
}

export function siteProbeVerdictTone(verdict: string | null | undefined): string {
  if (!verdict) return "untested";
  return SITE_PROBE_VERDICTS.includes(verdict as ApiSiteProbeVerdict)
    ? verdict
    : "probe_error";
}

export function siteProbeTriggerLabel(trigger: ApiSiteProbeTrigger | string): string {
  return trigger === "scheduled" ? "定时" : "手动";
}

export function siteProbeEgressLabel(mode: ApiSiteProbeEgressMode | string): string {
  return mode === "proxy" ? "走拨测代理" : "直连";
}

export function siteProbeDohLabel(provider: ApiSiteProbeDohProvider | string): string {
  return provider === "google" ? "Google DoH" : "Cloudflare DoH";
}

export function siteProbeModeLabel(mode: ApiSiteProbeProbeMode | string): string {
  return (
    SITE_PROBE_MODES.find((item) => item.value === mode)?.label ?? mode
  );
}

export function siteProbeRunStatusLabel(status: ApiSiteProbeRunStatus | string): string {
  if (status === "running") return "拨测进行中";
  if (status === "cancelling") return "正在取消";
  if (status === "done") return "拨测完成";
  if (status === "cancelled") return "拨测已取消";
  if (status === "failed") return "拨测失败";
  if (status === "interrupted") return "已中断";
  return status;
}

export function siteProbeScopeLabel(scope: string): string {
  if (scope === "hosts") return "指定主机（一次性）";
  if (scope === "selected") return "所选站点";
  return "全部启用站点";
}

export function siteProbeEgressOverrideLabel(value: string): string {
  if (value === "direct") return "单次直连";
  if (value === "proxy") return "单次拨测代理池";
  return "出口跟随站点/默认";
}

export function siteProbeModeOverrideLabel(value: string): string {
  if (value === "inherit") return "跟随默认";
  return siteProbeModeLabel(value);
}

export function siteProbeOkStandardLabel(
  standard: ApiSiteProbeOkStandard | string | null | undefined,
): string {
  if (standard === "http_200") return "仅 HTTP 200（严格）";
  if (standard === "any_http") return "非 5xx HTTP 响应（宽泛）";
  return standard ? String(standard) : "—";
}

export function siteProbeOkStandardOverrideLabel(value: string): string {
  if (value === "inherit") return "跟随默认";
  return siteProbeOkStandardLabel(value);
}

export function siteProbeEffectiveOkStandard(
  site: { ok_standard_override: string },
  globalStandard: string,
): ApiSiteProbeOkStandard {
  if (
    site.ok_standard_override === "any_http" ||
    site.ok_standard_override === "http_200"
  ) {
    return site.ok_standard_override;
  }
  return globalStandard === "http_200" ? "http_200" : "any_http";
}

export function siteProbePathError(raw: string): string {
  const text = raw.trim();
  if (!text) return "";
  if (text.length > 200) return "探测路径最多 200 个字符";
  if (!text.startsWith("/") || text.startsWith("//")) {
    return "探测路径必须以单个 / 开头";
  }
  if (/[?#\\\s]/.test(text) || /[\u0000-\u001f\u007f]/.test(text)) {
    return "探测路径不能包含查询串、片段、空白、反斜杠或控制字符";
  }
  if (!/^\/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*$/.test(text)) {
    return "探测路径包含不支持的字符";
  }
  if (text.split("/").includes("..")) return "探测路径不能包含 .. 段";
  return "";
}

export function siteProbeEffectivePath(
  site: { probe_path?: string; probe_path_override?: string } | null | undefined,
): string {
  if (!site) return DEFAULT_SITE_PROBE_PATH;
  return site.probe_path || site.probe_path_override || DEFAULT_SITE_PROBE_PATH;
}

export function siteProbeEgressOverrideFieldLabel(value: string): string {
  if (value === "direct") return "单站直连";
  if (value === "proxy") return "单站拨测代理池";
  return "跟随全局默认";
}

export function siteProbeEffectiveEgress(
  site: {
    egress_override: string;
    latest_result?: { egress_mode: ApiSiteProbeEgressMode } | null;
  },
  globalMode: string,
): ApiSiteProbeEgressMode {
  if (site.egress_override === "direct" || site.egress_override === "proxy") {
    return site.egress_override;
  }
  return globalMode === "proxy" ? "proxy" : "direct";
}

export function siteProbeEffectiveProbeMode(
  site: { probe_mode_override: string },
  globalMode: string,
): ApiSiteProbeProbeMode {
  if (
    site.probe_mode_override === "standard" ||
    site.probe_mode_override === "head" ||
    site.probe_mode_override === "minimal"
  ) {
    return site.probe_mode_override;
  }
  if (globalMode === "standard" || globalMode === "head") {
    return globalMode;
  }
  return "minimal";
}

export function siteProbeSourceLabel(site: {
  source: string;
  source_label: string;
}): string {
  if (site.source_label) return site.source_label;
  if (site.source === "cloudflare") return "Cloudflare";
  return "手动";
}

export function siteProbeHttpErrorLabel(kind: string): string {
  if (kind === "timeout") return "超时";
  if (kind === "tls") return "TLS 错误";
  if (kind === "connection") return "连接失败";
  if (kind === "proxy") return "代理连接失败";
  if (kind === "redirect") return "重定向过多";
  if (kind === "request") return "请求失败";
  return "请求失败";
}

export function siteProbeDnsSummary(dns: ApiSiteProbeDns | null | undefined): string {
  if (!dns) return "—";
  if (dns.status === "skipped") return "未查询";
  const elapsed = `${dns.elapsed_ms}ms`;
  if (dns.status === "ok") {
    const primary = dns.a[0] ?? dns.aaaa[0] ?? "";
    const extra = Math.max(0, dns.a.length + dns.aaaa.length - 1);
    if (!primary) return `解析正常 · ${elapsed}`;
    return `${primary} · ${elapsed}${extra > 0 ? ` +${extra}` : ""}`;
  }
  if (dns.status === "no_records") return `无 A/AAAA 记录 · ${elapsed}`;
  if (dns.status === "nxdomain") return `NXDOMAIN · ${elapsed}`;
  if (dns.status === "servfail") return `SERVFAIL · ${elapsed}`;
  if (dns.status === "refused") return `REFUSED · ${elapsed}`;
  if (dns.status === "unavailable") return `DoH 不可用 · ${elapsed}`;
  return `${dns.rcode || "解析错误"} · ${elapsed}`;
}

export function siteProbeDnsDetail(dns: ApiSiteProbeDns | null | undefined): string {
  if (!dns) return "尚无解析结果";
  if (dns.status === "skipped") {
    return "本次快速探测未查询 DNS（探测路径收到 HTTP 响应即跳过 DNS，再按判定标准判定；失败时才补查 DoH）";
  }
  const parts: string[] = [
    `状态：${dns.status}${dns.rcode ? ` (${dns.rcode})` : ""}`,
    `解析器：${siteProbeDohLabel(dns.provider)}${dns.fallback_used ? "（已切换备用）" : ""}`,
  ];
  if (dns.a.length) parts.push(`A：${dns.a.join(", ")}`);
  if (dns.aaaa.length) parts.push(`AAAA：${dns.aaaa.join(", ")}`);
  if (dns.cname.length) parts.push(`CNAME：${dns.cname.join(" → ")}`);
  parts.push(`耗时：${dns.elapsed_ms}ms`);
  if (dns.error) parts.push(`错误：${dns.error}`);
  return parts.join("\n");
}

export function siteProbeTotalElapsedMs(
  result: ApiSiteProbeResult | null | undefined,
): number {
  if (!result) return 0;
  if (typeof result.elapsed_ms === "number" && Number.isFinite(result.elapsed_ms)) {
    return Math.max(0, result.elapsed_ms);
  }
  let total = 0;
  if (result.dns.status !== "skipped") total += result.dns.elapsed_ms || 0;
  if (!result.robots.skipped) total += result.robots.elapsed_ms || 0;
  if (!result.home.skipped) total += result.home.elapsed_ms || 0;
  return total;
}

export function siteProbeTimingBreakdown(
  result: ApiSiteProbeResult | null | undefined,
): string {
  if (!result) return "尚无耗时";
  const parts: string[] = [
    result.dns.status === "skipped"
      ? "DNS 未查询"
      : `DNS ${result.dns.elapsed_ms}ms`,
    result.robots.skipped
      ? `探测 ${result.probe_path || DEFAULT_SITE_PROBE_PATH} 未执行`
      : `探测 ${result.robots.elapsed_ms}ms`,
  ];
  if (!result.home.skipped) parts.push(`首页 ${result.home.elapsed_ms}ms`);
  parts.push(`合计 ${siteProbeTotalElapsedMs(result)}ms`);
  return parts.join(" · ");
}

export function siteProbeTotalElapsedLabel(
  result: ApiSiteProbeResult | null | undefined,
): string {
  if (!result) return "—";
  return formatElapsed(siteProbeTotalElapsedMs(result));
}

export function siteProbeHttpSummary(stage: ApiSiteProbeHttpStage | null | undefined): string {
  if (!stage) return "—";
  if (stage.skipped) return "未探测";
  if (stage.reachable) {
    const status = stage.status_code ?? 0;
    const challenge = stage.challenge ? " · 挑战" : "";
    return `${status} · ${stage.elapsed_ms}ms${challenge}`;
  }
  if (stage.error_kind) {
    return `${siteProbeHttpErrorLabel(stage.error_kind)} · ${stage.elapsed_ms}ms`;
  }
  return `未响应 · ${stage.elapsed_ms}ms`;
}

export function siteProbeHttpDetail(
  stage: ApiSiteProbeHttpStage | null | undefined,
): string {
  if (!stage) return "尚无探测结果";
  if (stage.skipped) return "本阶段未探测";
  const lines = [
    stage.reachable ? "已收到 HTTP 响应" : "未收到 HTTP 响应",
    stage.path ? `探测路径：${stage.path}` : "",
    stage.protocol ? `协议：${stage.protocol.toUpperCase()}` : "",
    stage.method ? `请求方法：${stage.method}` : "",
    stage.status_code !== null ? `状态码：${stage.status_code}` : "",
    stage.final_url ? `最终 URL：${stage.final_url}` : "",
    stage.challenge
      ? "反爬/JavaScript 挑战：未执行脚本，按状态码与判定标准处理"
      : "",
    `耗时：${stage.elapsed_ms}ms`,
    stage.error ? `错误：${stage.error}` : "",
  ];
  for (const hit of stage.signatures) {
    lines.push(
      `特征：${hit.source === "url" ? "URL" : "正文"}命中 ${hit.label}`,
    );
  }
  return lines.filter(Boolean).join("\n");
}

export function siteProbeHomeTone(stage: ApiSiteProbeHttpStage | null | undefined): string {
  if (!stage || stage.skipped) return "muted";
  if (
    !stage.reachable ||
    stage.challenge ||
    (stage.status_code ?? 0) >= 500 ||
    stage.elapsed_ms >= 3000
  ) {
    return "warn";
  }
  return "";
}

export function siteProbeResultReason(result: ApiSiteProbeResult | null | undefined): string {
  if (!result) return "尚未拨测";
  if (!result.reasons.length) {
    return result.dns.status === "skipped"
      ? "探测路径可达"
      : "DNS 与 Web 探测正常";
  }
  return result.reasons.map((reason) => reason.message).join("；");
}

export function formatSiteProbeRelativeTime(
  value: string,
  nowMs: number = Date.now(),
): string {
  if (!value) return "—";
  const time = new Date(value).getTime();
  if (Number.isNaN(time)) return value;
  const diff = Math.max(0, nowMs - time);
  if (diff < 60_000) return "刚刚";
  const minutes = Math.floor(diff / 60_000);
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小时前`;
  const days = Math.floor(hours / 24);
  return `${days} 天前`;
}

export type SiteProbeScheduleState = "off" | "countdown" | "due" | "pending";

export function siteProbeScheduleState(
  scheduleEnabled: boolean,
  nextRunAt: string,
  nowMs: number = Date.now(),
): SiteProbeScheduleState {
  if (!scheduleEnabled) return "off";
  const target = new Date(nextRunAt).getTime();
  if (!nextRunAt || Number.isNaN(target)) return "pending";
  return target - nowMs <= 0 ? "due" : "countdown";
}

export function formatSiteProbeCountdown(
  nextRunAt: string,
  nowMs: number = Date.now(),
): string {
  const target = new Date(nextRunAt).getTime();
  if (Number.isNaN(target)) return "—";
  const remainingMs = target - nowMs;
  if (remainingMs <= 0) return "即将开始";
  const totalSeconds = Math.ceil(remainingMs / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad2 = (value: number) => String(value).padStart(2, "0");
  return `${pad2(hours)}:${pad2(minutes)}:${pad2(seconds)}`;
}

export function formatSiteProbeTime(value: string, withDate = true): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  if (!withDate) {
    return date.toLocaleTimeString("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function siteProbeSortValue(site: ApiSiteProbeSite): string {
  return site.host.toLowerCase();
}

export function siteProbeEnabledCount(sites: ApiSiteProbeSite[], ids: Set<number>): number {
  return sites.filter((site) => ids.has(site.id) && site.enabled).length;
}
