import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  History,
  Loader2,
  Settings2,
  Trash2,
  X,
} from "lucide-react";
import { useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type {
  ApiSiteProbeBulkResponse,
  ApiSiteProbeSettings,
  ApiSiteProbeSettingsUpdate,
  ApiSiteProbeSite,
} from "../types";
import { useSiteProbeHistory } from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import {
  formatSiteProbeTime,
  siteProbeDnsDetail,
  siteProbeDnsSummary,
  siteProbeEgressLabel,
  siteProbeHomeTone,
  siteProbeHttpDetail,
  siteProbeHttpSummary,
  siteProbeResultReason,
  siteProbeTriggerLabel,
  siteProbeVerdictLabel,
  siteProbeVerdictTone,
} from "../shared/siteProbes";
import { useDialogFocus } from "../shared/useDialogFocus";

const MAX_BULK_BYTES = 2 * 1024 * 1024;

function closeButtonLabel(busy: boolean, fallback: string): string {
  return busy ? "处理中，请稍候" : fallback;
}

/* ---------- 添加站点 / 批量导入 ---------- */

export function SiteAddDialog({
  onClose,
  onAdd,
  onBulk,
}: {
  onClose: () => void;
  onAdd: (host: string, note: string) => Promise<void>;
  onBulk: (content: string) => Promise<ApiSiteProbeBulkResponse>;
}) {
  const [tab, setTab] = useState<"single" | "bulk">("single");
  const [host, setHost] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [content, setContent] = useState("");
  const [bulkError, setBulkError] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkResult, setBulkResult] = useState<ApiSiteProbeBulkResponse | null>(
    null,
  );
  const busyRef = useRef(false);
  busyRef.current = busy || bulkBusy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  async function submitSingle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || bulkBusy) return;
    if (!host.trim()) {
      setError("请输入站点域名或 http(s) 链接");
      document.getElementById("site-probe-host")?.focus();
      return;
    }
    setError("");
    setBusy(true);
    try {
      await onAdd(host.trim(), note.trim());
    } catch (cause) {
      setError(apiErrorText(cause));
      setBusy(false);
    }
  }

  async function submitBulk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || bulkBusy) return;
    if (!content.trim()) {
      setBulkError("请粘贴域名文本或选择 .txt / .csv 文件");
      document.getElementById("site-probe-bulk-content")?.focus();
      return;
    }
    if (new Blob([content]).size > MAX_BULK_BYTES) {
      setBulkError("导入内容超过 2 MB 限制");
      return;
    }
    setBulkError("");
    setBulkBusy(true);
    try {
      const result = await onBulk(content);
      setBulkResult(result);
    } catch (cause) {
      setBulkError(apiErrorText(cause));
    } finally {
      setBulkBusy(false);
    }
  }

  async function loadFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > MAX_BULK_BYTES) {
      setBulkError("文件超过 2 MB 限制");
      event.target.value = "";
      return;
    }
    try {
      const text = await file.text();
      setContent(text);
      setBulkError("");
      setBulkResult(null);
    } catch {
      setBulkError("读取文件失败，请确认文件可读后重试");
    }
    event.target.value = "";
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={requestClose}
    >
      <div
        className="modal site-probe-modal site-probe-add-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-add-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-add-title">添加拨测站点</h2>
            <p className="modal-subtitle">
              独立站点清单 · 支持单个添加、粘贴文本或 CSV 导入
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={busy || bulkBusy}
            aria-label={closeButtonLabel(busy || bulkBusy, "关闭")}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        {tab === "single" ? (
          <form className="modal-form" onSubmit={submitSingle} noValidate>
            <div className="modal-body site-probe-dialog-body">
              <div className="tab-row" role="tablist" aria-label="添加方式">
                <button
                  type="button"
                  role="tab"
                  aria-selected="true"
                  className="tab-button active"
                  onClick={() => setTab("single")}
                >
                  单个添加
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected="false"
                  className="tab-button"
                  onClick={() => setTab("bulk")}
                >
                  批量导入
                </button>
              </div>
              {error && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}
              <label className="field" htmlFor="site-probe-host">
                <span>站点域名或链接</span>
                <input
                  id="site-probe-host"
                  value={host}
                  onChange={(event) => {
                    setHost(event.target.value);
                    if (error) setError("");
                  }}
                  placeholder="example.com 或 https://example.com/"
                  autoComplete="off"
                  spellCheck={false}
                  disabled={busy}
                  data-dialog-initial
                  aria-describedby="site-probe-host-hint"
                />
                <span className="field-hint" id="site-probe-host-hint">
                  保存为规范化主机名（小写、保留子域）；不支持非 80/443 端口。
                </span>
              </label>
              <label className="field" htmlFor="site-probe-note">
                <span>备注（可选）</span>
                <input
                  id="site-probe-note"
                  value={note}
                  maxLength={200}
                  onChange={(event) => setNote(event.target.value)}
                  placeholder="例如：主站 / 客户官网"
                  autoComplete="off"
                  disabled={busy}
                />
              </label>
            </div>
            <footer className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={requestClose}
                disabled={busy}
              >
                取消
              </button>
              <button type="submit" className="button primary" disabled={busy}>
                {busy ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : null}
                {busy ? "添加中…" : "添加站点"}
              </button>
            </footer>
          </form>
        ) : (
          <form className="modal-form" onSubmit={submitBulk} noValidate>
            <div className="modal-body site-probe-dialog-body">
              <div className="tab-row" role="tablist" aria-label="添加方式">
                <button
                  type="button"
                  role="tab"
                  aria-selected="false"
                  className="tab-button"
                  onClick={() => setTab("single")}
                >
                  单个添加
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected="true"
                  className="tab-button active"
                  onClick={() => setTab("bulk")}
                >
                  批量导入
                </button>
              </div>
              {bulkError && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>{bulkError}</span>
                </div>
              )}
              {bulkResult && (
                <div
                  className="site-probe-import-result"
                  role="status"
                  data-site-probe-import-result
                >
                  <div className="site-probe-import-stats">
                    <span className="status-pill done">
                      <CheckCircle2 size={12} aria-hidden="true" />
                      新增 {bulkResult.added}
                    </span>
                    <span className="status-pill muted">
                      已存在 {bulkResult.existing}
                    </span>
                    <span
                      className={`status-pill ${
                        bulkResult.invalid > 0 ? "warning" : "muted"
                      }`}
                    >
                      无效 {bulkResult.invalid}
                    </span>
                  </div>
                  {bulkResult.invalid_items.length > 0 && (
                    <div className="site-probe-invalid-list">
                      {bulkResult.invalid_items.map((item) => (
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
                    已存在站点保持原备注与启用状态；可继续修改内容后再次导入。
                  </p>
                </div>
              )}
              <label className="field" htmlFor="site-probe-bulk-content">
                <span>粘贴站点列表或 CSV 内容</span>
                <textarea
                  id="site-probe-bulk-content"
                  rows={7}
                  value={content}
                  onChange={(event) => {
                    setContent(event.target.value);
                    if (bulkError) setBulkError("");
                    if (bulkResult) setBulkResult(null);
                  }}
                  placeholder={"example.com\nhttps://www.example.com/\nsub.example.com"}
                  spellCheck={false}
                  disabled={bulkBusy}
                  data-dialog-initial
                  aria-describedby="site-probe-bulk-hint"
                />
              </label>
              <div className="site-probe-file-row">
                <label className="button site-probe-file-button">
                  <FileText size={14} aria-hidden="true" />
                  选择 .txt / .csv 文件
                  <input
                    type="file"
                    accept=".txt,.csv,text/plain,text/csv"
                    onChange={(event) => void loadFile(event)}
                    disabled={bulkBusy}
                    aria-label="选择 .txt 或 .csv 文件"
                  />
                </label>
                <span className="field-hint" id="site-probe-bulk-hint">
                  每行一个主机名或 http(s) 链接；单次最多 2000 条、内容最多 2 MB；有效条目去重，无效条目不阻塞其他条目。
                </span>
              </div>
            </div>
            <footer className="modal-actions">
              <button
                type="button"
                className="button ghost"
                onClick={requestClose}
                disabled={bulkBusy}
              >
                {bulkResult ? "完成" : "取消"}
              </button>
              <button
                type="submit"
                className="button primary"
                disabled={bulkBusy}
              >
                {bulkBusy ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : null}
                {bulkBusy ? "导入中…" : bulkResult ? "再次导入" : "开始导入"}
              </button>
            </footer>
          </form>
        )}
      </div>
    </div>
  );
}

/* ---------- 编辑站点备注与启用状态 ---------- */

export function SiteEditDialog({
  site,
  onClose,
  onSave,
}: {
  site: ApiSiteProbeSite;
  onClose: () => void;
  onSave: (payload: { note: string; enabled: boolean }) => Promise<void>;
}) {
  const [note, setNote] = useState(site.note);
  const [enabled, setEnabled] = useState(site.enabled);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      await onSave({ note: note.trim(), enabled });
    } catch (cause) {
      setError(apiErrorText(cause));
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal site-probe-edit-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-edit-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-edit-title">编辑拨测站点</h2>
            <p className="modal-subtitle">{site.host}</p>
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
        <form className="modal-form" onSubmit={submit} noValidate>
          <div className="modal-body site-probe-dialog-body">
            {error && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
            <label className="switch-row">
              <span className="switch-copy">
                <strong>启用拨测</strong>
                <small>暂停后不参与“全部拨测”和定时拨测，历史保留</small>
              </span>
              <span className="switch">
                <input
                  type="checkbox"
                  checked={enabled}
                  disabled={busy}
                  onChange={(event) => setEnabled(event.target.checked)}
                  aria-label="启用拨测"
                />
                <span aria-hidden="true" />
              </span>
            </label>
            <label className="field" htmlFor="site-probe-edit-note">
              <span>备注</span>
              <input
                id="site-probe-edit-note"
                value={note}
                maxLength={200}
                onChange={(event) => setNote(event.target.value)}
                placeholder="添加备注（可选）"
                autoComplete="off"
                disabled={busy}
                data-dialog-initial
              />
              <span className="field-hint">{note.length}/200 字符</span>
            </label>
          </div>
          <footer className="modal-actions">
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={busy}
            >
              取消
            </button>
            <button type="submit" className="button primary" disabled={busy}>
              {busy ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : null}
              {busy ? "保存中…" : "保存修改"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

/* ---------- 拨测设置 ---------- */

export function SiteSettingsDialog({
  settings,
  onClose,
  onSave,
}: {
  settings: ApiSiteProbeSettings;
  onClose: () => void;
  onSave: (payload: ApiSiteProbeSettingsUpdate) => Promise<void>;
}) {
  const [scheduleEnabled, setScheduleEnabled] = useState(
    settings.schedule_enabled,
  );
  const [interval, setInterval] = useState(
    String(settings.schedule_interval_minutes),
  );
  const [egressMode, setEgressMode] = useState<"direct" | "proxy">(
    settings.egress_mode,
  );
  const [dohProvider, setDohProvider] = useState<"cloudflare" | "google">(
    settings.doh_provider,
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const minutes = Number(interval);
    if (!Number.isInteger(minutes) || minutes < 5 || minutes > 1440) {
      setError("定时间隔需为 5 到 1440 之间的整数分钟");
      document.getElementById("site-probe-interval")?.focus();
      return;
    }
    setError("");
    setBusy(true);
    try {
      await onSave({
        schedule_enabled: scheduleEnabled,
        schedule_interval_minutes: minutes,
        egress_mode: egressMode,
        doh_provider: dohProvider,
      });
    } catch (cause) {
      setError(apiErrorText(cause));
      setBusy(false);
    }
  }

  const proxy = settings.proxy;
  const proxyHint = proxy.active
    ? `当前出口代理可用：启用 ${proxy.enabled_count}/${proxy.total} 个`
    : proxy.enabled
      ? "出口代理总开关已开，但没有启用的代理条目"
      : proxy.total > 0
        ? `出口代理已关闭（已保存 ${proxy.total} 个）`
        : "出口代理未配置";
  const proxyBlocked = egressMode === "proxy" && !proxy.active;

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal site-probe-settings-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-settings-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-settings-title">
              <Settings2 size={16} aria-hidden="true" /> 拨测设置
            </h2>
            <p className="modal-subtitle">
              定时调度、出口与 DNS 解析器 · 修改仅影响之后发起的轮次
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
        <form className="modal-form" onSubmit={submit} noValidate>
          <div className="modal-body site-probe-dialog-body">
            {error && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
            <label className="switch-row">
              <span className="switch-copy">
                <strong>定时自动拨测</strong>
                <small>
                  开启后立即到期；之后按间隔执行。已有活动轮次时跳过并顺延一个间隔。
                </small>
              </span>
              <span className="switch">
                <input
                  type="checkbox"
                  checked={scheduleEnabled}
                  disabled={busy}
                  onChange={(event) =>
                    setScheduleEnabled(event.target.checked)
                  }
                  aria-label="启用定时自动拨测"
                  data-dialog-initial
                />
                <span aria-hidden="true" />
              </span>
            </label>
            <label className="field" htmlFor="site-probe-interval">
              <span>定时间隔（分钟）</span>
              <input
                id="site-probe-interval"
                type="number"
                min={5}
                max={1440}
                step={1}
                value={interval}
                onChange={(event) => setInterval(event.target.value)}
                disabled={busy}
                aria-describedby="site-probe-interval-hint"
              />
              <span className="field-hint" id="site-probe-interval-hint">
                范围 5 至 1440 分钟，默认 60 分钟。
                {settings.next_run_at
                  ? ` 当前下次定时：${formatSiteProbeTime(settings.next_run_at)}`
                  : " 当前未启用定时。"}
              </span>
            </label>
            <div className="form-grid">
              <label className="field" htmlFor="site-probe-egress">
                <span>出口模式</span>
                <select
                  id="site-probe-egress"
                  value={egressMode}
                  onChange={(event) =>
                    setEgressMode(event.target.value as "direct" | "proxy")
                  }
                  disabled={busy}
                >
                  <option value="direct">直连（从部署服务器出口）</option>
                  <option value="proxy">走现有出口代理</option>
                </select>
                <span className="field-hint">
                  {proxyHint}；代理配置在侧栏/顶栏的“代理”中维护，仅本次运行有效。
                </span>
              </label>
              <label className="field" htmlFor="site-probe-doh">
                <span>DoH 主解析器</span>
                <select
                  id="site-probe-doh"
                  value={dohProvider}
                  onChange={(event) =>
                    setDohProvider(
                      event.target.value as "cloudflare" | "google",
                    )
                  }
                  disabled={busy}
                >
                  <option value="cloudflare">Cloudflare DoH</option>
                  <option value="google">Google DoH</option>
                </select>
                <span className="field-hint">
                  另一个解析器作为备用；仅请求层失败时自动切换一次。
                </span>
              </label>
            </div>
            {proxyBlocked && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>
                  当前出口代理不可用；选择“走现有出口代理”会被拒绝，不会静默回退直连。请先启用出口代理并至少保留一个启用条目。
                </span>
              </div>
            )}
            <p className="site-probe-dialog-note">
              每轮最多 4 个站点并发；robots.txt 任何 HTTP 响应即视为 Web 可达，首页慢、超时或 5xx 不判失败。历史默认保留 30 天。
            </p>
          </div>
          <footer className="modal-actions">
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={busy}
            >
              取消
            </button>
            <button type="submit" className="button primary" disabled={busy}>
              {busy ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : null}
              {busy ? "保存中…" : "保存设置"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

/* ---------- 站点历史 ---------- */

export function SiteHistoryDialog({
  site,
  onClose,
}: {
  site: ApiSiteProbeSite;
  onClose: () => void;
}) {
  const query = useSiteProbeHistory(site.id);
  const dialogRef = useDialogFocus(onClose);

  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className="modal site-probe-modal site-probe-history-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-history-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-history-title">
              <History size={16} aria-hidden="true" /> 拨测历史
            </h2>
            <p className="modal-subtitle">
              {site.host} · 最近 50 条结果（保留 30 天）
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="关闭"
            data-dialog-initial
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body site-probe-history-body">
          {query.isPending ? (
            <div className="site-probe-dialog-loading" role="status">
              <Loader2 size={16} className="spin" aria-hidden="true" />
              正在读取历史结果…
            </div>
          ) : query.isError ? (
            <div className="inline-warning" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                读取历史失败：{apiErrorText(query.error)}
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => void query.refetch()}
                  disabled={query.isFetching}
                >
                  {query.isFetching ? "重试中…" : "重试"}
                </button>
              </span>
            </div>
          ) : !query.data || query.data.items.length === 0 ? (
            <div className="empty-state site-probe-history-empty">
              <Clock size={24} aria-hidden="true" />
              <p className="empty-title">暂无拨测历史</p>
              <p className="empty-copy">
                发起拨测后，结果会保存在这里并保留 30 天。
              </p>
            </div>
          ) : (
            <div
              className="zone-result-scroll site-probe-history-wrap"
              role="region"
              aria-label="拨测历史结果"
              tabIndex={0}
            >
              <table className="zone-result-table site-probe-history-table">
                <caption className="sr-only">
                  {site.host} 最近拨测历史，最新在前
                </caption>
                <thead>
                  <tr>
                    <th scope="col">检查时间</th>
                    <th scope="col">触发 / 出口</th>
                    <th scope="col">DNS 解析</th>
                    <th scope="col">robots.txt</th>
                    <th scope="col">首页</th>
                    <th scope="col">结论与原因</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.items.map((item, index) => (
                    <tr key={`${item.checked_at}-${index}`}>
                      <td title={item.checked_at}>
                        {formatSiteProbeTime(item.checked_at)}
                      </td>
                      <td>
                        {siteProbeTriggerLabel(item.trigger)} ·{" "}
                        {siteProbeEgressLabel(item.egress_mode)}
                      </td>
                      <td title={siteProbeDnsDetail(item.dns)}>
                        {siteProbeDnsSummary(item.dns)}
                      </td>
                      <td title={siteProbeHttpDetail(item.robots)}>
                        {siteProbeHttpSummary(item.robots)}
                      </td>
                      <td
                        title={siteProbeHttpDetail(item.home)}
                        className={`site-probe-home-cell ${siteProbeHomeTone(
                          item.home,
                        )}`}
                      >
                        {siteProbeHttpSummary(item.home)}
                      </td>
                      <td className="site-probe-history-verdict">
                        <span
                          className={`site-probe-verdict ${siteProbeVerdictTone(
                            item.verdict,
                          )}`}
                        >
                          {siteProbeVerdictLabel(item.verdict)}
                        </span>
                        <span
                          className="site-probe-history-reason"
                          title={siteProbeResultReason(item)}
                        >
                          {siteProbeResultReason(item)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <footer className="modal-actions">
          <span className="site-probe-history-count">
            {query.data
              ? `共 ${query.data.items.length} 条 · 保留 30 天`
              : "最近 50 条"}
          </span>
          <button type="button" className="button ghost" onClick={onClose}>
            关闭
          </button>
        </footer>
      </div>
    </div>
  );
}

/* ---------- 移除站点确认 ---------- */

export function SiteRemoveDialog({
  sites,
  onClose,
  onConfirm,
}: {
  sites: Array<{ id: number; host: string }>;
  onClose: () => void;
  onConfirm: (siteIds: number[]) => Promise<void>;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  async function confirm() {
    if (busy || sites.length === 0) return;
    setError("");
    setBusy(true);
    try {
      await onConfirm(sites.map((site) => site.id));
    } catch (cause) {
      setError(apiErrorText(cause));
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal site-probe-remove-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-remove-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-remove-title">移出拨测清单</h2>
            <p className="modal-subtitle">
              将移除 {sites.length} 个站点及其全部历史结果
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
          <div className="inline-warning remove-zones-warning" role="note">
            <AlertTriangle size={16} aria-hidden="true" />
            <div>
              <strong>移出后无法恢复该站点的历史记录</strong>
              <p>
                将同时删除所选站点在 SQLite 中保留的拨测结果；历史轮次记录与其他站点不受影响。此操作不会修改 Cloudflare 域名或 DNS。
              </p>
            </div>
          </div>
          <div
            className="dialog-list remove-zones-list"
            tabIndex={0}
            aria-label="待移除站点"
          >
            {sites.map((site) => (
              <span key={site.id}>
                <strong>{site.host}</strong>
              </span>
            ))}
          </div>
        </div>
        <footer className="modal-actions">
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
            className="button danger-solid"
            onClick={() => void confirm()}
            disabled={busy || sites.length === 0}
          >
            {busy ? (
              <Loader2 size={14} className="spin" aria-hidden="true" />
            ) : (
              <Trash2 size={14} aria-hidden="true" />
            )}
            {busy ? "移除中…" : `移出 ${sites.length} 个站点`}
          </button>
        </footer>
      </div>
    </div>
  );
}
