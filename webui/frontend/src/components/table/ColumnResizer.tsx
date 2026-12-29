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
  /**
   * 拖动中的即时预览（可选）：大表可直接改 <col> 与表格 min-width，
   * 避免每帧触发 React 渲染与存储写入；省略时 onChange 即时更新。
   */
  onPreview?: (width: number) => void;
  /** 双击分隔线按当前页内容自适应该列；省略时双击回退为恢复默认宽度。 */
  onAutoFit?: () => void;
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
  onPreview,
  onAutoFit,
  isLast,
}: ColumnResizerProps) {
  const drag = useRef<{ x: number; width: number } | null>(null);
  const lastWidthRef = useRef(width);
  const [active, setActive] = useState(false);
  const onChangeRef = useRef(onChange);
  const onPreviewRef = useRef(onPreview);
  const onAutoFitRef = useRef(onAutoFit);
  onChangeRef.current = onChange;
  onPreviewRef.current = onPreview;
  onAutoFitRef.current = onAutoFit;

  const clamp = useCallback(
    (value: number) => Math.min(max, Math.max(min, Math.round(value))),
    [max, min],
  );

  const finish = useCallback(
    (mode: "commit" | "restore") => {
      const started = drag.current;
      if (!started) return;
      const last = lastWidthRef.current;
      drag.current = null;
      setActive(false);
      if (mode === "restore") {
        if (onPreviewRef.current) onPreviewRef.current(started.width);
        else onChangeRef.current(started.width);
        return;
      }
      if (onPreviewRef.current) onChangeRef.current(last);
    },
    [],
  );

  useEffect(() => {
    if (!active) return;
    document.body.classList.add("col-resizing");
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape" || !drag.current) return;
      event.preventDefault();
      event.stopPropagation();
      finish("restore");
    };
    const onBlur = () => finish("restore");
    const onVisibility = () => {
      if (document.hidden) finish("restore");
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
    lastWidthRef.current = width;
    setActive(true);
  }

  function onPointerMove(event: PointerEvent<HTMLSpanElement>) {
    const started = drag.current;
    if (!started) return;
    const next = clamp(started.width + event.clientX - started.x);
    lastWidthRef.current = next;
    if (onPreviewRef.current) onPreviewRef.current(next);
    else onChangeRef.current(next);
  }

  function onPointerUp() {
    if (!drag.current) return;
    finish("commit");
  }

  function onPointerCancel() {
    if (!drag.current) return;
    finish("restore");
  }

  function onLostPointerCapture() {
    if (!drag.current) return;
    finish("restore");
  }

  function onKeyDown(event: KeyboardEvent<HTMLSpanElement>) {
    if (event.key === "Escape" && drag.current) {
      event.preventDefault();
      event.stopPropagation();
      finish("restore");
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
    onChangeRef.current(clamp(next));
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
      title={`拖动调整${label}列宽；双击按当前页内容自适应；Enter 恢复默认；方向键 8px，Shift 32px，Home 最小，End 最大，Esc 取消拖动`}
      onClick={(event) => event.stopPropagation()}
      onDoubleClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (onAutoFitRef.current) onAutoFitRef.current();
        else onChangeRef.current(clamp(defaultWidth));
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
