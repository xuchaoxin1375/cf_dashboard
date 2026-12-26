import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import EmailRoutingNotes from "../EmailRoutingNotes";
import EmailRoutingWorkspace from "../email-routing/EmailRoutingWorkspace";

type Props = {
  open: boolean;
  account: string;
  zone: string;
  onClose: () => void;
  onNotify?: (message: string) => void;
};

export default function EmailRoutingDrawer({
  open,
  account,
  zone,
  onClose,
  onNotify,
}: Props) {
  const titleRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (!open) return;
    titleRef.current?.focus({ preventScroll: true });
  }, [open]);

  return (
    <aside
      className={`zone-detail-action-drawer ${open ? "is-open" : ""}`}
      id="zone-detail-email-drawer"
      role="region"
      aria-label="邮箱设置面板"
      aria-hidden={!open || undefined}
      data-email-settings-panel
    >
      {open ? (
        <div className="zd-drawer-shell">
          <header className="zd-drawer-head">
            <div className="zd-drawer-head-copy">
              <span className="zd-drawer-eyebrow">EMAIL ROUTING</span>
              <span className="zd-drawer-title-line">
                <h3 id="zone-detail-email-title" tabIndex={-1} ref={titleRef}>
                  邮箱设置
                </h3>
              </span>
              <p className="zd-drawer-subtitle">
                {account} / {zone} · 域名设置与转发规则
              </p>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={onClose}
              aria-label="关闭邮箱设置面板"
              title="关闭"
              data-email-drawer-close
            >
              <X size={18} aria-hidden="true" />
            </button>
          </header>
          <div className="zd-drawer-scroll email-routing-drawer-scroll">
            <div className="email-routing-drawer-body">
              <EmailRoutingWorkspace
                variant="drawer"
                fixedAccount={account}
                fixedZone={zone}
                onNotify={onNotify}
              />
              <EmailRoutingNotes />
            </div>
          </div>
        </div>
      ) : null}
    </aside>
  );
}
