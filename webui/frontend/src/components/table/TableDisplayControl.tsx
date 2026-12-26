import { Columns3 } from "lucide-react";
import { useRef, useState } from "react";
import { DisplayPanel } from "./DisplayPanel";
import type {
  BaseColumnConfig,
  TablePrefsController,
} from "./table-preferences";

/** 工具栏“显示选项”触发按钮 + 三页签偏好面板。 */
export function TableDisplayControl<
  C extends BaseColumnConfig<string>,
  O extends string,
>({
  prefs,
  columns,
  optionalColumns,
  className = "button ghost",
  disabled = false,
  elevated = false,
}: {
  prefs: TablePrefsController<C, O>;
  columns: readonly C[];
  optionalColumns: readonly O[];
  className?: string;
  disabled?: boolean;
  elevated?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);

  return (
    <span className="table-display-control">
      <button
        ref={buttonRef}
        type="button"
        className={`${className} table-display-trigger`}
        aria-haspopup="dialog"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => {
          if (disabled) return;
          setOpen((current) => !current);
        }}
        title="显示选项：显示列、列顺序与列宽"
        data-table-display-trigger
      >
        <Columns3 size={14} aria-hidden="true" />
        显示选项
      </button>
      {open && !disabled && (
        <DisplayPanel
          prefs={prefs}
          columns={columns}
          optionalColumns={optionalColumns}
          anchorRef={buttonRef}
          elevated={elevated}
          onClose={() => setOpen(false)}
        />
      )}
    </span>
  );
}
