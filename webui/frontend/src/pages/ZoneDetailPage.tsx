import { ChevronRight, Loader2, Mail, Plus, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type {
  ActionDraft,
  Attachments,
  DnsRecord,
  RecordActionMode,
  RecordCreateValues,
  RecordFilters,
  RecordPatchValues,
} from "../types";
import {
  downloadRecordsJson,
  fetchRecordSelectionSnapshot,
  refreshRecordsCache,
  useBulkDeleteRecords,
  useBulkUpdateRecords,
  useCreateRecord,
  usePatchRecord,
  useRecordsBootstrap,
  useRecordsServerPage,
  useZones,
} from "../api/hooks";
import { DEFAULT_FILTERS, messageOf } from "../app/constants";
import { useRecordPage } from "../app/useRecordPage";
import {
  normalizeFilterConditionState,
  serializeFilterCondition,
} from "../components/table/filter-condition-model";
import {
  RECORD_CONDITION_SPEC,
  matchesRecordConditions,
} from "../shared/recordFilterSpec";
import {
  type SelectionSummary,
  buildSelectionScopeActions,
  formatSelectionBreakdown,
  invert as invertSelection,
  normalizeSelectionSummary,
  replace as replaceSelection,
  summarize as summarizeSelection,
  toggle as toggleSelection,
} from "../components/table/selection";
import { zoneStatusInfo } from "../shared/zoneStatus";
import type { ZoneDetailRouteState } from "../shared/zoneDetail";
import RecordsTable from "../components/RecordsTable";
import { AddRecordDialog, RecordEditDialog } from "../components/RecordDialogs";
import BulkMode from "../components/zone-detail/BulkMode";
import BulkToolsMenu from "../components/zone-detail/BulkToolsMenu";
import BulkContentDialog from "../components/zone-detail/BulkContentDialog";
import BulkDeleteDialog from "../components/zone-detail/BulkDeleteDialog";
import RecordActionDrawer from "../components/zone-detail/RecordActionDrawer";
import EmailRoutingDrawer from "../components/zone-detail/EmailRoutingDrawer";

const PROXIABLE = new Set(["A", "AAAA", "CNAME"]);
const FOCUSABLE =
  'button:not([disabled]), [href], summary, input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function focusableItems(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (element) =>
      element.getClientRects().length > 0 &&
      getComputedStyle(element).visibility !== "hidden",
  );
}

const MAX_RECORD_BULK = 200;
const MAX_RECORD_EXPORT = 5000;

function isProxiable(record: DnsRecord): boolean {
  return PROXIABLE.has(record.type.toUpperCase());
}

function recordFilterSignature(filters: RecordFilters): string {
  const normalized = normalizeFilterConditionState(
    filters.conditions ?? { match: "all", conditions: [] },
    RECORD_CONDITION_SPEC,
  );
  return JSON.stringify({
    type: filters.type.trim().toUpperCase(),
    search: filters.search.trim(),
    proxied: filters.proxied.trim().toLowerCase(),
    conditions: normalized.conditions.map(serializeFilterCondition),
    match: normalized.match,
  });
}

/** 与服务端 `_filtered_records` 同口径，用于服务端模式计算已选记录中的筛选内数量。 */
function matchesServerRecordFilters(
  record: DnsRecord,
  filters: RecordFilters,
): boolean {
  const wanted = filters.type.trim().toUpperCase();
  if (wanted && wanted !== "ALL" && record.type.toUpperCase() !== wanted) {
    return false;
  }
  const proxyWant = filters.proxied.trim().toLowerCase();
  if (
    ["true", "1", "proxied", "on"].includes(proxyWant) &&
    !record.proxied
  ) {
    return false;
  }
  if (
    ["false", "0", "dns", "off"].includes(proxyWant) &&
    record.proxied
  ) {
    return false;
  }
  const keyword = filters.search.trim().toLowerCase();
  if (
    keyword &&
    !record.name.toLowerCase().includes(keyword) &&
    !record.content.toLowerCase().includes(keyword)
  ) {
    return false;
  }
  const normalized = normalizeFilterConditionState(
    filters.conditions ?? { match: "all", conditions: [] },
    RECORD_CONDITION_SPEC,
  );
  if (
    normalized.conditions.length > 0 &&
    !matchesRecordConditions(record, normalized)
  ) {
    return false;
  }
  return true;
}

