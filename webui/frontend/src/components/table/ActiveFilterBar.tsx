import { X } from "lucide-react";
import type { ReactNode } from "react";

export type ActiveFilterChipItem = {
  key: string;
  /** 筛选层标识，供宿主与测试区分状态、搜索、仅看已选等来源。 */
  layer: "search" | "status" | "selection" | "condition" | string;
  /** 完整筛选摘要，用于可访问名与 title。 */
  summary: string;
  /** chip 上显示的短文案，默认与 summary 相同。 */
  display?: string;
  onRemove: () => void;
  /** 提供时 chip 文本为可点击编辑按钮（如条件筛选）。 */
  onEdit?: () => void;
};

/**
 * 表格内统一的生效筛选条：在目标列表上下文内展示每个生效筛选层、
 * 结果摘要、统一清除入口，并允许宿主追加条件筛选 chips。
 * 复用 `.table-chips-row` 与 `.filter-condition-chip` 视觉协议。
 */
export function ActiveFilterBar({
  chips,
  summary,
  onClearAll,
  clearAllLabel = "清除全部筛选",
  ariaLabel = "生效筛选",
  label = "已筛选",
  className,
  children,
}: {
  chips: readonly ActiveFilterChipItem[];
  summary?: ReactNode;
  onClearAll?: () => void;
  clearAllLabel?: string;
  ariaLabel?: string;
  label?: string;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div
      className={`table-chips-row active-filter-bar${
        className ? ` ${className}` : ""
      }`}
      role="region"
      aria-label={ariaLabel}
      data-active-filter-bar
    >
      <span className="filter-bar-label">{label}</span>
      {chips.map((chip) => (
        <span
          className="filter-condition-chip"
          key={chip.key}
          title={chip.summary}
          data-filter-layer={chip.layer}
        >
          {chip.onEdit ? (
            <button
              className="chip-edit"
              type="button"
              aria-label={`编辑筛选：${chip.summary}`}
              title={`编辑筛选：${chip.summary}`}
              onClick={chip.onEdit}
            >
              {chip.display ?? chip.summary}
            </button>
          ) : (
            <span className="filter-chip-label">
              {chip.display ?? chip.summary}
            </span>
          )}
          <button
            className="chip-remove"
            type="button"
            aria-label={`移除筛选：${chip.summary}`}
            title={`移除筛选：${chip.summary}`}
            onClick={chip.onRemove}
          >
            <X size={12} aria-hidden="true" />
          </button>
        </span>
      ))}
      {children}
      <span className="filter-bar-spacer" aria-hidden="true" />
      {summary ? <span className="filter-bar-summary">{summary}</span> : null}
      {onClearAll ? (
        <button
          className="button ghost filter-chips-clear"
          type="button"
          title={clearAllLabel}
          onClick={onClearAll}
        >
          <X size={12} aria-hidden="true" /> {clearAllLabel}
        </button>
      ) : null}
    </div>
  );
}
