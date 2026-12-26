import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  useAddEmailRoutingAddress,
  useEmailRoutingAddresses,
  useEmailRoutingStatus,
  useZones,
} from "../../api/hooks";
import type { Account } from "../../types";
import AccountTargetsSection from "./AccountTargetsSection";
import AdvancedDetails from "./AdvancedDetails";
import CatchAllSection from "./CatchAllSection";
import DomainSettingsSection from "./DomainSettingsSection";
import RulesSection from "./RulesSection";
import { errorText, sameEmail } from "./helpers";
import type { EmailRoutingTarget, EmailRoutingQuery } from "./types";

type Props = {
  variant: "advanced" | "drawer";
  accounts?: Account[];
  defaultAccount?: string;
  defaultZone?: string;
  fixedAccount?: string;
  fixedZone?: string;
  onNotify?: (message: string) => void;
};

type RefetchResult<T> = { data?: T; error?: unknown };

async function refetchChecked<T>(
  query: EmailRoutingQuery<T>,
): Promise<T | undefined> {
  const result = (await query.refetch()) as RefetchResult<T> | undefined;
  if (result?.error) throw result.error;
  return result?.data;
}

export default function EmailRoutingWorkspace({
  variant,
  accounts,
  defaultAccount = "",
  defaultZone = "",
  fixedAccount = "",
  fixedZone = "",
  onNotify,
}: Props) {
  const isDrawer = variant === "drawer";
  const [accountState, setAccountState] = useState(defaultAccount);
  const [zoneState, setZoneState] = useState(defaultZone);
  const [selectedEmail, setSelectedEmail] = useState("");
  const [refreshingEmail, setRefreshingEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const previousDefaults = useRef({ account: defaultAccount, zone: defaultZone });

  const account = isDrawer ? fixedAccount : accountState;
  const zone = isDrawer ? fixedZone : zoneState;

  const zonesQuery = useZones(
    account,
    variant === "advanced" && Boolean(account),
  );
  const addressesQuery = useEmailRoutingAddresses(
    account,
    Boolean(account),
  );
  const activeZone = useMemo(() => {
    if (isDrawer) return zone;
    if (!zone) return "";
    return (zonesQuery.data ?? []).some((item) => item.name === zone)
      ? zone
      : "";
  }, [isDrawer, zone, zonesQuery.data]);
  const statusQuery = useEmailRoutingStatus(account, activeZone);
  const addAddress = useAddEmailRoutingAddress();

  const notifyMessage = useCallback((text: string) => {
    setMessage(text);
    setError("");
  }, []);
  const notifyError = useCallback((text: string) => {
    setError(text);
    setMessage("");
  }, []);

  useEffect(() => {
    if (isDrawer) return;
    const previous = previousDefaults.current;
    if (defaultAccount && defaultAccount !== previous.account) {
      previous.account = defaultAccount;
      setAccountState(defaultAccount);
      setZoneState("");
    }
    if (defaultZone && defaultZone !== previous.zone) {
      previous.zone = defaultZone;
      setZoneState(defaultZone);
    }
  }, [isDrawer, defaultAccount, defaultZone]);

  useEffect(() => {
    if (!account) return;
    if (
      accounts &&
      accounts.length > 0 &&
      !accounts.some((item) => item.name === account)
    ) {
      if (!isDrawer) setAccountState("");
    }
  }, [account, accounts, isDrawer]);

  useEffect(() => {
    setSelectedEmail("");
    setMessage("");
    setError("");
  }, [account]);

  useEffect(() => {
    setMessage("");
    setError("");
  }, [activeZone]);

  useEffect(() => {
    if (isDrawer) return;
    const list = zonesQuery.data ?? [];
    if (zonesQuery.isLoading) return;
    if (list.length === 0) {
      if (zone) setZoneState("");
      return;
    }
    if (!zone || !list.some((item) => item.name === zone)) {
      const preferred = list.find((item) => item.name === defaultZone);
      setZoneState(preferred?.name ?? list[0].name);
    }
  }, [isDrawer, zonesQuery.data, zonesQuery.isLoading, zone, defaultZone]);

  useEffect(() => {
    if (!account) return;
    if (addressesQuery.isLoading || addressesQuery.isError) return;
    const list = addressesQuery.data?.items ?? [];
    const accountEmail = addressesQuery.data?.account_email ?? "";
    const known = new Set(list.map((item) => item.email.toLowerCase()));
    const validSelection = Boolean(
      selectedEmail &&
        (known.has(selectedEmail.toLowerCase()) ||
          (accountEmail && sameEmail(accountEmail, selectedEmail))),
    );
    if (validSelection) return;
    let next = "";
    if (accountEmail) next = accountEmail;
    else if (list.some((item) => item.verified)) {
      next = list.find((item) => item.verified)?.email ?? "";
    } else if (list.length > 0) {
      next = list[0].email;
    }
    setSelectedEmail(next);
  }, [
    account,
    addressesQuery.data,
    addressesQuery.isLoading,
    addressesQuery.isError,
    selectedEmail,
  ]);

  const addresses = addressesQuery.data?.items ?? [];
  const accountEmail = addressesQuery.data?.account_email ?? "";

  const target: EmailRoutingTarget | null = useMemo(() => {
    if (!selectedEmail) return null;
    const existing = addresses.find((item) =>
      sameEmail(item.email, selectedEmail),
    );
    if (existing) {
      return {
        email: existing.email,
        exists: true,
        verified: Boolean(existing.verified),
        isAccountEmail: Boolean(
          accountEmail && sameEmail(accountEmail, existing.email),
        ),
      };
    }
    if (accountEmail && sameEmail(accountEmail, selectedEmail)) {
      return {
        email: accountEmail,
        exists: false,
        verified: false,
        isAccountEmail: true,
      };
    }
    return null;
  }, [addresses, selectedEmail, accountEmail]);

  const targetVerified = Boolean(target?.verified);
  const status = statusQuery.data;
  const zoneStatus = status?.zone_status ?? "";
  const catchAllTo = status?.catch_all.forward_to ?? [];
  const nonCloudflareMx = status?.non_cloudflare_mx ?? [];
  const statusLoading = Boolean(activeZone) && statusQuery.isLoading;
  const zonesPending = Boolean(account) && zonesQuery.isPending;
  const zonesRefreshing =
    Boolean(account) && zonesQuery.isFetching && !zonesPending;

  const ensureTargetVerified = useCallback(
    async (email: string) => {
      const normalized = email.trim().toLowerCase();
      if (!normalized) {
        return {
          email: "",
          verified: false,
          exists: false,
          created: false,
          message: "未选择转发目标邮箱",
        };
      }
      const isAccountEmail = Boolean(
        accountEmail && sameEmail(accountEmail, normalized),
      );
      const existing = (addressesQuery.data?.items ?? []).find((item) =>
        sameEmail(item.email, normalized),
      );
      if (existing?.verified) {
        return {
          email: normalized,
          verified: true,
          exists: true,
          created: false,
          message: "目标邮箱已验证",
        };
      }
      if (!isAccountEmail) {
        return {
          email: normalized,
          verified: false,
          exists: Boolean(existing),
          created: false,
          message: existing
            ? `目标邮箱 ${normalized} 尚未验证；请先完成验证后再操作`
            : `目标邮箱 ${normalized} 尚未添加；请先添加并完成验证`,
        };
      }
      const result = await addAddress.mutateAsync({
        account,
        email: normalized,
      });
      let refreshed: typeof addresses = [];
      try {
        const data = await refetchChecked(addressesQuery);
        refreshed = data?.items ?? [];
      } catch (err) {
        throw new Error(
          `账号注册邮箱已提交添加，但刷新目标列表失败：${errorText(err)}`,
        );
      }
      const updated = refreshed.find((item) =>
        sameEmail(item.email, normalized),
      );
      if (!updated?.verified) {
        return {
          email: normalized,
          verified: false,
          exists: Boolean(updated),
          created: result.created,
          message: `账号注册邮箱 ${normalized} 仍待验证；已发送验证邮件，请完成验证后再操作（未修改 DNS、MX、路由或规则）`,
        };
      }
      return {
        email: normalized,
        verified: true,
        exists: true,
        created: result.created,
        message: result.message,
      };
    },
    [account, accountEmail, addressesQuery, addAddress],
  );

  async function refreshAll() {
    setMessage("");
    setError("");
    try {
      await refetchChecked(addressesQuery);
      if (activeZone) {
        await refetchChecked(statusQuery);
      }
      onNotify?.("邮箱转发状态已刷新");
      setMessage("邮箱转发状态已刷新");
    } catch (err) {
      notifyError(errorText(err));
    }
  }

  async function refreshStatusOnly() {
    try {
      await refetchChecked(statusQuery);
    } catch (err) {
      notifyError(errorText(err));
    }
  }

  async function handleRefreshAddress(email: string) {
    setMessage("");
    setError("");
    setRefreshingEmail(email);
    try {
      const addressData = await refetchChecked(addressesQuery);
      const refreshedAddress = (addressData?.items ?? []).find((item) =>
        sameEmail(item.email, email),
      );
      if (activeZone) {
        await refetchChecked(statusQuery);
      }
      setSelectedEmail(email);
      notifyMessage(
        refreshedAddress?.verified
          ? `${email} 已验证，可直接用于本账号下任意域名。`
          : `${email} 仍未验证，请检查收件箱和垃圾箱。`,
      );
      onNotify?.("目标邮箱验证状态已刷新");
    } catch (err) {
      notifyError(errorText(err));
    } finally {
      setRefreshingEmail("");
    }
  }

  function handleAccountChange(name: string) {
    if (isDrawer) return;
    setAccountState(name);
    setZoneState("");
  }

  function handleZoneChange(name: string) {
    if (isDrawer) return;
    setZoneState(name);
  }

  function handleSelectAddress(email: string) {
    setSelectedEmail(email);
    setMessage("");
    setError("");
  }

  return (
    <>
      {!isDrawer && zonesQuery.isError && (
        <div className="error-inline email-routing-error-row" role="alert">
          <span>读取域名列表失败：{errorText(zonesQuery.error)}</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void zonesQuery.refetch()}
            disabled={zonesQuery.isFetching}
          >
            {zonesQuery.isFetching ? (
              <Loader2 size={13} className="spin" aria-hidden="true" />
            ) : (
              <RefreshCw size={13} aria-hidden="true" />
            )}
            {zonesQuery.isFetching ? "重试中…" : "重试"}
          </button>
        </div>
      )}

      <div
        className={`email-routing-scopes ${isDrawer ? "is-single" : ""}`}
      >
        <AccountTargetsSection
          key={account}
          account={account}
          accounts={isDrawer ? undefined : accounts}
          accountLocked={isDrawer}
          onAccountChange={handleAccountChange}
          addressesQuery={addressesQuery}
          selectedEmail={selectedEmail}
          onSelect={handleSelectAddress}
          refreshingEmail={refreshingEmail}
          onRefreshAddress={handleRefreshAddress}
          onAddressAdded={(result) => {
            setSelectedEmail(result.email);
            setMessage(result.message);
            setError("");
          }}
          onNotifyError={notifyError}
        />

        <section
          className="email-routing-scope"
          aria-labelledby="email-routing-domain-title"
        >
          <div className="email-routing-scope-head">
            <span className="email-routing-tag">域名级</span>
            <h3 id="email-routing-domain-title">
              {isDrawer ? "域名邮箱设置与转发" : "启用转发"}
            </h3>
            <span className="email-routing-scope-note">
              每个域名单独启用与配置
            </span>
          </div>

          {!isDrawer && (
            <div className="form-grid email-routing-domain-form">
              <label className="field">
                <span className="field-label">
                  域名
                  {zonesPending && (
                    <Loader2
                      size={12}
                      className="spin field-label-spinner"
                      aria-hidden="true"
                    />
                  )}
                  {zonesRefreshing && (
                    <span className="field-label-note">正在刷新列表…</span>
                  )}
                </span>
                <select
                  value={zone}
                  onChange={(event) => handleZoneChange(event.target.value)}
                  disabled={!account || zonesPending}
                  aria-busy={zonesPending || undefined}
                >
                  {zonesPending ? (
                    <option value="">正在读取域名…</option>
                  ) : zonesQuery.isError && !zonesQuery.data ? (
                    <option value="">域名读取失败</option>
                  ) : (
                    <>
                      <option value="">选择域名</option>
                      {(zonesQuery.data ?? []).map((item) => (
                        <option key={item.id || item.name} value={item.name}>
                          {item.name}
                          {item.status !== "active" ? "（pending）" : ""}
                        </option>
                      ))}
                    </>
                  )}
                </select>
              </label>
            </div>
          )}

          <DomainSettingsSection
            account={account}
            activeZone={activeZone}
            addressesQuery={addressesQuery}
            statusQuery={statusQuery}
            statusLoading={statusLoading}
            target={target}
            targetVerified={targetVerified}
            refreshingEmail={refreshingEmail}
            refreshAll={refreshAll}
            handleRefreshAddress={handleRefreshAddress}
            ensureTargetVerified={ensureTargetVerified}
            onMessage={notifyMessage}
            onError={notifyError}
            onNotify={onNotify}
          />

          <CatchAllSection
            account={account}
            activeZone={activeZone}
            status={status}
            statusLoading={statusLoading}
            statusError={statusQuery.error}
            statusFetching={statusQuery.isFetching}
            refreshStatus={refreshStatusOnly}
            target={target}
            targetVerified={targetVerified}
            ensureTargetVerified={ensureTargetVerified}
            onMessage={notifyMessage}
            onError={notifyError}
            onNotify={onNotify}
          />

          <RulesSection
            account={account}
            activeZone={activeZone}
            status={status}
            statusLoading={statusLoading}
            statusError={statusQuery.error}
            statusFetching={statusQuery.isFetching}
            refreshStatus={refreshStatusOnly}
            addresses={addresses}
            accountEmail={accountEmail}
            selectedEmail={selectedEmail}
            ensureTargetVerified={ensureTargetVerified}
            onMessage={notifyMessage}
            onNotify={onNotify}
          />

          {nonCloudflareMx.length > 0 && (
            <div className="inline-warning email-routing-mx-warning">
              <AlertTriangle size={13} aria-hidden="true" />
              <span>
                检测到非 Cloudflare MX：{nonCloudflareMx.join(", ")}
                。启用 Email Routing 会替换现有 MX，原邮箱可能中断。
              </span>
            </div>
          )}
          <AdvancedDetails
            status={status}
            zoneStatus={zoneStatus}
            catchAllTo={catchAllTo}
            nonCloudflareMx={nonCloudflareMx}
          />
        </section>
      </div>

      {message && (
        <div className="success-inline email-routing-notice" role="status">
          {message}
        </div>
      )}
      {error && (
        <div className="error-inline email-routing-notice" role="alert">
          {error}
        </div>
      )}
    </>
  );
}
