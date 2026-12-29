import {
  Check,
  ChevronDown,
  ChevronUp,
  Columns3,
  Info,
  RefreshCcw,
  RotateCcw,
  Wand2,
} from "lucide-react";
import {
  type KeyboardEvent,
  type RefObject,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import type {
  BaseColumnConfig,
  TablePrefsController,
} from "./table-preferences";
import type { ColumnAutoFitController } from "./useColumnAutoFit";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "./AnchoredPopover";

type DisplayTab = "columns" | "order" | "widths";

const DISPLAY_TABS: readonly { key: DisplayTab; label: string }[] = [
  { key: "columns", label: "显示列" },
  { key: "order", label: "列顺序" },
  { key: "widths", label: "列宽" },
];

export function DisplayPanel<
  C extends BaseColumnConfig<string>,
  O extends string,
>({
  prefs,
  columns,
  optionalColumns,
  fit,
  fitUnavailableReason,
  anchorRef,
  elevated = false,
  onClose,
}: {
  prefs: TablePrefsController<C, O>;
  columns: readonly C[];
  optionalColumns: readonly O[];
  fit?: ColumnAutoFitController<C["key"]>;
  fitUnavailableReason?: string | null;
  anchorRef?: RefObject<HTMLElement | null>;
  elevated?: boolean;
  onClose: () => void;
}) {
  const widths = prefs.prefs.widths as Record<string, number>;
  const defaultWidths = prefs.defaults.widths as Record<string, number>;
  const widthsAreDefault = columns.every(
    (column) => widths[column.key] === defaultWidths[column.key],
  );
  const orderIsDefault =
    prefs.prefs.columnOrder.length === columns.length &&
    columns.every(
      (_, index) =>
        prefs.prefs.columnOrder[index] === prefs.defaults.columnOrder[index],
    );
  const columnsAreDefault = optionalColumns.every(
    (key) => prefs.prefs.columns[key] === prefs.defaults.columns[key],
  );
  const allAreDefault = widthsAreDefault && orderIsDefault && columnsAreDefault;
  const fixedLabels = columns
    .filter((column) => column.required)
    .map((column) => column.label)
    .join("、");
  const [activeTab, setActiveTab] = useState<DisplayTab>("columns");
  const [guideOpen, setGuideOpen] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const baseId = useId();
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const moveButtons = useRef(new Map<string, HTMLButtonElement>());

  useEffect(() => {
    const active = document.activeElement;
    previousFocusRef.current =
      anchorRef?.current ??
      (active instanceof HTMLElement && active !== document.body ? active : null);
  }, [anchorRef]);

  function tabId(key: DisplayTab) {
    return `${baseId}-tab-${key}`;
  }

  function panelId(key: DisplayTab) {
    return `${baseId}-panel-${key}`;
  }

  const guideId = `${baseId}-guide`;
  const fitNoteId = `${baseId}-fit-note`;
  const fitReason =
    fitUnavailableReason?.trim() ||
    (!fit ? "当前表格不支持自适应列宽" : "");
  const canFit = Boolean(fit) && !fitReason;
  const hiddenColumns = new Set(
    columns
      .filter(
        (column) =>
          !column.required &&
          !prefs.prefs.columns[column.key as unknown as O],
      )
      .map((column) => column.key),
  );
  const fitNotice =
    fitReason ||
    (hiddenColumns.size > 0
      ? "隐藏列不参与自适应，重新显示后可单独设置。"
      : null);

  function handleFitColumn(column: C) {
    if (!canFit || !fit || hiddenColumns.has(column.key)) return;
    const target = fit.fitColumn(column.key);
    if (target === null) {
      setAnnouncement(`未能计算“${column.label}”列的最适合宽度`);
      return;
    }
    setAnnouncement(
      `已按当前页内容将“${column.label}”列宽设为 ${target}px`,
    );
  }

  function handleFitAll() {
    if (!canFit || !fit) return;
    const count = fit.fitVisible();
    if (count <= 0) {
      setAnnouncement("当前页没有可自适应列宽的可见列");
      return;
    }
    setAnnouncement(`已按当前页内容自适应 ${count} 个可见列`);
  }

  function handleTabKeyDown(
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % DISPLAY_TABS.length;
    else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + DISPLAY_TABS.length) % DISPLAY_TABS.length;
    } else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = DISPLAY_TABS.length - 1;
    if (nextIndex === null) return;
    event.preventDefault();
    const nextTab = DISPLAY_TABS[nextIndex];
    if (!nextTab) return;
    setActiveTab(nextTab.key);
    window.requestAnimationFrame(() => {
      document.getElementById(tabId(nextTab.key))?.focus();
    });
  }

  function setMoveButtonRef(
    key: C["key"],
    direction: -1 | 1,
    node: HTMLButtonElement | null,
  ) {
    const refKey = `${key}:${direction}`;
    if (node) moveButtons.current.set(refKey, node);
    else moveButtons.current.delete(refKey);
  }

  function moveColumn(key: C["key"], direction: -1 | 1) {
    const index = prefs.prefs.columnOrder.indexOf(key);
    const targetIndex = index + direction;
    if (
      index < 0 ||
      targetIndex < 0 ||
      targetIndex >= prefs.prefs.columnOrder.length
    ) {
      return;
    }
    const column = columns.find((item) => item.key === key);
    prefs.moveColumn(key, direction);
    const focusDirection =
      targetIndex === 0
        ? 1
        : targetIndex === prefs.prefs.columnOrder.length - 1
          ? -1
          : direction;
    window.requestAnimationFrame(() => {
      moveButtons.current.get(`${key}:${focusDirection}`)?.focus();
    });
    setAnnouncement(
      `已将“${column?.label ?? key}”移动到第 ${targetIndex + 1} 列，共 ${columns.length} 列`,
    );
  }

  function focusActiveTab() {
    window.requestAnimationFrame(() => {
      document.getElementById(tabId(activeTab))?.focus();
    });
  }

  function restoreColumns() {
    prefs.resetColumns();
    setAnnouncement("已恢复默认显示列");
    focusActiveTab();
  }

  function restoreOrder() {
    prefs.resetOrder();
    setAnnouncement(`已恢复默认列顺序，共 ${columns.length} 列`);
    focusActiveTab();
  }

  function restoreWidths() {
    prefs.resetWidths();
    setAnnouncement("已恢复默认列宽");
    focusActiveTab();
  }

  function restoreAll() {
    prefs.reset();
    setAnnouncement("已恢复全部默认设置");
  }

  function closeAndRestoreFocus() {
    const target = anchorRef?.current ?? previousFocusRef.current;
    onClose();
    window.requestAnimationFrame(() => {
      if (target?.isConnected) target.focus();
    });
  }

  function handleDone() {
    closeAndRestoreFocus();
  }

  function handleDismiss(reason: PopoverDismissReason) {
    if (reason === "escape") {
      closeAndRestoreFocus();
      return;
    }
    // 点击外部时让焦点自然落到被点击元素，不把焦点抢回触发按钮。
    onClose();
  }

  const resetLabel =
    activeTab === "order"
      ? "恢复默认列顺序"
      : activeTab === "widths"
        ? "恢复默认列宽"
        : "恢复默认显示列";
  const resetDisabled =
    activeTab === "order"
      ? orderIsDefault
      : activeTab === "widths"
        ? widthsAreDefault
        : columnsAreDefault;
  const resetTitle =
    activeTab === "order"
      ? "仅恢复默认列顺序，不改变显示列与列宽"
      : activeTab === "widths"
        ? "仅恢复默认列宽，不改变显示列与列顺序"
        : "仅恢复默认显示列，不改变列顺序与列宽";

  return (
    <AnchoredPopover
      className="display-panel"
      label="显示选项"
      anchorRef={anchorRef}
      fallbackAnchorRef={previousFocusRef}
      maxWidth={360}
      elevated={elevated}
      onDismiss={handleDismiss}
    >
      <span className="sr-only" role="status" aria-live="polite">
        {announcement}
      </span>
      <div className="display-head">
        <div className="panel-title">显示选项</div>
        <button
          type="button"
          className="display-help-toggle"
          aria-expanded={guideOpen}
          aria-controls={guideId}
          aria-label={guideOpen ? "收起操作说明" : "展开操作说明"}
          title={guideOpen ? "收起操作说明" : "操作说明"}
          onClick={() => setGuideOpen((open) => !open)}
        >
          <Info size={15} aria-hidden="true" />
        </button>
      </div>

      <div
        className="display-tabs"
        role="tablist"
        aria-label="显示选项分区"
      >
        {DISPLAY_TABS.map((tab, index) => (
          <button
            key={tab.key}
            id={tabId(tab.key)}
            className="display-tab"
            type="button"
            role="tab"
            aria-selected={activeTab === tab.key}
            aria-controls={panelId(tab.key)}
            tabIndex={activeTab === tab.key ? 0 : -1}
            onClick={() => setActiveTab(tab.key)}
            onKeyDown={(event) => handleTabKeyDown(event, index)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        id={guideId}
        className="display-guide"
        role="note"
        aria-label="操作说明"
        hidden={!guideOpen}
      >
        {activeTab === "columns" ? (
          <ul className="display-guide-list">
            <li>
              <span className="display-guide-label">显示列：</span>
              勾选可选列即时生效；固定列不可隐藏。
            </li>
            <li>
              <span className="display-guide-label">保存与恢复：</span>
              显示列与列顺序、列宽共同保存；底栏“恢复默认显示列”只重置显隐，“恢复全部默认”会重置显示列、列顺序与列宽。
            </li>
          </ul>
        ) : activeTab === "order" ? (
          <ul className="display-guide-list">
            <li>
              <span className="display-guide-label">拖动表头：</span>
              鼠标拖动表头整格排序；触屏或键盘使用每行右侧的上移/下移箭头。
            </li>
            <li>
              <span className="display-guide-label">固定与隐藏：</span>
              选择列、操作列与填充列不参与排序；隐藏列保留在列表中，重新显示后保持相对位置。
            </li>
            <li>
              <span className="display-guide-label">恢复范围：</span>
              底栏“恢复默认列顺序”只重置顺序；“恢复全部默认”会同时重置显示列、列顺序与列宽。
            </li>
          </ul>
        ) : (
          <ul className="display-guide-list">
            <li>
              <span className="display-guide-label">鼠标与双击：</span>
              拖动表头右缘的短分隔线调整列宽；双击分隔线按表头和当前页内容自适应为最适合列宽。
            </li>
            <li>
              <span className="display-guide-label">最适合：</span>
              列宽页签可逐列点击“最适合”或顶部“全部自适应”，结果夹取到该列最小/最大范围；隐藏列、卡片视图与加载中不可自适应。
            </li>
            <li>
              <span className="display-guide-label">键盘：</span>聚焦分隔线后，方向键{" "}
              <span className="display-shortcut">
                <kbd className="display-key">←</kbd>/
                <kbd className="display-key">→</kbd> 每次 8px
              </span>
              ；{" "}
              <span className="display-shortcut">
                <kbd className="display-key">Shift</kbd> +{" "}
                <kbd className="display-key">←</kbd>/
                <kbd className="display-key">→</kbd> 每次 32px
              </span>
              ；{" "}
              <span className="display-shortcut">
                <kbd className="display-key">Home</kbd>/
                <kbd className="display-key">End</kbd> 到最小/最大
              </span>
              ；{" "}
              <span className="display-shortcut">
                <kbd className="display-key">Enter</kbd> 恢复默认
              </span>
              ，{" "}
              <span className="display-shortcut">
                <kbd className="display-key">Esc</kbd> 取消拖动
              </span>
              。
            </li>
            <li>
              <span className="display-guide-label">恢复范围：</span>
              底栏“恢复默认列宽”只重置列宽；“恢复全部默认”会同时重置显示列、列顺序与列宽。
            </li>
          </ul>
        )}
      </div>

      <div
        className="display-body"
        id={panelId("columns")}
        role="tabpanel"
        aria-labelledby={tabId("columns")}
        hidden={activeTab !== "columns"}
      >
        <div className="display-list">
          <div className="display-section-label">可见列</div>
          <div className="display-item locked">
            <Columns3 size={14} aria-hidden="true" />
            <span>{fixedLabels}</span>
            <span className="display-locked-tag">固定</span>
          </div>
          {optionalColumns.map((key) => {
            const column = columns.find((item) => item.key === key);
            if (!column) return null;
            return (
              <label className="display-item" key={key}>
                <input
                  type="checkbox"
                  checked={prefs.prefs.columns[key]}
                  onChange={(event) =>
                    prefs.setVisible(key, event.target.checked)
                  }
                />
                <span>{column.label}</span>
              </label>
            );
          })}
        </div>
      </div>

      <div
        className="display-body"
        id={panelId("order")}
        role="tabpanel"
        aria-labelledby={tabId("order")}
        hidden={activeTab !== "order"}
      >
        <div className="order-list">
          {prefs.prefs.columnOrder.map((key, index) => {
            const column = columns.find((item) => item.key === key);
            if (!column) return null;
            const hidden =
              !column.required && !prefs.prefs.columns[column.key as O];
            return (
              <div className="order-row" key={key}>
                <span className="order-name" title={column.label}>
                  {column.label}
                  {hidden ? "（隐藏）" : ""}
                </span>
                <span className="order-actions">
                  <button
                    ref={(node) => setMoveButtonRef(key, -1, node)}
                    className="display-move"
                    type="button"
                    aria-label={`上移${column.label}`}
                    title={`上移${column.label}`}
                    disabled={index === 0}
                    onClick={() => moveColumn(key, -1)}
                  >
                    <ChevronUp size={13} aria-hidden="true" />
                  </button>
                  <button
                    ref={(node) => setMoveButtonRef(key, 1, node)}
                    className="display-move"
                    type="button"
                    aria-label={`下移${column.label}`}
                    title={`下移${column.label}`}
                    disabled={index === prefs.prefs.columnOrder.length - 1}
                    onClick={() => moveColumn(key, 1)}
                  >
                    <ChevronDown size={13} aria-hidden="true" />
                  </button>
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div
        className="display-body"
        id={panelId("widths")}
        role="tabpanel"
        aria-labelledby={tabId("widths")}
        hidden={activeTab !== "widths"}
      >
        <div className="display-width-toolbar">
          <div className="display-section-label">列宽调整</div>
          <button
            className="button ghost display-fit-all"
            type="button"
            disabled={!canFit}
            aria-describedby={fitNotice ? fitNoteId : undefined}
            title={
              fitReason || "按表头和当前页可见内容自适应所有可见列"
            }
            onClick={handleFitAll}
            data-display-fit-all=""
          >
            <Wand2 size={12} aria-hidden="true" /> 全部自适应
          </button>
        </div>
        {fitNotice ? (
          <p className="display-fit-note" id={fitNoteId} role="note">
            {fitNotice}
          </p>
        ) : null}
        <div className="display-list">
          {columns.map((column) => {
            const hidden = hiddenColumns.has(column.key);
            const disabledReason =
              fitReason ||
              (hidden
                ? "隐藏列不参与自适应"
                : !fit
                  ? "当前表格不支持自适应列宽"
                  : null);
            return (
              <div
                className="display-item display-width-row"
                key={column.key}
                data-display-width-key={column.key}
              >
                <span className="display-width-name" title={column.label}>
                  {column.label}
                  {hidden ? (
                    <span className="display-width-tag">（隐藏）</span>
                  ) : null}
                </span>
                <span className="display-width-value">
                  {widths[column.key] ?? column.width}px
                  <span className="display-width-range">
                    {column.min}–{column.max}px
                  </span>
                </span>
                <button
                  className="button ghost display-fit-column"
                  type="button"
                  disabled={Boolean(disabledReason)}
                  aria-label={
                    hidden
                      ? `最适合${column.label}列宽（隐藏列不可用）`
                      : `最适合${column.label}列宽`
                  }
                  aria-describedby={
                    disabledReason && fitNotice ? fitNoteId : undefined
                  }
                  title={
                    disabledReason ||
                    `按当前页内容将${column.label}设为最适合列宽`
                  }
                  onClick={() => handleFitColumn(column)}
                  data-display-fit-column={column.key}
                >
                  <Wand2 size={12} aria-hidden="true" /> 最适合
                </button>
              </div>
            );
          })}
        </div>
      </div>

      <div className="panel-actions display-footer">
        <button
          className="button ghost display-footer-reset"
          type="button"
          disabled={resetDisabled}
          title={resetTitle}
          onClick={
            activeTab === "order"
              ? restoreOrder
              : activeTab === "widths"
                ? restoreWidths
                : restoreColumns
          }
        >
          <RotateCcw size={13} aria-hidden="true" /> {resetLabel}
        </button>
        <div className="display-footer-end">
          <button
            className="button ghost"
            type="button"
            disabled={allAreDefault}
            title="恢复显示列、列顺序与列宽的默认设置"
            onClick={restoreAll}
          >
            <RefreshCcw size={13} aria-hidden="true" /> 恢复全部默认
          </button>
          <button
            className="button primary"
            type="button"
            onClick={handleDone}
          >
            <Check size={14} aria-hidden="true" /> 完成
          </button>
        </div>
      </div>
    </AnchoredPopover>
  );
}
