import { LayoutGrid, Table2 } from "lucide-react";
import type { ListViewMode } from "./view-mode";

const OPTIONS: ReadonlyArray<{
  value: ListViewMode;
  label: string;
  title: string;
}> = [
  {
    value: "table",
    label: "表格视图",
    title: "以表格列展示，便于横向对比、排序与列宽调整",
  },
  {
    value: "card",
    label: "卡片视图",
    title: "以卡片展示，卡片视图宽屏多列、窄屏单列",
  },
];

/** 表格 / 卡片两态视图切换（fieldset 分组 + aria-pressed）。 */
export function ViewModeToggle({
  value,
  onChange,
  label = "列表视图",
  className,
}: {
  value: ListViewMode;
  onChange: (mode: ListViewMode) => void;
  label?: string;
  className?: string;
}) {
  return (
    <fieldset
      className={`view-switch${className ? ` ${className}` : ""}`}
      aria-label={label}
    >
      <legend className="sr-only">{label}</legend>
      {OPTIONS.map((option) => (
        <button
          key={option.value}
          className="view-switch-btn"
          type="button"
          aria-pressed={value === option.value}
          title={option.title}
          onClick={() => onChange(option.value)}
        >
          {option.value === "table" ? (
            <Table2 size={14} aria-hidden="true" />
          ) : (
            <LayoutGrid size={14} aria-hidden="true" />
          )}
          <span>{option.label}</span>
        </button>
      ))}
    </fieldset>
  );
}
