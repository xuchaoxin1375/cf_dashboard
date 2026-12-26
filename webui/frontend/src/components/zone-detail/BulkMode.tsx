import { Layers, Loader2, Trash2, X } from "lucide-react";
import type { Attachments, DnsRecord, RecordActionMode } from "../../types";
import { ACTION_CARDS } from "../inspector/actionConfig";

const PROXIABLE = new Set(["A", "AAAA", "CNAME"]);

export default function BulkMode({
  selectedRecords,
  attachments,
  actionsExpanded,
  proxyBusy,
  onToggleActions,
  onClearAttachment,
  onProxy,
  onContent,
  onDelete,
  onClearSelection,
  onOpenAction,
}: {
  selectedRecords: DnsRecord[];
  attachments: Attachments;
  actionsExpanded: boolean;
  proxyBusy: "proxied" | "dnsonly" | null;
  onToggleActions: () => void;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onProxy: (proxied: boolean) => void;
  onContent: () => void;
  onDelete: () => void;
  onClearSelection: () => void;
  onOpenAction: (mode: RecordActionMode) => void;
}) {
  const proxiableCount = selectedRecords.filter((record) =>
    PROXIABLE.has(record.type.toUpperCase()),
  ).length;
  const proxyDisabled = proxiableCount === 0 || proxyBusy !== null;
  const busy = proxyBusy !== null;
  const hasAttachments = Boolean(attachments.whitelist || attachments.resume);

  return (
    <section
      className={`zone-detail-bulk ${
        actionsExpanded ? "" : "bulk-collapsed"
      }`}
      role="region"
      aria-label="批量操作模式"
      data-bulk-zone
    >
      {hasAttachments && (
        <div className="zd-scope-attachments">
          <span>范围附件：</span>
          {attachments.whitelist && (
            <span className="zd-scope-chip">
              白名单 {attachments.whitelist.count} 域
              <button
                type="button"
                onClick={() => onClearAttachment("whitelist")}
                aria-label="移除白名单附件"
              >
                <X size={11} aria-hidden="true" />
              </button>
            </span>
          )}
          {attachments.resume && (
            <span className="zd-scope-chip">
              重跑清单 {attachments.resume.rows} 行
              <button
                type="button"
                onClick={() => onClearAttachment("resume")}
                aria-label="移除重跑清单附件"
              >
                <X size={11} aria-hidden="true" />
              </button>
            </span>
          )}
          <span className="zd-scope-attachments-note">
            只随下一次任务使用
          </span>
        </div>
      )}

      <div
        className="zd-quick-bar"
        role="toolbar"
        aria-label="快捷批量操作"
        aria-busy={busy || undefined}
      >
        <span className="zd-quick-count" data-bulk-count>
          已选 {selectedRecords.length} 条
        </span>
        <span className="zd-quick-divider" aria-hidden="true" />
        <button
          type="button"
          className="button ghost"
          data-quick-bulk="proxied"
          onClick={() => onProxy(true)}
          disabled={proxyDisabled}
          aria-busy={proxyBusy === "proxied" || undefined}
          title={
            proxiableCount === 0
              ? "所选记录没有可代理类型（仅 A / AAAA / CNAME 支持代理）"
              : "直接写入所选记录，不生成预览任务"
          }
        >
          {proxyBusy === "proxied" ? (
            <Loader2 size={14} className="spin" aria-hidden="true" />
          ) : null}
          {proxyBusy === "proxied" ? "设置中…" : "设为已代理"}
        </button>
        <button
          type="button"
          className="button ghost"
          data-quick-bulk="dnsonly"
          onClick={() => onProxy(false)}
          disabled={proxyDisabled}
          aria-busy={proxyBusy === "dnsonly" || undefined}
          title={
            proxiableCount === 0
              ? "所选记录没有可代理类型（仅 A / AAAA / CNAME 支持代理）"
              : "直接写入所选记录，不生成预览任务"
          }
        >
          {proxyBusy === "dnsonly" ? (
            <Loader2 size={14} className="spin" aria-hidden="true" />
          ) : null}
          {proxyBusy === "dnsonly" ? "设置中…" : "设为仅 DNS"}
        </button>
        <button
          type="button"
          className="button ghost"
          data-quick-bulk="content"
          onClick={onContent}
          disabled={busy}
          title="直接写入所选记录，不生成预览任务"
        >
          <Layers size={14} aria-hidden="true" />
          改选中内容
        </button>
        <button
          type="button"
          className="button ghost danger-text"
          data-quick-bulk="delete"
          onClick={onDelete}
          disabled={busy}
          title="直接删除所选记录，不生成预览任务"
        >
          <Trash2 size={14} aria-hidden="true" />
          删除所选
        </button>
        <button
          type="button"
          className="button ghost"
          data-quick-bulk="clear"
          onClick={onClearSelection}
        >
          <X size={14} aria-hidden="true" />
          清除
        </button>
      </div>

      <div className="zd-bulk-actions-head">
        <strong>记录级批量动作</strong>
        <span className="zd-bulk-actions-note">
          按当前域名匹配 · 先生成预览，确认后执行
        </span>
        <button
          type="button"
          className="zd-bulk-actions-toggle"
          aria-expanded={actionsExpanded}
          onClick={onToggleActions}
        >
          {actionsExpanded ? "收起动作" : "展开动作（4）"}
        </button>
      </div>
      <div className="zd-bulk-actions">
        {ACTION_CARDS.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.mode}
              type="button"
              className={`zd-bulk-action-card ${
                card.tone === "danger" ? "danger" : ""
              }`}
              data-bulk-action={card.mode}
              onClick={() => onOpenAction(card.mode)}
            >
              <span className="zd-bulk-action-icon">
                <Icon size={16} aria-hidden="true" />
              </span>
              <span className="zd-bulk-action-copy">
                <strong>{card.title}</strong>
                <small>{card.copy}</small>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
