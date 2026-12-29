import {
  Download,
  ListChecks,
  Loader2,
  Pencil,
  RotateCcw,
  Search,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { DnsRecord, RecordFilters } from "../types";
import { shortName, zoneSuffix } from "../shared/names";
import { recordTypeClass as typeClass } from "../shared/recordTypes";
import { DataTableHead, type DataTableColumn } from "./table/DataTableHead";
import { ResizableColgroup } from "./table/TableParts";
import { TableDisplayControl } from "./table/TableDisplayControl";
import { TableFooter } from "./table/TableFooter";
import { TablePagination } from "./table/TablePagination";
import { TABLE_PAGE_SIZES } from "./table/pagination";
import { FilterConditionChips } from "./table/FilterConditionChips";
import { FilterConditionsPanel } from "./table/FilterConditionsPanel";
import { FilterConditionsTrigger } from "./table/FilterConditionsTrigger";
import { ReasonTooltipButton } from "./table/ReasonTooltipButton";
import { SelectionScopeControl } from "./table/SelectionScopeControl";
import type {
  SelectionScopeAction,
  SelectionSummary,
} from "./table/selection";
import { normalizeFilterConditionState } from "./table/filter-condition-model";
import { useFilterConditions } from "./table/useFilterConditions";
import {
  headerSafeMinWidth,
  tableMinWidth,
} from "./table/table-geometry";
import { useTablePreferences } from "./table/table-preferences";
import { useColumnAutoFit } from "./table/useColumnAutoFit";
import { useColumnWidthPreview } from "./table/useColumnWidthPreview";
import { useColumnOrderDrag } from "./table/useColumnOrderDrag";
import { useStickyFooterHeight } from "./table/useStickyFooterHeight";
import { useMediaQuery } from "../shared/useMediaQuery";
import {
  EMPTY_RECORD_CONDITION_STATE,
  RECORD_CONDITION_SPEC,
} from "../shared/recordFilterSpec";

type Props = {
  zone: string;
  records: DnsRecord[];
  total: number;
  page: number;
  perPage: number;
  loading: boolean;
  fetching: boolean;
  error: string | null;
  filters: RecordFilters;
  selectedIds: Set<string>;
  selectionSummary: SelectionSummary;
  selectionScopeActions: readonly SelectionScopeAction[];
  selectionScopeBusy?: boolean;
  selectionScopeError?: string | null;
  selectionPageDisabledReason?: string | null;
  onFilters: (patch: Partial<RecordFilters>) => void;
  onPage: (page: number) => void;
  onToggle: (record: DnsRecord) => void;
  onToggleAll: (items: DnsRecord[]) => void;
  onEdit: (record: DnsRecord) => void;
  onDelete: (record: DnsRecord) => void;
  onExport: () => void;
  onRetry: () => void;
  onStickyFooterHeight?: (height: number) => void;
  /** 表格与分页表尾之间按需插入的上下文区域（域名详情弹窗内批量模式）。 */
  bulkSlot?: ReactNode;
  /** 动作抽屉打开时锁定记录表交互，仅保留滚动对照。 */
  locked?: boolean;
  footerSticky?: boolean;
  elevatedPopovers?: boolean;
};

type SortKey = "name" | "type" | "content";
type RecordColumnId =
  | "name"
  | "type"
  | "content"
  | "proxied"
  | "ttl"
  | "comment";
type RecordOptionalColumn = Exclude<RecordColumnId, "name">;

const RECORDS_COLS_STORAGE_KEY = "cf-records-cols";

const SORTABLE_COLUMNS: Array<{ id: SortKey; label: string }> = [
  { id: "name", label: "名称" },
  { id: "type", label: "类型" },
  { id: "content", label: "内容" },
];

// 工具栏排序入口：窄屏卡片视图没有表头，同时承担“重置排序”（默认顺序）。
const SORT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "默认顺序" },
  ...SORTABLE_COLUMNS.flatMap((column) => [
    { value: column.id, label: `${column.label}升序` },
    { value: `-${column.id}`, label: `${column.label}降序` },
  ]),
];

