import {
  AlertTriangle,
  Check,
  Copy,
  Download,
  Globe2,
  Loader2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type { Account } from "../types";
import type { ApiZoneCreateResult, ApiZonesBatchResult } from "../api/types";
import { useCreateZonesBatch } from "../api/hooks";
import { copyText } from "../shared/clipboard";
import { downloadCsv } from "../shared/csv";
import { useDialogFocus } from "../shared/useDialogFocus";

const MAX_DOMAINS = 50;
const FILE_LIMIT = 512 * 1024;

const RESULT_LABEL: Record<string, string> = {
  created: "已创建",
  skipped: "已跳过",
  error: "失败",
};

const RESULT_PILL: Record<string, string> = {
  created: "done",
  skipped: "muted",
  error: "failed",
};

const ZONE_STATUS_LABEL: Record<string, string> = {
  active: "已激活",
  pending: "待激活",
  moved: "待迁移",
};

function parseDomains(text: string): string[] {
  const out: string[] = [];
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.replace(/^\uFEFF/, "").trim();
    if (!line || line.startsWith("#")) continue;
    const first = line.split(/[\s,;\t]+/)[0]?.replace(/^["']|["']$/g, "") ?? "";
    if (!first || /^(domain|域名)$/i.test(first)) continue;
    out.push(first);
  }
  return out;
}

function timestamp(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(
    now.getHours(),
  )}${pad(now.getMinutes())}`;
}

function resultError(row: ApiZoneCreateResult): boolean {
  return row.status === "error";
}

export default function AddZonesDialog({
  accounts,
  account,
  onAccount,
  onClose,
  onNotify,
}: {
  accounts: Account[];
  account: string;
  onAccount: (name: string) => void;
  onClose: () => void;
  onNotify: (message: string) => void;
}) {
  const [targetAccount, setTargetAccount] = useState(account);
  const [domainsText, setDomainsText] = useState("");
  const [skipExisting, setSkipExisting] = useState(true);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ApiZonesBatchResult | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const completeRef = useRef<HTMLButtonElement>(null);
  const busyRef = useRef(false);
  const createZones = useCreateZonesBatch();

  useEffect(() => {
    if (result) completeRef.current?.focus();
  }, [result]);

  useEffect(() => {
    if (!busy) {
      setElapsed(0);
      return;
    }
    const startedAt = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  function closeIfIdle() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(closeIfIdle);

  const parsed = useMemo(() => parseDomains(domainsText), [domainsText]);
  const uniqueDomains = useMemo(
    () => [...new Set(parsed.map((item) => item.toLowerCase()))],
    [parsed],
  );
  const tooMany = uniqueDomains.length > MAX_DOMAINS;
  const canSubmit =
    Boolean(targetAccount) &&
    uniqueDomains.length > 0 &&
    !tooMany &&
    !busy;

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > FILE_LIMIT) {
      setError("域名文件超过 512KB，请先裁剪");
      return;
    }
    try {
      const text = (await file.text()).replace(/^\uFEFF/, "");
      const count = parseDomains(text).length;
      if (!count) {
        setError("文件里没有识别到域名；请确认每行第一个字段是域名");
        return;
      }
      setDomainsText(text);
      setError("");
      onNotify(`已导入 ${file.name}：${count} 行`);
    } catch (err) {
      setError("读取文件失败：" + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busyRef.current) return;
    if (!targetAccount) {
      setError("请选择目标账号");
      return;
    }
    if (!uniqueDomains.length) {
      setError("至少填写一个域名");
      return;
    }
    if (tooMany) {
      setError(`单次最多添加 ${MAX_DOMAINS} 个域名，请分批提交`);
      return;
    }
    setError("");
    busyRef.current = true;
    setBusy(true);
    try {
      const data = await createZones.mutateAsync({
        account: targetAccount,
        domains: uniqueDomains,
        skipExisting,
      });
      setResult(data);
      if (targetAccount !== account) onAccount(targetAccount);
      onNotify(
        `建域完成：创建 ${data.created}，跳过 ${data.skipped}，失败 ${data.failed}`,
      );
      if (fileRef.current) fileRef.current.value = "";
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(
        `创建失败：${message}。若请求超时或网络中断，部分域名可能已经创建；` +
          "请刷新域名列表后重试，已存在项会默认跳过。",
      );
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  async function copyAllNameservers() {
    if (!result) return;
    const nameservers = [
      ...new Set(result.results.flatMap((row) => row.nameservers)),
    ];
    if (!nameservers.length) {
      onNotify("没有可复制的 nameserver");
      return;
    }
    const ok = await copyText(nameservers.join("\n"));
    onNotify(
      ok ? `已复制 ${nameservers.length} 个 nameserver` : "复制失败，请手动选择",
    );
  }

  function exportResult() {
    if (!result) return;
    downloadCsv(
      `zones_add_${result.account}_${timestamp()}.csv`,
      [
        "domain",
        "status",
        "zone_id",
        "zone_status",
        "nameserver1",
        "nameserver2",
        "message",
      ],
      result.results.map((row) => [
        row.domain,
        row.status,
        row.zone_id,
        row.zone_status,
        row.nameservers[0] ?? "",
        row.nameservers[1] ?? "",
        row.message,
      ]),
    );
    onNotify("已导出建域结果 CSV");
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={closeIfIdle}>
      <div
        className="modal zone-add-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-zones-title"
        aria-busy={busy || undefined}
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="add-zones-title">添加域名</h2>
            <p className="modal-subtitle">
              只创建 zone，不写 DNS 记录，也不修改注册商 NS
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={closeIfIdle}
            disabled={busy}
            aria-label="关闭"
            title={busy ? "创建进行中，完成后可关闭" : undefined}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        {result ? (
          <>
            <div className="modal-body">
              <div className="zone-result-summary">
                <span className="status-pill done">
                  <Check size={13} aria-hidden="true" /> 创建 {result.created}
                </span>
                <span className="status-pill muted">跳过 {result.skipped}</span>
                <span
                  className={`status-pill ${
                    result.failed > 0 ? "failed" : "muted"
                  }`}
                >
                  失败 {result.failed}
                </span>
                <span className="zone-result-account">
                  账号 <code>{result.account}</code>
                </span>
              </div>
              <div className="zone-result-scroll">
                <table className="zone-result-table">
                  <thead>
                    <tr>
                      <th scope="col">域名</th>
                      <th scope="col">结果</th>
                      <th scope="col">状态</th>
                      <th scope="col">Nameservers</th>
                      <th scope="col">说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.results.map((row, index) => (
                      <tr
                        key={`${row.domain}-${index}`}
                        className={resultError(row) ? "is-error" : undefined}
                      >
                        <td>
                          <span className="zone-domain-name">{row.domain}</span>
                          {row.zone_id && (
                            <small className="zone-id">{row.zone_id}</small>
                          )}
                        </td>
                        <td>
                          <span
                            className={`status-pill ${
                              RESULT_PILL[row.status] ?? "muted"
                            }`}
                          >
                            {RESULT_LABEL[row.status] ?? row.status}
                          </span>
                        </td>
                        <td>
                          {ZONE_STATUS_LABEL[row.zone_status] ??
                            (row.zone_status || "—")}
                        </td>
                        <td>
                          {row.nameservers.length ? (
                            <span className="zone-ns-list">
                              {row.nameservers.map((ns) => (
                                <code key={ns}>{ns}</code>
                              ))}
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="zone-result-message">{row.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {result.created > 0 && (
                <p className="form-hint">
                  新 zone 初始为 pending；到域名注册商把 NS 改成上方地址后，Cloudflare
                  才会完成激活。可在域名管理页对 pending 域名点“催激活”。
                </p>
              )}
            </div>
            <footer className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={() => void copyAllNameservers()}
                disabled={!result.results.some((row) => row.nameservers.length)}
              >
                <Copy size={15} aria-hidden="true" /> 复制全部 NS
              </button>
              <button type="button" className="button ghost" onClick={exportResult}>
                <Download size={15} aria-hidden="true" /> 导出 CSV
              </button>
              <span className="modal-action-spacer" />
              <button
                type="button"
                className="button primary"
                onClick={onClose}
                ref={completeRef}
              >
                完成
              </button>
            </footer>
          </>
        ) : (
          <form className="modal-form" onSubmit={submit} noValidate>
            {busy ? (
              <div className="modal-body zone-busy-body">
                <div className="zone-busy-panel">
                  <div
                    className="zone-busy-head"
                    role="status"
                    aria-live="polite"
                  >
                    <span className="zone-busy-icon" aria-hidden="true">
                      <Loader2 size={18} className="spin" />
                    </span>
                    <div>
                      <p className="zone-busy-title">
                        正在创建 {uniqueDomains.length} 个域名
                      </p>
                      <p className="zone-busy-meta">
                        目标账号 <code>{targetAccount}</code> · 已等待{" "}
                        <strong>{elapsed}</strong> 秒
                      </p>
                    </div>
                  </div>
                  <div
                    className="progress-track indeterminate"
                    aria-hidden="true"
                  >
                    <span />
                  </div>
                  <p className="zone-busy-note">
                    {elapsed >= 20
                      ? "仍在处理中；批量较大时通常需要 1–2 分钟。请保持页面打开，结果返回后会自动显示。"
                      : "请求正在提交到 Cloudflare；批量较大时可能需要 1–2 分钟，请保持页面打开。完成后会显示每个域名的结果。"}
                  </p>
                  <div className="zone-busy-list" aria-label="提交的域名">
                    {uniqueDomains.map((domain) => (
                      <div className="zone-busy-item" key={domain}>
                        <span className="zone-domain-name">{domain}</span>
                        <span className="status-pill muted">等待结果</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
            <div className="modal-body">
              <div className="form-grid">
                <label className="field">
                  <span className="field-label">目标账号</span>
                  <select
                    value={targetAccount}
                    onChange={(event) => setTargetAccount(event.target.value)}
                    disabled={busy}
                    aria-label="目标账号"
                  >
                    <option value="">选择账号</option>
                    {accounts.map((item) => (
                      <option key={item.name} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                  <span className="field-hint">
                    域名会创建在这个 Cloudflare 账号下。
                  </span>
                </label>
                <label className="field">
                  <span className="field-label">从文件导入（可选）</span>
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".txt,.csv,.conf"
                    onChange={(event) => void chooseFile(event)}
                    disabled={busy}
                    aria-label="导入域名文件"
                  />
                  <span className="field-hint">
                    每行第一列是域名；支持 txt / csv / conf，最大 512KB。
                  </span>
                </label>
              </div>

              <label className="field">
                <span className="field-label">域名（每行一个）</span>
                <textarea
                  rows={7}
                  value={domainsText}
                  onChange={(event) => setDomainsText(event.target.value)}
                  placeholder={"example.com\nexample.net"}
                  disabled={busy}
                  data-dialog-initial
                  aria-describedby="add-zones-hint"
                  spellCheck={false}
                  autoComplete="off"
                />
                <span className="field-hint" id="add-zones-hint">
                  可直接粘贴 URL，自动取根域名并去掉 www.；单次最多{" "}
                  {MAX_DOMAINS} 个。
                </span>
              </label>

              <div className="zone-add-count">
                <span>
                  已识别 <strong>{parsed.length}</strong> 个，去重后{" "}
                  <strong>{uniqueDomains.length}</strong> 个
                </span>
                {tooMany && (
                  <span className="zone-add-over">
                    超过 {MAX_DOMAINS} 个，请分批提交
                  </span>
                )}
              </div>

              <label className="checkbox-line">
                <input
                  type="checkbox"
                  checked={skipExisting}
                  onChange={(event) => setSkipExisting(event.target.checked)}
                  disabled={busy}
                />
                已存在的域名跳过，不记为失败
              </label>

              <div className="inline-warning">
                <AlertTriangle size={14} aria-hidden="true" />
                <span>
                  只检查目标账号。若域名已在其他 Cloudflare
                  账号，创建会失败；域名成功后仍需到注册商修改 NS，zone 才会从
                  pending 变为 active。批量较大时请求可能需要 1–2
                  分钟，创建期间请不要关闭页面。
                </span>
              </div>

              {error && (
                <div className="error-inline" role="alert">
                  {error}
                </div>
              )}
            </div>
            )}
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
                disabled={!canSubmit}
                aria-busy={busy || undefined}
              >
                {busy ? (
                  <>
                    <Loader2 size={15} className="spin" aria-hidden="true" /> 创建中…
                  </>
                ) : (
                  <>
                    <Globe2 size={15} aria-hidden="true" />{" "}
                    {uniqueDomains.length
                      ? `创建 ${uniqueDomains.length} 个域名`
                      : "创建域名"}
                  </>
                )}
              </button>
            </footer>
          </form>
        )}
      </div>
    </div>
  );
}
