import { ChevronRight, SlidersHorizontal } from "lucide-react";
import {
  Children,
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { BottomSheetDialog } from "./BottomSheetDialog";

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

/**
 * 共享的工具栏“更多操作”底部弹窗：触发按钮常驻工具栏单行，点开后在原生 <dialog>
 * 弹窗中集中承载次要操作与附加控制；动作与桌面直接按钮同源，关闭/Esc/点外由
 * BottomSheetDialog 恢复触发按钮焦点。动作项在退出动画与回焦完成后执行。
 *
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
  children?: ReactNode;
}) {
  const sheetId = useId();
  const [mounted, setMounted] = useState(open);
  const openRef = useRef(open);
  openRef.current = open;
  const pendingItemRef = useRef<(() => void) | null>(null);
  const renderSheet = open || mounted;
  const closing = renderSheet && !open;
  const hasChildren = Children.toArray(children).length > 0;

  useEffect(() => {
    if (!open) return;
    pendingItemRef.current = null;
    setMounted(true);
  }, [open]);

  useEffect(() => {
    if (mounted || !pendingItemRef.current) return;
    const action = pendingItemRef.current;
    pendingItemRef.current = null;
    action();
  }, [mounted]);

  if (!showTrigger && !renderSheet) return null;
  if (showTrigger && items.length === 0 && !hasChildren && !renderSheet) {
    return null;
  }

  function handleToggle() {
    if (open) {
      onOpenChange(false);
      return;
    }
    onBeforeOpen?.();
    onOpenChange(true);
  }

  function handleSheetExited() {
    if (openRef.current) return;
    setMounted(false);
  }

  const trigger = showTrigger ? (
    <button
      ref={triggerRef}
      className="button ghost toolbar-more-trigger"
      type="button"
      aria-label={label}
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-controls={open ? sheetId : undefined}
      title={label}
      data-toolbar-more-trigger
      onClick={handleToggle}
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
            {...(item.dataAttribute
              ? { [item.dataAttribute]: "" }
              : {})}
            onClick={() => {
              if (closing || item.disabled) return;
              pendingItemRef.current = item.onSelect;
              onOpenChange(false);
            }}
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
    </BottomSheetDialog>
  ) : null;

  if (!showTrigger) return sheet;

  return (
    <div className={`toolbar-more${className ? ` ${className}` : ""}`}>
      {trigger}
      {sheet}
    </div>
  );
}
