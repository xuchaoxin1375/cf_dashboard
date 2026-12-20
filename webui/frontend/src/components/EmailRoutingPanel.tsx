import {
  AlertTriangle,
  ExternalLink,
  Loader2,
  Mail,
  Plus,
  RefreshCw,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  useAddEmailRoutingAddress,
  useCompleteEmailRouting,
  useEmailRoutingAddresses,
  useEmailRoutingStatus,
  useZones,
} from "../api/hooks";
import type { Account } from "../types";
import EmailRoutingNotes from "./EmailRoutingNotes";
import AddAddressForm from "./email-routing/AddAddressForm";
import AddressRow from "./email-routing/AddressRow";
import AdvancedDetails from "./email-routing/AdvancedDetails";
import StatusCard from "./email-routing/StatusCard";
import { errorText, sameEmail } from "./email-routing/helpers";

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
  const [account, setAccount] = useState(defaultAccount);
  const [zone, setZone] = useState(defaultZone);
  const [selectedEmail, setSelectedEmail] = useState("");
  const [addOpen, setAddOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [formError, setFormError] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [refreshingEmail, setRefreshingEmail] = useState("");
  const [confirming, setConfirming] = useState<"catch-all" | "mx" | null>(
    null,
  );
  const previousDefaults = useRef({ account: defaultAccount, zone: defaultZone });
  const newEmailRef = useRef<HTMLInputElement>(null);
  const addToggleRef = useRef<HTMLButtonElement>(null);
  const cancelConfirmRef = useRef<HTMLButtonElement>(null);
  const completeButtonRef = useRef<HTMLButtonElement>(null);

  const zonesQuery = useZones(account);
  const addressesQuery = useEmailRoutingAddresses(account);
  const activeZone = useMemo(() => {
    if (!zone) return "";
    return (zonesQuery.data ?? []).some((item) => item.name === zone)
      ? zone
      : "";
  }, [zone, zonesQuery.data]);
  const statusQuery = useEmailRoutingStatus(account, activeZone);
  const addAddress = useAddEmailRoutingAddress();
  const complete = useCompleteEmailRouting();

  useEffect(() => {
    const previous = previousDefaults.current;
    if (defaultAccount && defaultAccount !== previous.account) {
      setAccount(defaultAccount);
      previous.account = defaultAccount;
    }
    if (defaultZone && defaultZone !== previous.zone) {
      setZone(defaultZone);
      previous.zone = defaultZone;
    }
  }, [defaultAccount, defaultZone]);

  useEffect(() => {
    if (!account) return;
    if (!accounts.some((item) => item.name === account)) {
      setAccount("");
    }
  }, [account, accounts]);

  useEffect(() => {
    setZone("");
    setSelectedEmail("");
    setAddOpen(false);
    setNewEmail("");
    setFormError("");
    setMessage("");
    setError("");
    setConfirming(null);
  }, [account]);

  useEffect(() => {
    setMessage("");
    setError("");
    setConfirming(null);
  }, [activeZone]);

  useEffect(() => {
    const list = zonesQuery.data ?? [];
    if (zonesQuery.isLoading) return;
    if (list.length === 0) {
      if (zone) setZone("");
      return;
    }
    if (!zone || !list.some((item) => item.name === zone)) {
      const preferred = list.find((item) => item.name === defaultZone);
      setZone(preferred?.name ?? list[0].name);
    }
  }, [zonesQuery.data, zonesQuery.isLoading, zone, defaultZone]);

  useEffect(() => {
    const list = addressesQuery.data?.items ?? [];
    if (!list.length) {
      if (!addressesQuery.isLoading && selectedEmail) setSelectedEmail("");
      return;
    }
    if (
      !selectedEmail ||
      !list.some((item) => sameEmail(item.email, selectedEmail))
    ) {
      const next = list.find((item) => item.verified) ?? list[0];
      setSelectedEmail(next?.email ?? "");
    }
  }, [addressesQuery.data, addressesQuery.isLoading, selectedEmail]);

  useEffect(() => {
    if (addOpen) newEmailRef.current?.focus();
  }, [addOpen]);

  useEffect(() => {
    if (confirming) cancelConfirmRef.current?.focus();
  }, [confirming]);

  const addresses = addressesQuery.data?.items ?? [];
  const verifiedAddresses = useMemo(
    () => addresses.filter((item) => item.verified),
    [addresses],
  );
  const pendingAddresses = useMemo(
    () => addresses.filter((item) => !item.verified),
    [addresses],
  );
  const target = useMemo(
    () =>
      addresses.find((item) => sameEmail(item.email, selectedEmail)) ?? null,
    [addresses, selectedEmail],
  );
  const status = statusQuery.data;
  const zoneStatus = status?.zone_status ?? "";
  const catchAllTo = status?.catch_all.forward_to ?? [];
  const catchAllEnabled = Boolean(status?.catch_all.enabled);
  const nonCloudflareMx = status?.non_cloudflare_mx ?? [];
  const targetVerified = Boolean(target?.verified);
  const configured = Boolean(
    target &&
      targetVerified &&
      catchAllEnabled &&
      catchAllTo.some((email) => sameEmail(email, target.email)),
  );
  const conflict = Boolean(catchAllEnabled && catchAllTo.length > 0 && !configured);
  const zoneActive = zoneStatus === "active";
  const canComplete = Boolean(
    targetVerified &&
      activeZone &&
      zoneActive &&
      !configured &&
      !complete.isPending,
  );
  const addressesLoading = addressesQuery.isLoading;
  const statusLoading = Boolean(activeZone) && statusQuery.isLoading;
  const zonesPending = Boolean(account) && zonesQuery.isPending;
  const zonesRefreshing = Boolean(account) && zonesQuery.isFetching && !zonesPending;
  const hasAddresses = verifiedAddresses.length > 0 || pendingAddresses.length > 0;
  const selectedPending = Boolean(target && !target.verified);
  const pendingOpen = pendingAddresses.some((item) =>
    sameEmail(item.email, selectedEmail),
  );
  const targetOptions = useMemo(() => {
    const options = verifiedAddresses.map((item) => item.email);
    if (target && !target.verified) options.push(target.email);
    return options;
  }, [verifiedAddresses, target]);

  function handleAccountChange(name: string) {
    setAccount(name);
    setZone("");
    setSelectedEmail("");
    setAddOpen(false);
    setNewEmail("");
    setFormError("");
    setMessage("");
    setError("");
    setConfirming(null);
  }

  function handleZoneChange(name: string) {
    setZone(name);
    setMessage("");
    setError("");
    setConfirming(null);
  }

  function handleSelectAddress(email: string) {
    setSelectedEmail(email);
    setMessage("");
    setError("");
    setConfirming(null);
  }

  function handleToggleAdd() {
    setAddOpen((open) => !open);
    setFormError("");
  }

  function handleCancelAdd() {
    setAddOpen(false);
    setNewEmail("");
    setFormError("");
    window.requestAnimationFrame(() => addToggleRef.current?.focus());
  }

  async function handleAdd() {
    if (adding) return;
    const email = newEmail.trim().toLowerCase();
    if (!email) {
      setFormError("请输入目标邮箱");
      window.requestAnimationFrame(() => newEmailRef.current?.focus());
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      setFormError("目标邮箱格式不正确");
      window.requestAnimationFrame(() => newEmailRef.current?.focus());
      return;
    }
    setFormError("");
    setError("");
    setMessage("");
    setAdding(true);
    try {
      const result = await addAddress.mutateAsync({ account, email });
      try {
        const refreshed = await addressesQuery.refetch();
        if (refreshed.error) throw refreshed.error;
      } catch (err) {
        setError(`目标地址已提交，但刷新列表失败：${errorText(err)}`);
      }
      setSelectedEmail(result.email);
      setAddOpen(false);
      setNewEmail("");
      setMessage(result.message);
      window.requestAnimationFrame(() => addToggleRef.current?.focus());
    } catch (err) {
      setFormError(errorText(err));
    } finally {
      setAdding(false);
    }
  }

  async function refresh() {
    setMessage("");
    setError("");
    try {
      const addressResult = await addressesQuery.refetch();
      if (addressResult.error) throw addressResult.error;
      if (activeZone) {
        const statusResult = await statusQuery.refetch();
        if (statusResult.error) throw statusResult.error;
      }
      onNotify("邮箱转发状态已刷新");
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function handleRefreshAddress(email: string) {
    setMessage("");
    setError("");
    setRefreshingEmail(email);
    try {
      const addressResult = await addressesQuery.refetch();
      if (addressResult.error) throw addressResult.error;
      const refreshedAddress = (addressResult.data?.items ?? []).find((item) =>
        sameEmail(item.email, email),
      );
      if (activeZone) {
        const statusResult = await statusQuery.refetch();
        if (statusResult.error) throw statusResult.error;
      }
      setSelectedEmail(email);
      setMessage(
        refreshedAddress?.verified
          ? `${email} 已验证，可直接用于本账号下任意域名。`
          : `${email} 仍未验证，请检查收件箱和垃圾箱。`,
      );
      onNotify("目标邮箱验证状态已刷新");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setRefreshingEmail("");
    }
  }

  async function runComplete() {
    if (!target || !activeZone || !targetVerified || !zoneActive) {
      setConfirming(null);
      setError("无法完成配置：目标邮箱未验证或域名未激活。");
      return;
    }
    setError("");
    setMessage("");
    try {
      const result = await complete.mutateAsync({
        account,
        zone: activeZone,
        email: target.email,
      });
      setConfirming(null);
      setMessage(result.message || "邮箱转发已配置");
      onNotify("邮箱转发已配置");
    } catch (err) {
      setConfirming(null);
      setError(errorText(err));
    }
  }

  function handleCompleteClick() {
    if (!canComplete) return;
    if (conflict || nonCloudflareMx.length > 0) {
      setConfirming(conflict ? "catch-all" : "mx");
      setMessage("");
      setError("");
      return;
    }
    void runComplete();
  }

  function handleCancelConfirm() {
    setConfirming(null);
    window.requestAnimationFrame(() => completeButtonRef.current?.focus());
  }





  return (
    <section className="panel wide">
      <div className="panel-head">
        <Mail size={17} aria-hidden="true" />
        <div>
          <h2>邮箱转发（Email Routing）</h2>
          <p>目标邮箱按账号共享：验证一次，本账号下所有域名都可复用。</p>
        </div>
      </div>

      {zonesQuery.isError && (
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

      <div className="email-routing-scopes">
        <section
          className="email-routing-scope"
          aria-labelledby="email-routing-account-title"
        >
          <div className="email-routing-scope-head">
            <span className="email-routing-tag">账号级</span>
            <h3 id="email-routing-account-title">目标邮箱</h3>
            <span className="email-routing-scope-note">
              验证一次，账号内所有域名复用
            </span>
          </div>

          <div className="email-routing-account-row">
            <label className="field">
              <span className="field-label">账号</span>
              <select
                value={account}
                onChange={(event) => handleAccountChange(event.target.value)}
                disabled={adding}
              >
                <option value="">选择账号</option>
                {accounts.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <span className="email-routing-counts">
              {addressesQuery.isError
                ? "读取目标地址失败"
                : addressesLoading
                  ? "正在读取目标地址…"
                  : `已验证 ${verifiedAddresses.length} 个 · 待验证 ${pendingAddresses.length} 个`}
            </span>
          </div>

          {addressesQuery.isError ? (
            <div className="email-routing-empty">
              <div className="error-inline">
                读取目标地址失败：{errorText(addressesQuery.error)}
              </div>
              <div className="button-row email-routing-notice">
                <button
                  className="button ghost"
                  type="button"
                  onClick={() => void addressesQuery.refetch()}
                  disabled={addressesQuery.isFetching}
                >
                  <RefreshCw size={13} aria-hidden="true" />
                  {addressesQuery.isFetching ? "重试中…" : "重试"}
                </button>
              </div>
            </div>
          ) : addressesLoading ? (
            <p className="field-hint">正在读取账号级目标地址…</p>
          ) : hasAddresses ? (
            <>
              <div
                className="email-routing-address-list"
                role="radiogroup"
                aria-label="选择转发目标邮箱"
              >
                {verifiedAddresses.map((item) => (
                  <AddressRow
                    key={item.id || item.email}
                    address={item}
                    selected={sameEmail(item.email, selectedEmail)}
                    refreshing={refreshingEmail === item.email}
                    onSelect={handleSelectAddress}
                    onRefresh={(email) => void handleRefreshAddress(email)}
                  />
                ))}
                {pendingAddresses.length > 0 &&
                  (verifiedAddresses.length > 0 ? (
                    <details className="email-routing-more" open={pendingOpen}>
                      <summary>
                        账号内待验证地址（{pendingAddresses.length}）
                      </summary>
                      {pendingAddresses.map((item) => (
                        <AddressRow
                          key={item.id || item.email}
                          address={item}
                          selected={sameEmail(item.email, selectedEmail)}
                          refreshing={refreshingEmail === item.email}
                          onSelect={handleSelectAddress}
                          onRefresh={(email) => void handleRefreshAddress(email)}
                        />
                      ))}
                    </details>
                  ) : (
                    pendingAddresses.map((item) => (
                      <AddressRow
                        key={item.id || item.email}
                        address={item}
                        selected={sameEmail(item.email, selectedEmail)}
                        refreshing={refreshingEmail === item.email}
                        onSelect={handleSelectAddress}
                        onRefresh={(email) => void handleRefreshAddress(email)}
                      />
                    ))
                  ))}
              </div>
              <button
                ref={addToggleRef}
                className="button ghost email-routing-add-toggle"
                type="button"
                onClick={handleToggleAdd}
                aria-expanded={addOpen}
                aria-controls="email-routing-add-form"
              >
                <Plus size={13} aria-hidden="true" />
                {addOpen ? "收起添加表单" : "添加新目标邮箱"}
              </button>
              <div
                className="email-routing-add-form"
                id="email-routing-add-form"
                hidden={!addOpen}
              >
                <AddAddressForm
                  account={account}
                  newEmailRef={newEmailRef}
                  newEmail={newEmail}
                  onNewEmailChange={setNewEmail}
                  formError={formError}
                  onClearFormError={() => setFormError("")}
                  adding={adding}
                  addPending={addAddress.isPending}
                  handleAdd={handleAdd}
                  withCancel
                  handleCancelAdd={handleCancelAdd}
                />
              </div>
            </>
          ) : (
            <div className="email-routing-empty" id="email-routing-add-form">
              <AddAddressForm
                account={account}
                newEmailRef={newEmailRef}
                newEmail={newEmail}
                onNewEmailChange={setNewEmail}
                formError={formError}
                onClearFormError={() => setFormError("")}
                adding={adding}
                addPending={addAddress.isPending}
                handleAdd={handleAdd}
                withCancel={false}
                handleCancelAdd={handleCancelAdd}
              />
            </div>
          )}

          {selectedPending && (
            <p className="field-hint">
              当前选择的目标邮箱尚未验证；域名级配置在验证完成前不可用。
            </p>
          )}

          <a
            className="email-routing-console-link"
            href="https://dash.cloudflare.com/?to=/:account/email-service/routing"
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink size={12} aria-hidden="true" />
            在 Cloudflare 控制台管理目标地址
          </a>
        </section>

        <section
          className="email-routing-scope"
          aria-labelledby="email-routing-domain-title"
        >
          <div className="email-routing-scope-head">
            <span className="email-routing-tag">域名级</span>
            <h3 id="email-routing-domain-title">启用转发</h3>
            <span className="email-routing-scope-note">每个域名单独启用</span>
          </div>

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
            <label className="field">
              <span className="field-label">转发到</span>
              <select
                value={selectedEmail}
                onChange={(event) => handleSelectAddress(event.target.value)}
                disabled={targetOptions.length === 0}
              >
                {targetOptions.length === 0 ? (
                  <option value="">先添加目标邮箱</option>
                ) : (
                  targetOptions.map((email) => (
                    <option key={email} value={email}>
                      {email}
                      {verifiedAddresses.some((item) => sameEmail(item.email, email))
                        ? "（已验证）"
                        : "（待验证）"}
                    </option>
                  ))
                )}
              </select>
              <span className="field-hint">
                只显示账号内目标地址；已验证的地址可直接复用。
              </span>
            </label>
          </div>

          <StatusCard
            account={account}
            addressesLoading={addressesLoading}
            addressesQuery={addressesQuery}
            target={target}
            activeZone={activeZone}
            statusLoading={statusLoading}
            statusQuery={statusQuery}
            refresh={refresh}
            handleRefreshAddress={handleRefreshAddress}
            zoneActive={zoneActive}
            zoneStatus={zoneStatus}
            conflict={conflict}
            targetVerified={targetVerified}
            refreshingEmail={refreshingEmail}
            configured={configured}
            catchAllTo={catchAllTo}
            nonCloudflareMx={nonCloudflareMx}
            confirming={confirming}
            canComplete={canComplete}
            completePending={complete.isPending}
            completeButtonRef={completeButtonRef}
            handleCompleteClick={handleCompleteClick}
            handleCancelConfirm={handleCancelConfirm}
            runComplete={runComplete}
            cancelConfirmRef={cancelConfirmRef}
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

      <EmailRoutingNotes />
    </section>
  );
}
