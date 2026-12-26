import type { RecordFilters } from "../types";
import { EMPTY_RECORD_CONDITION_STATE } from "../shared/recordFilterSpec";

export type Theme = "light" | "dark";

export const DEFAULT_FILTERS: RecordFilters = {
  search: "",
  type: "ALL",
  proxied: "all",
  conditions: EMPTY_RECORD_CONDITION_STATE,
  sort: "",
  page: 1,
  perPage: 50,
};

export function messageOf(error: unknown): string {
  const raw = error instanceof Error ? error.message : String(error);
  if (/invalid request headers|invalid format for authorization|6003|6111/i.test(raw)) {
    return "Cloudflare 认证失败：检查 API Token / Global API Key 是否有效，以及 Zone:Read、DNS:Edit 权限";
  }
  if (/401|unauthorized/i.test(raw)) {
    return "未授权：检查 WebUI 口令或账号凭据";
  }
  if (/429|rate limit|限流/i.test(raw)) {
    return "Cloudflare 限流：稍后重试，或在高级页降低速度档位";
  }
  if (/timeout|timed out|超时/i.test(raw)) {
    return "请求超时：检查网络或代理后重试";
  }
  return raw;
}
