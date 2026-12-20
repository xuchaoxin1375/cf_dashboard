import type { Dispatch, SetStateAction } from "react";
import type {
  Account,
  ApiMeta,
  InspectorTab,
  Zone,
} from "../types";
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
  drawerOpen: boolean;
  setDrawerOpen: Dispatch<SetStateAction<boolean>>;
  sidebarPinned: boolean;
  setSidebarPinned: Dispatch<SetStateAction<boolean>>;
  canChangePassword: boolean;
  setPasswordOpen: Dispatch<SetStateAction<boolean>>;
  runningJobs: number;
  metaQuery: { data?: ApiMeta | null };
  openTasks: () => void;
  openProxySettings: () => void;
  accounts: Account[];
  zones: Zone[];
  account: string;
  zone: string;
  zonesWanted: boolean;
  accountsQuery: QueryFlag;
  zonesQuery: QueryFlag & { data?: Zone[] };
  accountsError: string | null;
  zonesError: string | null;
  chooseAccount: (name: string) => void;
  chooseZone: (name: string) => void;
  requestZones: () => void;
  openAddZones: () => void;
  onManageZones: () => void;
  inspectorTab: InspectorTab;
  workspaceActive: boolean;
  recordTotal: number;
};

export default function AppChrome({
  theme,
  setTheme,
  navOpen,
  setNavOpen,
  drawerOpen,
  setDrawerOpen,
  sidebarPinned,
  setSidebarPinned,
  canChangePassword,
  setPasswordOpen,
  runningJobs,
  metaQuery,
  openTasks,
  openProxySettings,
  accounts,
  zones,
  account,
  zone,
  zonesWanted,
  accountsQuery,
  zonesQuery,
  accountsError,
  zonesError,
  chooseAccount,
  chooseZone,
  requestZones,
  openAddZones,
  onManageZones,
  inspectorTab,
  workspaceActive,
  recordTotal,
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
        onMenu={() => {
          setNavOpen((open) => !open);
          setDrawerOpen(false);
        }}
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
            zones={zones}
            account={account}
            zone={zone}
            accountsLoading={accountsQuery.isPending}
            accountsFetching={accountsQuery.isFetching}
            zonesLoading={zonesWanted && zonesQuery.isPending}
            zonesFetching={zonesWanted && zonesQuery.isFetching}
            accountsError={accountsError}
            zonesError={zonesError}
            onAccount={chooseAccount}
            onZone={chooseZone}
            onRequestZones={requestZones}
            onAddZone={openAddZones}
            onManageZones={onManageZones}
            onRetryAccounts={() => void accountsQuery.refetch()}
            onRetryZones={() => void zonesQuery.refetch()}
          />
        }
      />

      <Sidebar
        mobileOpen={navOpen}
        onClose={() => setNavOpen(false)}
        onTasks={openTasks}
        onProxy={openProxySettings}
        tasksActive={drawerOpen && inspectorTab === "tasks"}
        runningJobs={runningJobs}
        recordCount={workspaceActive ? recordTotal : undefined}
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
