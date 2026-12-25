import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ChevronRight,
  Clock,
  Loader2,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";
import type { ApiFindBatchDomain, ApiFindHit } from "../types";
import { formatElapsed } from "../shared/format";
import { zoneStatusInfo } from "../shared/zoneStatus";

export type FindHitRow = {
  domain: string;
  hit: ApiFindHit;
};

export function findDomainStatusMeta(item: ApiFindBatchDomain): {
  label: string;
  tone: string;
  icon: ReactNode;
  description: string;
} {
  const counts = `命中 ${item.hits} · 未找到 ${item.misses} · 失败 ${item.failed}`;
  if (item.status === "pending") {
    return {
      label: "等待检查",
      tone: "muted",
      icon: <Clock size={11} aria-hidden="true" />,
      description: "等待检查",
    };
  }
  if (item.status === "running") {
    const active = item.in_flight.length
      ? `正在检查：${item.in_flight.join("、")}`
      : "正在检查…";
    return {
      label: "检查中…",
      tone: "running",
      icon: <Loader2 size={11} className="spin" aria-hidden="true" />,
      description: active,
    };
  }
  if (item.status === "cancelled") {
    return {
      label: "已取消",
      tone: "warning",
      icon: <XCircle size={11} aria-hidden="true" />,
      description: `已检查 ${item.checked}/${item.total} 个账号，${item.unchecked} 个未检查`,
    };
  }
  if (item.status === "failed") {
    return {
      label: "检查失败",
      tone: "failed",
      icon: <XCircle size={11} aria-hidden="true" />,
      description:
        item.checked > 0
          ? `全部 ${item.total} 个账号均读取失败`
          : "尚未读取成功",
    };
  }
  if (item.status === "partial") {
    const suffix = item.unchecked > 0 ? `，${item.unchecked} 个账号未检查` : "";
    return {
      label: "部分失败",
      tone: "warning",
      icon: <AlertTriangle size={11} aria-hidden="true" />,
      description: `${counts}${suffix}`,
    };
  }
  if (item.stopped_early) {
    return {
      label: "已命中 · 提前停止",
      tone: "done",
      icon: <CheckCircle2 size={11} aria-hidden="true" />,
      description: `命中 ${item.hits} 个账号，剩余 ${item.unchecked} 个账号未检查`,
    };
  }
  if (item.hits > 0) {
    return {
      label: "已命中",
      tone: "done",
      icon: <CheckCircle2 size={11} aria-hidden="true" />,
      description:
        item.unchecked > 0
          ? `命中 ${item.hits} 个账号，${item.unchecked} 个账号未检查`
          : `命中 ${item.hits} 个账号（已检查全部 ${item.total} 个账号）`,
    };
  }
  return {
    label: "未找到",
    tone: "muted",
    icon: <Clock size={11} aria-hidden="true" />,
    description:
      item.unchecked > 0
        ? `未找到，${item.unchecked} 个账号未检查`
        : `已检查全部 ${item.total} 个账号`,
  };
}

function domainRowClass(item: ApiFindBatchDomain): string {
  if (item.status === "pending" || item.status === "cancelled") {
    return "is-muted";
  }
  if (item.status === "running") return "is-active";
  if (item.status === "failed") return "is-error";
  return "";
}

