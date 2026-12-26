import {
  ArrowUpRight,
  Copy,
  Download,
  FileText,
  Globe2,
  ListChecks,
  ListFilter,
  Loader2,
  Mail,
  Plus,
  Radar,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  type CSSProperties,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  ZONE_DIRECTORY_KEY,
  downloadOfflineDirectoryCsv,
  downloadOfflineSelectedCsv,
  isDirectorySyncActive,
  requestZoneActivation,
  useAccounts,
  useStartDirectorySync,
  useStartZoneExportTask,
  useStartZoneRefreshTask,
  useZoneDirectory,
  useZoneDirectorySettings,
  useZoneDirectorySync,
} from "../api/hooks";
import type {
  ApiZoneDirectoryItem,
  ApiZoneDirectorySnapshot,
  Attachments,
  DirectoryZone,
  RecordActionMode,
  RuntimeSettings,
  Zone,
} from "../types";
import AddToProbesDialog from "../components/AddToProbesDialog";
import FindDialog from "../components/FindDialog";
import ListRemovalDialog from "../components/ListRemovalDialog";
import MovedRemovalDialog from "../components/MovedRemovalDialog";
import RemoveZonesDialog from "../components/RemoveZonesDialog";
import type { RemoveZoneTarget } from "../components/RemoveZonesDialog";
import SplitButton from "../components/SplitButton";
import ZoneBulkActionDialog from "../components/ZoneBulkActionDialog";
import ZoneDirectorySyncPanel from "../components/ZoneDirectorySyncPanel";
import ZoneExportDialog from "../components/ZoneExportDialog";
import BulkToolsMenu from "../components/zone-detail/BulkToolsMenu";
import ZoneListMatchDialog from "../components/ZoneListMatchDialog";
import ZoneRefreshDialog from "../components/ZoneRefreshDialog";
import { DataTableHead, type DataTableColumn } from "../components/table/DataTableHead";
import { ResizableColgroup } from "../components/table/TableParts";
import { TableDisplayControl } from "../components/table/TableDisplayControl";
import { TableFooter } from "../components/table/TableFooter";
import { TablePagination } from "../components/table/TablePagination";
import { TABLE_PAGE_SIZES } from "../components/table/pagination";
import { FilterConditionChips } from "../components/table/FilterConditionChips";
import { FilterConditionsPanel } from "../components/table/FilterConditionsPanel";
import { FilterConditionsTrigger } from "../components/table/FilterConditionsTrigger";
import {
  normalizeFilterConditionState,
  serializeFilterCondition,
} from "../components/table/filter-condition-model";
import { useFilterConditions } from "../components/table/useFilterConditions";
import {
  headerSafeMinWidth,
  tableMinWidth,
} from "../components/table/table-geometry";
import { useTablePreferences } from "../components/table/table-preferences";
import { useColumnWidthPreview } from "../components/table/useColumnWidthPreview";
import { useColumnOrderDrag } from "../components/table/useColumnOrderDrag";
import { useStickyFooterHeight } from "../components/table/useStickyFooterHeight";
import { copyText } from "../shared/clipboard";
import { readStoredFindBatchId } from "../shared/findScan";
import { readStoredListRemovalId } from "../shared/listRemoval";
import { readStoredMovedRemovalId } from "../shared/movedRemoval";
import { zoneListStatusLabel } from "../shared/zoneStatus";
import {
  EMPTY_ZONE_CONDITION_STATE,
  type ZoneConditionState,
  buildZoneConditionSpec,
  matchesZoneConditions,
} from "../shared/zoneFilterSpec";
import {
  readStoredZoneExportId,
  storeStoredZoneExportId,
} from "../shared/zoneExport";
import {
  readStoredZoneRefreshId,
  storeStoredZoneRefreshId,
} from "../shared/zoneRefresh";
import {
  ALL_ACCOUNTS,
  directorySelectionKey,
  formatCacheTime,
  isAllAccounts,
  zoneSelectionKey,
} from "../shared/zoneDirectory";
import {
  zoneDetailPath,
  type ZoneDetailRouteState,
  type ZonesViewState,
} from "../shared/zoneDetail";

const ZONE_EXIT_MS = 220;
const ZONES_SELECTION_STORAGE_KEY = "cf-zones-selected";
const DIRECTORY_SELECTION_STORAGE_KEY = "cf-zones-directory-selected";
const CHECK_W = 44;
const ACTION_W = 248;
const FILLER_MIN = 40;
const ZONES_COLS_STORAGE_KEY = "cf-zones-cols";
const ZONES_DIRECTORY_COLS_STORAGE_KEY = "cf-zones-directory-cols";
const ACTIVATION_CONCURRENCY = 4;
const MAX_ONLINE_EXPORT_SELECTED = 1000;

function readZonesViewState(value: unknown): Partial<ZonesViewState> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Partial<ZonesViewState>;
}

function isConditionState(value: unknown): value is ZoneConditionState {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const candidate = value as { conditions?: unknown; match?: unknown };
  return (
    Array.isArray(candidate.conditions) &&
    (candidate.match === "all" || candidate.match === "any")
  );
}

type SortKey = "name" | "account" | "status" | "id" | "nameservers";
type ZoneColumnId = SortKey;

function zoneColumn(
  key: ZoneColumnId,
  label: string,
  width: number,
  minBase: number,
  max: number,
  required = false,
): DataTableColumn<ZoneColumnId> {
  return {
    key,
    label,
    width,
    min: Math.max(minBase, headerSafeMinWidth(label, true)),
    max,
    required,
    sortable: true,
  };
}

const BASE_ZONE_COLUMNS: Array<DataTableColumn<ZoneColumnId>> = [
  zoneColumn("name", "域名", 210, 140, 420, true),
  zoneColumn("status", "状态", 96, 84, 160),
  zoneColumn("id", "Zone ID", 200, 150, 400),
  zoneColumn("nameservers", "Nameservers", 220, 160, 480),
];

const ALL_ZONE_COLUMNS: Array<DataTableColumn<ZoneColumnId>> = [
  zoneColumn("name", "域名", 210, 140, 420, true),
  zoneColumn("account", "账号", 120, 84, 260),
  zoneColumn("status", "状态", 96, 84, 160),
  zoneColumn("id", "Zone ID", 200, 150, 400),
  zoneColumn("nameservers", "Nameservers", 220, 160, 480),
];

const STATUS_SORT_RANK: Record<string, number> = {
  active: 0,
  pending: 1,
  moved: 2,
};

