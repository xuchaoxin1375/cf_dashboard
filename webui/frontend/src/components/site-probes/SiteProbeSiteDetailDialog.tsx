import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Loader2,
  Play,
  Radar,
  RefreshCw,
  Save,
  X,
} from "lucide-react";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import type {
  ApiSiteProbeEgressOverride,
  ApiSiteProbeModeOverride,
  ApiSiteProbeOkStandardOverride,
  ApiSiteProbeSettings,
  ApiSiteProbeSite,
} from "../../types";
import { useSiteProbeHistory } from "../../api/hooks";
import { apiErrorText } from "../../shared/errors";
import {
  DEFAULT_SITE_PROBE_PATH,
  SITE_PROBE_MODES,
  SITE_PROBE_OK_STANDARDS,
  formatSiteProbeTime,
  siteProbeDnsDetail,
  siteProbeDohLabel,
  siteProbeEffectiveEgress,
  siteProbeEffectiveOkStandard,
  siteProbeEffectiveProbeMode,
  siteProbeEgressLabel,
  siteProbeEgressOverrideFieldLabel,
  siteProbeHomeTone,
  siteProbeHttpDetail,
  siteProbeModeLabel,
  siteProbeModeOverrideLabel,
  siteProbeOkStandardLabel,
  siteProbeOkStandardOverrideLabel,
  siteProbePathError,
  siteProbeResultReason,
  siteProbeSourceLabel,
  siteProbeTimingBreakdown,
  siteProbeTotalElapsedLabel,
  siteProbeTriggerLabel,
  siteProbeVerdictLabel,
  siteProbeVerdictTone,
} from "../../shared/siteProbes";
import { useDialogFocus } from "../../shared/useDialogFocus";

export type SiteDetailSavePayload = {
  note: string;
  enabled: boolean;
  probe_mode_override: ApiSiteProbeModeOverride;
  probe_path_override: string;
  ok_standard_override: ApiSiteProbeOkStandardOverride;
  egress_override: ApiSiteProbeEgressOverride;
};

