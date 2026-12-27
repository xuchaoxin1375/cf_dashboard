import { useCallback, useState } from "react";
import { useMediaQuery } from "../../shared/useMediaQuery";
import {
  type ListViewMode,
  readStoredListViewMode,
  resolveListViewMode,
  writeStoredListViewMode,
} from "./view-mode";

export const DEFAULT_NARROW_VIEW_QUERY = "(max-width: 800px)";

export interface UseViewModeResult {
  viewMode: ListViewMode;
  setViewMode: (mode: ListViewMode) => void;
  isNarrow: boolean;
  hasExplicitPreference: boolean;
}

/**
 * 断点默认 + 手动持久化：未选择时跟随视口（≤800 卡片、>800 表格）；
 * 用户一旦点击视图切换，显式选择写入 localStorage 并覆盖后续断点变化。
 */
export function useViewMode(
  storageKey: string,
  narrowQuery = DEFAULT_NARROW_VIEW_QUERY,
): UseViewModeResult {
  const isNarrow = useMediaQuery(narrowQuery);
  const [storedMode, setStoredMode] = useState<ListViewMode | null>(() =>
    readStoredListViewMode(storageKey),
  );
  const viewMode = resolveListViewMode(storedMode, isNarrow);
  const setViewMode = useCallback(
    (mode: ListViewMode) => {
      setStoredMode(mode);
      writeStoredListViewMode(storageKey, mode);
    },
    [storageKey],
  );
  return {
    viewMode,
    setViewMode,
    isNarrow,
    hasExplicitPreference: storedMode !== null,
  };
}
