import { ChevronRight } from "lucide-react";
import {
  SITE_PROBE_VERDICTS,
  siteProbeVerdictLabel,
} from "../../shared/siteProbes";
import type { SiteProbeRunLiveSummary } from "../../shared/siteProbeLive";

export function SiteProbeRunLiveMetrics({
  summary,
  label,
  variant,
}: {
  summary: SiteProbeRunLiveSummary;
  label: string;
  variant: "batch" | "single";
}) {
  const issues =
    summary.verdicts.suspected_suspended +
    summary.verdicts.dns_error +
    summary.verdicts.web_unreachable +
    summary.verdicts.http_status_error +
    summary.verdicts.probe_error;
  const breakdownTitle = `本轮已出结果：${SITE_PROBE_VERDICTS.map(
    (verdict) =>
      `${siteProbeVerdictLabel(verdict)} ${summary.verdicts[verdict]}`,
  ).join(" · ")}`;
  return (
    <div
      className={`site-probe-run-live is-${variant}`}
      data-site-probe-run-live={variant}
      data-live-pending={summary.pending}
      data-live-running={summary.running}
      data-live-done={summary.done}
      data-live-cancelled={summary.cancelled}
      data-live-total={summary.total}
      data-live-ok={summary.verdicts.ok}
      data-live-issues={issues}
      aria-label={`${label}：等待拨测 ${summary.pending}，正在拨测 ${summary.running}，已完成 ${summary.done}/${summary.total}，本轮正常 ${summary.verdicts.ok}，异常 ${issues}`}
    >
      <div className="site-probe-run-live-head">
        <span className="site-probe-run-live-label">{label}</span>
        <span
          className="site-probe-run-live-phase is-pending"
          data-live-phase="pending"
        >
          等待拨测 <strong>{summary.pending}</strong>
        </span>
        <span
          className="site-probe-run-live-phase is-running"
          data-live-phase="running"
        >
          正在拨测 <strong>{summary.running}</strong>
        </span>
        {variant === "single" && (
          <span
            className="site-probe-run-live-phase is-done"
            data-live-phase="done"
          >
            已完成{" "}
            <strong>
              {summary.done}/{summary.total}
            </strong>
          </span>
        )}
        {summary.cancelled > 0 && (
          <span
            className="site-probe-run-live-phase is-cancelled"
            data-live-phase="cancelled"
          >
            未完成 <strong>{summary.cancelled}</strong>
          </span>
        )}
      </div>
      <details
        className="site-probe-run-verdicts"
        data-run-verdicts
        title={breakdownTitle}
      >
        <summary>
          <ChevronRight
            size={12}
            className="site-probe-run-verdicts-chevron"
            aria-hidden="true"
          />
          <span>本轮已出结果</span>
          <span
            className="site-probe-run-verdicts-tone is-ok"
            data-run-verdict-summary="ok"
          >
            正常 <strong>{summary.verdicts.ok}</strong>
          </span>
          <span
            className="site-probe-run-verdicts-tone is-issues"
            data-run-verdict-summary="issues"
          >
            异常 <strong>{issues}</strong>
          </span>
          <span className="site-probe-run-verdicts-hint">六类明细</span>
        </summary>
        <dl className="site-probe-run-verdict-list" data-run-verdict-list>
          {SITE_PROBE_VERDICTS.map((verdict) => (
            <div
              className={`site-probe-run-verdict-item is-${verdict}`}
              key={verdict}
              data-run-verdict={verdict}
            >
              <dt>{siteProbeVerdictLabel(verdict)}</dt>
              <dd>{summary.verdicts[verdict]}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}
