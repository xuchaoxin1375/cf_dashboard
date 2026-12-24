import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ArrowUpRight,
  Copy,
  Download,
  Globe2,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  downloadZoneCsv,
  requestZoneActivation,
  useAccounts,
  useZoneActivationCheck,
  useZones,
} from "../api/hooks";
import type { Zone } from "../types";
import MovedRemovalDialog from "../components/MovedRemovalDialog";
import RemoveZonesDialog from "../components/RemoveZonesDialog";
import {
  ResizeHandle,
  useColumnWidths,
  type ColSpec,
  type ColumnWidths,
} from "../components/ColumnResize";
import { copyText } from "../shared/clipboard";
import { downloadCsv } from "../shared/csv";
import { timestamp } from "../shared/format";
import { readStoredMovedRemovalId } from "../shared/movedRemoval";
import { zoneListStatusLabel } from "../shared/zoneStatus";

const ZONE_EXIT_MS = 220;
const ZONES_SELECTION_STORAGE_KEY = "cf-zones-selected";
const CHECK_W = 38;
const ACTION_W = 248;
const FILLER_MIN = 40;
const FIXED_EXTRA = CHECK_W + ACTION_W;
const ZONES_COLS_STORAGE_KEY = "cf-zones-cols";

type SortKey = "name" | "status" | "id" | "nameservers";

const COLUMN_SPECS: Array<ColSpec & { id: SortKey }> = [
  { id: "name", label: "域名", min: 140, def: 210, max: 420 },
  { id: "status", label: "状态", min: 84, def: 96, max: 160 },
  { id: "id", label: "Zone ID", min: 150, def: 200, max: 400 },
  { id: "nameservers", label: "Nameservers", min: 160, def: 220, max: 480 },
];

const SORT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "默认顺序" },
  ...COLUMN_SPECS.flatMap((column) => [
    { value: column.id, label: `${column.label}升序` },
    { value: `-${column.id}`, label: `${column.label}降序` },
  ]),
];

const STATUS_SORT_RANK: Record<string, number> = {
  active: 0,
  pending: 1,
  moved: 2,
};

function isSortKey(value: string): value is SortKey {
  return COLUMN_SPECS.some((column) => column.id === value);
}

function zoneSortValue(zone: Zone, key: SortKey): string {
  if (key === "name") return zone.name.toLowerCase();
  if (key === "status") return zone.status;
  if (key === "id") return (zone.id || "").toLowerCase();
  return (zone.nameservers ?? []).join(" ").toLowerCase();
}

function compareZones(a: Zone, b: Zone, key: SortKey): number {
  if (key === "status") {
    const rankA = STATUS_SORT_RANK[a.status] ?? 9;
    const rankB = STATUS_SORT_RANK[b.status] ?? 9;
    if (rankA !== rankB) return rankA - rankB;
  }
  const result = zoneSortValue(a, key).localeCompare(zoneSortValue(b, key));
  if (result !== 0) return result;
  return a.name.toLowerCase().localeCompare(b.name.toLowerCase());
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function readStoredSelection(account: string): Set<string> {
  if (!account) return new Set();
  try {
    const raw = sessionStorage.getItem(ZONES_SELECTION_STORAGE_KEY);
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return new Set();
    }
    const values = (parsed as Record<string, unknown>)[account];
    if (!Array.isArray(values)) return new Set();
    return new Set(
      values.filter(
        (item): item is string => typeof item === "string" && item.length > 0,
      ),
    );
  } catch {
    return new Set();
  }
}

function writeStoredSelection(account: string, names: Set<string>): void {
  if (!account) return;
  try {
    const raw = sessionStorage.getItem(ZONES_SELECTION_STORAGE_KEY);
    let parsed: Record<string, unknown> = {};
    if (raw) {
      const value: unknown = JSON.parse(raw);
      if (value && typeof value === "object" && !Array.isArray(value)) {
        parsed = { ...(value as Record<string, unknown>) };
      }
    }
    if (names.size) parsed[account] = [...names];
    else delete parsed[account];
    if (Object.keys(parsed).length) {
      sessionStorage.setItem(
        ZONES_SELECTION_STORAGE_KEY,
        JSON.stringify(parsed),
      );
    } else {
      sessionStorage.removeItem(ZONES_SELECTION_STORAGE_KEY);
    }
  } catch {
    // 会话存储不可用时仅保留内存选择。
  }
}

