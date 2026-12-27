import {
  Activity,
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Loader2,
  Plus,
  Radar,
  RefreshCw,
  Save,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  useDiscoverSiteProbeProxy,
  useSiteProbeProxy,
  useTestSiteProbeProxy,
  useUpdateSiteProbeProxy,
  useUpdateSiteProbeSettings,
} from "../../api/hooks";
import type {
  ApiSiteProbeProxyConfig,
  ApiSiteProbeProxyDiscoverCandidate,
  ApiSiteProbeProxyInput,
  ApiSiteProbeProxyTestResult,
  ApiSiteProbeSettings,
  ApiSiteProbeSite,
} from "../../types";
import { apiErrorText } from "../../shared/errors";
import {
  MAX_PROXIES,
  displayProxyUrl,
  parseProxyLines,
} from "../../shared/proxy";
import {
  formatSiteProbeRelativeTime,
  formatSiteProbeTime,
} from "../../shared/siteProbes";

type DraftProxyEntry = {
  key: string;
  id?: string;
  url?: string;
  displayUrl: string;
  enabled: boolean;
};

function discoveredCandidateGroup(
  candidate: ApiSiteProbeProxyDiscoverCandidate,
): string {
  const group = candidate.group?.trim();
  if (group) return group;
  const prefix = candidate.label.split(" · ")[0]?.trim();
  return prefix || "本机代理";
}

function discoveredCandidateName(
  candidate: ApiSiteProbeProxyDiscoverCandidate,
): string {
  const name = candidate.name?.trim();
  if (name) return name;
  const parts = candidate.label.split(" · ");
  return parts.length > 1 ? parts.slice(1).join(" · ") : candidate.label;
}

