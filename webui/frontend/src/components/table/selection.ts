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

function clampCount(value: number, max?: number): number {
  if (!Number.isFinite(value)) return 0;
  const count = Math.max(0, Math.trunc(value));
  return max === undefined ? count : Math.min(count, Math.max(0, Math.trunc(max)));
}

/** 夹取 Y/Z 等计数，保证不出现负数并维持 X = Y + Z。 */
export function normalizeSelectionSummary(
  summary: SelectionSummary,
): SelectionSummary {
  const filteredCount = clampCount(summary.filteredCount);
  const filteredSelected = clampCount(summary.filteredSelected, filteredCount);
  const outsideSelected = clampCount(summary.outsideSelected);
  return {
    total: filteredSelected + outsideSelected,
    filteredSelected,
    outsideSelected,
    filteredCount,
    allFilteredSelected:
      filteredCount > 0 && filteredSelected === filteredCount,
  };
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
  const normalized = normalizeSelectionSummary(summary);
  return `当前筛选内 ${normalized.filteredSelected} · 筛选外 ${normalized.outsideSelected}`;
}

export type SelectionScopeActionKey =
  | "toggle-filtered"
  | "invert-page"
  | "invert-filtered"
  | "invert-all-filtered"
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
 * 反选本页、反选当前筛选结果、全部反选（M-Y），以及仅在筛选外存在已选时
 * 显示的一步“仅选当前筛选结果”。副文案说明当前已选与操作结果，禁用原因由菜单
 * 渲染在副文案位置。
 */
export function buildSelectionScopeActions({
  summary: rawSummary,
  pageCount: rawPageCount,
  pageSelectedCount: rawPageSelectedCount,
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
  pageSelectedCount: number;
  lockedReason?: string | null;
  emptyFilteredReason?: string;
  emptyPageReason?: string;
  onToggleFiltered: () => void;
  onInvertPage: () => void;
  onInvertFiltered: () => void;
  onOnlyFiltered: () => void;
}): SelectionScopeAction[] {
  const summary = normalizeSelectionSummary(rawSummary);
  const baseLockedReason = lockedReason || null;
  const filteredCount = summary.filteredCount;
  const filteredSelected = summary.filteredSelected;
  const outsideSelected = summary.outsideSelected;
  const filteredUnselected = Math.max(0, filteredCount - filteredSelected);
  const pageCount = clampCount(rawPageCount);
  const pageSelected = clampCount(rawPageSelectedCount, pageCount);
  const pageUnselected = Math.max(0, pageCount - pageSelected);
  const filteredReason =
    baseLockedReason ??
    (filteredCount === 0 ? emptyFilteredReason : null);
  const pageReason =
    baseLockedReason ?? (pageCount === 0 ? emptyPageReason : null);
  const preserveOutside =
    outsideSelected > 0 ? `；保留筛选外已选 ${outsideSelected} 条` : "";

  const toggleDescription = summary.allFilteredSelected
    ? `当前筛选内已选 ${filteredCount} 条，将全部取消${preserveOutside}`
    : `当前筛选内已选 ${filteredSelected} 条，新增选中 ${filteredUnselected} 条${preserveOutside}`;
  const invertPageDescription =
    pageSelected === 0
      ? `当前页已选 0 条，将选中全部 ${pageCount} 条`
      : pageUnselected === 0
        ? `当前页已选 ${pageCount} 条，将全部取消`
        : `当前页已选 ${pageSelected} 条，将取消 ${pageSelected} 条并选中其余 ${pageUnselected} 条`;
  const invertFilteredDescription =
    filteredSelected === 0
      ? `当前筛选内已选 0 条，将选中全部 ${filteredCount} 条${preserveOutside}`
      : filteredUnselected === 0
        ? `当前筛选内已选 ${filteredCount} 条，将全部取消${preserveOutside}`
        : `当前筛选内已选 ${filteredSelected} 条，将取消 ${filteredSelected} 条并选中其余 ${filteredUnselected} 条${preserveOutside}`;

  const actions: SelectionScopeAction[] = [
    {
      key: "toggle-filtered",
      label: summary.allFilteredSelected
        ? `取消当前筛选已选（${filteredCount}）`
        : `全选当前筛选结果（${filteredCount}）`,
      description: toggleDescription,
      ...actionState(filteredReason),
      onSelect: onToggleFiltered,
    },
    {
      key: "invert-page",
      label: `反选本页（${pageCount}）`,
      description: invertPageDescription,
      ...actionState(pageReason),
      onSelect: onInvertPage,
    },
    {
      key: "invert-filtered",
      label: `反选当前筛选结果（${filteredCount}）`,
      description: invertFilteredDescription,
      ...actionState(filteredReason),
      onSelect: onInvertFiltered,
    },
    {
      key: "invert-all-filtered",
      label: `全部反选（${filteredUnselected}）`,
      description: `扣除已选 ${filteredSelected} 条，选中其余 ${filteredUnselected} 条`,
      ...actionState(filteredReason),
      onSelect: onInvertFiltered,
    },
  ];
  if (outsideSelected > 0) {
    actions.push({
      key: "only-filtered",
      label: `仅选当前筛选结果（${filteredCount}）`,
      description: `将移除筛选外已选 ${outsideSelected} 条`,
      ...actionState(filteredReason),
      onSelect: onOnlyFiltered,
    });
  }
  return actions;
}
