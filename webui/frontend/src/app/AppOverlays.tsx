import type { Dispatch, SetStateAction } from "react";
import type { Account, ApiProxySettings, ApiProxyUpdate } from "../types";
import AddZonesDialog from "../components/AddZonesDialog";
import PasswordDialog from "../components/PasswordDialog";
import ProxySettingsDialog from "../components/ProxySettingsDialog";
import { messageOf } from "./constants";

type ProxyQuery = {
  data?: ApiProxySettings;
  isPending: boolean;
  error: unknown;
  refetch: () => unknown;
};

type Props = {
  toast: string | null;
  addZonesOpen: boolean;
  accounts: Account[];
  account: string;
  chooseAccount: (name: string) => void;
  setAddZonesOpen: Dispatch<SetStateAction<boolean>>;
  notify: (message: string) => void;
  proxyOpen: boolean;
  proxyQuery: ProxyQuery;
  handleProxySave: (payload: ApiProxyUpdate) => Promise<string | null>;
  setProxyOpen: Dispatch<SetStateAction<boolean>>;
  passwordOpen: boolean;
  handlePasswordChange: (
    current: string,
    next: string,
  ) => Promise<string | null>;
  setPasswordOpen: Dispatch<SetStateAction<boolean>>;
};

export default function AppOverlays({
  toast,
  addZonesOpen,
  accounts,
  account,
  chooseAccount,
  setAddZonesOpen,
  notify,
  proxyOpen,
  proxyQuery,
  handleProxySave,
  setProxyOpen,
  passwordOpen,
  handlePasswordChange,
  setPasswordOpen,
}: Props) {
  return (
    <>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}

      {addZonesOpen && (
        <AddZonesDialog
          accounts={accounts}
          account={account}
          onAccount={chooseAccount}
          onClose={() => setAddZonesOpen(false)}
          onNotify={notify}
        />
      )}

      {proxyOpen && (
        <ProxySettingsDialog
          current={proxyQuery.data}
          loading={proxyQuery.isPending}
          loadError={
            proxyQuery.error ? messageOf(proxyQuery.error) : undefined
          }
          onRetry={() => void proxyQuery.refetch()}
          onClose={() => setProxyOpen(false)}
          onSave={handleProxySave}
        />
      )}

      {passwordOpen && (
        <PasswordDialog
          onClose={() => setPasswordOpen(false)}
          onSubmit={handlePasswordChange}
        />
      )}
    </>
  );
}
