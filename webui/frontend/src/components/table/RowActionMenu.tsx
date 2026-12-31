import { Globe2 } from "lucide-react";
import type {
  KeyboardEvent as ReactKeyboardEvent,
  ReactNode,
} from "react";
import { useEffect, useId, useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import {
  computePointPopoverPosition,
  computeRowMenuSideLayout,
  findPopoverRightBoundary,
} from "./popover-position";

export interface RowActionItem {
  key: string;
  label: string;
  icon?: ReactNode;
  /** 路由跳转动作使用 Link；与 onClick 互斥。 */
  to?: string;
  state?: unknown;
  /** 外链动作渲染为 a[href]；与 to/onClick 互斥。 */
  href?: string;
  target?: string;
  rel?: string;
  onClick?: () => void;
  primary?: boolean;
  danger?: boolean;
  disabled?: boolean;
  busy?: boolean;
  ariaLabel?: string;
  title?: string;
  disabledReason?: string;
  /** 附加到菜单项元素的 data-* 属性（如宿主定位标识）。 */
  data?: Record<string, string | undefined>;
}

export type RowActionCloseReason =
  | "escape"
  | "tab"
  | "outside"
  | "hover-leave"
  | "blur"
  | "scroll"
  | "resize"
  | "toggle"
  | "replace"
  | "select";

export type RowActionOpenFocus = "none" | "first" | "last" | "container";

type MenuCloseHandler = (reason: RowActionCloseReason, restoreFocus: boolean) => void;

const ENABLED_ITEM_SELECTOR =
  '[role="menuitem"]:not(:disabled):not([aria-disabled="true"])';

function enabledMenuItems(menu: HTMLElement): HTMLElement[] {
  return Array.from(menu.querySelectorAll<HTMLElement>(ENABLED_ITEM_SELECTOR));
}

/** 从触发元素方向键进入菜单首项/末项。 */
export function focusRowActionEdge(
  menuId: string,
  edge: "first" | "last",
): boolean {
  const menu = document.getElementById(menuId);
  if (!menu) return false;
  const items = enabledMenuItems(menu);
  const target = edge === "first" ? items[0] : items[items.length - 1];
  if (!target) return false;
  target.focus({ preventScroll: true });
  return true;
}

/**
 * 行快捷操作菜单（共享浮层）：同一纵向动作列表同时服务主标识侧边气泡与右键上下文菜单。
 * - 气泡：贴触发元素右侧→左侧→上下回退，portal 到 body 不被表格裁剪，滚动/缩放重算；
 * - 右键菜单：指针位置定位、视口内翻转夹取，滚动/缩放关闭；
 * - 共用键盘循环、禁用跳过、Esc/Tab 关闭与回焦、点外关闭不抢焦点。
 */
export function RowActionMenu({
  id,
  variant,
  anchorEl,
  point,
  focusMode,
  trackFocus = true,
  contextScopeEl = null,
  ariaLabel,
  hint,
  targetLabel,
  items,
  onClose,
  onSelect,
  onPointerEnter,
  onPointerLeave,
}: {
  id: string;
  variant: "bubble" | "context";
  anchorEl: HTMLElement | null;
  point?: { x: number; y: number } | null;
  focusMode: RowActionOpenFocus;
  trackFocus?: boolean;
  /** 右键菜单滚动快照的作用域元素（触发行/卡片或其内控件）。 */
  contextScopeEl?: HTMLElement | null;
  ariaLabel: string;
  hint?: string;
  targetLabel?: string;
  items: readonly RowActionItem[];
  onClose: MenuCloseHandler;
  onSelect: (item: RowActionItem) => void;
  onPointerEnter?: () => void;
  onPointerLeave?: () => void;
}) {
  const menuRef = useRef<HTMLDivElement>(null);
  const closedRef = useRef(false);
  const hintId = `${useId()}-hint`;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  function requestClose(reason: RowActionCloseReason, restoreFocus: boolean) {
    if (closedRef.current) return;
    closedRef.current = true;
    onCloseRef.current(reason, restoreFocus);
  }

  useLayoutEffect(() => {
    const menu = menuRef.current;
    if (!menu) return;
    let frame = 0;

    const place = () => {
      const panel = menuRef.current;
      if (!panel) return;
      if (variant === "bubble") {
        if (!anchorEl || !anchorEl.isConnected) return;
        const anchorRect = anchorEl.getBoundingClientRect();
        const rect = panel.getBoundingClientRect();
        const viewportWidth =
          document.documentElement.clientWidth || window.innerWidth;
        const viewportHeight = window.innerHeight;
        const topbarHeight =
          Number.parseFloat(
            getComputedStyle(document.documentElement).getPropertyValue(
              "--topbar-h",
            ),
          ) || 56;
        const layout = computeRowMenuSideLayout({
          anchorRect,
          panelWidth: 248,
          panelHeight: rect.height,
          viewportWidth,
          viewportHeight,
          margin: 12,
          gap: 12,
          minTop: topbarHeight + 12,
          rightBoundary: findPopoverRightBoundary(viewportWidth),
        });
        panel.style.width = `${layout.panelWidth}px`;
        panel.style.maxHeight = `${layout.maxHeight}px`;
        panel.style.left = `${Math.round(layout.left)}px`;
        panel.style.top = `${Math.round(layout.top)}px`;
        panel.dataset.placement = layout.placement;
        if (layout.placement === "right" || layout.placement === "left") {
          panel.style.setProperty(
            "--row-action-arrow",
            `${Math.round(layout.arrowOffset)}px`,
          );
        } else {
          panel.style.setProperty(
            "--popover-arrow-x",
            `${Math.round(layout.arrowOffset)}px`,
          );
        }
      } else {
        if (!point) return;
        const rect = panel.getBoundingClientRect();
        const viewportWidth =
          document.documentElement.clientWidth || window.innerWidth;
        const viewportHeight = window.innerHeight;
        const padding = 10;
        const height = Math.min(rect.height, viewportHeight - padding * 2);
        const next = computePointPopoverPosition({
          x: point.x,
          y: point.y,
          width: rect.width,
          height,
          viewportWidth,
          viewportHeight,
          padding,
        });
        panel.style.maxHeight = `${viewportHeight - padding * 2}px`;
        panel.style.left = `${next.left}px`;
        panel.style.top = `${next.top}px`;
      }
      panel.style.visibility = "visible";
    };

    place();

    if (focusMode === "first" || focusMode === "last") {
      const enabled = enabledMenuItems(menu);
      const target =
        focusMode === "first" ? enabled[0] : enabled[enabled.length - 1];
      (target ?? menu).focus({ preventScroll: true });
    } else if (focusMode === "container") {
      menu.focus({ preventScroll: true });
    }

    const schedule = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        place();
      });
    };

    if (variant === "bubble") {
      window.addEventListener("resize", schedule);
      window.addEventListener("scroll", schedule, true);
      const observer = new ResizeObserver(schedule);
      if (anchorEl) observer.observe(anchorEl);
      observer.observe(menu);
      observer.observe(document.documentElement);
      if (document.body) observer.observe(document.body);
      return () => {
        if (frame) window.cancelAnimationFrame(frame);
        window.removeEventListener("resize", schedule);
        window.removeEventListener("scroll", schedule, true);
        observer.disconnect();
      };
    }

    const observer = new ResizeObserver(schedule);
    observer.observe(menu);
    return () => {
      if (frame) window.cancelAnimationFrame(frame);
      observer.disconnect();
    };
    // 菜单每次打开重新挂载，只初始化定位与初始焦点。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [variant, anchorEl, point, focusMode, id]);

  // 点外部关闭且不抢焦点；Esc 在焦点位于菜单/触发元素时回焦，否则仅关闭顶层菜单。
  useEffect(() => {
    const handlePointerDown = (event: PointerEvent) => {
      const menu = menuRef.current;
      if (!menu) return;
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (menu.contains(target)) return;
      if (anchorEl && (anchorEl === target || anchorEl.contains(target))) return;
      requestClose("outside", false);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (
        event.key !== "Escape" ||
        event.defaultPrevented ||
        event.isComposing
      ) {
        return;
      }
      const menu = menuRef.current;
      if (!menu) return;
      const active = document.activeElement;
      const inside =
        active instanceof Node &&
        (menu.contains(active) ||
          Boolean(anchorEl && anchorEl.contains(active)));
      requestClose("escape", inside);
    };
    document.addEventListener("pointerdown", handlePointerDown, true);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown, true);
      document.removeEventListener("keydown", handleKeyDown);
    };
    // requestClose 只读写 refs；以挂载生命周期绑定。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anchorEl]);

  // 键盘/按钮/右键打开的菜单在焦点离开菜单与触发元素后延迟关闭。
  useEffect(() => {
    if (!trackFocus) return;
    let timer = 0;
    const handleFocusIn = (event: FocusEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      const menu = menuRef.current;
      if (!menu) return;
      if (
        menu.contains(target) ||
        Boolean(anchorEl && anchorEl.contains(target))
      ) {
        if (timer) {
          window.clearTimeout(timer);
          timer = 0;
        }
        return;
      }
      if (timer) return;
      timer = window.setTimeout(() => {
        timer = 0;
        requestClose("blur", false);
      }, 160);
    };
    document.addEventListener("focusin", handleFocusIn);
    return () => {
      if (timer) window.clearTimeout(timer);
      document.removeEventListener("focusin", handleFocusIn);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trackFocus, anchorEl]);

  // 右键菜单在滚动（菜单自身列表除外）或窗口缩放时关闭；忽略无位移的伪滚动事件（例如聚焦可滚动容器）。
  useEffect(() => {
    if (variant !== "context") return;
    const readScroll = (target: EventTarget) => {
      if (target === document || target === window) {
        return { left: window.scrollX, top: window.scrollY };
      }
      if (target instanceof Element) {
        return { left: target.scrollLeft, top: target.scrollTop };
      }
      return null;
    };
    const initialScroll = new Map<EventTarget, { left: number; top: number }>();
    const note = (target: EventTarget) => {
      const position = readScroll(target);
      if (position) initialScroll.set(target, position);
    };
    note(document);
    note(window);
    note(document.documentElement);
    note(document.body);
    let scope: Element | null = contextScopeEl;
    while (scope) {
      if (
        scope.scrollWidth > scope.clientWidth ||
        scope.scrollHeight > scope.clientHeight
      ) {
        note(scope);
      }
      scope = scope.parentElement;
    }
    const handleScroll = (event: Event) => {
      const menu = menuRef.current;
      if (!menu) return;
      if (event.target instanceof Node && menu.contains(event.target)) return;
      const target = event.target;
      if (target) {
        const current = readScroll(target);
        if (current) {
          const previous = initialScroll.get(target);
          if (
            previous &&
            Math.abs(previous.left - current.left) <= 0.5 &&
            Math.abs(previous.top - current.top) <= 0.5
          ) {
            return;
          }
        }
      }
      requestClose("scroll", false);
    };
    const handleResize = () => requestClose("resize", false);
    document.addEventListener("scroll", handleScroll, true);
    window.addEventListener("resize", handleResize);
    return () => {
      document.removeEventListener("scroll", handleScroll, true);
      window.removeEventListener("resize", handleResize);
    };
    // requestClose 只读写 refs；以挂载生命周期绑定。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [variant, contextScopeEl]);

  function handleMenuKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    const menu = menuRef.current;
    if (!menu) return;
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      requestClose("escape", true);
      return;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      event.stopPropagation();
      requestClose("tab", true);
      return;
    }
    if (
      event.key === " " &&
      document.activeElement instanceof HTMLAnchorElement &&
      menu.contains(document.activeElement)
    ) {
      event.preventDefault();
      document.activeElement.click();
      return;
    }
    if (
      event.key !== "ArrowDown" &&
      event.key !== "ArrowUp" &&
      event.key !== "Home" &&
      event.key !== "End"
    ) {
      return;
    }
    const enabled = enabledMenuItems(menu);
    event.preventDefault();
    if (enabled.length === 0) return;
    const active =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const index = active ? enabled.indexOf(active) : -1;
    let next: HTMLElement | undefined;
    if (event.key === "ArrowDown") {
      next = enabled[index < 0 ? 0 : (index + 1) % enabled.length];
    } else if (event.key === "ArrowUp") {
      next = enabled[index <= 0 ? enabled.length - 1 : index - 1];
    } else if (event.key === "Home") {
      next = enabled[0];
    } else {
      next = enabled[enabled.length - 1];
    }
    next?.focus({ preventScroll: true });
  }

  function renderItem(item: RowActionItem) {
    const extra = item.data ?? {};
    const disabled = Boolean(item.disabled);
    const title =
      item.title ?? (disabled ? item.disabledReason : undefined);
    const content = (
      <>
        <span className="row-action-icon" aria-hidden="true">
          {item.icon}
        </span>
        <span className="row-action-label">{item.label}</span>
        {disabled && item.disabledReason ? (
          <span className="row-action-hint">{item.disabledReason}</span>
        ) : null}
      </>
    );
    if (item.to && !disabled) {
      return (
        <Link
          key={item.key}
          role="menuitem"
          className={`row-action-item${item.danger ? " is-danger" : ""}`}
          to={item.to}
          state={item.state}
          data-row-action={item.key}
          aria-label={item.ariaLabel}
          title={title}
          {...extra}
          onClick={() => onSelectRef.current(item)}
        >
          {content}
        </Link>
      );
    }
    if (item.href && !disabled) {
      return (
        <a
          key={item.key}
          role="menuitem"
          className={`row-action-item${item.danger ? " is-danger" : ""}`}
          href={item.href}
          target={item.target}
          rel={item.rel}
          data-row-action={item.key}
          aria-label={item.ariaLabel}
          title={title}
          {...extra}
          onClick={() => onSelectRef.current(item)}
        >
          {content}
        </a>
      );
    }
    return (
      <button
        key={item.key}
        type="button"
        role="menuitem"
        className={`row-action-item${item.danger ? " is-danger" : ""}`}
        disabled={disabled}
        aria-disabled={disabled || undefined}
        aria-busy={item.busy || undefined}
        data-row-action={item.key}
        aria-label={item.ariaLabel}
        title={title}
        {...extra}
        onClick={() => {
          if (item.disabled) return;
          onSelectRef.current(item);
        }}
      >
        {content}
      </button>
    );
  }

  const panel = (
    <div
      id={id}
      ref={menuRef}
      className={`popover-panel row-action-menu row-action-menu--${variant}`}
      role="menu"
      aria-label={ariaLabel}
      aria-describedby={variant === "bubble" ? hintId : undefined}
      tabIndex={-1}
      data-row-action-menu=""
      data-variant={variant}
      style={{ visibility: "hidden" }}
      onKeyDown={handleMenuKeyDown}
      onPointerEnter={onPointerEnter}
      onPointerLeave={onPointerLeave}
    >
      {variant === "bubble" ? (
        <span className="popover-arrow row-action-arrow" aria-hidden="true" />
      ) : null}
      <div className="row-action-header" id={hintId}>
        {variant === "context" ? (
          <>
            <Globe2 size={13} aria-hidden="true" />
            <span className="row-action-target" title={targetLabel}>
              {targetLabel}
            </span>
          </>
        ) : (
          <span className="row-action-hint-text">{hint}</span>
        )}
      </div>
      <hr className="row-action-separator" />
      <div className="row-action-list">{items.map(renderItem)}</div>
    </div>
  );

  return createPortal(panel, document.body);
}
