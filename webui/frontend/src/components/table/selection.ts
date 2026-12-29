export type SelectionId = string | number;

export interface SelectionSummary {
  /** 已选集合 S 总数 X。 */
  total: number;
  /** 筛选内已选 Y = |S ∩ F|。 */
  filteredSelected: number;
  /** 筛选外已选 Z = |S ∖ F|。 */
  outsideSelected: number;
  /** 当前筛选结果总数 M = |F|。 */
  filteredCount: number;
  /** 当前筛选结果是否全部已选（F 为空时为 false）。 */
  allFilteredSelected: boolean;
}

/** 目标全选时从 S 移除 ids，否则把 ids 并入 S；保留 S 中其他项。 */
export function toggle<T extends SelectionId>(
  selected: ReadonlySet<T>,
  ids: Iterable<T>,
): Set<T> {
  const target = Array.from(new Set(ids));
  const next = new Set(selected);
  if (target.length === 0) return next;
  const allSelected = target.every((id) => selected.has(id));
  if (allSelected) {
    for (const id of target) next.delete(id);
  } else {
    for (const id of target) next.add(id);
  }
  return next;
}

/** 只对 ids 逐项取反，其他已选保持不变。 */
export function invert<T extends SelectionId>(
  selected: ReadonlySet<T>,
  ids: Iterable<T>,
): Set<T> {
  const next = new Set(selected);
  for (const id of new Set(ids)) {
    if (next.has(id)) next.delete(id);
    else next.add(id);
  }
  return next;
}

/** 仅选给定集合（替换语义），不在集合中的原已选会被移除。 */
export function replace<T extends SelectionId>(ids: Iterable<T>): Set<T> {
  return new Set(ids);
}

/** 汇总已选与当前筛选结果，返回 X/Y/Z/M 与筛选结果是否全选。 */
export function summarize<T extends SelectionId>(
  selected: ReadonlySet<T>,
  filteredIds: Iterable<T>,
): SelectionSummary {
  const filtered = new Set(filteredIds);
  let filteredSelected = 0;
  for (const id of filtered) {
    if (selected.has(id)) filteredSelected += 1;
  }
  const total = selected.size;
  return {
    total,
    filteredSelected,
    outsideSelected: total - filteredSelected,
    filteredCount: filtered.size,
    allFilteredSelected:
      filtered.size > 0 && filteredSelected === filtered.size,
  };
}

export function formatSelectionBreakdown(summary: SelectionSummary): string {
  return `当前筛选内 ${summary.filteredSelected} · 筛选外 ${summary.outsideSelected}`;
}

export type SelectionScopeActionKey =
  | "toggle-filtered"
  | "invert-page"
  | "invert-filtered"
  | "only-filtered";

export interface SelectionScopeAction {
  key: SelectionScopeActionKey;
  label: string;
  description?: string;
  disabled: boolean;
  reason?: string;
  onSelect: () => void;
}

function actionState(reason: string | null | undefined): {
  disabled: boolean;
  reason?: string;
} {
  return reason ? { disabled: true, reason } : { disabled: false };
}

/**
 * 生成共享“选择范围”菜单条目：全选/取消当前筛选结果（同一动作两态）、
 * 反选本页、反选当前筛选结果，以及仅在筛选外存在已选时显示的一步“仅选当前筛选结果”。
 */
export function buildSelectionScopeActions({
  summary,
  pageCount,
  lockedReason,
  emptyFilteredReason = "当前筛选结果为 0 项",
  emptyPageReason = "当前页没有可选择项",
  onToggleFiltered,
  onInvertPage,
  onInvertFiltered,
  onOnlyFiltered,
}: {
  summary: SelectionSummary;
  pageCount: number;
  lockedReason?: string | null;
  emptyFilteredReason?: string;
  emptyPageReason?: string;
  onToggleFiltered: () => void;
  onInvertPage: () => void;
  onInvertFiltered: () => void;
  onOnlyFiltered: () => void;
}): SelectionScopeAction[] {
  const baseLockedReason = lockedReason || null;
  const filteredReason =
    baseLockedReason ??
    (summary.filteredCount === 0 ? emptyFilteredReason : null);
  const pageReason =
    baseLockedReason ?? (pageCount === 0 ? emptyPageReason : null);
  const count = summary.filteredCount;
  const actions: SelectionScopeAction[] = [
    {
      key: "toggle-filtered",
      label: summary.allFilteredSelected
        ? `取消当前筛选已选（${count}）`
        : `全选当前筛选结果（${count}）`,
      description:
        summary.outsideSelected > 0
          ? `保留筛选外已选 ${summary.outsideSelected} 项`
          : undefined,
      ...actionState(filteredReason),
      onSelect: onToggleFiltered,
    },
    {
      key: "invert-page",
      label: `反选本页（${pageCount}）`,
      description: "只切换当前页可选项，保留其他页与筛选外已选",
      ...actionState(pageReason),
      onSelect: onInvertPage,
    },
    {
      key: "invert-filtered",
      label: `反选当前筛选结果（${count}）`,
      description: "只切换当前筛选结果，保留筛选外已选",
      ...actionState(filteredReason),
      onSelect: onInvertFiltered,
    },
  ];
  if (summary.outsideSelected > 0) {
    actions.push({
      key: "only-filtered",
      label: `仅选当前筛选结果（${count}）`,
      description: `会移除筛选外已选的 ${summary.outsideSelected} 项`,
      ...actionState(filteredReason),
      onSelect: onOnlyFiltered,
    });
  }
  return actions;
}
