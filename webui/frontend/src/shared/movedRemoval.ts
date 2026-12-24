const STORAGE_KEY = "cf-moved-removal-task";

export function isMovedRemovalActiveStatus(status: string): boolean {
  return (
    status === "pending" ||
    status === "scanning" ||
    status === "deleting" ||
    status === "cancelling"
  );
}

export function isMovedRemovalTerminalStatus(status: string): boolean {
  return (
    status === "done" ||
    status === "partial" ||
    status === "failed" ||
    status === "cancelled"
  );
}

export function readStoredMovedRemovalId(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function storeMovedRemovalId(taskId: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, taskId);
  } catch {
    // 会话存储不可用时仍可在当前弹窗内查看进度。
  }
}

export function clearStoredMovedRemovalId(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略隐私模式下的存储异常。
  }
}

export function movedRemovalItemKey(item: {
  account: string;
  zone_id: string;
}): string {
  return `${item.account}\u0000${item.zone_id}`;
}
