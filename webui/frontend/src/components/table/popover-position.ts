export interface AnchoredPopoverHorizontalInput {
  anchorLeft: number | null;
  containerLeft: number | null;
  containerWidth: number;
  isNarrow: boolean;
  maxWidth: number;
  margin: number;
  narrowInset: number;
  viewportWidth: number;
  rightBoundary: number;
}

export interface PointPopoverPositionInput {
  x: number;
  y: number;
  width: number;
  height: number;
  viewportWidth: number;
  viewportHeight: number;
  padding?: number;
}

export interface PointPopoverPosition {
  left: number;
  top: number;
}

/** 计算固定定位右键菜单的视口内坐标：优先保持指针在左上角，空间不足时翻转并夹取。 */
export function computePointPopoverPosition({
  x,
  y,
  width,
  height,
  viewportWidth,
  viewportHeight,
  padding = 10,
}: PointPopoverPositionInput): PointPopoverPosition {
  const maxLeft = Math.max(padding, viewportWidth - width - padding);
  const maxTop = Math.max(padding, viewportHeight - height - padding);
  const preferredLeft = x + width > viewportWidth - padding ? x - width : x;
  const preferredTop = y + height > viewportHeight - padding ? y - height : y;
  return {
    left: Math.round(Math.min(Math.max(padding, preferredLeft), maxLeft)),
    top: Math.round(Math.min(Math.max(padding, preferredTop), maxTop)),
  };
}

export type RowMenuPlacement = "right" | "left" | "below" | "above";

export interface RowMenuSideLayoutInput {
  anchorRect: {
    left: number;
    top: number;
    right: number;
    bottom: number;
    width: number;
    height: number;
  };
  panelWidth: number;
  panelHeight: number;
  viewportWidth: number;
  viewportHeight: number;
  margin: number;
  gap: number;
  minTop: number;
  rightBoundary: number;
}

export interface RowMenuSideLayout {
  left: number;
  top: number;
  maxHeight: number;
  placement: RowMenuPlacement;
  arrowOffset: number;
  panelWidth: number;
}

/**
 * 行快捷操作气泡定位：优先贴触发元素右侧，其次左侧，两侧都不足时回退上方/下方并夹取视口。
 * arrowOffset 为箭头在面板对应边上的中心偏移（左右放置为纵向偏移，上下放置为横向偏移）。
 */
export function computeRowMenuSideLayout({
  anchorRect,
  panelWidth,
  panelHeight,
  viewportWidth,
  viewportHeight,
  margin,
  gap,
  minTop,
  rightBoundary,
}: RowMenuSideLayoutInput): RowMenuSideLayout {
  const width = Math.max(0, Math.min(panelWidth, viewportWidth - margin * 2));
  const boundedRight = Math.max(
    margin + width,
    Math.min(viewportWidth, rightBoundary),
  );
  const anchorCenterY = anchorRect.top + anchorRect.height / 2;
  const anchorCenterX = anchorRect.left + anchorRect.width / 2;
  const maxPanelHeight = Math.max(0, viewportHeight - minTop - margin);
  const naturalHeight = Math.min(panelHeight, maxPanelHeight);
  const clampTop = (height: number) => {
    const maxTop = Math.max(minTop, viewportHeight - margin - height);
    return Math.min(Math.max(minTop, anchorCenterY - height / 2), maxTop);
  };
  const clampArrow = (value: number, extent: number) => {
    const edge = Math.min(18, Math.max(6, extent / 2));
    return Math.min(Math.max(value, edge), Math.max(edge, extent - edge));
  };

  // 窄屏（≤640px）不使用侧边展开，统一回退到上方/下方并水平夹取。
  const allowSide = viewportWidth > 640;
  const spaceRight = boundedRight - margin - (anchorRect.right + gap);
  if (allowSide && spaceRight >= width) {
    const left = anchorRect.right + gap;
    const top = clampTop(naturalHeight);
    return {
      left,
      top,
      maxHeight: maxPanelHeight,
      placement: "right",
      arrowOffset: clampArrow(anchorCenterY - top, naturalHeight),
      panelWidth: width,
    };
  }

  const spaceLeft = anchorRect.left - gap - margin;
  if (allowSide && spaceLeft >= width) {
    const left = anchorRect.left - gap - width;
    const top = clampTop(naturalHeight);
    return {
      left,
      top,
      maxHeight: maxPanelHeight,
      placement: "left",
      arrowOffset: clampArrow(anchorCenterY - top, naturalHeight),
      panelWidth: width,
    };
  }

  const spaceBelow = viewportHeight - (anchorRect.bottom + gap) - margin;
  const spaceAbove = anchorRect.top - gap - minTop;
  const placeAbove =
    spaceBelow < Math.min(naturalHeight, 220) && spaceAbove > spaceBelow;
  const available = Math.max(0, Math.floor(placeAbove ? spaceAbove : spaceBelow));
  const heightUsed = Math.min(naturalHeight, available);
  const rawTop = placeAbove
    ? anchorRect.top - gap - heightUsed
    : anchorRect.bottom + gap;
  const top = Math.min(
    Math.max(minTop, rawTop),
    Math.max(minTop, viewportHeight - margin - heightUsed),
  );
  const maxLeft = Math.max(margin, boundedRight - width - margin);
  const left = Math.min(
    Math.max(anchorCenterX - width / 2, margin),
    maxLeft,
  );
  return {
    left,
    top,
    maxHeight: available,
    placement: placeAbove ? "above" : "below",
    arrowOffset: clampArrow(anchorCenterX - left, width),
    panelWidth: width,
  };
}

/** 推开式抽屉（如详情页动作面板）左缘作为气泡可用右边界。 */
export function findPopoverRightBoundary(viewportWidth: number): number {
  const drawer = document.querySelector<HTMLElement>(
    '[data-popover-drawer="push"]',
  );
  if (!drawer) return viewportWidth;
  const rect = drawer.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return viewportWidth;
  return Math.min(viewportWidth, viewportWidth - rect.width);
}

export interface AnchoredPopoverHorizontal {
  left: number;
  width: number;
}

/** 计算锚定气泡的水平位置与宽度（视口坐标）。 */
export function computeAnchoredPopoverHorizontal({
  anchorLeft,
  containerLeft,
  containerWidth,
  isNarrow,
  maxWidth,
  margin,
  narrowInset,
  viewportWidth,
  rightBoundary,
}: AnchoredPopoverHorizontalInput): AnchoredPopoverHorizontal {
  if (isNarrow && containerLeft !== null) {
    const width = Math.max(0, Math.min(maxWidth, containerWidth - narrowInset * 2));
    return { left: containerLeft + narrowInset, width };
  }

  const boundedRight = Math.max(margin, Math.min(viewportWidth, rightBoundary));
  const width = Math.max(
    0,
    Math.min(maxWidth, viewportWidth - margin * 2, boundedRight - margin * 2),
  );
  const desiredLeft = anchorLeft ?? boundedRight - margin - width;
  const maxLeft = Math.max(margin, boundedRight - width - margin);
  const left = Math.min(Math.max(desiredLeft, margin), maxLeft);
  return { left, width };
}
