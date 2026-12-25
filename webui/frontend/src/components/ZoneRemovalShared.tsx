import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  XCircle,
} from "lucide-react";
import { useEffect, useRef } from "react";
import type {
  ApiMovedRemovalAccountError,
  ApiMovedRemovalAccountScan,
  ApiListRemovalAccountScan,
  ApiMovedRemovalItem,
} from "../types";
import { movedRemovalItemKey } from "../shared/movedRemoval";
import { zoneListStatusLabel } from "../shared/zoneStatus";

export type AccountScanLike =
  | ApiMovedRemovalAccountScan
  | ApiListRemovalAccountScan;
type RemovalEventLike = {
  ts: string;
  level: string;
  account: string;
  zone?: string;
  domain?: string;
  message: string;
};
type ItemLike = ApiMovedRemovalItem;

function EventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

function formatEventTime(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleTimeString("zh-CN", { hour12: false });
}

export function EventRows({ events }: { events: RemovalEventLike[] }) {
  return (
    <>
      {events.map((event, index) => (
        <li
          className={`scan-event ${event.level}`}
          key={`${event.ts}-${index}`}
        >
          <span className="scan-event-icon">
            <EventIcon level={event.level} />
          </span>
          <time>{formatEventTime(event.ts)}</time>
          {event.domain && (
            <span className="step-chip">{event.domain}</span>
          )}
          {event.account && (
            <span className="step-chip">{event.account}</span>
          )}
          <span>{event.message}</span>
        </li>
      ))}
    </>
  );
}

export function ProgressLog({
  title,
  kind,
  events,
  live = false,
}: {
  title: string;
  kind: "scan" | "delete";
  events: RemovalEventLike[];
  live?: boolean;
}) {
  const listRef = useRef<HTMLOListElement>(null);
  const followRef = useRef(true);
  const lastCountRef = useRef(0);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    if (events.length < lastCountRef.current) followRef.current = true;
    if (followRef.current) list.scrollTop = list.scrollHeight;
    lastCountRef.current = events.length;
  }, [events]);

  return (
    <section
      className="moved-removal-log-panel"
      data-moved-log={kind}
      data-moved-log-count={events.length}
      aria-label={title}
    >
      <div className="moved-removal-log-head">
        <span className="moved-removal-log-title">
          {live ? (
            <Loader2 size={12} className="spin" aria-hidden="true" />
          ) : (
            <Info size={12} aria-hidden="true" />
          )}
          {title}
        </span>
        <span className="moved-removal-log-count">{events.length} 条</span>
      </div>
      {events.length > 0 ? (
        <ol
          className="scan-events moved-removal-log"
          ref={listRef}
          tabIndex={0}
          aria-label={`${title}内容`}
          onScroll={(event) => {
            const list = event.currentTarget;
            followRef.current =
              list.scrollHeight - list.scrollTop - list.clientHeight < 32;
          }}
        >
          <EventRows events={events} />
        </ol>
      ) : (
        <p className="moved-removal-log-empty">暂无进度日志</p>
      )}
    </section>
  );
}

function accountScanStatusText(status: ApiMovedRemovalAccountScan["status"]): string {
  if (status === "scanning") return "扫描中…";
  if (status === "done") return "已完成";
  if (status === "error") return "读取失败";
  if (status === "cancelled") return "已取消";
  return "等待扫描";
}

function accountScanTone(status: ApiMovedRemovalAccountScan["status"]): string {
  if (status === "scanning") return "running";
  if (status === "done") return "done";
  if (status === "error") return "failed";
  return "muted";
}

function accountScanRowClass(
  status: ApiMovedRemovalAccountScan["status"],
): string {
  if (status === "scanning") return "is-active";
  if (status === "done") return "is-removed";
  if (status === "error") return "is-error";
  if (status === "cancelled") return "is-muted";
  return "";
}

function AccountScanIcon({
  status,
}: {
  status: ApiMovedRemovalAccountScan["status"];
}) {
  if (status === "scanning") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (status === "done") return <CheckCircle2 size={11} aria-hidden="true" />;
  if (status === "error") return <XCircle size={11} aria-hidden="true" />;
  if (status === "cancelled") return <XCircle size={11} aria-hidden="true" />;
  return <Clock size={11} aria-hidden="true" />;
}

function accountScanCount(row: AccountScanLike, mode: "moved" | "list"): number {
  if (mode === "list") {
    return Number("matched_total" in row ? row.matched_total : 0);
  }
  return Number("moved_total" in row ? row.moved_total : 0);
}

