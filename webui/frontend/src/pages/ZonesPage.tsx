import {
  ArrowRightLeft,
  ArrowUpRight,
  ChevronRight,
  Clock,
  Columns3,
  Copy,
  Download,
  FileText,
  Filter,
  Globe2,
  ListChecks,
  ListFilter,
  Loader2,
  Mail,
  MoreHorizontal,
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
  Fragment,
  type CSSProperties,
  type FocusEvent as ReactFocusEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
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
import ZoneAccountScopePicker, {
  type ZoneAccountScopeOption,
} from "../components/ZoneAccountScopePicker";
import ZoneBulkActionDialog from "../components/ZoneBulkActionDialog";
import ZoneDirectorySyncPanel from "../components/ZoneDirectorySyncPanel";
import ZoneExportDialog from "../components/ZoneExportDialog";
import ZoneNoticesBell, {
  type ZoneNotice,
} from "../components/ZoneNoticesBell";
import BulkToolsMenu from "../components/zone-detail/BulkToolsMenu";
import ZonesToolsMenu from "../components/zone-detail/ZonesToolsMenu";
import ZoneListMatchDialog from "../components/ZoneListMatchDialog";
import ZoneRefreshDialog from "../components/ZoneRefreshDialog";
import ZoneSummarySections from "../components/ZoneSummarySections";
import { DataTableHead, type DataTableColumn } from "../components/table/DataTableHead";
import { ResizableColgroup } from "../components/table/TableParts";
import { TableDisplayControl } from "../components/table/TableDisplayControl";
import { BottomSheetDialog } from "../components/table/BottomSheetDialog";
import { CardListOptions } from "../components/table/CardListOptions";
import {
  SideSummaryDrawer,
  type SideDrawerField,
  type SideSummaryCloseReason,
} from "../components/table/SideSummaryDrawer";
import {
  RowActionMenu,
  focusRowActionEdge,
  type RowActionCloseReason,
  type RowActionItem,
  type RowActionOpenFocus,
} from "../components/table/RowActionMenu";
import {
  ToolbarInlineAction,
  ToolbarMoreSheet,
  type ToolbarMoreSheetItem,
} from "../components/table/ToolbarMoreSheet";
import { ViewModeToggle } from "../components/table/ViewModeToggle";
import { useCardDisplayMode } from "../components/table/useCardDisplayMode";
import { useToolbarTier } from "../components/table/useToolbarTier";
import { useViewMode } from "../components/table/useViewMode";
import { planToolbarOverflow } from "../components/table/toolbar-overflow";
import type { ListViewMode } from "../components/table/view-mode";
import { TableFooter } from "../components/table/TableFooter";
import { TablePagination } from "../components/table/TablePagination";
import { TABLE_PAGE_SIZES } from "../components/table/pagination";
import {
  ActiveFilterBar,
  type ActiveFilterChipItem,
} from "../components/table/ActiveFilterBar";
import { ReasonTooltipButton } from "../components/table/ReasonTooltipButton";
import { SelectionScopeControl } from "../components/table/SelectionScopeControl";
import {
  buildSelectionScopeActions,
  formatSelectionBreakdown,
  invert as invertSelection,
  replace as replaceSelection,
  summarize as summarizeSelection,
  toggle as toggleSelection,
} from "../components/table/selection";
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
import { useColumnAutoFit } from "../components/table/useColumnAutoFit";
import { useColumnWidthPreview } from "../components/table/useColumnWidthPreview";
import { useColumnOrderDrag } from "../components/table/useColumnOrderDrag";
import { useStickyFooterHeight } from "../components/table/useStickyFooterHeight";
import { copyText } from "../shared/clipboard";
import { readStoredFindBatchId } from "../shared/findScan";
import { readStoredListRemovalId } from "../shared/listRemoval";
import { readStoredMovedRemovalId } from "../shared/movedRemoval";
import {
  isZoneStatusFilterValue,
  zoneListStatusLabel,
  type ZoneStatusFilterValue,
} from "../shared/zoneStatus";
import {
  EMPTY_ZONE_CONDITION_STATE,
  type ZoneConditionState,
  buildZoneConditionSpec,
  matchesZoneConditions,
  withZoneStatusCondition,
  zoneStatusOfConditions,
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
  directoryAccountCountText,
  directorySelectionKey,
  formatCacheTime,
  formatSyncRelativeTime,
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
const ZONES_VIEW_MODE_STORAGE_KEY = "cf-zones-view-mode";
const ZONES_CARD_DISPLAY_MODE_STORAGE_KEY = "cf-zones-card-display-mode";
const ZONES_SEARCH_SHEET_ID = "zones-search-sheet";
const CHECK_W = 44;
const ACTION_W = 76;
const FILLER_MIN = 40;
const QUICK_MENU_ID = "zone-row-quick-menu";
const QUICK_OPEN_DELAY = 150;
const QUICK_CLOSE_GRACE = 180;
const QUICK_CONTEXT_EXCLUDE =
  "input, textarea, select, option, a[href], button, label, [contenteditable='true'], [role='button'], [role='menuitem']";

type QuickMenuVariant = "bubble" | "context";
type QuickMenuSource =
  | "hover"
  | "focus"
  | "button"
  | "context-pointer"
  | "context-keyboard";
type QuickMenuTriggerKind = "name" | "button" | "item";

interface QuickMenuState {
  openId: number;
  zoneKey: string;
  zone: DirectoryZone;
  variant: QuickMenuVariant;
  source: QuickMenuSource;
  triggerKind: QuickMenuTriggerKind;
  triggerEl: HTMLElement;
  anchorEl: HTMLElement | null;
  returnEl: HTMLElement | null;
  point: { x: number; y: number } | null;
  focusMode: RowActionOpenFocus;
}
const ZONES_COLS_STORAGE_KEY = "cf-zones-cols";
const ZONES_DIRECTORY_COLS_STORAGE_KEY = "cf-zones-directory-cols";
const ZONE_COLUMN_INSERT_AFTER = { syncedAt: "status" } as const;
const ACTIVATION_CONCURRENCY = 4;
const MAX_ONLINE_EXPORT_SELECTED = 1000;
const MAX_REFRESH_SELECTED = 1000;
const MAX_OFFLINE_EXPORT_SELECTED = 5000;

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

type SortKey =
  | "name"
  | "account"
  | "status"
  | "syncedAt"
  | "id"
  | "nameservers";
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
  zoneColumn("syncedAt", "同步时间", 120, 96, 220),
  zoneColumn("id", "Zone ID", 200, 150, 400),
  zoneColumn("nameservers", "Nameservers", 220, 160, 480),
];

const ALL_ZONE_COLUMNS: Array<DataTableColumn<ZoneColumnId>> = [
  zoneColumn("name", "域名", 210, 140, 420, true),
  zoneColumn("account", "账号", 120, 84, 260),
  zoneColumn("status", "状态", 96, 84, 160),
  zoneColumn("syncedAt", "同步时间", 120, 96, 220),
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
  if (key === "syncedAt") {
    const timeA = Date.parse(a.syncedAt || "");
    const timeB = Date.parse(b.syncedAt || "");
    const valueA = Number.isNaN(timeA) ? Number.NEGATIVE_INFINITY : timeA;
    const valueB = Number.isNaN(timeB) ? Number.NEGATIVE_INFINITY : timeB;
    if (valueA !== valueB) return valueA - valueB;
  } else {
    const value = (zone: DirectoryZone): string => {
      if (key === "name") return zone.name.toLowerCase();
      if (key === "status") return zone.status;
      if (key === "id") return (zone.id || "").toLowerCase();
      return (zone.nameservers ?? []).join(" ").toLowerCase();
    };
    const result = value(a).localeCompare(value(b));
    if (result !== 0) return result;
  }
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

function formatSummaryDateTime(value: string | undefined): string {
  const raw = (value ?? "").trim();
  if (!raw) return "";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate(),
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(
    date.getSeconds(),
  )}`;
}

function developmentModeLabel(value: string | undefined): string {
  const raw = (value ?? "").trim();
  if (!raw) return "";
  if (raw === "on") return "开启";
  if (raw === "off") return "关闭";
  return raw;
}

function isInteractiveZoneTarget(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    Boolean(
      target.closest(
        "a, button, input, label, select, textarea, [role='button']",
      ),
    )
  );
}

function hasTextSelection(): boolean {
  const selection = window.getSelection();
  return Boolean(selection && selection.toString().trim().length > 0);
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

function ZonesLoadingSkeleton({
  showAccount,
  viewMode,
}: {
  showAccount: boolean;
  viewMode: ListViewMode;
}) {
  const columns = showAccount ? ALL_ZONE_COLUMNS : BASE_ZONE_COLUMNS;
  if (viewMode === "card") {
    return (
      <div className="zones-loading" aria-busy="true">
        <div
          className="zones-card-grid zones-card-grid-skeleton"
          aria-hidden="true"
        >
          {Array.from({ length: 3 }).map((_, index) => (
            <div
              className="zone-card zones-card-skeleton zone-card-skeleton"
              key={index}
            >
              <div className="zone-skeleton-card-head">
                <span className="skeleton-line skeleton-w-55" />
                <span className="skeleton-line skeleton-pill" />
              </div>
              <span className="skeleton-line skeleton-w-45" />
              <span className="skeleton-line skeleton-w-70" />
            </div>
          ))}
        </div>
      </div>
    );
  }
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
  const { viewMode, setViewMode, isNarrow } = useViewMode(
    ZONES_VIEW_MODE_STORAGE_KEY,
  );
  const { cardDisplayMode, setCardDisplayMode } = useCardDisplayMode(
    ZONES_CARD_DISPLAY_MODE_STORAGE_KEY,
  );
  const toolbarRef = useRef<HTMLDivElement>(null);
  const toolbarTier = useToolbarTier(toolbarRef);
  const effectiveToolbarTier = isNarrow ? "compact" : toolbarTier;
  const showInlineToolbarActions = effectiveToolbarTier !== "compact";
  const showInlineViewSwitch = effectiveToolbarTier === "wide";
  const cardView = viewMode === "card";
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
  const [conditions, setConditions] = useState<ZoneConditionState>(() => {
    const base = isConditionState(restoredView?.conditions)
      ? restoredView.conditions
      : EMPTY_ZONE_CONDITION_STATE;
    if (base.conditions.some((condition) => condition.field === "status")) {
      return base;
    }
    const legacyStatus = restoredView?.status;
    return isZoneStatusFilterValue(legacyStatus)
      ? withZoneStatusCondition(base, legacyStatus)
      : base;
  });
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
  const [moreOpen, setMoreOpen] = useState(false);
  const moreTriggerRef = useRef<HTMLButtonElement>(null);
  const [searchPanelOpen, setSearchPanelOpen] = useState(false);
  const searchTriggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [displayOpen, setDisplayOpen] = useState(false);
  const [inlineSelectionOpen, setInlineSelectionOpen] = useState(false);
  const [moreSelectionOpen, setMoreSelectionOpen] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [summaryKey, setSummaryKey] = useState<string | null>(null);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [summaryZone, setSummaryZone] = useState<DirectoryZone | null>(null);
  const summaryReturnRef = useRef<HTMLElement | null>(null);
  const summaryRestoreFocusRef = useRef(true);
  const [quickMenu, setQuickMenu] = useState<QuickMenuState | null>(null);
  const quickMenuRef = useRef<QuickMenuState | null>(null);
  quickMenuRef.current = quickMenu;
  const quickMenuOpenIdRef = useRef(0);
  const quickOpenTimerRef = useRef<number | null>(null);
  const quickCloseTimerRef = useRef<number | null>(null);
  const quickPendingElRef = useRef<HTMLElement | null>(null);
  const quickPendingKeyRef = useRef<string | null>(null);
  const suppressFocusOpenRef = useRef<HTMLElement | null>(null);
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
  const [probeDialog, setProbeDialog] = useState<{
    hosts: string[];
    sourceLabel: string;
  } | null>(null);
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

  const accounts = accountsQuery.data ?? [];
  const directory = directoryQuery.data;
  const directoryAccountRows = useMemo(
    () =>
      new Map((directory?.accounts ?? []).map((row) => [row.account, row])),
    [directory],
  );
  const accountCountHints = useMemo(() => {
    const hints = new Map<string, string>();
    for (const row of directory?.accounts ?? []) {
      const text = directoryAccountCountText(row);
      if (text) hints.set(row.account, text);
    }
    return hints;
  }, [directory]);
  const accountScopeOptions = useMemo<ZoneAccountScopeOption[]>(() => {
    if (accountsQuery.isPending) {
      return [{ value: ALL_ACCOUNTS, label: "正在读取账号…" }];
    }
    if (accountsQuery.isError) {
      return [{ value: ALL_ACCOUNTS, label: "账号读取失败" }];
    }
    if (accounts.length === 0) {
      return [{ value: ALL_ACCOUNTS, label: "无可用账号" }];
    }
    const hasCache = (directory?.accounts ?? []).some((row) =>
      Boolean(row.synced_at),
    );
    return [
      {
        value: ALL_ACCOUNTS,
        label: "全部账号",
        count: hasCache ? String(directory?.total ?? 0) : undefined,
        title: hasCache
          ? `全部账号：${accounts.length} 个账号，目录缓存 ${directory?.total ?? 0} 个域名`
          : `全部账号：${accounts.length} 个账号`,
      },
      ...accounts.map((item) => {
        const row = directoryAccountRows.get(item.name);
        const countText = directoryAccountCountText(row);
        const synced = Boolean(row?.synced_at);
        return {
          value: item.name,
          label: item.name,
          count: countText || undefined,
          countMuted: Boolean(countText) && !synced,
          title: synced
            ? `${item.name}：目录缓存 ${row?.zone_count ?? 0} 个域名`
            : countText
              ? `${item.name}：缓存${countText}`
              : item.name,
        };
      }),
    ];
  }, [
    accountsQuery.isPending,
    accountsQuery.isError,
    accounts,
    directoryAccountRows,
    directory,
  ]);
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
    insertMissingAfter: ZONE_COLUMN_INSERT_AFTER,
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
  const fit = useColumnAutoFit({
    tableRef,
    columns: columnSpecs,
    setWidth: prefs.setWidth,
  });
  const tableWidth = tableMinWidth(columns, prefs.prefs.widths, fixedWidth);
  const conditionSpec = useMemo(
    () =>
      buildZoneConditionSpec(
        [
          ...accounts.map((item) => item.name),
          ...(directory?.accounts ?? []).map((item) => item.account),
          ...(directory?.items ?? []).map((item) => item.account),
          ...(account ? [account] : []),
          ...(scope && !allScope ? [scope] : []),
        ],
        accountCountHints,
      ),
    [accounts, directory, account, scope, allScope, accountCountHints],
  );
  const normalizedConditions = useMemo(
    () => normalizeFilterConditionState(conditions, conditionSpec),
    [conditions, conditionSpec],
  );
  const conditionCount = normalizedConditions.conditions.length;
  const status = zoneStatusOfConditions(normalizedConditions);
  const viewSnapshot = useMemo<ZonesViewState>(
    () => ({
      scope,
      filter,
      status,
      conditions: normalizedConditions,
      sort,
      page,
      perPage,
      selectedOnly,
    }),
    [
      scope,
      filter,
      status,
      normalizedConditions,
      sort,
      page,
      perPage,
      selectedOnly,
    ],
  );
  const conditionFilter = useFilterConditions({
    spec: conditionSpec,
    applied: conditions,
    onChange: (next) => {
      setConditions(next);
      resetSelectionForFilterChange();
    },
  });

  function openConditionPanel(focusIndex?: number) {
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    setDisplayOpen(false);
    conditionFilter.openPanel(focusIndex);
  }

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
    clearQuickTimers();
    quickMenuRef.current = null;
    setQuickMenu(null);
    suppressFocusOpenRef.current = null;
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
        syncedAt:
          item.synced_at?.trim() ||
          directoryAccountRows.get(item.account)?.synced_at?.trim() ||
          "",
        nameservers: item.name_servers ?? [],
        cfAccountId: item.cf_account_id?.trim() || undefined,
        cfAccountName: item.cf_account_name?.trim() || undefined,
        planName: item.plan_name?.trim() || undefined,
        zoneType: item.zone_type?.trim() || undefined,
        paused: item.paused ?? null,
        developmentMode: item.development_mode?.trim() || undefined,
        createdOn: item.created_on?.trim() || undefined,
        activatedOn: item.activated_on?.trim() || undefined,
        modifiedOn: item.modified_on?.trim() || undefined,
        originalNameServers: item.original_name_servers?.length
          ? item.original_name_servers.filter(Boolean)
          : undefined,
      }));
  }, [directory, allScope, scope, directoryAccountRows]);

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
  const activeCount = zoneItems.filter(
    (zone) => zone.status === "active",
  ).length;
  const actionableCount = pending + moved;
  const cachedCount = scopeAccountRows.filter((row) =>
    Boolean(row.synced_at),
  ).length;
  const missingCount = scopeAccountRows.filter(
    (row) => !row.synced_at,
  ).length;
  const staleCount = scopeAccountRows.filter(
    (row) => Boolean(row.synced_at) && row.stale,
  ).length;
  const freshCount = scopeAccountRows.filter(
    (row) => Boolean(row.synced_at) && !row.stale,
  ).length;
  const totalAccounts = scopeAccountRows.length;
  const cacheState = scopeSyncing
    ? "syncing"
    : totalAccounts === 0
      ? "empty"
      : missingCount > 0
        ? "missing"
        : staleCount > 0
          ? "stale"
          : "fresh";
  const cacheFoot =
    cacheState === "syncing"
      ? { text: "正在同步…", tone: "is-accent" }
      : cacheState === "empty"
        ? { text: "暂无账号缓存", tone: "" }
        : cacheState === "missing"
          ? { text: `${missingCount} 个账号未同步`, tone: "is-warning" }
          : cacheState === "stale"
            ? { text: `${staleCount} 个账号待更新`, tone: "is-warning" }
            : { text: "全部账号缓存最新", tone: "is-ok" };
  const zoneShare = (count: number) =>
    zoneItems.length > 0 ? `${(count / zoneItems.length) * 100}%` : "0%";
  const accountShare = (count: number) =>
    totalAccounts > 0 ? `${(count / totalAccounts) * 100}%` : "0%";
  const lastSyncAt = scopeAccountRows
    .map((row) => row.synced_at)
    .filter(Boolean)
    .sort()
    .at(-1);
  const scopeLabel = allScope ? "全部账号" : scope;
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
  const sortKey = columnSpecs.some((column) => column.key === rawSortKey)
    ? (rawSortKey as SortKey)
    : null;
  const sortDesc = rawSort.startsWith("-");
  const sortOptions = useMemo(
    () => [
      { value: "", label: "默认顺序" },
      ...columnSpecs.flatMap((column) => [
        { value: column.key, label: `${column.label}升序` },
        { value: `-${column.key}`, label: `${column.label}降序` },
      ]),
    ],
    [columnSpecs],
  );

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const effectiveSelectedOnly = selectedOnly && selected.size > 0;
  const hasActiveFilters =
    filter.trim() !== "" || conditionCount > 0 || effectiveSelectedOnly;
  const liveSummaryZone = useMemo<DirectoryZone | null>(() => {
    if (!summaryKey) return null;
    return (
      zoneItems.find(
        (zone) => selectionKeyFor(zone, allScope) === summaryKey,
      ) ?? null
    );
  }, [zoneItems, summaryKey, allScope]);

  useEffect(() => {
    if (!summaryOpen || !summaryKey) return;
    if (!liveSummaryZone) setSummaryOpen(false);
  }, [summaryOpen, summaryKey, liveSummaryZone]);

  const quickMenuZone = useMemo<DirectoryZone | null>(() => {
    if (!quickMenu) return null;
    return (
      zoneItems.find(
        (zone) => selectionKeyFor(zone, allScope) === quickMenu.zoneKey,
      ) ?? null
    );
  }, [quickMenu, zoneItems, allScope]);

  useEffect(() => {
    if (!quickMenu || quickMenuZone) return;
    closeQuickMenu("replace", false);
  }, [quickMenu, quickMenuZone]);

  useEffect(() => {
    if (!isNarrow) setSearchPanelOpen(false);
  }, [isNarrow]);

  const queryFiltered = useMemo(() => {
    const keyword = filter.trim().toLowerCase();
    const rows = zoneItems.filter((zone) => {
      if (!matchesZoneConditions(zone, conditions, conditionSpec)) return false;
      return !keyword || zone.name.toLowerCase().includes(keyword);
    });
    if (!sortKey) return rows;
    const direction = sortDesc ? -1 : 1;
    return [...rows].sort(
      (a, b) => direction * compareZones(a, b, sortKey),
    );
  }, [zoneItems, filter, conditions, conditionSpec, sortKey, sortDesc]);

  const filtered = useMemo(() => {
    if (!effectiveSelectedOnly) return queryFiltered;
    return queryFiltered.filter((zone) =>
      selected.has(selectionKeyFor(zone, allScope)),
    );
  }, [queryFiltered, effectiveSelectedOnly, selected, allScope]);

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
  const pageSelectedCount = pagedZones.filter((zone) =>
    selected.has(selectionKeyFor(zone, allScope)),
  ).length;
  const selectedAccountCount = new Set(
    selectedZones.map((zone) => zone.account),
  ).size;
  const filteredSelectionIds = useMemo(
    () => queryFiltered.map((zone) => selectionKeyFor(zone, allScope)),
    [queryFiltered, allScope],
  );
  const selectionSummary = useMemo(
    () => summarizeSelection(selected, filteredSelectionIds),
    [selected, filteredSelectionIds],
  );
  const showSelectionBreakdown =
    hasActiveFilters || selectionSummary.outsideSelected > 0;
  const selectedCountLabel = `已选 ${selectedZones.length} 个域名${
    allScope ? `（跨 ${selectedAccountCount} 个账号）` : ""
  }${
    showSelectionBreakdown
      ? `（${formatSelectionBreakdown(selectionSummary)}）`
      : ""
  }`;
  const pageSelectionLabel = allSelected
    ? `取消本页已选 ${pagedZones.length} 个域名`
    : `选择本页全部 ${pagedZones.length} 个域名`;
  const pageSelectionDisabledReason = batchBusy
    ? "批量催激活进行中，暂不能调整选择"
    : null;
  const selectedMissingIdCount = selectedZones.filter((zone) => !zone.id).length;
  const onlineExportDisabledReason =
    selectedZones.length > MAX_ONLINE_EXPORT_SELECTED
      ? `单次最多在线导出 ${MAX_ONLINE_EXPORT_SELECTED} 个域名，当前已选 ${selectedZones.length} 个；请缩小选择范围，或改用离线导出所选。`
      : selectedMissingIdCount > 0
        ? `所选中有 ${selectedMissingIdCount} 个域名缺少 Zone ID，请刷新目录后重试。`
        : batchBusy
          ? "批量催激活进行中，暂不能导出"
          : refreshBusy
            ? "域名刷新任务进行中，请先完成或取消"
            : exportBusy
              ? "域名导出任务进行中，请先完成或取消"
              : offlineExportBusy
                ? "正在生成离线导出文件…"
                : null;
  const offlineExportSelectedDisabledReason =
    selectedZones.length > MAX_OFFLINE_EXPORT_SELECTED
      ? `单次最多离线导出 ${MAX_OFFLINE_EXPORT_SELECTED} 个域名，当前已选 ${selectedZones.length} 个；请分批选择。`
      : null;
  const refreshSelectedDisabledReason =
    batchBusy
      ? "批量催激活进行中，暂不能刷新所选域名"
      : refreshStarting
        ? "正在创建刷新任务…"
        : refreshTaskId !== null
          ? "域名刷新任务进行中，请先在弹窗中完成或取消"
          : selectedZones.length > MAX_REFRESH_SELECTED
            ? `单次最多刷新 ${MAX_REFRESH_SELECTED} 个域名，当前已选 ${selectedZones.length} 个；请缩小选择范围。`
            : selectedMissingIdCount > 0
              ? `所选中有 ${selectedMissingIdCount} 个域名缺少 Zone ID，无法刷新。`
              : null;
  const pageInvertDisabledReason = batchBusy
    ? "批量催激活进行中，暂不能调整选择"
    : pagedZones.length === 0
      ? "当前页没有可选择域名"
      : null;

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
  const columnFitUnavailableReason = zonesInitialLoading
    ? "正在读取域名，加载完成后可用"
    : viewMode === "card"
      ? "当前为卡片视图，切换到表格视图后可用"
      : null;
  const scopeNeedsSync = needsSyncAccounts.length > 0;
  const hasScopeCache = scopeAccountRows.some((row) => Boolean(row.synced_at));

  const selectionLockedReason = !hasScopeReady
    ? "请选择账号范围"
    : zonesInitialLoading
      ? "正在读取域名目录…"
      : zonesError && zoneItems.length === 0
        ? "域名目录读取失败，请重试"
        : batchBusy
          ? "批量催激活进行中，暂不能调整选择"
          : null;
  const selectionScopeActions = buildSelectionScopeActions({
    summary: selectionSummary,
    pageCount: pagedZones.length,
    pageSelectedCount,
    lockedReason: selectionLockedReason,
    emptyFilteredReason: "当前筛选结果为 0 个域名",
    emptyPageReason: "当前页没有可选择域名",
    onToggleFiltered: toggleFilteredSelection,
    onInvertPage: invertPageSelection,
    onInvertFiltered: invertFilteredSelection,
    onOnlyFiltered: onlyFilteredSelection,
  });
  const moreSummary = !hasScopeReady
    ? "未选择账号"
    : zonesInitialLoading
      ? "读取中…"
      : `显示 ${filtered.length}/${zoneItems.length}${
          allScope ? " · 全部账号" : ""
        }${selected.size > 0 ? ` · 已选 ${selected.size}` : ""}`;
  const moreItems: ToolbarMoreSheetItem[] = [];
  if (!showInlineToolbarActions) {
    moreItems.push({
      id: "condition-filter",
      label: "条件筛选",
      icon: <Filter size={17} aria-hidden="true" />,
      description: "按字段、操作符和值组合筛选域名",
      badge: conditionCount,
      ariaLabel:
        conditionCount > 0
          ? `条件筛选，${conditionCount} 条条件已生效`
          : "条件筛选",
      disabled: !hasScopeReady || zonesInitialLoading,
      onSelect: () => {
        setDisplayOpen(false);
        conditionFilter.triggerRef.current = moreTriggerRef.current;
        openConditionPanel();
      },
    });
    moreItems.push({
      id: "display-options",
      label: "显示选项",
      icon: <Columns3 size={17} aria-hidden="true" />,
      description: "列显隐、列顺序与列宽",
      ariaLabel: "显示选项",
      disabled: !hasScopeReady || zonesInitialLoading,
      onSelect: () => {
        conditionFilter.closePanel("outside");
        setDisplayOpen(true);
      },
    });
    moreItems.push({
      id: "selection-scope",
      label: "选择范围",
      icon: <ListChecks size={17} aria-hidden="true" />,
      description: "全选/反选当前筛选结果或仅选当前筛选结果",
      ariaLabel: `选择范围，已选 ${selectionSummary.total} 项，当前筛选内 ${selectionSummary.filteredSelected} 项，筛选外 ${selectionSummary.outsideSelected} 项`,
      dataAttribute: "data-selection-scope-more-trigger",
      onSelect: () => {
        setInlineSelectionOpen(false);
        setMoreSelectionOpen(true);
      },
    });
  }
  moreItems.push({
    id: "paste-zones",
    label: "按清单勾选",
    icon: <ListChecks size={17} aria-hidden="true" />,
    description: "粘贴或导入域名清单，批量勾选",
    ariaLabel: "按清单勾选",
    disabled: !hasScopeReady || zonesInitialLoading,
    dataAttribute: "data-zone-list-select-trigger",
    onSelect: () => setListMatchOpen(true),
  });
  moreItems.push({
    id: "selected-only",
    label: `仅看已选${selected.size > 0 ? `（${selected.size}）` : ""}`,
    icon: <ListFilter size={17} aria-hidden="true" />,
    description: effectiveSelectedOnly
      ? "退出仅看已选，显示当前范围全部域名"
      : "只显示已勾选的域名",
    pressed: effectiveSelectedOnly,
    ariaLabel:
      effectiveSelectedOnly
        ? `仅看已选，已选 ${selected.size} 个域名，当前已开启`
        : selected.size > 0
          ? `仅看已选，已选 ${selected.size} 个域名`
          : "仅看已选",
    disabled:
      !hasScopeReady || zonesInitialLoading || selected.size === 0,
    dataAttribute: "data-zones-selected-only",
    onSelect: () => setSelectedOnly((current) => !current),
  });
  if (sortKey) {
    moreItems.push({
      id: "reset-sort",
      label: "重置排序",
      icon: <RotateCcw size={17} aria-hidden="true" />,
      description: "按默认顺序排列域名",
      ariaLabel: "重置排序",
      onSelect: () => setSort(""),
    });
  }
  if (cardView && pagedZones.length > 0) {
    moreItems.push({
      id: "select-page",
      label: pageSelectionLabel,
      icon: <ListChecks size={17} aria-hidden="true" />,
      description: `当前页 ${pagedZones.length} 个域名，不影响其他页与筛选外已选`,
      ariaLabel: pageSelectionLabel,
      onSelect: () => toggleAll(pagedZones),
    });
  }
  const morePlan = planToolbarOverflow(moreItems, true);

  function changeSort(key: SortKey) {
    const next = sortKey !== key ? key : sortDesc ? key : `-${key}`;
    setSort(next);
  }

  function hasModalDialogOpen(): boolean {
    return Boolean(document.querySelector("dialog[open]"));
  }

  function clearQuickOpenTimer() {
    if (quickOpenTimerRef.current !== null) {
      window.clearTimeout(quickOpenTimerRef.current);
      quickOpenTimerRef.current = null;
    }
    quickPendingElRef.current = null;
    quickPendingKeyRef.current = null;
  }

  function clearQuickCloseTimer() {
    if (quickCloseTimerRef.current !== null) {
      window.clearTimeout(quickCloseTimerRef.current);
      quickCloseTimerRef.current = null;
    }
  }

  function clearQuickTimers() {
    clearQuickOpenTimer();
    clearQuickCloseTimer();
  }

  function showQuickMenu(next: Omit<QuickMenuState, "openId">) {
    clearQuickTimers();
    quickMenuOpenIdRef.current += 1;
    const state: QuickMenuState = {
      ...next,
      openId: quickMenuOpenIdRef.current,
    };
    quickMenuRef.current = state;
    setQuickMenu(state);
  }

  function closeQuickMenu(
    _reason: RowActionCloseReason | "replace",
    restoreFocus: boolean,
  ) {
    const current = quickMenuRef.current;
    clearQuickTimers();
    if (!current) return;
    quickMenuRef.current = null;
    setQuickMenu(null);
    if (!restoreFocus) return;
    const target = current.triggerEl ?? current.returnEl;
    if (!target || !target.isConnected || target.getClientRects().length === 0) {
      return;
    }
    suppressFocusOpenRef.current = target;
    target.focus({ preventScroll: true });
  }

  function openBubbleNow(
    zone: DirectoryZone,
    el: HTMLElement,
    triggerKind: "name" | "button",
    source: QuickMenuSource,
    focusMode: RowActionOpenFocus,
  ) {
    if (hasModalDialogOpen()) return;
    const key = selectionKeyFor(zone, allScope);
    const items = buildZoneActions(zone);
    if (!items.some((item) => !item.disabled)) return;
    showQuickMenu({
      zoneKey: key,
      zone,
      variant: "bubble",
      source,
      triggerKind,
      triggerEl: el,
      anchorEl: el,
      returnEl: el,
      point: null,
      focusMode,
    });
  }

  function scheduleQuickOpen(
    zone: DirectoryZone,
    el: HTMLElement,
    triggerKind: "name" | "button",
    source: "hover" | "focus",
  ) {
    if (hasModalDialogOpen()) return;
    const key = selectionKeyFor(zone, allScope);
    const existing = quickMenuRef.current;
    if (existing?.variant === "context") return;
    if (
      existing?.variant === "bubble" &&
      existing.zoneKey === key &&
      existing.triggerEl === el
    ) {
      return;
    }
    clearQuickOpenTimer();
    clearQuickCloseTimer();
    quickPendingElRef.current = el;
    quickPendingKeyRef.current = key;
    quickOpenTimerRef.current = window.setTimeout(() => {
      quickOpenTimerRef.current = null;
      quickPendingElRef.current = null;
      quickPendingKeyRef.current = null;
      if (!el.isConnected) return;
      if (hasModalDialogOpen()) return;
      const current = quickMenuRef.current;
      if (current?.variant === "context") return;
      if (
        current?.variant === "bubble" &&
        current.zoneKey === key &&
        current.triggerEl === el
      ) {
        return;
      }
      openBubbleNow(zone, el, triggerKind, source, "none");
    }, QUICK_OPEN_DELAY);
  }

  function scheduleQuickHoverClose() {
    clearQuickCloseTimer();
    quickCloseTimerRef.current = window.setTimeout(() => {
      quickCloseTimerRef.current = null;
      const current = quickMenuRef.current;
      if (!current || current.variant !== "bubble" || current.source !== "hover") {
        return;
      }
      const menuEl = document.getElementById(QUICK_MENU_ID);
      const active = document.activeElement;
      if (
        active instanceof Node &&
        (menuEl?.contains(active) || current.triggerEl.contains(active))
      ) {
        return;
      }
      closeQuickMenu("hover-leave", false);
    }, QUICK_CLOSE_GRACE);
  }

  function handleNamePointerEnter(
    zone: DirectoryZone,
    event: ReactPointerEvent<HTMLButtonElement>,
  ) {
    if (event.pointerType === "touch") return;
    clearQuickCloseTimer();
    const el = event.currentTarget;
    const source = document.activeElement === el ? "focus" : "hover";
    scheduleQuickOpen(zone, el, "name", source);
  }

  function handleNamePointerLeave(event: ReactPointerEvent<HTMLButtonElement>) {
    const el = event.currentTarget;
    if (quickPendingElRef.current === el) clearQuickOpenTimer();
    const current = quickMenuRef.current;
    if (
      current?.variant === "bubble" &&
      current.source === "hover" &&
      current.triggerEl === el
    ) {
      scheduleQuickHoverClose();
    }
  }

  function handleNameFocus(
    zone: DirectoryZone,
    event: ReactFocusEvent<HTMLButtonElement>,
  ) {
    const el = event.currentTarget;
    if (suppressFocusOpenRef.current === el) return;
    if (!el.matches(":focus-visible")) return;
    scheduleQuickOpen(zone, el, "name", "focus");
  }

  function handleNameBlur(event: ReactFocusEvent<HTMLButtonElement>) {
    const el = event.currentTarget;
    if (quickPendingElRef.current === el) clearQuickOpenTimer();
    if (suppressFocusOpenRef.current === el) {
      suppressFocusOpenRef.current = null;
    }
  }

  function handleNameKeyDown(
    zone: DirectoryZone,
    event: ReactKeyboardEvent<HTMLButtonElement>,
  ) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    event.stopPropagation();
    suppressFocusOpenRef.current = null;
    const el = event.currentTarget;
    const key = selectionKeyFor(zone, allScope);
    const edge = event.key === "ArrowDown" ? "first" : "last";
    const current = quickMenuRef.current;
    if (
      current?.variant === "bubble" &&
      current.zoneKey === key &&
      current.triggerEl === el
    ) {
      if (!focusRowActionEdge(QUICK_MENU_ID, edge)) {
        openBubbleNow(zone, el, "name", "focus", edge);
      }
      return;
    }
    openBubbleNow(zone, el, "name", "focus", edge);
  }

  function handleQuickTriggerClick(
    zone: DirectoryZone,
    event: ReactMouseEvent<HTMLButtonElement>,
  ) {
    event.stopPropagation();
    const el = event.currentTarget;
    clearQuickOpenTimer();
    const current = quickMenuRef.current;
    if (current?.variant === "bubble" && current.triggerEl === el) {
      closeQuickMenu("toggle", false);
      return;
    }
    suppressFocusOpenRef.current = null;
    openBubbleNow(zone, el, "button", "button", "none");
  }

  function handleQuickTriggerKeyDown(
    zone: DirectoryZone,
    event: ReactKeyboardEvent<HTMLButtonElement>,
  ) {
    const isOpenKey = event.key === "Enter" || event.key === " ";
    const isArrow = event.key === "ArrowDown" || event.key === "ArrowUp";
    if (!isOpenKey && !isArrow) return;
    event.preventDefault();
    event.stopPropagation();
    const el = event.currentTarget;
    suppressFocusOpenRef.current = null;
    const current = quickMenuRef.current;
    const same =
      current?.variant === "bubble" && current.triggerEl === el;
    if (isOpenKey) {
      if (same) closeQuickMenu("toggle", false);
      else openBubbleNow(zone, el, "button", "button", "first");
      return;
    }
    const edge = event.key === "ArrowDown" ? "first" : "last";
    if (same) {
      if (!focusRowActionEdge(QUICK_MENU_ID, edge)) {
        openBubbleNow(zone, el, "button", "button", edge);
      }
      return;
    }
    openBubbleNow(zone, el, "button", "button", edge);
  }

  function handleQuickMenuClose(
    reason: RowActionCloseReason,
    restoreFocus: boolean,
  ) {
    closeQuickMenu(reason, restoreFocus);
  }

  function handleQuickMenuSelect(item: RowActionItem) {
    closeQuickMenu("select", true);
    item.onClick?.();
  }

  function handleQuickMenuPointerEnter() {
    clearQuickCloseTimer();
    clearQuickOpenTimer();
  }

  function handleQuickMenuPointerLeave() {
    const current = quickMenuRef.current;
    if (current?.variant === "bubble" && current.source === "hover") {
      scheduleQuickHoverClose();
    }
  }

  function handleZoneContextMenu(
    event: ReactMouseEvent<HTMLElement>,
    zone: DirectoryZone,
  ) {
    if (event.defaultPrevented) return;
    const target = event.target;
    if (target instanceof Element && target.closest(QUICK_CONTEXT_EXCLUDE)) {
      return;
    }
    if (hasTextSelection()) return;
    if (hasModalDialogOpen()) return;
    const items = buildZoneActions(zone);
    if (!items.some((item) => !item.disabled)) return;
    event.preventDefault();
    const rowEl = event.currentTarget;
    const active = document.activeElement;
    const returnEl =
      active instanceof HTMLElement && rowEl.contains(active) ? active : rowEl;
    suppressFocusOpenRef.current = null;
    clearQuickOpenTimer();
    showQuickMenu({
      zoneKey: selectionKeyFor(zone, allScope),
      zone,
      variant: "context",
      source: "context-pointer",
      triggerKind: "item",
      triggerEl: rowEl,
      anchorEl: null,
      returnEl,
      point: { x: event.clientX, y: event.clientY },
      focusMode: "container",
    });
  }

  function handleZoneItemKeyDown(
    event: ReactKeyboardEvent<HTMLElement>,
    zone: DirectoryZone,
  ) {
    if (
      event.key !== "ContextMenu" &&
      !(event.shiftKey && event.key === "F10")
    ) {
      return;
    }
    const target = event.target;
    if (target instanceof Element && target.closest("textarea, [contenteditable='true']")) {
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      target.type !== "checkbox" &&
      target.type !== "radio"
    ) {
      return;
    }
    if (hasModalDialogOpen()) return;
    const items = buildZoneActions(zone);
    if (!items.some((item) => !item.disabled)) return;
    event.preventDefault();
    event.stopPropagation();
    const rowEl = event.currentTarget;
    const focused =
      target instanceof HTMLElement && rowEl.contains(target) ? target : rowEl;
    const rect = focused.getBoundingClientRect();
    const viewportWidth = document.documentElement.clientWidth || window.innerWidth;
    const viewportHeight = window.innerHeight;
    suppressFocusOpenRef.current = null;
    clearQuickOpenTimer();
    showQuickMenu({
      zoneKey: selectionKeyFor(zone, allScope),
      zone,
      variant: "context",
      source: "context-keyboard",
      triggerKind: "item",
      triggerEl: focused,
      anchorEl: null,
      returnEl: focused,
      point: {
        x: Math.max(10, Math.min(rect.left + 20, viewportWidth - 258)),
        y: Math.max(10, Math.min(rect.bottom + 4, viewportHeight - 10)),
      },
      focusMode: "first",
    });
  }

  function handleViewModeChange(mode: ListViewMode) {
    closeQuickMenu("replace", false);
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    setViewMode(mode);
    setMoreOpen(false);
    setSearchPanelOpen(false);
    setDisplayOpen(false);
    conditionFilter.closePanel("outside");
  }

  function handleInlineSelectionOpenChange(next: boolean) {
    if (next) {
      closeQuickMenu("replace", false);
      setMoreOpen(false);
      setSearchPanelOpen(false);
      setDisplayOpen(false);
      conditionFilter.closePanel("outside");
      setMoreSelectionOpen(false);
    }
    setInlineSelectionOpen(next);
  }

  function handleDisplayOpenChange(next: boolean) {
    if (next) {
      setInlineSelectionOpen(false);
      setMoreSelectionOpen(false);
      conditionFilter.closePanel("outside");
    }
    setDisplayOpen(next);
  }

  function handleConditionTriggerClick() {
    if (conditionFilter.open) {
      conditionFilter.closePanel("close");
      return;
    }
    setInlineSelectionOpen(false);
    setMoreSelectionOpen(false);
    setDisplayOpen(false);
    openConditionPanel();
  }

  function openZoneSummary(zone: DirectoryZone, trigger: HTMLElement | null) {
    closeQuickMenu("replace", false);
    const key = selectionKeyFor(zone, allScope);
    summaryReturnRef.current =
      trigger ?? findCurrentZoneNameButton(key) ?? null;
    summaryRestoreFocusRef.current = true;
    setSummaryKey(key);
    setSummaryZone(zone);
    setSummaryOpen(true);
  }

  function closeZoneSummary(reason?: SideSummaryCloseReason) {
    // 宽屏点外关闭保持实际点击目标焦点；窄屏模态遮罩、Esc 与关闭按钮关闭后回焦触发元素。
    summaryRestoreFocusRef.current = reason !== "outside" || isNarrow;
    setSummaryOpen(false);
  }

  function findCurrentZoneNameButton(key: string): HTMLButtonElement | null {
    const zone = pagedZones.find(
      (item) => selectionKeyFor(item, allScope) === key,
    );
    if (!zone) return null;
    const holders = Array.from(
      document.querySelectorAll<HTMLElement>("[data-zone-row], [data-zone-card]"),
    );
    const holder = holders.find(
      (node) =>
        (node.getAttribute("data-zone-row") === zone.name ||
          node.getAttribute("data-zone-card") === zone.name) &&
        node.getAttribute("data-zone-account") === zone.account,
    );
    return (
      holder?.querySelector<HTMLButtonElement>(".zone-name-button") ?? null
    );
  }

  function handleSummaryExited() {
    const key = summaryKey;
    const stored = summaryReturnRef.current;
    const restoreFocus = summaryRestoreFocusRef.current;
    summaryRestoreFocusRef.current = true;
    summaryReturnRef.current = null;
    setSummaryOpen(false);
    setSummaryKey(null);
    setSummaryZone(null);
    if (!restoreFocus) return;
    window.requestAnimationFrame(() => {
      const fallback = key ? findCurrentZoneNameButton(key) : null;
      const target =
        stored && stored.isConnected && stored.getClientRects().length > 0
          ? stored
          : fallback;
      if (
        target &&
        target.isConnected &&
        target.getClientRects().length > 0
      ) {
        suppressFocusOpenRef.current = target;
        target.focus({ preventScroll: true });
      }
    });
  }

  function handleZoneItemClick(
    event: ReactMouseEvent<HTMLElement>,
    zone: DirectoryZone,
  ) {
    if (isInteractiveZoneTarget(event.target) || hasTextSelection()) return;
    const nameButton =
      event.currentTarget.querySelector<HTMLButtonElement>(
        ".zone-name-button",
      );
    openZoneSummary(zone, nameButton);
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
    commitSelection((current) =>
      toggleSelection(
        current,
        items.map((item) => selectionKeyFor(item, allScope)),
      ),
    );
  }

  function toggleFilteredSelection() {
    if (selectionLockedReason) return;
    commitSelection((current) =>
      toggleSelection(current, filteredSelectionIds),
    );
    setBatchFailed([]);
  }

  function invertPageSelection() {
    if (selectionLockedReason) return;
    commitSelection((current) =>
      invertSelection(
        current,
        pagedZones.map((zone) => selectionKeyFor(zone, allScope)),
      ),
    );
    setBatchFailed([]);
  }

  function invertFilteredSelection() {
    if (selectionLockedReason) return;
    commitSelection((current) =>
      invertSelection(current, filteredSelectionIds),
    );
    setBatchFailed([]);
  }

  function onlyFilteredSelection() {
    if (selectionLockedReason) return;
    commitSelection(() => replaceSelection(filteredSelectionIds));
    setBatchFailed([]);
  }

  function clearSelection() {
    commitSelection((current) => (current.size ? new Set() : current));
    setSelectedOnly(false);
    setBatchFailed([]);
  }

  function resetSelectionForFilterChange() {
    // 筛选/搜索只改变 F 与筛选内外计数，不清空或改写已选集合 S。
    setPage(1);
    setBatchFailed([]);
  }

  function handleFilterChange(value: string) {
    setFilter(value);
    resetSelectionForFilterChange();
  }

  function handleStatusChange(value: string) {
    const nextStatus: ZoneStatusFilterValue =
      value === "all" || isZoneStatusFilterValue(value) ? value : "all";
    if (nextStatus === status) return;
    setConditions(withZoneStatusCondition(normalizedConditions, nextStatus));
    resetSelectionForFilterChange();
  }

  function clearAllFilters() {
    const clearsAppliedFilter = filter.trim() !== "" || conditionCount > 0;
    setFilter("");
    setConditions(EMPTY_ZONE_CONDITION_STATE);
    setSelectedOnly(false);
    if (clearsAppliedFilter) {
      resetSelectionForFilterChange();
    } else {
      setPage(1);
    }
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

  async function copyZoneId(zone: DirectoryZone) {
    if (!zone.id) {
      onNotify("该域名缺少 Zone ID");
      return;
    }
    const ok = await copyText(zone.id);
    onNotify(
      ok ? `已复制 ${zone.name} 的 Zone ID` : "复制失败，请手动选择",
    );
  }

  async function copyDomainName(zone: DirectoryZone) {
    const ok = await copyText(zone.name);
    onNotify(ok ? `已复制域名 ${zone.name}` : "复制失败，请手动选择");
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

  function zoneNameButton(
    zone: DirectoryZone,
    key: string,
    inspected: boolean,
  ) {
    const bubbleOpen =
      quickMenu?.variant === "bubble" &&
      quickMenu.zoneKey === key &&
      quickMenu.triggerKind === "name";
    return (
      <button
        type="button"
        className="zone-name-button zone-domain-name"
        title={zone.name}
        aria-haspopup="dialog"
        aria-expanded={inspected || undefined}
        aria-controls={bubbleOpen ? QUICK_MENU_ID : undefined}
        onPointerEnter={(event) => handleNamePointerEnter(zone, event)}
        onPointerLeave={handleNamePointerLeave}
        onFocus={(event) => handleNameFocus(zone, event)}
        onBlur={handleNameBlur}
        onKeyDown={(event) => handleNameKeyDown(zone, event)}
        onClick={(event) => {
          event.stopPropagation();
          openZoneSummary(zone, event.currentTarget);
        }}
      >
        {zone.name}
      </button>
    );
  }

  function quickTrigger(zone: DirectoryZone, key: string) {
    const expanded =
      quickMenu?.variant === "bubble" &&
      quickMenu.zoneKey === key &&
      quickMenu.triggerKind === "button";
    return (
      <button
        type="button"
        className="row-quick-trigger"
        aria-label={`操作 ${zone.name}`}
        title="操作"
        aria-haspopup="menu"
        aria-expanded={expanded}
        aria-controls={expanded ? QUICK_MENU_ID : undefined}
        data-zone-quick-trigger={zone.name}
        onClick={(event) => handleQuickTriggerClick(zone, event)}
        onKeyDown={(event) => handleQuickTriggerKeyDown(zone, event)}
      >
        <MoreHorizontal size={16} aria-hidden="true" />
      </button>
    );
  }

  function zoneSyncTimeContent(zone: DirectoryZone): ReactNode {
    const value = (zone.syncedAt ?? "").trim();
    if (!value) return <span className="zone-muted">—</span>;
    const relative = formatSyncRelativeTime(value, nowMs);
    const exact = formatSummaryDateTime(value) || value;
    return (
      <time
        className="zone-sync-time"
        dateTime={value}
        title={`同步时间：${exact}`}
        aria-label={`同步时间：${relative}（${exact}）`}
      >
        {relative}
      </time>
    );
  }

  function zoneColumnContent(zone: DirectoryZone, key: SortKey): ReactNode {
    switch (key) {
      case "name":
        return zone.name;
      case "account":
        return (
          <span className="zone-account-name" title={zone.account}>
            {zone.account}
          </span>
        );
      case "status":
        return (
          <span className={`status-badge ${zone.status}`} title={zone.status}>
            {zoneListStatusLabel(zone.status)}
          </span>
        );
      case "syncedAt":
        return zoneSyncTimeContent(zone);
      case "id":
        return (
          <code className="zone-id" title={zone.id || undefined}>
            {zone.id || "—"}
          </code>
        );
      case "nameservers":
        return nameservers(zone);
    }
  }

  function buildSummaryFields(zone: DirectoryZone): SideDrawerField[] {
    const fields: SideDrawerField[] = [
      { key: "name", label: "域名", content: zone.name, mono: true },
      { key: "account", label: "账号", content: zone.account, mono: true },
      {
        key: "status",
        label: "状态",
        content: (
          <span className={`status-badge ${zone.status}`} title={zone.status}>
            {zoneListStatusLabel(zone.status)}
          </span>
        ),
      },
      {
        key: "syncedAt",
        label: "同步时间",
        content: zone.syncedAt ? (
          <span className="zone-sync-time">
            <time dateTime={zone.syncedAt}>
              {formatSyncRelativeTime(zone.syncedAt, nowMs)}
            </time>
            <span className="zone-muted">
              {" "}
              · {formatSummaryDateTime(zone.syncedAt) || zone.syncedAt}
            </span>
          </span>
        ) : (
          <span className="zone-muted">—</span>
        ),
      },
      {
        key: "rawStatus",
        label: "原始状态",
        content: zone.status || "—",
        mono: true,
      },
      {
        key: "zoneId",
        label: "Zone ID",
        content: zone.id || "—",
        mono: true,
      },
      {
        key: "nameservers",
        label: "Nameservers",
        content: zone.nameservers?.length ? (
          nameservers(zone)
        ) : (
          <span className="zone-muted">—</span>
        ),
      },
    ];
    const pushText = (
      key: string,
      label: string,
      value: string | undefined,
      mono = false,
    ) => {
      const text = (value ?? "").trim();
      if (!text) return;
      fields.push({ key, label, content: text, mono });
    };
    pushText("cfAccountName", "Cloudflare 账号", zone.cfAccountName);
    pushText("cfAccountId", "Cloudflare 账号 ID", zone.cfAccountId, true);
    pushText("planName", "套餐", zone.planName);
    pushText("zoneType", "类型", zone.zoneType, true);
    if (zone.paused !== undefined && zone.paused !== null) {
      fields.push({
        key: "paused",
        label: "暂停",
        content: zone.paused ? "已暂停" : "未暂停",
      });
    }
    pushText(
      "developmentMode",
      "开发模式",
      developmentModeLabel(zone.developmentMode),
    );
    pushText("createdOn", "创建时间", formatSummaryDateTime(zone.createdOn));
    pushText(
      "activatedOn",
      "激活时间",
      formatSummaryDateTime(zone.activatedOn),
    );
    pushText(
      "modifiedOn",
      "修改时间",
      formatSummaryDateTime(zone.modifiedOn),
    );
    if (zone.originalNameServers?.length) {
      fields.push({
        key: "originalNameServers",
        label: "原始 Nameservers",
        content: (
          <span className="zone-ns-list">
            {zone.originalNameServers.map((ns) => (
              <code key={ns} title={ns}>
                {ns}
              </code>
            ))}
          </span>
        ),
      });
    }
    return fields;
  }

  function buildZoneActions(zone: DirectoryZone): RowActionItem[] {
    const key = selectionKeyFor(zone, allScope);
    const activationBusy = activating === key;
    const zoneMeta = {
      status: zone.status,
      zoneId: zone.id,
      nameservers: zone.nameservers,
    };
    const actions: RowActionItem[] = [
      {
        key: "detail",
        label: "详情",
        icon: <ArrowUpRight size={14} aria-hidden="true" />,
        to: zoneDetailPath(zone.account, zone.name),
        state: {
          zoneMeta,
          zonesView: viewSnapshot,
        } satisfies ZoneDetailRouteState,
        primary: true,
        ariaLabel: `详情：${zone.account} / ${zone.name}`,
        title: "打开域名详情",
        data: { "data-open-zone-detail": zone.name },
      },
      {
        key: "email",
        label: "邮箱",
        icon: <Mail size={14} aria-hidden="true" />,
        to: zoneDetailPath(zone.account, zone.name),
        state: {
          zoneMeta,
          zonesView: viewSnapshot,
          openEmail: true,
        } satisfies ZoneDetailRouteState,
        ariaLabel: `邮箱：${zone.account} / ${zone.name}`,
        title: "打开邮箱设置",
        data: { "data-open-zone-email": zone.name },
      },
      {
        key: "copy-domain",
        label: "复制域名",
        icon: <Copy size={14} aria-hidden="true" />,
        onClick: () => void copyDomainName(zone),
        title: "复制该域名",
        data: { "data-copy-domain": zone.name },
      },
      {
        key: "copy-ns",
        label: "复制 NS",
        icon: <Copy size={14} aria-hidden="true" />,
        onClick: () => void copyNameservers(zone),
        disabled: !zone.nameservers?.length,
        disabledReason: "无 NS 信息",
        title: zone.nameservers?.length
          ? "复制该域名的全部 nameserver"
          : "该域名还没有 nameserver 信息",
      },
      {
        key: "copy-id",
        label: "复制 Zone ID",
        icon: <Copy size={14} aria-hidden="true" />,
        onClick: () => void copyZoneId(zone),
        disabled: !zone.id,
        disabledReason: "缺少 Zone ID",
        title: zone.id ? "复制 Zone ID" : "该域名缺少 Zone ID",
      },
    ];
    if (zone.status === "pending" || zone.status === "moved") {
      actions.push({
        key: "activate",
        label: activationBusy ? "催激活中…" : "催激活",
        icon: activationBusy ? (
          <Loader2 size={14} className="spin" aria-hidden="true" />
        ) : (
          <ShieldCheck size={14} aria-hidden="true" />
        ),
        onClick: () => void triggerActivation(zone),
        disabled: activationBusy || batchBusy,
        busy: activationBusy,
        disabledReason:
          !activationBusy && batchBusy ? "批量操作中" : undefined,
        title: activationBusy
          ? "正在请求催激活"
          : batchBusy
            ? "批量操作进行中"
            : "向 Cloudflare 请求催激活该域名",
      });
    }
    return actions;
  }

  const contextLoadingText =
    directoryInitialLoading && hasScopeReady
      ? "正在读取账号域名…"
      : "";

  const autoSyncIntervalMinutes =
    settingsQuery.data?.auto_sync_interval_minutes ?? 60;
  const scopeSyncFailedRows = (sync?.accounts ?? []).filter(
    (row) =>
      row.status === "error" && (allScope || row.account === scope),
  );
  const zoneNotices: ZoneNotice[] = [];
  if (syncQuery.error) {
    zoneNotices.push({
      id: "sync-query-error",
      tone: "error",
      title: "同步状态读取失败",
      description: messageOf(syncQuery.error),
    });
  }
  if (sync && !scopeSyncing) {
    if (sync.status === "failed") {
      const names = scopeSyncFailedRows.map((row) => row.account);
      zoneNotices.push({
        id: "sync-failed",
        tone: "error",
        title: "同步失败",
        description:
          sync.error ||
          (names.length
            ? `${names.slice(0, 3).join("、")}${names.length > 3 ? " 等" : ""} 读取失败，可重试失败账号`
            : "请展开同步详情后重试"),
      });
    } else if (sync.status === "partial" && scopeSyncFailedRows.length > 0) {
      const names = scopeSyncFailedRows.map((row) => row.account);
      const firstError = scopeSyncFailedRows[0]?.error || "";
      zoneNotices.push({
        id: "sync-partial",
        tone: "error",
        title: `部分账号同步失败（${scopeSyncFailedRows.length}）`,
        description: `${names.slice(0, 3).join("、")}${
          names.length > 3 ? " 等" : ""
        } 读取失败${firstError ? `：${firstError}` : ""}，可重试失败账号`,
      });
    } else if (
      sync.status === "cancelled" &&
      (allScope ||
        (sync.accounts ?? []).some((row) => row.account === scope))
    ) {
      zoneNotices.push({
        id: "sync-cancelled",
        tone: "warning",
        title: "上次同步已取消",
        description: "已完成的账号结果已保留，未完成账号可重新同步。",
      });
    }
  }
  const canSyncManually =
    hasScopeReady && !scopeSyncing && !startSync.isPending;
  const manualSyncLabel = allScope ? "同步全部" : "同步当前账号";
  const cacheSyncBusy = scopeSyncing || startSync.isPending;
  const cacheSyncDisabled = !hasScopeReady || refreshing;
  const cacheSyncTitle = cacheSyncBusy
    ? "正在同步…"
    : cacheSyncDisabled
      ? "正在读取目录…"
      : manualSyncLabel;
  if (missingCount > 0) {
    zoneNotices.push({
      id: "accounts-missing",
      tone: "warning",
      title: `${missingCount} 个账号尚未同步`,
      description: "这些账号还没有域名缓存，同步后可查看完整域名列表。",
      ...(canSyncManually
        ? {
            action: {
              label: manualSyncLabel,
              onClick: () => void refreshScope(),
            },
          }
        : {}),
    });
  }
  if (staleCount > 0) {
    zoneNotices.push({
      id: "accounts-stale",
      tone: "warning",
      title: `${staleCount} 个账号缓存待更新`,
      description: `上次更新 ${formatCacheTime(lastSyncAt ?? "")}；${
        manualMode
          ? "自动拉取已关闭，请手动同步更新。"
          : "自动拉取已开启，过期账号会在访问时后台同步。"
      }`,
      ...(manualMode && canSyncManually
        ? {
            action: {
              label: manualSyncLabel,
              onClick: () => void refreshScope(),
            },
          }
        : {}),
    });
  }
  if (pending > 0) {
    zoneNotices.push({
      id: "zones-pending",
      tone: "info",
      title: `${pending} 个域名待激活`,
      description: "等待 NS 生效；点击上方“待激活”卡片可筛选后执行催激活检查。",
    });
  }
  if (moved > 0) {
    zoneNotices.push({
      id: "zones-moved",
      tone: "info",
      title: `${moved} 个域名待迁移`,
      description:
        "点击上方“待迁移”卡片可筛选，或从页头“工具”菜单扫描移除。",
    });
  }
  if (manualMode) {
    zoneNotices.push({
      id: "manual-mode",
      tone: "info",
      title: "自动拉取已关闭（严格手动）",
      description: `进入页面或切换范围不会访问 Cloudflare；可点击“${
        allScope ? "同步全部" : "同步当前账号"
      }”手动同步，或在域名列表勾选后用“刷新所选”更新。可在设置页开启自动拉取。`,
      action: { label: "前往设置", to: "/settings" },
    });
  } else if (autoSyncEnabled) {
    zoneNotices.push({
      id: "auto-mode",
      tone: "info",
      title: "自动拉取已开启",
      description: `缓存超过 ${autoSyncIntervalMinutes} 分钟或账号缺失时，访问页面会在后台同步过期账号。`,
      action: { label: "前往设置", to: "/settings" },
    });
  }

  const activeFilterChips: ActiveFilterChipItem[] = [
    ...(filter.trim()
      ? [
          {
            key: "search",
            layer: "search" as const,
            summary: `搜索 ${filter.trim()}`,
            display: `搜索：${filter.trim()}`,
            onRemove: () => handleFilterChange(""),
          },
        ]
      : []),
    ...(effectiveSelectedOnly
      ? [
          {
            key: "selected",
            layer: "selection" as const,
            summary: `仅看已选（${selected.size}）`,
            onRemove: () => setSelectedOnly(false),
          },
        ]
      : []),
  ];
  const showActiveFilterBar =
    hasActiveFilters &&
    hasScopeReady &&
    !zonesInitialLoading &&
    !zonesError &&
    zoneItems.length > 0;

  return (
    <div
      className="zones-page"
      data-zones-page
      data-view-mode={viewMode}
      style={pageStyle}
    >
      <header className="page-head zones-head">
        <div className="zones-head-main">
          <div className="page-head-copy">
            <div className="eyebrow">DOMAINS</div>
            <h1>域名管理</h1>
            <p className="page-sub">
              统一查看全部账号或单个账号的 zone；这里只创建域名，不写 DNS 记录，也不修改注册商 NS。
            </p>
          </div>
          <div className="page-actions">
            <ZonesToolsMenu
              onFind={() => setFindDialogOpen(true)}
              onListRemoval={() => setListDialogOpen(true)}
              onMovedRemoval={() => setMovedDialogOpen(true)}
            />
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
              className="button primary"
              onClick={onAddZone}
              data-add-zone
            >
              <Plus size={15} aria-hidden="true" />
              添加域名
            </button>
          </div>
        </div>
      </header>

      <section
        className="zones-overview"
        data-zones-overview
        data-zones-auto-sync={
          manualMode ? "off" : autoSyncEnabled ? "on" : undefined
        }
        data-directory-manual-mode={manualMode ? "" : undefined}
        aria-label="域名目录概览"
        aria-busy={zonesInitialLoading || undefined}
      >
        <div className="zones-overview-head">
          <div className="zones-overview-scope">
            <strong className="context-zone">{scopeLabel}</strong>
            {allScope && accounts.length > 0 && (
              <span className="context-meta">{accounts.length} 个账号</span>
            )}
            {zonesInitialLoading ? (
              <span className="context-meta">
                {contextLoadingText || "正在读取账号域名…"}
              </span>
            ) : zonesError ? (
              <span className="context-meta">目录读取失败</span>
            ) : null}
            {!hasScopeReady ? (
              <span className="zones-count">未选择账号</span>
            ) : zonesInitialLoading ? (
              <span className="zones-count">读取中…</span>
            ) : !zonesError && hasActiveFilters ? (
              <span className="zones-count">
                筛选 {filtered.length}/{zoneItems.length}
              </span>
            ) : null}
          </div>
          <div className="zones-overview-actions">
            {refreshingWithData && (
              <span className="refresh-note inline-loading" role="status">
                <Loader2 size={12} className="spin" aria-hidden="true" />{" "}
                刷新中…
              </span>
            )}
            <ZoneNoticesBell notices={zoneNotices} />
          </div>
        </div>

        {zonesInitialLoading ? (
          <div className="zones-kpi-grid" aria-hidden="true">
            {Array.from({ length: 4 }).map((_, index) => (
              <div className="zones-kpi-card is-skeleton" key={index}>
                <div className="zones-kpi-card-head">
                  <span className="skeleton-line skeleton-w-45" />
                  <span className="skeleton-line zones-kpi-skeleton-icon" />
                </div>
                <span className="skeleton-line zones-kpi-skeleton-value" />
                <span className="skeleton-line skeleton-w-65" />
                <span className="skeleton-line zones-kpi-skeleton-foot" />
              </div>
            ))}
          </div>
        ) : zonesError || !hasScopeReady ? null : (
          <div
            className="zones-kpi-grid"
            role="group"
            aria-label="域名概览指标"
          >
            <button
              type="button"
              className={`zones-kpi-card is-filter${
                status === "all" ? " is-active" : ""
              }`}
              data-zones-kpi-card="all"
              aria-pressed={status === "all"}
              title="筛选全部状态的域名"
              onClick={() => handleStatusChange("all")}
            >
              <span className="zones-kpi-card-head">
                <span className="zones-kpi-card-label">全部域名</span>
                <span className="zones-kpi-card-icon">
                  <Globe2 size={15} aria-hidden="true" />
                </span>
              </span>
              <span className="zones-kpi-card-value">
                <strong data-zones-kpi-value="all">
                  {zoneItems.length}
                </strong>
                <small>个域名</small>
              </span>
              <span className="zones-kpi-card-sub">
                {actionableCount > 0
                  ? `已激活 ${activeCount} · 待处理 ${actionableCount}`
                  : `已激活 ${activeCount}`}
              </span>
              <span className="zones-kpi-card-foot">
                <span
                  className="zones-kpi-meter"
                  aria-hidden="true"
                  title={`已激活 ${activeCount}，待激活 ${pending}，待迁移 ${moved}`}
                >
                  {zoneItems.length > 0 ? (
                    <>
                      {activeCount > 0 && (
                        <span
                          className="is-ok"
                          style={{ width: zoneShare(activeCount) }}
                        />
                      )}
                      {pending > 0 && (
                        <span
                          className="is-warning"
                          style={{ width: zoneShare(pending) }}
                        />
                      )}
                      {moved > 0 && (
                        <span
                          className="is-warning"
                          style={{ width: zoneShare(moved) }}
                        />
                      )}
                    </>
                  ) : null}
                </span>
              </span>
            </button>

            <button
              type="button"
              className={`zones-kpi-card is-filter${
                pending > 0 ? " is-warning" : ""
              }${status === "pending" ? " is-active" : ""}`}
              data-zones-kpi-card="pending"
              aria-pressed={status === "pending"}
              title="筛选待激活域名"
              onClick={() => handleStatusChange("pending")}
            >
              <span className="zones-kpi-card-head">
                <span className="zones-kpi-card-label">待激活</span>
                <span className="zones-kpi-card-icon">
                  <Clock size={15} aria-hidden="true" />
                </span>
              </span>
              <span className="zones-kpi-card-value">
                <strong data-zones-kpi-value="pending">{pending}</strong>
              </span>
              <span className="zones-kpi-card-sub">
                {pending > 0 ? "等待 NS 生效" : "当前无待激活域名"}
              </span>
              <span
                className={`zones-kpi-card-foot${
                  pending > 0 ? " is-warning" : ""
                }`}
              >
                <span
                  className={`zones-kpi-dot${
                    pending > 0 ? " is-warning" : ""
                  }`}
                  aria-hidden="true"
                />
                {pending > 0 ? "可筛选后催激活" : "暂无待处理"}
              </span>
            </button>

            <button
              type="button"
              className={`zones-kpi-card is-filter${
                moved > 0 ? " is-warning" : ""
              }${status === "moved" ? " is-active" : ""}`}
              data-zones-kpi-card="moved"
              aria-pressed={status === "moved"}
              title="筛选待迁移域名"
              onClick={() => handleStatusChange("moved")}
            >
              <span className="zones-kpi-card-head">
                <span className="zones-kpi-card-label">待迁移</span>
                <span className="zones-kpi-card-icon">
                  <ArrowRightLeft size={15} aria-hidden="true" />
                </span>
              </span>
              <span className="zones-kpi-card-value">
                <strong data-zones-kpi-value="moved">{moved}</strong>
              </span>
              <span className="zones-kpi-card-sub">
                {moved > 0 ? "已迁移，等待处理" : "当前无待迁移域名"}
              </span>
              <span
                className={`zones-kpi-card-foot${
                  moved > 0 ? " is-warning" : ""
                }`}
              >
                <span
                  className={`zones-kpi-dot${
                    moved > 0 ? " is-warning" : ""
                  }`}
                  aria-hidden="true"
                />
                {moved > 0 ? "可筛选或扫描移除" : "暂无待处理"}
              </span>
            </button>

            <div
              className="zones-kpi-card is-sync"
              data-zones-kpi-card="cache"
              data-zones-cache-state={cacheState}
            >
              <span className="zones-kpi-card-head">
                <span className="zones-kpi-card-label">缓存与同步</span>
                <button
                  type="button"
                  className="zones-kpi-card-icon is-accent zones-kpi-sync-trigger"
                  onClick={() => void refreshScope()}
                  disabled={cacheSyncDisabled}
                  aria-label={manualSyncLabel}
                  aria-busy={cacheSyncBusy || undefined}
                  title={cacheSyncTitle}
                  data-zones-cache-sync
                >
                  <RefreshCw
                    size={15}
                    className={cacheSyncBusy ? "spin" : undefined}
                    aria-hidden="true"
                  />
                </button>
              </span>
              <span className="zones-kpi-card-value">
                <strong data-zones-kpi-value="cache">
                  {totalAccounts > 0
                    ? `${cachedCount}/${totalAccounts}`
                    : "—"}
                </strong>
                {totalAccounts > 0 && <small>个账号</small>}
              </span>
              <span className="zones-kpi-card-sub">
                {lastSyncAt ? `更新于 ${formatCacheTime(lastSyncAt)}` : "尚未同步"}
              </span>
              <span className="zones-kpi-foot-stack">
                <span
                  className="zones-kpi-meter"
                  aria-hidden="true"
                  title={`新鲜 ${freshCount}，待更新 ${staleCount}，未同步 ${missingCount}`}
                >
                  {freshCount > 0 && (
                    <span
                      className="is-ok"
                      style={{ width: accountShare(freshCount) }}
                    />
                  )}
                  {staleCount > 0 && (
                    <span
                      className="is-warning"
                      style={{ width: accountShare(staleCount) }}
                    />
                  )}
                </span>
                <span
                  className={`zones-kpi-card-foot ${cacheFoot.tone}`.trim()}
                >
                  {scopeSyncing ? (
                    <Loader2 size={11} className="spin" aria-hidden="true" />
                  ) : (
                    <span
                      className={`zones-kpi-dot${
                        cacheState === "fresh"
                          ? " is-ok"
                          : cacheState === "stale" || cacheState === "missing"
                            ? " is-warning"
                            : ""
                      }`}
                      aria-hidden="true"
                    />
                  )}
                  {cacheFoot.text}
                </span>
              </span>
            </div>
          </div>
        )}
      </section>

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
        <div
          ref={toolbarRef}
          className={`zones-toolbar zones-toolbar-single${
            isNarrow ? " zones-toolbar-narrow" : ""
          }`}
          data-toolbar-tier={effectiveToolbarTier}
        >
          <div
            className="zones-account"
            data-account-scope
            data-account-scope-value={scope}
          >
            <ZoneAccountScopePicker
              value={scope}
              options={accountScopeOptions}
              disabled={accountsQuery.isPending || accounts.length === 0}
              onChange={setScope}
            />
          </div>
          {isNarrow ? (
            <button
              ref={searchTriggerRef}
              type="button"
              className="button ghost zones-search-trigger"
              aria-label={
                filter ? "搜索域名，已有搜索条件" : "搜索域名"
              }
              aria-haspopup="dialog"
              aria-expanded={searchPanelOpen}
              aria-controls={
                searchPanelOpen ? ZONES_SEARCH_SHEET_ID : undefined
              }
              title={
                filter ? `搜索域名（当前：${filter}）` : "搜索域名"
              }
              data-active={filter ? "true" : undefined}
              data-zones-search-trigger
              onClick={() => {
                if (searchPanelOpen) {
                  setSearchPanelOpen(false);
                  return;
                }
                setMoreOpen(false);
                setInlineSelectionOpen(false);
                setMoreSelectionOpen(false);
                setSearchPanelOpen(true);
              }}
            >
              <Search size={15} aria-hidden="true" />
            </button>
          ) : (
            <label className="zones-search">
              <span className="sr-only">搜索域名</span>
              <span className="zones-search-input">
                <Search size={14} aria-hidden="true" />
                <input
                  value={filter}
                  onChange={(event) =>
                    handleFilterChange(event.target.value)
                  }
                  placeholder={
                    zonesInitialLoading ? "正在读取域名…" : "过滤域名"
                  }
                  aria-label="过滤域名"
                  autoComplete="off"
                  spellCheck={false}
                  disabled={!hasScopeReady || zonesInitialLoading}
                />
                {filter ? (
                  <button
                    type="button"
                    className="zones-search-clear"
                    aria-label="清除搜索"
                    title="清除搜索"
                    onClick={() => handleFilterChange("")}
                  >
                    <X size={13} aria-hidden="true" />
                  </button>
                ) : null}
              </span>
            </label>
          )}
          {showInlineToolbarActions ? (
            <>
              <FilterConditionsTrigger
                buttonRef={conditionFilter.triggerRef}
                open={conditionFilter.open}
                count={conditionCount}
                onClick={handleConditionTriggerClick}
                className="button ghost zones-toolbar-action toolbar-inline-action"
                disabled={!hasScopeReady || zonesInitialLoading}
              />
              <TableDisplayControl
                prefs={prefs}
                columns={columnSpecs}
                optionalColumns={optionalColumns}
                fit={fit}
                fitUnavailableReason={columnFitUnavailableReason}
                className="button ghost zones-toolbar-action toolbar-inline-action"
                open={displayOpen}
                onOpenChange={handleDisplayOpenChange}
              />
              <SelectionScopeControl
                summary={selectionSummary}
                actions={selectionScopeActions}
                open={inlineSelectionOpen}
                onOpenChange={handleInlineSelectionOpenChange}
                className="button ghost zones-toolbar-action toolbar-inline-action"
              />
            </>
          ) : null}
          {showInlineViewSwitch ? (
            <ViewModeToggle
              value={viewMode}
              onChange={handleViewModeChange}
              className="toolbar-inline-view-switch"
            />
          ) : null}
          {morePlan.inlineItem ? (
            <ToolbarInlineAction item={morePlan.inlineItem} />
          ) : null}
          <span className="zones-toolbar-spacer" />
          <ToolbarMoreSheet
            open={moreOpen}
            onOpenChange={setMoreOpen}
            showTrigger={morePlan.showMore}
            triggerRef={moreTriggerRef}
            title="更多操作"
            summary={moreSummary}
            onBeforeOpen={() => {
              setSearchPanelOpen(false);
              setDisplayOpen(false);
              setInlineSelectionOpen(false);
              setMoreSelectionOpen(false);
              conditionFilter.closePanel("outside");
            }}
            items={morePlan.moreItems}
          >
            {cardView ? (
              <CardListOptions
                sortValue={sortKey ? rawSort : ""}
                sortOptions={sortOptions}
                onSortChange={(value) => {
                  setSort(value);
                  setMoreOpen(false);
                }}
                cardDisplayMode={cardDisplayMode}
                onCardDisplayModeChange={(mode) => {
                  setCardDisplayMode(mode);
                  setMoreOpen(false);
                }}
              />
            ) : null}
            {!showInlineViewSwitch ? (
              <div className="toolbar-sheet-section">
                <span className="toolbar-sheet-section-label">
                  列表视图
                </span>
                <ViewModeToggle
                  value={viewMode}
                  onChange={handleViewModeChange}
                  className="toolbar-sheet-view-switch"
                />
              </div>
            ) : null}
          </ToolbarMoreSheet>
          {!showInlineToolbarActions ? (
            <>
              <TableDisplayControl
                prefs={prefs}
                columns={columnSpecs}
                optionalColumns={optionalColumns}
                fit={fit}
                fitUnavailableReason={columnFitUnavailableReason}
                open={displayOpen}
                onOpenChange={setDisplayOpen}
                anchorRef={moreTriggerRef}
                hideTrigger
              />
              <SelectionScopeControl
                summary={selectionSummary}
                actions={selectionScopeActions}
                open={moreSelectionOpen}
                onOpenChange={setMoreSelectionOpen}
                anchorRef={moreTriggerRef}
                restoreFocusRef={moreTriggerRef}
                hideTrigger
              />
            </>
          ) : null}
        </div>
        {isNarrow && searchPanelOpen ? (
          <BottomSheetDialog
            id={ZONES_SEARCH_SHEET_ID}
            title="搜索域名"
            closeLabel="关闭搜索"
            className="zones-search-sheet"
            initialFocusRef={searchInputRef}
            onClose={() => setSearchPanelOpen(false)}
            footer={
              <>
                <button
                  type="button"
                  className="button ghost"
                  disabled={!filter}
                  onClick={() => {
                    handleFilterChange("");
                    searchInputRef.current?.focus();
                  }}
                >
                  清除搜索
                </button>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => setSearchPanelOpen(false)}
                >
                  完成
                </button>
              </>
            }
          >
            <p className="toolbar-sheet-hint">
              输入域名关键字，结果会随输入即时更新并保留为搜索条件。
            </p>
            <label className="zones-search zones-search-sheet-field">
              <span className="sr-only">搜索域名</span>
              <span className="zones-search-input">
                <Search size={14} aria-hidden="true" />
                <input
                  ref={searchInputRef}
                  type="search"
                  value={filter}
                  onChange={(event) =>
                    handleFilterChange(event.target.value)
                  }
                  placeholder="过滤域名"
                  aria-label="过滤域名"
                  autoComplete="off"
                  spellCheck={false}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter") return;
                    event.preventDefault();
                    setSearchPanelOpen(false);
                  }}
                />
                {filter ? (
                  <button
                    type="button"
                    className="zones-search-clear"
                    aria-label="清除搜索"
                    title="清除搜索"
                    onClick={() => {
                      handleFilterChange("");
                      searchInputRef.current?.focus();
                    }}
                  >
                    <X size={13} aria-hidden="true" />
                  </button>
                ) : null}
              </span>
            </label>
          </BottomSheetDialog>
        ) : null}
        <span className="sr-only" role="status" aria-live="polite">
          {drag.liveMessage}
        </span>

        {showActiveFilterBar && (
          <ActiveFilterBar
            chips={activeFilterChips}
            summary={`筛选后 ${filtered.length} / 全部 ${zoneItems.length} 个域名`}
            onClearAll={clearAllFilters}
          >
            {conditionCount > 0 && (
              <FilterConditionChips
                state={conditions}
                spec={conditionSpec}
                onEdit={(index) => {
                  if (!showInlineToolbarActions) {
                    conditionFilter.triggerRef.current =
                      moreTriggerRef.current;
                  }
                  openConditionPanel(index);
                }}
                onRemove={conditionFilter.removeAt}
                onClearAll={conditionFilter.clearAll}
                showClearAll={false}
              />
            )}
          </ActiveFilterBar>
        )}

        {conditionFilter.open && (
          <FilterConditionsPanel
            anchorRef={conditionFilter.triggerRef}
            spec={conditionSpec}
            draft={conditionFilter.draft}
            appliedCount={conditionCount}
            focusConditionId={conditionFilter.focusConditionId}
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
          <ZonesLoadingSkeleton
            showAccount={allScope}
            viewMode={viewMode}
          />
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
            {hasActiveFilters && (
              <button
                type="button"
                className="button ghost"
                onClick={clearAllFilters}
                data-zones-clear-filters
              >
                <X size={15} aria-hidden="true" /> 清除全部筛选
              </button>
            )}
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
            {viewMode === "table" ? (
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
                  onAutoFitColumn={fit.fitColumn}
                  drag={drag}
                  selection={{
                    allSelected,
                    partiallySelected,
                    disabled: Boolean(pageSelectionDisabledReason),
                    disabledReason:
                      pageSelectionDisabledReason ?? undefined,
                    busy: batchBusy,
                    onToggleAll: () => toggleAll(pagedZones),
                    label: pageSelectionLabel,
                  }}
                />
                <tbody>
                  {pagedZones.map((zone) => {
                    const key = selectionKeyFor(zone, allScope);
                    const selectedRow = selected.has(key);
                    const inspected = summaryKey === key;
                    const quickOpen = quickMenu?.zoneKey === key;
                    return (
                      <tr
                        key={`${zone.account}:${zone.id || zone.name}`}
                        className={[
                          selectedRow ? "selected" : "",
                          exiting.has(key) ? "zone-row-exit" : "",
                          inspected ? "zone-row-active" : "",
                          quickOpen ? "zone-quick-open" : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                        tabIndex={-1}
                        data-zone-row={zone.name}
                        data-zone-account={zone.account}
                        data-zone-id={zone.id}
                        data-active={inspected ? "true" : undefined}
                        data-quick-open={quickOpen ? "true" : undefined}
                        onClick={(event) => handleZoneItemClick(event, zone)}
                        onContextMenu={(event) =>
                          handleZoneContextMenu(event, zone)
                        }
                        onKeyDown={(event) =>
                          handleZoneItemKeyDown(event, zone)
                        }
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
                                  {zoneNameButton(zone, key, inspected)}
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
                            case "syncedAt":
                              return (
                                <td key={column.key}>
                                  {zoneSyncTimeContent(zone)}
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
                        <td className="sticky-action zone-action-cell">
                          {quickTrigger(zone, key)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            ) : (
              <div
                className="zones-card-grid"
                data-card-display-mode={cardDisplayMode}
              >
                {pagedZones.map((zone) => {
                  const key = selectionKeyFor(zone, allScope);
                  const selectedRow = selected.has(key);
                  const inspected = summaryKey === key;
                  const quickOpen = quickMenu?.zoneKey === key;
                  const detailed = cardDisplayMode === "detailed";
                  const compactFields = columns
                    .filter((column) => column.key !== "name")
                    .map((column) => ({
                      key: column.key,
                      label: column.label,
                      content: zoneColumnContent(zone, column.key),
                    }));
                  const detailedFields = [
                    {
                      key: "account",
                      label: "账号",
                      content: zoneColumnContent(zone, "account"),
                    },
                    {
                      key: "status",
                      label: "状态",
                      content: zoneColumnContent(zone, "status"),
                    },
                    {
                      key: "syncedAt",
                      label: "同步时间",
                      content: zoneColumnContent(zone, "syncedAt"),
                    },
                    {
                      key: "id",
                      label: "Zone ID",
                      content: zoneColumnContent(zone, "id"),
                    },
                    {
                      key: "nameservers",
                      label: "Nameservers",
                      content: zoneColumnContent(zone, "nameservers"),
                    },
                    {
                      key: "rawStatus",
                      label: "原始状态",
                      content: (
                        <code className="zone-raw-status">
                          {zone.status}
                        </code>
                      ),
                    },
                  ];
                  const cardFields = detailed
                    ? detailedFields
                    : compactFields;
                  return (
                    <article
                      className={[
                        "zone-card",
                        selectedRow ? "selected" : "",
                        exiting.has(key) ? "zone-card-exit" : "",
                        inspected ? "zone-card-active" : "",
                        quickOpen ? "zone-quick-open" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      key={`${zone.account}:${zone.id || zone.name}`}
                      tabIndex={-1}
                      data-zone-card={zone.name}
                      data-zone-account={zone.account}
                      data-zone-id={zone.id}
                      data-active={inspected ? "true" : undefined}
                      data-quick-open={quickOpen ? "true" : undefined}
                      data-display-mode={cardDisplayMode}
                      onClick={(event) =>
                        handleZoneItemClick(event, zone)
                      }
                      onContextMenu={(event) =>
                        handleZoneContextMenu(event, zone)
                      }
                      onKeyDown={(event) =>
                        handleZoneItemKeyDown(event, zone)
                      }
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
                        {zoneNameButton(zone, key, inspected)}
                        {quickTrigger(zone, key)}
                      </div>
                      {cardFields.length > 0 ? (
                        <dl className="zones-card-fields">
                          {cardFields.map((field) => (
                            <Fragment key={field.key}>
                              <dt data-card-field={field.key}>
                                {field.label}
                              </dt>
                              <dd data-card-field={field.key}>
                                {field.content}
                              </dd>
                            </Fragment>
                          ))}
                        </dl>
                      ) : null}
                      {!detailed ? (
                        <button
                          type="button"
                          className="zone-card-expand"
                          aria-haspopup="dialog"
                          aria-expanded={inspected || undefined}
                          onClick={(event) => {
                            event.stopPropagation();
                            openZoneSummary(zone, event.currentTarget);
                          }}
                        >
                          <span>更多字段与操作</span>
                          <ChevronRight size={14} aria-hidden="true" />
                        </button>
                      ) : null}
                    </article>
                  );
                })}
              </div>
            )}

            <TableFooter
              className="records-footer zones-pagination"
              footerRef={setFooterRef}
              summary={
                <>
                  {filtered.length === 0
                    ? "共 0 条"
                    : `第 ${pageStart}–${pageEnd} 条，共 ${filtered.length} 条`}
                  {hasActiveFilters
                    ? `（筛选前 ${zoneItems.length} 条）`
                    : ""}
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

      {summaryZone && (
        <SideSummaryDrawer
          open={summaryOpen}
          title={(liveSummaryZone ?? summaryZone).name}
          closeLabel="关闭域名摘要"
          fields={buildSummaryFields(liveSummaryZone ?? summaryZone)}
          sections={
            <ZoneSummarySections
              account={(liveSummaryZone ?? summaryZone).account}
              zone={(liveSummaryZone ?? summaryZone).name}
              enabled={summaryOpen}
            />
          }
          actions={buildZoneActions(liveSummaryZone ?? summaryZone)}
          dataZone={(liveSummaryZone ?? summaryZone).name}
          onClose={closeZoneSummary}
          onExited={handleSummaryExited}
        />
      )}

      {quickMenu && quickMenuZone && (
        <RowActionMenu
          key={quickMenu.openId}
          id={QUICK_MENU_ID}
          variant={quickMenu.variant}
          anchorEl={quickMenu.anchorEl}
          point={quickMenu.point}
          focusMode={quickMenu.focusMode}
          trackFocus={
            quickMenu.focusMode !== "none" ||
            quickMenu.source === "focus" ||
            document.activeElement === quickMenu.triggerEl
          }
          contextScopeEl={quickMenu.triggerEl}
          ariaLabel={
            quickMenu.variant === "bubble"
              ? `快捷操作 ${quickMenuZone.name}`
              : `操作 ${quickMenuZone.name}`
          }
          hint={quickMenu.variant === "bubble" ? "点击域名打开摘要" : undefined}
          targetLabel={
            quickMenu.variant === "context" ? quickMenuZone.name : undefined
          }
          items={buildZoneActions(quickMenuZone)}
          onClose={handleQuickMenuClose}
          onSelect={handleQuickMenuSelect}
          onPointerEnter={handleQuickMenuPointerEnter}
          onPointerLeave={handleQuickMenuPointerLeave}
        />
      )}

      {selectedZones.length > 0 && (
        <div
          className="bulk-bar zones-bulk-bar"
          role="toolbar"
          aria-label="域名批量操作"
          aria-busy={batchBusy || undefined}
        >
          <span className="bulk-count">{selectedCountLabel}</span>
          <span className="bulk-divider" />
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={invertPageSelection}
            disabled={Boolean(pageInvertDisabledReason)}
            disabledReason={pageInvertDisabledReason}
            title="只切换当前页可选项，保留其他页与筛选外已选"
            data-zone-invert-page=""
          >
            <ArrowRightLeft size={15} aria-hidden="true" />
            反选当前页（{pagedZones.length}）
          </ReasonTooltipButton>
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
              Boolean(onlineExportDisabledReason) ||
              selectedZones.length === 0
            }
            primaryDisabledReason={onlineExportDisabledReason}
            primaryTitle={
              onlineExportDisabledReason
                ? undefined
                : "实时读取所选域名的详情与邮箱转发摘要"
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
                disabled:
                  batchBusy ||
                  offlineExportBusy ||
                  Boolean(offlineExportSelectedDisabledReason),
                disabledReason:
                  offlineExportSelectedDisabledReason ?? undefined,
              },
            ]}
            className="zones-bulk-split"
            dataAttribute="zones-export-selected"
          />
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={() => void refreshSelectedZones()}
            disabled={
              Boolean(refreshSelectedDisabledReason) ||
              selectedZones.length === 0
            }
            disabledReason={refreshSelectedDisabledReason}
            aria-busy={refreshStarting || undefined}
            title={
              refreshSelectedDisabledReason
                ? undefined
                : "仅刷新所选域名的目录信息（名称、状态、Zone ID、nameservers）"
            }
            data-zone-refresh-selected=""
          >
            {refreshStarting ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <RefreshCw size={15} aria-hidden="true" />
            )}
            {refreshStarting ? "提交中…" : "刷新所选"}
          </ReasonTooltipButton>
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
            onClick={() => {
              const hosts = Array.from(
                new Set(selectedZones.map((zone) => zone.name)),
              );
              const accountNames = Array.from(
                new Set(
                  selectedZones
                    .map((zone) => zone.account)
                    .filter(Boolean),
                ),
              );
              const sourceLabel =
                accountNames.length === 1
                  ? `Cloudflare · ${accountNames[0]}`
                  : accountNames.length > 1
                    ? `Cloudflare · ${accountNames.length} 个账号`
                    : selectedAccountCount === 1
                      ? `Cloudflare · ${scope}`
                      : `Cloudflare · ${selectedAccountCount} 个账号`;
              setProbeDialog({ hosts, sourceLabel });
            }}
            disabled={batchBusy}
            data-add-to-probes
            title="发送到独立网站拨测：可加入清单、立即拨测或加入并拨测"
          >
            <Radar size={15} aria-hidden="true" />
            发送到拨测
          </button>
          {batchBusy ? (
            <button
              type="button"
              className="button ghost"
              disabled
              aria-busy="true"
            >
              <Loader2 size={15} className="spin" aria-hidden="true" />
              {`催激活中 ${batchActivation?.done ?? 0}/${batchActivation?.total ?? 0}…`}
            </button>
          ) : (
            <ReasonTooltipButton
              type="button"
              className="button ghost"
              onClick={() => void runBatchActivation()}
              disabled={activationTargets.length === 0}
              disabledReason={
                activationTargets.length === 0
                  ? "所选域名中没有待激活或待迁移域名"
                  : null
              }
              title={
                activationTargets.length > 0
                  ? "批量催激活所选域名"
                  : undefined
              }
            >
              <ShieldCheck size={15} aria-hidden="true" />
              {activationTargets.length > 0
                ? `批量催激活（${activationTargets.length}）`
                : "批量催激活"}
            </ReasonTooltipButton>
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
          <ReasonTooltipButton
            type="button"
            className="button ghost"
            onClick={clearSelection}
            disabled={batchBusy}
            disabledReason={
              batchBusy ? "批量催激活进行中，暂不能清除选择" : null
            }
            data-zones-clear-selection=""
          >
            <X size={15} aria-hidden="true" />
            清除选择
          </ReasonTooltipButton>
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

      {probeDialog && (
        <AddToProbesDialog
          hosts={probeDialog.hosts}
          sourceLabel={probeDialog.sourceLabel}
          onClose={() => setProbeDialog(null)}
          onOpenProbes={() => {
            setProbeDialog(null);
            navigate("/probes?tab=sites");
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
