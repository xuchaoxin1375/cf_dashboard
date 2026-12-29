import { Check, ChevronDown } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { ReasonTooltipButton } from "./table/ReasonTooltipButton";

export type SplitMenuItem = {
  id: string;
  label: string;
  description?: string;
  icon?: ReactNode;
  onSelect: () => void;
  disabled?: boolean;
  disabledReason?: string;
};

export type SplitButtonProps = {
  label: ReactNode;
  icon?: ReactNode;
  onPrimary: () => void;
  primaryDisabled?: boolean;
  primaryDisabledReason?: string | null;
  primaryTitle?: string;
  menuLabel?: string;
  items: SplitMenuItem[];
  menuDisabled?: boolean;
  className?: string;
  dataAttribute?: string;
  busy?: boolean;
};

export default function SplitButton({
  label,
  icon,
  onPrimary,
  primaryDisabled = false,
  primaryDisabledReason = null,
  primaryTitle = "",
  menuLabel = "更多导出选项",
  items,
  menuDisabled = false,
  className = "",
  dataAttribute,
  busy = false,
}: SplitButtonProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const menuId = useId();
  const enabledIndexes = items
    .map((item, index) => (item.disabled ? -1 : index))
    .filter((index) => index >= 0);
  const toggleDisabled = menuDisabled || enabledIndexes.length === 0;

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      const target = event.target as Node;
      if (!rootRef.current?.contains(target)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  useEffect(() => {
    if (open && toggleDisabled) setOpen(false);
  }, [open, toggleDisabled]);

  function focusItem(position: "first" | "last") {
    if (!enabledIndexes.length) return;
    const index =
      position === "first"
        ? enabledIndexes[0]
        : enabledIndexes[enabledIndexes.length - 1];
    window.setTimeout(() => itemRefs.current[index]?.focus(), 0);
  }

  function openMenu(position: "first" | "last" = "first") {
    if (toggleDisabled) return;
    setOpen(true);
    focusItem(position);
  }

  function closeMenu(returnFocus = true) {
    setOpen(false);
    if (returnFocus) toggleRef.current?.focus();
  }

  function handlePrimary() {
    setOpen(false);
    onPrimary();
  }

  function selectItem(item: SplitMenuItem) {
    if (item.disabled) return;
    setOpen(false);
    toggleRef.current?.focus();
    item.onSelect();
  }

  function handleToggleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (open) focusItem("first");
      else openMenu("first");
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (open) focusItem("last");
      else openMenu("last");
    }
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeMenu();
      return;
    }
    if (event.key === "Tab") {
      setOpen(false);
      return;
    }
    if (!enabledIndexes.length) return;
    const currentIndex = itemRefs.current.findIndex(
      (node) => node === document.activeElement,
    );
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const currentPos = enabledIndexes.indexOf(currentIndex);
      const nextPos =
        event.key === "ArrowDown"
          ? (currentPos + 1 + enabledIndexes.length) % enabledIndexes.length
          : (currentPos - 1 + enabledIndexes.length) % enabledIndexes.length;
      itemRefs.current[enabledIndexes[nextPos]]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      focusItem("first");
    } else if (event.key === "End") {
      event.preventDefault();
      focusItem("last");
    }
  }

  return (
    <div
      className={`split-button${open ? " is-open" : ""}${className ? ` ${className}` : ""}`}
      ref={rootRef}
      data-split-button={dataAttribute || undefined}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        event.preventDefault();
        event.stopPropagation();
        closeMenu();
      }}
    >
      {primaryDisabled && primaryDisabledReason ? (
        <ReasonTooltipButton
          type="button"
          className="button split-button-main"
          onClick={handlePrimary}
          disabled={primaryDisabled}
          disabledReason={primaryDisabledReason}
          aria-busy={busy || undefined}
        >
          {icon}
          {label}
        </ReasonTooltipButton>
      ) : (
        <button
          type="button"
          className="button split-button-main"
          onClick={handlePrimary}
          disabled={primaryDisabled}
          title={primaryTitle || undefined}
          aria-busy={busy || undefined}
        >
          {icon}
          {label}
        </button>
      )}
      <button
        type="button"
        className="button split-button-toggle"
        onClick={() => {
          if (open) closeMenu();
          else openMenu("first");
        }}
        onKeyDown={handleToggleKeyDown}
        disabled={toggleDisabled}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={menuLabel}
        title={toggleDisabled ? undefined : menuLabel}
        ref={toggleRef}
      >
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div
          className="split-button-menu"
          id={menuId}
          role="menu"
          aria-label={menuLabel}
          onKeyDown={handleMenuKeyDown}
        >
          {items.map((item, index) => (
            <button
              key={item.id}
              type="button"
              role="menuitem"
              className="split-button-item"
              onClick={() => selectItem(item)}
              disabled={item.disabled}
              title={item.disabled ? item.disabledReason : item.description}
              ref={(node) => {
                itemRefs.current[index] = node;
              }}
              data-split-item={item.id}
            >
              <span className="split-button-item-icon" aria-hidden="true">
                {item.icon ?? <Check size={14} />}
              </span>
              <span className="split-button-item-copy">
                <span className="split-button-item-label">{item.label}</span>
                {item.description && (
                  <span className="split-button-item-desc">
                    {item.description}
                  </span>
                )}
                {item.disabled && item.disabledReason && (
                  <span className="split-button-item-desc">
                    {item.disabledReason}
                  </span>
                )}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
