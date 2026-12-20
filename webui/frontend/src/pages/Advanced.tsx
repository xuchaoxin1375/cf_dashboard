import { ArrowLeft } from "lucide-react";
import { useEffect } from "react";
import { Navigate, useParams } from "react-router-dom";
import { ADVANCED_SECTIONS } from "../shared/advancedSections";
import EmailRoutingPanel from "../components/EmailRoutingPanel";
import FindPanel from "../components/FindPanel";
import AttachmentPanel from "./advanced/AttachmentPanel";
import HistoryPanel from "./advanced/HistoryPanel";
import ProvisionPanel from "./advanced/ProvisionPanel";
import RuntimePanel from "./advanced/RuntimePanel";
import TransferPanel from "./advanced/TransferPanel";
import type { AdvancedProps } from "./advanced/types";

const SCOPED_SECTIONS = new Set([
  "provision",
  "email-routing",
  "transfer",
  "attachments",
]);

export default function Advanced({
  accounts,
  account,
  zone,
  attachments,
  runtime,
  onOpenScope,
  onOpenJob,
  onAttachmentChange,
  onRuntimeChange,
  onNotify,
}: AdvancedProps) {
  const { section } = useParams<{ section?: string }>();
  const active = ADVANCED_SECTIONS.find((item) => item.key === section);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [section]);

  if (!active) {
    return <Navigate to={`/advanced/${ADVANCED_SECTIONS[0].key}`} replace />;
  }

  return (
    <div className="advanced-page">
      <header className="page-head">
        <span className="eyebrow">高级工具 / ADVANCED</span>
        <h1>{active.label}</h1>
        <p>{active.description}</p>
      </header>

      {SCOPED_SECTIONS.has(active.key) && (
        <div className="advanced-context">
          <span>当前范围</span>
          <strong>
            {account || "未选择账号"} / {zone || "未选择域名"}
          </strong>
          <button
            className="button ghost"
            disabled={!account || !zone}
            onClick={() => onOpenScope(account, zone)}
          >
            <ArrowLeft size={15} aria-hidden="true" />
            回到工作台
          </button>
        </div>
      )}

      <div className="advanced-section">
        {active.key === "find" && (
          <FindPanel
            accounts={accounts}
            runtime={runtime}
            onOpenScope={onOpenScope}
            onNotify={onNotify}
          />
        )}
        {active.key === "provision" && (
          <ProvisionPanel
            accounts={accounts}
            defaultAccount={account}
            defaultZone={zone}
            runtime={runtime}
            onOpenJob={onOpenJob}
            onNotify={onNotify}
          />
        )}
        {active.key === "email-routing" && (
          <EmailRoutingPanel
            accounts={accounts}
            defaultAccount={account}
            defaultZone={zone}
            onNotify={onNotify}
          />
        )}
        {active.key === "transfer" && (
          <TransferPanel
            account={account}
            zone={zone}
            runtime={runtime}
            onOpenJob={onOpenJob}
            onNotify={onNotify}
          />
        )}
        {active.key === "attachments" && (
          <AttachmentPanel
            account={account}
            zone={zone}
            attachments={attachments}
            onAttachmentChange={onAttachmentChange}
            onNotify={onNotify}
          />
        )}
        {active.key === "history" && <HistoryPanel onNotify={onNotify} />}
        {active.key === "runtime" && (
          <RuntimePanel runtime={runtime} onRuntimeChange={onRuntimeChange} />
        )}
      </div>
    </div>
  );
}
