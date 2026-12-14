import {
  ArrowUpRight,
  Copy,
  Download,
  Globe2,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useMemo, useState } from "react";
import AddZonesDialog from "../components/AddZonesDialog";
import {
  downloadZoneCsv,
  useAccounts,
  useZoneActivationCheck,
  useZones,
} from "../api/hooks";
import type { Zone } from "../types";
import { copyText } from "../shared/clipboard";

const STATUS_LABEL: Record<string, string> = {
  active: "已激活",
  pending: "待激活",
  moved: "待迁移",
};

function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? (status || "未知");
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export default function ZonesPage({
  account,
  onAccount,
  onOpenZone,
  onNotify,
}: {
  account: string;
  onAccount: (name: string) => void;
  onOpenZone: (account: string, zone: string) => void;
  onNotify: (message: string) => void;
}) {
  const accountsQuery = useAccounts();
  const zonesQuery = useZones(account);
  const activation = useZoneActivationCheck();
  const [filter, setFilter] = useState("");
  const [status, setStatus] = useState("all");
  const [addOpen, setAddOpen] = useState(false);
  const [activating, setActivating] = useState<string | null>(null);

  const accounts = accountsQuery.data ?? [];
  const zones = zonesQuery.data ?? [];
  const filtered = useMemo(() => {
    const keyword = filter.trim().toLowerCase();
    return zones.filter((zone) => {
      if (status !== "all" && zone.status !== status) return false;
      return !keyword || zone.name.toLowerCase().includes(keyword);
    });
  }, [zones, filter, status]);
  const pending = zones.filter((zone) => zone.status === "pending").length;
  const refreshing = zonesQuery.isFetching;

  async function copyNameservers(zone: Zone) {
    const nameservers = zone.nameservers ?? [];
    if (!nameservers.length) {
      onNotify("该域名还没有 nameserver 信息");
      return;
    }
    const ok = await copyText(nameservers.join("\n"));
    onNotify(
      ok
        ? `已复制 ${zone.name} 的 ${nameservers.length} 个 NS`
        : "复制失败，请手动选择",
    );
  }

  async function triggerActivation(zone: Zone) {
    if (activating) return;
    setActivating(zone.name);
    try {
      await activation.mutateAsync({ account, zone: zone.name });
      onNotify(`已请求催激活：${zone.name}`);
    } catch (error) {
      onNotify("催激活失败：" + messageOf(error));
    } finally {
      setActivating(null);
    }
  }

  async function exportZones() {
    if (!account) return;
    try {
      await downloadZoneCsv(account);
      onNotify("已导出 zone CSV");
    } catch (error) {
      onNotify("导出失败：" + messageOf(error));
    }
  }

  function nameservers(zone: Zone) {
    if (!zone.nameservers?.length) {
      return <span className="zone-muted">—</span>;
    }
    return (
      <span className="zone-ns-list">
        {zone.nameservers.map((ns) => (
          <code key={ns}>{ns}</code>
        ))}
      </span>
    );
  }

  function actions(zone: Zone) {
    return (
      <div className="zone-actions">
        <button
          type="button"
          className="table-action"
          onClick={() => onOpenZone(account, zone.name)}
        >
          <ArrowUpRight size={13} aria-hidden="true" />
          打开
        </button>
        <button
          type="button"
          className="table-action"
          onClick={() => void copyNameservers(zone)}
          disabled={!zone.nameservers?.length}
        >
          <Copy size={13} aria-hidden="true" />
          复制 NS
        </button>
        {(zone.status === "pending" || zone.status === "moved") && (
          <button
            type="button"
            className="table-action"
            onClick={() => void triggerActivation(zone)}
            disabled={activating === zone.name}
          >
            {activating === zone.name ? (
              <Loader2 size={13} className="spin" aria-hidden="true" />
            ) : (
              <ShieldCheck size={13} aria-hidden="true" />
            )}
            催激活
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="zones-page" data-zones-page>
      <header className="page-head zones-head">
        <div className="page-head-copy">
          <div className="eyebrow">DOMAINS</div>
          <h1>域名管理</h1>
          <p className="page-sub">
            管理 Cloudflare 账号下的 zone；这里只创建域名，不写 DNS 记录，也不修改注册商 NS。
          </p>
        </div>
        <div className="page-actions">
          <button
            type="button"
            className="button"
            onClick={() => void exportZones()}
            disabled={!account}
            title="导出该账号全部域名与 nameservers"
          >
            <Download size={15} aria-hidden="true" />
            导出 CSV
          </button>
          <button
            type="button"
            className="button"
            onClick={() => void zonesQuery.refetch()}
            disabled={!account || refreshing}
          >
            <RefreshCw
              size={15}
              aria-hidden="true"
              className={refreshing ? "spin" : undefined}
            />
            {refreshing ? "刷新中" : "刷新"}
          </button>
          <button
            type="button"
            className="button primary"
            onClick={() => setAddOpen(true)}
            disabled={!account}
            data-add-zone
          >
            <Plus size={15} aria-hidden="true" />
            添加域名
          </button>
        </div>
      </header>

      <div className="context-strip zones-context">
        <Globe2 size={14} aria-hidden="true" />
        <strong className="context-zone">{account || "未选择账号"}</strong>
        <span className="context-meta">{zones.length} 个域名</span>
        {pending > 0 && (
          <span className="status-badge pending">{pending} 待激活</span>
        )}
        <span className="strip-spacer" />
        <span className="refresh-note">
          {zonesQuery.isPending ? "读取中…" : `已加载 ${zones.length} 个`}
        </span>
      </div>

      <section className="panel wide zones-panel">
        <div className="zones-toolbar">
          <label className="field zones-account">
            <span className="field-label">账号</span>
            <select
              value={account}
              onChange={(event) => onAccount(event.target.value)}
              disabled={accountsQuery.isPending || accounts.length === 0}
              aria-label="账号"
            >
              {accounts.length === 0 && <option value="">无可用账号</option>}
              {accounts.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field zones-search">
            <span className="field-label">搜索域名</span>
            <span className="zones-search-input">
              <Search size={14} aria-hidden="true" />
              <input
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
                placeholder="过滤域名"
                aria-label="过滤域名"
                autoComplete="off"
                spellCheck={false}
              />
            </span>
          </label>
          <label className="field zones-status">
            <span className="field-label">状态</span>
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
              aria-label="状态筛选"
            >
              <option value="all">全部状态</option>
              <option value="active">已激活</option>
              <option value="pending">待激活</option>
              <option value="moved">待迁移</option>
            </select>
          </label>
          <span className="zones-toolbar-spacer" />
          <span className="zones-count">
            显示 {filtered.length}/{zones.length}
          </span>
        </div>

        {!account ? (
          <div className="empty-state">
            <p className="empty-title">先选择账号</p>
            <p className="empty-copy">选择账号后即可查看和管理域名。</p>
          </div>
        ) : zonesQuery.isPending ? (
          <div className="data-banner subtle" role="status">
            <Loader2 size={14} className="spin" aria-hidden="true" />
            正在读取域名…
          </div>
        ) : zonesQuery.isError ? (
          <div className="empty-state">
            <p className="empty-title">域名读取失败</p>
            <p className="empty-copy">{messageOf(zonesQuery.error)}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => void zonesQuery.refetch()}
            >
              <RefreshCw size={15} aria-hidden="true" /> 重试
            </button>
          </div>
        ) : zones.length === 0 ? (
          <div className="empty-state">
            <Globe2 size={26} aria-hidden="true" />
            <p className="empty-title">该账号还没有域名</p>
            <p className="empty-copy">
              添加第一个域名后，回到 DNS 记录页即可管理解析。
            </p>
            <button
              type="button"
              className="button primary"
              onClick={() => setAddOpen(true)}
            >
              <Plus size={15} aria-hidden="true" /> 添加域名
            </button>
          </div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <p className="empty-title">没有匹配域名</p>
            <p className="empty-copy">调整搜索关键字或状态筛选。</p>
          </div>
        ) : (
          <>
            <div
              className="table-wrap zones-table-wrap"
              role="region"
              aria-label="域名列表"
              tabIndex={0}
            >
              <table className="zones-table">
                <thead>
                  <tr>
                    <th scope="col">域名</th>
                    <th scope="col">状态</th>
                    <th scope="col">Zone ID</th>
                    <th scope="col">Nameservers</th>
                    <th scope="col" className="zones-actions-head">
                      操作
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((zone) => (
                    <tr key={zone.id || zone.name} data-zone-row={zone.name}>
                      <td>
                        <span className="zone-domain-name">{zone.name}</span>
                      </td>
                      <td>
                        <span
                          className={`status-badge ${zone.status}`}
                          title={zone.status}
                        >
                          {statusLabel(zone.status)}
                        </span>
                      </td>
                      <td>
                        <code className="zone-id">{zone.id || "—"}</code>
                      </td>
                      <td>{nameservers(zone)}</td>
                      <td>{actions(zone)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="zone-cards">
              {filtered.map((zone) => (
                <article
                  className="zone-card"
                  key={zone.id || zone.name}
                  data-zone-card={zone.name}
                >
                  <div className="zone-card-head">
                    <span className="zone-domain-name" title={zone.name}>
                      {zone.name}
                    </span>
                    <span
                      className={`status-badge ${zone.status}`}
                      title={zone.status}
                    >
                      {statusLabel(zone.status)}
                    </span>
                  </div>
                  <div className="zone-card-meta">
                    <span>Zone ID</span>
                    <code className="zone-id">{zone.id || "—"}</code>
                  </div>
                  <div className="zone-card-ns">
                    <span className="zone-card-label">Nameservers</span>
                    {nameservers(zone)}
                  </div>
                  {actions(zone)}
                </article>
              ))}
            </div>
          </>
        )}
      </section>

      {addOpen && (
        <AddZonesDialog
          accounts={accounts}
          account={account}
          onAccount={onAccount}
          onClose={() => setAddOpen(false)}
          onNotify={onNotify}
        />
      )}
    </div>
  );
}
