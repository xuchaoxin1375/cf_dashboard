import { AlertTriangle, Loader2, X } from "lucide-react";
import { useRef, useState } from "react";
import type { DnsRecord } from "../../types";
import { useDialogFocus } from "../../shared/useDialogFocus";
import { shortName } from "../../shared/names";

export default function BulkContentDialog({
  records,
  zone,
  onCancel,
  onConfirm,
}: {
  records: DnsRecord[];
  zone: string;
  onCancel: () => void;
  onConfirm: (content: string) => Promise<boolean>;
}) {
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const busyRef = useRef(false);
  busyRef.current = busy;
  const types = Array.from(new Set(records.map((record) => record.type)));
  const mixedTypes = types.length > 1;

  function closeIfIdle() {
    if (!busyRef.current) onCancel();
  }
  const dialogRef = useDialogFocus(closeIfIdle);

  async function submit() {
    if (busyRef.current) return;
    if (!content.trim()) {
      setError("请填写新内容");
      return;
    }
    setBusy(true);
    busyRef.current = true;
    setError("");
    const ok = await onConfirm(content.trim());
    setBusy(false);
    busyRef.current = false;
    if (ok) {
      onCancel();
    } else {
      setError("批量更新失败，请查看提示后重试");
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={closeIfIdle}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="bulk-content-title"
        aria-busy={busy || undefined}
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="bulk-content-title">改选中记录内容</h2>
            <p className="modal-subtitle">
              {zone} · 已选 {records.length} 条 · 直接写入
            </p>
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
                  正在写入 {records.length} 条记录，请保持页面打开…
                </span>
              </div>
            )}
            <p className="modal-copy">
              将直接写入以下 {records.length} 条已选记录（{zone}
              ），不经过预览任务；保留类型、名称、代理与 TTL。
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
            {mixedTypes && (
              <div className="inline-warning" role="note">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>
                  所选记录包含多种类型（{types.join(" / ")}
                  ），同一新内容可能不适用于所有类型；Cloudflare 校验失败的记录会跳过并计入失败。
                </span>
              </div>
            )}
            <div className="field">
              <label htmlFor="bulk-content-input">新内容（必填）</label>
              <input
                id="bulk-content-input"
                value={content}
                onChange={(event) => {
                  setContent(event.target.value);
                  if (error) setError("");
                }}
                placeholder="198.51.100.10 或 target.example.net"
                data-dialog-initial
                autoComplete="off"
                spellCheck={false}
                disabled={busy}
              />
            </div>
            {error && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
            <div className="inline-warning" role="note">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                仅改内容，保留类型、名称、代理与 TTL；任一条校验失败会跳过并计入失败。
              </span>
            </div>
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
              className="button primary"
              disabled={busy}
              aria-busy={busy || undefined}
            >
              {busy ? (
                <>
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                  写入中…
                </>
              ) : (
                "确认写入"
              )}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}
