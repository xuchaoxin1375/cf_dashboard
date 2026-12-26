import { AlertTriangle, Loader2, X } from "lucide-react";
import { useRef, useState } from "react";
import type { DnsRecord } from "../../types";
import { useDialogFocus } from "../../shared/useDialogFocus";
import { shortName } from "../../shared/names";

export default function BulkDeleteDialog({
  records,
  zone,
  onCancel,
  onConfirm,
}: {
  records: DnsRecord[];
  zone: string;
  onCancel: () => void;
  onConfirm: () => Promise<boolean>;
}) {
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const busyRef = useRef(false);
  busyRef.current = busy;

  function closeIfIdle() {
    if (!busyRef.current) onCancel();
  }
  const dialogRef = useDialogFocus(closeIfIdle);

  async function submit() {
    if (busyRef.current || !ack) return;
    setBusy(true);
    busyRef.current = true;
    setError("");
    const ok = await onConfirm();
    setBusy(false);
    busyRef.current = false;
    if (ok) {
      onCancel();
    } else {
      setError("删除失败，请查看提示后重试");
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={closeIfIdle}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="bulk-delete-title"
        aria-busy={busy || undefined}
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="bulk-delete-title">
              {records.length === 1 ? "删除记录" : "删除选中记录"}
            </h2>
            <p className="modal-subtitle">{zone} · 不可撤销</p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={closeIfIdle}
            disabled={busy}
            aria-label="关闭"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <form
          className="modal-form"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
          noValidate
        >
          <div className="modal-body">
            {busy && (
              <div className="busy-strip" role="status" aria-live="polite">
                <Loader2 size={15} className="spin" aria-hidden="true" />
                <span>
                  正在删除 {records.length} 条记录，请保持页面打开…
                </span>
              </div>
            )}
            <p className="modal-copy">
              将永久删除 {records.length} 条记录（{zone}
              ），同时影响这些名称的解析，且无法撤销。
            </p>
            <div className="dialog-list">
              {records.slice(0, 6).map((record) => (
                <span key={record.id}>
                  <strong>{shortName(record.name, zone)}</strong>{" "}
                  <em>{record.type}</em> <code>{record.content}</code>
                </span>
              ))}
              {records.length > 6 && <span>… 另有 {records.length - 6} 条</span>}
            </div>
            <label className="checkbox-line">
              <input
                type="checkbox"
                checked={ack}
                onChange={(event) => setAck(event.target.checked)}
                disabled={busy}
              />
              我已核对范围，确认删除
            </label>
            {error && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
          </div>
          <footer className="modal-actions">
            <button
              type="button"
              className="button ghost"
              onClick={closeIfIdle}
              disabled={busy}
            >
              取消
            </button>
            <button
              type="submit"
              className="button danger-solid"
              disabled={!ack || busy}
              aria-busy={busy || undefined}
            >
              {busy ? (
                <>
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                  删除中…
                </>
              ) : (
                `删除 ${records.length} 条`
              )}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}
