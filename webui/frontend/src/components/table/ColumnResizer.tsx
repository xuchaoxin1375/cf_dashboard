import {
  type KeyboardEvent,
  type PointerEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

export interface ColumnResizerProps {
  column: string;
  label: string;
  width: number;
  min: number;
  max: number;
  defaultWidth: number;
  onChange: (width: number) => void;
  /** 最后一个数据列不画常驻分隔线，但保留拖动热区和悬停提示。 */
  isLast?: boolean;
}

export function ColumnResizer({
  column,
  label,
  width,
  min,
  max,
  defaultWidth,
  onChange,
  isLast,
}: ColumnResizerProps) {
  const drag = useRef<{ x: number; width: number } | null>(null);
  const [active, setActive] = useState(false);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const finish = useCallback((restore: boolean) => {
    const started = drag.current;
    if (!started) return;
    drag.current = null;
    setActive(false);
    if (restore) onChangeRef.current(started.width);
  }, []);

  useEffect(() => {
    if (!active) return;
    document.body.classList.add("col-resizing");
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape" || !drag.current) return;
      event.preventDefault();
      event.stopPropagation();
      finish(true);
    };
    const onBlur = () => finish(true);
    const onVisibility = () => {
      if (document.hidden) finish(true);
    };
    window.addEventListener("keydown", onKeyDown, true);
    window.addEventListener("blur", onBlur);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.body.classList.remove("col-resizing");
      window.removeEventListener("keydown", onKeyDown, true);
      window.removeEventListener("blur", onBlur);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [active, finish]);

  function onPointerDown(event: PointerEvent<HTMLSpanElement>) {
    if (event.button !== 0) return;
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, width };
    setActive(true);
  }

  function onPointerMove(event: PointerEvent<HTMLSpanElement>) {
    if (!drag.current) return;
    onChangeRef.current(drag.current.width + event.clientX - drag.current.x);
  }

  function onPointerUp() {
    if (!drag.current) return;
    finish(false);
  }

  function onPointerCancel() {
    if (!drag.current) return;
    finish(true);
  }

  function onLostPointerCapture() {
    if (!drag.current) return;
    finish(true);
  }

  function onKeyDown(event: KeyboardEvent<HTMLSpanElement>) {
    if (event.key === "Escape" && drag.current) {
      event.preventDefault();
      event.stopPropagation();
      finish(true);
      return;
    }
    if (drag.current) return;
    const step = event.shiftKey ? 32 : 8;
    let next = width;
    if (event.key === "ArrowLeft") next -= step;
    else if (event.key === "ArrowRight") next += step;
    else if (event.key === "Home") next = min;
    else if (event.key === "End") next = max;
    else if (event.key === "Enter") next = defaultWidth;
    else return;
    event.preventDefault();
    event.stopPropagation();
    onChangeRef.current(next);
  }

  return (
    <span
      className={isLast ? "col-resizer is-last" : "col-resizer"}
      role="separator"
      aria-orientation="vertical"
      aria-label={`调整${label}列宽`}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={Math.round(width)}
      aria-valuetext={`${Math.round(width)} 像素`}
      tabIndex={0}
      data-column={column}
      data-active={active || undefined}
      title={`拖动调整${label}列宽；双击或按 Enter 恢复默认；方向键 8px，Shift 32px，Home 最小，End 最大，Esc 取消拖动`}
      onClick={(event) => event.stopPropagation()}
      onDoubleClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        onChangeRef.current(defaultWidth);
      }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerCancel}
      onLostPointerCapture={onLostPointerCapture}
      onKeyDown={onKeyDown}
    />
  );
}
