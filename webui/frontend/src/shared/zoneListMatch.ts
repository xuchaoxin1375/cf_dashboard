import type { ApiZoneDirectoryMatchMissingReason } from "../types";

export const MAX_ZONE_MATCH_BYTES = 2 * 1024 * 1024;
export const MAX_ZONE_MATCH_ENTRIES = 500;

const MISSING_REASON_LABELS: Record<ApiZoneDirectoryMatchMissingReason, string> = {
  unknown_account: "账号未配置",
  out_of_scope: "账号不在当前范围",
  account_unsynced: "账号尚未同步",
  not_found: "未找到该域名",
};

export function zoneMatchMissingReasonLabel(reason: string): string {
  return (
    MISSING_REASON_LABELS[reason as ApiZoneDirectoryMatchMissingReason] ??
    "未匹配"
  );
}

export function byteLengthOfText(text: string): number {
  return new TextEncoder().encode(text).length;
}
