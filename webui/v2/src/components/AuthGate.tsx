import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

type Props = {
  busy: boolean;
  error: string;
  onSubmit: (password: string) => Promise<string | null>;
};

export default function AuthGate({ busy, error, onSubmit }: Props) {
  const [password, setPassword] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const value = password.trim();
    if (!value) return;
    const message = await onSubmit(value);
    if (message) {
      setPassword("");
      window.requestAnimationFrame(() => inputRef.current?.focus());
    }
  }

  return (
    <main className="auth-page">
      <form className="auth-card" onSubmit={submit} noValidate>
        <div className="auth-brand">
          <span className="brand-mark auth-mark" aria-hidden="true">
            C
          </span>
          <div>
            <h1>Cloudflare DNS 控制台</h1>
            <p>此服务已开启访问口令</p>
          </div>
        </div>

        <label className="field">
          <span className="field-label">访问口令</span>
          <input
            ref={inputRef}
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            disabled={busy}
            aria-invalid={Boolean(error)}
            aria-describedby="auth-hint"
            spellCheck={false}
          />
        </label>

        {error && (
          <div className="error-inline" role="alert">
            {error}
          </div>
        )}

        <button
          type="submit"
          className="button primary auth-submit"
          disabled={busy || !password.trim()}
        >
          {busy ? "验证中…" : "进入控制台"}
        </button>

        <p className="form-hint" id="auth-hint">
          口令由启动参数 <code>-Password</code> 或环境变量{" "}
          <code>CF_WEB_PASSWORD</code> 设置，不是 Cloudflare API Token。
        </p>
      </form>
    </main>
  );
}
