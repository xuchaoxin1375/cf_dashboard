import { AlertTriangle, Loader2, RotateCcw, XCircle } from "lucide-react";
import { messageOf } from "./helpers";

type Props = {
  batchId: string;
  batchQuery: {
    isError: boolean;
    isFetching: boolean;
    error: unknown;
    refetch: () => unknown;
  };
  resetToCompose: (message?: string) => void;
};

export default function ResumeSection({
  batchId,
  batchQuery,
  resetToCompose,
}: Props) {
  return (

          <>
            <div className="modal-body zone-batch-resume" role="status">
              {batchQuery.isError ? (
                <span className="zone-batch-resume-icon" aria-hidden="true">
                  <AlertTriangle size={18} />
                </span>
              ) : (
                <span className="zone-batch-resume-icon" aria-hidden="true">
                  <Loader2 size={18} className="spin" />
                </span>
              )}
              <div className="zone-batch-resume-copy">
                <p className="zone-batch-resume-title">
                  {batchQuery.isError
                    ? "读取任务进度失败"
                    : "正在恢复批量建域任务…"}
                </p>
                <p className="form-hint">
                  {batchQuery.isError
                    ? `无法读取任务 ${batchId}：${messageOf(batchQuery.error)}`
                    : `正在读取任务 ${batchId} 的最新快照。`}
                </p>
              </div>
              {batchQuery.isError && (
                <div className="error-inline zone-batch-resume-actions" role="alert">
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void batchQuery.refetch()}
                    disabled={batchQuery.isFetching}
                  >
                    {batchQuery.isFetching ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : (
                      <RotateCcw size={14} aria-hidden="true" />
                    )}
                    {batchQuery.isFetching ? "重试中…" : "重试"}
                  </button>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => resetToCompose()}
                  >
                    <XCircle size={14} aria-hidden="true" /> 放弃并重新填写
                  </button>
                </div>
              )}
            </div>
            <footer className="modal-actions">
              <span className="modal-action-spacer" />
              <button
                type="button"
                className="button ghost"
                onClick={() => resetToCompose()}
              >
                <RotateCcw size={15} aria-hidden="true" /> 重新填写
              </button>
            </footer>
          </>
  );
}