function accountScanMessage(row: AccountScanLike, mode: "moved" | "list"): string {
  const count = accountScanCount(row, mode);
  const noun = mode === "moved" ? "待迁移域名" : "清单域名";
  if (row.status === "pending") return "等待扫描";
  if (row.status === "scanning") {
    return count > 0
      ? `已发现 ${count} 个${noun}`
      : "正在读取账号 zone 列表…";
  }
  if (row.status === "done") {
    return count > 0 ? `发现 ${count} 个${noun}` : `未发现${noun}`;
  }
  if (row.status === "error") return row.error || "读取账号域名失败";
  return "扫描已取消，未继续读取";
}

export function MovedAccountScanTable({
  accounts,
  mode = "moved",
}: {
  accounts: AccountScanLike[];
  mode?: "moved" | "list";
}) {
  const countLabel = mode === "moved" ? "待迁移" : "匹配数";
  return (
    <div
      className="zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-account"
      role="region"
      aria-label="账号扫描明细"
      tabIndex={0}
    >
      <table className="zone-result-table moved-removal-table moved-removal-account-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            <th scope="col" className="moved-removal-col-scan-account">
              账号
            </th>
            <th scope="col" className="moved-removal-col-status">
              状态
            </th>
            <th scope="col" className="moved-removal-col-total">
              Zone 总数
            </th>
            <th scope="col" className="moved-removal-col-moved">
              {countLabel}
            </th>
            <th scope="col" className="moved-removal-col-message">
              说明
            </th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((row, index) => {
            const count = accountScanCount(row, mode);
            const message = accountScanMessage(row, mode);
            return (
              <tr
                key={row.account}
                className={accountScanRowClass(row.status)}
                data-moved-account-scan={row.account}
                data-moved-account-state={row.status}
                data-moved-account-moved={count}
              >
                <td className="moved-removal-seq">{index + 1}</td>
                <td className="moved-removal-account" title={row.account}>
                  {row.account}
                </td>
                <td className="moved-removal-status">
                  <span className={`status-pill ${accountScanTone(row.status)}`}>
                    <AccountScanIcon status={row.status} />
                    {accountScanStatusText(row.status)}
                  </span>
                </td>
                <td className="moved-removal-count">
                  {row.status === "done" || row.zones_total > 0
                    ? row.zones_total
                    : "—"}
                </td>
                <td
                  className={`moved-removal-moved${count > 0 ? " has-moved" : ""}`}
                >
                  {row.status === "pending" ? "—" : count}
                </td>
                <td
                  className={`moved-removal-message${
                    row.status === "error" ? " is-error" : ""
                  }`}
                  title={message}
                >
                  {message}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function AccountErrors({
  errors,
  mode = "moved",
}: {
  errors: ApiMovedRemovalAccountError[];
  mode?: "moved" | "list";
}) {
  if (!errors.length) return null;
  const noun = mode === "moved" ? "待迁移域名" : "清单域名";
  return (
    <div
      className="inline-warning moved-removal-account-warning"
      role="status"
    >
      <AlertTriangle size={14} aria-hidden="true" />
      <div>
        <strong>
          {errors.length} 个账号扫描失败：
          {errors
            .slice(0, 3)
            .map((item) => item.account)
            .join("、")}
          {errors.length > 3 ? " 等" : ""}
        </strong>
        <p>
          这些账号中的{noun}未能确认，其他账号不受影响；需要处理时可重新扫描。
        </p>
        <details className="moved-removal-errors">
          <summary>查看失败账号</summary>
          <ul>
            {errors.map((item) => (
              <li key={item.account}>
                <strong>{item.account}</strong>
                <span>{item.error}</span>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </div>
  );
}

function itemIcon(item: ItemLike) {
  if (item.status === "in_flight" || item.status === "retrying") {
    return <Loader2 size={11} className="spin" aria-hidden="true" />;
  }
  if (item.status === "removed") {
    return <CheckCircle2 size={11} aria-hidden="true" />;
  }
  if (item.status === "error" || item.status === "skipped") {
    return <AlertTriangle size={11} aria-hidden="true" />;
  }
  if (item.status === "cancelled") {
    return <XCircle size={11} aria-hidden="true" />;
  }
  return <Clock size={11} aria-hidden="true" />;
}

function itemStatusText(item: ItemLike, terminal: boolean): string {
  if (item.status === "in_flight") return "移除中…";
  if (item.status === "retrying") return "重试等待";
  if (item.status === "removed") return "已移除";
  if (item.status === "skipped") return "已跳过";
  if (item.status === "error") return "失败";
  if (item.status === "cancelled") return "已取消";
  if (item.status === "available") return "待确认";
  return terminal ? "未执行" : "等待";
}

function itemStatusTone(item: ItemLike): string {
  if (item.status === "in_flight") return "running";
  if (item.status === "retrying") return "warning";
  if (item.status === "removed") return "done";
  if (item.status === "error") return "failed";
  return "muted";
}

function itemRowClass(item: ItemLike): string {
  if (item.status === "in_flight" || item.status === "retrying") {
    return "is-active";
  }
  if (item.status === "removed") return "is-removed";
  if (item.status === "error") return "is-error";
  if (item.status === "skipped" || item.status === "cancelled") return "is-muted";
  return "";
}

export type RemovalItemsTableMode =
  | "scanning"
  | "preview"
  | "progress"
  | "result";

export function MovedItemsTable({
  items,
  mode,
  label,
  selected,
  onToggleItem,
  disabled = false,
  terminal = false,
  zoneStatusFallback = "moved",
}: {
  items: ItemLike[];
  mode: RemovalItemsTableMode;
  label: string;
  selected?: Set<string>;
  onToggleItem?: (item: ItemLike) => void;
  disabled?: boolean;
  terminal?: boolean;
  zoneStatusFallback?: string;
}) {
  const isPreview = mode === "preview";
  const showZoneStatus = mode === "scanning" || mode === "preview";
  const showMessage = mode === "progress" || mode === "result";
  return (
    <div
      className={`zone-result-scroll moved-removal-table-wrap moved-removal-table-wrap-${mode}`}
      role="region"
      aria-label={label}
      tabIndex={0}
    >
      <table className="zone-result-table moved-removal-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            {isPreview && (
              <th scope="col" className="moved-removal-col-check">
                <span className="sr-only">选择</span>
              </th>
            )}
            <th scope="col" className="moved-removal-col-domain">
              域名
            </th>
            <th scope="col" className="moved-removal-col-account">
              账号
            </th>
            <th scope="col" className="moved-removal-col-zoneid">
              Zone ID
            </th>
            <th scope="col" className="moved-removal-col-status">
              状态
            </th>
            {showMessage && (
              <th scope="col" className="moved-removal-col-message">
                说明
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const key = movedRemovalItemKey(item);
            const zoneStatus = item.zone_status || zoneStatusFallback;
            return (
              <tr
                key={`${key}/${item.index}`}
                className={itemRowClass(item)}
                data-moved-row={showMessage ? item.zone_id : undefined}
                data-moved-status={showMessage ? item.status : undefined}
                data-moved-found-item={
                  mode === "scanning" ? item.zone_id : undefined
                }
                data-moved-found-account={
                  mode === "scanning" ? item.account : undefined
                }
                data-moved-item={isPreview ? item.zone_id : undefined}
              >
                <td className="moved-removal-seq">{item.index + 1}</td>
                {isPreview && (
                  <td className="moved-removal-check">
                    <input
                      type="checkbox"
                      checked={selected?.has(key) ?? false}
                      onChange={() => onToggleItem?.(item)}
                      disabled={disabled}
                      aria-label={`选择 ${item.account} / ${item.zone}`}
                    />
                  </td>
                )}
                <td className="moved-removal-domain" title={item.zone}>
                  {item.zone}
                </td>
                <td className="moved-removal-account" title={item.account}>
                  {item.account}
                </td>
                <td className="moved-removal-zoneid">
                  <code title={item.zone_id}>{item.zone_id || "—"}</code>
                </td>
                <td className="moved-removal-status">
                  {showZoneStatus ? (
                    <em
                      className={`status-badge ${zoneStatus || "unknown"}`}
                      title={zoneStatus || "未知"}
                    >
                      {zoneListStatusLabel(zoneStatus)}
                    </em>
                  ) : (
                    <span className={`status-pill ${itemStatusTone(item)}`}>
                      {itemIcon(item)}
                      {itemStatusText(item, terminal)}
                    </span>
                  )}
                </td>
                {showMessage && (
                  <td
                    className={`moved-removal-message${
                      item.status === "error" ? " is-error" : ""
                    }`}
                  >
                    {item.message || "—"}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
