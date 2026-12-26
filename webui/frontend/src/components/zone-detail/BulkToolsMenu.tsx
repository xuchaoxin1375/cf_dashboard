import { ChevronDown, Wrench } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent, RefObject } from "react";
import type { Attachments, RecordActionMode } from "../../types";
import { ACTION_CARDS } from "../inspector/actionConfig";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "../table/AnchoredPopover";

const GROUPS: { key: "update" | "cleanup"; label: string }[] = [
  { key: "update", label: "更新" },
  { key: "cleanup", label: "清理" },
];

/** 操作栏常驻“批量工具”菜单：4 个记录级动作；详情页与域名管理页共用。 */
export default function BulkToolsMenu({
  selectedCount = 0,
  contextText,
  disabled = false,
  disabledReason,
  attachments,
  onSelect,
  triggerRef: externalTriggerRef,
}: {
  selectedCount?: number;
  contextText?: string;
  disabled?: boolean;
  disabledReason?: string;
  attachments: Attachments;
  onSelect: (mode: RecordActionMode) => void;
  triggerRef?: RefObject<HTMLButtonElement | null>;
}) {
  const [open, setOpen] = useState(false);
  const internalTriggerRef = useRef<HTMLButtonElement>(null);
  const triggerRef = externalTriggerRef ?? internalTriggerRef;
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const pendingFocusRef = useRef<number | null>(null);
  const menuId = useId();
  const hasAttachments = Boolean(attachments.whitelist || attachments.resume);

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

  function selectItem(mode: RecordActionMode) {
    setOpen(false);
    onSelect(mode);
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (disabled) return;
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    pendingFocusRef.current =
      event.key === "ArrowDown" ? 0 : ACTION_CARDS.length - 1;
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
          ? (currentIndex + 1 + ACTION_CARDS.length) % ACTION_CARDS.length
          : (currentIndex - 1 + ACTION_CARDS.length) % ACTION_CARDS.length;
      itemRefs.current[next]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      itemRefs.current[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      itemRefs.current[ACTION_CARDS.length - 1]?.focus();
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

  return (
    <span className="bulk-tools">
      <button
        ref={triggerRef}
        type="button"
        className="button ghost bulk-tools-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        data-bulk-tools-trigger
        disabled={disabled}
        title={disabled ? disabledReason : undefined}
        onClick={() => {
          if (disabled) return;
          setOpen((value) => !value);
        }}
        onKeyDown={handleTriggerKeyDown}
      >
        <Wrench size={15} aria-hidden="true" />
        批量工具
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && !disabled && (
        <AnchoredPopover
          className="bulk-tools-popover"
          label="批量工具"
          anchorRef={triggerRef}
          maxWidth={340}
          onDismiss={handleDismiss}
        >
          <div
            className="bulk-tools-menu"
            id={menuId}
            role="menu"
            aria-label="批量工具"
            onKeyDown={handleMenuKeyDown}
          >
            {(contextText || selectedCount > 0 || hasAttachments) && (
              <div className="bulk-tools-context">
                {contextText ? (
                  <span>{contextText}</span>
                ) : selectedCount > 0 ? (
                  <span>已选 {selectedCount} 条，动作默认只处理已选记录</span>
                ) : null}
                {hasAttachments && (
                  <span>
                    范围附件：
                    {attachments.whitelist
                      ? `白名单 ${attachments.whitelist.count} 域`
                      : ""}
                    {attachments.whitelist && attachments.resume ? " · " : ""}
                    {attachments.resume
                      ? `重跑清单 ${attachments.resume.rows} 行`
                      : ""}
                  </span>
                )}
              </div>
            )}
            {GROUPS.map((group) => (
              <div
                className="bulk-tools-group"
                key={group.key}
                role="group"
                aria-label={group.label}
              >
                <span className="bulk-tools-group-label">{group.label}</span>
                {ACTION_CARDS.filter((card) => card.group === group.key).map(
                  (card) => {
                    const index = ACTION_CARDS.indexOf(card);
                    const Icon = card.icon;
                    return (
                      <button
                        key={card.mode}
                        type="button"
                        role="menuitem"
                        className={`bulk-tools-item ${
                          card.tone === "danger" ? "danger" : ""
                        }`}
                        data-bulk-action={card.mode}
                        ref={(node) => {
                          itemRefs.current[index] = node;
                        }}
                        onClick={() => selectItem(card.mode)}
                      >
                        <span className="bulk-tools-item-icon">
                          <Icon size={16} aria-hidden="true" />
                        </span>
                        <span className="bulk-tools-item-copy">
                          <strong>{card.title}</strong>
                          <small>{card.copy}</small>
                        </span>
                      </button>
                    );
                  },
                )}
              </div>
            ))}
          </div>
        </AnchoredPopover>
      )}
    </span>
  );
}
