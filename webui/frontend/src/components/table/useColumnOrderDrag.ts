import {
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

const DRAG_THRESHOLD_PX = 5;
const EDGE_SCROLL_PX = 36;
const EDGE_SCROLL_STEP_PX = 14;

export type ColumnDropEdge = "before" | "after";

export interface ColumnDropTarget<K extends string> {
  key: K;
  edge: ColumnDropEdge;
}

export interface ColumnHeaderDragProps<K extends string> {
  "data-column-key": K;
  "data-column-dragging"?: "true";
  "data-column-drop"?: ColumnDropEdge;
  onPointerDown: (event: ReactPointerEvent<HTMLTableCellElement>) => void;
  onClickCapture: (event: ReactMouseEvent<HTMLTableCellElement>) => void;
}

export interface ColumnOrderDragController<K extends string> {
  draggingKey: K | null;
  dropTarget: ColumnDropTarget<K> | null;
  getHeaderProps: (key: K) => ColumnHeaderDragProps<K>;
  liveMessage: string;
}

interface PendingDrag<K extends string> {
  key: K;
  pointerId: number;
  startX: number;
  th: HTMLTableCellElement;
  active: boolean;
  dropTarget: ColumnDropTarget<K> | null;
}

/**
 * 表头整格拖动调整数据列顺序：
 * - 按下后横向移动超过阈值才进入拖动，避免误触表头排序；
 * - 列宽把手、排序按钮、帮助/筛选按钮与表单控件不参与拖动；
 * - 拖动结束抑制一次误触 click；触屏不启用表头拖动（使用显示选项顺序列表）。
 */
export function useColumnOrderDrag<K extends string>({
  getLabel,
  onMove,
}: {
  getLabel: (key: K) => string;
  onMove: (key: K, targetKey: K, edge: ColumnDropEdge) => void;
}): ColumnOrderDragController<K> {
  const [draggingKey, setDraggingKey] = useState<K | null>(null);
  const [dropTarget, setDropTarget] = useState<ColumnDropTarget<K> | null>(null);
  const [liveMessage, setLiveMessage] = useState("");
  const pendingRef = useRef<PendingDrag<K> | null>(null);
  const suppressClickRef = useRef(false);
  const removeListenersRef = useRef<(() => void) | null>(null);
  const getLabelRef = useRef(getLabel);
  getLabelRef.current = getLabel;
  const onMoveRef = useRef(onMove);
  onMoveRef.current = onMove;

  const clearActiveDrag = useCallback((commit: boolean) => {
    const pending = pendingRef.current;
    if (!pending) return;
    pendingRef.current = null;
    removeListenersRef.current?.();
    removeListenersRef.current = null;
    document.body.classList.remove("col-reordering");
    if (pending.active) {
      suppressClickRef.current = true;
      window.setTimeout(() => {
        suppressClickRef.current = false;
      }, 0);
      const target = pending.dropTarget;
      if (commit && target && target.key !== pending.key) {
        const sourceLabel = getLabelRef.current(pending.key);
        const targetLabel = getLabelRef.current(target.key);
        onMoveRef.current(pending.key, target.key, target.edge);
        setLiveMessage(
          `已将“${sourceLabel}”列移动到“${targetLabel}”列${target.edge === "before" ? "之前" : "之后"}`,
        );
      }
    }
    setDraggingKey(null);
    setDropTarget(null);
  }, []);

  const updateDropTarget = useCallback((clientX: number) => {
    const pending = pendingRef.current;
    if (!pending?.active) return;
    const table = pending.th.closest("table");
    if (!table) return;
    const headers = Array.from(
      table.querySelectorAll<HTMLTableCellElement>("thead th[data-column-key]"),
    );
    const first = headers[0];
    const last = headers[headers.length - 1];
    if (!first || !last) return;

    const keyOf = (header: HTMLTableCellElement): K | null => {
      const value = header.dataset.columnKey;
      return value ? (value as K) : null;
    };

    let nextTarget: ColumnDropTarget<K> | null = null;
    const matched = headers.find((header) => {
      const rect = header.getBoundingClientRect();
      return clientX >= rect.left && clientX <= rect.right;
    });
    if (matched) {
      const key = keyOf(matched);
      if (key) {
        const rect = matched.getBoundingClientRect();
        nextTarget = {
          key,
          edge: clientX < rect.left + rect.width / 2 ? "before" : "after",
        };
      }
    } else if (clientX < first.getBoundingClientRect().left) {
      const key = keyOf(first);
      if (key) nextTarget = { key, edge: "before" };
    } else if (clientX > last.getBoundingClientRect().right) {
      const key = keyOf(last);
      if (key) nextTarget = { key, edge: "after" };
    } else {
      let nearest = first;
      let nearestDistance = Number.POSITIVE_INFINITY;
      for (const header of headers) {
        const rect = header.getBoundingClientRect();
        const distance = Math.abs(clientX - (rect.left + rect.width / 2));
        if (distance < nearestDistance) {
          nearest = header;
          nearestDistance = distance;
        }
      }
      const key = keyOf(nearest);
      if (key) {
        const rect = nearest.getBoundingClientRect();
        nextTarget = {
          key,
          edge: clientX < rect.left + rect.width / 2 ? "before" : "after",
        };
      }
    }

    if (nextTarget && nextTarget.key === pending.key) nextTarget = null;
    if (nextTarget) {
      const currentKeys = headers
        .map(keyOf)
        .filter((item): item is K => item !== null && item !== pending.key);
      if (currentKeys.length === headers.length - 1) {
        const targetIndex = currentKeys.indexOf(nextTarget.key);
        if (targetIndex >= 0) {
          const simulated = [...currentKeys];
          simulated.splice(
            nextTarget.edge === "before" ? targetIndex : targetIndex + 1,
            0,
            pending.key,
          );
          const currentOrder = headers.map(keyOf);
          if (
            simulated.length === currentOrder.length &&
            simulated.every((item, index) => item === currentOrder[index])
          ) {
            nextTarget = null;
          }
        }
      }
    }
    if (!nextTarget) {
      pending.dropTarget = null;
      setDropTarget((current) => (current === null ? current : null));
      return;
    }
    const target = nextTarget;
    pending.dropTarget = target;
    setDropTarget((current) =>
      current?.key === target.key && current.edge === target.edge ? current : target,
    );
  }, []);

  const startDrag = useCallback(
    (key: K, event: ReactPointerEvent<HTMLTableCellElement>) => {
      if (event.button !== 0 || event.pointerType === "touch" || pendingRef.current) return;
      const target = event.target;
      if (
        target instanceof Element &&
        target.closest(
          ".col-resizer, .th-info, .th-filter, .th-sort, button, a, input, select, textarea, label",
        )
      ) {
        return;
      }
      const th = event.currentTarget;
      const pointerId = event.pointerId;
      pendingRef.current = {
        key,
        pointerId,
        startX: event.clientX,
        th,
        active: false,
        dropTarget: null,
      };

      const onPointerMove = (nativeEvent: PointerEvent) => {
        if (nativeEvent.pointerId !== pointerId) return;
        const pending = pendingRef.current;
        if (!pending) return;
        if (!pending.active) {
          if (Math.abs(nativeEvent.clientX - pending.startX) < DRAG_THRESHOLD_PX) return;
          pending.active = true;
          document.body.classList.add("col-reordering");
          try {
            pending.th.setPointerCapture(pointerId);
          } catch {
            /* capture is best-effort; window listeners keep the drag alive */
          }
          setDraggingKey(pending.key);
        }
        nativeEvent.preventDefault();
        const scroller = pending.th.closest(".table-wrap, .table-scroll");
        if (scroller) {
          const rect = scroller.getBoundingClientRect();
          if (nativeEvent.clientX < rect.left + EDGE_SCROLL_PX) {
            scroller.scrollLeft -= EDGE_SCROLL_STEP_PX;
          } else if (nativeEvent.clientX > rect.right - EDGE_SCROLL_PX) {
            scroller.scrollLeft += EDGE_SCROLL_STEP_PX;
          }
        }
        updateDropTarget(nativeEvent.clientX);
      };
      const onPointerUp = (nativeEvent: PointerEvent) => {
        if (nativeEvent.pointerId !== pointerId) return;
        clearActiveDrag(true);
      };
      const onPointerCancel = (nativeEvent: PointerEvent) => {
        if (nativeEvent.pointerId !== pointerId) return;
        clearActiveDrag(false);
      };
      const onKeyDown = (nativeEvent: KeyboardEvent) => {
        if (nativeEvent.key !== "Escape" || !pendingRef.current?.active) return;
        nativeEvent.preventDefault();
        clearActiveDrag(false);
      };
      const onBlur = () => clearActiveDrag(false);
      const removeListeners = () => {
        window.removeEventListener("pointermove", onPointerMove);
        window.removeEventListener("pointerup", onPointerUp);
        window.removeEventListener("pointercancel", onPointerCancel);
        window.removeEventListener("keydown", onKeyDown);
        window.removeEventListener("blur", onBlur);
        removeListenersRef.current = null;
      };
      removeListenersRef.current = removeListeners;
      window.addEventListener("pointermove", onPointerMove, { passive: false });
      window.addEventListener("pointerup", onPointerUp);
      window.addEventListener("pointercancel", onPointerCancel);
      window.addEventListener("keydown", onKeyDown);
      window.addEventListener("blur", onBlur);
    },
    [clearActiveDrag, updateDropTarget],
  );

  useEffect(
    () => () => {
      pendingRef.current = null;
      removeListenersRef.current?.();
      removeListenersRef.current = null;
      document.body.classList.remove("col-reordering");
    },
    [],
  );

  const getHeaderProps = useCallback(
    (key: K): ColumnHeaderDragProps<K> => ({
      "data-column-key": key,
      "data-column-dragging": draggingKey === key ? "true" : undefined,
      "data-column-drop": dropTarget?.key === key ? dropTarget.edge : undefined,
      onPointerDown: (event) => startDrag(key, event),
      onClickCapture: (event) => {
        if (!suppressClickRef.current) return;
        suppressClickRef.current = false;
        event.preventDefault();
        event.stopPropagation();
      },
    }),
    [draggingKey, dropTarget, startDrag],
  );

  return { draggingKey, dropTarget, getHeaderProps, liveMessage };
}
