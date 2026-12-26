import {
  ChevronDown,
  ChevronUp,
  Columns3,
  Info,
  RotateCcw,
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
  anchorRef,
  onClose,
}: {
  prefs: TablePrefsController<C, O>;
  columns: readonly C[];
  optionalColumns: readonly O[];
  anchorRef?: RefObject<HTMLButtonElement | null>;
  onClose: () => void;
}) {
  const widths = prefs.prefs.widths as Record<string, number>;
  const widthsAreDefault = columns.every(
    (column) => widths[column.key] === column.width,
  );
  const orderIsDefault =
    prefs.prefs.columnOrder.length === columns.length &&
    columns.every(
      (column, index) => prefs.prefs.columnOrder[index] === column.key,
    );
  const fixedLabels = columns
    .filter((column) => column.required)
    .map((column) => column.label)
    .join("、");
  const [activeTab, setActiveTab] = useState<DisplayTab>("columns");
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

  return (
    <AnchoredPopover
      className="display-panel"
      label="显示选项"
      anchorRef={anchorRef}
      fallbackAnchorRef={previousFocusRef}
      maxWidth={360}
      onDismiss={handleDismiss}
    >
      <span className="sr-only" role="status" aria-live="polite">
        {announcement}
      </span>
      <div className="display-head">
        <div className="panel-title">显示选项</div>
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
            <span>固定</span>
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
        <div className="display-guide">
          <div className="display-guide-title">
            <Info size={14} aria-hidden="true" />
            操作说明
          </div>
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
        </div>
      </div>

      <div
        className="display-body"
        id={panelId("widths")}
        role="tabpanel"
        aria-labelledby={tabId("widths")}
        hidden={activeTab !== "widths"}
      >
        <div className="display-guide">
          <div className="display-guide-title">
            <Info size={14} aria-hidden="true" />
            操作说明
          </div>
          <ul className="display-guide-list">
            <li>
              <span className="display-guide-label">鼠标：</span>
              拖动表头右缘的短分隔线调整列宽；双击分隔线恢复该列默认宽度。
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
        </div>
      </div>

      <div className="panel-actions display-footer">
        {activeTab === "order" ? (
          <button
            className="button ghost"
            type="button"
            disabled={orderIsDefault}
            title="仅恢复默认列顺序，不改变显示列与列宽"
            onClick={restoreOrder}
          >
            <RotateCcw size={13} aria-hidden="true" /> 恢复默认列顺序
          </button>
        ) : activeTab === "widths" ? (
          <button
            className="button ghost"
            type="button"
            disabled={widthsAreDefault}
            title="仅恢复默认列宽，不改变显示列与列顺序"
            onClick={restoreWidths}
          >
            <RotateCcw size={13} aria-hidden="true" /> 恢复默认列宽
          </button>
        ) : null}
        <div className="display-footer-end">
          <button
            className="button ghost"
            type="button"
            title="恢复显示列、列顺序与列宽的默认设置"
            onClick={restoreAll}
          >
            恢复全部默认
          </button>
          <button className="button" type="button" onClick={handleDone}>
            完成
          </button>
        </div>
      </div>
    </AnchoredPopover>
  );
}
