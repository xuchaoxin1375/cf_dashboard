import { Eye, EyeOff, KeyRound, X } from "lucide-react";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { useDialogFocus } from "../shared/useDialogFocus";

type Props = {
  onClose: () => void;
  onSubmit: (current: string, next: string) => Promise<string | null>;
};

type FieldErrors = {
  current?: string;
  next?: string;
  confirm?: string;
};

const MIN_LENGTH = 8;

export default function PasswordDialog({ onClose, onSubmit }: Props) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [reveal, setReveal] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;
  const currentRef = useRef<HTMLInputElement>(null);
  const nextRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);

  function requestClose() {
    if (busyRef.current) return;
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

  function validate(): FieldErrors {
    const errors: FieldErrors = {};
    if (!current.trim()) errors.current = "请输入当前口令";
    if (next.trim().length < MIN_LENGTH) {
      errors.next = `新口令至少 ${MIN_LENGTH} 个字符`;
    } else if (next.trim() === current.trim()) {
      errors.next = "新口令不能与当前口令相同";
    }
    if (!confirm.trim()) {
      errors.confirm = "请再次输入新口令";
    } else if (confirm.trim() !== next.trim()) {
      errors.confirm = "两次输入的新口令不一致";
    }
    return errors;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const errors = validate();
    setFieldErrors(errors);
    setFormError("");
    if (Object.keys(errors).length) {
      if (errors.current) currentRef.current?.focus();
      else if (errors.next) nextRef.current?.focus();
      else confirmRef.current?.focus();
      return;
    }
    setBusy(true);
    const message = await onSubmit(current.trim(), next.trim());
    setBusy(false);
    if (message) {
      setFormError(message);
      return;
    }
    onClose();
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal password-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="password-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="password-title">修改访问口令</h2>
            <p className="modal-subtitle">
              WebUI 访问口令 · 不是 Cloudflare API Token
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={busy}
            aria-label="关闭修改口令"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <form className="modal-form" onSubmit={submit} noValidate>
          <div className="modal-body">
            <div className="password-intro">
              <KeyRound size={16} aria-hidden="true" />
              <span>
                修改后其他设备需用新口令重新登录；本浏览器会自动更新。
              </span>
              <button
                type="button"
                className="password-reveal"
                onClick={() => setReveal((value) => !value)}
                aria-pressed={reveal}
              >
                {reveal ? (
                  <EyeOff size={14} aria-hidden="true" />
                ) : (
                  <Eye size={14} aria-hidden="true" />
                )}
                {reveal ? "隐藏" : "显示"}
              </button>
            </div>

            <label className={`field ${fieldErrors.current ? "invalid" : ""}`}>
              <span className="field-label">当前口令</span>
              <input
                ref={currentRef}
                id="password-current"
                data-dialog-initial
                type={reveal ? "text" : "password"}
                value={current}
                onChange={(event) => setCurrent(event.target.value)}
                autoComplete="current-password"
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.current)}
                aria-describedby={
                  fieldErrors.current ? "password-current-error" : undefined
                }
                spellCheck={false}
              />
              {fieldErrors.current && (
                <span className="field-error" id="password-current-error">
                  {fieldErrors.current}
                </span>
              )}
            </label>

            <label className={`field ${fieldErrors.next ? "invalid" : ""}`}>
              <span className="field-label">新口令</span>
              <input
                ref={nextRef}
                id="password-new"
                type={reveal ? "text" : "password"}
                value={next}
                onChange={(event) => setNext(event.target.value)}
                autoComplete="new-password"
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.next)}
                aria-describedby="password-next-hint"
                spellCheck={false}
              />
              <span className="field-hint" id="password-next-hint">
                至少 {MIN_LENGTH} 个字符；首尾空格会被忽略。
              </span>
              {fieldErrors.next && (
                <span className="field-error">{fieldErrors.next}</span>
              )}
            </label>

            <label className={`field ${fieldErrors.confirm ? "invalid" : ""}`}>
              <span className="field-label">确认新口令</span>
              <input
                ref={confirmRef}
                id="password-confirm"
                type={reveal ? "text" : "password"}
                value={confirm}
                onChange={(event) => setConfirm(event.target.value)}
                autoComplete="new-password"
                disabled={busy}
                aria-invalid={Boolean(fieldErrors.confirm)}
                spellCheck={false}
              />
              {fieldErrors.confirm && (
                <span className="field-error">{fieldErrors.confirm}</span>
              )}
            </label>

            {formError && (
              <div className="error-inline" role="alert">
                {formError}
              </div>
            )}
          </div>

          <div className="modal-actions">
            <span className="modal-action-spacer" />
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={busy}
            >
              取消
            </button>
            <button type="submit" className="button primary" disabled={busy}>
              {busy ? "保存中…" : "保存新口令"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
