import { RotateCcw } from "lucide-react";
import type { ReactNode } from "react";

type Props = {
  rowId?: string;
  title: string;
  description?: string;
  context?: string;
  modified?: boolean;
  control: ReactNode;
  status?: ReactNode;
  onReset?: () => void;
  resetDisabled?: boolean;
  resetTitle?: string;
};

export default function SettingRow({
  rowId,
  title,
  description,
  context,
  modified = false,
  control,
  status,
  onReset,
  resetDisabled = false,
  resetTitle = "恢复默认值",
}: Props) {
  return (
    <article
      className="setting-row"
      data-setting-row
      data-setting-row-id={rowId}
      data-setting-modified={modified ? "true" : undefined}
    >
      <div className="setting-row-gutter">
        {onReset && (
          <button
            type="button"
            className="setting-reset-button"
            onClick={onReset}
            disabled={resetDisabled}
            title={resetTitle}
            aria-label={resetTitle}
            data-setting-reset={rowId}
          >
            <RotateCcw size={15} aria-hidden="true" />
          </button>
        )}
      </div>
      <div className="setting-row-body">
        <div className="setting-row-head">
          <div className="setting-row-copy">
            {context && <span className="setting-row-context">{context}</span>}
            <h4 className="setting-row-title">{title}</h4>
            {description && <p className="setting-row-desc">{description}</p>}
          </div>
        </div>
        <div className="setting-row-control">{control}</div>
        {status && (
          <div className="setting-row-status" data-setting-status>
            {status}
          </div>
        )}
      </div>
    </article>
  );
}
