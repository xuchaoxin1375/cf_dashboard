import { useCallback, useState } from "react";
import {
  type CardDisplayMode,
  readStoredCardDisplayMode,
  writeStoredCardDisplayMode,
} from "./card-display-mode";

export interface UseCardDisplayModeResult {
  cardDisplayMode: CardDisplayMode;
  setCardDisplayMode: (mode: CardDisplayMode) => void;
}

/**
 * 卡片显示模式：默认简洁，用户显式选择后写入 localStorage；
 * 读取失败或值非法回退简洁，写入失败保留本次会话内存态。
 */
export function useCardDisplayMode(
  storageKey: string,
): UseCardDisplayModeResult {
  const [cardDisplayMode, setStoredCardDisplayMode] = useState<CardDisplayMode>(
    () => readStoredCardDisplayMode(storageKey),
  );
  const setCardDisplayMode = useCallback(
    (mode: CardDisplayMode) => {
      setStoredCardDisplayMode(mode);
      writeStoredCardDisplayMode(storageKey, mode);
    },
    [storageKey],
  );
  return { cardDisplayMode, setCardDisplayMode };
}
