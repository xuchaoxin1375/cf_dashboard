import { useCallback, useRef } from "react";
import { tableMinWidth, type TableColumnSpec } from "./table-geometry";

/**
 * 列宽拖动即时预览：直接改 <col> 宽度与表格 min-width，不触发 React 渲染；
 * 配合 ColumnResizer 的 onPreview，松手时才通过 onChange 提交到偏好状态与存储。
 */
export function useColumnWidthPreview<K extends string>({
  columns,
  widths,
  fixedWidth,
}: {
  columns: readonly TableColumnSpec<K>[];
  widths: Record<K, number>;
  fixedWidth: number;
}) {
  const tableRef = useRef<HTMLTableElement | null>(null);

  const preview = useCallback(
    (key: K, width: number) => {
      const table = tableRef.current;
      if (!table) return;
      const cols = table.querySelectorAll<HTMLTableColElement>(
        "colgroup col[data-column-key]",
      );
      const target = Array.from(cols).find(
        (col) => col.dataset.columnKey === key,
      );
      if (!target) return;
      const value = Math.round(width);
      target.style.width = `${value}px`;
      const nextWidths = { ...widths, [key]: value } as Record<K, number>;
      table.style.minWidth = `${tableMinWidth(columns, nextWidths, fixedWidth)}px`;
    },
    [columns, fixedWidth, widths],
  );

  return { tableRef, preview };
}