function discoveredCandidateHost(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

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

export function SiteProbeEgressPanel({
  settings,
  sites,
  onNotify,
}: {
  settings: ApiSiteProbeSettings;
  sites: ApiSiteProbeSite[];
  onNotify: (message: string) => void;
}) {
  const proxyQuery = useSiteProbeProxy();
  const updateProxy = useUpdateSiteProbeProxy();
  const updateSettings = useUpdateSiteProbeSettings();
  const testProxy = useTestSiteProbeProxy();
  const discoverProxy = useDiscoverSiteProbeProxy();

  const [egressMode, setEgressMode] = useState<"direct" | "proxy">(
    settings.egress_mode,
  );
  const [entries, setEntries] = useState<DraftProxyEntry[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const hydratedRef = useRef(false);
  hydratedRef.current = hydrated;
  const proxyKeySeq = useRef(0);
  const discoveredRef = useRef<HTMLDivElement | null>(null);

  const [newUrl, setNewUrl] = useState("");
  const [error, setError] = useState("");
  const [proxyError, setProxyError] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [verifyDiscovery, setVerifyDiscovery] = useState(false);
  const [proxySectionExpanded, setProxySectionExpanded] = useState(
    () =>
      settings.egress_mode === "proxy" ||
      sites.some((site) => site.egress_override === "proxy"),
  );
  const [discoveredProxies, setDiscoveredProxies] = useState<
    ApiSiteProbeProxyDiscoverCandidate[]
  >([]);
  const [selectedDiscoveredGroup, setSelectedDiscoveredGroup] = useState("");
  const [selectedDiscoveredUrl, setSelectedDiscoveredUrl] = useState("");
  const [discoverySummary, setDiscoverySummary] = useState<{
    discovered: number;
    skipped: number;
    verified: boolean;
    checkedAt: string;
  } | null>(null);
  const [testResults, setTestResults] = useState<
    Record<number, ApiSiteProbeProxyTestResult>
  >({});
  const [testCheckedAt, setTestCheckedAt] = useState("");
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!proxyQuery.data || hydratedRef.current) return;
    setEntries(draftProxyEntries(proxyQuery.data));
    setHydrated(true);
  }, [proxyQuery.data]);

  useEffect(() => {
    setEgressMode(settings.egress_mode);
  }, [settings.updated_at]);

  useEffect(() => {
    if (discoverySummary) {
      discoveredRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [discoverySummary]);

  const proxyLoaded = Boolean(proxyQuery.data);
  const enabledCount = entries.filter((entry) => entry.enabled).length;
  const busy = saving || testing || discovering;
  const proxyDisabled = busy || !proxyLoaded;
  const siteProxyOverrideCount = sites.filter(
    (site) => site.egress_override === "proxy",
  ).length;
  const proxyRequired = egressMode === "proxy" || siteProxyOverrideCount > 0;
  const showProxySection = proxySectionExpanded || proxyRequired;
  const proxyBlocked = proxyLoaded && proxyRequired && enabledCount === 0;
  const proxyHint = !proxyLoaded
    ? "正在读取拨测代理配置…"
    : proxyRequired
      ? enabledCount > 0
        ? `当前将启用 ${enabledCount}/${entries.length} 个拨测代理`
        : entries.length > 0
          ? "拨测代理均已关闭"
          : "尚未配置拨测代理"
      : entries.length > 0
        ? `当前直连，不经过代理池（已保存 ${entries.length} 个代理，${enabledCount} 启用）`
        : "当前直连，不经过代理池（尚未配置拨测代理）";

  useEffect(() => {
    if (proxyRequired) setProxySectionExpanded(true);
  }, [proxyRequired]);

  function clearTestResults() {
    setTestResults({});
    setTestCheckedAt("");
  }

  function appendProxyUrls(urls: string[]): boolean {
    const known = new Set<string>();
    for (const entry of entries) {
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
    if (entries.length + additions.length > MAX_PROXIES) {
      setProxyError(`代理数量最多 ${MAX_PROXIES} 个`);
      return false;
    }
    setEntries((current) => [
      ...current,
      ...additions.map((url) => ({
        key: `new-${++proxyKeySeq.current}`,
        url,
        displayUrl: displayProxyUrl(url),
        enabled: true,
      })),
    ]);
    setProxyError("");
    clearTestResults();
    setError("");
    return true;
  }

  function addProxies() {
    if (proxyDisabled) return;
    const parsed = parseProxyLines(newUrl, {
      emptyError: "请输入要添加的拨测代理地址",
    });
    if (parsed.error) {
      setProxyError(parsed.error);
      document.getElementById("site-probe-proxy-add-url")?.focus();
      return;
    }
    if (appendProxyUrls(parsed.urls)) {
      setNewUrl("");
      document.getElementById("site-probe-proxy-add-url")?.focus();
    }
  }

  function addDiscoveredProxy(url: string) {
    if (proxyDisabled) return;
    appendProxyUrls([url]);
  }

  function discoveredAlreadyAdded(url: string): boolean {
    return entries.some(
      (entry) => entry.displayUrl === url || entry.url === url,
    );
  }

  function groupDiscoveredProxies(
    items: ApiSiteProbeProxyDiscoverCandidate[],
  ): Array<{
    group: string;
    items: ApiSiteProbeProxyDiscoverCandidate[];
  }> {
    const grouped = new Map<
      string,
      ApiSiteProbeProxyDiscoverCandidate[]
    >();
    for (const candidate of items) {
      const group = discoveredCandidateGroup(candidate);
      const existing = grouped.get(group);
      if (existing) existing.push(candidate);
      else grouped.set(group, [candidate]);
    }
    return Array.from(grouped, ([group, groupItems]) => ({
      group,
      items: groupItems,
    }));
  }

  async function discoverLocalProxies() {
    if (proxyDisabled) return;
    setDiscovering(true);
    setProxyError("");
    setError("");
    setDiscoveredProxies([]);
    setSelectedDiscoveredGroup("");
    setSelectedDiscoveredUrl("");
    setDiscoverySummary(null);
    try {
      const response = await discoverProxy.mutateAsync({
        dohProvider: settings.doh_provider,
        verifyConnectivity: verifyDiscovery,
      });
      setDiscoveredProxies(response.candidates);
      setDiscoverySummary({
        discovered: response.discovered,
        skipped: response.skipped,
        verified: response.verified,
        checkedAt: response.checked_at,
      });
      const groups = groupDiscoveredProxies(response.candidates);
      const firstGroup = groups[0];
      if (firstGroup) {
        const preferred =
          firstGroup.items.find(
            (candidate) => !discoveredAlreadyAdded(candidate.url),
          ) ?? firstGroup.items[0];
        setSelectedDiscoveredGroup(firstGroup.group);
        setSelectedDiscoveredUrl(preferred?.url ?? "");
      }
    } catch (cause) {
      setProxyError("发现本机代理失败：" + apiErrorText(cause));
    } finally {
      setDiscovering(false);
    }
  }

  function toggleProxy(index: number) {
    if (proxyDisabled) return;
    setEntries((current) =>
      current.map((entry, position) =>
        position === index ? { ...entry, enabled: !entry.enabled } : entry,
      ),
    );
    setProxyError("");
    setError("");
  }

  function removeProxy(index: number) {
    if (proxyDisabled) return;
    setEntries((current) =>
      current.filter((_, position) => position !== index),
    );
    clearTestResults();
    setProxyError("");
    setError("");
    document.getElementById("site-probe-proxy-add-url")?.focus();
  }

  async function testProxyConnectivity() {
    if (proxyDisabled || entries.length === 0) return;
    if (entries.some((entry) => !entry.id && !entry.url)) {
      setProxyError("代理地址不完整，请删除后重新添加");
      return;
    }
    setProxyError("");
    setError("");
    setTesting(true);
    setTestResults({});
    setTestCheckedAt("");
    try {
      const response = await testProxy.mutateAsync({
        entries: entries.map(proxyInputFromDraft),
        doh_provider: settings.doh_provider,
      });
      const next: Record<number, ApiSiteProbeProxyTestResult> = {};
      for (const item of response.results) next[item.index] = item;
      setTestResults(next);
      setTestCheckedAt(response.checked_at);
    } catch (cause) {
      setProxyError("测试拨测代理失败：" + apiErrorText(cause));
    } finally {
      setTesting(false);
    }
  }

  async function saveConfig() {
    if (busy) return;
    if (!proxyLoaded) {
      setError("拨测代理配置尚未读取完成，请稍后重试");
      return;
    }
    if (entries.some((entry) => !entry.id && !entry.url)) {
      setError("拨测代理地址不完整，请删除后重新添加");
      return;
    }
    if (egressMode === "proxy" && enabledCount === 0) {
      setError(
        "默认出口选择拨测代理池时至少需要一个启用的拨测代理，请先添加并启用代理，或改为直连。",
      );
      document.getElementById("site-probe-proxy-add-url")?.focus();
      return;
    }
    if (siteProxyOverrideCount > 0 && enabledCount === 0) {
      setError(
        `当前有 ${siteProxyOverrideCount} 个站点覆盖为单站拨测代理池，至少需要保留一个启用的拨测代理，否则拒绝保存且不会回退直连。`,
      );
      document.getElementById("site-probe-proxy-add-url")?.focus();
      return;
    }
    setError("");
    setProxyError("");
    setSaving(true);
    const inputs = entries.map(proxyInputFromDraft);
    const settingsPayload = {
      schedule_enabled: settings.schedule_enabled,
      schedule_interval_minutes: settings.schedule_interval_minutes,
      egress_mode: egressMode,
      doh_provider: settings.doh_provider,
      probe_mode: settings.probe_mode,
    };
    try {
      let savedProxy: ApiSiteProbeProxyConfig | null = null;
      if (settings.egress_mode === "proxy" && egressMode === "direct") {
        await updateSettings.mutateAsync(settingsPayload);
        savedProxy = await updateProxy.mutateAsync({ entries: inputs });
      } else {
        savedProxy = await updateProxy.mutateAsync({ entries: inputs });
        if (egressMode !== settings.egress_mode) {
          await updateSettings.mutateAsync(settingsPayload);
        }
      }
      if (savedProxy) {
        setEntries(draftProxyEntries(savedProxy));
        clearTestResults();
      }
      setEgressMode(egressMode);
      if (egressMode === "direct" && siteProxyOverrideCount === 0) {
        setProxySectionExpanded(false);
      }
      onNotify("已保存拨测出口配置");
    } catch (cause) {
      setError(apiErrorText(cause));
    } finally {
      setSaving(false);
    }
  }

  const discoveredGroups = groupDiscoveredProxies(discoveredProxies);
  const selectedDiscovered =
    discoveredProxies.find(
      (candidate) => candidate.url === selectedDiscoveredUrl,
    ) ??
    discoveredGroups.find((item) => item.group === selectedDiscoveredGroup)
      ?.items[0] ??
    discoveredProxies[0];
  const selectedDiscoveredGroupName = selectedDiscovered
    ? discoveredCandidateGroup(selectedDiscovered)
    : selectedDiscoveredGroup;
  const selectedGroupOptions =
    discoveredGroups.find(
      (item) => item.group === selectedDiscoveredGroupName,
    )?.items ?? [];
  const selectedDiscoveredAdded = selectedDiscovered
    ? discoveredAlreadyAdded(selectedDiscovered.url)
    : false;

  function chooseDiscoveredGroup(group: string) {
    const items =
      discoveredGroups.find((item) => item.group === group)?.items ?? [];
    const preferred =
      items.find((candidate) => !discoveredAlreadyAdded(candidate.url)) ??
      items[0];
    setSelectedDiscoveredGroup(group);
    setSelectedDiscoveredUrl(preferred?.url ?? "");
  }

  return (
    <section className="panel wide site-probe-egress-panel" aria-label="出口配置">
      <div className="site-probe-tab-head">
        <div>
          <h2>出口配置</h2>
          <p className="page-sub">
            独立维护拨测专用默认出口与代理列表，仅作用于网站拨测，不混入
            Cloudflare API 出口代理。
          </p>
        </div>
      </div>
      <div className="site-probe-egress-body">
        {error && (
          <div className="inline-warning" role="alert">
            <AlertTriangle size={16} aria-hidden="true" />
            <span>{error}</span>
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
                {proxyQuery.isFetching ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <RefreshCw size={14} aria-hidden="true" />
                )}
                {proxyQuery.isFetching ? "重试中…" : "重试"}
              </button>
            </span>
          </div>
        )}
        {!proxyLoaded && proxyQuery.isPending && (
          <div className="site-probe-dialog-loading" role="status">
            <Loader2 size={16} className="spin" aria-hidden="true" />
            正在读取拨测代理配置…
          </div>
        )}
        <div className="site-probe-egress-grid">
          <label className="field" htmlFor="site-probe-default-egress">
            <span>默认出口模式</span>
            <select
              id="site-probe-default-egress"
              value={egressMode}
              onChange={(event) =>
                setEgressMode(event.target.value as "direct" | "proxy")
              }
              disabled={busy || !proxyLoaded}
              data-site-probe-default-egress
            >
              <option value="direct">直连（从部署服务器出口）</option>
              <option value="proxy">
                走拨测代理池（独立于 Cloudflare API）
              </option>
            </select>
            <span className="field-hint">
              {proxyHint}
              {siteProxyOverrideCount > 0
                ? `；另有 ${siteProxyOverrideCount} 个站点覆盖为单站拨测代理池`
                : ""}
              。出口优先级：单次拨测选择 &gt; 单站覆盖 &gt; 全局默认。
            </span>
          </label>
          <div className="site-probe-egress-summary">
            <ShieldCheck size={16} aria-hidden="true" />
            <div>
              <strong>默认出口与代理池独立保存</strong>
              <span className="field-hint">
                地址脱敏显示，凭据不进入日志、审计、导出与接口响应；保存后重启仍保留。
              </span>
            </div>
          </div>
        </div>
        {proxyBlocked && (
          <div className="inline-warning" role="alert">
            <AlertTriangle size={16} aria-hidden="true" />
            <span>
              默认出口或单站覆盖需要拨测代理，但当前没有启用的拨测代理；保存会被拒绝，不会静默回退直连。请添加并启用至少一个代理，或先把默认出口与单站覆盖改为直连。
            </span>
          </div>
        )}

        {!showProxySection && (
          <div
            className="site-probe-proxy-collapsed"
            data-site-probe-proxy-collapsed
          >
            <div className="site-probe-proxy-collapsed-copy">
              <strong>当前使用直连，拨测不经过代理池</strong>
              <span className="field-hint">
                {entries.length > 0
                  ? `已保存 ${entries.length} 个拨测代理（${enabledCount} 启用），暂未使用。`
                  : "尚未配置拨测代理。"}
                需要预配置或维护代理池时可展开。
              </span>
            </div>
            <button
              type="button"
              className="button ghost"
              onClick={() => setProxySectionExpanded(true)}
              aria-expanded={false}
              aria-controls="site-probe-proxy-section"
              data-site-probe-proxy-expand
            >
              <ChevronDown size={14} aria-hidden="true" />
              展开配置代理池
            </button>
          </div>
        )}

        {showProxySection && (
        <div
          className="site-probe-proxy-section"
          id="site-probe-proxy-section"
          data-site-probe-proxy-section
        >
          <div className="site-probe-section-head">
            <div>
              <strong>拨测出口代理</strong>
              <span className="field-hint">
                独立保存于本机 SQLite，重启后保留；不影响 Cloudflare API
                出口代理。
              </span>
            </div>
            <div className="site-probe-proxy-actions">
              {!proxyRequired && (
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => setProxySectionExpanded(false)}
                  aria-expanded={true}
                  aria-controls="site-probe-proxy-section"
                  data-site-probe-proxy-collapse
                >
                  <ChevronUp size={14} aria-hidden="true" />
                  收起
                </button>
              )}
              <button
                type="button"
                className="button ghost"
                onClick={() => void discoverLocalProxies()}
                disabled={proxyDisabled || discovering}
                data-site-probe-proxy-discover
              >
                {discovering ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <Radar size={14} aria-hidden="true" />
                )}
                {discovering ? "发现中…" : "发现本机代理"}
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => void testProxyConnectivity()}
                disabled={proxyDisabled || entries.length === 0 || testing}
                data-site-probe-proxy-test
              >
                {testing ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <Activity size={14} aria-hidden="true" />
                )}
                {testing ? "测试中…" : "测试连通性"}
              </button>
            </div>
          </div>

          <div className="site-probe-proxy-verify-row">
            <label
              className="site-probe-proxy-verify"
              title="DoH（DNS over HTTPS）会经每个候选代理查询一次 example.com 的 A 记录，用于验证代理能否访问 HTTPS 并过滤 SOCKS 或客户端内部端口；开启后会明显变慢。"
            >
              <input
                type="checkbox"
                checked={verifyDiscovery}
                disabled={proxyDisabled || discovering}
                onChange={(event) =>
                  setVerifyDiscovery(event.target.checked)
                }
                data-site-probe-proxy-verify
              />
              <span>发现时用 DoH 验证可用性（较慢）</span>
            </label>
            <span className="field-hint">
              关闭时按本机候选可用处理；添加后可再点“测试连通性”。
            </span>
          </div>

          {proxyError && (
            <div className="inline-warning" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>{proxyError}</span>
            </div>
          )}
          <div className="proxy-list-head">
            <span>
              代理列表（{entries.length}/{MAX_PROXIES}）
            </span>
            <span
              title={
                testCheckedAt
                  ? `上次测试：${formatSiteProbeTime(testCheckedAt)}`
                  : undefined
              }
            >
              {testCheckedAt
                ? `上次测试：${formatSiteProbeRelativeTime(testCheckedAt, nowMs)}（${formatSiteProbeTime(testCheckedAt)}） · `
                : ""}
              {enabledCount} 启用
            </span>
          </div>
          {entries.length > 0 ? (
            <ul className="proxy-edit-list">
              {entries.map((entry, index) => {
                const result = testResults[index];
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
                    <code title={entry.displayUrl}>{entry.displayUrl}</code>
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
              还没有拨测代理。可粘贴添加，或点击“发现本机代理”从本机扫描结果添加。
            </p>
          )}
          <div className="proxy-add-row site-probe-proxy-add-row">
            <textarea
              id="site-probe-proxy-add-url"
              rows={2}
              value={newUrl}
              onChange={(event) => {
                setNewUrl(event.target.value);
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
              disabled={proxyDisabled || !newUrl.trim()}
            >
              <Plus size={14} aria-hidden="true" />
              添加
            </button>
          </div>
          <span className="field-hint" id="site-probe-proxy-add-hint">
            每行一个，支持 http:// 或 https:// 与
            user:pass@host:port；已有地址修改需删除后重新添加（凭据不回显）。
          </span>
          {discoverySummary && (
            <div
              className="site-probe-discovered"
              data-site-probe-discovered
              ref={discoveredRef}
            >
              <div className="site-probe-discovered-head">
                <strong>发现的本机代理</strong>
                <span
                  className="field-hint"
                  title={`上次扫描完成时间：${formatSiteProbeTime(discoverySummary.checkedAt)}`}
                >
                  {discoverySummary.verified ? (
                    <>
                      已检查 {discoverySummary.discovered} 个候选端口
                      {discoverySummary.skipped > 0
                        ? `，跳过 ${discoverySummary.skipped} 个不可用或非 HTTP 端口`
                        : ""}
                    </>
                  ) : (
                    <>
                      发现 {discoverySummary.discovered} 个本机候选（未验证可用性，按可用处理）
                    </>
                  )}
                  {discoverySummary.checkedAt
                    ? ` · 上次扫描：${formatSiteProbeRelativeTime(discoverySummary.checkedAt, nowMs)}（${formatSiteProbeTime(discoverySummary.checkedAt)}）`
                    : ""}
                </span>
              </div>
              {discoveredProxies.length > 0 && selectedDiscovered ? (
                <div className="site-probe-discovered-picker">
                  <div className="site-probe-discovered-selects">
                    <label
                      className="field"
                      htmlFor="site-probe-discovered-instance"
                    >
                      <span>
                        代理实例（{discoveredGroups.length} 个）
                      </span>
                      <select
                        id="site-probe-discovered-instance"
                        value={selectedDiscoveredGroupName}
                        onChange={(event) =>
                          chooseDiscoveredGroup(event.target.value)
                        }
                        disabled={proxyDisabled || discovering}
                        data-site-probe-discovered-group
                      >
                        {discoveredGroups.map((item) => (
                          <option key={item.group} value={item.group}>
                            {item.group}（{item.items.length} 个端口）
                          </option>
                        ))}
                      </select>
                    </label>
                    <label
                      className="field"
                      htmlFor="site-probe-discovered-port"
                    >
                      <span>
                        监听端口（{selectedGroupOptions.length} 个）
                      </span>
                      <select
                        id="site-probe-discovered-port"
                        value={selectedDiscovered.url}
                        onChange={(event) =>
                          setSelectedDiscoveredUrl(event.target.value)
                        }
                        disabled={
                          proxyDisabled ||
                          discovering ||
                          selectedGroupOptions.length <= 1
                        }
                        data-site-probe-discovered-url
                      >
                        {selectedGroupOptions.map((candidate) => (
                          <option key={candidate.url} value={candidate.url}>
                            {discoveredCandidateName(candidate)} ·{" "}
                            {discoveredCandidateHost(candidate.url)}
                            {discoveredAlreadyAdded(candidate.url)
                              ? " · 已添加"
                              : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div
                    className="site-probe-discovered-selected"
                    data-discovered-proxy={selectedDiscovered.url}
                  >
                    <div className="site-probe-discovered-copy">
                      <code>{selectedDiscovered.url}</code>
                      <span className="field-hint">
                        {discoverySummary.verified
                          ? `${selectedDiscovered.label} · 可用 ${selectedDiscovered.elapsed_ms}ms`
                          : `${selectedDiscovered.label} · 未验证（按可用处理）`}
                        {selectedDiscoveredAdded ? " · 已在代理列表" : ""}
                      </span>
                    </div>
                    <button
                      type="button"
                      className="button site-probe-proxy-preset"
                      onClick={() => addDiscoveredProxy(selectedDiscovered.url)}
                      disabled={proxyDisabled || selectedDiscoveredAdded}
                      aria-label={`添加发现的本机代理 ${selectedDiscovered.url}`}
                      data-add-discovered-proxy={selectedDiscovered.url}
                    >
                      {selectedDiscoveredAdded ? (
                        <Check size={12} aria-hidden="true" />
                      ) : (
                        <Plus size={12} aria-hidden="true" />
                      )}
                      {selectedDiscoveredAdded ? "已添加" : "添加所选"}
                    </button>
                  </div>
                </div>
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
              仅支持 HTTP/HTTPS，SOCKS5
              端口请改用客户端提供的 HTTP 端口；“发现本机代理”按需只读扫描本机进程、mihomo
              配置与控制 API，点击后才显示本次结果，不保存且刷新页面后需重新点击扫描；默认直接列出本机候选并假设可用，开启“发现时用
              DoH 验证可用性”后才会经每个候选查询一次
              DoH（较慢）；“测试连通性”同样经代理查询一次 DoH。
            </span>
          </p>
        </div>
        )}

        <div className="site-probe-egress-actions">
          <span className="field-hint">
            修改只影响之后发起的轮次；运行中的轮次沿用已冻结的出口参数。
          </span>
          <button
            type="button"
            className="button primary"
            onClick={() => void saveConfig()}
            disabled={busy || !proxyLoaded}
            data-site-probe-egress-save
          >
            {saving ? (
              <Loader2 size={14} className="spin" aria-hidden="true" />
            ) : (
              <Save size={14} aria-hidden="true" />
            )}
            {saving ? "保存中…" : "保存出口配置"}
          </button>
        </div>
      </div>
    </section>
  );
}
