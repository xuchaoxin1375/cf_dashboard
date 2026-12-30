import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import type { ReactNode } from "react";
import { ColumnResizer } from "./ColumnResizer";
import { FillerHeaderCell } from "./TableParts";
import type { TableColumnSpec } from "./table-geometry";
import type { ColumnOrderDragController } from "./useColumnOrderDrag";

export type DataTableColumn<K extends string = string> = TableColumnSpec<K> & {
  sortable?: boolean;
};

type PrefsLike<K extends string> = {
  prefs: { widths: Record<K, number> };
  setWidth(key: K, value: number): void;
};

export type TableSelectionHead = {
  allSelected: boolean;
  partiallySelected?: boolean;
  disabled?: boolean;
  disabledReason?: string;
  busy?: boolean;
  onToggleAll?: () => void;
  /** 含“本页”与数量的可访问名称：“选择本页全部 N 个对象”/“取消本页已选 N 个对象”。 */
  label: string;
};

/** 三张主数据表共用的表头：选择列、排序、列宽把手、列序拖动与操作列。 */
export function DataTableHead<K extends string>({
  columns,
  sortKey = null,
  sortDesc = false,
  onSort,
  prefs,
  onPreviewWidth,
  onAutoFitColumn,
  drag,
  selection,
  actionLabel = "操作",
  showActionColumn = true,
  interactive = true,
}: {
  columns: readonly DataTableColumn<K>[];
  sortKey?: K | null;
  sortDesc?: boolean;
  onSort?: (key: K) => void;
  prefs?: PrefsLike<K>;
  onPreviewWidth?: (key: K, width: number) => void;
  onAutoFitColumn?: (key: K) => void;
  drag?: ColumnOrderDragController<K>;
  selection?: TableSelectionHead;
  actionLabel?: ReactNode;
  /** 是否渲染粘性操作列；弹窗内无行操作的表格可关闭，填充列仍保留。 */
  showActionColumn?: boolean;
  interactive?: boolean;
}) {
  return (
    <thead>
      <tr>
        {selection && (
          <th scope="col" className="check-cell">
            <label
              className="checkbox-hit"
              title={selection.disabled ? selection.disabledReason : undefined}
            >
              <input
                type="checkbox"
                checked={selection.allSelected}
                disabled={selection.disabled || !selection.onToggleAll}
                aria-busy={selection.busy || undefined}
                ref={(element) => {
                  if (element) {
                    element.indeterminate = Boolean(selection.partiallySelected);
                  }
                }}
                onChange={() => selection.onToggleAll?.()}
                aria-label={selection.label}
              />
            </label>
          </th>
        )}
        {columns.map((column, index) => {
          const sortable = interactive && Boolean(onSort && column.sortable);
          const active = Boolean(sortable && sortKey === column.key);
          const dragProps = interactive && drag ? drag.getHeaderProps(column.key) : {};
          return (
            <th
              key={column.key}
              scope="col"
              className={column.align ? `align-${column.align}` : undefined}
              aria-sort={
                sortable
                  ? active
                    ? sortDesc
                      ? "descending"
                      : "ascending"
                    : "none"
                  : undefined
              }
              {...dragProps}
            >
              {sortable ? (
                <button
                  type="button"
                  className={active ? "th-sort active" : "th-sort"}
                  onClick={(event) => {
                    event.stopPropagation();
                    onSort?.(column.key);
                  }}
                >
                  <span className="th-label" title={column.label}>
                    {column.label}
                  </span>
                  {active ? (
                    sortDesc ? (
                      <ArrowDown size={13} aria-hidden="true" />
                    ) : (
                      <ArrowUp size={13} aria-hidden="true" />
                    )
                  ) : (
                    <ArrowUpDown
                      size={13}
                      className="muted-icon"
                      aria-hidden="true"
                    />
                  )}
                </button>
              ) : (
                <span className="th-label" title={column.label}>
                  {column.label}
                </span>
              )}
              {interactive && prefs && (
                <ColumnResizer
                  column={column.key}
                  label={column.label}
                  width={prefs.prefs.widths[column.key] ?? column.width}
                  min={column.min}
                  max={column.max}
                  defaultWidth={column.width}
                  onChange={(next) => prefs.setWidth(column.key, next)}
                  onPreview={
                    onPreviewWidth
                      ? (next) => onPreviewWidth(column.key, next)
                      : undefined
                  }
                  onAutoFit={
                    onAutoFitColumn
                      ? () => onAutoFitColumn(column.key)
                      : undefined
                  }
                  isLast={index === columns.length - 1}
                />
              )}
            </th>
          );
        })}
        <FillerHeaderCell />
        {showActionColumn && (
          <th scope="col" className="sticky-action zones-actions-head">
            {actionLabel}
          </th>
        )}
      </tr>
    </thead>
  );
}
