export type CardDisplayMode = "compact" | "detailed";

export interface CardDisplayModeStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function isCardDisplayMode(value: unknown): value is CardDisplayMode {
  return value === "compact" || value === "detailed";
}

/** 默认简洁；仅显式保存的 detailed 启用详细模式，非法值回退简洁。 */
export function resolveCardDisplayMode(stored: unknown): CardDisplayMode {
  return isCardDisplayMode(stored) ? stored : "compact";
}

function defaultStorage(): CardDisplayModeStorage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

export function readStoredCardDisplayMode(
  storageKey: string,
  storage?: CardDisplayModeStorage | null,
): CardDisplayMode {
  try {
    const target = storage === undefined ? defaultStorage() : storage;
    if (!target) return "compact";
    return resolveCardDisplayMode(target.getItem(storageKey));
  } catch {
    return "compact";
  }
}

export function writeStoredCardDisplayMode(
  storageKey: string,
  mode: CardDisplayMode,
  storage?: CardDisplayModeStorage | null,
): boolean {
  try {
    const target = storage === undefined ? defaultStorage() : storage;
    if (!target) return false;
    target.setItem(storageKey, mode);
    return true;
  } catch {
    return false;
  }
}
