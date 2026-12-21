import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Info,
  Loader2,
  Play,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import type { Job } from "../../types";
import { downloadJobExport, useJobExports, useJobLogs } from "../../api/hooks";

function formatEventTime(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function JobEventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

const JOB_STATUS_LABEL: Record<string, string> = {
  pending: "排队中",
  running: "运行中",
  done: "已完成",
  failed: "失败",
  cancelled: "已取消",
};

function jobStatusLabel(status: string): string {
  return JOB_STATUS_LABEL[status] ?? status;
}

export default function TaskPanel({
  jobs,
  jobsLoading,
  jobsError,
  selectedJob,
  onSelectJob,
  onRerun,
  onCancel,
  onDownload,
  onExecutePreview,
  onRetryJobs,
}: {
  jobs: Job[];
  jobsLoading: boolean;
  jobsError: string | null;
  selectedJob: Job | null;
  onSelectJob: (job: Job | null) => void;
  onRerun: (jobId: string) => Promise<void>;
  onCancel: (jobId: string) => Promise<void>;
  onDownload: (jobId: string, kind: "failures" | "anomalies") => Promise<void>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onRetryJobs: () => void;
}) {
  const [busyAction, setBusyAction] = useState<
    "execute" | "rerun" | "cancel" | null
  >(null);
  const selectedJobId = selectedJob?.id ?? null;
  const logsQuery = useJobLogs(
    selectedJobId,
    Boolean(
      selectedJob &&
        ["pending", "running"].includes(selectedJob.status),
    ),
  );
  const exportQuery = useJobExports(
    selectedJobId,
    Boolean(
      selectedJob &&
        selectedJob.mode === "export" &&
        ["done", "failed", "cancelled"].includes(selectedJob.status),
    ),
  );

  async function runJobAction(
    kind: "execute" | "rerun" | "cancel",
    action: () => Promise<unknown>,
  ) {
    if (busyAction) return;
    setBusyAction(kind);
    try {
      await action();
    } finally {
      setBusyAction(null);
    }
  }

  if (!selectedJob) {
    return (
      <div className="task-list">
        <div className="inspector-intro">
          <span className="eyebrow">TASKS</span>
          <h2>任务</h2>
          <p>预览、执行、失败重跑都在这里闭环。</p>
        </div>
        {jobsLoading && jobs.length === 0 && (
          <div className="task-loading" aria-busy="true">
            <p className="form-hint task-loading-note" role="status">
              <Loader2 size={12} className="spin" aria-hidden="true" />
              正在读取任务…
            </p>
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                className="task-row-skeleton"
                key={index}
                aria-hidden="true"
              >
                <span className="skeleton-line skeleton-dot" />
                <span className="task-skeleton-copy">
                  <span className="skeleton-line skeleton-w-55" />
                  <span className="skeleton-line skeleton-w-35 skeleton-second" />
                </span>
              </div>
            ))}
          </div>
        )}
        {jobsError && (
          <div className="error-inline">
            <span>任务读取失败：{jobsError}</span>
            <button className="link-button" onClick={onRetryJobs}>
              重试
            </button>
          </div>
        )}
        {!jobsLoading && !jobsError && jobs.length === 0 && (
          <p className="nav-empty">暂无任务。提交预览后会出现在这里。</p>
        )}
        {jobs.map((job) => (
          <button key={job.id} className="task-row" onClick={() => onSelectJob(job)}>
            <span className={`task-status ${job.status}`} />
            <span className="task-copy">
              <strong>
                {job.id} · {job.mode}
              </strong>
              <small>
                {job.kind === "preview" ? "预览" : "执行"} · {job.scope}
              </small>
            </span>
            <span className="task-meta">{jobStatusLabel(job.status)}</span>
          </button>
        ))}
      </div>
    );
  }

  const logs = logsQuery.data?.logs ?? [];
  const events = logsQuery.data?.events ?? [];
  const jobActive = ["pending", "running"].includes(selectedJob.status);
  const hasProgress = selectedJob.progress > 0;
  return (
    <div className="task-detail">
      <button className="back-link" onClick={() => onSelectJob(null)}>
        任务列表
      </button>
      <div className="inspector-intro">
        <span className="eyebrow">TASK DETAIL</span>
        <h2>
          {selectedJob.id} · {selectedJob.mode}
        </h2>
        <p>
          {selectedJob.kind === "preview" ? "预览任务" : "执行任务"} · {selectedJob.scope}
        </p>
      </div>
      <div className="task-progress" aria-busy={jobActive || undefined}>
        <div className="task-progress-head">
          <span className={`status-pill ${selectedJob.status}`}>
            {jobActive && (
              <Loader2 size={11} className="spin" aria-hidden="true" />
            )}
            {jobStatusLabel(selectedJob.status)}
          </span>
          <span>{selectedJob.progress}%</span>
        </div>
        <div
          className={`progress-track ${jobActive && !hasProgress ? "indeterminate" : ""}`}
          role="progressbar"
          aria-label="任务进度"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={selectedJob.progress}
          aria-valuetext={`${selectedJob.progress}%`}
        >
          <span
            style={
              jobActive && !hasProgress
                ? undefined
                : { width: `${selectedJob.progress}%` }
            }
          />
        </div>
        <div className="task-facts">
          <span>账号 {selectedJob.accounts}</span>
          <span>域名 {selectedJob.zones}</span>
          <span>记录 {selectedJob.records}</span>
          <span>失败 {selectedJob.failures}</span>
          {selectedJob.anomalies > 0 && <span>异常 {selectedJob.anomalies}</span>}
        </div>
        {jobActive && (
          <p className="task-live-note" role="status">
            任务正在执行，进度与时间线会自动刷新。
          </p>
        )}
      </div>
      <div className="verdict-box">
        <div className="verdict-title">
          {jobActive ? (
            <Loader2 size={16} className="spin" aria-hidden="true" />
          ) : selectedJob.status === "failed" ? (
            <XCircle size={16} aria-hidden="true" />
          ) : (
            <CheckCircle2 size={16} aria-hidden="true" />
          )}
          结论
        </div>
        <p>{selectedJob.verdict}</p>
        {selectedJob.causes.map((cause) => (
          <p className="cause-line" key={cause}>
            {cause}
          </p>
        ))}
      </div>
      <div className="task-actions">
        {selectedJob.failures > 0 && (
          <button
            className="button ghost"
            onClick={() => void onDownload(selectedJob.id, "failures")}
          >
            <Download size={15} aria-hidden="true" /> 失败清单
          </button>
        )}
        {selectedJob.anomalies > 0 && (
          <button
            className="button ghost"
            onClick={() => void onDownload(selectedJob.id, "anomalies")}
          >
            <Download size={15} aria-hidden="true" /> 异常 CSV
          </button>
        )}
        {selectedJob.failures > 0 && !jobActive && (
          <button
            className="button"
            onClick={() =>
              void runJobAction("rerun", () => onRerun(selectedJob.id))
            }
            disabled={busyAction !== null}
            aria-busy={busyAction === "rerun" || undefined}
          >
            {busyAction === "rerun" ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <RotateCcw size={15} aria-hidden="true" />
            )}
            {busyAction === "rerun" ? "重跑中…" : "重跑失败域"}
          </button>
        )}
        {selectedJob.kind === "preview" &&
          selectedJob.mode !== "export" &&
          selectedJob.status === "done" &&
          selectedJob.failures === 0 && (
            <button
              className="button primary"
              onClick={() =>
                void runJobAction("execute", async () => {
                  await onExecutePreview(selectedJob.id);
                })
              }
              disabled={busyAction !== null}
              aria-busy={busyAction === "execute" || undefined}
            >
              {busyAction === "execute" ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <Play size={15} aria-hidden="true" />
              )}
              {busyAction === "execute" ? "正在提交执行…" : "执行此预览"}
            </button>
          )}
        {jobActive && (
          <button
            className="button danger"
            onClick={() =>
              void runJobAction("cancel", () => onCancel(selectedJob.id))
            }
            disabled={busyAction !== null}
            aria-busy={busyAction === "cancel" || undefined}
          >
            {busyAction === "cancel" && (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            )}
            {busyAction === "cancel" ? "取消中…" : "取消任务"}
          </button>
        )}
      </div>
      {selectedJob.mode === "export" && (
        <div className="export-list">
          <div className="task-progress-head">
            <span>导出文件</span>
            <span className="muted">
              {exportQuery.data?.total ?? 0} 个
            </span>
          </div>
          {exportQuery.isFetching && (
            <p className="form-hint">正在读取导出文件…</p>
          )}
          {exportQuery.error && (
            <div className="error-inline">
              导出文件读取失败：{exportQuery.error.message}
            </div>
          )}
          {exportQuery.data?.items.map((item) => (
            <button
              key={item.index}
              className="export-row"
              onClick={() =>
                void downloadJobExport(selectedJob.id, item.index, item.zone)
              }
            >
              <span>{item.zone || `导出 ${item.index + 1}`}</span>
              <small title={item.path}>{item.path}</small>
              <Download size={14} />
            </button>
          ))}
          {!exportQuery.isFetching && exportQuery.data?.total === 0 && (
            <p className="form-hint">任务尚未产生导出文件。</p>
          )}
        </div>
      )}
      <div className="task-timeline-block">
        <div className="log-head">
          <span>执行时间线</span>
          <span className="muted">
            {logsQuery.isFetching ? (
              <span className="inline-loading">
                <Loader2 size={12} className="spin" /> 读取中
              </span>
            ) : (
              `${events.length} 个事件`
            )}
          </span>
        </div>
        {logsQuery.error ? (
          <p className="form-hint">
            日志读取失败：{logsQuery.error.message}
          </p>
        ) : events.length ? (
          <ol className="task-timeline">
            {events.map((event, index) => (
              <li
                className={`task-event ${event.level}`}
                key={`${event.ts}-${index}`}
              >
                <span className="task-event-icon">
                  <JobEventIcon level={event.level} />
                </span>
                <div className="task-event-body">
                  <div className="task-event-head">
                    <strong>{event.title}</strong>
                    <time>{formatEventTime(event.ts)}</time>
                    {event.account && (
                      <span className="step-chip">{event.account}</span>
                    )}
                    {event.zone && (
                      <span className="step-chip">{event.zone}</span>
                    )}
                  </div>
                  {event.detail && (
                    <p className="task-event-detail">{event.detail}</p>
                  )}
                  {Object.keys(event.meta).length > 0 && (
                    <div className="task-event-meta">
                      {Object.entries(event.meta)
                        .slice(0, 8)
                        .map(([key, value]) => (
                          <span key={key}>
                            <em>{key}</em>={value}
                          </span>
                        ))}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        ) : logsQuery.isLoading ? (
          <div
            className="task-timeline-skeleton"
            role="status"
            aria-label="正在读取执行事件"
          >
            {Array.from({ length: 2 }).map((_, index) => (
              <div
                className="task-event-skeleton"
                key={index}
                aria-hidden="true"
              >
                <span className="skeleton-line skeleton-dot" />
                <div className="task-event-skeleton-body">
                  <span className="skeleton-line skeleton-w-45" />
                  <span className="skeleton-line skeleton-w-70 skeleton-second" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="form-hint">
            暂无结构化事件；展开原始日志查看详细输出。
          </p>
        )}
      </div>
      <details className="raw-log">
        <summary>
          原始日志（{logsQuery.data?.total ?? 0} 行，排障用）
        </summary>
        <pre>
          {logsQuery.error
            ? `日志读取失败：${logsQuery.error.message}`
            : logs.length
              ? logs.join("\n")
              : logsQuery.isLoading
                ? "正在读取日志…"
                : "暂无日志输出。"}
        </pre>
      </details>
    </div>
  );
}
