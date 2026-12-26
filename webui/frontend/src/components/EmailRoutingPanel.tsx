import { Mail } from "lucide-react";
import type { Account } from "../types";
import EmailRoutingNotes from "./EmailRoutingNotes";
import EmailRoutingWorkspace from "./email-routing/EmailRoutingWorkspace";

type Props = {
  accounts: Account[];
  defaultAccount: string;
  defaultZone: string;
  onNotify: (message: string) => void;
};

export default function EmailRoutingPanel({
  accounts,
  defaultAccount,
  defaultZone,
  onNotify,
}: Props) {
  return (
    <section className="panel wide">
      <div className="panel-head">
        <Mail size={17} aria-hidden="true" />
        <div>
          <h2>邮箱转发（Email Routing）</h2>
          <p>目标邮箱按账号共享：验证一次，本账号下所有域名都可复用。</p>
        </div>
      </div>
      <EmailRoutingWorkspace
        variant="advanced"
        accounts={accounts}
        defaultAccount={defaultAccount}
        defaultZone={defaultZone}
        onNotify={onNotify}
      />
      <EmailRoutingNotes />
    </section>
  );
}
