import type {
  ApiDirectorySyncAccountStatus,
  ApiDirectorySyncStatus,
  ApiZoneDirectoryAccount,
} from "../types";

export const ALL_ACCOUNTS = "__all__";

export function isAllAccounts(scope: string): boolean {
  return scope === ALL_ACCOUNTS;
}

export function directorySelectionKey(
  account: string,
  zoneId: string,
  zoneName: string,
): string {
  return `${account}\u0000${zoneId || zoneName}`;
}

export function zoneSelectionKey(
  zone: { account: string; id: string; name: string },
  allScope: boolean,
): string {
  return allScope
    ? directorySelectionKey(zone.account, zone.id, zone.name)
    : zone.name;
}

export function directoryAccountCountText(
  row?: ApiZoneDirectoryAccount,
): string {
  if (!row) return "";
  if (!row.synced_at) return row.syncing ? "同步中" : "未同步";
  return String(row.zone_count);
}

export function formatCacheTime(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function formatEventTime(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString("zh-CN", { hour12: false });
}

export function syncStatusLabel(
  status: ApiDirectorySyncStatus,
  hasCache: boolean,
): string {
  if (status === "idle") return hasCache ? "已加载缓存" : "准备同步";
  if (status === "pending") return "等待同步";
  if (status === "running") return "正在同步";
  if (status === "cancelling") return "正在取消";
  if (status === "done") return "同步完成";
  if (status === "partial") return "部分账号失败";
  if (status === "failed") return "同步失败";
  return "已取消";
}

export function syncAccountStatusLabel(
  status: ApiDirectorySyncAccountStatus,
): string {
  if (status === "syncing") return "同步中";
  if (status === "done") return "已完成";
  if (status === "error") return "读取失败";
  if (status === "cancelled") return "已取消";
  return "等待同步";
}