function ZonesTableHead({
  allSelected = false,
  partiallySelected = false,
  disabled = false,
  onToggleAll,
  sort = "",
  onSort,
  colw,
}: {
  allSelected?: boolean;
  partiallySelected?: boolean;
  disabled?: boolean;
  onToggleAll?: () => void;
  sort?: string;
  onSort?: (key: SortKey) => void;
  colw?: ColumnWidths;
} = {}) {
  const rawSort = sort.trim();
  const rawKey = rawSort.startsWith("-") ? rawSort.slice(1) : rawSort;
  const sortKey = isSortKey(rawKey) ? rawKey : null;
  const sortDesc = rawSort.startsWith("-");

  function sortIcon(key: SortKey) {
    if (sortKey !== key) {
      return <ArrowUpDown size={13} className="muted-icon" aria-hidden="true" />;
    }
    return sortDesc ? (
      <ArrowDown size={13} aria-hidden="true" />
    ) : (
      <ArrowUp size={13} aria-hidden="true" />
    );
  }

  function ariaSort(key: SortKey) {
    if (!onSort) return undefined;
    if (sortKey !== key) return "none" as const;
    return sortDesc ? ("descending" as const) : ("ascending" as const);
  }

  return (
    <thead>
      <tr>
        <th scope="col" className="check-cell">
          <label className="checkbox-hit">
            <input
              type="checkbox"
              checked={allSelected}
              disabled={disabled}
              ref={(element) => {
                if (element) element.indeterminate = partiallySelected;
              }}
              onChange={() => onToggleAll?.()}
              aria-label="全选当前筛选结果"
            />
          </label>
        </th>
        {COLUMN_SPECS.map((spec) => (
          <th key={spec.id} scope="col" aria-sort={ariaSort(spec.id)}>
            {onSort ? (
              <button
                type="button"
                className={sortKey === spec.id ? "active" : undefined}
                onClick={() => onSort(spec.id)}
              >
                {spec.label} {sortIcon(spec.id)}
              </button>
            ) : (
              <span>{spec.label}</span>
            )}
            {colw && (
              <ResizeHandle
                column={spec.id}
                label={spec.label}
                value={colw.widths[spec.id]}
                min={spec.min}
                max={spec.max}
                onPreview={(width) => colw.preview(spec.id, width)}
                onCommit={(width) => colw.commit(spec.id, width)}
                onReset={() => colw.reset(spec.id)}
              />
            )}
          </th>
        ))}
        <th className="filler-cell" aria-hidden="true" />
        <th scope="col" className="sticky-action zones-actions-head">
          操作
        </th>
      </tr>
    </thead>
  );
}

