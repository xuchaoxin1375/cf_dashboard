import { useRef, type RefObject } from "react";
import { measureTableColumnWidths } from "./column-fit";
import { clampColumnWidth, type TableColumnSpec } from "./table-geometry";

export interface ColumnAutoFitController<K extends string> {
  /** 按当前页内容自适应单列并写入偏好；列未渲染或表格不可见时返回 null。 */
  fitColumn(key: K): number | null;
  /** 按当前页内容自适应所有已渲染列并写入偏好；返回处理的列数。 */
  fitVisible(): number;
}

/**
 * 主数据表共享列宽自适应控制器：基于当前表格 DOM 的自然宽度，
 * 夹取到列配置 min/max 后调用偏好 setWidth 即时提交。
 */
export function useColumnAutoFit<K extends string>({
  tableRef,
  columns,
  setWidth,
}: {
  tableRef: RefObject<HTMLTableElement | null>;
  columns: readonly TableColumnSpec<K>[];
  setWidth: (key: K, width: number) => void;
}): ColumnAutoFitController<K> {
  const columnsRef = useRef(columns);
  columnsRef.current = columns;
  const setWidthRef = useRef(setWidth);
  setWidthRef.current = setWidth;

  function visibleTable(): HTMLTableElement | null {
    const table = tableRef.current;
    if (!table || !table.isConnected || table.getClientRects().length === 0) {
      return null;
    }
    return table;
  }

  function fitColumn(key: K): number | null {
    const table = visibleTable();
    if (!table) return null;
    const column = columnsRef.current.find((item) => item.key === key);
    if (!column) return null;
    const naturalWidths = measureTableColumnWidths(table);
    const natural = naturalWidths[key];
    if (natural === undefined) return null;
    const target = clampColumnWidth(column, natural);
    setWidthRef.current(key, target);
    return target;
  }

  function fitVisible(): number {
    const table = visibleTable();
    if (!table) return 0;
    const naturalWidths = measureTableColumnWidths(table);
    const byKey = new Map(
      columnsRef.current.map((column) => [column.key, column] as const),
    );
    let count = 0;
    for (const [key, natural] of Object.entries(naturalWidths)) {
      const column = byKey.get(key as K);
      if (!column) continue;
      const target = clampColumnWidth(column, natural);
      setWidthRef.current(column.key, target);
      count += 1;
    }
    return count;
  }

  return { fitColumn, fitVisible };
}
