export interface ToolbarOverflowPlan<T> {
  /** 没有附加分区且只剩一个动作时，回放到行内直接执行的单个动作。 */
  inlineItem: T | null;
  /** 收进“更多操作”弹窗的动作项。 */
  moreItems: readonly T[];
  /** 是否仍需要渲染“更多”按钮。 */
  showMore: boolean;
}

/**
 * 工具栏收纳决策：避免出现“更多操作”弹窗里只有一个动作的尴尬收纳。
 * - 没有附加分区/控件且只剩一个动作：直接行内显示该动作并隐藏“更多”；
 * - 没有动作也没有附加分区：不渲染“更多”；
 * - 其余情况（多个动作，或带状态/排序/卡片显示/视图切换等附加分区）：保留“更多”弹窗。
 */
export function planToolbarOverflow<T>(
  items: readonly T[],
  hasSections: boolean,
): ToolbarOverflowPlan<T> {
  if (!hasSections && items.length === 1) {
    return { inlineItem: items[0] ?? null, moreItems: [], showMore: false };
  }
  return {
    inlineItem: null,
    moreItems: items,
    showMore: hasSections || items.length > 0,
  };
}
