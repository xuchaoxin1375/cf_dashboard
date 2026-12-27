export type ToolbarTier = "compact" | "medium" | "wide";

export interface ToolbarTierThresholds {
  medium: number;
  wide: number;
}

/** 域名页工具栏容器宽度分档阈值（按实际按钮与搜索框实测校准）。 */
export const DEFAULT_TOOLBAR_TIER_THRESHOLDS: ToolbarTierThresholds = {
  medium: 740,
  wide: 920,
};

export function resolveToolbarTier(
  width: number | null | undefined,
  thresholds: ToolbarTierThresholds = DEFAULT_TOOLBAR_TIER_THRESHOLDS,
): ToolbarTier {
  if (typeof width !== "number" || !Number.isFinite(width)) return "compact";
  if (width >= thresholds.wide) return "wide";
  if (width >= thresholds.medium) return "medium";
  return "compact";
}
