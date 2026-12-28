import { Loader2 } from "lucide-react";

/** 拨测状态胶囊：共享站点清单、卡片与轮次详情的结论/等待/正在拨测展示。 */
export function SiteProbeStatusBadge({
  tone,
  label,
  title,
  className,
}: {
  tone: string;
  label: string;
  title?: string;
  className?: string;
}) {
  const pending = tone === "pending";
  const running = tone === "running";
  return (
    <span
      className={`site-probe-verdict ${tone}${className ? ` ${className}` : ""}`}
      title={title}
      data-probe-status-tone={tone}
    >
      {running ? (
        <Loader2 size={12} className="spin" aria-hidden="true" />
      ) : pending ? (
        <span className="site-probe-status-dots" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      ) : null}
      <span className="site-probe-verdict-label">{label}</span>
    </span>
  );
}