const RECORD_COLUMNS: Array<DataTableColumn<RecordColumnId>> = [
  {
    key: "name",
    label: "名称",
    width: 220,
    min: Math.max(120, headerSafeMinWidth("名称", true)),
    max: 520,
    required: true,
    sortable: true,
  },
  {
    key: "type",
    label: "类型",
    width: 84,
    min: Math.max(64, headerSafeMinWidth("类型", true)),
    max: 160,
    sortable: true,
  },
  {
    key: "content",
    label: "内容",
    width: 280,
    min: Math.max(140, headerSafeMinWidth("内容", true)),
    max: 720,
    sortable: true,
  },
  {
    key: "proxied",
    label: "代理",
    width: 96,
    min: Math.max(78, headerSafeMinWidth("代理")),
    max: 180,
  },
  {
    key: "ttl",
    label: "TTL",
    width: 64,
    min: Math.max(56, headerSafeMinWidth("TTL")),
    max: 120,
  },
  {
    key: "comment",
    label: "备注",
    width: 120,
    min: Math.max(90, headerSafeMinWidth("备注")),
    max: 360,
  },
];

const OPTIONAL_RECORD_COLUMNS: ReadonlyArray<RecordOptionalColumn> = [
  "type",
  "content",
  "proxied",
  "ttl",
  "comment",
];

const CHECK_W = 44;
const ACTION_W = 144;
const FILLER_MIN = 40;
const MAX_RECORD_EXPORT = 5000;
const RECORDS_CARD_VIEW_QUERY = "(max-width: 1023px)";

function isSortKey(id: string): id is SortKey {
  return SORTABLE_COLUMNS.some((column) => column.id === id);
}

function SkeletonRows({ count = 6, colSpan }: { count?: number; colSpan: number }) {
  return (
    <>
      {Array.from({ length: count }).map((_, index) => (
        <tr className="skeleton-row" key={index}>
          <td colSpan={colSpan}>
            <span className="skeleton-line" />
          </td>
        </tr>
      ))}
    </>
  );
}

