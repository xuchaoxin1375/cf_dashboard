import type { RefObject } from "react";
import { Copy, Download, Loader2, Play, RotateCcw, XCircle } from "lucide-react";
import type { ApiZoneBatchSnapshot } from "../../types";

type Props = {
  taskActive: boolean;
  actionPending: boolean;
  currentTask: ApiZoneBatchSnapshot;
  handleCancel: () => Promise<void>;
  copyAllNameservers: () => Promise<void>;
  hasNameservers: boolean;
  exportResult: () => void;
  expired: boolean;
  resetToCompose: (message?: string) => void;
  finishAndClose: () => void;
  completeRef: RefObject<HTMLButtonElement | null>;
  recoveryPending: boolean;
  handleRetry: () => Promise<void>;
  handleContinue: () => Promise<void>;
  retryPending: boolean;
  continuePending: boolean;
};

export default function TaskFooter({
  taskActive,
  actionPending,
  currentTask,
  handleCancel,
  copyAllNameservers,
  hasNameservers,
  exportResult,
  expired,
  resetToCompose,
  finishAndClose,
  completeRef,
  recoveryPending,
  handleRetry,
  handleContinue,
  retryPending,
  continuePending,
}: Props) {
  return (
    <footer className="modal-actions zone-batch-footer">
              {taskActive ? (
                <>
                  <span className="zone-batch-footer-hint">
                    取消后已创建的域名会保留；任务可继续未处理项。
                  </span>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void handleCancel()}
                    disabled={
                      actionPending || currentTask.status === "cancelling"
                    }
                  >
                    {actionPending || currentTask.status === "cancelling" ? (
                      <Loader2 size={15} className="spin" aria-hidden="true" />
                    ) : (
                      <XCircle size={15} aria-hidden="true" />
                    )}
                    {actionPending || currentTask.status === "cancelling"
                      ? "正在取消…"
                      : "取消任务"}
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void copyAllNameservers()}
                    disabled={!hasNameservers}
                  >
                    <Copy size={15} aria-hidden="true" /> 复制全部 NS
                  </button>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={exportResult}
                    disabled={!currentTask.items.length}
                  >
                    <Download size={15} aria-hidden="true" /> 导出 CSV
                  </button>
                  <span className="modal-action-spacer" />
                  {expired ? (
                    <>
                      <button
                        type="button"
                        className="button ghost"
                        onClick={() => resetToCompose()}
                        disabled={actionPending}
                      >
                        <RotateCcw size={15} aria-hidden="true" /> 重新填写
                      </button>
                      <button
                        type="button"
                        className="button primary"
                        onClick={finishAndClose}
                        ref={completeRef}
                      >
                        关闭
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        className={`button ${
                          recoveryPending ? "ghost" : "primary"
                        }`}
                        onClick={finishAndClose}
                        ref={completeRef}
                      >
                        完成
                      </button>
                      {currentTask.can_retry && (
                        <button
                          type="button"
                          className={`button ${
                            currentTask.can_continue ? "" : "primary"
                          }`}
                          onClick={() => void handleRetry()}
                          disabled={actionPending}
                        >
                          {retryPending ? (
                            <Loader2
                              size={15}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <RotateCcw size={15} aria-hidden="true" />
                          )}
                          {retryPending
                            ? "正在提交…"
                            : `重试失败项（${currentTask.retryable_failed}）`}
                        </button>
                      )}
                      {currentTask.can_continue && (
                        <button
                          type="button"
                          className="button primary"
                          onClick={() => void handleContinue()}
                          disabled={actionPending}
                        >
                          {continuePending ? (
                            <Loader2
                              size={15}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <Play size={15} aria-hidden="true" />
                          )}
                          {continuePending
                            ? "正在提交…"
                            : `继续剩余（${
                                currentTask.queued + currentTask.cancelled
                              }）`}
                        </button>
                      )}
                    </>
                  )}
                </>
              )}
            </footer>
  );
}
