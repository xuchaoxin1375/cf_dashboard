import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Gauge,
  Info,
  Loader2,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";
import type {
  ApiZoneBatchEvent,
  ApiZoneBatchItem,
  ApiZoneBatchSnapshot,
} from "../api/types";
import { formatElapsed } from "../shared/format";
import {
  estimateZoneBatchRemaining,
  formatBatchElapsed,
  formatBatchInterval,
  formatBatchSeconds,
  formatBatchTime,
  isZoneBatchActiveStatus,
  isZoneBatchTerminalStatus,
  phaseLabel,
} from "../shared/zoneBatch";
import { zoneStatusInfo } from "../shared/zoneStatus";

type ResultFilter = "all" | "attention";
type Tone = "done" | "running" | "warning" | "failed" | "muted" | "cancelled";

function EventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

function itemPill(
  item: ApiZoneBatchItem,
  terminalTask: boolean,
): { label: string; tone: Tone } {
  switch (item.status) {
    case "queued":
      return {
        label: terminalTask ? "未执行" : "排队中",
        tone: "muted",
      };
    case "in_flight":
      return { label: "请求中", tone: "running" };
    case "retrying":
      return {
        label: item.retry_kind === "rate_limit" ? "限流退避" : "重试等待",
        tone: "warning",
      };
    case "created":
      return { label: "已创建", tone: "done" };
    case "skipped":
      return { label: "已跳过", tone: "muted" };
    case "error":
      return { label: "失败", tone: "failed" };
    case "cancelled":
      return { label: "已取消", tone: "muted" };
    default:
      return { label: item.status, tone: "muted" };
  }
}

function PillIcon({ item }: { item: ApiZoneBatchItem }) {
  if (item.status === "in_flight") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (item.status === "retrying") {
    return <AlertTriangle size={11} aria-hidden="true" />;
  }
  if (item.status === "created") {
    return <CheckCircle2 size={11} aria-hidden="true" />;
  }
  if (item.status === "error") {
    return <XCircle size={11} aria-hidden="true" />;
  }
  if (item.status === "queued") {
    return <Clock3 size={11} aria-hidden="true" />;
  }
  return null;
}

function retryCountdown(item: ApiZoneBatchItem, now: number): string {
  if (item.retry_until) {
    const due = Date.parse(item.retry_until);
    if (!Number.isNaN(due)) {
      const remaining = Math.ceil((due - now) / 1000);
      if (remaining > 0) return `${remaining} 秒后重试`;
      return "即将重试";
    }
  }
  if (item.retry_delay > 0) {
    return `约 ${Math.ceil(item.retry_delay)} 秒后重试`;
  }
  return "等待重试";
}

function itemMessage(
  item: ApiZoneBatchItem,
  terminalTask: boolean,
  now: number,
): string {
  if (item.message) return item.message;
  if (item.status === "in_flight") return "请求进行中…";
  if (item.status === "retrying") return retryCountdown(item, now);
  if (item.status === "queued") {
    return terminalTask ? "任务已结束，未执行" : "等待开始";
  }
  return "—";
}

function outcomeMeta(task: ApiZoneBatchSnapshot): {
  title: string;
  tone: Tone;
  icon: ReactNode;
  description: string;
} {
  if (task.status === "done") {
    return {
      title: "建域完成",
      tone: "done",
      icon: <CheckCircle2 size={18} aria-hidden="true" />,
      description: `共处理 ${task.total} 个域名：创建 ${task.created}，跳过 ${task.skipped}。`,
    };
  }
  if (task.status === "cancelled") {
    return {
      title: "任务已取消",
      tone: "cancelled",
      icon: <XCircle size={18} aria-hidden="true" />,
      description: `已创建 ${task.created}，跳过 ${task.skipped}，失败 ${task.failed}，已取消 ${task.cancelled}；已创建的域名保留在账号中。`,
    };
  }
  if (task.status === "partial") {
    return {
      title: "部分域名未完成",
      tone: "warning",
      icon: <AlertTriangle size={18} aria-hidden="true" />,
      description: task.error
        ? `任务中断：${task.error}`
        : `创建 ${task.created}，跳过 ${task.skipped}，失败 ${task.failed}${task.queued > 0 ? `，未处理 ${task.queued}` : ""}。`,
    };
  }
  return {
    title: "建域失败",
    tone: "failed",
    icon: <XCircle size={18} aria-hidden="true" />,
    description:
      task.error
        ? `任务级错误：${task.error}`
        : `本批没有成功创建任何域名：失败 ${task.failed}，未处理 ${task.queued}。请查看逐项说明。`,
  };
}

