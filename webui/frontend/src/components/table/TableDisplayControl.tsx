import { Columns3 } from "lucide-react";
import { type RefObject, useRef, useState } from "react";
import { DisplayPanel } from "./DisplayPanel";
import type {
  BaseColumnConfig,
  TablePrefsController,
} from "./table-preferences";
import type { ColumnAutoFitController } from "./useColumnAutoFit";

/**
 * 工具栏“显示选项”触发按钮 + 三页签偏好面板。
 * 支持受控 open/onOpenChange（从“更多操作”弹窗打开时使用 hideTrigger + anchorRef），
 * 未传 open 时保持原有非受控用法。
 */
export function TableDisplayControl<
  C extends BaseColumnConfig<string>,
  O extends string,
>({
  prefs,
  columns,
  optionalColumns,
  fit,
  fitUnavailableReason,
  className = "button ghost",
  disabled = false,
  elevated = false,
  open: controlledOpen,
  onOpenChange,
  anchorRef,
  triggerRef,
  hideTrigger = false,
}: {
  prefs: TablePrefsController<C, O>;
  columns: readonly C[];
  optionalColumns: readonly O[];
  fit?: ColumnAutoFitController<C["key"]>;
  fitUnavailableReason?: string | null;
  className?: string;
  disabled?: boolean;
  elevated?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  anchorRef?: RefObject<HTMLElement | null>;
  triggerRef?: RefObject<HTMLButtonElement | null>;
  hideTrigger?: boolean;
}) {
  const [uncontrolledOpen, setUncontrolledOpen] = useState(false);
  const open = controlledOpen ?? uncontrolledOpen;
  const buttonRef = useRef<HTMLButtonElement>(null);

  function setOpen(next: boolean) {
    if (controlledOpen === undefined) setUncontrolledOpen(next);
    onOpenChange?.(next);
  }

  return (
    <span className="table-display-control">
      {!hideTrigger ? (
        <button
          ref={(node) => {
            buttonRef.current = node;
            if (triggerRef) triggerRef.current = node;
          }}
          type="button"
          className={`${className} table-display-trigger`}
          aria-haspopup="dialog"
          aria-expanded={open}
          disabled={disabled}
          onClick={() => {
            if (disabled) return;
            setOpen(!open);
          }}
          title="显示选项：显示列、列顺序与列宽"
          data-table-display-trigger
        >
          <Columns3 size={14} aria-hidden="true" />
          <span>显示选项</span>
        </button>
      ) : null}
      {open && !disabled && (
        <DisplayPanel
          prefs={prefs}
          columns={columns}
          optionalColumns={optionalColumns}
          fit={fit}
          fitUnavailableReason={fitUnavailableReason}
          anchorRef={anchorRef ?? buttonRef}
          elevated={elevated}
          onClose={() => setOpen(false)}
        />
      )}
    </span>
  );
}