export default function ZoneDetailPage({
  account,
  zone,
  attachments,
  taskDrawerOpen,
  onScope,
  onCloseTasks,
  onClearAttachment,
  onPreview,
  onExecutePreview,
  onNotify,
}: {
  account: string;
  zone: string;
  attachments: Attachments;
  taskDrawerOpen: boolean;
  onScope: (account: string, zone: string) => void;
  onCloseTasks: () => void;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onNotify: (message: string) => void;
}) {
  const location = useLocation();
  const routeState = location.state as ZoneDetailRouteState | null;
  const queryClient = useQueryClient();
  const pageRef = useRef<HTMLDivElement>(null);
  const refreshRef = useRef<HTMLButtonElement>(null);
  const actionSessionRef = useRef(0);
  const pendingFocusReturnRef = useRef(false);
  const pendingEmailFocusReturnRef = useRef(false);

  const [filters, setFilters] = useState<RecordFilters>(DEFAULT_FILTERS);
  const [selected, setSelected] = useState<Map<string, DnsRecord>>(new Map());
  const [editingRecord, setEditingRecord] = useState<DnsRecord | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [bulkContentRecords, setBulkContentRecords] = useState<DnsRecord[] | null>(
    null,
  );
  const [deletingRecords, setDeletingRecords] = useState<DnsRecord[] | null>(
    null,
  );
  const [bulkProxyBusy, setBulkProxyBusy] = useState<
    "proxied" | "dnsonly" | null
  >(null);
  const [actionDrawer, setActionDrawer] = useState<{
    mode: RecordActionMode;
    session: number;
  } | null>(null);
  const [emailOpen, setEmailOpen] = useState(Boolean(routeState?.openEmail));
  const [refreshError, setRefreshError] = useState("");
  const [selectionSnapshotBusy, setSelectionSnapshotBusy] = useState(false);
  const [selectionSnapshotError, setSelectionSnapshotError] = useState<
    string | null
  >(null);
  const selectionRequestRef = useRef(0);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  const bootstrapQuery = useRecordsBootstrap(account, zone, true);
  const recordsMode = bootstrapQuery.data?.mode ?? "local";
  const serverRecordsQuery = useRecordsServerPage(
    account,
    zone,
    filters,
    recordsMode === "server",
  );
  const zonesQuery = useZones(account, Boolean(account && zone));
  const allRecords =
    bootstrapQuery.data?.mode === "local" ? bootstrapQuery.data.items : [];
  const { bootstrapPage, pageCount, recordPage, filteredRecords } =
    useRecordPage({
      allRecords,
      filters,
      recordsMode,
      bootstrapData: bootstrapQuery.data,
      serverData: serverRecordsQuery.data,
    });
  const bulkUpdateRecords = useBulkUpdateRecords();
  const bulkDeleteRecords = useBulkDeleteRecords();
  const patchRecord = usePatchRecord();
  const createRecord = useCreateRecord();

  const selectedIds = useMemo(() => new Set(selected.keys()), [selected]);
  const selectedRecords = useMemo(() => [...selected.values()], [selected]);
  const loading =
    bootstrapQuery.isPending ||
    (recordsMode === "server" &&
      serverRecordsQuery.isPending &&
      bootstrapPage.length === 0);
  const fetching =
    bootstrapQuery.isFetching || serverRecordsQuery.isFetching;
  const refreshing = Boolean(bootstrapQuery.data) && fetching;
  const recordsErrorSource =
    bootstrapQuery.error ??
    (recordsMode === "server" ? serverRecordsQuery.error : null);
  const recordsError = recordsErrorSource
    ? messageOf(recordsErrorSource)
    : null;
  const records = recordPage.items;
  const routeMeta = routeState?.zoneMeta;
  const zoneRow = zonesQuery.data?.find((item) => item.name === zone);
  const metaStatus = zoneRow?.status ?? routeMeta?.status;
  const metaZoneId = zoneRow?.id ?? routeMeta?.zoneId;
  const metaNameservers = zoneRow?.nameservers ?? routeMeta?.nameservers;
  const statusInfo = zoneStatusInfo(metaStatus ?? "");
  const drawerOpen = Boolean(actionDrawer) || emailOpen;
  const backState = routeState?.zonesView
    ? { zonesView: routeState.zonesView }
    : undefined;
  const currentFilterSignature = recordFilterSignature(filters);
  const normalizedFilterConditions = useMemo(
    () =>
      normalizeFilterConditionState(
        filters.conditions ?? { match: "all", conditions: [] },
        RECORD_CONDITION_SPEC,
      ),
    [filters.conditions],
  );
  const hasQueryFilters =
    filters.search.trim() !== "" ||
    filters.type !== "ALL" ||
    filters.proxied !== "all" ||
    normalizedFilterConditions.conditions.length > 0;
  const serverFilterTransition =
    recordsMode === "server" &&
    serverRecordsQuery.isFetching &&
    serverRecordsQuery.isPlaceholderData;
  const selectionLockedReason = loading
    ? "正在读取记录…"
    : recordsError && records.length === 0
      ? "记录读取失败，请重试"
      : drawerOpen
        ? "右侧面板打开中，请先关闭"
        : bulkProxyBusy
          ? "批量操作进行中，暂不能调整选择"
          : selectionSnapshotBusy
            ? "正在读取当前筛选结果…"
            : serverFilterTransition
              ? "正在读取当前筛选结果…"
              : null;
  const localFilteredIds = useMemo(
    () => filteredRecords.map((record) => record.id),
    [filteredRecords],
  );
  const selectionSummary = useMemo<SelectionSummary>(() => {
    if (recordsMode === "local") {
      return summarizeSelection(selectedIds, localFilteredIds);
    }
    const filteredSelected = selectedRecords.filter((record) =>
      matchesServerRecordFilters(record, filters),
    ).length;
    const total = selectedRecords.length;
    return normalizeSelectionSummary({
      total,
      filteredSelected,
      outsideSelected: total - filteredSelected,
      filteredCount: recordPage.total,
      allFilteredSelected: false,
    });
  }, [
    recordsMode,
    selectedIds,
    localFilteredIds,
    selectedRecords,
    filters,
    recordPage.total,
  ]);
  const showSelectionBreakdown =
    hasQueryFilters || selectionSummary.outsideSelected > 0;
  const pageSelectedCount = records.filter((record) =>
    selectedIds.has(record.id),
  ).length;
  const selectionScopeActions = buildSelectionScopeActions({
    summary: selectionSummary,
    pageCount: records.length,
    pageSelectedCount,
    lockedReason: selectionLockedReason,
    emptyFilteredReason: "当前筛选结果为 0 条记录",
    emptyPageReason: "当前页没有可选择记录",
    onToggleFiltered: toggleFilteredRecords,
    onInvertPage: invertPageSelection,
    onInvertFiltered: invertFilteredRecords,
    onOnlyFiltered: onlyFilteredRecords,
  });
  const pageSelectionDisabledReason =
    selectionLockedReason ??
    (records.length === 0 ? "当前页没有可选择记录" : null);

  useEffect(() => {
    setSelectionSnapshotError(null);
  }, [currentFilterSignature]);

  useEffect(
    () => () => {
      selectionRequestRef.current += 1;
    },
    [],
  );

  const onScopeRef = useRef(onScope);
  onScopeRef.current = onScope;
  const closeActionDrawerRef = useRef<(restoreFocus?: boolean) => void>(
    () => undefined,
  );
  const closeEmailDrawerRef = useRef<(restoreFocus?: boolean) => void>(
    () => undefined,
  );

  const updateFilters = useCallback((patch: Partial<RecordFilters>) => {
    setFilters((current) => ({
      ...current,
      ...patch,
      page: patch.page ?? 1,
    }));
  }, []);

  function applySelectionOperation(
    mode: "toggle" | "invert" | "replace",
    items: DnsRecord[],
  ) {
    setSelected((current) => {
      const itemIds = items.map((item) => item.id);
      if (mode === "replace") {
        const nextIds = replaceSelection(itemIds);
        const byId = new Map(items.map((item) => [item.id, item]));
        const next = new Map<string, DnsRecord>();
        for (const id of nextIds) {
          const record = byId.get(id);
          if (record) next.set(id, record);
        }
        return next;
      }
      const currentIds = new Set(current.keys());
      const nextIds =
        mode === "toggle"
          ? toggleSelection(currentIds, itemIds)
          : invertSelection(currentIds, itemIds);
      const byId = new Map(items.map((item) => [item.id, item]));
      const next = new Map<string, DnsRecord>();
      for (const id of nextIds) {
        const existing = current.get(id);
        if (existing) next.set(id, existing);
        else {
          const record = byId.get(id);
          if (record) next.set(id, record);
        }
      }
      return next;
    });
  }

  function clearSelection() {
    setSelected(new Map());
    setSelectionSnapshotError(null);
  }

  function toggleRecord(record: DnsRecord) {
    setSelected((current) => {
      const next = new Map(current);
      if (next.has(record.id)) next.delete(record.id);
      else next.set(record.id, record);
      return next;
    });
  }

  function toggleAll(items: DnsRecord[]) {
    applySelectionOperation("toggle", items);
  }

  function invertPageSelection() {
    if (selectionLockedReason) return;
    applySelectionOperation("invert", records);
  }

  async function runSelectionSnapshotAction(
    mode: "toggle" | "invert" | "replace",
  ) {
    if (selectionSnapshotBusy || selectionLockedReason) return;
    const requestId = selectionRequestRef.current + 1;
    selectionRequestRef.current = requestId;
    const requestFilters = filtersRef.current;
    const requestSignature = recordFilterSignature(requestFilters);
    setSelectionSnapshotBusy(true);
    setSelectionSnapshotError(null);
    try {
      const snapshot = await fetchRecordSelectionSnapshot(
        account,
        zone,
        requestFilters,
      );
      if (requestId !== selectionRequestRef.current) return;
      if (recordFilterSignature(filtersRef.current) !== requestSignature) {
        setSelectionSnapshotError(
          "筛选条件已变化，已取消上次选择操作，请重试。",
        );
        onNotify("筛选条件已变化，已取消上次选择操作，请重新打开“选择范围”重试");
        return;
      }
      applySelectionOperation(mode, snapshot.items);
    } catch (error) {
      if (requestId !== selectionRequestRef.current) return;
      const message = messageOf(error);
      setSelectionSnapshotError(
        `读取当前筛选结果失败：${message}，请再次点击选择范围重试。`,
      );
      onNotify(`读取当前筛选结果失败：${message}；请重新打开“选择范围”重试`);
    } finally {
      if (requestId === selectionRequestRef.current) {
        setSelectionSnapshotBusy(false);
      }
    }
  }

  function toggleFilteredRecords() {
    if (selectionLockedReason) return;
    if (recordsMode === "local") {
      applySelectionOperation("toggle", filteredRecords);
    } else {
      void runSelectionSnapshotAction("toggle");
    }
  }

  function invertFilteredRecords() {
    if (selectionLockedReason) return;
    if (recordsMode === "local") {
      applySelectionOperation("invert", filteredRecords);
    } else {
      void runSelectionSnapshotAction("invert");
    }
  }

  function onlyFilteredRecords() {
    if (selectionLockedReason) return;
    if (recordsMode === "local") {
      applySelectionOperation("replace", filteredRecords);
    } else {
      void runSelectionSnapshotAction("replace");
    }
  }

  function openActionDrawer(mode: RecordActionMode) {
    actionSessionRef.current += 1;
    setEmailOpen(false);
    setActionDrawer({ mode, session: actionSessionRef.current });
    if (taskDrawerOpen) onCloseTasks();
  }

  function closeActionDrawer(restoreFocus = true) {
    setActionDrawer((current) => {
      if (current && restoreFocus) pendingFocusReturnRef.current = true;
      return null;
    });
  }
  closeActionDrawerRef.current = closeActionDrawer;

  function openEmailDrawer() {
    setActionDrawer(null);
    setEmailOpen(true);
    if (taskDrawerOpen) onCloseTasks();
  }

  function closeEmailDrawer(restoreFocus = true) {
    setEmailOpen((current) => {
      if (current && restoreFocus) pendingEmailFocusReturnRef.current = true;
      return false;
    });
  }
  closeEmailDrawerRef.current = closeEmailDrawer;

  function handleActionExecuted() {
    setActionDrawer(null);
    clearSelection();
    window.requestAnimationFrame(() => refreshRef.current?.focus());
  }

  function openContentDialog() {
    if (!selectedRecords.length) return;
    setBulkContentRecords(selectedRecords);
  }

  async function handleBulkProxy(proxied: boolean) {
    if (bulkProxyBusy) return;
    const items = selectedRecords;
    const eligible = items.filter(isProxiable);
    if (!eligible.length) {
      onNotify("所选记录没有可代理类型（仅 A / AAAA / CNAME 支持代理）");
      return;
    }
    if (eligible.length > MAX_RECORD_BULK) {
      onNotify(`单次批量更新至多 ${MAX_RECORD_BULK} 条，请减少选择`);
      return;
    }
    const skipped = items.length - eligible.length;
    setBulkProxyBusy(proxied ? "proxied" : "dnsonly");
    try {
      const result = await bulkUpdateRecords.mutateAsync({
        account,
        zone,
        ids: eligible.map((record) => record.id),
        proxied,
        ...(proxied ? { ttl: 1 } : {}),
      });
      const updated = result.updated?.length ?? 0;
      const failed = result.failed?.length ?? 0;
      let message = `已设置 ${updated} 条记录为${
        proxied ? "已代理（TTL 自动）" : "仅 DNS"
      }`;
      if (skipped > 0) message += `，跳过 ${skipped} 条不支持代理的类型`;
      if (failed > 0) message += `，失败 ${failed} 条`;
      onNotify(message);
      clearSelection();
    } catch (error) {
      onNotify("批量设置失败：" + messageOf(error));
    } finally {
      setBulkProxyBusy(null);
    }
  }

  async function handleBulkContent(
    ids: string[],
    content: string,
  ): Promise<boolean> {
    if (!ids.length) return false;
    if (ids.length > MAX_RECORD_BULK) {
      onNotify(`单次批量更新至多 ${MAX_RECORD_BULK} 条，请减少选择`);
      return false;
    }
    try {
      const result = await bulkUpdateRecords.mutateAsync({
        account,
        zone,
        ids,
        content,
      });
      const failed = result.failed?.length ?? 0;
      onNotify(
        failed
          ? `已更新 ${result.updated?.length ?? 0} 条，失败 ${failed} 条`
          : `已更新 ${result.updated?.length ?? 0} 条记录内容`,
      );
      clearSelection();
      return true;
    } catch (error) {
      onNotify("批量更新失败：" + messageOf(error));
      return false;
    }
  }

  async function handleBulkDelete(ids: string[]): Promise<boolean> {
    if (!ids.length) return false;
    if (ids.length > MAX_RECORD_BULK) {
      onNotify(`单次批量删除至多 ${MAX_RECORD_BULK} 条，请减少选择`);
      return false;
    }
    try {
      const result = await bulkDeleteRecords.mutateAsync({
        account,
        zone,
        ids,
      });
      const failed = result.failed?.length ?? 0;
      onNotify(
        failed
          ? `已删除 ${result.deleted?.length ?? 0} 条，失败 ${failed} 条`
          : `已删除 ${result.deleted?.length ?? 0} 条记录`,
      );
      clearSelection();
      return true;
    } catch (error) {
      onNotify("批量删除失败：" + messageOf(error));
      return false;
    }
  }

  async function handleSaveRecord(
    recordId: string,
    patch: RecordPatchValues,
  ): Promise<boolean> {
    try {
      await patchRecord.mutateAsync({
        account,
        zone,
        id: recordId,
        ...patch,
      });
      setSelected((current) => {
        if (!current.has(recordId)) return current;
        const next = new Map(current);
        next.delete(recordId);
        return next;
      });
      onNotify("记录已保存");
      return true;
    } catch (error) {
      onNotify("保存失败：" + messageOf(error));
      return false;
    }
  }

  async function handleCreateRecord(
    values: RecordCreateValues,
  ): Promise<boolean> {
    try {
      const result = await createRecord.mutateAsync({
        account,
        zone,
        ...values,
      });
      onNotify(
        result.status === "unchanged"
          ? "记录已存在且内容一致"
          : result.status === "updated"
            ? "记录已更新"
            : "记录已创建",
      );
      return true;
    } catch (error) {
      onNotify("新增失败：" + messageOf(error));
      return false;
    }
  }

  function handleExportRecords() {
    const ids = [...selectedIds];
    if (ids.length > MAX_RECORD_EXPORT) {
      onNotify(
        `单次最多导出 ${MAX_RECORD_EXPORT} 条记录，当前已选 ${ids.length} 条；请缩小选择范围`,
      );
      return;
    }
    const conditions = ids.length
      ? { match: "all" as const, conditions: [] }
      : normalizeFilterConditionState(
          filters.conditions,
          RECORD_CONDITION_SPEC,
        );
    downloadRecordsJson({
      account,
      zone,
      ids: ids.length ? ids : undefined,
      type: ids.length ? "ALL" : filters.type,
      search: ids.length ? "" : filters.search,
      proxied: ids.length ? "all" : filters.proxied,
      conditions: conditions.conditions.map(serializeFilterCondition),
      match: conditions.match,
    })
      .then(() =>
        onNotify(
          ids.length
            ? `已导出 ${ids.length} 条选中记录`
            : "已导出当前筛选范围",
        ),
      )
      .catch((error) => onNotify("导出失败：" + messageOf(error)));
  }

  async function handleRefresh() {
    if (refreshing) return;
    setRefreshError("");
    try {
      await refreshRecordsCache(account, zone);
    } catch (error) {
      const text = messageOf(error);
      setRefreshError(text);
      onNotify("刷新缓存失败：" + text);
      return;
    }
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["records-bootstrap", account, zone],
      }),
      queryClient.invalidateQueries({
        queryKey: ["records-page", account, zone],
      }),
    ]);
    onNotify("已刷新当前域名");
  }

  function retryRecords() {
    void bootstrapQuery.refetch();
    if (recordsMode === "server") void serverRecordsQuery.refetch();
  }

  useEffect(() => {
    onScopeRef.current(account, zone);
  }, [account, zone]);

  useEffect(() => {
    window.scrollTo(0, 0);
    if (routeState?.openEmail) return;
    const frame = window.requestAnimationFrame(() => {
      pageRef.current
        ?.querySelector<HTMLElement>("#zone-detail-title")
        ?.focus({ preventScroll: true });
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    if (filters.page > pageCount) {
      setFilters((current) => ({ ...current, page: pageCount }));
    }
  }, [filters.page, pageCount]);

  useEffect(() => {
    if (routeState?.openEmail) setEmailOpen(true);
  }, [location.key]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (actionDrawer || !pendingFocusReturnRef.current) return;
    pendingFocusReturnRef.current = false;
    const frame = window.requestAnimationFrame(() => {
      const trigger = pageRef.current?.querySelector<HTMLElement>(
        "[data-bulk-tools-trigger]",
      );
      if (trigger && trigger.getClientRects().length > 0) trigger.focus();
      else refreshRef.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [actionDrawer]);

  useEffect(() => {
    if (emailOpen || !pendingEmailFocusReturnRef.current) return;
    pendingEmailFocusReturnRef.current = false;
    const frame = window.requestAnimationFrame(() => {
      const trigger = pageRef.current?.querySelector<HTMLElement>(
        "[data-email-settings-trigger]",
      );
      if (trigger && trigger.getClientRects().length > 0) trigger.focus();
      else refreshRef.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [emailOpen]);

  useEffect(() => {
    if (!drawerOpen) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        if (
          document.querySelector(".modal-backdrop") ||
          document.querySelector(".popover-panel")
        ) {
          return;
        }
        event.preventDefault();
        if (actionDrawer) closeActionDrawerRef.current(true);
        else if (emailOpen) closeEmailDrawerRef.current(true);
        return;
      }
      if (event.key !== "Tab") return;
      if (
        document.querySelector(".modal-backdrop") ||
        document.querySelector(".popover-panel")
      ) {
        return;
      }
      // 桌面推挤模式不困住焦点；窄屏覆盖模式在打开的抽屉内循环焦点。
      if (!window.matchMedia("(max-width: 1024px)").matches) return;
      const root = pageRef.current?.querySelector<HTMLElement>(
        actionDrawer ? "#zone-detail-action-drawer" : "#zone-detail-email-drawer",
      );
      if (!root) return;
      const items = focusableItems(root);
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement as HTMLElement | null;
      if (!active || !root.contains(active)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
        return;
      }
      if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [drawerOpen, actionDrawer, emailOpen]);

  useEffect(() => {
    if (!taskDrawerOpen) return;
    setActionDrawer((current) => (current ? null : current));
    setEmailOpen((current) => (current ? false : current));
  }, [taskDrawerOpen]);

  const showBulk =
    selected.size > 0 &&
    !loading &&
    !drawerOpen &&
    !(recordsError && records.length === 0);

  const bulkSlot = showBulk ? (
    <BulkMode
      selectedRecords={selectedRecords}
      selectionSummary={selectionSummary}
      showSelectionBreakdown={showSelectionBreakdown}
      pageRecords={records}
      pageSelectionDisabledReason={pageSelectionDisabledReason}
      proxyBusy={bulkProxyBusy}
      onInvertPage={invertPageSelection}
      onProxy={(proxied) => void handleBulkProxy(proxied)}
      onContent={openContentDialog}
      onDelete={() => setDeletingRecords(selectedRecords)}
      onClearSelection={clearSelection}
    />
  ) : undefined;

  return (
    <div
      ref={pageRef}
      className={`zone-detail-page ${drawerOpen ? "action-open" : ""}`}
      data-zone-detail-page
    >
      <nav className="zone-detail-breadcrumb" aria-label="面包屑导航">
        <Link to="/zones" state={backState} data-zone-detail-back>
          域名管理
        </Link>
        <ChevronRight size={13} aria-hidden="true" />
        <span
          className="zone-detail-breadcrumb-current"
          aria-current="page"
          title={`${account} / ${zone}`}
        >
          {zone}
        </span>
      </nav>

      <header className="zone-detail-head">
        <div className="zone-detail-head-row">
          <div className="zone-detail-identity">
            <div className="zone-detail-title-line">
              <span className="eyebrow">ZONE DETAIL</span>
              <h1 id="zone-detail-title" tabIndex={-1}>
                {zone}
              </h1>
              <span
                className={`status-pill ${
                  metaStatus ? statusInfo.tone : "muted"
                }`}
              >
                {metaStatus ? statusInfo.label : "状态未知"}
              </span>
            </div>
            <p className="zone-detail-meta" id="zone-detail-meta">
              <span className="zone-detail-meta-item">
                账号 <code>{account || "—"}</code>
              </span>
              <span className="zone-detail-meta-item">
                Zone ID <code>{metaZoneId || "—"}</code>
              </span>
              <span className="zone-detail-meta-item">
                Nameservers{" "}
                {metaNameservers?.length ? (
                  metaNameservers.map((nameserver) => (
                    <code key={nameserver}>{nameserver}</code>
                  ))
                ) : (
                  <code>—</code>
                )}
              </span>
            </p>
          </div>
        </div>
      </header>

      <div className="zone-detail-body">
        <div className="zone-detail-workspace">
          <section className="zone-detail-dns" aria-label="DNS 记录">
            <div className="zone-detail-actionbar">
              <span className="zone-detail-mode">
                {recordsMode === "local" ? "本地已加载" : "服务端分页"} ·{" "}
                <strong>{zone}</strong>
              </span>
              <div className="zone-detail-actionbar-actions">
                <BulkToolsMenu
                  selectedCount={selected.size}
                  attachments={attachments}
                  onSelect={openActionDrawer}
                />
                <button
                  type="button"
                  className="button ghost"
                  onClick={openEmailDrawer}
                  aria-expanded={emailOpen || undefined}
                  data-email-settings-trigger
                >
                  <Mail size={15} aria-hidden="true" />
                  邮箱设置
                </button>
                <button
                  type="button"
                  className="button ghost"
                  ref={refreshRef}
                  onClick={() => void handleRefresh()}
                  aria-busy={refreshing || undefined}
                  data-zone-detail-refresh
                >
                  <RefreshCw
                    size={15}
                    className={refreshing ? "spin" : undefined}
                    aria-hidden="true"
                  />
                  {refreshing ? "刷新中…" : "刷新"}
                </button>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => setAddOpen(true)}
                  data-zone-detail-add
                  data-add-record
                >
                  <Plus size={15} aria-hidden="true" />
                  新增记录
                </button>
              </div>
            </div>

            {(refreshError || (recordsError && records.length > 0)) && (
              <div className="error-inline" role="alert">
                {refreshError
                  ? `刷新失败，显示上次结果：${refreshError}`
                  : `刷新失败，显示上次结果：${recordsError}`}
                <button
                  type="button"
                  className="link-button"
                  onClick={() => void handleRefresh()}
                >
                  重试
                </button>
              </div>
            )}

            {loading && (
              <div className="data-banner subtle" role="status">
                <Loader2 size={13} className="spin" aria-hidden="true" />{" "}
                正在读取记录…
              </div>
            )}

            <RecordsTable
              zone={zone}
              records={records}
              total={recordPage.total}
              page={recordPage.page}
              perPage={recordPage.perPage}
              loading={loading}
              fetching={fetching}
              error={recordsError}
              filters={filters}
              selectedIds={selectedIds}
              selectionSummary={selectionSummary}
              selectionScopeActions={selectionScopeActions}
              selectionScopeBusy={selectionSnapshotBusy}
              selectionScopeError={selectionSnapshotError}
              selectionPageDisabledReason={pageSelectionDisabledReason}
              onFilters={updateFilters}
              onPage={(page) => updateFilters({ page })}
              onToggle={toggleRecord}
              onToggleAll={toggleAll}
              onEdit={setEditingRecord}
              onDelete={(record) => setDeletingRecords([record])}
              onExport={handleExportRecords}
              onRetry={retryRecords}
              bulkSlot={bulkSlot}
              locked={drawerOpen}
              footerSticky={false}
            />
          </section>

          <button
            type="button"
            className="zone-detail-inner-backdrop"
            onClick={() => {
              if (actionDrawer) closeActionDrawer(true);
              else if (emailOpen) closeEmailDrawer(true);
            }}
            aria-label="关闭右侧面板遮罩"
            tabIndex={-1}
          />

          <RecordActionDrawer
            open={Boolean(actionDrawer)}
            mode={actionDrawer?.mode ?? null}
            session={actionDrawer?.session ?? 0}
            account={account}
            zone={zone}
            selectedRecords={selectedRecords}
            selectedCount={selected.size}
            attachments={attachments}
            onClearAttachment={onClearAttachment}
            onClose={() => closeActionDrawer(true)}
            onPreview={onPreview}
            onExecutePreview={onExecutePreview}
            onExecuted={handleActionExecuted}
          />

          <EmailRoutingDrawer
            open={emailOpen}
            account={account}
            zone={zone}
            onClose={() => closeEmailDrawer(true)}
            onNotify={onNotify}
          />
        </div>
      </div>

      {editingRecord && (
        <RecordEditDialog
          record={editingRecord}
          zone={zone}
          onClose={() => setEditingRecord(null)}
          onSave={handleSaveRecord}
        />
      )}
      {addOpen && (
        <AddRecordDialog
          zone={zone}
          onClose={() => setAddOpen(false)}
          onSave={handleCreateRecord}
        />
      )}
      {bulkContentRecords && (
        <BulkContentDialog
          records={bulkContentRecords}
          zone={zone}
          onCancel={() => setBulkContentRecords(null)}
          onConfirm={(content) =>
            handleBulkContent(
              bulkContentRecords.map((record) => record.id),
              content,
            )
          }
        />
      )}
      {deletingRecords && (
        <BulkDeleteDialog
          records={deletingRecords}
          zone={zone}
          onCancel={() => setDeletingRecords(null)}
          onConfirm={() =>
            handleBulkDelete(deletingRecords.map((record) => record.id))
          }
        />
      )}
    </div>
  );
}
