export type ZoneStatusInfo = { label: string; tone: string };

const ZONE_STATUS: Record<string, ZoneStatusInfo> = {
  active: { label: "已激活", tone: "done" },
  pending: { label: "待激活", tone: "warning" },
  initializing: { label: "初始化中", tone: "running" },
  moved: { label: "待迁移", tone: "failed" },
  deactivated: { label: "已停用", tone: "muted" },
  deleted: { label: "已删除", tone: "muted" },
};

export function zoneStatusInfo(status: string): ZoneStatusInfo {
  const key = (status || "").toLowerCase();
  return ZONE_STATUS[key] ?? { label: status || "未知", tone: "muted" };
}

const ZONE_LIST_STATUS_LABEL: Record<string, string> = {
  active: "已激活",
  pending: "待激活",
  moved: "待迁移",
};

export function zoneListStatusLabel(status: string): string {
  return ZONE_LIST_STATUS_LABEL[status] ?? (status || "未知");
}
