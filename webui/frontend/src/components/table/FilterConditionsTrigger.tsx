import { Filter } from "lucide-react";
import type { RefObject } from "react";
import { FILTER_CONDITIONS_PANEL_ID } from "./FilterConditionsPanel";

/** 工具栏条件筛选触发按钮：显示生效数量徽标与展开状态。 */
export function FilterConditionsTrigger({
  buttonRef,
  open,
  count,
  onClick,
  className = "button ghost",
  disabled = false,
}: {
  buttonRef: RefObject<HTMLButtonElement | null>;
  open: boolean;
  count: number;
  onClick: () => void;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      ref={buttonRef}
      type="button"
      className={`${className} filter-trigger`}
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-controls={open ? FILTER_CONDITIONS_PANEL_ID : undefined}
      aria-label={
        count > 0 ? `条件筛选，${count} 项已生效` : "条件筛选"
      }
      title="按字段、操作符和值组合筛选当前列表"
      disabled={disabled}
      onClick={onClick}
    >
      <Filter size={14} aria-hidden="true" />
      条件筛选
      {count > 0 ? (
        <span className="filter-trigger-count">{count}</span>
      ) : null}
    </button>
  );
}
