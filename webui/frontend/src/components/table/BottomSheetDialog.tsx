import { X } from "lucide-react";
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
} from "react";

export type BottomSheetCloseReason = "close" | "escape" | "outside";

/**
 * 原生 <dialog> 模态底部弹窗外壳：
 * - showModal 提供顶部层、背景 inert、焦点圈定与 Esc；
 * - 打开时聚焦 initialFocusRef 或弹窗容器，卸载时恢复先前焦点；
 * - closing 为 true 时保持挂载并播放退出动画，动画结束或 240ms 兜底后调用 onExited。
 */
export function BottomSheetDialog({
  id,
  title,
  closeLabel = "关闭弹窗",
  className,
  initialFocusRef,
  footer,
  onClose,
  closing = false,
  onExited,
  dataAttributes,
  children,
}: {
  id?: string;
  title: string;
  closeLabel?: string;
  className?: string;
  initialFocusRef?: RefObject<HTMLElement | null>;
  footer?: ReactNode;
  onClose: (reason: BottomSheetCloseReason) => void;
  closing?: boolean;
  onExited?: () => void;
  /** 供复用弹窗补充语义 data-* 属性（如摘要对象类型与标识）。 */
  dataAttributes?: Record<string, string | undefined>;
  children: ReactNode;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const escapeHandledRef = useRef(false);
  const closingRef = useRef(closing);
  closingRef.current = closing;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;

  function requestEscapeClose() {
    if (closingRef.current || escapeHandledRef.current) return;
    escapeHandledRef.current = true;
    window.setTimeout(() => {
      escapeHandledRef.current = false;
    }, 0);
    onCloseRef.current("escape");
  }

  useLayoutEffect(() => {
    if (!closing) return;
    const dialog = dialogRef.current;
    if (!dialog) return;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      onExitedRef.current?.();
    };
    const handleAnimationEnd = (event: AnimationEvent) => {
      if (event.target !== dialog) return;
      if (event.animationName === "table-sheet-down") finish();
    };
    dialog.addEventListener("animationend", handleAnimationEnd);
    const timer = window.setTimeout(finish, 240);
    return () => {
      window.clearTimeout(timer);
      dialog.removeEventListener("animationend", handleAnimationEnd);
    };
  }, [closing]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const active = document.activeElement;
    previousFocusRef.current =
      active instanceof HTMLElement && active !== document.body ? active : null;
    if (!dialog.open) dialog.showModal();
    const focusTarget = initialFocusRef?.current ?? dialog;
    focusTarget.focus({ preventScroll: true });
    return () => {
      if (dialog.open) dialog.close();
      const previous = previousFocusRef.current;
      previousFocusRef.current = null;
      if (previous?.isConnected) previous.focus({ preventScroll: true });
    };
  }, [initialFocusRef]);

  return (
    <dialog
      ref={dialogRef}
      id={id}
      className={className ? `table-sheet ${className}` : "table-sheet"}
      data-state={closing ? "closing" : "open"}
      {...dataAttributes}
      aria-labelledby={titleId}
      aria-modal="true"
      tabIndex={-1}
      onCancel={(event) => {
        event.preventDefault();
        requestEscapeClose();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          requestEscapeClose();
          return;
        }
        if (event.key !== "Tab") return;
        const dialog = dialogRef.current;
        if (!dialog) return;
        const items = Array.from(
          dialog.querySelectorAll<HTMLElement>(
            'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          ),
        ).filter(
          (element) =>
            element.getClientRects().length > 0 &&
            getComputedStyle(element).visibility !== "hidden",
        );
        if (!items.length) {
          event.preventDefault();
          dialog.focus({ preventScroll: true });
          return;
        }
        const first = items[0];
        const last = items[items.length - 1];
        const active = document.activeElement;
        if (event.shiftKey) {
          if (
            active === first ||
            active === dialog ||
            !(active instanceof Node) ||
            !dialog.contains(active)
          ) {
            event.preventDefault();
            last.focus({ preventScroll: true });
          }
        } else if (
          active === last ||
          !(active instanceof Node) ||
          !dialog.contains(active)
        ) {
          event.preventDefault();
          first.focus({ preventScroll: true });
        }
      }}
      onClick={(event) => {
        if (closingRef.current || event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (
          event.clientX < rect.left ||
          event.clientX > rect.right ||
          event.clientY < rect.top ||
          event.clientY > rect.bottom
        ) {
          onCloseRef.current("outside");
        }
      }}
    >
      <div className="table-sheet-handle-wrap" aria-hidden="true">
        <span className="table-sheet-handle" />
      </div>
      <div className="table-sheet-header">
        <h2 id={titleId}>{title}</h2>
        <button
          className="icon-button table-sheet-close"
          type="button"
          aria-label={closeLabel}
          title={closeLabel}
          onClick={() => {
            if (!closingRef.current) onCloseRef.current("close");
          }}
        >
          <X size={17} aria-hidden="true" />
        </button>
      </div>
      <div className="table-sheet-body">{children}</div>
      {footer ? <div className="table-sheet-footer">{footer}</div> : null}
    </dialog>
  );
}
