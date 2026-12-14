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
  zonesLoading: boolean;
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

export default function ResourceSwitcher({
  accounts,
  zones,
  account,
  zone,
  accountsLoading,
  zonesLoading,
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
    setZoneOpen((value) => !value);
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
              <span>{accounts.length}</span>
            </div>
            <label className="resource-search">
              <Search size={14} aria-hidden="true" />
              <input
                ref={accountSearchRef}
                value={accountQuery}
                onChange={(event) => setAccountQuery(event.target.value)}
                placeholder="搜索账号或邮箱"
                aria-label="搜索账号"
              />
            </label>
            <div className="resource-list">
              {accountsLoading && accounts.length === 0 && (
                <p className="resource-empty" role="status">
                  <Loader2 size={13} className="spin" aria-hidden="true" />
                  正在读取账号…
                </p>
              )}
              {accountsError && accounts.length === 0 && (
                <div className="resource-empty resource-error">
                  <span>账号读取失败</span>
                  <button
                    type="button"
                    className="link-button"
                    onClick={onRetryAccounts}
                  >
                    <RefreshCw size={12} aria-hidden="true" /> 重试
                  </button>
                </div>
              )}
              {!accountsLoading &&
                !accountsError &&
                filteredAccounts.length === 0 && (
                  <p className="resource-empty">没有匹配账号</p>
                )}
              {visibleAccounts.map((item) => (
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
              {filteredAccounts.length > visibleAccounts.length && (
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
                <span>{zones.length}</span>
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
                placeholder="过滤域名"
                aria-label="过滤域名"
              />
            </label>
            <div className="resource-list">
              {!account && <p className="resource-empty">先选择账号</p>}
              {account && zonesLoading && zones.length === 0 && (
                <p className="resource-empty" role="status">
                  <Loader2 size={13} className="spin" aria-hidden="true" />
                  正在读取域名…
                </p>
              )}
              {account && zonesError && zones.length === 0 && (
                <div className="resource-empty resource-error">
                  <span>域名读取失败</span>
                  <button
                    type="button"
                    className="link-button"
                    onClick={onRetryZones}
                  >
                    <RefreshCw size={12} aria-hidden="true" /> 重试
                  </button>
                </div>
              )}
              {account &&
                !zonesLoading &&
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
              {account && zones.length > 0 && filteredZones.length === 0 && (
                <p className="resource-empty">没有匹配域名</p>
              )}
              {visibleZones.map((item) => (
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
              {filteredZones.length > visibleZones.length && (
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
