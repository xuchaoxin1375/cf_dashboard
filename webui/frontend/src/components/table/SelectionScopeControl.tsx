import {
  ArrowRightLeft,
  Check,
  ListChecks,
  ListFilter,
  Loader2,
} from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { AnchoredPopover, type PopoverDismissReason } from "./AnchoredPopover";
import {
  normalizeSelectionSummary,
  type SelectionScopeAction,
  type SelectionSummary,
} from "./selection";

function actionIcon(key: SelectionScopeAction["key"]) {
  if (key === "toggle-filtered") return <Check size={16} aria-hidden="true" />;
  if (key === "only-filtered") return <ListFilter size={16} aria-hidden="true" />;
  return <ArrowRightLeft size={16} aria-hidden="true" />;
}

function focusableAfter(
  anchor: HTMLElement | null,
  backward: boolean,
): HTMLElement | null {
  if (!anchor) return null;
  const selector =
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  const candidates = Array.from(
    document.querySelectorAll<HTMLElement>(selector),
  ).filter(
    (element) =>
      element.getClientRects().length > 0 &&
      getComputedStyle(element).visibility !== "hidden",
  );
  const index = candidates.indexOf(anchor);
  if (index < 0) return null;
  if (backward) {
    return candidates[index - 1] ?? null;
  }
  return candidates[index + 1] ?? null;
}

/**
 * 主数据表共享“选择范围”入口与菜单：
 * - 触发按钮常驻工具栏（或由更多操作弹窗退出后锚定“更多”按钮打开同一菜单）；
 * - 受控锚定 role="menu" 非模态菜单，复用 AnchoredPopover 的 portal/翻转/夹取；
 * - 禁用项保留 aria-disabled 与可见原因，不关闭菜单；键盘方向键包含禁用项；
 * - Esc/执行动作后关闭并回焦触发按钮，点外/Tab/焦点移出关闭不抢焦点。
 */
