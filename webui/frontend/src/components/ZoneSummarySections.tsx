import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { type ReactNode, useId } from "react";
import { useEmailRoutingStatus, useRecordsBootstrap } from "../api/hooks";
import type { ApiEmailRoutingStatus, RecordsBootstrap } from "../types";

type SummaryQuery<T> = {
  data: T | undefined;
  isLoading: boolean;
  isFetching: boolean;
  isError: boolean;
  error: unknown;
  dataUpdatedAt: number;
  refetch: () => Promise<unknown>;
};

function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message;
  return String(error || "读取失败");
}

function formatClock(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return "";
  return new Date(ms).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function sectionMeta<T>(query: SummaryQuery<T>): string {
  const hasData = query.data !== undefined;
  if (query.isFetching) return hasData ? "刷新中…" : "读取中…";
  if (query.isError && !hasData) return "读取失败";
  const clock = formatClock(query.dataUpdatedAt);
  return clock ? `只读 · ${clock} 更新` : "只读";
}

function RetryButton({
  label,
  busy,
  onClick,
  sectionKey,
}: {
  label: string;
  busy: boolean;
  onClick: () => void;
  sectionKey: string;
}) {
  return (
    <button
      type="button"
      className="side-summary-retry"
      data-summary-retry={sectionKey}
      aria-label={`重试读取「${label}」`}
      disabled={busy}
      onClick={onClick}
    >
      <RefreshCw
        size={11}
        className={busy ? "spin" : undefined}
        aria-hidden="true"
      />
      {busy ? "重试中…" : "重试"}
    </button>
  );
}

function QuerySection<T>({
  sectionKey,
  title,
  query,
  children,
}: {
  sectionKey: string;
  title: string;
  query: SummaryQuery<T>;
  children: (data: T) => ReactNode;
}) {
  const headingId = useId();
  const data = query.data;
  const hasData = data !== undefined;
  return (
    <section
      className="side-summary-section"
      data-summary-section={sectionKey}
      aria-labelledby={headingId}
    >
      <header className="side-summary-section-head">
        <h3 id={headingId}>{title}</h3>
        <span
          className="side-summary-section-meta"
          data-summary-section-meta={sectionKey}
        >
          {sectionMeta(query)}
        </span>
      </header>
      {query.isLoading && !hasData ? (
        <p
          className="side-summary-section-state"
          role="status"
          data-summary-section-state="loading"
        >
          <Loader2 size={12} className="spin" aria-hidden="true" />
          <span>正在读取只读摘要…</span>
        </p>
      ) : query.isError && !hasData ? (
        <div
          className="side-summary-section-state is-error"
          role="alert"
          data-summary-section-state="error"
        >
          <AlertTriangle size={12} aria-hidden="true" />
          <span className="side-summary-section-state-copy">
            读取失败：{errorMessage(query.error)}
          </span>
          <RetryButton
            sectionKey={sectionKey}
            label={title}
            busy={query.isFetching}
            onClick={() => void query.refetch()}
          />
        </div>
      ) : hasData ? (
        <>
          {query.isError ? (
            <div
              className="side-summary-section-state is-warning"
              role="status"
              data-summary-section-state="stale"
            >
              <AlertTriangle size={12} aria-hidden="true" />
              <span className="side-summary-section-state-copy">
                刷新失败，显示缓存数据
              </span>
              <RetryButton
                sectionKey={sectionKey}
                label={title}
                busy={query.isFetching}
                onClick={() => void query.refetch()}
              />
            </div>
          ) : null}
          {children(data)}
        </>
      ) : null}
    </section>
  );
}

function EmailSummaryFields({ status }: { status: ApiEmailRoutingStatus }) {
  const settingsError = status.settings_error?.trim() ?? "";
  const catchAllError = status.catch_all_error?.trim() ?? "";
  const rulesError = status.rules_error?.trim() ?? "";
  const recordsError = status.records_error?.trim() ?? "";
  const catchAll = status.catch_all;
  const rules = status.rules ?? [];
  const rulesEnabled = rules.filter((rule) => rule.enabled).length;
  const mxRecords = status.mx_records ?? [];
  const nonCloudflareMx = status.non_cloudflare_mx ?? [];
  const catchAllEnabled = Boolean(catchAll?.enabled);
  const catchAllTo = catchAll?.forward_to ?? [];

  let catchAllText = "未开启";
  if (catchAllError) {
    catchAllText = "读取失败";
  } else if (catchAllEnabled) {
    catchAllText = catchAllTo.length
      ? `已开启 → ${catchAllTo.join("、")}`
      : "已开启";
  }

  let rulesText = "读取失败";
  if (!rulesError) {
    rulesText = rules.length
      ? `${rules.length} 条（${rulesEnabled} 条启用）`
      : "0 条";
  }

  let mxText = "读取失败";
  if (!recordsError) {
    if (nonCloudflareMx.length > 0) {
      mxText = `Cloudflare ${mxRecords.length} 条；检测到非 Cloudflare MX ${nonCloudflareMx.length} 条`;
    } else {
      mxText = mxRecords.length
        ? `${mxRecords.length} 条 Cloudflare MX`
        : "未检测到 Cloudflare MX";
    }
  }

  return (
    <dl className="side-summary-section-fields">
      <dt>启用状态</dt>
      <dd data-summary-section-field="emailStatus" className="side-summary-strong">
        {status.routing_enabled ? "已启用" : "未启用"}
      </dd>
      <dt>子地址</dt>
      <dd
        data-summary-section-field="emailSubaddress"
        title={settingsError || undefined}
      >
        {settingsError
          ? "读取失败"
          : status.support_subaddress
            ? "支持"
            : "未启用"}
      </dd>
      <dt>Catch-all</dt>
      <dd
        data-summary-section-field="emailCatchAll"
        title={catchAllError || undefined}
      >
        {catchAllText}
      </dd>
      <dt>转发规则</dt>
      <dd
        data-summary-section-field="emailRules"
        title={rulesError || undefined}
      >
        {rulesText}
      </dd>
      <dt>MX 记录</dt>
      <dd
        data-summary-section-field="emailMx"
        title={recordsError || undefined}
        className={
          !recordsError && nonCloudflareMx.length > 0
            ? "is-warning"
            : undefined
        }
      >
        {mxText}
      </dd>
      {!recordsError && nonCloudflareMx.length > 0 ? (
        <>
          <dt>其他 MX</dt>
          <dd
            data-summary-section-field="emailOtherMx"
            className="is-warning"
          >
            {nonCloudflareMx.join("、")}
          </dd>
        </>
      ) : null}
    </dl>
  );
}

function DnsSummaryFields({ records }: { records: RecordsBootstrap }) {
  const items = records.items ?? [];
  const total = records.total ?? items.length;
  const local = records.mode === "local";
  const typeCounts = new Map<string, number>();
  if (local) {
    for (const item of items) {
      typeCounts.set(item.type, (typeCounts.get(item.type) ?? 0) + 1);
    }
  }
  const sortedTypes = [...typeCounts.entries()].sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  );
  const fullTypesText = sortedTypes.map(([type, count]) => `${type} ${count}`).join(" · ");
  const typeParts = sortedTypes
    .slice(0, 4)
    .map(([type, count]) => `${type} ${count}`);
  if (sortedTypes.length > 4) {
    typeParts.push(`+${sortedTypes.length - 4} 类`);
  }
  const typeText = local
    ? items.length
      ? typeParts.join(" · ")
      : "暂无记录"
    : "记录较多，请在详情按类型查看";
  const proxiedText = local
    ? `${items.filter((item) => item.proxied).length} 条`
    : "请在详情查看";
  const preview = items.slice(0, 3);
  return (
    <dl className="side-summary-section-fields">
      <dt>记录总数</dt>
      <dd data-summary-section-field="dnsTotal" className="side-summary-strong">
        {total} 条
      </dd>
      <dt>类型分布</dt>
      <dd
        data-summary-section-field="dnsTypes"
        title={local && fullTypesText ? fullTypesText : undefined}
      >
        {typeText}
      </dd>
      <dt>代理记录</dt>
      <dd data-summary-section-field="dnsProxied">{proxiedText}</dd>
      <dt>记录预览</dt>
      <dd data-summary-section-field="dnsPreview">
        {preview.length ? (
          <div className="side-summary-record-list">
            {preview.map((item, index) => (
              <div
                className="side-summary-record"
                key={item.id || `${item.type}-${item.name}-${index}`}
                data-summary-record
                data-summary-record-type={item.type}
              >
                <span className="side-summary-record-badge">{item.type}</span>
                <span className="side-summary-record-body">
                  <span className="side-summary-record-line">
                    <span
                      className="side-summary-record-name"
                      title={item.name}
                    >
                      {item.name}
                    </span>
                    {item.proxied ? (
                      <span className="side-summary-record-proxy">已代理</span>
                    ) : null}
                  </span>
                  <span
                    className="side-summary-record-content"
                    title={item.content}
                  >
                    {item.content}
                  </span>
                </span>
              </div>
            ))}
            {total > preview.length ? (
              <p className="side-summary-section-note">
                {local ? "仅预览前 3 条" : "仅预览当前页前 3 条"}，共 {total} 条
              </p>
            ) : null}
          </div>
        ) : (
          <span className="zone-muted">暂无记录</span>
        )}
      </dd>
    </dl>
  );
}

/**
 * 摘要抽屉中的两块只读补充信息：邮箱转发与 DNS 记录摘要。
 * 优先复用 React Query 会话缓存（与域名详情页共用 query key），缓存缺失或过期时只读加载并缓存。
 */
export default function ZoneSummarySections({
  account,
  zone,
  enabled,
}: {
  account: string;
  zone: string;
  enabled: boolean;
}) {
  const emailQuery = useEmailRoutingStatus(account, zone, enabled);
  const recordsQuery = useRecordsBootstrap(account, zone, enabled);
  return (
    <div className="side-summary-sections" data-summary-sections>
      <QuerySection
        sectionKey="email"
        title="邮箱转发"
        query={emailQuery}
      >
        {(status) => <EmailSummaryFields status={status} />}
      </QuerySection>
      <QuerySection
        sectionKey="dns"
        title="DNS 记录"
        query={recordsQuery}
      >
        {(records) => <DnsSummaryFields records={records} />}
      </QuerySection>
    </div>
  );
}
