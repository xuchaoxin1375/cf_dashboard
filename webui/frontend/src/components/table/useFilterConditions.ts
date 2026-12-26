import { useCallback, useRef, useState } from "react";
import type {
  FilterConditionSpec,
  FilterConditionState,
} from "./filter-condition-model";
import {
  createFilterConditionDraft,
  removeFilterConditionAt,
  type FilterConditionDraft,
} from "./filter-conditions";
import type { FilterConditionsPanelCloseReason } from "./FilterConditionsPanel";

/**
 * 条件筛选层的宿主状态：草稿深拷贝、打开/关闭、应用与 chip 移除。
 * 生效状态由宿主持有并合并进查询与过滤；草稿只在面板打开期间存在。
 */
export function useFilterConditions<Field extends string>({
  spec,
  applied,
  onChange,
}: {
  spec: FilterConditionSpec<Field>;
  applied: FilterConditionState<Field>;
  onChange: (next: FilterConditionState<Field>) => void;
}) {
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<FilterConditionDraft<Field>>(() =>
    createFilterConditionDraft(applied, spec),
  );
  const [focusConditionId, setFocusConditionId] = useState<number | null>(null);

  const openPanel = useCallback(
    (focusIndex?: number) => {
      const next = createFilterConditionDraft(applied, spec);
      setDraft(next);
      setFocusConditionId(
        focusIndex !== undefined
          ? (next.conditions[focusIndex]?.id ?? null)
          : null,
      );
      setOpen(true);
    },
    [applied, spec],
  );

  const closePanel = useCallback(
    (reason?: FilterConditionsPanelCloseReason) => {
      setOpen(false);
      if (reason !== "outside") {
        window.requestAnimationFrame(() => triggerRef.current?.focus());
      }
    },
    [],
  );

  const apply = useCallback(
    (next: FilterConditionState<Field>) => {
      onChange(next);
      setOpen(false);
      window.requestAnimationFrame(() => triggerRef.current?.focus());
    },
    [onChange],
  );

  const clearAll = useCallback(() => {
    const empty: FilterConditionState<Field> = { match: "all", conditions: [] };
    onChange(empty);
    setDraft(createFilterConditionDraft(empty, spec));
  }, [onChange, spec]);

  const removeAt = useCallback(
    (index: number) => {
      onChange(removeFilterConditionAt(applied, index, spec));
    },
    [applied, onChange, spec],
  );

  return {
    triggerRef,
    open,
    draft,
    focusConditionId,
    setDraft,
    openPanel,
    closePanel,
    apply,
    clearAll,
    removeAt,
    toggle: () => {
      if (open) closePanel("close");
      else openPanel();
    },
  };
}