export default function ZoneBatchTaskView({
  task,
  now,
  expired,
  errorText,
  filter,
  onFilterChange,
}: {
  task: ApiZoneBatchSnapshot;
  now: number;
  expired: boolean;
  errorText?: string;
  filter: ResultFilter;
  onFilterChange: (next: ResultFilter) => void;
}) {
  const active = !expired && isZoneBatchActiveStatus(task.status);
  const terminal = isZoneBatchTerminalStatus(task.status);
  const percent =
    task.total > 0
      ? Math.min(100, Math.round((task.processed / task.total) * 100))
      : 0;
  const barPercent = terminal ? 100 : percent;
  const progressTone = terminal
    ? task.status === "done"
      ? "done"
      : task.status === "cancelled"
        ? "cancelled"
        : task.status === "partial"
          ? "partial"
          : "failed"
    : "";
  const etaMs = estimateZoneBatchRemaining(task);
  const activeItems = task.items.filter(
    (item) => item.status === "in_flight" || item.status === "retrying",
  );
  const retryingItems = task.items.filter(
    (item) => item.status === "retrying",
  );
  const attentionCount =
    task.failed +
    task.cancelled +
    (terminal ? task.queued : 0);
  const visibleItems =
    terminal && filter === "attention"
      ? task.items.filter(
          (item) =>
            item.status === "error" ||
            item.status === "cancelled" ||
            item.status === "queued",
        )
      : task.items;
  const outcome = terminal ? outcomeMeta(task) : null;
  const expiredOutcome =
    expired && !terminal
      ? {
          title: "任务已失效",
          tone: "warning" as Tone,
          icon: <AlertTriangle size={18} aria-hidden="true" />,
          description:
            "最后快照停留在执行中，无法确认未完成域名是否已创建；请刷新域名管理页核对后再决定是否重新提交。",
        }
      : null;
  const shownOutcome = outcome ?? expiredOutcome;
  const title = active
    ? task.status === "cancelling"
      ? "正在取消任务"
      : task.run_seq > 1
        ? "正在继续处理域名"
        : "正在创建域名"
    : shownOutcome?.title ?? "建域结果";
  const headTone = active
    ? task.status === "cancelling"
      ? "warning"
      : "running"
    : shownOutcome?.tone ?? "muted";
  const showActiveSection =
    active &&
    (task.phase === "creating" || task.phase === "cancelling") &&
    (activeItems.length > 0 || task.status !== "cancelling" || task.retrying > 0);
  const nonRetryableFailed = Math.max(
    0,
    task.failed - task.retryable_failed,
  );

  return (
    <div
      className={`modal-body zone-batch-body ${
        active ? "is-running" : "is-result"
      }`}
    >
      {expired && (
        <div className="inline-warning zone-batch-expired" role="status">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>
            任务记录已失效（WebUI 服务可能已重启）。下方保留最后一次快照，无法继续轮询或操作；请重新填写并提交。
          </span>
        </div>
      )}
      {errorText && (
        <div className="error-inline" role="alert">
          {errorText}
        </div>
      )}

      <div className="zone-batch-head">
        <span className={`zone-batch-icon ${headTone}`} aria-hidden="true">
          {active ? (
            <Loader2 size={18} className="spin" />
          ) : (
            shownOutcome?.icon
          )}
        </span>
        <div className="zone-batch-head-copy">
          <div className="zone-batch-title-row">
            <h3 className="zone-batch-title">{title}</h3>
            {active && (
              <span
                className={`status-pill ${
                  task.status === "cancelling" ? "warning" : "running"
                }`}
              >
                {task.status === "cancelling" ? "取消中" : "执行中"}
              </span>
            )}
            {task.run_seq > 1 && (
              <span className="status-pill muted">第 {task.run_seq} 轮</span>
            )}
          </div>
          <p className="zone-batch-meta">
            目标账号 <code>{task.account}</code>
            {active ? (
              <>
                {" "}
                · {phaseLabel(task.phase, task.status)} · 已用时{" "}
                <strong>{formatBatchElapsed(task.elapsed_ms)}</strong>
                {etaMs !== null && (
                  <>
                    {" "}
                    · 预计还需约{" "}
                    <strong>{formatBatchSeconds(etaMs / 1000)}</strong>
                  </>
                )}
              </>
            ) : (
              <>
                {" "}
                · 总用时{" "}
                <strong>{formatBatchElapsed(task.elapsed_ms)}</strong>
              </>
            )}
          </p>
        </div>
      </div>

      {shownOutcome && (
        <p className="zone-batch-outcome-desc">{shownOutcome.description}</p>
      )}

      <div
        className={`progress-track ${progressTone}`}
        role="progressbar"
        aria-label="批量建域进度"
        aria-valuemin={0}
        aria-valuemax={task.total}
        aria-valuenow={task.processed}
        aria-valuetext={`已处理 ${task.processed}/${task.total} 个域名`}
      >
        <span style={{ width: `${barPercent}%` }} />
      </div>

      <div className="scan-counts zone-batch-counts">
        <span>
          <strong>{task.processed}</strong> / {task.total} 已处理
        </span>
        <span className="ok">
          <strong>{task.created}</strong> 已创建
        </span>
        <span>
          <strong>{task.skipped}</strong> 已跳过
        </span>
        <span className={task.failed > 0 ? "bad" : undefined}>
          <strong>{task.failed}</strong> 失败
        </span>
        {(task.cancelled > 0 || task.status === "cancelled") && (
          <span className="muted">
            <strong>{task.cancelled}</strong> 已取消
          </span>
        )}
        {task.queued > 0 && (
          <span className="muted">
            <strong>{task.queued}</strong> {terminal ? "未处理" : "排队"}
          </span>
        )}
        {!terminal && (active || activeItems.length > 0) && (
          <span>
            {active ? (
              <Loader2 size={12} className="spin" aria-hidden="true" />
            ) : (
              <AlertTriangle size={12} aria-hidden="true" />
            )}{" "}
            <strong>{activeItems.length}</strong>{" "}
            {expired ? "失效时进行中" : "进行中"}
            {task.retrying > 0 ? `（${task.retrying} 重试等待）` : ""}
          </span>
        )}
        <span className="muted">
          <Clock3 size={12} aria-hidden="true" /> 已用时{" "}
          {formatBatchElapsed(task.elapsed_ms)}
        </span>
      </div>

      <div className="zone-batch-params" aria-label="执行参数">
        <Gauge size={14} aria-hidden="true" />
        <span>
          并发 <strong>{task.params.workers}</strong>
        </span>
        <span>
          请求间隔{" "}
          <strong>{formatBatchInterval(task.params.interval)}</strong>
        </span>
        <span>
          最大重试 <strong>{task.params.max_retries} 次</strong>
        </span>
        <span className="zone-batch-params-note">
          429 / 临时错误自动退避重试
        </span>
      </div>

      {active && task.phase === "checking_existing" && (
        <p className="zone-batch-note" role="status">
          正在读取账号已有域名，预判已存在项；账号域名较多时会先花一些时间，随后开始并发创建。
        </p>
      )}

      {active && task.status === "cancelling" && (
        <div className="inline-warning zone-batch-warning" role="status">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>
            正在取消：不再启动新域名，等待{" "}
            {activeItems.length > 0 ? activeItems.length : 0}{" "}
            个进行中的请求返回；已创建的域名会保留。
          </span>
        </div>
      )}

      {active && task.retrying > 0 && (
        <div className="inline-warning zone-batch-retry-note" role="status">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>
            {task.retrying} 个域名触发限流或临时错误，正在自动退避重试；引擎会按
            Retry-After 或指数退避等待，不需要手动操作。
          </span>
        </div>
      )}

      {showActiveSection && (
        <div className="zone-batch-active">
          <div className="zone-batch-active-head">
            <span className="zone-batch-section-label">
              正在处理 {activeItems.length} 个
            </span>
            <span className="zone-batch-active-meta">
              并发上限 {task.params.workers}
              {task.create_total > 0
                ? ` · 本轮创建 ${task.create_done}/${task.create_total}`
                : ""}
            </span>
          </div>
          {activeItems.length > 0 ? (
            <div className="zone-batch-chips" aria-label="正在处理的域名">
              {activeItems.map((item) => (
                <span
                  key={item.index}
                  className={`zone-batch-chip ${
                    item.status === "retrying" ? "is-retrying" : ""
                  }`}
                >
                  {item.status === "retrying" ? (
                    <AlertTriangle size={12} aria-hidden="true" />
                  ) : (
                    <Loader2 size={12} className="spin" aria-hidden="true" />
                  )}
                  <code>{item.domain}</code>
                  <span>
                    {item.status === "retrying"
                      ? retryCountdown(item, now)
                      : `已用 ${formatElapsed(item.elapsed_ms)}`}
                  </span>
                </span>
              ))}
            </div>
          ) : (
            <p className="form-hint zone-batch-idle">
              当前没有占用工作槽位的域名，等待下一项开始…
            </p>
          )}
        </div>
      )}

      {task.events.length > 0 && (
        <details className="find-details zone-batch-events">
          <summary>执行记录（{task.events.length}）</summary>
          <ol className="scan-events">
            {task.events.map((event: ApiZoneBatchEvent, index: number) => (
              <li
                className={`scan-event ${event.level}`}
                key={`${event.ts}-${index}`}
              >
                <span className="scan-event-icon">
                  <EventIcon level={event.level} />
                </span>
                <time>{formatBatchTime(event.ts)}</time>
                {event.domain && (
                  <span className="step-chip">{event.domain}</span>
                )}
                <span>{event.message}</span>
              </li>
            ))}
          </ol>
        </details>
      )}

      <div className="zone-batch-table-head">
        <span className="zone-batch-table-title">
          {terminal
            ? `逐项结果（${visibleItems.length}/${task.items.length}）`
            : `域名明细（${task.items.length}）`}
        </span>
        {terminal && attentionCount > 0 && (
          <div
            className="zone-batch-filter"
            role="group"
            aria-label="筛选结果"
          >
            <button
              type="button"
              className={`tab-button ${filter === "all" ? "active" : ""}`}
              aria-pressed={filter === "all"}
              onClick={() => onFilterChange("all")}
            >
              全部 {task.total}
            </button>
            <button
              type="button"
              className={`tab-button ${
                filter === "attention" ? "active" : ""
              }`}
              aria-pressed={filter === "attention"}
              onClick={() => onFilterChange("attention")}
            >
              需关注 {attentionCount}
            </button>
          </div>
        )}
      </div>

      <div
        className="zone-result-scroll zone-batch-table-wrap"
        role="region"
        aria-label="域名处理明细"
        tabIndex={0}
      >
        <table className="zone-result-table zone-batch-table">
          <thead>
            <tr>
              <th scope="col">域名</th>
              <th scope="col">结果</th>
              <th scope="col">耗时</th>
              <th scope="col">Zone 状态</th>
              <th scope="col">Nameservers</th>
              <th scope="col">说明</th>
            </tr>
          </thead>
          <tbody>
            {visibleItems.map((item) => {
              const pill = itemPill(item, terminal);
              const zoneState = item.zone_status
                ? zoneStatusInfo(item.zone_status)
                : null;
              const rowClass =
                item.status === "error"
                  ? "is-error"
                  : item.status === "cancelled"
                    ? "is-cancelled"
                    : item.status === "in_flight" ||
                        item.status === "retrying"
                      ? "is-active"
                      : undefined;
              return (
                <tr key={item.index} className={rowClass}>
                  <td>
                    <span className="zone-domain-name">{item.domain}</span>
                    {item.zone_id && (
                      <small className="zone-id">{item.zone_id}</small>
                    )}
                  </td>
                  <td>
                    <span className={`status-pill ${pill.tone}`}>
                      <PillIcon item={item} />
                      {pill.label}
                    </span>
                    {item.status === "error" && item.retryable && (
                      <small className="zone-batch-retryable">可重试</small>
                    )}
                    {item.status === "error" &&
                      !item.retryable &&
                      item.error_kind &&
                      item.error_kind !== "invalid_domain" && (
                        <small className="zone-batch-nonretryable">
                          需人工处理
                        </small>
                      )}
                  </td>
                  <td className="zone-batch-duration">
                    {item.started_at
                      ? formatElapsed(item.elapsed_ms)
                      : "—"}
                  </td>
                  <td>
                    {zoneState ? (
                      <span className={`status-pill ${zoneState.tone}`}>
                        {zoneState.label}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>
                    {item.nameservers.length ? (
                      <span className="zone-ns-list">
                        {item.nameservers.map((ns) => (
                          <code key={ns}>{ns}</code>
                        ))}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="zone-result-message">
                    {itemMessage(item, terminal, now)}
                  </td>
                </tr>
              );
            })}
            {visibleItems.length === 0 && (
              <tr>
                <td colSpan={6} className="zone-batch-empty-cell">
                  没有需要关注的域名。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="zone-batch-scroll-hint">
        表格可左右滑动，查看 Nameservers 与说明。
      </p>

      {terminal && task.created > 0 && (
        <p className="form-hint zone-batch-footnote">
          新 zone 初始为 pending；到域名注册商把 NS
          改成上方地址后，Cloudflare 才会完成激活。可在域名管理页对 pending
          域名点“催激活”。
        </p>
      )}

      {terminal && task.can_continue && (
        <p className="form-hint zone-batch-footnote">
          {task.cancelled + task.queued > 0
            ? `还有 ${task.cancelled + task.queued} 个域名未处理，可点击“继续剩余”；继续前会重新读取账号已有域名。`
            : "可点击“继续剩余”重新处理未完成项；继续前会重新读取账号已有域名。"}
          {task.failed > 0 && "失败项请使用“重试失败项”，两者互不影响。"}
        </p>
      )}

      {terminal && (task.retryable_failed > 0 || nonRetryableFailed > 0) && (
        <div className="inline-warning zone-batch-warning">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>
            {task.retryable_failed > 0 && (
              <>
                有 {task.retryable_failed}{" "}
                项因限流、服务端临时错误或网络问题失败，可点击“重试失败项”重新处理。
              </>
            )}
            {nonRetryableFailed > 0 && (
              <>
                {task.retryable_failed > 0 ? "另有 " : "有 "}
                {nonRetryableFailed}{" "}
                项为不可重试失败，重跑结果不变；请先检查域名是否已在其他
                Cloudflare 账号、名称是否正确或账号权限后重新提交。
              </>
            )}
          </span>
        </div>
      )}
    </div>
  );
}
