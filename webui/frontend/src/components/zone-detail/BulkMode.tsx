import { ArrowRightLeft, Layers, Loader2, Trash2, X } from "lucide-react";
import type { DnsRecord } from "../../types";
import { ReasonTooltipButton } from "../table/ReasonTooltipButton";
import {
  formatSelectionBreakdown,
  type SelectionSummary,
} from "../table/selection";

const PROXIABLE = new Set(["A", "AAAA", "CNAME"]);
const MAX_RECORD_BULK = 200;

export default function BulkMode({
  selectedRecords,
  selectionSummary,
  showSelectionBreakdown,
  pageRecords,
  pageSelectionDisabledReason,
  proxyBusy,
  onInvertPage,
  onProxy,
  onContent,
  onDelete,
  onClearSelection,
}: {
  selectedRecords: DnsRecord[];
  selectionSummary: SelectionSummary;
  showSelectionBreakdown: boolean;
  pageRecords: DnsRecord[];
  pageSelectionDisabledReason?: string | null;
  proxyBusy: "proxied" | "dnsonly" | null;
  onInvertPage: () => void;
  onProxy: (proxied: boolean) => void;
  onContent: () => void;
  onDelete: () => void;
  onClearSelection: () => void;
}) {
  const proxiableCount = selectedRecords.filter((record) =>
    PROXIABLE.has(record.type.toUpperCase()),
  ).length;
  const busyReason = proxyBusy ? "批量操作进行中，请稍候" : null;
  const proxyBlockedReason =
    proxiableCount === 0
      ? "所选记录没有可代理类型（仅 A / AAAA / CNAME 支持代理）"
      : proxiableCount > MAX_RECORD_BULK
        ? `单次批量更新至多 ${MAX_RECORD_BULK} 条可代理记录，当前可代理 ${proxiableCount} 条；请缩小选择范围。`
        : busyReason;
  const contentBlockedReason =
    selectedRecords.length > MAX_RECORD_BULK
      ? `单次批量更新至多 ${MAX_RECORD_BULK} 条记录，当前已选 ${selectedRecords.length} 条；请缩小选择范围。`
      : busyReason;
  const deleteBlockedReason =
    selectedRecords.length > MAX_RECORD_BULK
      ? `单次批量删除至多 ${MAX_RECORD_BULK} 条记录，当前已选 ${selectedRecords.length} 条；请缩小选择范围。`
      : busyReason;
  const pageInvertDisabledReason =
    pageSelectionDisabledReason ??
    (pageRecords.length === 0 ? "当前页没有可选择记录" : null);
  const countLabel = `已选 ${selectionSummary.total} 条${
    showSelectionBreakdown
      ? `（${formatSelectionBreakdown(selectionSummary)}）`
      : ""
  }`;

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
        aria-busy={proxyBusy !== null || undefined}
      >
        <span className="zd-quick-count" data-bulk-count>
          {countLabel}
        </span>
        <span className="zd-quick-divider" aria-hidden="true" />
        <ReasonTooltipButton
          type="button"
          className="button ghost"
          data-quick-bulk="invert-page"
          onClick={onInvertPage}
          disabled={Boolean(pageInvertDisabledReason)}
          disabledReason={pageInvertDisabledReason}
          title={
            pageInvertDisabledReason
              ? undefined
              : "只切换当前页可选项，保留其他页与筛选外已选"
          }
        >
          <ArrowRightLeft size={14} aria-hidden="true" />
          反选当前页（{pageRecords.length}）
        </ReasonTooltipButton>
        <ReasonTooltipButton
          type="button"
          className="button ghost"
          data-quick-bulk="proxied"
          onClick={() => onProxy(true)}
          disabled={Boolean(proxyBlockedReason)}
          disabledReason={proxyBlockedReason}
          aria-busy={proxyBusy === "proxied" || undefined}
          title={
            proxyBlockedReason
              ? undefined
              : "直接写入所选记录，不生成预览任务"
          }
        >
          {proxyBusy === "proxied" ? (
            <Loader2 size={14} className="spin" aria-hidden="true" />
          ) : null}
          {proxyBusy === "proxied" ? "设置中…" : "设为已代理"}
        </ReasonTooltipButton>
        <ReasonTooltipButton
          type="button"
          className="button ghost"
          data-quick-bulk="dnsonly"
          onClick={() => onProxy(false)}
          disabled={Boolean(proxyBlockedReason)}
          disabledReason={proxyBlockedReason}
          aria-busy={proxyBusy === "dnsonly" || undefined}
          title={
            proxyBlockedReason
              ? undefined
              : "直接写入所选记录，不生成预览任务"
          }
        >
          {proxyBusy === "dnsonly" ? (
            <Loader2 size={14} className="spin" aria-hidden="true" />
          ) : null}
          {proxyBusy === "dnsonly" ? "设置中…" : "设为仅 DNS"}
        </ReasonTooltipButton>
        <ReasonTooltipButton
          type="button"
          className="button ghost"
          data-quick-bulk="content"
          onClick={onContent}
          disabled={Boolean(contentBlockedReason)}
          disabledReason={contentBlockedReason}
          title={
            contentBlockedReason
              ? undefined
              : "直接写入所选记录，不生成预览任务"
          }
        >
          <Layers size={14} aria-hidden="true" />
          改选中内容
        </ReasonTooltipButton>
        <ReasonTooltipButton
          type="button"
          className="button ghost danger-text"
          data-quick-bulk="delete"
          onClick={onDelete}
          disabled={Boolean(deleteBlockedReason)}
          disabledReason={deleteBlockedReason}
          title={
            deleteBlockedReason
              ? undefined
              : "直接删除所选记录，不生成预览任务"
          }
        >
          <Trash2 size={14} aria-hidden="true" />
          删除所选
        </ReasonTooltipButton>
        <button
          type="button"
          className="button ghost"
          data-quick-bulk="clear"
          onClick={onClearSelection}
        >
          <X size={14} aria-hidden="true" />
          清除选择
        </button>
      </div>
    </section>
  );
}
