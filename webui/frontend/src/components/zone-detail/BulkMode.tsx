import { Layers, Loader2, Trash2, X } from "lucide-react";
import type { DnsRecord } from "../../types";

const PROXIABLE = new Set(["A", "AAAA", "CNAME"]);

export default function BulkMode({
  selectedRecords,
  proxyBusy,
  onProxy,
  onContent,
  onDelete,
  onClearSelection,
}: {
  selectedRecords: DnsRecord[];
  proxyBusy: "proxied" | "dnsonly" | null;
  onProxy: (proxied: boolean) => void;
  onContent: () => void;
  onDelete: () => void;
  onClearSelection: () => void;
}) {
  const proxiableCount = selectedRecords.filter((record) =>
    PROXIABLE.has(record.type.toUpperCase()),
  ).length;
  const proxyDisabled = proxiableCount === 0 || proxyBusy !== null;
  const busy = proxyBusy !== null;

  return (
    <section
      className="zone-detail-bulk"
      role="region"
      aria-label="批量操作模式"
      data-bulk-zone
    >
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
    </section>
  );
}
