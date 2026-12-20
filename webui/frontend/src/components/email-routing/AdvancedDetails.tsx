import type { ApiEmailRoutingStatus } from "../../types";

type Props = {
  status: ApiEmailRoutingStatus | undefined;
  zoneStatus: string;
  catchAllTo: string[];
  nonCloudflareMx: string[];
};

export default function AdvancedDetails({
  status,
  zoneStatus,
  catchAllTo,
  nonCloudflareMx,
}: Props) {

    const required = status?.required_records ?? [];
    const mxRecords = status?.mx_records ?? [];
    return (
      <details className="email-routing-advanced">
        <summary>高级详情（MX、所需记录、路由状态）</summary>
        <div className="email-routing-detail-grid">
          <div>
            <span>zone 状态</span>
            <strong>{zoneStatus || "—"}</strong>
          </div>
          <div>
            <span>routing</span>
            <strong>
              {status ? (status.routing_enabled ? "已启用" : "未启用") : "—"}
            </strong>
          </div>
          <div>
            <span>catch-all</span>
            <strong>{catchAllTo.length ? catchAllTo.join(", ") : "未设置"}</strong>
          </div>
          <div>
            <span>所需记录</span>
            <strong>{required.length ? `${required.length} 条` : "—"}</strong>
          </div>
        </div>
        {status?.records_error && (
          <div className="error-inline email-routing-notice">
            读取邮箱路由记录失败：{status.records_error}
          </div>
        )}
        {required.length > 0 && (
          <div className="email-routing-records">
            <div className="email-routing-records-head">
              <span>类型</span>
              <span>名称</span>
              <span>内容</span>
              <span>优先级</span>
            </div>
            {required.map((record) => (
              <div key={`${record.type}:${record.name}:${record.content}`}>
                <code>{record.type}</code>
                <span>{record.name}</span>
                <span>{record.content}</span>
                <span>{record.priority ?? "—"}</span>
              </div>
            ))}
          </div>
        )}
        {mxRecords.length > 0 && (
          <>
            <p className="field-hint">当前 MX 记录</p>
            <div className="email-routing-records">
              {mxRecords.map((record) => {
                const isNonCloudflare = nonCloudflareMx.includes(record.content);
                return (
                  <div
                    key={`${record.name}:${record.content}:${record.priority ?? ""}`}
                    className={isNonCloudflare ? "is-warning" : ""}
                  >
                    <code>MX</code>
                    <span>{record.name}</span>
                    <span>{record.content}</span>
                    <span>{record.priority ?? "—"}</span>
                  </div>
                );
              })}
            </div>
          </>
        )}
        <p className="field-hint">
          高级详情只用于排障；日常配置不需要看这些原始字段。
        </p>
      </details>
    );
  }
