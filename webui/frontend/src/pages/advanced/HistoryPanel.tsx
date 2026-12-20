import { ChevronLeft, ChevronRight, History, RefreshCw } from "lucide-react";
import { useState } from "react";
import { useAudit, useHistory } from "../../api/hooks";
import { errorText, formatWhen } from "./helpers";

export default function HistoryPanel({ onNotify }: { onNotify: (message: string) => void }) {
  const [tab, setTab] = useState<"history" | "audit">("history");
  const [offset, setOffset] = useState(0);
  const limit = 50;
  const history = useHistory(tab === "history", limit, offset);
  const audit = useAudit(tab === "audit", limit, offset);
  const active = tab === "history" ? history : audit;
  const historyRows = history.data?.items ?? [];
  const auditRows = audit.data?.items ?? [];
  const total = active.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / limit));
  const page = Math.floor(offset / limit) + 1;

  function refresh() {
    void active.refetch();
    onNotify("已刷新" + (tab === "history" ? "任务历史" : "审计日志"));
  }

  return (
    <section className="panel wide">
      <div className="panel-head">
        <History size={17} />
        <div>
          <h2>历史与审计</h2>
          <p>任务终态与单条/批量写入记录；按时间倒序分页加载。</p>
        </div>
      </div>
      <div className="tab-row">
        <button
          className={`tab-button ${tab === "history" ? "active" : ""}`}
          onClick={() => {
            setTab("history");
            setOffset(0);
          }}
        >
          任务历史
        </button>
        <button
          className={`tab-button ${tab === "audit" ? "active" : ""}`}
          onClick={() => {
            setTab("audit");
            setOffset(0);
          }}
        >
          审计日志
        </button>
        <button className="button ghost" onClick={refresh} disabled={active.isFetching}>
          <RefreshCw size={14} className={active.isFetching ? "spin" : ""} /> 刷新
        </button>
      </div>
      {active.error && (
        <div className="error-inline">
          读取失败：{errorText(active.error)}
          <button className="link-button" onClick={() => void active.refetch()}>
            重试
          </button>
        </div>
      )}
      {active.isPending ? (
        <p className="form-hint">正在读取…</p>
      ) : tab === "history" ? (
        <div
          className="data-table-wrap"
          role="region"
          aria-label="任务历史"
          tabIndex={0}
        >
          <table className="data-table">
            <thead>
              <tr>
                <th>结束时间</th>
                <th>任务</th>
                <th>账号</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              {historyRows.map((row) => (
                <tr key={row.id}>
                  <td>{formatWhen(row.finished_at || row.created_at)}</td>
                  <td>
                    <strong>{row.id}</strong> · {row.mode}
                    <small>{row.label}</small>
                  </td>
                  <td>{row.accounts || "—"}</td>
                  <td>
                    <span className={`status-pill ${row.status}`}>{row.status}</span>
                  </td>
                </tr>
              ))}
              {historyRows.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    暂无历史记录
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          className="data-table-wrap"
          role="region"
          aria-label="审计日志"
          tabIndex={0}
        >
          <table className="data-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>类型</th>
                <th>账号</th>
                <th>详情</th>
              </tr>
            </thead>
            <tbody>
              {auditRows.map((row) => (
                <tr key={row.id}>
                  <td>{formatWhen(row.ts)}</td>
                  <td>{row.kind}</td>
                  <td>{row.account || "—"}</td>
                  <td>{row.detail || "—"}</td>
                </tr>
              ))}
              {auditRows.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    暂无审计记录
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      <div className="pager advanced-pager">
        <button
          className="button ghost"
          onClick={() => setOffset(Math.max(0, offset - limit))}
          disabled={page <= 1}
        >
          <ChevronLeft size={14} /> 上一页
        </button>
        <span>
          {page} / {pages} · 共 {total} 条
        </span>
        <button
          className="button ghost"
          onClick={() => setOffset(offset + limit)}
          disabled={page >= pages}
        >
          下一页 <ChevronRight size={14} />
        </button>
      </div>
    </section>
  );
}
