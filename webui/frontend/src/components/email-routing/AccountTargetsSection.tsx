import { ExternalLink, Loader2, Mail, Plus, RefreshCw } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useAddEmailRoutingAddress } from "../../api/hooks";
import type {
  Account,
  ApiEmailRoutingAddress,
  ApiEmailRoutingAddressResult,
  ApiEmailRoutingAddresses,
} from "../../types";
import AddAddressForm from "./AddAddressForm";
import AddressRow from "./AddressRow";
import { errorText, sameEmail } from "./helpers";
import type { EmailRoutingQuery } from "./types";

type Props = {
  account: string;
  accounts?: Account[];
  accountLocked?: boolean;
  onAccountChange?: (name: string) => void;
  addressesQuery: EmailRoutingQuery<ApiEmailRoutingAddresses>;
  selectedEmail: string;
  onSelect: (email: string) => void;
  refreshingEmail: string;
  onRefreshAddress: (email: string) => Promise<void>;
  onAddressAdded: (result: ApiEmailRoutingAddressResult) => void;
  onNotifyError: (message: string) => void;
};

export default function AccountTargetsSection({
  account,
  accounts,
  accountLocked = false,
  onAccountChange,
  addressesQuery,
  selectedEmail,
  onSelect,
  refreshingEmail,
  onRefreshAddress,
  onAddressAdded,
  onNotifyError,
}: Props) {
  const [addOpen, setAddOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [formError, setFormError] = useState("");
  const [addingAccountEmail, setAddingAccountEmail] = useState(false);
  const newEmailRef = useRef<HTMLInputElement>(null);
  const addToggleRef = useRef<HTMLButtonElement>(null);
  const accountEmailInputId = useId();
  const addAddress = useAddEmailRoutingAddress();

  const addresses = addressesQuery.data?.items ?? [];
  const accountEmail = addressesQuery.data?.account_email ?? "";
  const verifiedAddresses = useMemo(
    () => addresses.filter((item) => item.verified),
    [addresses],
  );
  const pendingAddresses = useMemo(
    () => addresses.filter((item) => !item.verified),
    [addresses],
  );
  const hasAddresses =
    verifiedAddresses.length > 0 || pendingAddresses.length > 0;
  const accountEmailItem = useMemo(
    () =>
      accountEmail
        ? addresses.find((item) => sameEmail(item.email, accountEmail)) ?? null
        : null,
    [addresses, accountEmail],
  );
  const showAccountEmailCandidate = Boolean(
    accountEmail && !accountEmailItem,
  );
  const hasAnyTarget = hasAddresses || showAccountEmailCandidate;
  const pendingOpen = pendingAddresses.some((item) =>
    sameEmail(item.email, selectedEmail),
  );

  useEffect(() => {
    if (addOpen) newEmailRef.current?.focus();
  }, [addOpen]);

  const selectedPending = Boolean(
    selectedEmail &&
      (addresses.some(
        (item) => sameEmail(item.email, selectedEmail) && !item.verified,
      ) ||
        (showAccountEmailCandidate &&
          sameEmail(selectedEmail, accountEmail))),
  );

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
    setAdding(true);
    try {
      const result = await addAddress.mutateAsync({ account, email });
      try {
        const refreshed = await addressesQuery.refetch();
        if (refreshed && typeof refreshed === "object" && "error" in refreshed) {
          const refreshError = (refreshed as { error?: unknown }).error;
          if (refreshError) throw refreshError;
        }
      } catch (err) {
        onNotifyError(`目标地址已提交，但刷新列表失败：${errorText(err)}`);
      }
      setAddOpen(false);
      setNewEmail("");
      onAddressAdded(result);
      window.requestAnimationFrame(() => addToggleRef.current?.focus());
    } catch (err) {
      setFormError(errorText(err));
    } finally {
      setAdding(false);
    }
  }

  async function handleAddAccountEmail() {
    if (!accountEmail || addingAccountEmail) return;
    setAddingAccountEmail(true);
    try {
      const result = await addAddress.mutateAsync({
        account,
        email: accountEmail,
      });
      try {
        const refreshed = await addressesQuery.refetch();
        if (refreshed && typeof refreshed === "object" && "error" in refreshed) {
          const refreshError = (refreshed as { error?: unknown }).error;
          if (refreshError) throw refreshError;
        }
      } catch (err) {
        onNotifyError(`账号注册邮箱已提交，但刷新列表失败：${errorText(err)}`);
      }
      onAddressAdded(result);
    } catch (err) {
      onNotifyError(errorText(err));
    } finally {
      setAddingAccountEmail(false);
    }
  }

  const form = (withCancel: boolean) => (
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
      withCancel={withCancel}
      handleCancelAdd={handleCancelAdd}
    />
  );

  return (
    <section
      className="email-routing-scope"
      aria-labelledby="email-routing-account-title"
    >
      <div className="email-routing-scope-head">
        <span className="email-routing-tag">账号级</span>
        <h3 id="email-routing-account-title">目标邮箱</h3>
        <span className="email-routing-scope-note">
          账号级共享 · 验证一次，账号内所有域名复用
        </span>
      </div>

      <div className="email-routing-account-row">
        {accounts && accounts.length > 0 ? (
          <label className="field">
            <span className="field-label">账号</span>
            <select
              value={account}
              onChange={(event) => onAccountChange?.(event.target.value)}
              disabled={adding || accountLocked}
            >
              <option value="">选择账号</option>
              {accounts.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="email-routing-account-fixed">
            <span className="field-label">账号</span>
            <code>{account || "—"}</code>
          </span>
        )}
        <span className="email-routing-counts">
          {!account
            ? "先选择账号"
            : addressesQuery.isError
              ? "读取目标地址失败"
              : addressesQuery.isLoading
                ? "正在读取目标地址…"
                : `已验证 ${verifiedAddresses.length} 个 · 待验证 ${pendingAddresses.length} 个`}
        </span>
      </div>

      {!account ? (
        <p className="field-hint">选择账号后读取账号级目标邮箱。</p>
      ) : addressesQuery.isError ? (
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
      ) : addressesQuery.isLoading ? (
        <p className="field-hint">正在读取账号级目标地址…</p>
      ) : hasAnyTarget ? (
        <>
          <div
            className="email-routing-address-list"
            role="radiogroup"
            aria-label="选择转发目标邮箱"
          >
            {showAccountEmailCandidate && (
              <div
                className={`email-routing-address email-routing-account-email ${
                  sameEmail(selectedEmail, accountEmail) ? "is-selected" : ""
                }`}
                data-account-email-candidate
              >
                <label
                  className="email-routing-address-main"
                  htmlFor={accountEmailInputId}
                >
                  <input
                    id={accountEmailInputId}
                    className="email-routing-radio"
                    type="radio"
                    name="email-routing-target"
                    checked={sameEmail(selectedEmail, accountEmail)}
                    onChange={() => onSelect(accountEmail)}
                    aria-label={`选择 ${accountEmail}`}
                  />
                  <span
                    className="email-routing-address-icon is-pending"
                    aria-hidden="true"
                  >
                    <Mail size={13} />
                  </span>
                  <span className="email-routing-address-copy">
                    <strong>{accountEmail}</strong>
                    <small>
                      账号注册邮箱 · 未添加到目标列表；显式写入前会尝试自动添加并回读验证状态
                    </small>
                  </span>
                  <span className="email-routing-badge is-warning">未添加</span>
                </label>
                <span className="email-routing-address-actions">
                  <button
                    className="button ghost"
                    type="button"
                    onClick={() => void handleAddAccountEmail()}
                    disabled={addingAccountEmail || adding}
                    data-add-account-email
                  >
                    {addingAccountEmail ? (
                      <Loader2 size={13} className="spin" aria-hidden="true" />
                    ) : (
                      <Plus size={13} aria-hidden="true" />
                    )}
                    {addingAccountEmail ? "添加中…" : "添加账号邮箱"}
                  </button>
                </span>
              </div>
            )}
            {verifiedAddresses.map((item) => (
              <AddressRow
                key={item.id || item.email}
                address={item}
                selected={sameEmail(item.email, selectedEmail)}
                refreshing={refreshingEmail === item.email}
                onSelect={onSelect}
                onRefresh={(email) => void onRefreshAddress(email)}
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
                      onSelect={onSelect}
                      onRefresh={(email) => void onRefreshAddress(email)}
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
                    onSelect={onSelect}
                    onRefresh={(email) => void onRefreshAddress(email)}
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
            {form(true)}
          </div>
        </>
      ) : (
        <div className="email-routing-empty" id="email-routing-add-form">
          {form(false)}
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
  );
}
