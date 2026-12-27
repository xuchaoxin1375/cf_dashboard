import { Check, ChevronDown, Info } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "./table/AnchoredPopover";

export type ZoneAccountScopeOption = {
  value: string;
  label: string;
  count?: string;
  countMuted?: boolean;
  title?: string;
};

/** 域名管理页账号范围选择器：账号名左对齐、缓存域名计数在右侧对齐。 */
export default function ZoneAccountScopePicker({
  value,
  options,
  disabled = false,
  onChange,
}: {
  value: string;
  options: readonly ZoneAccountScopeOption[];
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const pendingFocusRef = useRef<number | null>(null);
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );
  const selected = options[selectedIndex] ?? options[0];
  const canOpen = !disabled && options.length > 0;

  useEffect(() => {
    if (!open) return;
    const index = pendingFocusRef.current ?? selectedIndex;
    pendingFocusRef.current = null;
    const frame = window.requestAnimationFrame(() => {
      itemRefs.current[index]?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open, selectedIndex]);

  useEffect(() => {
    if (!canOpen && open) setOpen(false);
  }, [canOpen, open]);

  function closeMenu(restoreFocus = true) {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  }

  function choose(nextValue: string) {
    onChange(nextValue);
    closeMenu(true);
  }

  function handleTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (!canOpen) return;
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    pendingFocusRef.current = selectedIndex;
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
    if (!options.length) return;
    const currentIndex = itemRefs.current.findIndex(
      (node) => node === document.activeElement,
    );
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next =
        (Math.max(currentIndex, 0) + step + options.length) % options.length;
      itemRefs.current[next]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      itemRefs.current[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      itemRefs.current[options.length - 1]?.focus();
    }
  }

  function handleDismiss(reason: PopoverDismissReason) {
    if (reason === "escape") {
      closeMenu(true);
      return;
    }
    setOpen(false);
  }

  if (!selected) return null;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className="zones-account-trigger"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={`账号范围：${selected.label}${
          selected.count ? `（${selected.count}）` : ""
        }`}
        title={selected.title ?? selected.label}
        data-account-scope-trigger
        disabled={disabled}
        onClick={() => {
          if (!canOpen) return;
          setOpen((current) => !current);
        }}
        onKeyDown={handleTriggerKeyDown}
      >
        <span className="zones-account-trigger-label">{selected.label}</span>
        {selected.count ? (
          <span
            className={`zones-account-trigger-count${
              selected.countMuted ? " is-muted" : ""
            }`}
          >
            {selected.count}
          </span>
        ) : null}
        <ChevronDown
          size={14}
          aria-hidden="true"
          className={`zones-account-chevron${open ? " open" : ""}`}
        />
      </button>
      {open && canOpen ? (
        <AnchoredPopover
          id={menuId}
          className="zones-account-popover"
          label="账号范围"
          anchorRef={triggerRef}
          maxWidth={280}
          onDismiss={handleDismiss}
        >
          <div
            className="zones-account-menu"
            role="listbox"
            aria-label="账号范围"
            onKeyDown={handleMenuKeyDown}
          >
            <div className="zones-account-menu-note" role="note">
              <Info size={12} aria-hidden="true" />
              <span>数字为目录缓存中的域名数量</span>
            </div>
            {options.map((option, index) => {
              const active = option.value === value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="option"
                  aria-selected={active}
                  className={`zones-account-option${active ? " active" : ""}`}
                  data-account-scope-option={option.value}
                  title={option.title ?? option.label}
                  ref={(node) => {
                    itemRefs.current[index] = node;
                  }}
                  onClick={() => choose(option.value)}
                >
                  <span className="zones-account-option-label">
                    {option.label}
                  </span>
                  <span
                    className={`zones-account-option-count${
                      option.countMuted ? " is-muted" : ""
                    }`}
                  >
                    {option.count ?? ""}
                  </span>
                  <span
                    className="zones-account-option-check"
                    aria-hidden="true"
                  >
                    {active ? <Check size={14} /> : null}
                  </span>
                </button>
              );
            })}
          </div>
        </AnchoredPopover>
      ) : null}
    </>
  );
}
