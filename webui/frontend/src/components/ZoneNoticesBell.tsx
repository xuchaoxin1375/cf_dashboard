import { AlertTriangle, Bell, Info, X, XCircle } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import {
  AnchoredPopover,
  type PopoverDismissReason,
} from "./table/AnchoredPopover";

export type ZoneNoticeTone = "info" | "warning" | "error";

export type ZoneNoticeAction = {
  label: string;
  onClick?: () => void;
  to?: string;
};

export type ZoneNotice = {
  id: string;
  tone: ZoneNoticeTone;
  title: string;
  description?: string;
  action?: ZoneNoticeAction;
};

function NoticeIcon({ tone }: { tone: ZoneNoticeTone }) {
  if (tone === "error") return <XCircle size={14} aria-hidden="true" />;
  if (tone === "warning") {
    return <AlertTriangle size={14} aria-hidden="true" />;
  }
  return <Info size={14} aria-hidden="true" />;
}

/** 域名管理页眉的页面级“重要提示”铃铛：默认收起，点开查看提示与手动模式说明。 */
export default function ZoneNoticesBell({
  notices,
}: {
  notices: ZoneNotice[];
}) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const popoverId = useId();
  const attentionCount = notices.filter(
    (notice) => notice.tone !== "info",
  ).length;

  useEffect(() => {
    if (!open) return;
    const frame = window.requestAnimationFrame(() => {
      closeButtonRef.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [open]);

  function close(restoreFocus: boolean) {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  }

  function handleDismiss(reason: PopoverDismissReason) {
    close(reason === "escape");
  }

  function handlePanelKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Tab") return;
    const panel = panelRef.current;
    if (!panel) return;
    const focusables = Array.from(
      panel.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
      ),
    );
    if (!focusables.length) return;
    const active = document.activeElement;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && active === first) {
      event.preventDefault();
      close(true);
      return;
    }
    if (!event.shiftKey && active === last) {
      event.preventDefault();
      close(true);
    }
  }

  function runAction(action: ZoneNoticeAction) {
    if (action.to) return;
    close(true);
    action.onClick?.();
  }

  const ariaLabel = attentionCount
    ? `重要提示，${attentionCount} 条需关注`
    : "重要提示";

  return (
    <span className="zones-notice">
      <button
        ref={triggerRef}
        type="button"
        className={`icon-button zones-notice-trigger${
          attentionCount > 0 ? " has-attention" : ""
        }`}
        aria-label={ariaLabel}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        data-zones-notice-trigger
        title="查看重要提示"
        onClick={() => setOpen((value) => !value)}
      >
        <Bell size={15} aria-hidden="true" />
        {attentionCount > 0 && (
          <span className="zones-notice-badge" aria-hidden="true">
            {attentionCount > 9 ? "9+" : attentionCount}
          </span>
        )}
      </button>
      {open && (
        <AnchoredPopover
          id={popoverId}
          className="zones-notice-popover"
          label="重要提示"
          anchorRef={triggerRef}
          maxWidth={380}
          onDismiss={handleDismiss}
        >
          <div
            ref={panelRef}
            className="zones-notice-panel"
            onKeyDown={handlePanelKeyDown}
          >
            <div className="zones-notice-head">
              <strong>重要提示</strong>
              <button
                ref={closeButtonRef}
                type="button"
                className="icon-button zones-notice-close"
                aria-label="关闭重要提示"
                onClick={() => close(true)}
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
            {notices.length > 0 ? (
              <ul
                className="zones-notice-list"
                data-zone-notices
                aria-label="重要提示列表"
              >
                {notices.map((notice) => {
                  const action = notice.action;
                  return (
                    <li
                      key={notice.id}
                      className={`zones-notice-item is-${notice.tone}`}
                      data-zone-notice={notice.id}
                    >
                      <span className="zones-notice-icon">
                        <NoticeIcon tone={notice.tone} />
                      </span>
                      <div className="zones-notice-copy">
                        <strong>{notice.title}</strong>
                        {notice.description ? (
                          <p>{notice.description}</p>
                        ) : null}
                        {action ? (
                          action.to ? (
                            <Link
                              className="link-button zones-notice-action"
                              to={action.to}
                              onClick={() => close(false)}
                            >
                              {action.label}
                            </Link>
                          ) : (
                            <button
                              type="button"
                              className="link-button zones-notice-action"
                              onClick={() => runAction(action)}
                            >
                              {action.label}
                            </button>
                          )
                        ) : null}
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="zones-notice-empty">暂无重要提示</p>
            )}
          </div>
        </AnchoredPopover>
      )}
    </span>
  );
}
