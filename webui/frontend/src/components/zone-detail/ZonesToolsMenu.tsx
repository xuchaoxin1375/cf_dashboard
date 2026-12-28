import {
  ChevronDown,
  FileText,
  MoreHorizontal,
  Search,
  Trash2,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "../table/AnchoredPopover";

type ZoneToolKey = "find" | "list-removal" | "moved-removal";

type ZoneToolItem = {
  key: ZoneToolKey;
  label: string;
  description: string;
  icon: typeof Search;
  danger?: boolean;
  dataAttribute: string;
  onSelect: () => void;
};

/** 域名管理页工具菜单：收纳低频的跨账号查找与清理任务，保留高频主操作在页头。 */
export default function ZonesToolsMenu({
  onFind,
  onListRemoval,
  onMovedRemoval,
}: {
  onFind: () => void;
  onListRemoval: () => void;
  onMovedRemoval: () => void;
}) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const pendingFocusRef = useRef<number | null>(null);
  const menuId = useId();

  const groups: Array<{
    key: string;
    label: string;
    items: ZoneToolItem[];
  }> = [
    {
      key: "find",
      label: "查找",
      items: [
        {
          key: "find",
          label: "跨账号查找",
          description: "按域名清单扫描全部账号并汇总命中",
          icon: Search,
          dataAttribute: "data-find-trigger",
          onSelect: onFind,
        },
      ],
    },
    {
      key: "cleanup",
      label: "清理",
      items: [
        {
          key: "list-removal",
          label: "按清单移除",
          description: "按清单匹配账号域名并确认移除",
          icon: FileText,
          danger: true,
          dataAttribute: "data-list-removal-trigger",
          onSelect: onListRemoval,
        },
        {
          key: "moved-removal",
          label: "移除待迁移",
          description: "扫描待迁移域名并确认移除",
          icon: Trash2,
          danger: true,
          dataAttribute: "data-moved-removal-trigger",
          onSelect: onMovedRemoval,
        },
      ],
    },
  ];
  const items = groups.flatMap((group) => group.items);

  useEffect(() => {
    if (!open) return;
    const index = pendingFocusRef.current ?? 0;
    pendingFocusRef.current = null;
    const frame = window.requestAnimationFrame(() => {
      itemRefs.current[index]?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open]);

  function closeMenu(restoreFocus = true) {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  }

  function selectItem(item: ZoneToolItem) {
    setOpen(false);
    triggerRef.current?.focus();
    item.onSelect();
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    pendingFocusRef.current =
      event.key === "ArrowDown" ? 0 : items.length - 1;
    setOpen(true);
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeMenu(true);
      return;
    }
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    const currentIndex = itemRefs.current.findIndex(
      (node) => node === document.activeElement,
    );
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next =
        event.key === "ArrowDown"
          ? (currentIndex + 1 + items.length) % items.length
          : (currentIndex - 1 + items.length) % items.length;
      itemRefs.current[next]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      itemRefs.current[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      itemRefs.current[items.length - 1]?.focus();
    }
  }

  function handleDismiss(reason: PopoverDismissReason) {
    if (reason === "escape") {
      closeMenu(true);
      return;
    }
    // 点击外部时让焦点自然落到被点击元素，不把焦点抢回触发按钮。
    setOpen(false);
  }

  const itemIndex = new Map(items.map((item, index) => [item.key, index]));

  return (
    <span className="bulk-tools zones-tools">
      <button
        ref={triggerRef}
        type="button"
        className="button bulk-tools-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        data-zones-tools-trigger
        title="跨账号查找与清理工具"
        onClick={() => setOpen((value) => !value)}
        onKeyDown={handleTriggerKeyDown}
      >
        <MoreHorizontal size={15} aria-hidden="true" />
        工具
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <AnchoredPopover
          className="bulk-tools-popover"
          label="工具"
          anchorRef={triggerRef}
          maxWidth={320}
          onDismiss={handleDismiss}
        >
          <div
            className="bulk-tools-menu"
            id={menuId}
            role="menu"
            aria-label="工具"
            onKeyDown={handleMenuKeyDown}
          >
            {groups.map((group) => (
              <div
                className="bulk-tools-group"
                key={group.key}
                role="group"
                aria-label={group.label}
              >
                <span className="bulk-tools-group-label">{group.label}</span>
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const index = itemIndex.get(item.key) ?? 0;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      role="menuitem"
                      className={`bulk-tools-item ${item.danger ? "danger" : ""}`}
                      ref={(node) => {
                        itemRefs.current[index] = node;
                      }}
                      {...{ [item.dataAttribute]: "" }}
                      onClick={() => selectItem(item)}
                    >
                      <span className="bulk-tools-item-icon">
                        <Icon size={16} aria-hidden="true" />
                      </span>
                      <span className="bulk-tools-item-copy">
                        <strong>{item.label}</strong>
                        <small>{item.description}</small>
                      </span>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </AnchoredPopover>
      )}
    </span>
  );
}
