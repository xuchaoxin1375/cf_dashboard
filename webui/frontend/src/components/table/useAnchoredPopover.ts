import { type RefObject, useLayoutEffect } from "react";
import { computeAnchoredPopoverHorizontal } from "./popover-position";

type AnchoredTarget = { readonly current: HTMLElement | null };

function findRightBoundary(viewportWidth: number): number {
  const drawer = document.querySelector<HTMLElement>('[data-popover-drawer="push"]');
  if (!drawer) return viewportWidth;
  const rect = drawer.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return viewportWidth;
  return Math.min(viewportWidth, viewportWidth - rect.width);
}

/** 非模态锚定气泡定位：锚定触发按钮，写入位置、最大高度与箭头位置。 */
export function useAnchoredPopover({
  panelRef,
  anchorRef,
  fallbackAnchorRef,
  maxWidth,
  gap = 12,
  margin = 12,
  narrowInset = 8,
  flipThreshold = 300,
}: {
  panelRef: RefObject<HTMLElement | null>;
  anchorRef?: AnchoredTarget;
  fallbackAnchorRef?: AnchoredTarget;
  maxWidth: number;
  gap?: number;
  margin?: number;
  narrowInset?: number;
  flipThreshold?: number;
}) {
  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (!panel) return;
    const offsetParent = panel.offsetParent;
    const container =
      offsetParent instanceof HTMLElement &&
      offsetParent !== document.body &&
      offsetParent !== document.documentElement &&
      getComputedStyle(offsetParent).position !== "static"
        ? offsetParent
        : null;
    let frame = 0;

    const updatePosition = () => {
      frame = 0;
      const anchor = anchorRef?.current ?? fallbackAnchorRef?.current ?? null;
      const anchorRect = anchor?.isConnected ? anchor.getBoundingClientRect() : null;
      const viewportWidth = document.documentElement.clientWidth || window.innerWidth;
      const viewportHeight = window.innerHeight;
      const isNarrow = window.matchMedia("(max-width: 640px)").matches;
      const containerRect = container ? container.getBoundingClientRect() : null;
      const containerLeft =
        container && containerRect ? containerRect.left + container.clientLeft : null;
      const containerTop =
        container && containerRect ? containerRect.top + container.clientTop : 0;
      const containerBottom =
        container && containerRect
          ? containerRect.top + container.clientTop + container.clientHeight
          : viewportHeight;
      const rightBoundary = isNarrow ? viewportWidth : findRightBoundary(viewportWidth);

      const { left, width } = computeAnchoredPopoverHorizontal({
        anchorLeft: anchorRect ? anchorRect.left : null,
        containerLeft,
        containerWidth: container?.clientWidth ?? 0,
        isNarrow,
        maxWidth,
        margin,
        narrowInset,
        viewportWidth,
        rightBoundary,
      });

      const topbarHeight =
        Number.parseFloat(
          getComputedStyle(document.documentElement).getPropertyValue("--topbar-h"),
        ) || 56;
      const minTop = topbarHeight + margin;
      const spaceBelow = anchorRect
        ? viewportHeight - (anchorRect.bottom + gap) - margin
        : viewportHeight - margin - minTop;
      const spaceAbove = anchorRect ? anchorRect.top - gap - minTop : 0;
      const placeAbove = Boolean(
        anchorRect && spaceBelow < flipThreshold && spaceAbove > spaceBelow,
      );
      const available = Math.max(0, Math.floor(placeAbove ? spaceAbove : spaceBelow));

      panel.dataset.placement = placeAbove ? "above" : "below";
      panel.dataset.anchored = anchorRect ? "true" : "false";
      panel.style.width = `${width}px`;
      panel.style.maxHeight = `${available}px`;
      panel.style.top = "auto";
      panel.style.bottom = "auto";
      panel.style.right = "auto";

      if (!containerRect) {
        panel.style.position = "fixed";
        panel.style.left = `${left}px`;
        if (!anchorRect) panel.style.top = `${minTop}px`;
        else if (placeAbove) {
          panel.style.bottom = `${viewportHeight - anchorRect.top + gap}px`;
        } else panel.style.top = `${anchorRect.bottom + gap}px`;
      } else {
        const leftInContainer = left - (containerLeft ?? 0);
        panel.style.position = "absolute";
        panel.style.left = `${leftInContainer}px`;
        if (!anchorRect) panel.style.top = `${containerRect.height + gap}px`;
        else if (placeAbove) {
          panel.style.bottom = `${containerBottom - anchorRect.top + gap}px`;
        } else panel.style.top = `${anchorRect.bottom - containerTop + gap}px`;
      }

      const edge = Math.min(18, width / 2);
      const arrowCenter = anchorRect ? anchorRect.left + anchorRect.width / 2 - left : width / 2;
      const arrowX = Math.min(Math.max(arrowCenter, edge), Math.max(edge, width - edge));
      panel.style.setProperty("--popover-arrow-x", `${arrowX}px`);
    };

    const schedule = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(updatePosition);
    };

    updatePosition();
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    const observer = new ResizeObserver(schedule);
    const anchor = anchorRef?.current ?? fallbackAnchorRef?.current;
    if (anchor) observer.observe(anchor);
    if (container) observer.observe(container);
    observer.observe(document.documentElement);
    if (document.body) observer.observe(document.body);
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule, true);
      observer.disconnect();
    };
  }, [
    panelRef.current,
    anchorRef,
    fallbackAnchorRef,
    maxWidth,
    gap,
    margin,
    narrowInset,
    flipThreshold,
  ]);
}