function compareZones(a: DirectoryZone, b: DirectoryZone, key: SortKey): number {
  if (key === "account") {
    const accountResult = a.account
      .toLowerCase()
      .localeCompare(b.account.toLowerCase());
    if (accountResult !== 0) return accountResult;
    const nameResult = a.name
      .toLowerCase()
      .localeCompare(b.name.toLowerCase());
    return nameResult !== 0
      ? nameResult
      : (a.id || "").localeCompare(b.id || "");
  }
  if (key === "status") {
    const rankA = STATUS_SORT_RANK[a.status] ?? 9;
    const rankB = STATUS_SORT_RANK[b.status] ?? 9;
    if (rankA !== rankB) return rankA - rankB;
  }
  const value = (zone: DirectoryZone): string => {
    if (key === "name") return zone.name.toLowerCase();
    if (key === "status") return zone.status;
    if (key === "id") return (zone.id || "").toLowerCase();
    return (zone.nameservers ?? []).join(" ").toLowerCase();
  };
  const result = value(a).localeCompare(value(b));
  if (result !== 0) return result;
  const accountResult = a.account
    .toLowerCase()
    .localeCompare(b.account.toLowerCase());
  if (accountResult !== 0) return accountResult;
  return a.name.toLowerCase().localeCompare(b.name.toLowerCase());
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function selectionKeyFor(zone: DirectoryZone, allScope: boolean): string {
  return zoneSelectionKey(zone, allScope);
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

function readDirectorySelection(): Set<string> {
  try {
    const raw = sessionStorage.getItem(DIRECTORY_SELECTION_STORAGE_KEY);
    if (!raw) return new Set();
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set();
    return new Set(
      parsed.filter(
        (item): item is string => typeof item === "string" && item.length > 0,
      ),
    );
  } catch {
    return new Set();
  }
}

function writeDirectorySelection(keys: Set<string>): void {
  try {
    if (keys.size) {
      sessionStorage.setItem(
        DIRECTORY_SELECTION_STORAGE_KEY,
        JSON.stringify([...keys]),
      );
    } else {
      sessionStorage.removeItem(DIRECTORY_SELECTION_STORAGE_KEY);
    }
  } catch {
    // 会话存储不可用时仅保留内存选择。
  }
}

function ZonesLoadingSkeleton({ showAccount }: { showAccount: boolean }) {
  const columns = showAccount ? ALL_ZONE_COLUMNS : BASE_ZONE_COLUMNS;
  return (
    <div className="zones-loading" aria-busy="true">
      <div className="table-wrap zones-table-wrap" aria-hidden="true">
        <table className="records-table zones-table zones-skeleton-table">
          <DataTableHead
            columns={columns}
            interactive={false}
            selection={{
              allSelected: false,
              disabled: true,
              label: "全选当前筛选结果",
            }}
          />
          <tbody>
            {Array.from({ length: 5 }).map((_, index) => (
              <tr className="zone-skeleton-row" key={index}>
                <td className="check-cell">
                  <span className="skeleton-line skeleton-dot" />
                </td>
                {columns.map((column) => (
                  <td key={column.key}>
                    <span
                      className={`skeleton-line ${
                        column.key === "status"
                          ? "skeleton-pill"
                          : column.key === "account"
                            ? "skeleton-w-45"
                            : "skeleton-w-60"
                      }`}
                    />
                  </td>
                ))}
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
  runtime,
  attachments,
  onClearAttachment,
  onAddZone,
  onPreview,
  onExecutePreview,
  onNotify,
}: {
  account: string;
  runtime: RuntimeSettings;
  attachments: Attachments;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onAddZone: () => void;
  onPreview: (payload: Record<string, unknown>) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onNotify: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const restoredView = readZonesViewState(
    (location.state as ZoneDetailRouteState | null)?.zonesView,
  );
  const initialScope = restoredView?.scope || account || ALL_ACCOUNTS;
  const accountsQuery = useAccounts();
  const settingsQuery = useZoneDirectorySettings();
  const directoryQuery = useZoneDirectory();
  const syncQuery = useZoneDirectorySync();
  const startSync = useStartDirectorySync();
  const startRefreshTask = useStartZoneRefreshTask();
  const startExportTask = useStartZoneExportTask();
  const [scope, setScope] = useState(initialScope);
  const [filter, setFilter] = useState(() =>
    typeof restoredView?.filter === "string" ? restoredView.filter : "",
  );
  const [status, setStatus] = useState(() =>
    typeof restoredView?.status === "string" ? restoredView.status : "all",
  );
  const [conditions, setConditions] = useState<ZoneConditionState>(() =>
    isConditionState(restoredView?.conditions)
      ? restoredView.conditions
      : EMPTY_ZONE_CONDITION_STATE,
  );
  const [sort, setSort] = useState(() =>
    typeof restoredView?.sort === "string" ? restoredView.sort : "",
  );
  const [page, setPage] = useState(() =>
    typeof restoredView?.page === "number" && restoredView.page >= 1
      ? restoredView.page
      : 1,
  );
  const [perPage, setPerPage] = useState<number>(() =>
    typeof restoredView?.perPage === "number" ? restoredView.perPage : 50,
  );
  const [setFooterRef, stickyFooterHeight] = useStickyFooterHeight();
  const pageStyle = {
    "--sticky-footer-height": `${stickyFooterHeight}px`,
  } as CSSProperties;
  const [activating, setActivating] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(() =>
    isAllAccounts(initialScope)
      ? readDirectorySelection()
      : readStoredSelection(initialScope),
  );
  const [batchActivation, setBatchActivation] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [batchFailed, setBatchFailed] = useState<DirectoryZone[]>([]);
  const [removeTargets, setRemoveTargets] = useState<RemoveZoneTarget[] | null>(
    null,
  );
  const [findDialogOpen, setFindDialogOpen] = useState(() =>
    Boolean(readStoredFindBatchId()),
  );
  const [movedDialogOpen, setMovedDialogOpen] = useState(() =>
    Boolean(readStoredMovedRemovalId()),
  );
  const [listDialogOpen, setListDialogOpen] = useState(() =>
    Boolean(readStoredListRemovalId()),
  );
  const [probeDialogHosts, setProbeDialogHosts] = useState<string[] | null>(
    null,
  );
  const [listMatchOpen, setListMatchOpen] = useState(false);
  const [zoneBulkAction, setZoneBulkAction] = useState<{
    mode: RecordActionMode;
    session: number;
  } | null>(null);
  const zoneBulkSessionRef = useRef(0);
  const zoneBulkTriggerRef = useRef<HTMLButtonElement>(null);
  const zoneBulkPendingFocusRef = useRef(false);
  const [selectedOnly, setSelectedOnly] = useState(
    () => restoredView?.selectedOnly === true,
  );
  const [refreshTaskId, setRefreshTaskId] = useState<string | null>(() =>
    readStoredZoneRefreshId(),
  );
  const [refreshStarting, setRefreshStarting] = useState(false);
  const refreshStartRef = useRef(false);
  const [exportTaskId, setExportTaskId] = useState<string | null>(() =>
    readStoredZoneExportId(),
  );
  const [exportCreating, setExportCreating] = useState(false);
  const exportStartRef = useRef(false);
  const [offlineExportBusy, setOfflineExportBusy] = useState(false);
  const [exiting, setExiting] = useState<Set<string>>(() => new Set());
  const activationAbortRef = useRef<AbortController | null>(null);
  const removalTimersRef = useRef<Map<string, number>>(new Map());
  const selectedRef = useRef(selected);
  const scopeRef = useRef(scope);
  selectedRef.current = selected;
  scopeRef.current = scope;
  const autoSyncKeyRef = useRef("");
  const scopeMountedRef = useRef(false);
  const topbarAccountRef = useRef(account);
  const pageResetReadyRef = useRef(false);
  const lastViewStateRef = useRef("");

  const viewSnapshot = useMemo<ZonesViewState>(
    () => ({
      scope,
      filter,
      status,
      conditions,
      sort,
      page,
      perPage,
      selectedOnly,
    }),
    [scope, filter, status, conditions, sort, page, perPage, selectedOnly],
  );

  const accounts = accountsQuery.data ?? [];
  const directory = directoryQuery.data;
  const sync = syncQuery.data;
  const autoSyncEnabled = settingsQuery.data?.auto_sync_enabled === true;
  const settingsPending = settingsQuery.isPending;
  const manualMode = !autoSyncEnabled && !settingsPending;
  const allScope = isAllAccounts(scope);
  const columnSpecs = allScope ? ALL_ZONE_COLUMNS : BASE_ZONE_COLUMNS;
  const optionalColumns = columnSpecs
    .filter((column) => !column.required)
    .map((column) => column.key);
  const prefs = useTablePreferences({
    storageKey: allScope ? ZONES_DIRECTORY_COLS_STORAGE_KEY : ZONES_COLS_STORAGE_KEY,
    columns: columnSpecs,
    optionalColumns,
  });
  const columns = prefs.visibleColumns;
  const visibleColumnKeys = new Set(columns.map((column) => column.key));
  const drag = useColumnOrderDrag<ZoneColumnId>({
    getLabel: (key) =>
      columnSpecs.find((column) => column.key === key)?.label ?? key,
    onMove: (key, targetKey, edge) =>
      prefs.moveColumnTo(key, targetKey, edge),
  });
  const fixedWidth = CHECK_W + FILLER_MIN + ACTION_W;
  const { tableRef, preview: previewWidth } = useColumnWidthPreview({
    columns,
    widths: prefs.prefs.widths,
    fixedWidth,
  });
  const tableWidth = tableMinWidth(columns, prefs.prefs.widths, fixedWidth);
  const conditionSpec = useMemo(
    () =>
      buildZoneConditionSpec([
        ...accounts.map((item) => item.name),
        ...(directory?.accounts ?? []).map((item) => item.account),
        ...(directory?.items ?? []).map((item) => item.account),
        ...(account ? [account] : []),
        ...(scope && !allScope ? [scope] : []),
      ]),
    [accounts, directory, account, scope, allScope],
  );
  const normalizedConditions = useMemo(
    () => normalizeFilterConditionState(conditions, conditionSpec),
    [conditions, conditionSpec],
  );
  const conditionCount = normalizedConditions.conditions.length;
  const conditionFilter = useFilterConditions({
    spec: conditionSpec,
    applied: conditions,
    onChange: (next) => {
      setConditions(next);
      resetSelectionForFilterChange();
    },
  });
  const conditionOverlapNotice =
    status !== "all" &&
    normalizedConditions.conditions.some(
      (condition) => condition.field === "status",
    )
      ? "快捷筛选中已有状态条件，结果需同时满足快捷筛选与条件筛选。"
      : undefined;

  function commitSelection(updater: (current: Set<string>) => Set<string>) {
    const next = updater(selectedRef.current);
    if (next === selectedRef.current) return;
    selectedRef.current = next;
    setSelected(next);
    const currentScope = scopeRef.current;
    if (isAllAccounts(currentScope)) writeDirectorySelection(next);
    else writeStoredSelection(currentScope, next);
  }

  useEffect(() => {
    if (topbarAccountRef.current === account) return;
    topbarAccountRef.current = account;
    setScope(account || ALL_ACCOUNTS);
  }, [account]);

  // 把列表视图写入当前 history entry，进入详情后在浏览器后退/刷新/面包屑返回时恢复。
  useEffect(() => {
    const serialized = JSON.stringify(viewSnapshot);
    const currentState =
      location.state && typeof location.state === "object"
        ? (location.state as Record<string, unknown>)
        : {};
    const currentSerialized = currentState.zonesView
      ? JSON.stringify(currentState.zonesView)
      : "";
    if (currentSerialized === serialized) {
      lastViewStateRef.current = serialized;
      return;
    }
    if (lastViewStateRef.current === serialized) return;
    lastViewStateRef.current = serialized;
    navigate(`${location.pathname}${location.search}${location.hash}`, {
      replace: true,
      state: { ...currentState, zonesView: viewSnapshot },
    });
  }, [
    viewSnapshot,
    location.pathname,
    location.search,
    location.hash,
    location.state,
    navigate,
  ]);

  useEffect(() => {
    if (!scopeMountedRef.current) {
      scopeMountedRef.current = true;
      return;
    }
    activationAbortRef.current?.abort();
    activationAbortRef.current = null;
    setBatchActivation(null);
    setBatchFailed([]);
    for (const timer of removalTimersRef.current.values()) {
      window.clearTimeout(timer);
    }
    removalTimersRef.current.clear();
    setExiting((current) => (current.size ? new Set() : current));
    const restored = isAllAccounts(scope)
      ? readDirectorySelection()
      : readStoredSelection(scope);
    selectedRef.current = restored;
    setSelected(restored);
    setSelectedOnly(false);
    setListMatchOpen(false);
    setPage(1);
    autoSyncKeyRef.current = "";
  }, [scope]);

  const zoneItems = useMemo<DirectoryZone[]>(() => {
    if (!directory) return [];
    return directory.items
      .filter((item) => allScope || item.account === scope)
      .map((item) => ({
        account: item.account,
        id: item.id,
        name: item.name,
        status: item.status,
        nameservers: item.name_servers ?? [],
      }));
  }, [directory, allScope, scope]);

  const scopeAccountRows = useMemo(
    () =>
      (directory?.accounts ?? []).filter(
        (row) => allScope || row.account === scope,
      ),
    [directory, allScope, scope],
  );
  const needsSyncAccounts = scopeAccountRows
    .filter((row) => row.needs_sync)
    .map((row) => row.account);
  const scopeSyncing = Boolean(
    sync && isDirectorySyncActive(sync.status) && (allScope || sync.accounts.some((row) => row.account === scope)),
  );
  const syncFailed =
    Boolean(sync) &&
    !scopeSyncing &&
    (sync?.status === "failed" ||
      sync?.status === "partial" ||
      sync?.status === "cancelled");
  const directoryInitialLoading =
    (accountsQuery.isPending && accounts.length === 0) ||
    (directoryQuery.isPending && !directory);
  const refreshing =
    directoryQuery.isFetching || scopeSyncing || startSync.isPending;
  const refreshingWithData = refreshing && zoneItems.length > 0;
  const zonesErrorText = directoryQuery.error
    ? messageOf(directoryQuery.error)
    : "";
  const pending = zoneItems.filter((zone) => zone.status === "pending").length;
  const moved = zoneItems.filter((zone) => zone.status === "moved").length;
  const cachedCount = scopeAccountRows.filter((row) =>
    Boolean(row.synced_at),
  ).length;
  const missingCount = scopeAccountRows.filter(
    (row) => !row.synced_at,
  ).length;
  const staleCount = scopeAccountRows.filter(
    (row) => Boolean(row.synced_at) && row.stale,
  ).length;
  const lastSyncAt = scopeAccountRows
    .map((row) => row.synced_at)
    .filter(Boolean)
    .sort()
    .at(-1);
  const scopeLabel = allScope
    ? `全部账号（${accounts.length} 个）`
    : scope;
  const hasScopeReady = allScope ? accounts.length > 0 : Boolean(scope);

  useEffect(() => {
    if (!autoSyncEnabled) {
      autoSyncKeyRef.current = "";
      return;
    }
    if (!directory || !syncQuery.isSuccess || startSync.isPending) return;
    if (!accountsQuery.isSuccess) return;
    if (needsSyncAccounts.length === 0) return;
    const statusKey = sync?.sync_id ?? "";
    const key = `${allScope ? "all" : scope}|${directory.revision}|${statusKey}`;
    if (scopeSyncing || (sync && isDirectorySyncActive(sync.status))) {
      autoSyncKeyRef.current = key;
      return;
    }
    if (syncFailed) {
      autoSyncKeyRef.current = key;
      return;
    }
    if (autoSyncKeyRef.current === key) return;
    autoSyncKeyRef.current = key;
    void startSync
      .mutateAsync({
        accounts: allScope ? [] : [scope],
        stale_only: true,
      })
      .catch(() => undefined);
  }, [
    autoSyncEnabled,
    directory,
    syncQuery.isSuccess,
    accountsQuery.isSuccess,
    sync,
    scope,
    allScope,
    scopeSyncing,
    syncFailed,
    needsSyncAccounts.length,
    startSync,
  ]);

  useEffect(() => {
    if (!directory) return;
    commitSelection((current) => {
      if (!current.size) return current;
      const valid = new Set(
        zoneItems.map((zone) => selectionKeyFor(zone, allScope)),
      );
      const next = new Set([...current].filter((key) => valid.has(key)));
      return next.size === current.size ? current : next;
    });
  }, [zoneItems, directory, allScope, selected]);

  useEffect(() => {
    if (selectedOnly && selected.size === 0) setSelectedOnly(false);
  }, [selectedOnly, selected]);

  useEffect(() => {
    if (!pageResetReadyRef.current) {
      pageResetReadyRef.current = true;
      return;
    }
    setPage(1);
    setBatchFailed([]);
  }, [sort, perPage]);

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

  const rawSort = sort.trim();
  const rawSortKey = rawSort.startsWith("-") ? rawSort.slice(1) : rawSort;
  const sortKey = columns.some((column) => column.key === rawSortKey)
    ? (rawSortKey as SortKey)
    : null;
  const sortDesc = rawSort.startsWith("-");
  const sortOptions = useMemo(
    () => [
      { value: "", label: "默认顺序" },
      ...columns.flatMap((column) => [
        { value: column.key, label: `${column.label}升序` },
        { value: `-${column.key}`, label: `${column.label}降序` },
      ]),
    ],
    [columns],
  );

  const effectiveSelectedOnly = selectedOnly && selected.size > 0;
  const filtered = useMemo(() => {
    const keyword = filter.trim().toLowerCase();
    const rows = zoneItems.filter((zone) => {
      if (
        effectiveSelectedOnly &&
        !selected.has(selectionKeyFor(zone, allScope))
      ) {
        return false;
      }
      if (status !== "all" && zone.status !== status) return false;
      if (!matchesZoneConditions(zone, conditions, conditionSpec)) return false;
      return !keyword || zone.name.toLowerCase().includes(keyword);
    });
    if (!sortKey) return rows;
    const direction = sortDesc ? -1 : 1;
    return [...rows].sort(
      (a, b) => direction * compareZones(a, b, sortKey),
    );
  }, [
    zoneItems,
    filter,
    status,
    conditions,
    conditionSpec,
    sortKey,
    sortDesc,
    effectiveSelectedOnly,
    selected,
    allScope,
  ]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / perPage));
  const currentPage = Math.min(Math.max(1, page), pageCount);
  const pagedZones = filtered.slice(
    (currentPage - 1) * perPage,
    currentPage * perPage,
  );
  const pageStart =
    filtered.length === 0 ? 0 : (currentPage - 1) * perPage + 1;
  const pageEnd = Math.min(filtered.length, currentPage * perPage);

  useEffect(() => {
    if (!directory) return;
    if (page > pageCount) setPage(pageCount);
  }, [directory, page, pageCount]);

  const selectedZones = useMemo(
    () =>
      zoneItems.filter((zone) =>
        selected.has(selectionKeyFor(zone, allScope)),
      ),
    [zoneItems, selected, allScope],
  );
  const activationTargets = useMemo(
    () =>
      selectedZones.filter(
        (zone) => zone.status === "pending" || zone.status === "moved",
      ),
    [selectedZones],
  );
  const batchBusy = batchActivation !== null;
  const refreshBusy = refreshStarting || refreshTaskId !== null;
  const exportBusy = exportCreating || exportTaskId !== null;
  const exportActionBusy = exportBusy || offlineExportBusy;
  const allSelected =
    pagedZones.length > 0 &&
    pagedZones.every((zone) => selected.has(selectionKeyFor(zone, allScope)));
  const partiallySelected =
    !allSelected &&
    pagedZones.some((zone) => selected.has(selectionKeyFor(zone, allScope)));
  const selectedAccountCount = new Set(
    selectedZones.map((zone) => zone.account),
  ).size;
  const selectedCountLabel = allScope
    ? `已选 ${selectedZones.length} 个域名（跨 ${selectedAccountCount} 个账号）`
    : `已选 ${selectedZones.length} 个域名`;

  function openZoneBulkDialog(mode: RecordActionMode) {
    zoneBulkSessionRef.current += 1;
    setZoneBulkAction({ mode, session: zoneBulkSessionRef.current });
  }

  function closeZoneBulkDialog(restoreFocus = true) {
    setZoneBulkAction((current) => {
      if (current && restoreFocus) zoneBulkPendingFocusRef.current = true;
      return null;
    });
  }

  function handleZoneBulkExecuted() {
    zoneBulkPendingFocusRef.current = true;
    setZoneBulkAction(null);
  }

  useEffect(() => {
    if (zoneBulkAction || !zoneBulkPendingFocusRef.current) return;
    zoneBulkPendingFocusRef.current = false;
    const frame = window.requestAnimationFrame(() => {
      const trigger = zoneBulkTriggerRef.current;
      if (trigger && trigger.getClientRects().length > 0) trigger.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [zoneBulkAction]);

  const zoneBulkMenuDisabled =
    accountsQuery.isPending || accounts.length === 0;
  const zoneBulkMenuDisabledReason = accountsQuery.isPending
    ? "正在读取账号…"
    : "暂无可用账号，请先配置 Cloudflare 账号";
  const zoneBulkMenuContext = useMemo(() => {
    if (selectedZones.length > 0) {
      const accountCount = new Set(selectedZones.map((zone) => zone.account))
        .size;
      const cross =
        accountCount > 1 ? `（跨 ${accountCount} 个账号）` : "";
      return `已选 ${selectedZones.length} 个域名${cross}，动作默认只处理已选域名`;
    }
    if (!allScope && scope) {
      return `未勾选域名，默认处理当前账号 ${scope} 全部域名`;
    }
    return "未勾选域名，默认处理全部账号所有域名";
  }, [selectedZones, allScope, scope]);

  const zonesInitialLoading =
    directoryInitialLoading ||
    (zoneItems.length === 0 &&
      hasScopeReady &&
      needsSyncAccounts.length > 0 &&
      !syncFailed &&
      !directoryQuery.isError &&
      (autoSyncEnabled || settingsPending || scopeSyncing));
  const zonesError = directoryQuery.isError && zoneItems.length === 0;
  const scopeNeedsSync = needsSyncAccounts.length > 0;
  const hasScopeCache = scopeAccountRows.some((row) => Boolean(row.synced_at));

  function changeSort(key: SortKey) {
    const next = sortKey !== key ? key : sortDesc ? key : `-${key}`;
    setSort(next);
  }

  function toggleZone(zone: DirectoryZone) {
    const key = selectionKeyFor(zone, allScope);
    commitSelection((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function toggleAll(items: DirectoryZone[]) {
    commitSelection((current) => {
      const next = new Set(current);
      const keys = items.map((item) => selectionKeyFor(item, allScope));
      const all = keys.length > 0 && keys.every((key) => current.has(key));
      if (all) keys.forEach((key) => next.delete(key));
      else keys.forEach((key) => next.add(key));
      return next;
    });
  }

  function clearSelection() {
    commitSelection((current) => (current.size ? new Set() : current));
    setSelectedOnly(false);
  }

  function resetSelectionForFilterChange() {
    commitSelection((current) => (current.size ? new Set() : current));
    setSelectedOnly(false);
    setPage(1);
    setBatchFailed([]);
  }

  function handleFilterChange(value: string) {
    setFilter(value);
    resetSelectionForFilterChange();
  }

  function handleStatusChange(value: string) {
    setStatus(value);
    resetSelectionForFilterChange();
  }

  function applyListMatch(
    items: ApiZoneDirectoryItem[],
    {
      replaceExisting,
      unmatchedCount,
      invalidCount,
    }: {
      replaceExisting: boolean;
      unmatchedCount: number;
      invalidCount: number;
    },
  ) {
    const validKeys = new Set(
      zoneItems.map((zone) => selectionKeyFor(zone, allScope)),
    );
    const requestedKeys = new Set(
      items.map((item) => zoneSelectionKey(item, allScope)),
    );
    const keys = new Set(
      [...requestedKeys].filter((key) => validKeys.has(key)),
    );
    if (keys.size === 0) {
      setListMatchOpen(false);
      onNotify("当前目录中没有可勾选的命中域名，请刷新目录后重试");
      return;
    }
    commitSelection((current) => {
      const next = replaceExisting ? new Set<string>() : new Set(current);
      for (const key of keys) next.add(key);
      return next;
    });
    setFilter("");
    setStatus("all");
    setConditions(EMPTY_ZONE_CONDITION_STATE);
    setPage(1);
    setBatchFailed([]);
    setSelectedOnly(true);
    setListMatchOpen(false);
    const missing = requestedKeys.size - keys.size;
    const details = [
      unmatchedCount > 0 ? `未匹配 ${unmatchedCount} 条` : "",
      invalidCount > 0 ? `无效 ${invalidCount} 行` : "",
      missing > 0 ? `${missing} 个已不在当前目录` : "",
    ].filter(Boolean);
    onNotify(
      `已按清单勾选 ${keys.size} 个域名` +
        (details.length ? `（${details.join("，")}）` : ""),
    );
  }

  function openRemoveDialog() {
    if (!selectedZones.length) return;
    setRemoveTargets(
      selectedZones.map((zone) => ({
        account: zone.account,
        name: zone.name,
        status: zone.status,
        zone_id: zone.id,
      })),
    );
  }

  function closeRemoveDialog(changed: boolean) {
    setRemoveTargets(null);
    if (changed) {
      void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
      void queryClient.invalidateQueries({ queryKey: ["zones"] });
    }
  }

  const handleMovedZonesChanged = useCallback(
    (affected: string[]) => {
      autoSyncKeyRef.current = "";
      for (const name of affected) {
        void queryClient.invalidateQueries({ queryKey: ["zones", name] });
      }
      void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
    },
    [queryClient],
  );

  function markZoneRemoved(target: RemoveZoneTarget) {
    const key = allScope
      ? directorySelectionKey(target.account, target.zone_id, target.name)
      : target.name;
    commitSelection((current) => {
      if (!current.has(key)) return current;
      const next = new Set(current);
      next.delete(key);
      return next;
    });
    setExiting((current) => {
      if (current.has(key)) return current;
      const next = new Set(current);
      next.add(key);
      return next;
    });
    const existing = removalTimersRef.current.get(key);
    if (existing) window.clearTimeout(existing);
    const timer = window.setTimeout(() => {
      removalTimersRef.current.delete(key);
      queryClient.setQueryData<Zone[]>(["zones", target.account], (current) =>
        current
          ? current.filter(
              (zone) =>
                !(
                  zone.id === target.zone_id || zone.name === target.name
                ),
            )
          : current,
      );
      queryClient.setQueryData<ApiZoneDirectorySnapshot>(
        ZONE_DIRECTORY_KEY,
        (current) => {
          if (!current) return current;
          const items = current.items.filter(
            (item) =>
              !(
                item.account === target.account &&
                (item.id === target.zone_id || item.name === target.name)
              ),
          );
          if (items.length === current.items.length) return current;
          return {
            ...current,
            total: items.length,
            items,
            accounts: current.accounts.map((row) => {
              if (row.account !== target.account) return row;
              const dec = (value: number) => Math.max(0, value - 1);
              return {
                ...row,
                zone_count: dec(row.zone_count),
                active_count:
                  target.status === "active"
                    ? dec(row.active_count)
                    : row.active_count,
                pending_count:
                  target.status === "pending"
                    ? dec(row.pending_count)
                    : row.pending_count,
                moved_count:
                  target.status === "moved"
                    ? dec(row.moved_count)
                    : row.moved_count,
              };
            }),
          };
        },
      );
      setExiting((current) => {
        if (!current.has(key)) return current;
        const next = new Set(current);
        next.delete(key);
        return next;
      });
    }, ZONE_EXIT_MS);
    removalTimersRef.current.set(key, timer);
  }

  async function copyNameservers(zone: DirectoryZone) {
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

  async function triggerActivation(zone: DirectoryZone) {
    if (activating || batchBusy) return;
    const key = selectionKeyFor(zone, allScope);
    setActivating(key);
    try {
      await requestZoneActivation({
        account: zone.account,
        zone: zone.name,
      });
      onNotify(`已请求催激活：${zone.name}`);
      void queryClient.invalidateQueries({
        queryKey: ["zones", zone.account],
      });
    } catch (error) {
      onNotify("催激活失败：" + messageOf(error));
    } finally {
      setActivating(null);
    }
  }

  async function startOnlineExportAll() {
    if (exportStartRef.current || exportBusy) return;
    exportStartRef.current = true;
    setExportCreating(true);
    try {
      const data = await startExportTask.mutateAsync({ scope: "all" });
      storeStoredZoneExportId(data.task_id);
      setExportTaskId(data.task_id);
    } catch (error) {
      onNotify("创建导出任务失败：" + messageOf(error));
    } finally {
      exportStartRef.current = false;
      setExportCreating(false);
    }
  }

  async function startOnlineExportSelected() {
    if (!selectedZones.length || exportStartRef.current || exportBusy) return;
    if (selectedZones.length > MAX_ONLINE_EXPORT_SELECTED) {
      onNotify(
        `单次最多在线导出 ${MAX_ONLINE_EXPORT_SELECTED} 个域名，请分批选择或使用离线导出所选`,
      );
      return;
    }
    if (selectedZones.some((zone) => !zone.id)) {
      onNotify("所选域名缺少 Zone ID，请刷新目录后重试");
      return;
    }
    exportStartRef.current = true;
    setExportCreating(true);
    try {
      const data = await startExportTask.mutateAsync({
        scope: "selected",
        items: selectedZones.map((zone) => ({
          account: zone.account,
          zone_id: zone.id,
        })),
      });
      storeStoredZoneExportId(data.task_id);
      setExportTaskId(data.task_id);
    } catch (error) {
      onNotify("创建导出任务失败：" + messageOf(error));
    } finally {
      exportStartRef.current = false;
      setExportCreating(false);
    }
  }

  function offlineMetaSuffix(meta: {
    missing?: number;
    stale?: number;
    errors?: number;
  }): string {
    const parts: string[] = [];
    if (meta.errors && meta.errors > 0) {
      parts.push(`含 ${meta.errors} 行缓存缺失错误`);
    }
    if (meta.missing && meta.missing > 0) {
      parts.push(`${meta.missing} 个账号未同步未包含`);
    } else if (meta.stale && meta.stale > 0) {
      parts.push(`${meta.stale} 个账号使用上次缓存`);
    }
    return parts.length ? `（${parts.join("，")}）` : "";
  }

  async function offlineExportAll() {
    if (offlineExportBusy) return;
    setOfflineExportBusy(true);
    try {
      const meta = await downloadOfflineDirectoryCsv();
      onNotify(
        `已离线导出全部缓存 ${meta.rows} 行${offlineMetaSuffix(meta)}；数据为目录缓存时间，详见 CSV synced_at`,
      );
    } catch (error) {
      onNotify("离线导出失败：" + messageOf(error));
    } finally {
      setOfflineExportBusy(false);
    }
  }

  async function offlineExportCurrent() {
    if (offlineExportBusy) return;
    setOfflineExportBusy(true);
    try {
      const meta = await downloadOfflineDirectoryCsv({
        account: allScope ? undefined : scope,
        filter,
        status,
        conditions: normalizedConditions.conditions.map(
          serializeFilterCondition,
        ),
        match: normalizedConditions.match,
      });
      const scopeText = allScope ? "当前筛选" : `账号 ${scope} 的当前筛选`;
      onNotify(
        `已离线导出${scopeText} ${meta.rows} 行${offlineMetaSuffix(meta)}；数据为目录缓存时间，详见 CSV synced_at`,
      );
    } catch (error) {
      onNotify("离线导出失败：" + messageOf(error));
    } finally {
      setOfflineExportBusy(false);
    }
  }

  async function offlineExportSelected() {
    if (!selectedZones.length || offlineExportBusy) return;
    if (selectedZones.some((zone) => !zone.id)) {
      onNotify("所选域名缺少 Zone ID，请刷新目录后重试");
      return;
    }
    setOfflineExportBusy(true);
    try {
      const meta = await downloadOfflineSelectedCsv(
        selectedZones.map((zone) => ({
          account: zone.account,
          zone_id: zone.id,
        })),
      );
      onNotify(
        `已离线导出所选缓存 ${meta.rows} 行${offlineMetaSuffix(meta)}；数据为目录缓存时间，详见 CSV synced_at`,
      );
    } catch (error) {
      onNotify("离线导出失败：" + messageOf(error));
    } finally {
      setOfflineExportBusy(false);
    }
  }

  async function refreshScope() {
    if (!hasScopeReady || refreshing) return;
    try {
      await startSync.mutateAsync({
        accounts: allScope ? [] : [scope],
        stale_only: false,
      });
    } catch (error) {
      onNotify("同步失败：" + messageOf(error));
    }
  }

  async function refreshSelectedZones() {
    if (refreshStartRef.current || batchBusy || refreshBusy) return;
    if (!selectedZones.length) return;
    const items = selectedZones.map((zone) => ({
      account: zone.account,
      zone_id: zone.id,
    }));
    if (items.some((item) => !item.zone_id)) {
      onNotify("所选域名缺少 Zone ID，无法刷新");
      return;
    }
    refreshStartRef.current = true;
    setRefreshStarting(true);
    try {
      const data = await startRefreshTask.mutateAsync({ items });
      storeStoredZoneRefreshId(data.task_id);
      setRefreshTaskId(data.task_id);
    } catch (error) {
      onNotify("刷新所选失败：" + messageOf(error));
    } finally {
      refreshStartRef.current = false;
      setRefreshStarting(false);
    }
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
      const label = allScope ? `${zone.account}/${zone.name}` : zone.name;
      lines.push(`${label}: ${nameservers.join(" ")}`);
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

  async function runBatchActivation(targetsArg?: DirectoryZone[]) {
    const targets = (targetsArg ?? activationTargets).slice();
    if (batchActivation || targets.length === 0) return;
    const controller = new AbortController();
    activationAbortRef.current = controller;
    setBatchActivation({ done: 0, total: targets.length });
    setBatchFailed([]);
    const failed: Array<{ zone: DirectoryZone; message: string }> = [];
    let succeeded = 0;
    let settled = 0;
    let cursor = 0;
    const affected = new Set<string>();
    try {
      async function worker() {
        while (!controller.signal.aborted) {
          const index = cursor;
          cursor += 1;
          if (index >= targets.length) return;
          const zone = targets[index];
          affected.add(zone.account);
          try {
            await requestZoneActivation(
              { account: zone.account, zone: zone.name },
              controller.signal,
            );
            succeeded += 1;
          } catch (error) {
            if (controller.signal.aborted) return;
            failed.push({ zone, message: messageOf(error) });
          }
          if (controller.signal.aborted) return;
          settled += 1;
          setBatchActivation({ done: settled, total: targets.length });
        }
      }
      await Promise.all(
        Array.from(
          { length: Math.min(ACTIVATION_CONCURRENCY, targets.length) },
          () => worker(),
        ),
      );
    } finally {
      if (activationAbortRef.current === controller) {
        activationAbortRef.current = null;
      }
      if (!controller.signal.aborted) {
        setBatchActivation(null);
        setBatchFailed(failed.map((item) => item.zone));
        for (const name of affected) {
          void queryClient.invalidateQueries({ queryKey: ["zones", name] });
        }
        if (failed.length) {
          const detail = failed
            .slice(0, 2)
            .map(
              (item) =>
                `${item.zone.name}（${item.message}）`,
            )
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

  function nameservers(zone: DirectoryZone) {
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

  function actions(zone: DirectoryZone) {
    const key = selectionKeyFor(zone, allScope);
    return (
      <div className="zone-actions">
        <Link
          className="table-action"
          to={zoneDetailPath(zone.account, zone.name)}
          state={{
            zoneMeta: {
              status: zone.status,
              zoneId: zone.id,
              nameservers: zone.nameservers,
            },
            zonesView: viewSnapshot,
          }}
          data-open-zone-detail={zone.name}
          aria-label={`详情：${zone.account} / ${zone.name}`}
        >
          <ArrowUpRight size={13} aria-hidden="true" />
          详情
        </Link>
        <Link
          className="table-action"
          to={zoneDetailPath(zone.account, zone.name)}
          state={{
            zoneMeta: {
              status: zone.status,
              zoneId: zone.id,
              nameservers: zone.nameservers,
            },
            zonesView: viewSnapshot,
            openEmail: true,
          } satisfies ZoneDetailRouteState}
          data-open-zone-email={zone.name}
          aria-label={`邮箱：${zone.account} / ${zone.name}`}
        >
          <Mail size={13} aria-hidden="true" />
          邮箱
        </Link>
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
            disabled={activating === key || batchBusy}
          >
            {activating === key ? (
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

  const contextLoadingText =
    directoryInitialLoading && hasScopeReady
      ? "正在读取账号域名…"
      : "";

  return (
    <div className="zones-page" data-zones-page style={pageStyle}>
      <header className="page-head zones-head">
        <div className="page-head-copy">
          <div className="eyebrow">DOMAINS</div>
          <h1>域名管理</h1>
          <p className="page-sub">
            统一查看全部账号或单个账号的 zone；这里只创建域名，不写 DNS 记录，也不修改注册商 NS。
          </p>
        </div>
        <div className="page-actions">
          <button
            type="button"
            className="button"
            onClick={() => setFindDialogOpen(true)}
            data-find-trigger
            title="按域名清单扫描全部账号并汇总命中"
          >
            <Search size={15} aria-hidden="true" />
            跨账号查找
          </button>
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
            onClick={() => setListDialogOpen(true)}
            data-list-removal-trigger
            title="按域名清单匹配所选账号中的域名并确认移除"
          >
            <FileText size={15} aria-hidden="true" />
            按清单移除
          </button>
          <BulkToolsMenu
            selectedCount={selectedZones.length}
            contextText={zoneBulkMenuContext}
            disabled={zoneBulkMenuDisabled}
            disabledReason={zoneBulkMenuDisabledReason}
            attachments={attachments}
            onSelect={openZoneBulkDialog}
            triggerRef={zoneBulkTriggerRef}
          />
          <SplitButton
            label={exportCreating ? "创建任务中…" : "导出全部"}
            icon={
              exportCreating ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <Download size={15} aria-hidden="true" />
              )
            }
            onPrimary={() => void startOnlineExportAll()}
            primaryDisabled={
              !hasScopeReady ||
              directoryInitialLoading ||
              exportActionBusy ||
              batchBusy
            }
            primaryTitle="实时读取全部已配置账号的域名详情与邮箱转发摘要（忽略当前搜索与状态筛选）"
            menuLabel="离线导出选项"
            menuDisabled={offlineExportBusy || directoryInitialLoading}
            items={[
              {
                id: "offline-all",
                label: "离线导出全部（缓存）",
                description:
                  "读取目录快照，不访问 Cloudflare；synced_at 为账号缓存时间",
                icon: <Download size={14} aria-hidden="true" />,
                onSelect: () => void offlineExportAll(),
                disabled: offlineExportBusy,
              },
              {
                id: "offline-current",
                label: allScope
                  ? "离线导出当前筛选（缓存）"
                  : "离线导出当前账号（缓存）",
                description: allScope
                  ? "按当前搜索与状态筛选导出目录缓存"
                  : "导出当前账号的目录缓存（应用当前搜索与状态）",
                icon: <FileText size={14} aria-hidden="true" />,
                onSelect: () => void offlineExportCurrent(),
                disabled: offlineExportBusy,
              },
            ]}
            dataAttribute="zones-export-all"
          />
          <button
            type="button"
            className="button"
            onClick={() => void refreshScope()}
            disabled={!hasScopeReady || refreshing}
          >
            <RefreshCw
              size={15}
              aria-hidden="true"
              className={refreshing ? "spin" : undefined}
            />
            {refreshing ? "刷新中…" : "刷新"}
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
        <strong className="context-zone">{scopeLabel}</strong>
        {manualMode && (
          <span
            className="zone-directory-sync-tag is-manual"
            data-zones-auto-sync="off"
            title="当前不会自动访问 Cloudflare；请手动同步，或在设置页开启自动拉取"
          >
            自动拉取已关闭 · 手动同步
          </span>
        )}
        {zonesInitialLoading ? (
          <span className="context-meta">{contextLoadingText || "正在读取账号域名…"}</span>
        ) : (
          <>
            <span className="context-meta">{zoneItems.length} 个域名</span>
            {pending > 0 && (
              <span className="status-badge pending">{pending} 待激活</span>
            )}
            {moved > 0 && (
              <span className="status-badge moved">{moved} 待迁移</span>
            )}
            {allScope && scopeAccountRows.length > 0 && (
              <span className="context-meta">
                {cachedCount}/{scopeAccountRows.length} 个账号已缓存
              </span>
            )}
            {missingCount > 0 ? (
              <span className="context-meta">{missingCount} 个账号未同步</span>
            ) : staleCount > 0 ? (
              <span className="context-meta">
                缓存于 {formatCacheTime(lastSyncAt ?? "")}，{staleCount} 个账号待更新
              </span>
            ) : lastSyncAt ? (
              <span className="context-meta">
                缓存于 {formatCacheTime(lastSyncAt)}
              </span>
            ) : null}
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
          ) : hasScopeReady ? (
            `已加载 ${zoneItems.length} 个`
          ) : (
            "未选择账号"
          )}
        </span>
      </div>

      <ZoneDirectorySyncPanel
        scope={allScope ? ALL_ACCOUNTS : scope}
        accounts={accounts}
        onNotify={onNotify}
      />

      <section
        className="panel wide zones-panel"
        aria-busy={
          zonesInitialLoading || refreshingWithData || undefined
        }
      >
        <div className="zones-toolbar">
          <label className="field zones-account">
            <span className="field-label">账号范围</span>
            <select
              value={scope}
              onChange={(event) => setScope(event.target.value)}
              disabled={accountsQuery.isPending || accounts.length === 0}
              aria-label="账号范围"
            >
              {accountsQuery.isPending ? (
                <option value={ALL_ACCOUNTS}>正在读取账号…</option>
              ) : accountsQuery.isError ? (
                <option value={ALL_ACCOUNTS}>账号读取失败</option>
              ) : accounts.length === 0 ? (
                <option value={ALL_ACCOUNTS}>无可用账号</option>
              ) : (
                <option value={ALL_ACCOUNTS}>
                  全部账号（{accounts.length} 个）
                </option>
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
                onChange={(event) => handleFilterChange(event.target.value)}
                placeholder={
                  zonesInitialLoading ? "正在读取域名…" : "过滤域名"
                }
                aria-label="过滤域名"
                autoComplete="off"
                spellCheck={false}
                disabled={!hasScopeReady || zonesInitialLoading}
              />
            </span>
          </label>
          <label className="field zones-status">
            <span className="field-label">状态</span>
            <select
              value={status}
              onChange={(event) => handleStatusChange(event.target.value)}
              aria-label="状态筛选"
              disabled={!hasScopeReady || zonesInitialLoading}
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
              disabled={!hasScopeReady || zonesInitialLoading}
            >
              {sortOptions.map((option) => (
                <option key={option.value} value={option.value}>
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
              <RotateCcw size={14} aria-hidden="true" />
              重置排序
            </button>
          )}
          <div className="zones-toolbar-actions">
            <FilterConditionsTrigger
              buttonRef={conditionFilter.triggerRef}
              open={conditionFilter.open}
              count={conditionCount}
              onClick={conditionFilter.toggle}
              className="button ghost zones-toolbar-action"
            />
            <button
              type="button"
              className="button ghost zones-toolbar-action"
              onClick={() => setListMatchOpen(true)}
              disabled={!hasScopeReady || zonesInitialLoading}
              data-zone-list-select-trigger
              title="粘贴或导入域名清单，在当前账号范围的目录缓存中匹配并勾选"
            >
              <ListChecks size={14} aria-hidden="true" />
              按清单勾选
            </button>
            <button
              type="button"
              className={`button ghost zones-toolbar-action zones-selected-only${
                effectiveSelectedOnly ? " is-active" : ""
              }`}
              onClick={() => setSelectedOnly((current) => !current)}
              disabled={selected.size === 0}
              aria-pressed={effectiveSelectedOnly}
              data-zones-selected-only
              title={
                selected.size === 0
                  ? "先勾选域名后再切换到仅看已选"
                  : effectiveSelectedOnly
                    ? "退出仅看已选，显示当前账号范围全部域名"
                    : "只显示已勾选的域名"
              }
            >
              <ListFilter size={14} aria-hidden="true" />
              仅看已选{selected.size > 0 ? `（${selected.size}）` : ""}
            </button>
            <TableDisplayControl
              prefs={prefs}
              columns={columnSpecs}
              optionalColumns={optionalColumns}
              className="button ghost zones-toolbar-action"
            />
          </div>
          <span className="zones-toolbar-spacer" />
          <span className="zones-count">
            {!hasScopeReady
              ? "未选择账号"
              : zonesInitialLoading
                ? "读取中…"
                : `显示 ${filtered.length}/${zoneItems.length}`}
          </span>
        </div>
        <span className="sr-only" role="status" aria-live="polite">
          {drag.liveMessage}
        </span>

        {conditionCount > 0 && (
          <div className="table-chips-row" aria-label="生效筛选">
            <FilterConditionChips
              state={conditions}
              spec={conditionSpec}
              onEdit={(index) => conditionFilter.openPanel(index)}
              onRemove={conditionFilter.removeAt}
              onClearAll={conditionFilter.clearAll}
            />
          </div>
        )}

        {conditionFilter.open && (
          <FilterConditionsPanel
            anchorRef={conditionFilter.triggerRef}
            spec={conditionSpec}
            draft={conditionFilter.draft}
            appliedCount={conditionCount}
            focusConditionId={conditionFilter.focusConditionId}
            notice={conditionOverlapNotice}
            onChange={conditionFilter.setDraft}
            onApply={conditionFilter.apply}
            onClearAll={conditionFilter.clearAll}
            onClose={conditionFilter.closePanel}
          />
        )}

        {!hasScopeReady && !directoryInitialLoading ? (
          <div className="empty-state">
            <p className="empty-title">暂无可用账号</p>
            <p className="empty-copy">请先在配置中添加 Cloudflare 账号。</p>
          </div>
        ) : zonesInitialLoading ? (
          <ZonesLoadingSkeleton showAccount={allScope} />
        ) : zonesError ? (
          <div className="empty-state">
            <p className="empty-title">域名目录读取失败</p>
            <p className="empty-copy">{zonesErrorText}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => void directoryQuery.refetch()}
              disabled={directoryQuery.isFetching}
            >
              {directoryQuery.isFetching ? (
                <Loader2 size={14} className="spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={15} aria-hidden="true" />
              )}
              {directoryQuery.isFetching ? "重试中…" : "重试"}
            </button>
          </div>
        ) : zoneItems.length === 0 && syncFailed ? (
          <div className="empty-state">
            <p className="empty-title">域名同步失败</p>
            <p className="empty-copy">
              {sync?.error || "账号读取失败，请查看上方同步面板后重试。"}
            </p>
            <button
              type="button"
              className="button primary"
              onClick={() => void refreshScope()}
              disabled={refreshing}
            >
              <RefreshCw size={15} aria-hidden="true" />
              重新同步
            </button>
          </div>
        ) : zoneItems.length === 0 && manualMode && !hasScopeCache ? (
          <div className="empty-state" data-zones-manual-empty>
            <Globe2 size={26} aria-hidden="true" />
            <p className="empty-title">尚未同步域名缓存</p>
            <p className="empty-copy">
              自动拉取已关闭，不会自动访问 Cloudflare。请先手动同步当前范围，或到设置页开启自动拉取。
            </p>
            <button
              type="button"
              className="button primary"
              onClick={() => void refreshScope()}
              disabled={!hasScopeReady || refreshing}
            >
              {refreshing ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <RefreshCw size={15} aria-hidden="true" />
              )}
              {refreshing
                ? "同步中…"
                : allScope
                  ? "同步全部账号"
                  : "同步当前账号"}
            </button>
          </div>
        ) : zoneItems.length === 0 ? (
          <div className="empty-state">
            <Globe2 size={26} aria-hidden="true" />
            <p className="empty-title">
              {allScope ? "全部账号暂无域名" : "该账号还没有域名"}
            </p>
            <p className="empty-copy">
              {allScope
                ? "同步完成后仍未发现域名，可添加第一个域名后回到 DNS 记录页管理解析。"
                : "添加第一个域名后，回到 DNS 记录页即可管理解析。"}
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
            <p className="empty-title">
              {effectiveSelectedOnly
                ? "已选域名不在当前筛选结果中"
                : "没有匹配域名"}
            </p>
            <p className="empty-copy">
              {effectiveSelectedOnly
                ? "清除搜索、快捷筛选或条件筛选，或退出仅看已选查看全部域名。"
                : "调整搜索关键字、快捷筛选或条件筛选。"}
            </p>
            {directoryQuery.isError && (
              <button
                type="button"
                className="button ghost"
                onClick={() => void directoryQuery.refetch()}
                disabled={directoryQuery.isFetching}
              >
                {directoryQuery.isFetching ? "重试中…" : "重试刷新"}
              </button>
            )}
          </div>
        ) : (
          <>
            {directoryQuery.isError && (
              <div className="error-inline zones-error-inline" role="alert">
                <span>刷新失败，显示上次结果：{zonesErrorText}</span>
                <button
                  type="button"
                  className="link-button"
                  onClick={() => void directoryQuery.refetch()}
                  disabled={directoryQuery.isFetching}
                >
                  {directoryQuery.isFetching ? "重试中…" : "重试"}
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
                ref={tableRef}
                className="records-table zones-table"
                style={{ minWidth: tableWidth }}
              >
                <caption className="sr-only">
                  域名列表。拖动表头整格调整列顺序；拖动表头右缘的短分隔线或聚焦后使用方向键调整列宽；打开“显示选项”管理显示列、列顺序与列宽。
                </caption>
                <ResizableColgroup
                  columns={columns}
                  widths={prefs.prefs.widths}
                  leadingWidth={CHECK_W}
                  trailingWidth={ACTION_W}
                />
                <DataTableHead
                  columns={columns}
                  sortKey={sortKey}
                  sortDesc={sortDesc}
                  onSort={changeSort}
                  prefs={prefs}
                  onPreviewWidth={previewWidth}
                  drag={drag}
                  selection={{
                    allSelected,
                    partiallySelected,
                    disabled: batchBusy,
                    onToggleAll: () => toggleAll(pagedZones),
                    label: "全选当前页域名",
                  }}
                />
                <tbody>
                  {pagedZones.map((zone) => {
                    const key = selectionKeyFor(zone, allScope);
                    const selectedRow = selected.has(key);
                    return (
                      <tr
                        key={`${zone.account}:${zone.id || zone.name}`}
                        className={[
                          selectedRow ? "selected" : "",
                          exiting.has(key) ? "zone-row-exit" : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                        data-zone-row={zone.name}
                        data-zone-account={zone.account}
                        data-zone-id={zone.id}
                      >
                        <td className="check-cell">
                          <label className="checkbox-hit">
                            <input
                              type="checkbox"
                              checked={selectedRow}
                              disabled={batchBusy}
                              onChange={() => toggleZone(zone)}
                              aria-label={`选择 ${zone.account} / ${zone.name}`}
                            />
                          </label>
                        </td>
                        {columns.map((column) => {
                          switch (column.key) {
                            case "name":
                              return (
                                <td key={column.key}>
                                  <span
                                    className="zone-domain-name"
                                    title={zone.name}
                                  >
                                    {zone.name}
                                  </span>
                                </td>
                              );
                            case "account":
                              return (
                                <td key={column.key}>
                                  <span
                                    className="zone-account-name"
                                    title={zone.account}
                                  >
                                    {zone.account}
                                  </span>
                                </td>
                              );
                            case "status":
                              return (
                                <td key={column.key}>
                                  <span
                                    className={`status-badge ${zone.status}`}
                                    title={zone.status}
                                  >
                                    {zoneListStatusLabel(zone.status)}
                                  </span>
                                </td>
                              );
                            case "id":
                              return (
                                <td key={column.key}>
                                  <code
                                    className="zone-id"
                                    title={zone.id || undefined}
                                  >
                                    {zone.id || "—"}
                                  </code>
                                </td>
                              );
                            case "nameservers":
                              return (
                                <td key={column.key} className="zone-ns-cell">
                                  {nameservers(zone)}
                                </td>
                              );
                            default:
                              return null;
                          }
                        })}
                        <td className="filler-cell" aria-hidden="true" />
                        <td className="sticky-action">{actions(zone)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="zone-cards">
              {pagedZones.map((zone) => {
                const key = selectionKeyFor(zone, allScope);
                const selectedRow = selected.has(key);
                return (
                  <article
                    className={[
                      "zone-card",
                      selectedRow ? "selected" : "",
                      exiting.has(key) ? "zone-card-exit" : "",
                    ]
                      .filter(Boolean)
                      .join(" ")}
                    key={`${zone.account}:${zone.id || zone.name}`}
                    data-zone-card={zone.name}
                    data-zone-account={zone.account}
                    data-zone-id={zone.id}
                  >
                    <div className="zone-card-head">
                      <label className="checkbox-hit">
                        <input
                          type="checkbox"
                          checked={selectedRow}
                          disabled={batchBusy}
                          onChange={() => toggleZone(zone)}
                          aria-label={`选择 ${zone.account} / ${zone.name}`}
                        />
                      </label>
                      <span
                        className="zone-domain-name"
                        title={zone.name}
                      >
                        {zone.name}
                      </span>
                      {visibleColumnKeys.has("status") && (
                        <span
                          className={`status-badge ${zone.status}`}
                          title={zone.status}
                        >
                          {zoneListStatusLabel(zone.status)}
                        </span>
                      )}
                    </div>
                    {allScope && visibleColumnKeys.has("account") && (
                      <div className="zone-card-meta">
                        <span>账号</span>
                        <span className="zone-account-name">
                          {zone.account}
                        </span>
                      </div>
                    )}
                    {visibleColumnKeys.has("id") && (
                      <div className="zone-card-meta">
                        <span>Zone ID</span>
                        <code className="zone-id">{zone.id || "—"}</code>
                      </div>
                    )}
                    {visibleColumnKeys.has("nameservers") && (
                      <div className="zone-card-ns">
                        <span className="zone-card-label">Nameservers</span>
                        {nameservers(zone)}
                      </div>
                    )}
                    {actions(zone)}
                  </article>
                );
              })}
            </div>

            <TableFooter
              className="records-footer zones-pagination"
              footerRef={setFooterRef}
              summary={
                <>
                  {filtered.length === 0
                    ? "共 0 条"
                    : `第 ${pageStart}–${pageEnd} 条，共 ${filtered.length} 条`}
                  {allScope ? " · 全部账号" : ""}
                </>
              }
              pageSize={{
                value: perPage,
                options: TABLE_PAGE_SIZES,
                onChange: setPerPage,
              }}
              pagination={
                <TablePagination
                  page={currentPage}
                  totalPages={pageCount}
                  onPageChange={setPage}
                  label="域名列表分页"
                />
              }
            />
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
          <span className="bulk-count">{selectedCountLabel}</span>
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
          <SplitButton
            label={exportCreating ? "创建任务中…" : "导出所选"}
            icon={
              exportCreating ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <Download size={15} aria-hidden="true" />
              )
            }
            onPrimary={() => void startOnlineExportSelected()}
            primaryDisabled={
              batchBusy ||
              refreshBusy ||
              exportBusy ||
              offlineExportBusy ||
              selectedZones.length === 0
            }
            primaryTitle={
              selectedZones.length > MAX_ONLINE_EXPORT_SELECTED
                ? `单次最多在线导出 ${MAX_ONLINE_EXPORT_SELECTED} 个域名，请分批选择或使用离线导出所选`
                : selectedZones.some((zone) => !zone.id)
                  ? "所选域名缺少 Zone ID，请刷新目录后重试"
                  : "实时读取所选域名的详情与邮箱转发摘要（最多 1000 个）"
            }
            menuLabel="离线导出所选选项"
            menuDisabled={
              batchBusy || offlineExportBusy || selectedZones.length === 0
            }
            items={[
              {
                id: "offline-selected",
                label: "离线导出所选（缓存）",
                description:
                  "读取当前所选行的目录缓存，不访问 Cloudflare；缺失行写入错误列",
                icon: <FileText size={14} aria-hidden="true" />,
                onSelect: () => void offlineExportSelected(),
                disabled: batchBusy || offlineExportBusy,
              },
            ]}
            className="zones-bulk-split"
            dataAttribute="zones-export-selected"
          />
          <button
            type="button"
            className="button ghost"
            onClick={() => void refreshSelectedZones()}
            disabled={
              batchBusy || refreshBusy || selectedZones.length === 0
            }
            aria-busy={refreshStarting || undefined}
            title={
              batchBusy
                ? "批量催激活进行中，暂不能刷新所选域名"
                : refreshBusy
                  ? "域名刷新任务进行中，请先在弹窗中完成或取消"
                  : "仅刷新所选域名的目录信息（名称、状态、Zone ID、nameservers）"
            }
            data-zone-refresh-selected
          >
            {refreshStarting ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <RefreshCw size={15} aria-hidden="true" />
            )}
            {refreshStarting ? "提交中…" : "刷新所选"}
          </button>
          {(batchBusy || refreshBusy || exportBusy || offlineExportBusy) && (
            <span className="bulk-hint" data-zone-refresh-busy-hint>
              {batchBusy
                ? "批量催激活进行中，暂不能刷新"
                : refreshStarting
                  ? "正在创建刷新任务…"
                  : exportCreating
                    ? "正在创建导出任务…"
                    : offlineExportBusy
                      ? "正在生成离线导出文件…"
                      : exportBusy
                        ? "域名导出任务进行中，请先完成或取消"
                        : "域名刷新任务进行中，请先完成或取消"}
            </span>
          )}
          <button
            type="button"
            className="button ghost"
            onClick={() =>
              setProbeDialogHosts(
                Array.from(new Set(selectedZones.map((zone) => zone.name))),
              )
            }
            disabled={batchBusy}
            data-add-to-probes
            title="将所选域名加入独立网站拨测清单（不立即拨测）"
          >
            <Radar size={15} aria-hidden="true" />
            加入拨测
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
          {!batchBusy && batchFailed.length > 0 && (
            <button
              type="button"
              className="button ghost"
              onClick={() => void runBatchActivation(batchFailed)}
            >
              <RotateCcw size={15} aria-hidden="true" />
              重试失败项（{batchFailed.length}）
            </button>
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

      {findDialogOpen && (
        <FindDialog
          accounts={accounts}
          runtime={runtime}
          onClose={() => setFindDialogOpen(false)}
          onOpenDetail={(hit) => {
            setFindDialogOpen(false);
            if (!hit.account || !hit.zone) return;
            navigate(zoneDetailPath(hit.account, hit.zone), {
              state: {
                zoneMeta: {
                  status: hit.status,
                  zoneId: hit.zone_id,
                  nameservers: hit.nameservers,
                },
                zonesView: viewSnapshot,
              },
            });
          }}
          onNotify={onNotify}
        />
      )}

      {removeTargets && (
        <RemoveZonesDialog
          targets={removeTargets}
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

      {listDialogOpen && (
        <ListRemovalDialog
          account={account}
          accounts={accounts.map((item) => item.name)}
          onClose={() => setListDialogOpen(false)}
          onZonesChanged={handleMovedZonesChanged}
          onNotify={onNotify}
        />
      )}

      {listMatchOpen && (
        <ZoneListMatchDialog
          scope={scope}
          accountCount={accounts.length}
          selectedKeys={selected}
          onApply={applyListMatch}
          onClose={() => setListMatchOpen(false)}
        />
      )}

      {zoneBulkAction && (
        <ZoneBulkActionDialog
          key={zoneBulkAction.session}
          mode={zoneBulkAction.mode}
          pageScope={scope}
          selectedZones={selectedZones}
          accounts={accounts}
          runtime={runtime}
          attachments={attachments}
          onClearAttachment={onClearAttachment}
          onPreview={onPreview}
          onExecutePreview={onExecutePreview}
          onClose={() => closeZoneBulkDialog(true)}
          onExecuted={handleZoneBulkExecuted}
        />
      )}

      {probeDialogHosts && (
        <AddToProbesDialog
          hosts={probeDialogHosts}
          onClose={() => setProbeDialogHosts(null)}
          onOpenProbes={() => {
            setProbeDialogHosts(null);
            navigate("/probes");
          }}
          onNotify={onNotify}
        />
      )}

      {refreshTaskId && (
        <ZoneRefreshDialog
          key={refreshTaskId}
          taskId={refreshTaskId}
          onClose={() => setRefreshTaskId(null)}
        />
      )}

      {exportTaskId && (
        <ZoneExportDialog
          key={exportTaskId}
          taskId={exportTaskId}
          onClose={() => setExportTaskId(null)}
          onNotify={onNotify}
        />
      )}
    </div>
  );
}
