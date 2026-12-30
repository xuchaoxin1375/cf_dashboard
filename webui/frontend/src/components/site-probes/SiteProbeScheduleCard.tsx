import { AlertTriangle, Clock, History, Loader2, Timer } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type {
  ApiSiteProbeRunSummary,
  ApiSiteProbeSettings,
} from "../../types";
import {
  formatSiteProbeCountdown,
  formatSiteProbeTime,
  siteProbeRunStatusLabel,
  siteProbeScheduleState,
  siteProbeTriggerLabel,
} from "../../shared/siteProbes";

export type SiteProbeScheduleToggleError = {
  enabled: boolean;
  message: string;
};

function useScheduleNow(active: boolean, nextRunAt: string): number {
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNowMs(Date.now());
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active, nextRunAt]);
  return nowMs;
}

export function SiteProbeScheduleCard({
  settings,
  latestRun,
  activeStartedAt,
  busy,
  error,
  liveBadge,
  runAllAction,
  onToggle,
}: {
  settings: ApiSiteProbeSettings;
  latestRun: ApiSiteProbeRunSummary | null;
  activeStartedAt: string;
  busy: boolean;
  error: SiteProbeScheduleToggleError | null;
  liveBadge: ReactNode;
  runAllAction: ReactNode;
  onToggle: (enabled: boolean) => void;
}) {
  const enabled = settings.schedule_enabled;
  const hasNext = enabled && Boolean(settings.next_run_at);
  const clockNow = useScheduleNow(hasNext, settings.next_run_at);
  const nextState = siteProbeScheduleState(
    enabled,
    settings.next_run_at,
    clockNow,
  );
  const lastAt = latestRun
    ? latestRun.finished_at || latestRun.started_at
    : activeStartedAt;
  const lastMeta = latestRun
    ? [
        siteProbeTriggerLabel(latestRun.trigger),
        latestRun.status !== "done"
          ? siteProbeRunStatusLabel(latestRun.status)
          : "",
      ]
        .filter(Boolean)
        .join(" · ")
    : lastAt
      ? "本轮进行中"
      : "";
  const lastTitle =
    latestRun && lastAt
      ? `${formatSiteProbeTime(lastAt)} · ${siteProbeTriggerLabel(
          latestRun.trigger,
        )} · ${siteProbeRunStatusLabel(latestRun.status)} · ${
          latestRun.total
        } 项${
          latestRun.retryable_count > 0
            ? ` · 可重试 ${latestRun.retryable_count}`
            : ""
        }`
      : lastAt
        ? `本轮拨测开始于 ${formatSiteProbeTime(lastAt)}`
        : "尚无已完成的拨测轮次";
  const nextTitle =
    nextState === "off"
      ? "自动拨测已关闭；开启后立即到期"
      : nextState === "pending"
        ? "已开启自动拨测，未取得下次拨测时间"
        : nextState === "due"
          ? "已到定时时间，等待开始下一轮；若当前有活动批量轮次则顺延"
          : `下次定时拨测：${formatSiteProbeTime(
              settings.next_run_at,
            )}（按服务端下次到期时间计算倒计时）`;
  const switchTitle = enabled
    ? "点击关闭自动拨测"
    : "点击开启自动拨测（开启后立即到期）";
  const countdownText =
    nextState === "due"
      ? "即将开始"
      : `倒计时 ${formatSiteProbeCountdown(settings.next_run_at, clockNow)}`;

  return (
    <div
      className={`site-probe-schedule-card${enabled ? " is-enabled" : ""}`}
      data-site-probe-schedule
      data-schedule-enabled={enabled ? "true" : "false"}
      aria-busy={busy || undefined}
    >
      <div className="site-probe-schedule-head">
        <span className="site-probe-schedule-title">
          <Clock size={14} aria-hidden="true" />
          自动拨测
        </span>
        <label className="site-probe-schedule-switch" title={switchTitle}>
          <span className="switch">
            <input
              type="checkbox"
              checked={enabled}
              disabled={busy}
              onChange={(event) => onToggle(event.target.checked)}
              aria-label="启用自动拨测"
              data-site-probe-schedule-switch
            />
            <span aria-hidden="true" />
          </span>
        </label>
        <span
          className={`site-probe-schedule-state ${
            enabled ? "is-on" : "is-off"
          }`}
          data-site-probe-schedule-state
        >
          {enabled ? "已开启" : "已关闭"}
        </span>
        {busy && (
          <Loader2
            size={12}
            className="spin site-probe-schedule-busy"
            aria-hidden="true"
          />
        )}
        {liveBadge}
        <span className="site-probe-schedule-actions">
          <span
            className="site-probe-schedule-interval"
            title="定时间隔在“拨测设置”中修改"
          >
            每 {settings.schedule_interval_minutes} 分钟
          </span>
          {runAllAction}
        </span>
      </div>
      <div className="site-probe-schedule-times">
        <span
          className="site-probe-schedule-time"
          data-site-probe-last-probe
          data-last-probe-state={lastAt ? "present" : "none"}
          title={lastTitle}
        >
          <History size={12} aria-hidden="true" />
          <span className="site-probe-schedule-time-label">上次拨测</span>
          {lastAt ? (
            <>
              <strong>{formatSiteProbeTime(lastAt)}</strong>
              {lastMeta && (
                <span className="site-probe-schedule-time-meta">
                  {lastMeta}
                </span>
              )}
            </>
          ) : (
            <strong className="is-empty">尚未拨测</strong>
          )}
        </span>
        <span
          className={`site-probe-schedule-time is-next is-${nextState}`}
          data-site-probe-next-probe
          data-next-state={nextState}
          title={nextTitle}
        >
          <Timer size={12} aria-hidden="true" />
          <span className="site-probe-schedule-time-label">下次拨测</span>
          {nextState === "off" ? (
            <>
              <strong className="is-empty">未开启</strong>
              <span className="site-probe-schedule-time-meta">
                开启后立即到期
              </span>
            </>
          ) : nextState === "pending" ? (
            <strong className="is-empty">时间待定</strong>
          ) : (
            <>
              <strong>{formatSiteProbeTime(settings.next_run_at)}</strong>
              <span
                className={`site-probe-schedule-countdown${
                  nextState === "due" ? " is-due" : ""
                }`}
                data-site-probe-countdown
                data-countdown-state={nextState}
              >
                {countdownText}
              </span>
            </>
          )}
        </span>
      </div>
      {error && (
        <div
          className="site-probe-schedule-error"
          role="alert"
          data-site-probe-schedule-error
        >
          <AlertTriangle size={12} aria-hidden="true" />
          <span>自动拨测切换失败：{error.message}</span>
          <button
            type="button"
            className="link-button"
            onClick={() => onToggle(error.enabled)}
            disabled={busy}
          >
            {busy ? "重试中…" : "重试"}
          </button>
        </div>
      )}
    </div>
  );
}
