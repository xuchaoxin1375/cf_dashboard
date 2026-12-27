import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Play,
  PlusCircle,
  Radar,
  Rocket,
  X,
} from "lucide-react";
import { useMemo, useRef, useState } from "react";
import {
  useBulkAddSiteProbes,
  useSiteProbes,
  useStartSiteProbeRun,
} from "../api/hooks";
import type {
  ApiSiteProbeBulkResponse,
  ApiSiteProbeEgressOverride,
  ApiSiteProbeRun,
} from "../types";
import { apiErrorText } from "../shared/errors";
import { siteProbeRunStatusLabel } from "../shared/siteProbes";
import { useDialogFocus } from "../shared/useDialogFocus";

type SendAction = "join" | "run" | "join-run";

type SendOutcome =
  | {
      kind: "join";
      bulk: ApiSiteProbeBulkResponse;
    }
  | {
      kind: "run";
      run: ApiSiteProbeRun;
    }
  | {
      kind: "join-run";
      bulk: ApiSiteProbeBulkResponse;
      run: ApiSiteProbeRun | null;
      partialError?: string;
    };

const ACTION_OPTIONS: Array<{
  value: SendAction;
  label: string;
  hint: string;
  icon: typeof PlusCircle;
}> = [
  {
    value: "join",
    label: "加入清单",
    hint: "只加入清单，不立即拨测；已存在站点不覆盖",
    icon: PlusCircle,
  },
  {
    value: "run",
    label: "立即拨测",
    hint: "不加入清单，一次性拨测；结果保留在拨测记录",
    icon: Play,
  },
  {
    value: "join-run",
    label: "加入并拨测",
    hint: "先加入清单，再对所选主机发起拨测",
    icon: Rocket,
  },
];

