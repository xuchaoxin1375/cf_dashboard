import type { Dispatch, SetStateAction } from "react";
import type { Account, ApiMeta, Zone } from "../types";
import type { Theme } from "./constants";
import ResourceSwitcher from "../components/ResourceSwitcher";
import Sidebar from "../components/Sidebar";
import Topbar from "../components/Topbar";

type QueryFlag = {
  isPending: boolean;
  isFetching: boolean;
  refetch: () => unknown;
};

type Props = {
  theme: Theme;
  setTheme: Dispatch<SetStateAction<Theme>>;
  navOpen: boolean;
  setNavOpen: Dispatch<SetStateAction<boolean>>;
  sidebarPinned: boolean;
  setSidebarPinned: Dispatch<SetStateAction<boolean>>;
  canChangePassword: boolean;
  setPasswordOpen: Dispatch<SetStateAction<boolean>>;
  runningJobs: number;
  metaQuery: { data?: ApiMeta | null };
  tasksOpen: boolean;
  openTasks: () => void;
  openProxySettings: () => void;
  accounts: Account[];
  zones: Zone[];
  account: string;
  zone: string;
  accountsQuery: QueryFlag;
  zonesQuery: QueryFlag & { data?: Zone[] };
  accountsError: string | null;
  chooseAccount: (name: string) => void;
  chooseScope: (account: string, zone: string) => void;
  openAddZones: () => void;
  onManageZones: () => void;
};

export default function AppChrome({
  theme,
  setTheme,
  navOpen,
  setNavOpen,
  sidebarPinned,
  setSidebarPinned,
  canChangePassword,
  setPasswordOpen,
  runningJobs,
  metaQuery,
  tasksOpen,
  openTasks,
  openProxySettings,
  accounts,
  zones,
  account,
  zone,
  accountsQuery,
  zonesQuery,
  accountsError,
  chooseAccount,
  chooseScope,
  openAddZones,
  onManageZones,
}: Props) {
  return (
    <>
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        跳到主要内容
      </a>

      <Topbar
        theme={theme}
        onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
        onMenu={() => setNavOpen((open) => !open)}
        onTasks={openTasks}
        onProxy={openProxySettings}
        onPassword={
          canChangePassword ? () => setPasswordOpen(true) : undefined
        }
        runningJobs={runningJobs}
        proxyCount={metaQuery.data?.proxy.count}
        proxyTotal={metaQuery.data?.proxy.total}
        proxyEnabled={metaQuery.data?.proxy.enabled}
        resource={
          <ResourceSwitcher
            accounts={accounts}
            account={account}
            zone={zone}
            accountsLoading={accountsQuery.isPending}
            accountsFetching={accountsQuery.isFetching}
            accountsError={accountsError}
            onAccount={chooseAccount}
            onSelectZone={chooseScope}
            onAddZone={openAddZones}
            onManageZones={onManageZones}
            onRetryAccounts={() => void accountsQuery.refetch()}
          />
        }
      />

      <Sidebar
        mobileOpen={navOpen}
        onClose={() => setNavOpen(false)}
        onTasks={openTasks}
        onProxy={openProxySettings}
        tasksActive={tasksOpen}
        runningJobs={runningJobs}
        zoneCount={zonesQuery.data ? zones.length : undefined}
        pendingZoneCount={
          zonesQuery.data
            ? zones.filter((item) => item.status === "pending").length
            : undefined
        }
        onAddZone={openAddZones}
        configPath={metaQuery.data?.config_path}
        proxyCount={metaQuery.data?.proxy.count}
        proxyTotal={metaQuery.data?.proxy.total}
        proxyEnabled={metaQuery.data?.proxy.enabled}
        pinned={sidebarPinned}
        onPinnedChange={setSidebarPinned}
      />
    </>
  );
}