export function FindDomainSummaryTable({
  domains,
}: {
  domains: ApiFindBatchDomain[];
}) {
  return (
    <div
      className="zone-result-scroll moved-removal-table-wrap find-domain-table-wrap"
      role="region"
      aria-label="按域名查找汇总"
      tabIndex={0}
      data-find-domain-table
    >
      <table className="zone-result-table moved-removal-table find-summary-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            <th scope="col" className="find-col-domain">
              域名
            </th>
            <th scope="col" className="find-col-status">
              状态
            </th>
            <th scope="col" className="find-col-count">
              已检查
            </th>
            <th scope="col" className="find-col-count">
              命中
            </th>
            <th scope="col" className="find-col-count">
              未找到
            </th>
            <th scope="col" className="find-col-count">
              失败
            </th>
            <th scope="col" className="find-col-message">
              说明
            </th>
          </tr>
        </thead>
        <tbody>
          {domains.map((item) => {
            const meta = findDomainStatusMeta(item);
            return (
              <tr
                key={`${item.index}-${item.domain}`}
                className={domainRowClass(item)}
                data-find-domain={item.domain}
                data-find-domain-state={item.status}
                data-find-domain-stopped={item.stopped_early ? "1" : "0"}
              >
                <td className="moved-removal-seq">{item.index + 1}</td>
                <td className="moved-removal-domain" title={item.domain}>
                  {item.domain}
                </td>
                <td className="moved-removal-status">
                  <span className={`status-pill ${meta.tone}`}>
                    {meta.icon}
                    {meta.label}
                  </span>
                </td>
                <td className="find-count-cell">
                  {item.checked}/{item.total}
                </td>
                <td className="find-count-cell">{item.hits}</td>
                <td className="find-count-cell">{item.misses}</td>
                <td
                  className={`find-count-cell${
                    item.failed > 0 ? " is-danger" : ""
                  }`}
                >
                  {item.failed}
                </td>
                <td className="moved-removal-message" title={meta.description}>
                  {meta.description}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function FindHitTable({
  rows,
  onOpenDetail,
  onOpenWorkspace,
}: {
  rows: FindHitRow[];
  onOpenDetail: (hit: ApiFindHit) => void;
  onOpenWorkspace: (account: string, zone: string) => void;
}) {
  return (
    <div
      className="zone-result-scroll moved-removal-table-wrap find-hit-table-wrap"
      role="region"
      aria-label="跨账号查找命中结果"
      tabIndex={0}
      data-find-hit-table
    >
      <table className="zone-result-table moved-removal-table find-hit-table">
        <thead>
          <tr>
            <th scope="col" className="moved-removal-col-seq">
              序号
            </th>
            <th scope="col" className="find-col-domain">
              域名
            </th>
            <th scope="col" className="moved-removal-col-account">
              账号
            </th>
            <th scope="col" className="moved-removal-col-status">
              状态
            </th>
            <th scope="col" className="moved-removal-col-zoneid">
              Zone ID
            </th>
            <th scope="col" className="find-col-elapsed">
              耗时
            </th>
            <th scope="col" className="find-col-action">
              操作
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const hit = row.hit;
            const zone = hit.zone || row.domain;
            const state = zoneStatusInfo(hit.status);
            return (
              <tr
                key={`${row.domain}-${hit.account}-${hit.zone_id || zone}-${index}`}
                className="find-result-row"
                title="点击查看域名详情"
                data-find-hit={`${row.domain}/${hit.account}`}
                onClick={(event) => {
                  if (event.defaultPrevented) return;
                  if (window.getSelection()?.toString()) return;
                  onOpenDetail(hit);
                }}
              >
                <td className="moved-removal-seq">{index + 1}</td>
                <td className="moved-removal-domain" title={row.domain}>
                  <button
                    type="button"
                    className="find-domain-link"
                    aria-label={`查看详情：${hit.account} / ${zone}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      onOpenDetail(hit);
                    }}
                  >
                    <span>{zone}</span>
                    <ChevronRight size={13} aria-hidden="true" />
                  </button>
                </td>
                <td className="moved-removal-account" title={hit.account}>
                  {hit.account}
                </td>
                <td className="moved-removal-status">
                  <span className={`status-pill ${state.tone}`}>
                    {state.label}
                  </span>
                </td>
                <td className="moved-removal-zoneid">
                  <code title={hit.zone_id || "—"}>{hit.zone_id || "—"}</code>
                </td>
                <td className="find-elapsed-cell">
                  {formatElapsed(hit.elapsed_ms)}
                </td>
                <td className="moved-removal-action">
                  <button
                    type="button"
                    className="table-action"
                    aria-label={`打开工作台：${hit.account} / ${zone}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      onOpenWorkspace(hit.account, zone);
                    }}
                  >
                    <ArrowUpRight size={13} aria-hidden="true" />
                    打开工作台
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function FindErrorDetails({
  domains,
}: {
  domains: ApiFindBatchDomain[];
}) {
  const rows = domains.flatMap((item) =>
    item.errors.map((error) => ({
      domain: item.domain,
      account: error.account,
      message: error.error,
    })),
  );
  if (!rows.length) return null;
  return (
    <details className="find-details find-error-details" data-find-errors>
      <summary>读取失败账号（{rows.length}）</summary>
      <ul className="scan-error-list">
        {rows.map((row, index) => (
          <li key={`${row.domain}-${row.account}-${index}`}>
            <strong>
              {row.domain} · {row.account}
            </strong>
            <span>{row.message}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function FindUncheckedDetails({
  domains,
}: {
  domains: ApiFindBatchDomain[];
}) {
  const rows = domains
    .filter((item) => item.unchecked_accounts.length > 0)
    .map((item) => ({
      domain: item.domain,
      accounts: item.unchecked_accounts,
    }));
  if (!rows.length) return null;
  return (
    <details className="find-details" data-find-unchecked>
      <summary>
        未检查账号（{rows.reduce((sum, row) => sum + row.accounts.length, 0)}）
      </summary>
      <div className="find-unchecked-list">
        {rows.map((row) => (
          <div key={row.domain} className="find-unchecked-row">
            <strong>{row.domain}</strong>
            <div className="chip-row">
              {row.accounts.slice(0, 200).map((account) => (
                <span className="step-chip" key={`${row.domain}-${account}`}>
                  {account}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </details>
  );
}