export function SiteProbeSiteDetailDialog({
  site,
  livePreview = false,
  settings,
  siteBusy,
  onClose,
  onSave,
  onRun,
}: {
  site: ApiSiteProbeSite;
  livePreview?: boolean;
  settings: ApiSiteProbeSettings;
  siteBusy: boolean;
  onClose: () => void;
  onSave: (payload: SiteDetailSavePayload) => Promise<void>;
  onRun: (site: ApiSiteProbeSite) => void;
}) {
  const [note, setNote] = useState(site.note);
  const [enabled, setEnabled] = useState(site.enabled);
  const [probeModeOverride, setProbeModeOverride] =
    useState<ApiSiteProbeModeOverride>(site.probe_mode_override);
  const [probePathOverride, setProbePathOverride] = useState(
    site.probe_path_override ?? "",
  );
  const [okStandardOverride, setOkStandardOverride] =
    useState<ApiSiteProbeOkStandardOverride>(
      site.ok_standard_override ?? "inherit",
    );
  const [egressOverride, setEgressOverride] =
    useState<ApiSiteProbeEgressOverride>(site.egress_override);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  busyRef.current = busy;
  const historyQuery = useSiteProbeHistory(site.id);

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);
  const latest = site.latest_result;
  const tone = siteProbeVerdictTone(latest?.verdict);
  const effectiveEgress = siteProbeEffectiveEgress(
    { egress_override: egressOverride, latest_result: latest },
    settings.egress_mode,
  );
  const effectiveProbeMode = siteProbeEffectiveProbeMode(
    { probe_mode_override: probeModeOverride },
    settings.probe_mode,
  );
  const effectiveProbePath =
    probePathOverride.trim() || DEFAULT_SITE_PROBE_PATH;
  const effectiveOkStandard = siteProbeEffectiveOkStandard(
    { ok_standard_override: okStandardOverride },
    settings.ok_standard,
  );
  const proxyActive = settings.proxy.active;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const pathError = siteProbePathError(probePathOverride);
    if (pathError) {
      setError(pathError);
      document.getElementById("site-probe-detail-path")?.focus();
      return;
    }
    if (egressOverride === "proxy" && !proxyActive) {
      setError(
        "该站点覆盖为单站拨测代理池，但当前没有启用的拨测代理；请先在“出口配置”启用代理，或改为跟随默认/直连。",
      );
      document.getElementById("site-probe-detail-egress")?.focus();
      return;
    }
    setError("");
    setSuccess("");
    setBusy(true);
    try {
      await onSave({
        note: note.trim(),
        enabled,
        probe_mode_override: probeModeOverride,
        probe_path_override: probePathOverride.trim(),
        ok_standard_override: okStandardOverride,
        egress_override: egressOverride,
      });
      setSuccess("单站设置已保存，后续轮次将使用新的生效参数。");
    } catch (cause) {
      setError(apiErrorText(cause));
    } finally {
      setBusy(false);
      busyRef.current = false;
    }
  }

  const historyItems = (historyQuery.data?.items ?? []).slice(0, 5);

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal site-probe-detail-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="site-probe-detail-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="site-probe-detail-title">
              <Radar size={16} aria-hidden="true" /> 站点详情
            </h2>
            <p className="modal-subtitle">
              <strong>{site.host}</strong> · 来源：{siteProbeSourceLabel(site)}
            </p>
          </div>
          <a
            className="button ghost site-probe-open-site"
            href={`https://${site.host}/`}
            target="_blank"
            rel="noopener noreferrer"
            title="在浏览器新标签页打开网站（不作为检测项）"
            data-site-probe-open-site={site.host}
          >
            <ExternalLink size={14} aria-hidden="true" />
            打开网站
          </a>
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
          <div className="modal-body site-probe-dialog-body site-probe-detail-body">
            {error && (
              <div className="inline-warning" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
            {success && (
              <div className="inline-success" role="status">
                <CheckCircle2 size={16} aria-hidden="true" />
                <span>{success}</span>
              </div>
            )}

            <section className="site-probe-detail-section" aria-label="最新结论">
              <div className="site-probe-detail-headline">
                <span className={`site-probe-verdict ${tone}`}>
                  {siteProbeVerdictLabel(latest?.verdict)}
                </span>
                <span className="site-probe-detail-reason">
                  {siteProbeResultReason(latest)}
                </span>
              </div>
              {livePreview && (
                <div
                  className="site-probe-detail-live-note"
                  role="note"
                  data-site-probe-detail-live
                >
                  当前显示本轮拨测已完成的结果并已实时计入概览指标；历史记录与连续异常将在本轮结束后写入。
                </div>
              )}
              <div className="site-probe-detail-meta">
                <span>
                  <Clock size={12} aria-hidden="true" />
                  最近拨测：
                  {latest ? formatSiteProbeTime(latest.checked_at) : "尚未拨测"}
                </span>
                {latest && (
                  <span title={siteProbeTimingBreakdown(latest)}>
                    耗时：{siteProbeTotalElapsedLabel(latest)}（
                    {siteProbeTimingBreakdown(latest)}）
                  </span>
                )}
                <span>
                  触发 / 出口 / 方式 / 路径：
                  {latest
                    ? `${siteProbeTriggerLabel(latest.trigger)} · ${siteProbeEgressLabel(latest.egress_mode)} · ${siteProbeModeLabel(latest.probe_mode)} · ${latest.probe_path || DEFAULT_SITE_PROBE_PATH}`
                    : "—"}
                </span>
                <span>
                  结果判定标准：
                  {latest
                    ? siteProbeOkStandardLabel(latest.ok_standard)
                    : "—"}
                </span>
                {site.consecutive_failures > 0 && (
                  <span className="is-warn">
                    连续异常 {site.consecutive_failures} 次，起始于{" "}
                    {formatSiteProbeTime(site.first_failure_at)}
                  </span>
                )}
                {!site.enabled && (
                  <span className="is-warn">
                    已暂停自动拨测（不参与定时与“全部启用”，仍可手动拨测）
                  </span>
                )}
              </div>
            </section>

            <section
              className="site-probe-detail-grid"
              aria-label="阶段明细与测量条件"
            >
              <div className="site-probe-detail-card">
                <h3>DNS 解析</h3>
                <p>
                  {latest
                    ? siteProbeDnsDetail(latest.dns).replace(/\n/g, "；")
                    : "尚无解析结果"}
                </p>
              </div>
              <div className="site-probe-detail-card">
                <h3>探测路径</h3>
                <p>
                  {latest
                    ? siteProbeHttpDetail(latest.robots).replace(/\n/g, "；")
                    : `生效路径：${effectiveProbePath}；尚无探测结果`}
                </p>
              </div>
              <div
                className={`site-probe-detail-card ${
                  latest ? siteProbeHomeTone(latest.home) : ""
                }`}
              >
                <h3>首页（参考，仅显式启用时探测）</h3>
                <p>
                  {latest
                    ? siteProbeHttpDetail(latest.home).replace(/\n/g, "；")
                    : "默认快速模式跳过首页；如需查看真实页面请点击“打开网站”。"}
                </p>
              </div>
              <div className="site-probe-detail-card">
                <h3>生效测量条件</h3>
                <p>
                  出口：{siteProbeEgressLabel(effectiveEgress)}（
                  {siteProbeEgressOverrideFieldLabel(egressOverride)}）；探测方式：
                  {siteProbeModeLabel(effectiveProbeMode)}（
                  {siteProbeModeOverrideLabel(probeModeOverride)}）；判定标准：
                  {siteProbeOkStandardLabel(effectiveOkStandard)}（
                  {siteProbeOkStandardOverrideLabel(okStandardOverride)}）；探测路径：
                  {effectiveProbePath}；DoH：
                  {siteProbeDohLabel(settings.doh_provider)}。
                </p>
              </div>
            </section>

            <section
              className="site-probe-detail-section site-probe-detail-form"
              aria-label="单站设置"
            >
              <h3>单站设置</h3>
              <label className="field" htmlFor="site-probe-detail-note">
                <span>备注</span>
                <input
                  id="site-probe-detail-note"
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
              <label className="switch-row">
                <span className="switch-copy">
                  <strong>参与自动拨测</strong>
                  <small>
                    关闭后不参与定时与“全部启用”拨测；历史保留，仍可单独或勾选后手动拨测。
                  </small>
                </span>
                <span className="switch">
                  <input
                    type="checkbox"
                    checked={enabled}
                    disabled={busy}
                    onChange={(event) => setEnabled(event.target.checked)}
                    aria-label="参与自动拨测"
                  />
                  <span aria-hidden="true" />
                </span>
              </label>
              <div className="form-grid">
                <label className="field" htmlFor="site-probe-detail-mode">
                  <span>探测方式覆盖</span>
                  <select
                    id="site-probe-detail-mode"
                    value={probeModeOverride}
                    onChange={(event) =>
                      setProbeModeOverride(
                        event.target.value as ApiSiteProbeModeOverride,
                      )
                    }
                    disabled={busy}
                  >
                    <option value="inherit">
                      跟随全局默认（
                      {siteProbeModeLabel(settings.probe_mode)}）
                    </option>
                    {SITE_PROBE_MODES.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field" htmlFor="site-probe-detail-standard">
                  <span>正常判定标准覆盖</span>
                  <select
                    id="site-probe-detail-standard"
                    value={okStandardOverride}
                    onChange={(event) =>
                      setOkStandardOverride(
                        event.target.value as ApiSiteProbeOkStandardOverride,
                      )
                    }
                    disabled={busy}
                    aria-describedby="site-probe-detail-standard-hint"
                    data-site-probe-detail-standard
                  >
                    <option value="inherit">
                      跟随全局默认（
                      {siteProbeOkStandardLabel(settings.ok_standard)}）
                    </option>
                    {SITE_PROBE_OK_STANDARDS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                  <span
                    className="field-hint"
                    id="site-probe-detail-standard-hint"
                  >
                    仅影响之后创建的轮次；停放/投诉特征始终独立判疑似停止解析。
                  </span>
                </label>
                <label className="field" htmlFor="site-probe-detail-path">
                  <span>探测路径覆盖（健康检查路径）</span>
                  <input
                    id="site-probe-detail-path"
                    value={probePathOverride}
                    maxLength={200}
                    onChange={(event) =>
                      setProbePathOverride(event.target.value)
                    }
                    placeholder="/robots.txt"
                    autoComplete="off"
                    spellCheck={false}
                    disabled={busy}
                    aria-describedby="site-probe-detail-path-hint"
                  />
                  <span className="field-hint" id="site-probe-detail-path-hint">
                    留空使用默认 {DEFAULT_SITE_PROBE_PATH}；可填后端健康检查路径（如
                    /healthz），仅同主机路径且不读取正文。
                  </span>
                </label>
                <label className="field" htmlFor="site-probe-detail-egress">
                  <span>出口覆盖</span>
                  <select
                    id="site-probe-detail-egress"
                    value={egressOverride}
                    onChange={(event) =>
                      setEgressOverride(
                        event.target.value as ApiSiteProbeEgressOverride,
                      )
                    }
                    disabled={busy}
                  >
                    <option value="inherit">
                      跟随全局默认（{siteProbeEgressLabel(settings.egress_mode)}）
                    </option>
                    <option value="direct">单站直连</option>
                    <option value="proxy">单站拨测代理池</option>
                  </select>
                  <span className="field-hint">
                    优先级：单次拨测选择 &gt; 单站覆盖 &gt; 全局默认。
                    {egressOverride === "proxy" && !proxyActive
                      ? " 当前没有启用的拨测代理，保存会被拒绝。"
                      : ""}
                  </span>
                </label>
              </div>
            </section>

            <section
              className="site-probe-detail-section"
              aria-label="最近历史"
            >
              <h3>最近历史（最近 5 条）</h3>
              {historyQuery.isPending ? (
                <div className="site-probe-dialog-loading" role="status">
                  <Loader2 size={16} className="spin" aria-hidden="true" />
                  正在读取历史结果…
                </div>
              ) : historyQuery.isError ? (
                <div className="inline-warning" role="alert">
                  <AlertTriangle size={16} aria-hidden="true" />
                  <span>
                    读取历史失败：{apiErrorText(historyQuery.error)}
                    <button
                      type="button"
                      className="button ghost"
                      onClick={() => void historyQuery.refetch()}
                      disabled={historyQuery.isFetching}
                    >
                      {historyQuery.isFetching ? (
                        <Loader2 size={14} className="spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw size={14} aria-hidden="true" />
                      )}
                      {historyQuery.isFetching ? "重试中…" : "重试"}
                    </button>
                  </span>
                </div>
              ) : historyItems.length === 0 ? (
                <p className="field-hint">
                  暂无拨测历史；发起拨测后结果会保留 30 天。
                </p>
              ) : (
                <div
                  className="zone-result-scroll site-probe-history-wrap"
                  role="region"
                  aria-label="最近拨测历史"
                  tabIndex={0}
                >
                  <table className="zone-result-table site-probe-history-table">
                    <thead>
                      <tr>
                        <th scope="col">检查时间</th>
                        <th scope="col">触发 / 出口 / 方式 / 标准 / 路径</th>
                        <th scope="col">结论</th>
                        <th scope="col">耗时</th>
                        <th scope="col">原因</th>
                      </tr>
                    </thead>
                    <tbody>
                      {historyItems.map((item, index) => (
                        <tr key={`${item.checked_at}-${index}`}>
                          <td>{formatSiteProbeTime(item.checked_at)}</td>
                          <td>
                            {siteProbeTriggerLabel(item.trigger)} ·{" "}
                            {siteProbeEgressLabel(item.egress_mode)} ·{" "}
                            {siteProbeModeLabel(item.probe_mode)} ·{" "}
                            {siteProbeOkStandardLabel(item.ok_standard)} ·{" "}
                            {item.probe_path || DEFAULT_SITE_PROBE_PATH}
                          </td>
                          <td>
                            <span
                              className={`site-probe-verdict ${siteProbeVerdictTone(
                                item.verdict,
                              )}`}
                            >
                              {siteProbeVerdictLabel(item.verdict)}
                            </span>
                          </td>
                          <td title={siteProbeTimingBreakdown(item)}>
                            {siteProbeTotalElapsedLabel(item)}
                          </td>
                          <td>{siteProbeResultReason(item)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
          <footer className="modal-actions site-probe-detail-actions">
            <button
              type="button"
              className="button ghost"
              onClick={requestClose}
              disabled={busy}
            >
              关闭
            </button>
            <span className="modal-actions-spacer" />
            <button
              type="button"
              className="button"
              onClick={() => onRun(site)}
              disabled={busy || siteBusy}
              title={
                siteBusy
                  ? "该站点正在拨测中"
                  : "立即手动拨测该站点（不受自动拨测暂停影响）"
              }
              data-site-probe-detail-run
            >
              <Play size={14} aria-hidden="true" />
              立即拨测
            </button>
            <button
              type="submit"
              className="button primary"
              disabled={busy}
            >
              {busy ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <Save size={14} aria-hidden="true" />
              )}
              {busy ? "保存中…" : "保存修改"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}
