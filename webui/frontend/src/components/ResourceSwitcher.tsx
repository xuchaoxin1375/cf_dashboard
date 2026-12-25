import {
  ChevronDown,
  Globe2,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Server,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { Account, ApiZoneDirectoryItem } from "../types";
import {
  isDirectorySyncActive,
  useStartDirectorySync,
  useZoneDirectory,
  useZoneDirectorySettings,
  useZoneDirectorySync,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { zoneListStatusLabel } from "../shared/zoneStatus";

type Props = {
  accounts: Account[];
  account: string;
  zone: string;
  accountsLoading: boolean;
  accountsFetching: boolean;
  accountsError: string | null;
  onAccount: (name: string) => void;
  onSelectZone: (account: string, zone: string) => void;
  onAddZone: () => void;
  onManageZones: () => void;
  onRetryAccounts: () => void;
};

const ACCOUNT_LIMIT = 60;
const ZONE_LIMIT = 80;
const SKELETON_WIDTHS = [
  "skeleton-w-70",
  "skeleton-w-55",
  "skeleton-w-60",
  "skeleton-w-45",
  "skeleton-w-65",
];

function ResourceSkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <>
      {Array.from({ length: rows }).map((_, index) => (
        <div
          className="resource-option resource-skeleton-row"
          key={index}
          aria-hidden="true"
        >
          <span className="resource-option-name">
            <span className="skeleton-line skeleton-dot" />
            <span
              className={`skeleton-line ${SKELETON_WIDTHS[index % SKELETON_WIDTHS.length]}`}
            />
          </span>
          <span className="skeleton-line skeleton-pill" />
        </div>
      ))}
    </>
  );
}

type DirectoryZone = {
  account: string;
  id: string;
  name: string;
  status: string;
  nameservers: string[];
};

function mapDirectoryZone(item: ApiZoneDirectoryItem): DirectoryZone {
  return {
    account: item.account,
    id: item.id,
    name: item.name,
    status: item.status,
    nameservers: item.name_servers ?? [],
  };
}

