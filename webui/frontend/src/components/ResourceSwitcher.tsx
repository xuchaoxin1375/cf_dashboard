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
import type { Account, Zone } from "../types";

type Props = {
  accounts: Account[];
  zones: Zone[];
  account: string;
  zone: string;
  accountsLoading: boolean;
  accountsFetching: boolean;
  zonesLoading: boolean;
  zonesFetching: boolean;
  accountsError: string | null;
  zonesError: string | null;
  onAccount: (name: string) => void;
  onZone: (name: string) => void;
  onRequestZones: () => void;
  onAddZone: () => void;
  onManageZones: () => void;
  onRetryAccounts: () => void;
  onRetryZones: () => void;
};

const ACCOUNT_LIMIT = 60;
const ZONE_LIMIT = 80;
const SKELETON_WIDTHS = ["skeleton-w-70", "skeleton-w-55", "skeleton-w-60", "skeleton-w-45", "skeleton-w-65"];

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

export default function ResourceSwitcher({
  accounts,
  zones,
  account,
  zone,
  accountsLoading,
  accountsFetching,
  zonesLoading,
  zonesFetching,
  accountsError,
  zonesError,
  onAccount,
  onZone,
  onRequestZones,
  onAddZone,
  onManageZones,
  onRetryAccounts,
  onRetryZones,
}: Props) {
  const [accountOpen, setAccountOpen] = useState(false);
  const [zoneOpen, setZoneOpen] = useState(false);
  const [accountQuery, setAccountQuery] = useState("");
  const [zoneQuery, setZoneQuery] = useState("");
  const accountRootRef = useRef<HTMLDivElement>(null);
  const zoneRootRef = useRef<HTMLDivElement>(null);
  const accountTriggerRef = useRef<HTMLButtonElement>(null);
  const zoneTriggerRef = useRef<HTMLButtonElement>(null);
  const accountSearchRef = useRef<HTMLInputElement>(null);
  const zoneSearchRef = useRef<HTMLInputElement>(null);

  const filteredAccounts = useMemo(() => {
    const query = accountQuery.trim().toLowerCase();
    if (!query) return accounts;
    return accounts.filter(
      (item) =>
        item.name.toLowerCase().includes(query) ||
        item.email.toLowerCase().includes(query),
    );
  }, [accounts, accountQuery]);

  const filteredZones = useMemo(() => {
    const query = zoneQuery.trim().toLowerCase();
    if (!query) return zones;
    return zones.filter((item) => item.name.toLowerCase().includes(query));
  }, [zones, zoneQuery]);

  const visibleAccounts = filteredAccounts.slice(0, ACCOUNT_LIMIT);
  const visibleZones = filteredZones.slice(0, ZONE_LIMIT);
  const currentZone = zones.find((item) => item.name === zone);
  const accountInitialLoading = accountsLoading && accounts.length === 0;
  const zoneInitialLoading =
    Boolean(account) &&
    (zonesLoading || (zonesFetching && zones.length === 0));
  const zoneRefreshing = Boolean(account) && zonesFetching && zones.length > 0;

  useEffect(() => {
    if (!accountOpen) return;
    const timer = window.setTimeout(() => accountSearchRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, [accountOpen]);

  useEffect(() => {
    if (!zoneOpen) return;
    onRequestZones();
    const timer = window.setTimeout(() => zoneSearchRef.current?.focus(), 20);
    return () => window.clearTimeout(timer);
  }, [zoneOpen, onRequestZones]);

  useEffect(() => {
    if (!accountOpen) setAccountQuery("");
  }, [accountOpen]);

  useEffect(() => {
    if (!zoneOpen) setZoneQuery("");
  }, [zoneOpen]);

  useEffect(() => {
    if (!account) setZoneOpen(false);
  }, [account]);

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

  function chooseZone(name: string) {
    onZone(name);
    setZoneOpen(false);
    zoneTriggerRef.current?.focus();
  }

  function toggleAccountMenu() {
    setZoneOpen(false);
    setAccountOpen((value) => !value);
  }

  function toggleZoneMenu() {
    setAccountOpen(false);
    // 未选账号时先选账号；域名列表依赖账号。
    if (!account) {
      setAccountOpen(true);
      return;
    }
    if (zoneOpen) {
      setZoneOpen(false);
      return;
    }
    // 同步声明“需要域名列表”，避免打开首帧闪出“该账号暂无域名”。
    onRequestZones();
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
              选择账号后，再打开域名选择器读取该账号的域名。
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
          aria-label={
            account
              ? zone
                ? `切换域名，当前 ${zone}`
                : "选择域名"
              : "选择域名，需先选择账号"
          }
          title={
            account
              ? zone
                ? `当前域名 ${zone}`
                : "选择域名"
              : "先选择账号，再选择域名"
          }
          data-zone-picker
          data-account-required={!account}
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
                    aria-label={`正在刷新域名列表，当前 ${zones.length} 个`}
                    title="正在刷新域名列表"
                  >
                    <Loader2 size={11} className="spin" aria-hidden="true" />
                    <span>{zones.length}</span>
                  </span>
                ) : (
                  <span>{zones.length}</span>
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
            <label className="resource-search">
              <Search size={14} aria-hidden="true" />
              <input
                ref={zoneSearchRef}
                value={zoneQuery}
                onChange={(event) => setZoneQuery(event.target.value)}
                placeholder={
                  zoneInitialLoading ? "正在读取域名…" : "过滤域名"
                }
                aria-label="过滤域名"
              />
            </label>
            <div
              className="resource-list"
              aria-busy={zoneInitialLoading || undefined}
            >
              {!account && <p className="resource-empty">先选择账号</p>}
              {zoneInitialLoading && (
                <>
                  <p
                    className="resource-empty resource-loading"
                    role="status"
                  >
                    <Loader2 size={13} className="spin" aria-hidden="true" />
                    正在读取该账号的域名…
                  </p>
                  <ResourceSkeletonRows rows={5} />
                </>
              )}
              {account &&
                !zoneInitialLoading &&
                zonesError &&
                zones.length === 0 && (
                  <div
                    className="resource-empty resource-error resource-error-block"
                    role="alert"
                  >
                    <span className="resource-error-title">域名读取失败</span>
                    {zonesError && (
                      <span className="resource-error-detail">
                        {zonesError}
                      </span>
                    )}
                    <button
                      type="button"
                      className="link-button"
                      onClick={onRetryZones}
                      disabled={zonesFetching}
                    >
                      {zonesFetching ? (
                        <Loader2 size={12} className="spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw size={12} aria-hidden="true" />
                      )}
                      {zonesFetching ? "重试中…" : "重试"}
                    </button>
                  </div>
                )}
              {account && zones.length > 0 && zonesError && (
                <div
                  className="resource-empty resource-error resource-error-inline"
                  role="alert"
                >
                  <span>刷新失败，显示上次结果</span>
                  <button
                    type="button"
                    className="link-button"
                    onClick={onRetryZones}
                    disabled={zonesFetching}
                  >
                    {zonesFetching ? (
                      <Loader2 size={12} className="spin" aria-hidden="true" />
                    ) : (
                      <RefreshCw size={12} aria-hidden="true" />
                    )}
                    {zonesFetching ? "重试中…" : "重试"}
                  </button>
                </div>
              )}
              {account &&
                !zoneInitialLoading &&
                !zonesError &&
                zones.length === 0 && (
                  <p className="resource-empty">
                    该账号暂无域名
                    <button
                      type="button"
                      className="link-button"
                      onClick={addZone}
                    >
                      去添加
                    </button>
                  </p>
                )}
              {account &&
                !zoneInitialLoading &&
                zones.length > 0 &&
                filteredZones.length === 0 && (
                  <p className="resource-empty">没有匹配域名</p>
                )}
              {account &&
                !zoneInitialLoading &&
                visibleZones.map((item) => (
                  <button
                    type="button"
                    key={item.id}
                    className={`resource-option ${
                      item.name === zone ? "active" : ""
                    }`}
                    data-resource-kind="zone"
                    aria-pressed={item.name === zone}
                    onClick={() => chooseZone(item.name)}
                  >
                    <span className="resource-option-name">
                      <span
                        className={`zone-dot ${item.status}`}
                        aria-hidden="true"
                      />
                      {item.name}
                    </span>
                    <small>{item.status}</small>
                  </button>
                ))}
              {account &&
                !zoneInitialLoading &&
                filteredZones.length > visibleZones.length && (
                  <p className="resource-more">
                    仅显示前 {ZONE_LIMIT} 个，输入可继续过滤
                  </p>
                )}
            </div>
            <p className="resource-hint">
              域名列表按账号读取；记录表只加载当前域名。
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
