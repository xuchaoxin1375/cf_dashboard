import { X } from "lucide-react";
import {
  type FilterConditionSpec,
  type FilterConditionState,
  filterConditionKey,
  filterConditionSummary,
  normalizeFilterConditionState,
} from "./filter-condition-model";

/**
 * 生效条件 chips：两条及以上先显示匹配方式，每个 chip 文本与移除按钮是两个
 * 独立可聚焦控件；可选末尾“清除全部”（只清条件、不清搜索）。
 */
export function FilterConditionChips<Field extends string>({
  state,
  spec,
  onEdit,
  onRemove,
  onClearAll,
  showClearAll = true,
}: {
  state: FilterConditionState<Field>;
  spec: FilterConditionSpec<Field>;
  onEdit: (index: number) => void;
  onRemove: (index: number) => void;
  onClearAll: () => void;
  showClearAll?: boolean;
}) {
  const conditions = normalizeFilterConditionState(state, spec).conditions;
  const hasConditions = conditions.length > 0;
  return (
    <>
      {conditions.length >= 2 ? (
        <span className="filter-match-label">
          {state.match === "all" ? "全部满足 (AND)" : "任一满足 (OR)"}
        </span>
      ) : null}
      {conditions.map((condition, index) => {
        const summary = filterConditionSummary(condition, spec);
        const conditionKey = filterConditionKey(condition);
        const occurrence = conditions
          .slice(0, index)
          .filter((item) => filterConditionKey(item) === conditionKey).length;
        return (
          <span
            className="filter-condition-chip"
            key={`${conditionKey}-${occurrence}`}
            title={summary}
            data-filter-layer="condition"
          >
            <button
              className="chip-edit"
              type="button"
              aria-label={`编辑筛选：${summary}`}
              title={`编辑筛选：${summary}`}
              onClick={() => onEdit(index)}
            >
              {summary}
            </button>
            <button
              className="chip-remove"
              type="button"
              aria-label={`移除筛选：${summary}`}
              title={`移除筛选：${summary}`}
              onClick={() => onRemove(index)}
            >
              <X size={12} aria-hidden="true" />
            </button>
          </span>
        );
      })}
      {showClearAll ? (
        <button
          className="button ghost filter-chips-clear"
          type="button"
          disabled={!hasConditions}
          title={
            hasConditions
              ? "清除全部条件筛选（不清除搜索与快捷筛选）"
              : "当前没有已应用的筛选条件"
          }
          onClick={onClearAll}
        >
          <X size={12} aria-hidden="true" /> 清除全部
          {!hasConditions ? (
            <span className="sr-only">（当前没有已应用的筛选条件）</span>
          ) : null}
        </button>
      ) : null}
    </>
  );
}
