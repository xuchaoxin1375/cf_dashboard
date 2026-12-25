import type { ApiFindBatchSnapshot, ApiFindEvent } from "../types";

const STORAGE_KEY = "cf-find-batch-scan";

export function isFindBatchActiveStatus(status: string): boolean {
  return (
    status === "pending" || status === "running" || status === "cancelling"
  );
}

export function isFindBatchTerminalStatus(status: string): boolean {
  return (
    status === "done" ||
    status === "partial" ||
    status === "failed" ||
    status === "cancelled"
  );
}

export function readStoredFindBatchId(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function storeFindBatchId(scanId: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, scanId);
  } catch {
    // 会话存储不可用时仍可在当前弹窗内查看进度。
  }
}

export function clearStoredFindBatchId(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略隐私模式下的存储异常。
  }
}

export function findBatchAllHits(
  scan: ApiFindBatchSnapshot,
): Array<{ hit: ApiFindBatchDomainHit; domainIndex: number }> {
  const items: Array<{ hit: ApiFindBatchDomainHit; domainIndex: number }> = [];
  for (const domain of scan.domains) {
    for (const hit of domain.results) {
      items.push({ hit, domainIndex: domain.index });
    }
  }
  return items;
}

type ApiFindBatchDomainHit = ApiFindBatchSnapshot["domains"][number]["results"][number];

export function findBatchHitKey(
  domain: string,
  hit: { account: string; zone_id: string; zone: string },
): string {
  return `${domain}\u0000${hit.account}\u0000${hit.zone_id || hit.zone}`;
}

export function findBatchEvents(events: ApiFindEvent[]): ApiFindEvent[] {
  return events.map((event) => ({ ...event, domain: event.domain || "" }));
}
