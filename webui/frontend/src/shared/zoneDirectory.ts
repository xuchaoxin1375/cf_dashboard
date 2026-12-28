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

function padTwo(value: number): string {
  return String(value).padStart(2, "0");
}

export function formatSyncRelativeTime(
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
  return `${Math.floor(hours / 24)} 天前`;
}

export function formatCacheTime(value: string, now = new Date()): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const time = `${padTwo(date.getHours())}:${padTwo(date.getMinutes())}`;
  const todayStart = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate(),
  ).getTime();
  const dateStart = new Date(
    date.getFullYear(),
    date.getMonth(),
    date.getDate(),
  ).getTime();
  const dayDiff = Math.round((todayStart - dateStart) / 86_400_000);
  if (dayDiff === 0) return time;
  if (dayDiff === 1) return `昨天 ${time}`;
  const monthDay = `${padTwo(date.getMonth() + 1)}-${padTwo(date.getDate())}`;
  return date.getFullYear() === now.getFullYear()
    ? `${monthDay} ${time}`
    : `${date.getFullYear()}-${monthDay} ${time}`;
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
