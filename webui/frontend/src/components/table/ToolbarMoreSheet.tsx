import { ChevronRight, SlidersHorizontal, X } from "lucide-react";
import {
  Children,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { useMediaQuery } from "../../shared/useMediaQuery";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "./AnchoredPopover";
import { BottomSheetDialog } from "./BottomSheetDialog";
import { DEFAULT_NARROW_VIEW_QUERY } from "./useViewMode";

const HOVER_OPEN_DELAY_MS = 120;
const HOVER_CLOSE_DELAY_MS = 200;

export type ToolbarMoreSheetItem = {
  id: string;
  label: string;
  icon?: ReactNode;
  description?: string;
  badge?: string | number;
  ariaLabel?: string;
  disabled?: boolean;
  /** 附加到动作按钮的 data 属性名（如 data-zones-selected-only），值为空字符串。 */
  dataAttribute?: string;
  /** 有生效态的动作按钮（如仅看已选）同步 aria-pressed。 */
  pressed?: boolean;
  onSelect: () => void;
};

/**
 * 单动作回放到行内时使用的按钮模板：与“更多操作”动作项共用标签、图标、计数徽标与
 * 可访问名，不新增私有按钮样式；点击直接执行，不再经过弹窗。
 */
export function ToolbarInlineAction({
  item,
  buttonRef,
  className,
}: {
  item: ToolbarMoreSheetItem;
  buttonRef?: RefObject<HTMLButtonElement | null>;
  className?: string;
}) {
  return (
    <button
      ref={buttonRef}
      className={`button ghost toolbar-inline-action${
        className ? ` ${className}` : ""
      }`}
      type="button"
      aria-label={item.ariaLabel ?? item.label}
      aria-pressed={item.pressed}
      disabled={item.disabled}
      title={item.description ? `${item.label}：${item.description}` : item.label}
      data-toolbar-inline-action={item.id}
      onClick={item.onSelect}
    >
      {item.icon}
      <span>{item.label}</span>
      {item.badge !== undefined && item.badge !== 0 ? (
        <span className="filter-trigger-count" aria-hidden="true">
          {item.badge}
        </span>
      ) : null}
    </button>
  );
}

function ToolbarMoreSections({
  hasChildren,
  items,
  onItemClick,
  children,
}: {
  hasChildren: boolean;
  items: readonly ToolbarMoreSheetItem[];
  onItemClick: (item: ToolbarMoreSheetItem) => void;
  children?: ReactNode;
}) {
  return (
    <>
      {hasChildren ? <div className="toolbar-sheet-extra">{children}</div> : null}
      <div className="toolbar-sheet-actions">
        {items.map((item) => (
          <button
            key={item.id}
            className="toolbar-sheet-action"
            type="button"
            aria-label={item.ariaLabel}
            aria-pressed={item.pressed}
            disabled={item.disabled}
            data-toolbar-action={item.id}
            {...(item.dataAttribute ? { [item.dataAttribute]: "" } : {})}
            onClick={() => onItemClick(item)}
          >
            {item.icon ? (
              <span className="toolbar-sheet-action-icon" aria-hidden="true">
                {item.icon}
              </span>
            ) : null}
            <span className="toolbar-sheet-action-copy">
              <span className="toolbar-sheet-action-label">
                {item.label}
                {item.badge !== undefined && item.badge !== 0 ? (
                  <span className="filter-trigger-count" aria-hidden="true">
                    {item.badge}
                  </span>
                ) : null}
              </span>
              {item.description ? (
                <span className="toolbar-sheet-action-desc">
                  {item.description}
                </span>
              ) : null}
            </span>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        ))}
      </div>
    </>
  );
}

/**
 * 工具栏“更多操作”浮层：视口决定外壳，同一内容与动作源。
 * - 桌面（> 800px）：锚定“更多”按钮的非模态气泡（portal、箭头、翻转与推开抽屉避让），
 *   精确鼠标悬停约 120ms 预览且不抢焦点，移出约 200ms 宽限收起；点击/键盘打开为固定态，
 *   焦点进入面板，悬停预览时点击触发按钮转为固定展开。
 * - 窄屏（≤ 800px）：原生 <dialog> 模态底部弹窗，保留退出动画、卸载回焦后再执行动作。
 * 收纳约定：只剩一个动作且没有附加分区时，应由宿主使用 ToolbarInlineAction 行内显示
 * 该动作并隐藏“更多”（见 planToolbarOverflow）；没有动作也没有附加分区时不渲染“更多”。
 * showTrigger=false 可在保留组件实例的同时隐藏触发按钮，让已打开的弹窗完成退出过渡。
 */
export function ToolbarMoreSheet({
  open,
  onOpenChange,
  items,
  triggerRef,
  triggerLabel = "更多",
  label = "更多操作",
  title = "更多操作",
  summary,
  triggerBadge,
  onBeforeOpen,
  className,
  showTrigger = true,
  narrowQuery = DEFAULT_NARROW_VIEW_QUERY,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  items: readonly ToolbarMoreSheetItem[];
  triggerRef?: RefObject<HTMLButtonElement | null>;
  triggerLabel?: string;
  label?: string;
  title?: string;
  summary?: string;
  triggerBadge?: string | number;
  onBeforeOpen?: () => void;
  className?: string;
  /** 为 false 时只保留弹窗生命周期，不渲染“更多”触发按钮。 */
  showTrigger?: boolean;
  /** 视口断点查询，默认与列表视图/工具栏强制紧凑一致（≤800px）。 */
  narrowQuery?: string;
  children?: ReactNode;
}) {
  const sheetId = useId();
  const titleId = useId();
  const isNarrow = useMediaQuery(narrowQuery);
  const previousNarrowRef = useRef(isNarrow);
  const breakpointClosing = previousNarrowRef.current !== isNarrow;
  const internalTriggerRef = useRef<HTMLButtonElement | null>(null);
  const triggerNode = triggerRef ?? internalTriggerRef;
  const panelRef = useRef<HTMLDivElement>(null);
  const [mounted, setMounted] = useState(open);
  const [previewOpen, setPreviewOpen] = useState(false);
  const openRef = useRef(open);
  openRef.current = open;
  const previewRef = useRef(previewOpen);
  previewRef.current = previewOpen;
  const isNarrowRef = useRef(isNarrow);
  isNarrowRef.current = isNarrow;
  const onOpenChangeRef = useRef(onOpenChange);
  onOpenChangeRef.current = onOpenChange;
  const onBeforeOpenRef = useRef(onBeforeOpen);
  onBeforeOpenRef.current = onBeforeOpen;
  const pendingItemRef = useRef<(() => void) | null>(null);
  const hoverOpenTimerRef = useRef<number | null>(null);
  const hoverCloseTimerRef = useRef<number | null>(null);
  const skipRestoreFocusRef = useRef(false);
  const previousOpenRef = useRef(open);
  const openModeRef = useRef<"desktop" | "narrow" | null>(null);
  const currentMode = isNarrow ? "narrow" : "desktop";
  const modeMatches =
    openModeRef.current === null || openModeRef.current === currentMode;
  const renderSheet =
    isNarrow && modeMatches && !breakpointClosing && (open || mounted);
  const renderPopover =
    !isNarrow &&
    modeMatches &&
    !breakpointClosing &&
    (open || previewOpen);
  const exposed =
    !breakpointClosing &&
    modeMatches &&
    (isNarrow ? open : open || previewOpen);
  const closing = renderSheet && !open;
  const hasChildren = Children.toArray(children).length > 0;

  function clearHoverTimers() {
    if (hoverOpenTimerRef.current !== null) {
      window.clearTimeout(hoverOpenTimerRef.current);
      hoverOpenTimerRef.current = null;
    }
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
      hoverCloseTimerRef.current = null;
    }
  }

  function focusTrigger() {
    const trigger = triggerNode.current;
    if (trigger?.isConnected) trigger.focus({ preventScroll: true });
  }

  useEffect(() => {
    return () => {
      if (hoverOpenTimerRef.current !== null) {
        window.clearTimeout(hoverOpenTimerRef.current);
      }
      if (hoverCloseTimerRef.current !== null) {
        window.clearTimeout(hoverCloseTimerRef.current);
      }
    };
  }, []);

  // 跨断点直接关闭当前浮层，不在展开中瞬切换壳或双挂载。
  useLayoutEffect(() => {
    if (previousNarrowRef.current === isNarrow) return;
    previousNarrowRef.current = isNarrow;
    clearHoverTimers();
    setPreviewOpen(false);
    setMounted(false);
    skipRestoreFocusRef.current = true;
    onOpenChangeRef.current(false);
  }, [isNarrow]);

  useEffect(() => {
    if (!open) return;
    pendingItemRef.current = null;
    if (!openModeRef.current) {
      openModeRef.current = isNarrow ? "narrow" : "desktop";
    }
    if (isNarrow && openModeRef.current === "narrow") setMounted(true);
    if (openModeRef.current === currentMode) {
      skipRestoreFocusRef.current = false;
    }
    if (!isNarrow) {
      clearHoverTimers();
      setPreviewOpen(false);
    }
  }, [open, isNarrow]);

  useEffect(() => {
    if (open || previewOpen) return;
    openModeRef.current = null;
  }, [open, previewOpen]);

  // 桌面固定展开：焦点进入面板容器（tabIndex=-1），悬停预览不抢焦点。
  useEffect(() => {
    if (!open || isNarrow || breakpointClosing) return;
    panelRef.current?.focus({ preventScroll: true });
  }, [open, isNarrow, breakpointClosing]);

  useEffect(() => {
    const wasOpen = previousOpenRef.current;
    previousOpenRef.current = open;
    if (isNarrow || !wasOpen || open) return;
    if (skipRestoreFocusRef.current) {
      skipRestoreFocusRef.current = false;
      return;
    }
    // 浮层内直接生效的控件（排序/密度/视图切换）由宿主关闭面板后，若焦点落回 body 则回焦“更多”。
    const frame = window.requestAnimationFrame(() => {
      const active = document.activeElement;
      if (!active || active === document.body) focusTrigger();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open, isNarrow]);

  useEffect(() => {
    if (mounted || !pendingItemRef.current) return;
    const action = pendingItemRef.current;
    pendingItemRef.current = null;
    action();
  }, [mounted]);

  // 桌面：焦点进入面板时把悬停预览固定；焦点移出面板与触发按钮时关闭且不抢焦点。
  useEffect(() => {
    if (isNarrow || breakpointClosing || !(open || previewOpen)) return;
    const handleFocusIn = (event: FocusEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      const panel = panelRef.current;
      const trigger = triggerNode.current;
      if (panel?.contains(target)) {
        if (previewRef.current && !openRef.current) {
          clearHoverTimers();
          setPreviewOpen(false);
          onOpenChangeRef.current(true);
        }
        return;
      }
      if (trigger?.contains(target)) return;
      skipRestoreFocusRef.current = true;
      clearHoverTimers();
      setPreviewOpen(false);
      if (openRef.current) onOpenChangeRef.current(false);
    };
    document.addEventListener("focusin", handleFocusIn);
    return () => document.removeEventListener("focusin", handleFocusIn);
  }, [open, previewOpen, isNarrow, breakpointClosing]);

  function scheduleHoverClose() {
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
    }
    hoverCloseTimerRef.current = window.setTimeout(() => {
      hoverCloseTimerRef.current = null;
      if (openRef.current) return;
      setPreviewOpen(false);
    }, HOVER_CLOSE_DELAY_MS);
  }

  function handleTriggerPointerEnter(event: ReactPointerEvent<HTMLButtonElement>) {
    if (isNarrowRef.current || event.pointerType !== "mouse") return;
    if (previousNarrowRef.current !== isNarrowRef.current) return;
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
      hoverCloseTimerRef.current = null;
    }
    if (openRef.current || previewRef.current) return;
    if (hoverOpenTimerRef.current !== null) return;
    hoverOpenTimerRef.current = window.setTimeout(() => {
      hoverOpenTimerRef.current = null;
      if (isNarrowRef.current || openRef.current || previewRef.current) return;
      openModeRef.current = "desktop";
      onBeforeOpenRef.current?.();
      setPreviewOpen(true);
    }, HOVER_OPEN_DELAY_MS);
  }

  function handleTriggerPointerLeave(event: ReactPointerEvent<HTMLButtonElement>) {
    if (event.pointerType !== "mouse") return;
    if (hoverOpenTimerRef.current !== null) {
      window.clearTimeout(hoverOpenTimerRef.current);
      hoverOpenTimerRef.current = null;
    }
    if (previewRef.current && !openRef.current) scheduleHoverClose();
  }

  function handlePanelPointerEnter(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.pointerType !== "mouse") return;
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
      hoverCloseTimerRef.current = null;
    }
  }

  function handlePanelPointerLeave(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.pointerType !== "mouse") return;
    if (previewRef.current && !openRef.current) scheduleHoverClose();
  }

  function handleToggle() {
    if (isNarrow) {
      if (open) {
        onOpenChange(false);
        return;
      }
      openModeRef.current = "narrow";
      onBeforeOpen?.();
      onOpenChange(true);
      return;
    }
    clearHoverTimers();
    if (openRef.current) {
      setPreviewOpen(false);
      onOpenChange(false);
      return;
    }
    openModeRef.current = "desktop";
    if (previewRef.current) {
      onBeforeOpen?.();
      setPreviewOpen(false);
      onOpenChange(true);
      return;
    }
    onBeforeOpen?.();
    onOpenChange(true);
  }

  function handleCloseButton() {
    clearHoverTimers();
    setPreviewOpen(false);
    focusTrigger();
    onOpenChange(false);
  }

  function handleDismiss(reason: PopoverDismissReason) {
    clearHoverTimers();
    setPreviewOpen(false);
    if (reason === "escape") {
      focusTrigger();
    } else {
      skipRestoreFocusRef.current = true;
    }
    if (openRef.current) onOpenChangeRef.current(false);
  }

  function handleNarrowItemClick(item: ToolbarMoreSheetItem) {
    if (closing || item.disabled) return;
    pendingItemRef.current = item.onSelect;
    onOpenChange(false);
  }

  function handleDesktopItemClick(item: ToolbarMoreSheetItem) {
    if (item.disabled) return;
    clearHoverTimers();
    setPreviewOpen(false);
    focusTrigger();
    onOpenChangeRef.current(false);
    item.onSelect();
  }

  function handleSheetExited() {
    if (openRef.current) return;
    setMounted(false);
  }

  if (!showTrigger && !renderSheet && !renderPopover) return null;
  if (
    showTrigger &&
    items.length === 0 &&
    !hasChildren &&
    !renderSheet &&
    !renderPopover
  ) {
    return null;
  }

  const trigger = showTrigger ? (
    <button
      ref={triggerNode}
      className="button ghost toolbar-more-trigger"
      type="button"
      aria-label={label}
      aria-haspopup="dialog"
      aria-expanded={exposed}
      aria-controls={exposed ? sheetId : undefined}
      title={label}
      data-toolbar-more-trigger
      onClick={handleToggle}
      onPointerEnter={handleTriggerPointerEnter}
      onPointerLeave={handleTriggerPointerLeave}
    >
      <SlidersHorizontal size={15} aria-hidden="true" />
      <span className="toolbar-more-label">{triggerLabel}</span>
      {triggerBadge !== undefined && triggerBadge !== 0 ? (
        <span className="filter-trigger-count" aria-hidden="true">
          {triggerBadge}
        </span>
      ) : null}
    </button>
  ) : null;

  const popover = renderPopover ? (
    <AnchoredPopover
      id={sheetId}
      panelRef={panelRef}
      anchorRef={triggerNode}
      maxWidth={360}
      className={`toolbar-more-popover${
        className ? ` ${className}` : ""
      }`}
      labelledBy={titleId}
      tabIndex={-1}
      onDismiss={handleDismiss}
      onPointerEnter={handlePanelPointerEnter}
      onPointerLeave={handlePanelPointerLeave}
    >
      <div className="table-sheet-header toolbar-more-head">
        <h2 id={titleId}>{title}</h2>
        <button
          className="icon-button table-sheet-close"
          type="button"
          aria-label={`关闭${title}`}
          title={`关闭${title}`}
          onClick={handleCloseButton}
        >
          <X size={17} aria-hidden="true" />
        </button>
      </div>
      {summary ? (
        <p className="toolbar-sheet-summary toolbar-more-summary">{summary}</p>
      ) : null}
      <div className="toolbar-more-body">
        <ToolbarMoreSections
          hasChildren={hasChildren}
          items={items}
          onItemClick={handleDesktopItemClick}
        >
          {children}
        </ToolbarMoreSections>
      </div>
    </AnchoredPopover>
  ) : null;

  const sheet = renderSheet ? (
    <BottomSheetDialog
      id={sheetId}
      title={title}
      closeLabel={`关闭${title}`}
      className={`toolbar-sheet${className ? ` ${className}` : ""}`}
      closing={closing}
      onClose={() => {
        if (!closing) onOpenChange(false);
      }}
      onExited={handleSheetExited}
    >
      {summary ? <p className="toolbar-sheet-summary">{summary}</p> : null}
      <ToolbarMoreSections
        hasChildren={hasChildren}
        items={items}
        onItemClick={handleNarrowItemClick}
      >
        {children}
      </ToolbarMoreSections>
    </BottomSheetDialog>
  ) : null;

  if (!showTrigger) {
    return (
      <>
        {popover}
        {sheet}
      </>
    );
  }

  return (
    <div className={`toolbar-more${className ? ` ${className}` : ""}`}>
      {trigger}
      {popover}
      {sheet}
    </div>
  );
}