function ZonesLoadingSkeleton() {
  return (
    <div className="zones-loading" aria-busy="true">
      <div className="table-wrap zones-table-wrap" aria-hidden="true">
        <table className="records-table zones-table zones-skeleton-table">
          <ZonesTableHead />
          <tbody>
            {Array.from({ length: 5 }).map((_, index) => (
              <tr className="zone-skeleton-row" key={index}>
                <td className="check-cell">
                  <span className="skeleton-line skeleton-dot" />
                </td>
                <td>
                  <span className="skeleton-line skeleton-w-60" />
                </td>
                <td>
                  <span className="skeleton-line skeleton-pill" />
                </td>
                <td>
                  <span className="skeleton-line skeleton-w-45" />
                </td>
                <td className="zone-ns-cell">
                  <span className="skeleton-line skeleton-w-55" />
                  <span className="skeleton-line skeleton-w-40 skeleton-second" />
                </td>
                <td className="filler-cell" aria-hidden="true" />
                <td className="sticky-action">
                  <span className="zone-skeleton-actions">
                    <span className="skeleton-line skeleton-pill" />
                    <span className="skeleton-line skeleton-pill" />
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="zone-cards zone-cards-skeleton" aria-hidden="true">
        {Array.from({ length: 3 }).map((_, index) => (
          <div className="zone-card-skeleton" key={index}>
            <div className="zone-skeleton-card-head">
              <span className="skeleton-line skeleton-w-55" />
              <span className="skeleton-line skeleton-pill" />
            </div>
            <span className="skeleton-line skeleton-w-45 skeleton-second" />
            <span className="skeleton-line skeleton-w-70 skeleton-second" />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function ZonesPage({
  account,
  onAccount,
  onOpenZone,
  onAddZone,
  onNotify,
}: {
  account: string;
  onAccount: (name: string) => void;
  onOpenZone: (account: string, zone: string) => void;
  onAddZone: () => void;
  onNotify: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const accountsQuery = useAccounts();
  const zonesQuery = useZones(account);
  const activation = useZoneActivationCheck();
  const colw = useColumnWidths(
    COLUMN_SPECS,
    FIXED_EXTRA,
    FILLER_MIN,
    ZONES_COLS_STORAGE_KEY,
  );
  const [filter, setFilter] = useState("");
  const [status, setStatus] = useState("all");
  const [sort, setSort] = useState("");
  const [activating, setActivating] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [batchActivation, setBatchActivation] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [removeTargets, setRemoveTargets] = useState<Zone[] | null>(null);
  const [movedDialogOpen, setMovedDialogOpen] = useState(() =>
    Boolean(readStoredMovedRemovalId()),
  );
  const [exiting, setExiting] = useState<Set<string>>(() => new Set());
  const activationAbortRef = useRef<AbortController | null>(null);
  const removalTimersRef = useRef<Map<string, number>>(new Map());
  const selectedRef = useRef(selected);
  selectedRef.current = selected;

  function commitSelection(
    updater: (current: Set<string>) => Set<string>,
  ): void {
    const next = updater(selectedRef.current);
    if (next === selectedRef.current) return;
    selectedRef.current = next;
    setSelected(next);
    writeStoredSelection(account, next);
  }

  const accounts = accountsQuery.data ?? [];
  const zones = zonesQuery.data ?? [];
  const rawSort = sort.trim();
  const rawSortKey = rawSort.startsWith("-") ? rawSort.slice(1) : rawSort;
  const sortKey = isSortKey(rawSortKey) ? rawSortKey : null;
  const sortDesc = rawSort.startsWith("-");
  const filtered = useMemo(() => {
    const keyword = filter.trim().toLowerCase();
    const rows = zones.filter((zone) => {
      if (status !== "all" && zone.status !== status) return false;
      return !keyword || zone.name.toLowerCase().includes(keyword);
    });
    if (!sortKey) return rows;
    const direction = sortDesc ? -1 : 1;
    return [...rows].sort(
      (a, b) => direction * compareZones(a, b, sortKey),
    );
  }, [zones, filter, status, sortKey, sortDesc]);
  const selectedZones = useMemo(
    () => zones.filter((zone) => selected.has(zone.name)),
    [zones, selected],
  );
  const activationTargets = useMemo(
    () =>
      selectedZones.filter(
        (zone) => zone.status === "pending" || zone.status === "moved",
      ),
    [selectedZones],
  );
  const allSelected =
    filtered.length > 0 && filtered.every((zone) => selected.has(zone.name));
  const partiallySelected =
    !allSelected && filtered.some((zone) => selected.has(zone.name));
  const batchBusy = batchActivation !== null;
  const pending = zones.filter((zone) => zone.status === "pending").length;

  useEffect(() => {
    commitSelection((current) => (current.size ? new Set() : current));
  }, [filter, status]);

  useEffect(() => {
    if (!zonesQuery.data) return;
    commitSelection((current) => {
      if (!current.size) return current;
      const valid = new Set(zones.map((zone) => zone.name));
      const next = new Set([...current].filter((name) => valid.has(name)));
      return next.size === current.size ? current : next;
    });
  }, [zones, zonesQuery.data, selected]);

  useEffect(() => {
    activationAbortRef.current?.abort();
    activationAbortRef.current = null;
    setBatchActivation(null);
    for (const timer of removalTimersRef.current.values()) {
      window.clearTimeout(timer);
    }
    removalTimersRef.current.clear();
    setExiting((current) => (current.size ? new Set() : current));
    const restored = account ? readStoredSelection(account) : new Set<string>();
    selectedRef.current = restored;
    setSelected(restored);
  }, [account]);

  useEffect(
    () => () => {
      activationAbortRef.current?.abort();
      for (const timer of removalTimersRef.current.values()) {
        window.clearTimeout(timer);
      }
      removalTimersRef.current.clear();
    },
    [],
  );
  const zonesInitialLoading = Boolean(account) && zonesQuery.isPending;
  const refreshing = Boolean(account) && zonesQuery.isFetching;
  const refreshingWithData = refreshing && zones.length > 0;
  const zonesErrorText = zonesQuery.error ? messageOf(zonesQuery.error) : "";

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

  function changeSort(key: SortKey) {
    const next = sortKey !== key ? key : sortDesc ? key : `-${key}`;
    setSort(next);
  }

  function toggleZone(name: string) {
    commitSelection((current) => {
      const next = new Set(current);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  }

  function toggleAll(items: Zone[]) {
    commitSelection((current) => {
      const next = new Set(current);
      const all =
        items.length > 0 && items.every((item) => current.has(item.name));
      if (all) items.forEach((item) => next.delete(item.name));
      else items.forEach((item) => next.add(item.name));
      return next;
    });
  }

  function clearSelection() {
    commitSelection((current) => (current.size ? new Set() : current));
  }

  function openRemoveDialog() {
    if (!selectedZones.length) return;
    setRemoveTargets(selectedZones.slice());
  }

  function closeRemoveDialog(changed: boolean) {
    setRemoveTargets(null);
    if (changed) void zonesQuery.refetch();
  }

  const handleMovedZonesChanged = useCallback(
    (affected: string[]) => {
      for (const name of affected) {
        void queryClient.invalidateQueries({ queryKey: ["zones", name] });
      }
    },
    [queryClient],
  );

  function markZoneRemoved(zoneName: string) {
    commitSelection((current) => {
      if (!current.has(zoneName)) return current;
      const next = new Set(current);
      next.delete(zoneName);
      return next;
    });
    setExiting((current) => {
      if (current.has(zoneName)) return current;
      const next = new Set(current);
      next.add(zoneName);
      return next;
    });
    const existing = removalTimersRef.current.get(zoneName);
    if (existing) window.clearTimeout(existing);
    const targetAccount = account;
    const timer = window.setTimeout(() => {
      removalTimersRef.current.delete(zoneName);
      queryClient.setQueryData<Zone[]>(["zones", targetAccount], (current) =>
        current
          ? current.filter((zone) => zone.name !== zoneName)
          : current,
      );
      setExiting((current) => {
        if (!current.has(zoneName)) return current;
        const next = new Set(current);
        next.delete(zoneName);
        return next;
      });
    }, ZONE_EXIT_MS);
    removalTimersRef.current.set(zoneName, timer);
  }

  async function copySelectedNameservers() {
    if (!selectedZones.length) return;
    const lines: string[] = [];
    let empty = 0;
    for (const zone of selectedZones) {
      const nameservers = zone.nameservers ?? [];
      if (!nameservers.length) {
        empty += 1;
        continue;
      }
      lines.push(`${zone.name}: ${nameservers.join(" ")}`);
    }
    if (!lines.length) {
      onNotify("所选域名还没有 nameserver 信息");
      return;
    }
    const ok = await copyText(lines.join("\n"));
    if (!ok) {
      onNotify("复制失败，请手动选择");
      return;
    }
    onNotify(
      empty
        ? `已复制 ${lines.length} 个域名的 NS（${empty} 个无 NS 已跳过）`
        : `已复制 ${lines.length} 个域名的 NS`,
    );
  }

  function exportSelected() {
    if (!selectedZones.length) return;
    downloadCsv(
      `zones_selected_${account}_${timestamp()}.csv`,
      ["account", "name", "status", "id", "nameservers"],
      selectedZones.map((zone) => [
        account,
        zone.name,
        zone.status,
        zone.id,
        (zone.nameservers ?? []).join(";"),
      ]),
    );
    onNotify(`已导出所选 ${selectedZones.length} 个域名 CSV`);
  }

  async function runBatchActivation() {
    if (batchActivation || activationTargets.length === 0) return;
    const targets = activationTargets.slice();
    const controller = new AbortController();
    activationAbortRef.current = controller;
    setBatchActivation({ done: 0, total: targets.length });
    const failed: Array<{ name: string; message: string }> = [];
    let succeeded = 0;
    try {
      for (let index = 0; index < targets.length; index += 1) {
        const zone = targets[index];
        try {
          await requestZoneActivation(
            { account, zone: zone.name },
            controller.signal,
          );
          succeeded += 1;
        } catch (error) {
          if (controller.signal.aborted) break;
          failed.push({ name: zone.name, message: messageOf(error) });
        }
        if (controller.signal.aborted) break;
        setBatchActivation({ done: index + 1, total: targets.length });
      }
    } finally {
      if (activationAbortRef.current === controller) {
        activationAbortRef.current = null;
      }
      if (!controller.signal.aborted) {
        setBatchActivation(null);
        void queryClient.invalidateQueries({ queryKey: ["zones", account] });
        if (failed.length) {
          const detail = failed
            .slice(0, 2)
            .map((item) => `${item.name}（${item.message}）`)
            .join("、");
          onNotify(
            `已催激活 ${succeeded} 个，失败 ${failed.length} 个：${detail}${failed.length > 2 ? " 等" : ""}`,
          );
        } else if (succeeded > 0) {
          onNotify(`已催激活 ${succeeded} 个域名`);
        }
      }
    }
  }

  function nameservers(zone: Zone) {
    if (!zone.nameservers?.length) {
      return <span className="zone-muted">—</span>;
    }
    const joined = zone.nameservers.join(", ");
    return (
      <span className="zone-ns-list" title={joined}>
        {zone.nameservers.map((ns) => (
          <code key={ns} title={ns}>
            {ns}
          </code>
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
            disabled={activating === zone.name || batchBusy}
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
            onClick={() => setMovedDialogOpen(true)}
            data-moved-removal-trigger
            title="扫描全部账号中待迁移的域名并确认移除"
          >
            <Trash2 size={15} aria-hidden="true" />
            移除待迁移
          </button>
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
            onClick={onAddZone}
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
        {zonesInitialLoading ? (
          <span className="context-meta">正在读取账号域名…</span>
        ) : (
          <>
            <span className="context-meta">{zones.length} 个域名</span>
            {pending > 0 && (
              <span className="status-badge pending">{pending} 待激活</span>
            )}
          </>
        )}
        <span className="strip-spacer" />
        <span
          className="refresh-note inline-loading"
          role={zonesInitialLoading || refreshingWithData ? "status" : undefined}
        >
          {zonesInitialLoading ? (
            <>
              <Loader2 size={12} className="spin" aria-hidden="true" /> 读取中…
            </>
          ) : refreshingWithData ? (
            <>
              <Loader2 size={12} className="spin" aria-hidden="true" /> 刷新中…
            </>
          ) : account ? (
            `已加载 ${zones.length} 个`
          ) : (
            "未选择账号"
          )}
        </span>
      </div>

      <section
        className="panel wide zones-panel"
        aria-busy={zonesInitialLoading || refreshingWithData || undefined}
      >
        <div className="zones-toolbar">
          <label className="field zones-account">
            <span className="field-label">账号</span>
            <select
              value={account}
              onChange={(event) => onAccount(event.target.value)}
              disabled={accountsQuery.isPending || accounts.length === 0}
              aria-label="账号"
            >
              {accountsQuery.isPending ? (
                <option value="">正在读取账号…</option>
              ) : accountsQuery.isError ? (
                <option value="">账号读取失败</option>
              ) : accounts.length === 0 ? (
                <option value="">无可用账号</option>
              ) : (
                <option value="">选择账号</option>
              )}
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
                placeholder={
                  zonesInitialLoading ? "正在读取域名…" : "过滤域名"
                }
                aria-label="过滤域名"
                autoComplete="off"
                spellCheck={false}
                disabled={!account || zonesInitialLoading}
              />
            </span>
          </label>
          <label className="field zones-status">
            <span className="field-label">状态</span>
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
              aria-label="状态筛选"
              disabled={!account || zonesInitialLoading}
            >
              <option value="all">全部状态</option>
              <option value="active">已激活</option>
              <option value="pending">待激活</option>
              <option value="moved">待迁移</option>
            </select>
          </label>
          <label className="field zones-sort sort-select">
            <span className="field-label">排序</span>
            <select
              value={sortKey ? rawSort : ""}
              onChange={(event) => setSort(event.target.value)}
              aria-label="排序"
              disabled={!account || zonesInitialLoading}
            >
              {SORT_OPTIONS.map((option) => (
                <option key={option.value || "default"} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          {sortKey && (
            <button
              type="button"
              className="button ghost sort-reset"
              onClick={() => setSort("")}
            >
              <RotateCcw size={14} aria-hidden="true" /> 重置排序
            </button>
          )}
          <span className="zones-toolbar-spacer" />
          <span className="zones-count">
            {!account
              ? "未选择账号"
              : zonesInitialLoading
                ? "读取中…"
                : `显示 ${filtered.length}/${zones.length}`}
          </span>
        </div>

        {!account ? (
          <div className="empty-state">
            <p className="empty-title">先选择账号</p>
            <p className="empty-copy">选择账号后即可查看和管理域名。</p>
          </div>
        ) : zonesInitialLoading ? (
          <ZonesLoadingSkeleton />
        ) : zonesQuery.isError && zones.length === 0 ? (
          <div className="empty-state">
            <p className="empty-title">域名读取失败</p>
            <p className="empty-copy">{zonesErrorText}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => void zonesQuery.refetch()}
              disabled={refreshing}
            >
              {refreshing ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={15} aria-hidden="true" />
              )}
              {refreshing ? "重试中…" : "重试"}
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
              onClick={onAddZone}
            >
              <Plus size={15} aria-hidden="true" /> 添加域名
            </button>
          </div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <p className="empty-title">没有匹配域名</p>
            <p className="empty-copy">调整搜索关键字或状态筛选。</p>
            {zonesQuery.isError && (
              <button
                type="button"
                className="button ghost"
                onClick={() => void zonesQuery.refetch()}
                disabled={refreshing}
              >
                {refreshing ? "重试中…" : "重试刷新"}
              </button>
            )}
          </div>
        ) : (
          <>
            {zonesQuery.isError && (
              <div className="error-inline zones-error-inline" role="alert">
                <span>刷新失败，显示上次结果：{zonesErrorText}</span>
                <button
                  type="button"
                  className="link-button"
                  onClick={() => void zonesQuery.refetch()}
                  disabled={refreshing}
                >
                  {refreshing ? "重试中…" : "重试"}
                </button>
              </div>
            )}
            <div
              className="table-wrap zones-table-wrap"
              role="region"
              aria-label="域名列表"
              tabIndex={0}
            >
              <table
                className="records-table zones-table"
                ref={colw.tableRef}
                style={{ minWidth: colw.total }}
              >
                <caption className="sr-only">
                  域名列表。拖动表头右缘的分隔条，或聚焦后使用方向键调整列宽。
                </caption>
                <colgroup>
                  <col style={{ width: CHECK_W }} />
                  {COLUMN_SPECS.map((spec) => (
                    <col
                      key={spec.id}
                      ref={colw.colRef(spec.id)}
                      style={{ width: colw.widths[spec.id] }}
                    />
                  ))}
                  <col />
                  <col style={{ width: ACTION_W }} />
                </colgroup>
                <ZonesTableHead
                  allSelected={allSelected}
                  partiallySelected={partiallySelected}
                  disabled={batchBusy}
                  onToggleAll={() => toggleAll(filtered)}
                  sort={sort}
                  onSort={changeSort}
                  colw={colw}
                />
                <tbody>
                  {filtered.map((zone) => (
                    <tr
                      key={zone.id || zone.name}
                      className={[
                        selected.has(zone.name) ? "selected" : "",
                        exiting.has(zone.name) ? "zone-row-exit" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      data-zone-row={zone.name}
                    >
                      <td className="check-cell">
                        <label className="checkbox-hit">
                          <input
                            type="checkbox"
                            checked={selected.has(zone.name)}
                            disabled={batchBusy}
                            onChange={() => toggleZone(zone.name)}
                            aria-label={`选择 ${zone.name}`}
                          />
                        </label>
                      </td>
                      <td>
                        <span className="zone-domain-name" title={zone.name}>
                          {zone.name}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`status-badge ${zone.status}`}
                          title={zone.status}
                        >
                          {zoneListStatusLabel(zone.status)}
                        </span>
                      </td>
                      <td>
                        <code
                          className="zone-id"
                          title={zone.id || undefined}
                        >
                          {zone.id || "—"}
                        </code>
                      </td>
                      <td className="zone-ns-cell">{nameservers(zone)}</td>
                      <td className="filler-cell" aria-hidden="true" />
                      <td className="sticky-action">{actions(zone)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="zone-cards">
              {filtered.map((zone) => (
                <article
                  className={[
                    "zone-card",
                    selected.has(zone.name) ? "selected" : "",
                    exiting.has(zone.name) ? "zone-card-exit" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  key={zone.id || zone.name}
                  data-zone-card={zone.name}
                >
                  <div className="zone-card-head">
                    <label className="checkbox-hit">
                      <input
                        type="checkbox"
                        checked={selected.has(zone.name)}
                        disabled={batchBusy}
                        onChange={() => toggleZone(zone.name)}
                        aria-label={`选择 ${zone.name}`}
                      />
                    </label>
                    <span className="zone-domain-name" title={zone.name}>
                      {zone.name}
                    </span>
                    <span
                      className={`status-badge ${zone.status}`}
                      title={zone.status}
                    >
                      {zoneListStatusLabel(zone.status)}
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

      {selectedZones.length > 0 && (
        <div
          className="bulk-bar zones-bulk-bar"
          role="toolbar"
          aria-label="域名批量操作"
          aria-busy={batchBusy || undefined}
        >
          <span className="bulk-count">已选 {selectedZones.length} 个域名</span>
          <span className="bulk-divider" />
          <button
            type="button"
            className="button ghost"
            onClick={() => void copySelectedNameservers()}
            disabled={batchBusy}
          >
            <Copy size={15} aria-hidden="true" />
            复制 NS
          </button>
          <button
            type="button"
            className="button ghost"
            onClick={exportSelected}
            disabled={batchBusy}
          >
            <Download size={15} aria-hidden="true" />
            导出所选
          </button>
          <button
            type="button"
            className="button ghost"
            onClick={() => void runBatchActivation()}
            disabled={batchBusy || activationTargets.length === 0}
            aria-busy={batchBusy || undefined}
          >
            {batchBusy ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <ShieldCheck size={15} aria-hidden="true" />
            )}
            {batchBusy
              ? `催激活中 ${batchActivation?.done ?? 0}/${batchActivation?.total ?? 0}…`
              : activationTargets.length > 0
                ? `批量催激活（${activationTargets.length}）`
                : "批量催激活"}
          </button>
          {!batchBusy && activationTargets.length === 0 && (
            <span className="bulk-hint">所选域名无需催激活</span>
          )}
          <button
            type="button"
            className="button ghost danger-text"
            onClick={openRemoveDialog}
            disabled={batchBusy}
          >
            <Trash2 size={15} aria-hidden="true" />
            移除域名
          </button>
          <button
            type="button"
            className="button ghost"
            onClick={clearSelection}
            disabled={batchBusy}
          >
            <X size={15} aria-hidden="true" />
            清除
          </button>
        </div>
      )}

      {removeTargets && (
        <RemoveZonesDialog
          account={account}
          zones={removeTargets}
          onClose={closeRemoveDialog}
          onRemoved={markZoneRemoved}
          onNotify={onNotify}
        />
      )}

      {movedDialogOpen && (
        <MovedRemovalDialog
          account={account}
          accounts={accounts.map((item) => item.name)}
          onClose={() => setMovedDialogOpen(false)}
          onZonesChanged={handleMovedZonesChanged}
          onNotify={onNotify}
        />
      )}
    </div>
  );
}
