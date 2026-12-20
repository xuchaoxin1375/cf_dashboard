import { ArrowUpRight, Globe2, RefreshCw, X } from "lucide-react";
import { useRecordsBootstrap } from "../api/hooks";
import type { ApiFindHit } from "../api/types";
import { ApiError } from "../api/client";
import { apiErrorText } from "../shared/errors";
import { formatElapsed } from "../shared/format";
import { shortName, zoneSuffix } from "../shared/names";
import { recordTypeClass } from "../shared/recordTypes";
import { useDialogFocus } from "../shared/useDialogFocus";
import { zoneStatusInfo } from "../shared/zoneStatus";

function recordsErrorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return "域名不在该账号中，或已被删除";
  }
  return apiErrorText(error);
}

function LoadingRows() {
  return (
    <div className="domain-record-loading" aria-hidden="true">
      <span className="skeleton-line skeleton-w-60" />
      <span className="skeleton-line skeleton-w-45" />
      <span className="skeleton-line skeleton-w-70" />
      <span className="skeleton-line skeleton-w-40" />
    </div>
  );
}

export default function FindDetailDialog({
  hit,
  onClose,
  onOpenWorkspace,
}: {
  hit: ApiFindHit;
  onClose: () => void;
  onOpenWorkspace: (account: string, zone: string) => void;
}) {
  const zone = hit.zone || "";
  const state = zoneStatusInfo(hit.status);
  const nameservers = hit.nameservers ?? [];
  const records = useRecordsBootstrap(hit.account, zone, true);
  const data = records.data;
  const items = data?.items ?? [];
  const loading = records.isPending && !data;
  const refreshing = records.isFetching && !loading;
  const error = records.error ? recordsErrorText(records.error) : "";
  const dialogRef = useDialogFocus(onClose);

  function openWorkspace() {
    onClose();
    onOpenWorkspace(hit.account, zone);
  }

  let countText = "";
  if (loading) {
    countText = "正在读取记录…";
  } else if (data) {
    countText =
      data.mode === "server"
        ? `共 ${data.total} 条，当前显示前 ${items.length} 条`
        : `共 ${data.total} 条`;
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className="modal domain-detail-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="find-detail-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="find-detail-title">{zone || "域名详情"}</h2>
            <p className="modal-subtitle">
              跨账号查找命中 · 账号 {hit.account}
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="关闭"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="modal-body">
          <section
            className="domain-detail-section"
            aria-labelledby="find-detail-zone-title"
          >
            <div className="domain-detail-section-head">
              <Globe2 size={15} aria-hidden="true" />
              <h3 id="find-detail-zone-title">Zone 信息</h3>
            </div>
            <div className="form-grid domain-detail-facts">
              <div className="field">
                <span className="field-label">账号</span>
                <code className="domain-detail-value">{hit.account}</code>
              </div>
              <div className="field">
                <span className="field-label">状态</span>
                <span>
                  <span className={`status-pill ${state.tone}`}>
                    {state.label}
                  </span>
                </span>
              </div>
              <div className="field">
                <span className="field-label">Zone ID</span>
                <code className="domain-detail-value zone-id">
                  {hit.zone_id || "—"}
                </code>
              </div>
              <div className="field">
                <span className="field-label">扫描耗时</span>
                <span className="domain-detail-value">
                  {formatElapsed(hit.elapsed_ms)}
                </span>
              </div>
              <div className="field domain-detail-wide">
                <span className="field-label">Nameservers</span>
                {nameservers.length ? (
                  <span className="zone-ns-list">
                    {nameservers.map((ns) => (
                      <code key={ns}>{ns}</code>
                    ))}
                  </span>
                ) : (
                  <span className="zone-muted">—</span>
                )}
              </div>
            </div>
          </section>

          <section
            className="domain-detail-section domain-detail-records"
            aria-labelledby="find-detail-records-title"
          >
            <div className="domain-detail-section-head">
              <h3 id="find-detail-records-title">DNS 记录</h3>
              <span className="form-hint" aria-live="polite">
                {countText}
              </span>
              <button
                type="button"
                className="button ghost"
                onClick={() => void records.refetch()}
                disabled={records.isFetching}
                aria-busy={refreshing || undefined}
              >
                <RefreshCw
                  size={13}
                  className={refreshing ? "spin" : undefined}
                  aria-hidden="true"
                />
                {refreshing ? "刷新中…" : "刷新"}
              </button>
            </div>

            {error && data && (
              <div className="error-inline" role="alert">
                刷新失败，显示上次结果：{error}
                <button
                  type="button"
                  className="link-button"
                  onClick={() => void records.refetch()}
                >
                  重试
                </button>
              </div>
            )}

            {loading ? (
              <div
                className="data-table-wrap domain-record-box"
                aria-busy="true"
              >
                <LoadingRows />
              </div>
            ) : error && !data ? (
              <div className="empty-state domain-record-empty">
                <p className="empty-title">DNS 记录读取失败</p>
                <p className="empty-copy">{error}</p>
                <button
                  type="button"
                  className="button"
                  onClick={() => void records.refetch()}
                >
                  重试
                </button>
              </div>
            ) : items.length === 0 ? (
              <div className="empty-state domain-record-empty">
                <p className="empty-title">该域名暂无 DNS 记录</p>
                <p className="empty-copy">可打开工作台为该域名新增记录。</p>
              </div>
            ) : (
              <div
                className="data-table-wrap"
                role="region"
                aria-label="域名 DNS 记录"
                tabIndex={0}
              >
                <table className="data-table domain-records-table">
                  <thead>
                    <tr>
                      <th scope="col">名称</th>
                      <th scope="col">类型</th>
                      <th scope="col">内容</th>
                      <th scope="col">代理</th>
                      <th scope="col">TTL</th>
                      <th scope="col">备注</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((record) => (
                      <tr key={record.id}>
                        <td>
                          <span className="record-name" title={record.name}>
                            {shortName(record.name, zone)}
                            {zoneSuffix(record.name, zone) && (
                              <span className="record-zone">
                                {zoneSuffix(record.name, zone)}
                              </span>
                            )}
                          </span>
                        </td>
                        <td>
                          <span
                            className={`type-pill ${recordTypeClass(record.type)}`}
                          >
                            {record.type}
                          </span>
                        </td>
                        <td
                          className="content-cell domain-record-content"
                          title={record.content}
                        >
                          <code>{record.content}</code>
                        </td>
                        <td>
                          {record.proxied ? (
                            <span className="proxy-on">
                              <span className="proxy-dot" /> 已代理
                            </span>
                          ) : (
                            <span className="proxy-off">
                              <span className="proxy-dot" /> 仅 DNS
                            </span>
                          )}
                        </td>
                        <td>{record.ttl === 1 ? "自动" : record.ttl}</td>
                        <td
                          className="comment-cell"
                          title={record.comment || undefined}
                        >
                          {record.comment || (
                            <span className="muted">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {data?.mode === "server" && (
              <p className="form-hint domain-detail-note">
                该域名记录超过 500 条，这里仅预览前 {items.length} 条；完整记录请在打开工作台后分页查看。
              </p>
            )}
          </section>
        </div>

        <footer className="modal-actions">
          <button type="button" className="button ghost" onClick={onClose}>
            关闭
          </button>
          <span className="modal-action-spacer" />
          <button
            type="button"
            className="button primary"
            onClick={openWorkspace}
          >
            <ArrowUpRight size={15} aria-hidden="true" />
            打开工作台
          </button>
        </footer>
      </div>
    </div>
  );
}
