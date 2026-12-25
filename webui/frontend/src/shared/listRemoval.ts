const STORAGE_KEY = "cf-list-removal-task";

export function isListRemovalActiveStatus(status: string): boolean {
  return (
    status === "pending" ||
    status === "scanning" ||
    status === "deleting" ||
    status === "cancelling"
  );
}

export function isListRemovalTerminalStatus(status: string): boolean {
  return (
    status === "done" ||
    status === "partial" ||
    status === "failed" ||
    status === "cancelled"
  );
}

export function readStoredListRemovalId(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function storeListRemovalId(taskId: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, taskId);
  } catch {
    // 会话存储不可用时仍可在当前弹窗内查看进度。
  }
}

export function clearStoredListRemovalId(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略隐私模式下的存储异常。
  }
}

export function listRemovalItemKey(item: {
  account: string;
  zone_id: string;
}): string {
  return `${item.account}\u0000${item.zone_id}`;
}

const UNMATCHED_REASON_LABELS: Record<string, string> = {
  unknown_account: "账号未配置",
  out_of_scope: "不在所选范围",
  not_found: "未找到同名域名",
  account_unverified: "账号读取失败，无法确认",
};

export function listRemovalUnmatchedReasonLabel(reason: string): string {
  return UNMATCHED_REASON_LABELS[reason] ?? (reason || "未匹配");
}
