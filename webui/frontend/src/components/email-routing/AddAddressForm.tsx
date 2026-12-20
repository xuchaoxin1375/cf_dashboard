import type { RefObject } from "react";

type Props = {
  account: string;
  newEmailRef: RefObject<HTMLInputElement | null>;
  newEmail: string;
  onNewEmailChange: (value: string) => void;
  formError: string;
  onClearFormError: () => void;
  adding: boolean;
  addPending: boolean;
  handleAdd: () => Promise<void>;
  withCancel: boolean;
  handleCancelAdd: () => void;
};

export default function AddAddressForm({
  account,
  newEmailRef,
  newEmail,
  onNewEmailChange,
  formError,
  onClearFormError,
  adding,
  addPending,
  handleAdd,
  withCancel,
  handleCancelAdd,
}: Props) {
  return (
      <>
        <label className="field">
          <span className="field-label">新目标邮箱</span>
          <input
            ref={newEmailRef}
            type="email"
            inputMode="email"
            autoComplete="email"
            placeholder="you@example.com"
            value={newEmail}
            onChange={(event) => {
              onNewEmailChange(event.target.value);
              if (formError) onClearFormError();
            }}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !addPending &&
                !adding
              ) {
                event.preventDefault();
                void handleAdd();
              }
            }}
          />
          <span className="field-hint">
            首次添加会触发 Cloudflare 验证邮件；验证完成前不要切换 MX。
          </span>
        </label>
        {formError && (
          <div className="error-inline" role="alert">
            {formError}
          </div>
        )}
        <div className="button-row">
          <button
            className="button primary"
            type="button"
            onClick={() => void handleAdd()}
            disabled={addPending || adding || !account}
          >
            {addPending || adding ? "提交中…" : "添加并发送验证"}
          </button>
          {withCancel && (
            <button
              className="button ghost"
              type="button"
              onClick={handleCancelAdd}
            >
              取消
            </button>
          )}
        </div>
      </>
    );
  }