export default function AddToProbesDialog({
  hosts,
  source = "cloudflare",
  sourceLabel = "",
  onClose,
  onOpenProbes,
  onNotify,
}: {
  hosts: string[];
  source?: string;
  sourceLabel?: string;
  onClose: () => void;
  onOpenProbes: () => void;
  onNotify: (message: string) => void;
}) {
  const bulkAdd = useBulkAddSiteProbes();
  const startRun = useStartSiteProbeRun();
  const overviewQuery = useSiteProbes();
  const [action, setAction] = useState<SendAction>("join");
  const [egressOverride, setEgressOverride] =
    useState<ApiSiteProbeEgressOverride>("inherit");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outcome, setOutcome] = useState<SendOutcome | null>(null);
  const busyRef = useRef(false);
  busyRef.current = busy;

  function requestClose() {
    if (!busyRef.current) onClose();
  }
  const dialogRef = useDialogFocus(requestClose);

  const uniqueHosts = useMemo(
    () =>
      Array.from(
        new Set(
          hosts
            .map((host) => host.trim().toLowerCase())
            .filter(Boolean),
        ),
      ),
    [hosts],
  );
  const existingHosts = useMemo(() => {
    const existing = new Set(
      (overviewQuery.data?.items ?? []).map((site) =>
        site.host.toLowerCase(),
      ),
    );
    return uniqueHosts.filter((host) => existing.has(host));
  }, [overviewQuery.data?.items, uniqueHosts]);
  const newHosts = useMemo(() => {
    const existing = new Set(existingHosts);
    return uniqueHosts.filter((host) => !existing.has(host));
  }, [existingHosts, uniqueHosts]);
  const proxyActive = overviewQuery.data?.settings.proxy.active ?? false;
  const needsProxy = egressOverride === "proxy";
  const label = sourceLabel || "Cloudflare";

  async function confirm() {
    if (busy || uniqueHosts.length === 0) return;
    setError("");
    setBusy(true);
    try {
      if (action === "join") {
        const bulk = await bulkAdd.mutateAsync({
          content: uniqueHosts.join("\n"),
          source,
          source_label: sourceLabel,
        });
        setOutcome({ kind: "join", bulk });
        onNotify(
          `已发送到拨测清单：新增 ${bulk.added} 个，已存在 ${bulk.existing} 个，无效 ${bulk.invalid} 个`,
        );
      } else if (action === "run") {
        const run = await startRun.mutateAsync({
          scope: "hosts",
          hosts: uniqueHosts,
          egress_override: egressOverride,
        });
        setOutcome({ kind: "run", run });
        onNotify(
          `已发起一次性拨测（${run.total} 个主机），不加入站点清单；结果保留在拨测记录`,
        );
      } else {
        const bulk = await bulkAdd.mutateAsync({
          content: uniqueHosts.join("\n"),
          source,
          source_label: sourceLabel,
        });
        try {
          const run = await startRun.mutateAsync({
            scope: "hosts",
            hosts: uniqueHosts,
            egress_override: egressOverride,
          });
          setOutcome({ kind: "join-run", bulk, run });
          onNotify(
            `已加入清单（新增 ${bulk.added}，已存在 ${bulk.existing}）并发起拨测（${run.total} 个主机）`,
          );
        } catch (runCause) {
          const partialError = `已加入清单（新增 ${bulk.added}，已存在 ${bulk.existing}），但发起拨测失败：${apiErrorText(runCause)}`;
          setOutcome({
            kind: "join-run",
            bulk,
            run: null,
            partialError,
          });
          setError(partialError);
          onNotify(partialError);
        }
      }
    } catch (cause) {
      setError(apiErrorText(cause));
    } finally {
      setBusy(false);
    }
  }

  const actionNote =
    action === "run"
      ? "立即拨测不会把这些域名加入站点清单；结果保留在拨测记录中。已在清单的站点会同步更新最新结果与站点历史，未在清单的主机仅保留一次性轮次项。"
      : action === "join"
        ? `仅加入站点清单，不会立即拨测。已存在站点保持原备注、启用状态、来源与覆盖设置；新增站点来源标记为“${label}”。不建立持续同步，也不会改动 Cloudflare 域名、DNS 或账号配置。`
        : `先加入未存在站点（来源标记“${label}”），再对所选全部主机发起拨测；已存在站点不重复添加、不覆盖设置，并同步更新其最新结果与站点历史。`;

  return (
    <div className="modal-backdrop" role="presentation" onClick={requestClose}>
      <div
        className="modal site-probe-modal add-to-probes-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-to-probes-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="add-to-probes-title">
              <Radar size={16} aria-hidden="true" /> 发送到网站拨测
            </h2>
            <p className="modal-subtitle">
              将所选 {uniqueHosts.length} 个域名发送到独立拨测模块 · 来源：
              {label}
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
          {outcome ? (
            <>
              {(outcome.kind === "join" || outcome.kind === "join-run") && (
                <div
                  className="site-probe-import-result"
                  role="status"
                  data-site-probe-import-result
                >
                  <div className="site-probe-import-stats">
                    <span className="status-pill done">
                      <CheckCircle2 size={12} aria-hidden="true" />
                      新增 {outcome.bulk.added}
                    </span>
                    <span className="status-pill muted">
                      已存在 {outcome.bulk.existing}
                    </span>
                    <span
                      className={`status-pill ${
                        outcome.bulk.invalid > 0 ? "warning" : "muted"
                      }`}
                    >
                      无效 {outcome.bulk.invalid}
                    </span>
                  </div>
                  {outcome.bulk.invalid_items.length > 0 && (
                    <div className="site-probe-invalid-list">
                      {outcome.bulk.invalid_items.map((item) => (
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
                </div>
              )}
              {outcome.kind === "run" && (
                <div
                  className="site-probe-import-result"
                  role="status"
                  data-site-probe-import-result
                >
                  <div className="site-probe-import-stats">
                    <span className="status-pill done">
                      <CheckCircle2 size={12} aria-hidden="true" />
                      已发起一次性拨测
                    </span>
                    <span className="status-pill muted">
                      {outcome.run.total} 个主机
                    </span>
                    <span className="status-pill muted">
                      {siteProbeRunStatusLabel(outcome.run.status)}
                    </span>
                  </div>
                  <p className="field-hint">
                    本次拨测未加入站点清单；轮次记录
                    {outcome.run.retry_of
                      ? `（重试自 ${outcome.run.retry_of}）`
                      : ""}
                    已保存，可在“网站拨测 → 拨测记录”查看详情与重试。
                  </p>
                </div>
              )}
              {outcome.kind === "join-run" && outcome.run && (
                <div className="site-probe-import-result" role="status">
                  <div className="site-probe-import-stats">
                    <span className="status-pill done">
                      <CheckCircle2 size={12} aria-hidden="true" />
                      已发起拨测
                    </span>
                    <span className="status-pill muted">
                      {outcome.run.total} 个主机 ·{" "}
                      {siteProbeRunStatusLabel(outcome.run.status)}
                    </span>
                  </div>
                </div>
              )}
              {outcome.kind === "join-run" && outcome.partialError && (
                <p className="field-hint">{outcome.partialError}</p>
              )}
              <p className="field-hint">
                可在“网站拨测”页查看站点清单、拨测记录、取消本轮或重试失败与未完成项。
              </p>
            </>
          ) : (
            <>
              <fieldset className="site-probe-send-actions">
                <legend>发送动作</legend>
                <div className="site-probe-send-action-grid">
                  {ACTION_OPTIONS.map((option) => {
                    const Icon = option.icon;
                    const selected = action === option.value;
                    return (
                      <label
                        key={option.value}
                        className={`site-probe-send-action ${
                          selected ? "is-selected" : ""
                        }`}
                      >
                        <input
                          type="radio"
                          name="site-probe-send-action"
                          value={option.value}
                          checked={selected}
                          disabled={busy}
                          onChange={() => {
                            setAction(option.value);
                            setError("");
                          }}
                        />
                        <Icon size={15} aria-hidden="true" />
                        <span>
                          <strong>{option.label}</strong>
                          <small>{option.hint}</small>
                        </span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>
              <div className="site-probe-send-preview" role="status">
                {overviewQuery.isPending ? (
                  <span className="field-hint">正在读取拨测清单…</span>
                ) : overviewQuery.isError ? (
                  <span className="field-hint">
                    <AlertTriangle size={13} aria-hidden="true" /> 无法读取现有清单，提交后以服务端结果为准：
                    {apiErrorText(overviewQuery.error)}
                  </span>
                ) : (
                  <>
                    <span className="status-pill done">
                      将新增 {newHosts.length}
                    </span>
                    <span className="status-pill muted">
                      已在清单 {existingHosts.length}
                    </span>
                    {action !== "run" && (
                      <span className="field-hint">
                        已在清单站点不会被覆盖或重复添加
                      </span>
                    )}
                    {action !== "join" && existingHosts.length > 0 && (
                      <span className="field-hint">
                        已在清单站点会同步更新最新结果与历史
                      </span>
                    )}
                  </>
                )}
              </div>
              <div className="add-to-probes-note" role="note">
                <Radar size={15} aria-hidden="true" />
                <span>{actionNote}</span>
              </div>
              {action !== "join" && (
                <label className="field" htmlFor="add-to-probes-egress">
                  <span>单次出口选择</span>
                  <select
                    id="add-to-probes-egress"
                    value={egressOverride}
                    onChange={(event) =>
                      setEgressOverride(
                        event.target.value as ApiSiteProbeEgressOverride,
                      )
                    }
                    disabled={busy}
                  >
                    <option value="inherit">
                      跟随站点覆盖 / 全局默认
                    </option>
                    <option value="direct">单次直连</option>
                    <option value="proxy">单次走拨测代理池</option>
                  </select>
                  <span className="field-hint">
                    单次显式选择优先于单站覆盖与全局默认。
                    {needsProxy && !proxyActive
                      ? " 当前没有启用的拨测代理，提交会被服务端拒绝且不会回退直连。"
                      : ""}
                    {needsProxy && proxyActive
                      ? ` 当前有 ${overviewQuery.data?.settings.proxy.enabled_count ?? 0} 个启用的拨测代理。`
                      : ""}
                  </span>
                </label>
              )}
              <div
                className="dialog-list add-to-probes-list"
                tabIndex={0}
                aria-label="待发送的域名"
              >
                {uniqueHosts.map((host) => (
                  <span key={host}>
                    <strong>{host}</strong>
                    <em
                      className={`site-probe-send-tag ${
                        existingHosts.includes(host) ? "is-existing" : ""
                      }`}
                    >
                      {existingHosts.includes(host) ? "已在清单" : "新增"}
                    </em>
                  </span>
                ))}
              </div>
              <p className="field-hint">
                跨账号勾选的同名域名会被合并为一条；拨测模块只接收主机名列表与来源标签，不感知 Cloudflare
                账号或 Zone。
              </p>
            </>
          )}
        </div>
        <footer className="modal-actions">
          {outcome ? (
            <>
              <button type="button" className="button ghost" onClick={onClose}>
                关闭
              </button>
              <button
                type="button"
                className="button primary"
                onClick={onOpenProbes}
                data-open-site-probes
              >
                <Radar size={14} aria-hidden="true" />
                打开网站拨测
              </button>
            </>
          ) : (
            <>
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
                className="button primary"
                onClick={() => void confirm()}
                disabled={busy || uniqueHosts.length === 0}
              >
                {busy ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : action === "join" ? (
                  <Radar size={14} aria-hidden="true" />
                ) : action === "run" ? (
                  <Play size={14} aria-hidden="true" />
                ) : (
                  <Rocket size={14} aria-hidden="true" />
                )}
                {busy
                  ? "处理中…"
                  : action === "join"
                    ? "加入清单"
                    : action === "run"
                      ? "立即拨测"
                      : "加入并拨测"}
              </button>
            </>
          )}
        </footer>
      </div>
    </div>
  );
}
