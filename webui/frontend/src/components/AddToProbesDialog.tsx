import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Radar,
  X,
} from "lucide-react";
import { useRef, useState } from "react";
import type { ApiSiteProbeBulkResponse } from "../types";
import { useBulkAddSiteProbes } from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { useDialogFocus } from "../shared/useDialogFocus";

export default function AddToProbesDialog({
  hosts,
  onClose,
  onOpenProbes,
  onNotify,
}: {
  hosts: string[];
  onClose: () => void;
  onOpenProbes: () => void;
  onNotify: (message: string) => void;
}) {
  const bulkAdd = useBulkAddSiteProbes();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ApiSiteProbeBulkResponse | null>(null);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);
  const uniqueHosts = [...new Set(hosts.map((host) => host.trim()).filter(Boolean))];

  async function confirm() {
    if (busy || uniqueHosts.length === 0) return;
    setError("");
    setBusy(true);
    try {
      const response = await bulkAdd.mutateAsync(uniqueHosts.join("\n"));
      setResult(response);
      onNotify(
        `已加入拨测清单：新增 ${response.added} 个，已存在 ${response.existing} 个，无效 ${response.invalid} 个`,
      );
    } catch (cause) {
      setError(apiErrorText(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal add-to-probes-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-to-probes-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="add-to-probes-title">
              <Radar size={16} aria-hidden="true" /> 加入网站拨测清单
            </h2>
            <p className="modal-subtitle">
              将所选 {uniqueHosts.length} 个域名加入独立站点清单
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={busy}
            aria-label="关闭"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body site-probe-dialog-body">
          {error && (
            <div className="inline-warning" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}
          <div className="add-to-probes-note" role="note">
            <Radar size={15} aria-hidden="true" />
            <span>
              仅加入拨测站点清单，不会立即拨测，也不会改动 Cloudflare 域名、DNS 或账号配置；已存在的站点保持原备注与启用状态，未启用的站点加入后默认为启用，可在拨测页暂停。
            </span>
          </div>
          {result ? (
            <div className="site-probe-import-result" role="status">
              <div className="site-probe-import-stats">
                <span className="status-pill done">
                  <CheckCircle2 size={12} aria-hidden="true" />
                  新增 {result.added}
                </span>
                <span className="status-pill muted">
                  已存在 {result.existing}
                </span>
                <span
                  className={`status-pill ${
                    result.invalid > 0 ? "warning" : "muted"
                  }`}
                >
                  无效 {result.invalid}
                </span>
              </div>
              {result.invalid_items.length > 0 && (
                <div className="site-probe-invalid-list">
                  {result.invalid_items.map((item) => (
                    <div
                      className="site-probe-invalid-item"
                      key={`${item.index}-${item.raw}`}
                    >
                      <strong>第 {item.index} 条</strong>
                      <code>{item.raw || "（空）"}</code>
                      <span>{item.reason}</span>
                    </div>
                  ))}
                </div>
              )}
              <p className="field-hint">
                可在“网站拨测”页查看清单、发起拨测与配置定时任务。
              </p>
            </div>
          ) : (
            <>
              <div
                className="dialog-list add-to-probes-list"
                tabIndex={0}
                aria-label="待加入的域名"
              >
                {uniqueHosts.map((host) => (
                  <span key={host}>
                    <strong>{host}</strong>
                  </span>
                ))}
              </div>
              <p className="field-hint">
                需要拨测时请打开网站拨测页点击“立即拨测”；跨账号勾选的同名域名会被合并为一条。
              </p>
            </>
          )}
        </div>
        <footer className="modal-actions">
          {result ? (
            <>
              <button type="button" className="button ghost" onClick={onClose}>
                关闭
              </button>
              <button
                type="button"
                className="button primary"
                onClick={onOpenProbes}
                data-open-site-probes
              >
                <Radar size={14} aria-hidden="true" />
                打开网站拨测
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="button ghost"
                onClick={requestClose}
                disabled={busy}
                data-dialog-initial
              >
                取消
              </button>
              <button
                type="button"
                className="button primary"
                onClick={() => void confirm()}
                disabled={busy || uniqueHosts.length === 0}
              >
                {busy ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <Radar size={14} aria-hidden="true" />
                )}
                {busy ? "加入中…" : "加入清单"}
              </button>
            </>
          )}
        </footer>
      </div>
    </div>
  );
}
