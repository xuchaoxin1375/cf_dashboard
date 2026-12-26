import { AlertTriangle, ArrowLeft, Loader2, Play } from "lucide-react";
import type { Job, PreviewRow } from "../../types";

export default function PreviewPanel({
  rows,
  offerCount,
  zone,
  scopeLabel,
  showZoneContext = false,
  jobId,
  job,
  loading,
  error,
  executing,
  page,
  pages,
  onPage,
  onBack,
  onExecute,
  danger = false,
}: {
  rows: PreviewRow[];
  offerCount: number;
  zone: string;
  scopeLabel?: string;
  showZoneContext?: boolean;
  jobId: string | null;
  job: Job | null;
  loading: boolean;
  error: string | null;
  executing: boolean;
  page: number;
  pages: number;
  onPage: (page: number) => void;
  onBack: () => void;
  onExecute: () => void;
  danger?: boolean;
}) {
  const scopeName = scopeLabel ?? zone;
  const running = job ? ["pending", "running"].includes(job.status) : false;
  const waiting = !error && (!job || running);
  const failed = job ? job.status === "failed" || job.failures > 0 : false;
  const ready = job ? job.status === "done" && job.failures === 0 : false;
  const total = job?.records ?? offerCount;
  const executable = ready && total > 0;
  const progress = job?.progress ?? 0;
  const hasProgress = Boolean(job) && progress > 0;
  return (
    <div className="preview-panel">
      <button className="back-link" onClick={onBack}>
        <ArrowLeft size={15} /> 返回修改
      </button>
      <div className="inspector-intro">
        <span className="eyebrow">PREVIEW</span>
        <h2>预览 · 尚未执行</h2>
        <p>
          {waiting
            ? `${scopeName} · ${job ? "预览任务正在读取并核对记录" : "正在提交预览任务"}，完成后显示真实 diff。`
            : error
              ? `${scopeName} · 预览任务读取失败，暂时无法执行。`
              : total > 0
                ? `${scopeName} · 预览任务返回 ${total} 条变更；确认后才写入 Cloudflare。`
                : `${scopeName} · 预览任务已结束，没有匹配到需要变更的记录。`}
        </p>
        {jobId && (
          <p className="preview-job">
            预览任务：{jobId} ·{" "}
            {waiting
              ? job
                ? `运行中 ${progress}%`
                : "读取状态中…"
              : error
                ? "读取失败"
                : failed
                  ? `有失败项 ${job?.failures ?? 0} 条`
                  : ready
                    ? "已完成，可执行"
                    : job
                      ? job.status
                      : "状态读取中…"}
          </p>
        )}
      </div>
      {error && (
        <div className="error-inline" role="alert">
          预览任务读取失败：{error}
        </div>
      )}
      {waiting && (
        <div
          className="task-progress preview-progress"
          role="status"
          aria-live="polite"
        >
          <div className="task-progress-head">
            <span className="inline-loading">
              <Loader2 size={12} className="spin" aria-hidden="true" />
              {job ? "预览任务运行中" : "正在读取预览任务…"}
            </span>
            <span>{job ? `${progress}%` : ""}</span>
          </div>
          <div
            className={`progress-track ${hasProgress ? "" : "indeterminate"}`}
            role="progressbar"
            aria-label="预览任务进度"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={job ? progress : undefined}
            aria-valuetext={job ? `${progress}%` : "读取中"}
          >
            <span
              style={hasProgress ? { width: `${progress}%` } : undefined}
            />
          </div>
          <div className="task-facts">
            <span>正在核对 {scopeName} 的记录；完成后才能执行变更。</span>
          </div>
        </div>
      )}
      <div
        className="preview-stats"
        aria-busy={waiting || undefined}
      >
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              total
            )}
          </strong>
          <span>预览结果</span>
        </div>
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              job?.failures ?? 0
            )}
          </strong>
          <span>失败</span>
        </div>
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              rows.length
            )}
          </strong>
          <span>本页</span>
        </div>
      </div>
      <div className="diff-table" role="table" aria-label="变更预览">
        <div className="diff-head" role="row">
          <span role="columnheader">名称</span>
          <span role="columnheader">旧内容</span>
          <span role="columnheader">新内容</span>
        </div>
        {waiting || (loading && rows.length === 0) ? (
          Array.from({ length: waiting ? 4 : 3 }).map((_, index) => (
            <div className="diff-row skeleton-row" role="row" key={index}>
              <span className="skeleton-line" role="cell" />
              <span className="skeleton-line" role="cell" />
              <span className="skeleton-line" role="cell" />
            </div>
          ))
        ) : error ? (
          <div className="diff-row" role="row">
            <span role="cell">—</span>
            <span role="cell">预览结果不可用</span>
            <span role="cell">请返回修改后重新预览</span>
          </div>
        ) : rows.length > 0 ? (
          rows.map((row) => (
            <div className="diff-row" role="row" key={row.id}>
              <span className="diff-name" role="cell">
                {showZoneContext && (row.account || row.zone) && (
                  <small className="diff-scope">
                    {row.account}
                    {row.account && row.zone ? " / " : ""}
                    {row.zone}
                  </small>
                )}
                {row.name} <em>{row.type}</em>
                {row.action !== "更新" && row.action !== "删除" && (
                  <small> · {row.action}</small>
                )}
              </span>
              <code role="cell">{row.oldContent}</code>
              <code
                role="cell"
                className={row.action === "删除" ? "diff-delete" : "diff-add"}
              >
                {row.newContent}
              </code>
            </div>
          ))
        ) : (
          <div className="diff-row" role="row">
            <span role="cell">—</span>
            <span role="cell">没有逐条变更</span>
            <span role="cell">可返回修改范围</span>
          </div>
        )}
      </div>
      {pages > 1 && (
        <div className="preview-pager">
          <button
            className="button ghost"
            onClick={() => onPage(page - 1)}
            disabled={page <= 1 || loading}
          >
            上一页
          </button>
          <span>
            {page} / {pages}
          </span>
          <button
            className="button ghost"
            onClick={() => onPage(page + 1)}
            disabled={page >= pages || loading}
          >
            下一页
          </button>
        </div>
      )}
      <div className="inline-warning">
        <AlertTriangle size={16} />
        预览任务不会写入 Cloudflare。Diff 来自预览任务结果；执行后会生成新的任务记录。
      </div>
      {(error || (job && !ready) || (ready && total === 0)) && (
        <p className="form-hint">
          {error
            ? "预览任务读取失败，请返回修改后重试。"
            : running
              ? "预览任务仍在运行，完成后才能执行。"
              : ready && total === 0
                ? "没有匹配到需要变更的记录，无需执行；可返回修改条件。"
                : "预览任务有失败项或未完成，请先处理失败或重新预览。"}
        </p>
      )}
      <div className="form-actions">
        <button className="button ghost" onClick={onBack}>
          返回修改
        </button>
        <button
          className={`button ${danger ? "danger-solid" : "primary"}`}
          onClick={onExecute}
          disabled={!executable || loading || executing || Boolean(error)}
          aria-busy={executing || waiting || undefined}
          title={
            ready && total === 0 ? "没有匹配到需要变更的记录" : undefined
          }
        >
          {executing ? (
            <>
              <Loader2 size={15} className="spin" aria-hidden="true" />
              正在提交执行…
            </>
          ) : waiting ? (
            <>
              <Loader2 size={15} className="spin" aria-hidden="true" />
              等待预览完成…
            </>
          ) : (
            <>
              <Play size={15} aria-hidden="true" />
              执行变更
            </>
          )}
        </button>
      </div>
    </div>
  );
}