export function SelectionScopeControl({
  summary,
  actions,
  open: controlledOpen,
  onOpenChange,
  className = "button ghost",
  hideTrigger = false,
  anchorRef,
  triggerRef,
  restoreFocusRef,
  busy = false,
  busyText = "正在读取当前筛选结果…",
  error,
}: {
  summary: SelectionSummary;
  actions: readonly SelectionScopeAction[];
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  className?: string;
  hideTrigger?: boolean;
  anchorRef?: RefObject<HTMLElement | null>;
  triggerRef?: RefObject<HTMLButtonElement | null>;
  restoreFocusRef?: RefObject<HTMLElement | null>;
  busy?: boolean;
  busyText?: string;
  error?: string | null;
}) {
  const menuId = useId();
  const [uncontrolledOpen, setUncontrolledOpen] = useState(false);
  const open = controlledOpen ?? uncontrolledOpen;
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelContentRef = useRef<HTMLDivElement>(null);
  const itemRefs = useRef(new Map<string, HTMLButtonElement>());

  function setOpen(next: boolean) {
    if (controlledOpen === undefined) setUncontrolledOpen(next);
    onOpenChange?.(next);
  }

  function focusTarget(): HTMLElement | null {
    return (
      restoreFocusRef?.current ??
      triggerRef?.current ??
      buttonRef.current ??
      anchorRef?.current ??
      null
    );
  }

  function closeMenu(restoreFocus: boolean) {
    if (restoreFocus) focusTarget()?.focus({ preventScroll: true });
    setOpen(false);
  }

  function orderedItems(): HTMLButtonElement[] {
    return actions
      .map((action) => itemRefs.current.get(action.key))
      .filter((item): item is HTMLButtonElement => Boolean(item));
  }

  // 打开后聚焦首个可用项；全部禁用时聚焦首项。短视口下确保焦点项可见。
  useEffect(() => {
    if (!open) return;
    const items = orderedItems();
    const target =
      items.find((item) => item.getAttribute("aria-disabled") !== "true") ??
      items[0];
    target?.focus();
    target?.scrollIntoView({ block: "nearest" });
    // 只在开合变化时初始化焦点，菜单打开期间计数/忙态刷新不抢焦点。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // 焦点移出菜单与触发元素时自然关闭，不抢焦点。
  useEffect(() => {
    if (!open) return;
    function handleFocusIn(event: FocusEvent) {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (panelContentRef.current?.contains(target)) return;
      const anchor = focusTarget();
      if (anchor?.contains(target)) return;
      closeMenu(false);
    }
    document.addEventListener("focusin", handleFocusIn);
    return () => document.removeEventListener("focusin", handleFocusIn);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  function handleDismiss(reason: PopoverDismissReason) {
    closeMenu(reason === "escape");
  }

  function handleTriggerClick() {
    if (open) {
      closeMenu(false);
      return;
    }
    setOpen(true);
  }

  function handlePanelKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key === "Tab") {
      event.preventDefault();
      const anchor = focusTarget();
      const next = focusableAfter(anchor, event.shiftKey);
      closeMenu(false);
      if (next) {
        window.requestAnimationFrame(() => {
          next.focus({ preventScroll: true });
        });
      }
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
    const items = orderedItems();
    if (!items.length) return;
    event.preventDefault();
    const active =
      document.activeElement instanceof HTMLButtonElement
        ? document.activeElement
        : null;
    const index = active ? items.indexOf(active) : -1;
    let next: HTMLButtonElement | undefined;
    if (event.key === "ArrowDown") {
      next = items[index < 0 ? 0 : (index + 1) % items.length];
    } else if (event.key === "ArrowUp") {
      next = items[index <= 0 ? items.length - 1 : index - 1];
    } else if (event.key === "Home") {
      next = items[0];
    } else {
      next = items[items.length - 1];
    }
    next?.focus();
    next?.scrollIntoView({ block: "nearest" });
  }

  if (hideTrigger && !open) return null;

  const displaySummary = normalizeSelectionSummary(summary);

  const trigger = !hideTrigger ? (
    <button
      ref={(node) => {
        buttonRef.current = node;
        if (triggerRef) triggerRef.current = node;
      }}
      type="button"
      className={`${className} selection-scope-trigger`}
      aria-haspopup="menu"
      aria-expanded={open}
      aria-controls={open ? menuId : undefined}
      aria-label="选择范围"
      aria-busy={busy || undefined}
      title="选择范围：本页、当前筛选结果与已选集合"
      data-selection-scope-trigger
      onClick={handleTriggerClick}
    >
      {busy ? (
        <Loader2 size={14} className="spin" aria-hidden="true" />
      ) : (
        <ListChecks size={14} aria-hidden="true" />
      )}
      <span>选择范围</span>
    </button>
  ) : null;

  const menu = open ? (
    <AnchoredPopover
      id={menuId}
      anchorRef={anchorRef ?? buttonRef}
      maxWidth={360}
      className="selection-scope-popover"
      role="menu"
      label="选择范围"
      onDismiss={handleDismiss}
      onKeyDown={handlePanelKeyDown}
    >
      <div
        className="selection-scope-menu"
        ref={panelContentRef}
        data-selection-scope-menu=""
      >
        <div className="selection-scope-head" role="presentation">
          <span className="selection-scope-title">选择范围</span>
          <span className="selection-scope-counts" data-selection-scope-counts>
            已选 {displaySummary.total} · 当前筛选内{" "}
            {displaySummary.filteredSelected} · 筛选外{" "}
            {displaySummary.outsideSelected}
          </span>
        </div>
        {busy ? (
          <div className="selection-scope-status" role="status" aria-live="polite">
            <Loader2 size={13} className="spin" aria-hidden="true" />
            <span>{busyText}</span>
          </div>
        ) : null}
        {error ? (
          <div className="selection-scope-error" role="alert">
            {error}
          </div>
        ) : null}
        <div
          className="selection-scope-list"
          role="group"
          aria-label="选择操作"
        >
          {actions.map((action) => (
            <button
              key={action.key}
              ref={(node) => {
                if (node) itemRefs.current.set(action.key, node);
                else itemRefs.current.delete(action.key);
              }}
              type="button"
              role="menuitem"
              className={`selection-scope-item${
                action.disabled ? " is-disabled" : ""
              }`}
              aria-disabled={action.disabled ? "true" : undefined}
              data-selection-scope-action={action.key}
              onClick={(event) => {
                if (action.disabled) {
                  event.preventDefault();
                  return;
                }
                closeMenu(true);
                action.onSelect();
              }}
            >
              <span className="selection-scope-item-icon" aria-hidden="true">
                {actionIcon(action.key)}
              </span>
              <span className="selection-scope-item-copy">
                <span className="selection-scope-item-label">
                  {action.label}
                </span>
                {action.disabled ? (
                  action.reason ? (
                    <span className="selection-scope-item-reason">
                      {action.reason}
                    </span>
                  ) : null
                ) : action.description ? (
                  <span className="selection-scope-item-desc">
                    {action.description}
                  </span>
                ) : null}
              </span>
            </button>
          ))}
        </div>
      </div>
    </AnchoredPopover>
  ) : null;

  return (
    <>
      {trigger}
      {menu}
    </>
  );
}
