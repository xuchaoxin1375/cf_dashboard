import {
  type ButtonHTMLAttributes,
  type FocusEvent,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { AnchoredPopover } from "./AnchoredPopover";

let activeTooltipCloser: (() => void) | null = null;

export type ReasonTooltipButtonProps = Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "disabled" | "title"
> & {
  /** 原生禁用态；有 disabledReason 时改用可聚焦 aria-disabled + 共享原因气泡。 */
  disabled?: boolean;
  /** 禁用原因；仅 disabled 为真时生效，同一时刻页面只显示一个原因气泡。 */
  disabledReason?: string | null;
  /** 没有自定义原因气泡时保留原生 title（如可用态说明）。 */
  title?: string;
  tooltipClassName?: string;
  [dataAttribute: `data-${string}`]: string | number | boolean | undefined;
};

/**
 * 共享禁用动作按钮：有可读原因时保持可聚焦（aria-disabled），
 * 悬停/聚焦/点击显示锚定 role="tooltip" 气泡，拦截原动作且不重复原生 title。
 */
export function ReasonTooltipButton({
  disabled = false,
  disabledReason,
  title,
  tooltipClassName,
  type = "button",
  onPointerEnter,
  onPointerLeave,
  onFocus,
  onBlur,
  onClick,
  onKeyDown,
  ...rest
}: ReasonTooltipButtonProps) {
  const tooltipId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const openRef = useRef(open);
  openRef.current = open;
  const reasonText = (disabledReason ?? "").trim();
  const reasonMode = disabled && reasonText.length > 0;
  const nativeDisabled = disabled && !reasonMode;
  const canShowReason = reasonMode;

  const closerRef = useRef<() => void>(() => undefined);
  closerRef.current = () => {
    if (openRef.current) setOpen(false);
    if (activeTooltipCloser === closerRef.current) {
      activeTooltipCloser = null;
    }
  };

  useEffect(() => {
    if (!canShowReason && openRef.current) closerRef.current();
  }, [canShowReason]);

  useEffect(
    () => () => {
      if (activeTooltipCloser === closerRef.current) {
        activeTooltipCloser = null;
      }
    },
    [],
  );

  function showTooltip() {
    if (!canShowReason) return;
    if (activeTooltipCloser && activeTooltipCloser !== closerRef.current) {
      activeTooltipCloser();
    }
    activeTooltipCloser = closerRef.current;
    setOpen(true);
  }

  function hideTooltip() {
    if (activeTooltipCloser === closerRef.current) {
      activeTooltipCloser = null;
    }
    if (openRef.current) setOpen(false);
  }

  function handlePointerEnter(event: PointerEvent<HTMLButtonElement>) {
    onPointerEnter?.(event);
    if (event.pointerType === "touch") return;
    showTooltip();
  }

  function handlePointerLeave(event: PointerEvent<HTMLButtonElement>) {
    onPointerLeave?.(event);
    if (document.activeElement !== buttonRef.current) hideTooltip();
  }

  function handleFocus(event: FocusEvent<HTMLButtonElement>) {
    onFocus?.(event);
    showTooltip();
  }

  function handleBlur(event: FocusEvent<HTMLButtonElement>) {
    onBlur?.(event);
    hideTooltip();
  }

  function handleClick(event: MouseEvent<HTMLButtonElement>) {
    if (disabled) {
      event.preventDefault();
      event.stopPropagation();
      if (reasonMode) {
        buttonRef.current?.focus({ preventScroll: true });
        showTooltip();
      }
      return;
    }
    onClick?.(event);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    onKeyDown?.(event);
    if (event.key === "Escape" && openRef.current) {
      event.preventDefault();
      hideTooltip();
      return;
    }
    if (!disabled) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (reasonMode) showTooltip();
    }
  }

  return (
    <>
      <button
        {...rest}
        ref={buttonRef}
        type={type}
        disabled={nativeDisabled}
        aria-disabled={reasonMode ? "true" : rest["aria-disabled"]}
        aria-describedby={reasonMode && open ? tooltipId : rest["aria-describedby"]}
        title={reasonMode ? undefined : title}
        onPointerEnter={handlePointerEnter}
        onPointerLeave={handlePointerLeave}
        onFocus={handleFocus}
        onBlur={handleBlur}
        onClick={handleClick}
        onKeyDown={handleKeyDown}
      />
      {reasonMode && open ? (
        <AnchoredPopover
          id={tooltipId}
          anchorRef={buttonRef}
          maxWidth={320}
          className={`action-reason-tooltip${tooltipClassName ? ` ${tooltipClassName}` : ""}`}
          role="tooltip"
          onDismiss={hideTooltip}
        >
          <span className="action-reason-tooltip-text">{reasonText}</span>
        </AnchoredPopover>
      ) : null}
    </>
  );
}