export default function ResourceSwitcher({
  accounts,
  account,
  zone,
  accountsLoading,
  accountsFetching,
  accountsError,
  onAccount,
  onSelectZone,
  onAddZone,
  onManageZones,
  onRetryAccounts,
}: Props) {
  const [accountOpen, setAccountOpen] = useState(false);
  const [zoneOpen, setZoneOpen] = useState(false);
  const [zoneTab, setZoneTab] = useState<"current" | "all">(
    account ? "current" : "all",
  );
  const [accountQuery, setAccountQuery] = useState("");
  const [zoneQuery, setZoneQuery] = useState("");
  const accountRootRef = useRef<HTMLDivElement>(null);
  const zoneRootRef = useRef<HTMLDivElement>(null);
  const accountTriggerRef = useRef<HTMLButtonElement>(null);
  const zoneTriggerRef = useRef<HTMLButtonElement>(null);
  const accountSearchRef = useRef<HTMLInputElement>(null);
  const zoneSearchRef = useRef<HTMLInputElement>(null);
  const autoSyncKeyRef = useRef("");

  const directoryQuery = useZoneDirectory(zoneOpen);
  const syncQuery = useZoneDirectorySync(zoneOpen);
  const settingsQuery = useZoneDirectorySettings();
  const startSync = useStartDirectorySync();
  const autoSyncEnabled = settingsQuery.data?.auto_sync_enabled === true;
  const settingsReady = !settingsQuery.isPending;
  const manualMode = !autoSyncEnabled && settingsReady;

  const filteredAccounts = useMemo(() => {
    const query = accountQuery.trim().toLowerCase();
    if (!query) return accounts;
    return accounts.filter(
      (item) =>
        item.name.toLowerCase().includes(query) ||
        item.email.toLowerCase().includes(query),
    );
  }, [accounts, accountQuery]);

  const directoryZones = useMemo<DirectoryZone[]>(
    () =>
      (directoryQuery.data?.items ?? []).map((item) =>
        mapDirectoryZone(item),
      ),
    [directoryQuery.data],
  );
  const activeTab: "current" | "all" = account ? zoneTab : "all";
  const scopedZones = useMemo(
    () =>
      activeTab === "current"
        ? directoryZones.filter((item) => item.account === account)
        : directoryZones,
    [directoryZones, activeTab, account],
  );
  const filteredZones = useMemo(() => {
    const query = zoneQuery.trim().toLowerCase();
    if (!query) return scopedZones;
    return scopedZones.filter((item) => {
      if (item.name.toLowerCase().includes(query)) return true;
      return activeTab === "all" && item.account.toLowerCase().includes(query);
    });
  }, [scopedZones, zoneQuery, activeTab]);

  const visibleAccounts = filteredAccounts.slice(0, ACCOUNT_LIMIT);
  const visibleZones = filteredZones.slice(0, ZONE_LIMIT);
  const currentZone = useMemo(() => {
    if (!zone) return undefined;
    return (
      directoryZones.find(
        (item) =>
          item.name === zone && (!account || item.account === account),
      ) ?? directoryZones.find((item) => item.name === zone)
    );
  }, [directoryZones, zone, account]);
  const accountInitialLoading = accountsLoading && accounts.length === 0;
  const zoneInitialLoading =
    zoneOpen &&
    directoryQuery.isPending &&
    !directoryQuery.data;
  const directoryError = directoryQuery.error
    ? apiErrorText(directoryQuery.error)
    : null;
  const zoneRefreshing =
    zoneOpen && directoryQuery.isFetching && Boolean(directoryQuery.data);
  const directory = directoryQuery.data;
  const sync = syncQuery.data;
  const syncActive = Boolean(sync && isDirectorySyncActive(sync.status));
  const syncFailed = Boolean(
    sync && !syncActive && sync.accounts_failed > 0,
  );

  useEffect(() => {
    if (!accountOpen) return;
    const timer = window.setTimeout(() => accountSearchRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, [accountOpen]);

  useEffect(() => {
    if (!zoneOpen) {
      setZoneQuery("");
      autoSyncKeyRef.current = "";
      return;
    }
    setZoneTab(account ? "current" : "all");
    const timer = window.setTimeout(() => zoneSearchRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, [zoneOpen, account]);

  useEffect(() => {
    if (!accountOpen) setAccountQuery("");
  }, [accountOpen]);

  useEffect(() => {
    if (!accountOpen && !zoneOpen) return;
    function onPointerDown(event: PointerEvent) {
      const target = event.target as Node;
      if (accountOpen && !accountRootRef.current?.contains(target)) {
        setAccountOpen(false);
      }
      if (zoneOpen && !zoneRootRef.current?.contains(target)) {
        setZoneOpen(false);
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [accountOpen, zoneOpen]);

  useEffect(() => {
    if (!zoneOpen) return;
    if (!autoSyncEnabled) {
      autoSyncKeyRef.current = "";
      return;
    }
    if (!directory || !syncQuery.isSuccess || startSync.isPending) return;
    const syncState = syncQuery.data;
    const key = `${activeTab}:${account}:${directory.revision}:${syncState?.sync_id ?? ""}`;
    const scopeNames =
      activeTab === "current" && account
        ? [account]
        : accounts.map((item) => item.name);
    const needs = directory.accounts
      .filter(
        (row) => scopeNames.includes(row.account) && row.needs_sync,
      )
      .map((row) => row.account);
    if (!needs.length) return;
    if (syncActive) {
      autoSyncKeyRef.current = key;
      return;
    }
    if (
      syncState &&
      ["failed", "partial", "cancelled"].includes(syncState.status)
    ) {
      autoSyncKeyRef.current = key;
      return;
    }
    if (autoSyncKeyRef.current === key) return;
    autoSyncKeyRef.current = key;
    void startSync
      .mutateAsync({
        accounts: activeTab === "current" && account ? [account] : [],
        stale_only: true,
      })
      .catch(() => undefined);
  }, [
    zoneOpen,
    activeTab,
    account,
    accounts,
    directory,
    syncQuery.isSuccess,
    syncQuery.data,
    syncActive,
    startSync,
    autoSyncEnabled,
  ]);

  function closeAccountMenu() {
    setAccountOpen(false);
    accountTriggerRef.current?.focus();
  }

  function closeZoneMenu() {
    setZoneOpen(false);
    zoneTriggerRef.current?.focus();
  }

  function chooseAccount(name: string) {
    onAccount(name);
    setAccountOpen(false);
    accountTriggerRef.current?.focus();
  }

  function chooseZone(item: DirectoryZone) {
    onSelectZone(item.account, item.name);
    setZoneOpen(false);
    zoneTriggerRef.current?.focus();
  }

  function toggleAccountMenu() {
    setZoneOpen(false);
    setAccountOpen((value) => !value);
  }

  function toggleZoneMenu() {
    setAccountOpen(false);
    if (zoneOpen) {
      setZoneOpen(false);
      return;
    }
    setZoneTab(account ? "current" : "all");
    setZoneOpen(true);
  }

  function manageZones() {
    setZoneOpen(false);
    onManageZones();
  }

  function addZone() {
    setZoneOpen(false);
    onAddZone();
  }

  function retryFailed() {
    if (!sync || startSync.isPending) return;
    const failed = sync.accounts
      .filter((row) => row.status === "error")
      .map((row) => row.account);
    if (!failed.length) return;
    void startSync
      .mutateAsync({ accounts: failed, stale_only: false })
      .catch(() => undefined);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Escape") return;
    if (accountOpen) {
      event.preventDefault();
      event.stopPropagation();
      closeAccountMenu();
      return;
    }
    if (zoneOpen) {
      event.preventDefault();
      event.stopPropagation();
      closeZoneMenu();
    }
  }

  const headerCount = zoneInitialLoading ? "—" : scopedZones.length;

  return (
    <div className="resource-pickers" onKeyDown={handleKeyDown}>
      <div className="resource-picker resource-picker-account" ref={accountRootRef}>
        <button
          type="button"
          className="resource-trigger"
          ref={accountTriggerRef}
          aria-haspopup="dialog"
          aria-expanded={accountOpen}
          aria-controls={accountOpen ? "resource-account-menu" : undefined}
          aria-label={account ? `切换账号，当前 ${account}` : "选择账号"}
          title={account ? `当前账号 ${account}` : "选择账号"}
          data-account-picker
          onClick={toggleAccountMenu}
        >
          <Server
            size={14}
            className="resource-trigger-icon"
            aria-hidden="true"
          />
          <span className="resource-picker-label">
            {account || "选择账号"}
          </span>
          <ChevronDown
            size={14}
            aria-hidden="true"
            className={`resource-chevron ${accountOpen ? "open" : ""}`}
          />
        </button>

        {accountOpen && (
          <div
            className="resource-menu resource-menu-account"
            id="resource-account-menu"
            role="dialog"
            aria-label="选择账号"
            data-account-menu
          >
            <div className="resource-section-head">
              <h4>
                <Server size={13} aria-hidden="true" /> 账号
              </h4>
              {accountInitialLoading ? (
                <span
                  className="resource-refreshing"
                  role="status"
                  aria-label="正在读取账号"
                >
                  <Loader2 size={11} className="spin" aria-hidden="true" />
                </span>
              ) : (
                <span>{accounts.length}</span>
              )}
            </div>
            <label className="resource-search">
              <Search size={14} aria-hidden="true" />
              <input
                ref={accountSearchRef}
                value={accountQuery}
                onChange={(event) => setAccountQuery(event.target.value)}
                placeholder={
                  accountInitialLoading ? "正在读取账号…" : "搜索账号或邮箱"
                }
                aria-label="搜索账号"
              />
            </label>
            <div
              className="resource-list"
              aria-busy={accountInitialLoading || undefined}
            >
              {accountInitialLoading && (
                <>
                  <p
                    className="resource-empty resource-loading"
                    role="status"
                  >
                    <Loader2 size={13} className="spin" aria-hidden="true" />
                    正在读取账号…
                  </p>
                  <ResourceSkeletonRows rows={4} />
                </>
              )}
              {!accountInitialLoading &&
                accountsError &&
                accounts.length === 0 && (
                  <div
                    className="resource-empty resource-error resource-error-block"
                    role="alert"
                  >
                    <span className="resource-error-title">账号读取失败</span>
                    {accountsError && (
                      <span className="resource-error-detail">
                        {accountsError}
                      </span>
                    )}
                    <button
                      type="button"
                      className="link-button"
                      onClick={onRetryAccounts}
                      disabled={accountsFetching}
                    >
                      {accountsFetching ? (
                        <Loader2 size={12} className="spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw size={12} aria-hidden="true" />
                      )}
                      {accountsFetching ? "重试中…" : "重试"}
                    </button>
                  </div>
                )}
              {!accountInitialLoading &&
                !accountsError &&
                filteredAccounts.length === 0 && (
                  <p className="resource-empty">没有匹配账号</p>
                )}
              {!accountInitialLoading &&
                visibleAccounts.map((item) => (
                  <button
                    type="button"
                    key={item.name}
                    className={`resource-option ${
                      item.name === account ? "active" : ""
                    }`}
                    data-resource-kind="account"
                    aria-pressed={item.name === account}
                    onClick={() => chooseAccount(item.name)}
                    title={item.email || item.name}
                  >
                    <span className="resource-option-name">
                      <span className="status-dot" aria-hidden="true" />
                      {item.name}
                    </span>
                    <small>{item.auth === "key" ? "KEY" : "TOKEN"}</small>
                  </button>
                ))}
              {!accountInitialLoading &&
                filteredAccounts.length > visibleAccounts.length && (
                  <p className="resource-more">
                    仅显示前 {ACCOUNT_LIMIT} 个，输入可继续过滤
                  </p>
                )}
            </div>
            <p className="resource-hint">
              未选账号时域名选择器默认展示全部账号；选择账号后可切换到“当前账号”标签。
            </p>
          </div>
        )}
      </div>

      <div className="resource-picker resource-picker-zone" ref={zoneRootRef}>
        <button
          type="button"
          className="resource-trigger"
          ref={zoneTriggerRef}
          aria-haspopup="dialog"
          aria-expanded={zoneOpen}
          aria-controls={zoneOpen ? "resource-zone-menu" : undefined}
          aria-label={zone ? `切换域名，当前 ${zone}` : "选择域名"}
          title={zone ? `当前域名 ${zone}` : "选择域名"}
          data-zone-picker
          onClick={toggleZoneMenu}
        >
          {currentZone ? (
            <span
              className={`zone-dot ${currentZone.status}`}
              aria-hidden="true"
            />
          ) : (
            <Globe2
              size={14}
              className="resource-trigger-icon"
              aria-hidden="true"
            />
          )}
          <span className="resource-picker-label">
            {zone || "选择域名"}
          </span>
          <ChevronDown
            size={14}
            aria-hidden="true"
            className={`resource-chevron ${zoneOpen ? "open" : ""}`}
          />
        </button>

        {zoneOpen && (
          <div
            className="resource-menu resource-menu-zone"
            id="resource-zone-menu"
            role="dialog"
            aria-label="选择域名"
            data-zone-menu
          >
            <div className="resource-section-head">
              <h4>
                <Globe2 size={13} aria-hidden="true" /> 域名
              </h4>
              <span className="resource-section-actions">
                {syncActive && sync ? (
                  <span
                    className="resource-sync-status is-active"
                    role="status"
                    data-resource-sync-status="active"
                  >
                    <Loader2 size={11} className="spin" aria-hidden="true" />
                    {sync.accounts_finished}/{sync.accounts_total} 账号
                  </span>
                ) : syncFailed && sync ? (
                  <span
                    className="resource-sync-status is-failed"
                    role="status"
                    data-resource-sync-status="failed"
                  >
                    <b>失败 {sync.accounts_failed}</b>
                    <button
                      type="button"
                      className="link-button"
                      onClick={retryFailed}
                      disabled={startSync.isPending}
                    >
                      {startSync.isPending ? "重试中…" : "重试"}
                    </button>
                  </span>
                ) : null}
                {zoneInitialLoading ? (
                  <span
                    className="resource-refreshing"
                    role="status"
                    aria-label="正在读取域名"
                  >
                    <Loader2 size={11} className="spin" aria-hidden="true" />
                  </span>
                ) : zoneRefreshing ? (
                  <span
                    className="resource-refreshing"
                    role="status"
                    aria-label={`正在刷新域名列表，当前 ${scopedZones.length} 个`}
                    title="正在刷新域名列表"
                  >
                    <Loader2 size={11} className="spin" aria-hidden="true" />
                    <span>{headerCount}</span>
                  </span>
                ) : (
                  <span>{headerCount}</span>
                )}
                <button type="button" className="link-button" onClick={addZone}>
                  <Plus size={12} aria-hidden="true" /> 添加
                </button>
                <button
                  type="button"
                  className="link-button"
                  onClick={manageZones}
                >
                  管理
                </button>
              </span>
            </div>
            <div
              className="resource-zone-tabs"
              role="tablist"
              aria-label="域名范围"
            >
              {account && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "current"}
                  className={`resource-tab ${activeTab === "current" ? "active" : ""}`}
                  onClick={() => setZoneTab("current")}
                  data-zone-tab="current"
                >
                  当前账号
                </button>
              )}
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "all"}
                className={`resource-tab ${activeTab === "all" ? "active" : ""}`}
                onClick={() => setZoneTab("all")}
                data-zone-tab="all"
              >
                全部账号
              </button>
            </div>
            <label className="resource-search">
              <Search size={14} aria-hidden="true" />
              <input
                ref={zoneSearchRef}
                value={zoneQuery}
                onChange={(event) => setZoneQuery(event.target.value)}
                placeholder={
                  zoneInitialLoading
                    ? "正在读取域名…"
                    : activeTab === "all"
                      ? "搜索域名或账号"
                      : "过滤域名"
                }
                aria-label="过滤域名"
              />
            </label>
            <div
              className="resource-list"
              role="tabpanel"
              aria-busy={zoneInitialLoading || undefined}
            >
              {zoneInitialLoading && (
                <>
                  <p
                    className="resource-empty resource-loading"
                    role="status"
                  >
                    <Loader2 size={13} className="spin" aria-hidden="true" />
                    {activeTab === "current"
                      ? "正在读取该账号的域名…"
                      : "正在读取全部账号的域名…"}
                  </p>
                  <ResourceSkeletonRows rows={5} />
                </>
              )}
              {!zoneInitialLoading &&
                directoryError &&
                scopedZones.length === 0 && (
                  <div
                    className="resource-empty resource-error resource-error-block"
                    role="alert"
                  >
                    <span className="resource-error-title">域名读取失败</span>
                    <span className="resource-error-detail">
                      {directoryError}
                    </span>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => void directoryQuery.refetch()}
                      disabled={directoryQuery.isFetching}
                    >
                      {directoryQuery.isFetching ? (
                        <Loader2 size={12} className="spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw size={12} aria-hidden="true" />
                      )}
                      {directoryQuery.isFetching ? "重试中…" : "重试"}
                    </button>
                  </div>
                )}
              {!zoneInitialLoading &&
                directoryError &&
                scopedZones.length > 0 && (
                  <div
                    className="resource-empty resource-error resource-error-inline"
                    role="alert"
                  >
                    <span>刷新失败，显示上次结果</span>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => void directoryQuery.refetch()}
                      disabled={directoryQuery.isFetching}
                    >
                      {directoryQuery.isFetching ? (
                        <Loader2 size={12} className="spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw size={12} aria-hidden="true" />
                      )}
                      {directoryQuery.isFetching ? "重试中…" : "重试"}
                    </button>
                  </div>
                )}
              {!zoneInitialLoading &&
                !directoryError &&
                scopedZones.length === 0 &&
                (() => {
                  const scopeNames =
                    activeTab === "current" && account
                      ? [account]
                      : accounts.map((item) => item.name);
                  if (!settingsReady) {
                    return (
                      <p
                        className="resource-empty resource-loading"
                        role="status"
                      >
                        <Loader2
                          size={13}
                          className="spin"
                          aria-hidden="true"
                        />
                        正在读取同步设置…
                      </p>
                    );
                  }
                  const scopeAccountRows = (directory?.accounts ?? []).filter(
                    (row) => scopeNames.includes(row.account),
                  );
                  const hasCache = scopeAccountRows.some((row) =>
                    Boolean(row.synced_at),
                  );
                  if (manualMode && !hasCache) {
                    return (
                      <div
                        className="resource-empty resource-manual-empty"
                        role="status"
                        data-resource-manual-empty
                      >
                        <span>
                          自动拉取已关闭，当前没有可展示的域名缓存。
                        </span>
                        <span>
                          请到域名管理页手动同步后，再回来选择域名。
                        </span>
                        <button
                          type="button"
                          className="link-button"
                          onClick={manageZones}
                        >
                          去域名管理页同步
                        </button>
                      </div>
                    );
                  }
                  const pendingSync =
                    syncActive ||
                    (autoSyncEnabled &&
                      Boolean(
                        directory?.accounts.some(
                          (row) =>
                            scopeNames.includes(row.account) &&
                            row.needs_sync,
                        ),
                      ));
                  if (pendingSync) {
                    return (
                      <p className="resource-empty">
                        <Loader2 size={13} className="spin" aria-hidden="true" />
                        尚未同步完成，请稍候
                      </p>
                    );
                  }
                  return (
                    <p className="resource-empty">
                      {activeTab === "all"
                        ? "所有账号暂无域名"
                        : "该账号暂无域名"}
                      <button
                        type="button"
                        className="link-button"
                        onClick={addZone}
                      >
                        去添加
                      </button>
                    </p>
                  );
                })()}
              {!zoneInitialLoading &&
                scopedZones.length > 0 &&
                filteredZones.length === 0 && (
                  <p className="resource-empty">没有匹配域名</p>
                )}
              {!zoneInitialLoading &&
                visibleZones.map((item) => {
                  const selected =
                    item.name === zone &&
                    (!account || item.account === account);
                  return (
                    <button
                      type="button"
                      key={`${item.account}:${item.id || item.name}`}
                      className={`resource-option ${selected ? "active" : ""}`}
                      data-resource-kind="zone"
                      data-zone-account={item.account}
                      aria-pressed={selected}
                      onClick={() => chooseZone(item)}
                      title={`${item.account}/${item.name}`}
                    >
                      <span className="resource-option-name">
                        <span
                          className={`zone-dot ${item.status}`}
                          aria-hidden="true"
                        />
                        {item.name}
                      </span>
                      <small>
                        {activeTab === "all"
                          ? `${item.account} · ${zoneListStatusLabel(item.status)}`
                          : item.status}
                      </small>
                    </button>
                  );
                })}
              {!zoneInitialLoading &&
                filteredZones.length > visibleZones.length && (
                  <p className="resource-more">
                    仅显示前 {ZONE_LIMIT} 个，输入可继续过滤
                  </p>
                )}
            </div>
            <p
              className={`resource-hint${manualMode ? " is-manual" : ""}`}
              data-resource-sync-mode={
                manualMode ? "manual" : autoSyncEnabled ? "auto" : "unknown"
              }
            >
              {manualMode
                ? "自动拉取已关闭（手动同步）：仅显示已缓存域名，不会自动访问 Cloudflare；首次同步或更新请到域名管理页手动同步。"
                : "选择域名会同时切换账号；完整同步进度与错误详情在域名管理页查看。"}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
