import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  Settings2,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type {
  ApiSiteProbeBulkResponse,
  ApiSiteProbeDohProvider,
  ApiSiteProbeOkStandard,
  ApiSiteProbeProbeMode,
  ApiSiteProbeSettings,
  ApiSiteProbeSettingsUpdate,
} from "../types";
import { apiErrorText } from "../shared/errors";
import {
  SITE_PROBE_MODES,
  SITE_PROBE_OK_STANDARDS,
  formatSiteProbeTime,
  siteProbeEgressLabel,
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
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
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
                  保存为规范化主机名（小写、保留子域）；不支持非 80/443 端口；手动添加来源标记为“手动”。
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
                    已存在站点保持原备注、启用状态、来源与覆盖设置；可继续修改内容后再次导入。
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
                  每行一个主机名或 http(s) 链接；单次最多 2000 条、内容最多 2
                  MB；有效条目去重，无效条目不阻塞其他条目。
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

/* ---------- 拨测设置（定时与默认探测方式；出口配置独立） ---------- */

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
  const [dohProvider, setDohProvider] = useState<ApiSiteProbeDohProvider>(
    settings.doh_provider,
  );
  const [probeMode, setProbeMode] = useState<ApiSiteProbeProbeMode>(
    settings.probe_mode,
  );
  const [okStandard, setOkStandard] = useState<ApiSiteProbeOkStandard>(
    settings.ok_standard ?? "any_http",
  );
  const [concurrency, setConcurrency] = useState(
    String(settings.probe_concurrency ?? 32),
  );
  const [singleConcurrency, setSingleConcurrency] = useState(
    String(settings.single_probe_concurrency ?? 4),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);
  const probeModeHint =
    SITE_PROBE_MODES.find((item) => item.value === probeMode)?.hint ?? "";
  const okStandardHint =
    SITE_PROBE_OK_STANDARDS.find((item) => item.value === okStandard)?.hint ??
    "";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const minutes = Number(interval);
    if (!Number.isInteger(minutes) || minutes < 5 || minutes > 1440) {
      setError("定时间隔需为 5 到 1440 之间的整数分钟");
      document.getElementById("site-probe-interval")?.focus();
      return;
    }
    const workerCount = Number(concurrency);
    if (
      !Number.isInteger(workerCount) ||
      workerCount < 1 ||
      workerCount > 200
    ) {
      setError("每轮并发数需为 1 到 200 之间的整数");
      document.getElementById("site-probe-concurrency")?.focus();
      return;
    }
    const singleWorkerCount = Number(singleConcurrency);
    if (
      !Number.isInteger(singleWorkerCount) ||
      singleWorkerCount < 1 ||
      singleWorkerCount > 32
    ) {
      setError("单站并发数需为 1 到 32 之间的整数");
      document.getElementById("site-probe-single-concurrency")?.focus();
      return;
    }
    setError("");
    setBusy(true);
    try {
      await onSave({
        schedule_enabled: scheduleEnabled,
        schedule_interval_minutes: minutes,
        egress_mode: settings.egress_mode,
        doh_provider: dohProvider,
        probe_mode: probeMode,
        ok_standard: okStandard,
        probe_concurrency: workerCount,
        single_probe_concurrency: singleWorkerCount,
      });
    } catch (cause) {
      setError(apiErrorText(cause));
      setBusy(false);
      busyRef.current = false;
    }
  }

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
              定时调度、默认探测方式与判定标准、并发与 DNS 解析器 · 单站并发保存后立即生效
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
                  开启后立即到期；之后按间隔执行，仅包含参与自动拨测的已启用站点。已有活动轮次时跳过并顺延一个间隔。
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
            <label className="field" htmlFor="site-probe-mode">
              <span>默认探测方式</span>
              <select
                id="site-probe-mode"
                value={probeMode}
                onChange={(event) =>
                  setProbeMode(event.target.value as ApiSiteProbeProbeMode)
                }
                disabled={busy}
                aria-describedby="site-probe-mode-hint"
              >
                {SITE_PROBE_MODES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
              <span className="field-hint" id="site-probe-mode-hint">
                {probeModeHint}。单站可在站点详情覆盖探测方式与健康检查路径。
              </span>
            </label>
            <label className="field" htmlFor="site-probe-standard">
              <span>默认正常判定标准</span>
              <select
                id="site-probe-standard"
                value={okStandard}
                onChange={(event) =>
                  setOkStandard(event.target.value as ApiSiteProbeOkStandard)
                }
                disabled={busy}
                aria-describedby="site-probe-standard-hint"
                data-site-probe-standard-select
              >
                {SITE_PROBE_OK_STANDARDS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
              <span className="field-hint" id="site-probe-standard-hint">
                {okStandardHint}。仅影响之后创建的轮次；单站可在站点详情覆盖判定标准。
              </span>
            </label>
            <label className="field" htmlFor="site-probe-concurrency">
              <span>每轮并发数</span>
              <input
                id="site-probe-concurrency"
                type="number"
                min={1}
                max={200}
                step={1}
                value={concurrency}
                onChange={(event) => setConcurrency(event.target.value)}
                disabled={busy}
                aria-describedby="site-probe-concurrency-hint"
              />
              <span className="field-hint" id="site-probe-concurrency-hint">
                范围 1 至 200，默认 32；创建轮次时冻结，修改只影响之后的轮次。
              </span>
            </label>
            <label className="field" htmlFor="site-probe-single-concurrency">
              <span>单站手动并发数</span>
              <input
                id="site-probe-single-concurrency"
                type="number"
                min={1}
                max={32}
                step={1}
                value={singleConcurrency}
                onChange={(event) =>
                  setSingleConcurrency(event.target.value)
                }
                disabled={busy}
                aria-describedby="site-probe-single-concurrency-hint"
              />
              <span
                className="field-hint"
                id="site-probe-single-concurrency-hint"
              >
                范围 1 至 32，默认 4；仅限制单站手动拨测的同时执行数，超出按发起顺序排队并在有空位后自动继续。调大立即派发排队项，调小不打断在途项。
              </span>
            </label>
            <label className="field" htmlFor="site-probe-doh">
              <span>DoH 主解析器</span>
              <select
                id="site-probe-doh"
                value={dohProvider}
                onChange={(event) =>
                  setDohProvider(event.target.value as ApiSiteProbeDohProvider)
                }
                disabled={busy}
              >
                <option value="cloudflare">Cloudflare DoH</option>
                <option value="google">Google DoH</option>
              </select>
              <span className="field-hint">
                默认基础方式在探测路径无响应或返回 5xx 时用它做归因；进阶方式会先做
                DoH 解析。另一个解析器作为备用，仅请求层失败时自动切换一次。
              </span>
            </label>
            <div className="site-probe-dialog-note site-probe-egress-moved-note">
              <ShieldCheck size={15} aria-hidden="true" />
              <div>
                <strong>出口配置已独立</strong>
                <p>
                  当前默认出口为“{siteProbeEgressLabel(settings.egress_mode)}”。默认出口模式与拨测代理列表统一在
                  <strong>出口配置</strong>页签维护，不在此弹窗中修改，也不会影响
                  Cloudflare API 出口代理。
                </p>
              </div>
            </div>
            <p className="site-probe-dialog-note">
              默认基础方式只发一次 HEAD 请求探测路径（默认 robots.txt，或单站健康检查路径），非 5xx
              HTTP 响应（含 405 与明确反爬挑战响应）即视为正常；成功时不查 DNS、不请求首页、不读取正文，仅无响应或返回
              5xx 时补查 DoH 归因，非挑战 5xx 不再判为正常。进阶方式（含首页 HEAD 或正文前 64KB）才请求首页，首页状态只作参考；需要查看真实页面可点击“打开网站”。站点结果与轮次记录默认保留
              30 天。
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
              将移除 {sites.length} 个站点及其站点历史结果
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
              <strong>移出后无法恢复该站点的站点历史记录</strong>
              <p>
                将同时删除所选站点在 SQLite 中保留的站点结果；历史轮次记录、轮次项快照与其他站点不受影响。此操作不会修改
                Cloudflare 域名或 DNS。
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
