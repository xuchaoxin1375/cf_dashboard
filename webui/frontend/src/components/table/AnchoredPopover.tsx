import {
  type KeyboardEventHandler,
  type ReactNode,
  useEffect,
  useRef,
} from "react";
import { createPortal } from "react-dom";
import { useAnchoredPopover } from "./useAnchoredPopover";

type AnchoredTarget = { readonly current: HTMLElement | null };

export type PopoverDismissReason = "escape" | "outside";

/** 共享的非模态锚定气泡外壳：.popover-panel + .popover-arrow，渲染到 body 避免被表卡裁切。 */
export function AnchoredPopover({
  id,
  anchorRef,
  fallbackAnchorRef,
  maxWidth,
  className,
  label,
  labelledBy,
  role = "dialog",
  onKeyDown,
  tabIndex,
  onDismiss,
  blockDismiss,
  elevated = false,
  children,
}: {
  id?: string;
  anchorRef?: AnchoredTarget;
  fallbackAnchorRef?: AnchoredTarget;
  maxWidth: number;
  className?: string;
  label?: string;
  labelledBy?: string;
  /** 默认 dialog；工具栏选择范围菜单用 menu，禁用原因气泡用 tooltip。 */
  role?: "dialog" | "menu" | "tooltip";
  onKeyDown?: KeyboardEventHandler<HTMLDivElement>;
  tabIndex?: number;
  onDismiss?: (reason: PopoverDismissReason) => void;
  blockDismiss?: () => boolean;
  /** 在域名详情弹窗等模态层内使用时提升层级，使气泡位于弹窗之上。 */
  elevated?: boolean;
  children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  useAnchoredPopover({
    panelRef,
    anchorRef,
    fallbackAnchorRef,
    maxWidth,
  });
  const onDismissRef = useRef(onDismiss);
  onDismissRef.current = onDismiss;
  const blockDismissRef = useRef(blockDismiss);
  blockDismissRef.current = blockDismiss;

  useEffect(() => {
    const handlePointerDown = (event: PointerEvent) => {
      const dismiss = onDismissRef.current;
      const panel = panelRef.current;
      if (!dismiss || !panel) return;
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (panel.contains(target)) return;
      const anchor = anchorRef?.current ?? fallbackAnchorRef?.current ?? null;
      if (anchor?.contains(target)) return;
      if (blockDismissRef.current?.()) return;
      dismiss("outside");
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) return;
      const panel = panelRef.current;
      if (!panel) return;
      const activeDialog = document.activeElement?.closest("dialog[open]");
      if (activeDialog && !activeDialog.contains(panel)) return;
      onDismissRef.current?.("escape");
    };
    document.addEventListener("pointerdown", handlePointerDown, true);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown, true);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [anchorRef, fallbackAnchorRef]);

  const panel = (
    <div
      id={id}
      ref={panelRef}
      className={`popover-panel${elevated ? " popover-elevated" : ""}${
        className ? ` ${className}` : ""
      }`}
      role={role}
      aria-label={labelledBy ? undefined : label || undefined}
      aria-labelledby={labelledBy}
      tabIndex={tabIndex}
      onKeyDown={onKeyDown}
    >
      <span className="popover-arrow" aria-hidden="true" />
      {children}
    </div>
  );

  return createPortal(panel, document.body);
}
