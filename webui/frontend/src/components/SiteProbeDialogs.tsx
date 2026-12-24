import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  History,
  Loader2,
  Plus,
  Radar,
  Settings2,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type {
  ApiSiteProbeBulkResponse,
  ApiSiteProbeDohProvider,
  ApiSiteProbeProbeMode,
  ApiSiteProbeProxyConfig,
  ApiSiteProbeProxyDiscoverCandidate,
  ApiSiteProbeProxyInput,
  ApiSiteProbeProxyTestResult,
  ApiSiteProbeSettings,
  ApiSiteProbeSettingsUpdate,
  ApiSiteProbeSite,
} from "../types";
import {
  useDiscoverSiteProbeProxy,
  useSiteProbeHistory,
  useSiteProbeProxy,
  useTestSiteProbeProxy,
  useUpdateSiteProbeProxy,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import {
  MAX_PROXIES,
  displayProxyUrl,
  parseProxyLines,
} from "../shared/proxy";
import {
  SITE_PROBE_MODES,
  formatSiteProbeTime,
  siteProbeDnsDetail,
  siteProbeDnsSummary,
  siteProbeEgressLabel,
  siteProbeHomeTone,
  siteProbeHttpDetail,
  siteProbeHttpSummary,
  siteProbeModeLabel,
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

type DraftProxyEntry = {
  key: string;
  id?: string;
  url?: string;
  displayUrl: string;
  enabled: boolean;
};

const LOCAL_PROXY_PRESETS = [
  { label: "mihomo 7890", url: "http://127.0.0.1:7890" },
  { label: "mihomo / Clash Verge 7897", url: "http://127.0.0.1:7897" },
  { label: "v2rayN HTTP 10809", url: "http://127.0.0.1:10809" },
] as const;

function draftProxyEntries(
  config?: ApiSiteProbeProxyConfig,
): DraftProxyEntry[] {
  return (config?.entries ?? []).map((entry) => ({
    key: entry.id,
    id: entry.id,
    displayUrl: entry.url,
    enabled: entry.enabled,
  }));
}

function proxyInputFromDraft(entry: DraftProxyEntry): ApiSiteProbeProxyInput {
  return entry.id
    ? { id: entry.id, enabled: entry.enabled }
    : { url: entry.url ?? "", enabled: entry.enabled };
}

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
  const [dohProvider, setDohProvider] = useState<ApiSiteProbeDohProvider>(
    settings.doh_provider,
  );
  const [probeMode, setProbeMode] = useState<ApiSiteProbeProbeMode>(
    settings.probe_mode,
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const proxyQuery = useSiteProbeProxy();
  const updateProxy = useUpdateSiteProbeProxy();
  const testProxy = useTestSiteProbeProxy();
  const discoverProxy = useDiscoverSiteProbeProxy();
  const [proxyEntries, setProxyEntries] = useState<DraftProxyEntry[]>(() =>
    draftProxyEntries(proxyQuery.data),
  );
  const hydratedProxy = useRef(false);
  const proxyKeySeq = useRef(0);
  const discoveredRef = useRef<HTMLDivElement | null>(null);
  const [proxyNewUrl, setProxyNewUrl] = useState("");
  const [proxyError, setProxyError] = useState("");
  const [proxyTesting, setProxyTesting] = useState(false);
  const [proxyDiscovering, setProxyDiscovering] = useState(false);
  const [discoveredProxies, setDiscoveredProxies] = useState<
    ApiSiteProbeProxyDiscoverCandidate[]
  >([]);
  const [discoverySummary, setDiscoverySummary] = useState<{
    discovered: number;
    skipped: number;
  } | null>(null);
  const [proxyTestResults, setProxyTestResults] = useState<
    Record<number, ApiSiteProbeProxyTestResult>
  >({});
  const modalBusy = busy || proxyTesting || proxyDiscovering;
  busyRef.current = modalBusy;

  useEffect(() => {
    if (!proxyQuery.data || hydratedProxy.current) return;
    hydratedProxy.current = true;
    setProxyEntries(draftProxyEntries(proxyQuery.data));
  }, [proxyQuery.data]);

  useEffect(() => {
    if (discoverySummary) {
      discoveredRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [discoverySummary]);

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  const proxyLoaded = Boolean(proxyQuery.data);
  const enabledProxyCount = proxyEntries.filter(
    (entry) => entry.enabled,
  ).length;
  const proxyDisabled = modalBusy || !proxyLoaded;
  const proxyHint = !proxyLoaded
    ? "正在读取拨测代理配置…"
    : enabledProxyCount > 0
      ? `当前将启用 ${enabledProxyCount}/${proxyEntries.length} 个拨测代理`
      : proxyEntries.length > 0
        ? "拨测代理均已关闭"
        : "尚未配置拨测代理";
  const proxyBlocked =
    proxyLoaded && egressMode === "proxy" && enabledProxyCount === 0;
  const probeModeHint =
    SITE_PROBE_MODES.find((item) => item.value === probeMode)?.hint ?? "";

  function appendProxyUrls(urls: string[]): boolean {
    const known = new Set<string>();
    for (const entry of proxyEntries) {
      known.add(entry.displayUrl);
      if (entry.url) known.add(entry.url);
    }
    const additions = urls.filter(
      (url) => !known.has(url) && !known.has(displayProxyUrl(url)),
    );
    if (!additions.length) {
      setProxyError("这些地址已在列表中");
      return false;
    }
    if (proxyEntries.length + additions.length > MAX_PROXIES) {
      setProxyError(`代理数量最多 ${MAX_PROXIES} 个`);
      return false;
    }
    setProxyEntries((current) => [
      ...current,
      ...additions.map((url) => ({
        key: `new-${++proxyKeySeq.current}`,
        url,
        displayUrl: displayProxyUrl(url),
        enabled: true,
      })),
    ]);
    setProxyError("");
    setProxyTestResults({});
    setError("");
    return true;
  }

  function addProxies() {
    if (proxyDisabled) return;
    const parsed = parseProxyLines(proxyNewUrl, {
      emptyError: "请输入要添加的拨测代理地址",
    });
    if (parsed.error) {
      setProxyError(parsed.error);
      document.getElementById("site-probe-proxy-add-url")?.focus();
      return;
    }
    if (appendProxyUrls(parsed.urls)) {
      setProxyNewUrl("");
      document.getElementById("site-probe-proxy-add-url")?.focus();
    }
  }

  function addPresetProxy(url: string) {
    if (proxyDisabled) return;
    appendProxyUrls([url]);
  }

  function discoveredAlreadyAdded(url: string): boolean {
    return proxyEntries.some(
      (entry) => entry.displayUrl === url || entry.url === url,
    );
  }

  async function discoverLocalProxies() {
    if (proxyDisabled) return;
    setProxyDiscovering(true);
    setProxyError("");
    setError("");
    setDiscoveredProxies([]);
    setDiscoverySummary(null);
    try {
      const response = await discoverProxy.mutateAsync(dohProvider);
      setDiscoveredProxies(response.candidates);
      setDiscoverySummary({
        discovered: response.discovered,
        skipped: response.skipped,
      });
    } catch (cause) {
      setProxyError("发现本机代理失败：" + apiErrorText(cause));
    } finally {
      setProxyDiscovering(false);
    }
  }

  function toggleProxy(index: number) {
    if (proxyDisabled) return;
    setProxyEntries((current) =>
      current.map((entry, position) =>
        position === index ? { ...entry, enabled: !entry.enabled } : entry,
      ),
    );
    setProxyError("");
    setError("");
  }

  function removeProxy(index: number) {
    if (proxyDisabled) return;
    setProxyEntries((current) =>
      current.filter((_, position) => position !== index),
    );
    setProxyTestResults({});
    setProxyError("");
    setError("");
    document.getElementById("site-probe-proxy-add-url")?.focus();
  }

  async function testProxies() {
    if (proxyDisabled || proxyEntries.length === 0) return;
    if (proxyEntries.some((entry) => !entry.id && !entry.url)) {
      setProxyError("代理地址不完整，请删除后重新添加");
      return;
    }
    setProxyError("");
    setError("");
    setProxyTesting(true);
    setProxyTestResults({});
    try {
      const response = await testProxy.mutateAsync({
        entries: proxyEntries.map(proxyInputFromDraft),
        doh_provider: dohProvider,
      });
      const next: Record<number, ApiSiteProbeProxyTestResult> = {};
      for (const item of response.results) next[item.index] = item;
      setProxyTestResults(next);
    } catch (cause) {
      setProxyError("测试拨测代理失败：" + apiErrorText(cause));
    } finally {
      setProxyTesting(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (modalBusy) return;
    const minutes = Number(interval);
    if (!Number.isInteger(minutes) || minutes < 5 || minutes > 1440) {
      setError("定时间隔需为 5 到 1440 之间的整数分钟");
      document.getElementById("site-probe-interval")?.focus();
      return;
    }
    if (!proxyLoaded) {
      setError("拨测代理配置尚未读取完成，请稍后重试");
      return;
    }
    if (proxyEntries.some((entry) => !entry.id && !entry.url)) {
      setError("拨测代理地址不完整，请删除后重新添加");
      return;
    }
    if (egressMode === "proxy" && enabledProxyCount === 0) {
      setError(
        "走拨测代理至少需要一个启用的拨测代理，请先添加并启用代理，或改为直连",
      );
      document.getElementById("site-probe-proxy-add-url")?.focus();
      return;
    }
    setError("");
    setProxyError("");
    setBusy(true);
    try {
      const savedProxy = await updateProxy.mutateAsync({
        entries: proxyEntries.map(proxyInputFromDraft),
      });
      setProxyEntries(draftProxyEntries(savedProxy));
      setProxyTestResults({});
      await onSave({
        schedule_enabled: scheduleEnabled,
        schedule_interval_minutes: minutes,
        egress_mode: egressMode,
        doh_provider: dohProvider,
        probe_mode: probeMode,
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
              定时调度、探测方式、出口与 DNS 解析器 · 修改仅影响之后发起的轮次
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={modalBusy}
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
                  disabled={modalBusy}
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
                disabled={modalBusy}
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
              <span>探测方式</span>
              <select
                id="site-probe-mode"
                value={probeMode}
                onChange={(event) =>
                  setProbeMode(event.target.value as ApiSiteProbeProbeMode)
                }
                disabled={modalBusy}
                aria-describedby="site-probe-mode-hint"
              >
                {SITE_PROBE_MODES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
              <span className="field-hint" id="site-probe-mode-hint">
                {probeModeHint}。轻量 HEAD 不读取正文，只匹配最终 URL
                停放域名；极简模式跳过首页。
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
                  disabled={modalBusy}
                >
                  <option value="direct">直连（从部署服务器出口）</option>
                  <option value="proxy">
                    走拨测代理（独立于 Cloudflare API）
                  </option>
                </select>
                <span className="field-hint">
                  {proxyHint}；拨测代理在下方维护，仅作用于拨测。
                </span>
              </label>
              <label className="field" htmlFor="site-probe-doh">
                <span>DoH 主解析器</span>
                <select
                  id="site-probe-doh"
                  value={dohProvider}
                  onChange={(event) =>
                    setDohProvider(
                      event.target.value as ApiSiteProbeDohProvider,
                    )
                  }
                  disabled={modalBusy}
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
                  已选择“走拨测代理”，但下方没有启用的拨测代理；保存会被拒绝，不会静默回退直连。请添加并启用至少一个代理，或改为直连。
                </span>
              </div>
            )}

            <div className="site-probe-proxy-section">
              <div className="site-probe-section-head">
                <div>
                  <strong>拨测出口代理</strong>
                  <span className="field-hint">
                    独立保存于本机 SQLite，重启后保留；不影响 Cloudflare API 出口代理。
                  </span>
                </div>
                <div className="site-probe-proxy-actions">
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void discoverLocalProxies()}
                    disabled={proxyDisabled || proxyDiscovering}
                    data-site-probe-proxy-discover
                  >
                    {proxyDiscovering ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : (
                      <Radar size={14} aria-hidden="true" />
                    )}
                    {proxyDiscovering ? "发现中…" : "发现本机代理"}
                  </button>
                  <button
                    type="button"
                    className="button ghost"
                    onClick={() => void testProxies()}
                    disabled={
                      proxyDisabled ||
                      proxyEntries.length === 0 ||
                      proxyTesting
                    }
                    data-site-probe-proxy-test
                  >
                    {proxyTesting ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                    ) : (
                      <Activity size={14} aria-hidden="true" />
                    )}
                    {proxyTesting ? "测试中…" : "测试连通性"}
                  </button>
                </div>
              </div>

              {!proxyLoaded && proxyQuery.isPending && (
                <div className="site-probe-dialog-loading" role="status">
                  <Loader2 size={16} className="spin" aria-hidden="true" />
                  正在读取拨测代理配置…
                </div>
              )}
              {!proxyLoaded && proxyQuery.isError && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>
                    读取拨测代理失败：{apiErrorText(proxyQuery.error)}
                    <button
                      type="button"
                      className="button ghost"
                      onClick={() => void proxyQuery.refetch()}
                      disabled={proxyQuery.isFetching}
                    >
                      {proxyQuery.isFetching ? "重试中…" : "重试"}
                    </button>
                  </span>
                </div>
              )}
              {proxyError && (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>{proxyError}</span>
                </div>
              )}

              <div className="proxy-list-head">
                <span>
                  代理列表（{proxyEntries.length}/{MAX_PROXIES}）
                </span>
                <span>{enabledProxyCount} 启用</span>
              </div>
              {proxyEntries.length > 0 ? (
                <ul className="proxy-edit-list">
                  {proxyEntries.map((entry, index) => {
                    const result = proxyTestResults[index];
                    return (
                      <li
                        className="proxy-edit-item site-probe-proxy-item"
                        key={entry.key}
                      >
                        <label className="switch" title="启用此代理">
                          <input
                            type="checkbox"
                            checked={entry.enabled}
                            disabled={proxyDisabled}
                            onChange={() => toggleProxy(index)}
                            aria-label={`启用拨测代理 ${entry.displayUrl}`}
                          />
                          <span aria-hidden="true" />
                        </label>
                        <code title={entry.displayUrl}>
                          {entry.displayUrl}
                        </code>
                        {result && (
                          <span
                            className={`site-probe-proxy-test ${
                              result.ok ? "is-ok" : "is-bad"
                            }`}
                            title={
                              result.ok
                                ? `DoH 测试成功，耗时 ${result.elapsed_ms}ms`
                                : result.error || "连接失败"
                            }
                          >
                            {result.ok
                              ? `可用 · ${result.elapsed_ms}ms`
                              : `失败：${result.error || "连接失败"}`}
                          </span>
                        )}
                        <button
                          type="button"
                          className="icon-button"
                          onClick={() => removeProxy(index)}
                          disabled={proxyDisabled}
                          aria-label={`删除拨测代理 ${entry.displayUrl}`}
                          title="删除此代理"
                        >
                          <Trash2 size={15} aria-hidden="true" />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="proxy-empty">
                  还没有拨测代理。可粘贴添加，或点击下方本地端口快捷填入。
                </p>
              )}

              <div className="proxy-add-row site-probe-proxy-add-row">
                <textarea
                  id="site-probe-proxy-add-url"
                  rows={2}
                  value={proxyNewUrl}
                  onChange={(event) => {
                    setProxyNewUrl(event.target.value);
                    if (proxyError) setProxyError("");
                  }}
                  placeholder="http://127.0.0.1:7897"
                  spellCheck={false}
                  autoComplete="off"
                  disabled={proxyDisabled}
                  aria-label="新增拨测代理地址"
                  aria-describedby="site-probe-proxy-add-hint"
                />
                <button
                  type="button"
                  className="button"
                  onClick={addProxies}
                  disabled={proxyDisabled || !proxyNewUrl.trim()}
                >
                  <Plus size={14} aria-hidden="true" />
                  添加
                </button>
              </div>
              <span className="field-hint" id="site-probe-proxy-add-hint">
                每行一个，支持 http:// 或 https:// 与 user:pass@host:port；已有地址修改需删除后重新添加（凭据不回显）。
              </span>
              <div className="site-probe-proxy-presets">
                <span className="field-hint">本地代理快捷添加：</span>
                {LOCAL_PROXY_PRESETS.map((preset) => (
                  <button
                    type="button"
                    className="button ghost site-probe-proxy-preset"
                    key={preset.url}
                    onClick={() => addPresetProxy(preset.url)}
                    disabled={proxyDisabled}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
              {discoverySummary && (
                <div
                  className="site-probe-discovered"
                  data-site-probe-discovered
                  ref={discoveredRef}
                >
                  <div className="site-probe-discovered-head">
                    <strong>发现的本机代理</strong>
                    <span className="field-hint">
                      已检查 {discoverySummary.discovered} 个候选端口
                      {discoverySummary.skipped > 0
                        ? `，跳过 ${discoverySummary.skipped} 个不可用或非 HTTP 端口`
                        : ""}
                    </span>
                  </div>
                  {discoveredProxies.length > 0 ? (
                    <ul className="site-probe-discovered-list">
                      {discoveredProxies.map((candidate) => {
                        const added = discoveredAlreadyAdded(candidate.url);
                        return (
                          <li
                            className="site-probe-discovered-item"
                            key={candidate.url}
                            data-discovered-proxy={candidate.url}
                          >
                            <div className="site-probe-discovered-copy">
                              <code>{candidate.url}</code>
                              <span className="field-hint">
                                {candidate.label} · 可用 {candidate.elapsed_ms}ms
                              </span>
                            </div>
                            <button
                              type="button"
                              className="button ghost site-probe-proxy-preset"
                              onClick={() => addPresetProxy(candidate.url)}
                              disabled={proxyDisabled || added}
                              aria-label={`添加发现的本机代理 ${candidate.url}`}
                            >
                              {added ? "已添加" : "添加"}
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <p className="proxy-empty">
                      {discoverySummary.discovered === 0
                        ? "未发现本机代理进程或 mihomo 端口；请确认代理已在本机运行，或手动填写。"
                        : "未发现可用的本机 HTTP 代理；请确认代理已启动并监听 HTTP 端口，或手动填写。"}
                    </p>
                  )}
                </div>
              )}
              <p className="site-probe-dialog-note site-probe-proxy-note">
                <ShieldCheck size={15} aria-hidden="true" />
                <span>
                  拨测代理保存到本机 SQLite，重启后保留；地址脱敏显示，凭据不进入日志、审计、导出与 API
                  响应。仅支持 HTTP/HTTPS，SOCKS5 端口请改用客户端提供的 HTTP 端口；“发现本机代理”只读扫描本机进程与 mihomo
                  配置/控制 API，不保存结果；“测试连通性”经代理查询一次 DoH。
                </span>
              </p>
            </div>

            <p className="site-probe-dialog-note">
              每轮最多 4 个站点并发；轻量 HEAD 收到任一 HTTP 响应（含
              405/501）即视为可达，无响应时连接或 TLS 错误同协议回退 GET
              一次；首页慢、超时或 5xx 不判失败。历史默认保留 30 天。
            </p>
          </div>
          <footer className="modal-actions">
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={modalBusy}
            >
              取消
            </button>
            <button
              type="submit"
              className="button primary"
              disabled={busy || proxyTesting || !proxyLoaded}
              title={
                !proxyLoaded ? "拨测代理配置尚未读取完成" : undefined
              }
            >
              {modalBusy ? (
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
                    <th scope="col">触发 / 出口 / 方式</th>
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
                        {siteProbeEgressLabel(item.egress_mode)} ·{" "}
                        {siteProbeModeLabel(item.probe_mode)}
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
