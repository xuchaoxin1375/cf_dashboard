import { useId } from "react";
import type { CardDisplayMode } from "./card-display-mode";
import { CardDisplayModeToggle } from "./CardDisplayModeToggle";

export interface CardSortOption {
  value: string;
  label: string;
  group?: string;
}

/**
 * 卡片视图的列表头等价能力（排序、卡片显示），统一放在“更多操作”弹窗内。
 * 排序选项与当前值格式由宿主决定，组件只负责分区渲染与切换。
 */
export function CardListOptions({
  sortValue,
  sortOptions,
  onSortChange,
  cardDisplayMode,
  onCardDisplayModeChange,
  sortLabel = "排序",
  displayLabel = "卡片显示",
}: {
  sortValue: string;
  sortOptions: readonly CardSortOption[];
  onSortChange: (value: string) => void;
  cardDisplayMode: CardDisplayMode;
  onCardDisplayModeChange: (mode: CardDisplayMode) => void;
  sortLabel?: string;
  displayLabel?: string;
}) {
  const sortSelectId = useId();
  const groups = new Map<string | undefined, CardSortOption[]>();
  for (const option of sortOptions) {
    const bucket = groups.get(option.group);
    if (bucket) bucket.push(option);
    else groups.set(option.group, [option]);
  }

  return (
    <>
      <div className="toolbar-sheet-section">
        <label className="toolbar-sheet-section-label" htmlFor={sortSelectId}>
          {sortLabel}
        </label>
        <select
          id={sortSelectId}
          className="toolbar-sheet-select"
          aria-label={sortLabel}
          value={sortValue}
          onChange={(event) => onSortChange(event.target.value)}
        >
          {[...groups.entries()].map(([group, options]) =>
            group ? (
              <optgroup key={group} label={group}>
                {options.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </optgroup>
            ) : (
              options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))
            ),
          )}
        </select>
      </div>
      <div className="toolbar-sheet-section">
        <span className="toolbar-sheet-section-label">{displayLabel}</span>
        <CardDisplayModeToggle
          value={cardDisplayMode}
          onChange={onCardDisplayModeChange}
          className="toolbar-sheet-view-switch"
        />
      </div>
    </>
  );
}
