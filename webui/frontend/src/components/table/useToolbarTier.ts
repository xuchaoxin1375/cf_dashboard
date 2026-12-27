import { type RefObject, useEffect, useState } from "react";
import {
  DEFAULT_TOOLBAR_TIER_THRESHOLDS,
  type ToolbarTier,
  type ToolbarTierThresholds,
  resolveToolbarTier,
} from "./toolbar-tier";

/**
 * 按工具栏实际像素宽度分档；容器因侧栏折叠/展开变宽或变窄时自动切换档位。
 * ResizeObserver 不可用时读取首次宽度，动作仍全部在“更多操作”弹窗可达。
 */
export function useToolbarTier(
  ref: RefObject<HTMLElement | null>,
  thresholds: ToolbarTierThresholds = DEFAULT_TOOLBAR_TIER_THRESHOLDS,
): ToolbarTier {
  const [tier, setTier] = useState<ToolbarTier>("compact");
  const [element, setElement] = useState<HTMLElement | null>(null);
  const { medium, wide } = thresholds;

  // 工具栏可能在数据加载完成或视图切换后才挂载，每次提交后同步实际节点。
  useEffect(() => {
    const current = ref.current;
    setElement((previous) => (previous === current ? previous : current));
  });

  useEffect(() => {
    if (!element) return;
    const activeThresholds = { medium, wide };
    const update = () =>
      setTier(resolveToolbarTier(element.clientWidth, activeThresholds));
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, [element, medium, wide]);

  return tier;
}
