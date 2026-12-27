import type { CardDisplayMode } from "./card-display-mode";

const OPTIONS: ReadonlyArray<{
  value: CardDisplayMode;
  label: string;
  title: string;
}> = [
  {
    value: "compact",
    label: "简洁",
    title: "仅显示摘要字段，其余字段可在“更多字段与操作”查看",
  },
  {
    value: "detailed",
    label: "详细",
    title: "直接在卡片上显示全部业务字段与原始状态（不受显示选项列显隐影响）",
  },
];

/** 卡片简洁 / 详细密度切换（fieldset 分组 + aria-pressed）。 */
export function CardDisplayModeToggle({
  value,
  onChange,
  label = "卡片显示模式",
  className,
}: {
  value: CardDisplayMode;
  onChange: (mode: CardDisplayMode) => void;
  label?: string;
  className?: string;
}) {
  return (
    <fieldset
      className={`view-switch card-display-switch${className ? ` ${className}` : ""}`}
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
          {option.label}
        </button>
      ))}
    </fieldset>
  );
}
