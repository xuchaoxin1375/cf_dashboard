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
