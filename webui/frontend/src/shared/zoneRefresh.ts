const STORAGE_KEY = "cf-zone-refresh-task";

export function readStoredZoneRefreshId(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function storeStoredZoneRefreshId(taskId: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, taskId);
  } catch {
    // 会话存储不可用时仍可在当前弹窗内查看进度。
  }
}

export function clearStoredZoneRefreshId(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略隐私模式下的存储异常。
  }
}