export default function RecordsTable({
  zone,
  records,
  total,
  page,
  perPage,
  loading,
  fetching,
  error,
  filters,
  selectedIds,
  selectionSummary,
  selectionScopeActions,
  selectionScopeBusy = false,
  selectionScopeError = null,
  selectionPageDisabledReason = null,
  onFilters,
  onPage,
  onToggle,
  onToggleAll,
  onEdit,
  onDelete,
  onExport,
  onRetry,
  onStickyFooterHeight,
  bulkSlot,
  locked = false,
  footerSticky = true,
  elevatedPopovers = false,
}: Props) {
  const [query, setQuery] = useState(filters.search);
  const [setFooterRef, stickyFooterHeight] = useStickyFooterHeight();
  const filterConditions = filters.conditions ?? EMPTY_RECORD_CONDITION_STATE;
  const normalizedConditions = normalizeFilterConditionState(
    filterConditions,
    RECORD_CONDITION_SPEC,
  );
  const conditionCount = normalizedConditions.conditions.length;
  const conditionFilter = useFilterConditions({
    spec: RECORD_CONDITION_SPEC,
    applied: filterConditions,
    onChange: (next) => onFilters({ conditions: next }),
  });
  const conditionOverlapNotice =
    (filters.type !== "ALL" &&
      normalizedConditions.conditions.some(
        (condition) => condition.field === "type",
      )) ||
    (filters.proxied !== "all" &&
      normalizedConditions.conditions.some(
        (condition) => condition.field === "proxied",
      ))
      ? "快捷筛选中已有同字段条件，结果需同时满足快捷筛选与条件筛选。"
      : undefined;

  useEffect(() => {
    onStickyFooterHeight?.(stickyFooterHeight);
  }, [onStickyFooterHeight, stickyFooterHeight]);
  useEffect(() => {
    if (locked && conditionFilter.open) conditionFilter.closePanel("close");
  }, [locked, conditionFilter.open, conditionFilter.closePanel]);
  const prefs = useTablePreferences({
    storageKey: RECORDS_COLS_STORAGE_KEY,
    columns: RECORD_COLUMNS,
    optionalColumns: OPTIONAL_RECORD_COLUMNS,
  });
  const isCardView = useMediaQuery(RECORDS_CARD_VIEW_QUERY);
  const columns = prefs.visibleColumns;
  const visibleKeys = new Set(columns.map((column) => column.key));
  const drag = useColumnOrderDrag<RecordColumnId>({
    getLabel: (key) =>
      RECORD_COLUMNS.find((column) => column.key === key)?.label ?? key,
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
    columns: RECORD_COLUMNS,
    setWidth: prefs.setWidth,
  });
  const fitUnavailableReason = loading
    ? "正在读取记录，加载完成后可用"
    : isCardView
      ? "当前为卡片视图，切换到表格视图后可用"
      : null;
  const minWidth = tableMinWidth(columns, prefs.prefs.widths, fixedWidth);

  useEffect(() => {
    setQuery(filters.search);
  }, [filters.search]);

  useEffect(() => {
    if (query === filters.search) return;
    const timer = window.setTimeout(() => onFilters({ search: query }), 150);
    return () => window.clearTimeout(timer);
  }, [query, filters.search, onFilters]);

  const rawSort = filters.sort.trim();
  const rawKey = rawSort.startsWith("-") ? rawSort.slice(1) : rawSort;
  const sortKey = isSortKey(rawKey) ? rawKey : null;
  const sortDesc = rawSort.startsWith("-");
  const allSelected =
    records.length > 0 && records.every((record) => selectedIds.has(record.id));
  const partiallySelected =
    records.some((record) => selectedIds.has(record.id)) && !allSelected;
  const pageCount = Math.max(1, Math.ceil(total / Math.max(1, perPage)));
  const start = total === 0 ? 0 : (page - 1) * perPage + 1;
  const end = Math.min(total, (page - 1) * perPage + records.length);
  const hasFilters =
    filters.search.trim() !== "" ||
    filters.type !== "ALL" ||
    filters.proxied !== "all" ||
    conditionCount > 0 ||
    query.trim() !== "";
  const pageSelectionLabel = allSelected
    ? `取消本页已选 ${records.length} 条记录`
    : `选择本页全部 ${records.length} 条记录`;
  const resolvedPageSelectionDisabledReason =
    locked
      ? "右侧面板打开中，请先关闭"
      : loading
        ? "正在读取记录…"
        : selectionPageDisabledReason ??
          (records.length === 0 ? "当前页没有可选择记录" : null);
  const exportDisabledReason = locked
    ? "右侧面板打开中，请先关闭"
    : selectedIds.size > MAX_RECORD_EXPORT
      ? `单次最多导出 ${MAX_RECORD_EXPORT} 条记录，当前已选 ${selectedIds.size} 条；请缩小选择范围。`
      : total === 0 && selectedIds.size === 0
        ? "当前筛选结果为空，没有可导出的记录"
        : null;

  function changeSort(key: SortKey) {
    // 两态：新列从升序开始，同列在升序/降序间切换；回到默认顺序用“重置排序”。
    const next = sortKey !== key ? key : sortDesc ? key : `-${key}`;
    onFilters({ sort: next });
  }

  function clearFilters() {
    setQuery("");
    onFilters({
      search: "",
      type: "ALL",
      proxied: "all",
      conditions: EMPTY_RECORD_CONDITION_STATE,
    });
  }

  const emptyTitle = error
    ? "记录加载失败"
    : !zone
      ? "未选择域名"
      : hasFilters
        ? "没有匹配记录"
        : "该域名暂无记录";
  const emptyCopy = error
    ? error
    : !zone
      ? "先在顶部选择账号与域名，或添加一个新域名。"
      : hasFilters
        ? "调整搜索或筛选条件，或清除过滤后重试。"
        : "点击页头的新增记录，或刷新后重试。";

  return (
    <section
      className="records-panel"
      aria-label="DNS 记录"
      aria-busy={loading}
      aria-disabled={locked || undefined}
      tabIndex={-1}
      data-focus-fallback
      data-locked={locked ? "true" : undefined}
    >
      <div className="records-toolbar">
        <label className="search-field">
          <Search size={15} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索名称或内容"
            aria-label="搜索记录"
            disabled={locked}
          />
        </label>
        <label className="compact-select">
          <span className="sr-only">记录类型</span>
          <select
            value={filters.type}
            disabled={locked}
            onChange={(event) => onFilters({ type: event.target.value })}
          >
            <option value="ALL">全部类型</option>
            <option value="A">A</option>
            <option value="AAAA">AAAA</option>
            <option value="CNAME">CNAME</option>
            <option value="MX">MX</option>
            <option value="TXT">TXT</option>
          </select>
        </label>
        <label className="compact-select">
          <span className="sr-only">代理状态</span>
          <select
            value={filters.proxied}
            disabled={locked}
            onChange={(event) => onFilters({ proxied: event.target.value })}
          >
            <option value="all">全部代理</option>
            <option value="proxied">已代理</option>
            <option value="dnsonly">仅 DNS</option>
          </select>
        </label>
        <FilterConditionsTrigger
          buttonRef={conditionFilter.triggerRef}
          open={conditionFilter.open}
          count={conditionCount}
          disabled={locked}
          onClick={conditionFilter.toggle}
        />
        <label className="compact-select sort-select">
          <span className="sr-only">排序</span>
          <select
            value={sortKey ? rawSort : ""}
            disabled={locked}
            onChange={(event) => onFilters({ sort: event.target.value })}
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
            onClick={() => onFilters({ sort: "" })}
            disabled={locked}
          >
            <RotateCcw size={14} aria-hidden="true" /> 重置排序
          </button>
        )}
        <TableDisplayControl
          prefs={prefs}
          columns={RECORD_COLUMNS}
          optionalColumns={OPTIONAL_RECORD_COLUMNS}
          fit={fit}
          fitUnavailableReason={fitUnavailableReason}
          disabled={locked}
          elevated={elevatedPopovers}
        />
        <SelectionScopeControl
          summary={selectionSummary}
          actions={selectionScopeActions}
          busy={selectionScopeBusy}
          error={selectionScopeError}
          className="button ghost"
        />
        <ReasonTooltipButton
          type="button"
          className="button ghost records-card-select-page"
          onClick={() => onToggleAll(records)}
          disabled={Boolean(resolvedPageSelectionDisabledReason)}
          disabledReason={resolvedPageSelectionDisabledReason}
          title={
            resolvedPageSelectionDisabledReason
              ? undefined
              : "只切换当前页可选项，保留其他页与筛选外已选"
          }
          data-records-card-select-page=""
        >
          <ListChecks size={15} aria-hidden="true" />
          {pageSelectionLabel}
        </ReasonTooltipButton>
        <span className="fetch-state" aria-live="polite">
          {fetching ? (
            <>
              <Loader2 size={13} className="spin" /> 加载中
            </>
          ) : (
            `${total} 条`
          )}
        </span>
        <ReasonTooltipButton
          type="button"
          className="button ghost"
          onClick={onExport}
          disabled={Boolean(exportDisabledReason)}
          disabledReason={exportDisabledReason}
          title={
            exportDisabledReason
              ? undefined
              : selectedIds.size > 0
                ? "导出所选记录"
                : "导出当前筛选范围"
          }
        >
          <Download size={15} aria-hidden="true" /> 导出
        </ReasonTooltipButton>
      </div>

      <span className="sr-only" role="status" aria-live="polite">
        {drag.liveMessage}
      </span>

      {conditionCount > 0 && (
        <div className="table-chips-row" aria-label="生效筛选">
          <FilterConditionChips
            state={filterConditions}
            spec={RECORD_CONDITION_SPEC}
            onEdit={(index) => conditionFilter.openPanel(index)}
            onRemove={conditionFilter.removeAt}
            onClearAll={conditionFilter.clearAll}
          />
        </div>
      )}

      {conditionFilter.open && !locked && (
        <FilterConditionsPanel
          anchorRef={conditionFilter.triggerRef}
          spec={RECORD_CONDITION_SPEC}
          draft={conditionFilter.draft}
          appliedCount={conditionCount}
          focusConditionId={conditionFilter.focusConditionId}
          notice={conditionOverlapNotice}
          elevated={elevatedPopovers}
          onChange={conditionFilter.setDraft}
          onApply={conditionFilter.apply}
          onClearAll={conditionFilter.clearAll}
          onClose={conditionFilter.closePanel}
        />
      )}

      {error && records.length > 0 && (
        <div className="error-inline">
          刷新失败：{error}
          <button className="link-button" onClick={onRetry}>
            重试
          </button>
        </div>
      )}

      <div className="table-wrap" role="region" aria-label="DNS 记录列表" tabIndex={0}>
        <table
          ref={tableRef}
          className="records-table"
          style={{ minWidth }}
        >
          <caption className="sr-only">
            DNS 记录列表。拖动表头整格调整列顺序；拖动表头右缘的短分隔线或聚焦后使用方向键调整列宽；打开“显示选项”管理显示列、列顺序与列宽。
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
            onSort={(key) => {
              if (isSortKey(key)) changeSort(key);
            }}
            prefs={prefs}
            onPreviewWidth={previewWidth}
            onAutoFitColumn={fit.fitColumn}
            drag={drag}
            selection={{
              allSelected,
              partiallySelected,
              disabled: Boolean(resolvedPageSelectionDisabledReason),
              disabledReason:
                resolvedPageSelectionDisabledReason ?? undefined,
              busy: loading || locked,
              onToggleAll: () => onToggleAll(records),
              label: pageSelectionLabel,
            }}
          />
          <tbody>
            {loading ? (
              <SkeletonRows colSpan={columns.length + 3} />
            ) : (
              records.map((record) => {
                const selected = selectedIds.has(record.id);
                return (
                  <tr
                    key={record.id}
                    className={selected ? "selected" : ""}
                    onClick={locked ? undefined : () => onToggle(record)}
                  >
                    <td
                      className="check-cell"
                      onClick={(event) => event.stopPropagation()}
                    >
                      <label className="checkbox-hit">
                        <input
                          type="checkbox"
                          checked={selected}
                          disabled={locked}
                          onChange={() => onToggle(record)}
                          aria-label={`选择 ${shortName(record.name, zone)}`}
                        />
                      </label>
                    </td>
                    {columns.map((column) => {
                      switch (column.key) {
                        case "name":
                          return (
                            <td key={column.key} className="name-cell">
                              <span className="record-name" title={record.name}>
                                {shortName(record.name, zone)}
                                {zoneSuffix(record.name, zone) && (
                                  <span className="record-zone">
                                    {zoneSuffix(record.name, zone)}
                                  </span>
                                )}
                              </span>
                              {record.name.startsWith("*") &&
                                shortName(record.name, zone) !== "*" && (
                                  <span className="wildcard-mark">*</span>
                                )}
                            </td>
                          );
                        case "type":
                          return (
                            <td key={column.key}>
                              <span className={`type-pill ${typeClass(record.type)}`}>
                                {record.type}
                              </span>
                            </td>
                          );
                        case "content":
                          return (
                            <td
                              key={column.key}
                              className="content-cell"
                              title={record.content}
                            >
                              <code>{record.content}</code>
                            </td>
                          );
                        case "proxied":
                          return (
                            <td key={column.key}>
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
                          );
                        case "ttl":
                          return (
                            <td key={column.key}>
                              {record.ttl === 1 ? "自动" : record.ttl}
                            </td>
                          );
                        case "comment":
                          return (
                            <td
                              key={column.key}
                              className="comment-cell"
                              title={record.comment}
                            >
                              {record.comment || <span className="muted">—</span>}
                            </td>
                          );
                        default:
                          return null;
                      }
                    })}
                    <td className="filler-cell" aria-hidden="true" />
                    <td
                      className="sticky-action"
                      onClick={(event) => event.stopPropagation()}
                    >
                      <span className="row-actions">
                        <button
                          type="button"
                          className="row-action"
                          disabled={locked}
                          onClick={() => onEdit(record)}
                        >
                          <Pencil size={13} aria-hidden="true" /> 编辑
                        </button>
                        <button
                          type="button"
                          className="row-action danger"
                          disabled={locked}
                          onClick={() => onDelete(record)}
                        >
                          <Trash2 size={13} aria-hidden="true" /> 删除
                        </button>
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
        {!loading && records.length === 0 && (
          <div className="empty-state">
            <p className="empty-title">{emptyTitle}</p>
            <p className="empty-copy">{emptyCopy}</p>
            {error ? (
              <button className="button" onClick={onRetry} disabled={locked}>
                重试
              </button>
            ) : (
              hasFilters && (
                <button
                  className="button"
                  onClick={clearFilters}
                  disabled={locked}
                >
                  清除过滤
                </button>
              )
            )}
          </div>
        )}
      </div>

      <div className="record-cards" aria-label="DNS 记录卡片">
        {loading &&
          Array.from({ length: 3 }).map((_, index) => (
            <div className="record-card skeleton-card" key={index}>
              <span className="skeleton-line" />
              <span className="skeleton-line short" />
            </div>
          ))}
        {!loading &&
          records.map((record) => {
            const selected = selectedIds.has(record.id);
            const showMeta =
              visibleKeys.has("proxied") ||
              visibleKeys.has("ttl") ||
              (visibleKeys.has("comment") && Boolean(record.comment));
            return (
              <article
                key={record.id}
                className={`record-card ${selected ? "selected" : ""}`}
                onClick={locked ? undefined : () => onToggle(record)}
              >
                <div className="record-card-head">
                  <label
                    className="checkbox-hit"
                    onClick={(event) => event.stopPropagation()}
                  >
                    <input
                      type="checkbox"
                      checked={selected}
                      disabled={locked}
                      onChange={() => onToggle(record)}
                      aria-label={`选择 ${shortName(record.name, zone)}`}
                    />
                  </label>
                  <strong className="record-name">
                    {shortName(record.name, zone)}
                  </strong>
                  {visibleKeys.has("type") && (
                    <span className={`type-pill ${typeClass(record.type)}`}>
                      {record.type}
                    </span>
                  )}
                </div>
                {visibleKeys.has("content") && (
                  <code className="record-card-content">{record.content}</code>
                )}
                {showMeta && (
                  <div className="record-card-meta">
                    {visibleKeys.has("proxied") && (
                      <span>{record.proxied ? "已代理" : "仅 DNS"}</span>
                    )}
                    {visibleKeys.has("ttl") && (
                      <span>TTL {record.ttl === 1 ? "自动" : record.ttl}</span>
                    )}
                    {visibleKeys.has("comment") && record.comment && (
                      <span>备注 {record.comment}</span>
                    )}
                  </div>
                )}
                <div className="record-card-actions">
                  <button
                    type="button"
                    className="row-action"
                    disabled={locked}
                    onClick={(event) => {
                      event.stopPropagation();
                      onEdit(record);
                    }}
                  >
                    <Pencil size={13} aria-hidden="true" /> 编辑
                  </button>
                  <button
                    type="button"
                    className="row-action danger"
                    disabled={locked}
                    onClick={(event) => {
                      event.stopPropagation();
                      onDelete(record);
                    }}
                  >
                    <Trash2 size={13} aria-hidden="true" /> 删除
                  </button>
                </div>
              </article>
            );
          })}
        {!loading && records.length === 0 && (
          <div className="empty-state">
            <p className="empty-title">{emptyTitle}</p>
            <p className="empty-copy">{emptyCopy}</p>
            {error ? (
              <button className="button" onClick={onRetry} disabled={locked}>
                重试
              </button>
            ) : (
              hasFilters && (
                <button
                  className="button"
                  onClick={clearFilters}
                  disabled={locked}
                >
                  清除过滤
                </button>
              )
            )}
          </div>
        )}
      </div>

      {bulkSlot}

      <TableFooter
        className="records-footer"
        footerRef={setFooterRef}
        sticky={footerSticky}
        summary={
          <>
            {total === 0
              ? "共 0 条"
              : `第 ${start}–${end} 条，共 ${total} 条`}{" "}
            · {zone || "未选择域名"}
          </>
        }
        pageSize={{
          value: perPage,
          options: TABLE_PAGE_SIZES,
          onChange: (size) => onFilters({ perPage: size }),
          disabled: loading || locked,
        }}
        pagination={
          <TablePagination
            page={page}
            totalPages={pageCount}
            onPageChange={(next) => onPage(next)}
            label="DNS 记录分页"
            disabled={loading || locked}
          />
        }
      />
    </section>
  );
}
