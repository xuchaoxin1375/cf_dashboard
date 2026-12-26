import { AlertTriangle, RefreshCw, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  useCompleteEmailRouting,
  useDisableEmailRouting,
  useUpdateEmailRoutingSettings,
} from "../../api/hooks";
import type {
  ApiEmailRoutingAddresses,
  ApiEmailRoutingStatus,
} from "../../types";
import ConfirmBox from "./ConfirmBox";
import { errorText, sameEmail } from "./helpers";
import type {
  EmailRoutingQuery,
  EmailRoutingTarget,
  TargetEnsureResult,
} from "./types";

type Props = {
  account: string;
  activeZone: string;
  addressesQuery: EmailRoutingQuery<ApiEmailRoutingAddresses>;
  statusQuery: EmailRoutingQuery<ApiEmailRoutingStatus>;
  statusLoading: boolean;
  target: EmailRoutingTarget | null;
  targetVerified: boolean;
  refreshingEmail: string;
  refreshAll: () => Promise<void>;
  handleRefreshAddress: (email: string) => Promise<void>;
  ensureTargetVerified: (email: string) => Promise<TargetEnsureResult>;
  onMessage: (message: string) => void;
  onError: (message: string) => void;
  onNotify?: (message: string) => void;
};

export default function DomainSettingsSection({
  account,
  activeZone,
  addressesQuery,
  statusQuery,
  statusLoading,
  target,
  targetVerified,
  refreshingEmail,
  refreshAll,
  handleRefreshAddress,
  ensureTargetVerified,
  onMessage,
  onError,
  onNotify,
}: Props) {
  const complete = useCompleteEmailRouting();
  const disable = useDisableEmailRouting();
  const updateSettings = useUpdateEmailRoutingSettings();
  const [confirming, setConfirming] = useState<"catch-all" | "mx" | null>(
    null,
  );
  const [confirmingDisable, setConfirmingDisable] = useState(false);
  const [subaddress, setSubaddress] = useState(false);
  const [subaddressSaving, setSubaddressSaving] = useState(false);
  const [subaddressError, setSubaddressError] = useState("");
  const [subaddressRetry, setSubaddressRetry] = useState<boolean | null>(null);
  const completeButtonRef = useRef<HTMLButtonElement>(null);
  const cancelConfirmRef = useRef<HTMLButtonElement>(null);
  const disableButtonRef = useRef<HTMLButtonElement>(null);
  const cancelDisableRef = useRef<HTMLButtonElement>(null);

  const addressesLoading = addressesQuery.isLoading;
  const status = statusQuery.data;
  const zoneStatus = status?.zone_status ?? "";
  const zoneActive = zoneStatus === "active";
  const routingEnabled = Boolean(status?.routing_enabled);
  const settingsError = status?.settings_error ?? "";
  const catchAllEnabled = Boolean(status?.catch_all.enabled);
  const catchAllTo = status?.catch_all.forward_to ?? [];
  const nonCloudflareMx = status?.non_cloudflare_mx ?? [];
  const targetEmail = target?.email ?? "";
  const configured = Boolean(
    target &&
      targetVerified &&
      catchAllEnabled &&
      catchAllTo.some((email) => sameEmail(email, target.email)),
  );
  const conflict = Boolean(
    catchAllEnabled && catchAllTo.length > 0 && !configured,
  );
  const targetPendingNonAccount = Boolean(
    target && !targetVerified && !target.isAccountEmail,
  );
  const canAttemptComplete = Boolean(
    account &&
      activeZone &&
      zoneActive &&
      !settingsError &&
      target &&
      (targetVerified || target.isAccountEmail) &&
      !complete.isPending,
  );

  useEffect(() => {
    if (confirming) cancelConfirmRef.current?.focus();
  }, [confirming]);

  useEffect(() => {
    if (confirmingDisable) cancelDisableRef.current?.focus();
  }, [confirmingDisable]);

  useEffect(() => {
    if (subaddressSaving) return;
    setSubaddress(Boolean(status?.support_subaddress));
  }, [status?.support_subaddress, subaddressSaving]);

  useEffect(() => {
    setConfirming(null);
    setConfirmingDisable(false);
    setSubaddressError("");
    setSubaddressRetry(null);
  }, [account, activeZone]);

  const subaddressBlock = (
    <>
      <div className="switch-row email-routing-subaddress-row">
        <span className="switch-copy">
          <strong id="email-routing-subaddress-label">
            支持子地址（user+tag@域名）
          </strong>
          <small>开启后 Cloudflare 会接收带 + 后缀的收件地址</small>
        </span>
        <label className="switch">
          <input
            type="checkbox"
            checked={subaddress}
            onChange={(event) => void saveSubaddress(event.target.checked)}
            disabled={
              subaddressSaving ||
              updateSettings.isPending ||
              Boolean(status?.settings_error)
            }
            aria-labelledby="email-routing-subaddress-label"
            data-email-subaddress-input
          />
          <span aria-hidden="true" />
        </label>
      </div>
      {subaddressError && (
        <div className="error-inline email-routing-notice" role="alert">
          <span>{subaddressError}</span>
          {subaddressRetry !== null && (
            <button
              type="button"
              className="link-button"
              onClick={() => void saveSubaddress(subaddressRetry)}
              disabled={subaddressSaving}
            >
              重试
            </button>
          )}
        </div>
      )}
    </>
  );

  async function saveSubaddress(next: boolean) {
    if (!account || !activeZone || subaddressSaving) return;
    const previous = subaddress;
    setSubaddress(next);
    setSubaddressSaving(true);
    setSubaddressError("");
    setSubaddressRetry(null);
    try {
      const result = await updateSettings.mutateAsync({
        account,
        zone: activeZone,
        support_subaddress: next,
      });
      await statusQuery.refetch();
      setSubaddress(Boolean(result.support_subaddress));
      setSubaddressRetry(null);
    } catch (err) {
      setSubaddress(previous);
      setSubaddressRetry(next);
      setSubaddressError(`保存子地址设置失败：${errorText(err)}`);
    } finally {
      setSubaddressSaving(false);
    }
  }

  async function runComplete() {
    if (!target || !activeZone || !account || !zoneActive) {
      setConfirming(null);
      onError("无法完成配置：目标邮箱未验证或域名未激活。");
      return;
    }
    setConfirming(null);
    let addedAccountEmail = false;
    try {
      let effectiveEmail = target.email;
      if (!targetVerified) {
        const ensured = await ensureTargetVerified(target.email);
        if (!ensured.verified) {
          onError(
            ensured.message ||
              "目标邮箱尚未验证；未修改 DNS、MX、路由或规则。",
          );
          return;
        }
        effectiveEmail = ensured.email;
        addedAccountEmail = ensured.created;
      }
      const result = await complete.mutateAsync({
        account,
        zone: activeZone,
        email: effectiveEmail,
      });
      await Promise.allSettled([
        statusQuery.refetch(),
        addressesQuery.refetch(),
      ]);
      const text = result.message || "邮箱转发已配置";
      onMessage(text);
      onNotify?.(text);
    } catch (err) {
      const detail = errorText(err);
      onError(
        addedAccountEmail
          ? `账号注册邮箱已添加，但启用失败：${detail}`
          : `启用失败：${detail}`,
      );
    }
  }

  function handleCompleteClick() {
    if (!canAttemptComplete) return;
    if (conflict || nonCloudflareMx.length > 0) {
      setConfirming(conflict ? "catch-all" : "mx");
      return;
    }
    void runComplete();
  }

  function handleCancelConfirm() {
    setConfirming(null);
    window.requestAnimationFrame(() => completeButtonRef.current?.focus());
  }

  async function runDisable() {
    if (!account || !activeZone || disable.isPending) return;
    try {
      const result = await disable.mutateAsync({
        account,
        zone: activeZone,
      });
      await Promise.allSettled([
        statusQuery.refetch(),
        addressesQuery.refetch(),
      ]);
      const text = result.message || "已停用 Email Routing";
      onMessage(text);
      onNotify?.(text);
    } catch (err) {
      onError(`停用失败：${errorText(err)}`);
    } finally {
      setConfirmingDisable(false);
      window.requestAnimationFrame(() => disableButtonRef.current?.focus());
    }
  }

  if (!account) {
    return (
      <div className="email-routing-status" data-email-domain-settings>
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>先选择账号</strong>
          <span>目标地址按账号隔离</span>
        </div>
      </div>
    );
  }

  if (addressesLoading) {
    return (
      <div className="email-routing-status" data-email-domain-settings>
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>正在读取目标地址…</strong>
        </div>
      </div>
    );
  }

  if (addressesQuery.isError) {
    return (
      <div
        className="email-routing-status is-blocked"
        data-email-domain-settings
      >
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-warn" />
          <strong>无法读取目标地址</strong>
          <span>请先重试，或检查 API Token 的 Email Routing 权限。</span>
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
    );
  }

  if (!activeZone) {
    return (
      <div className="email-routing-status" data-email-domain-settings>
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>先选择域名</strong>
          <span>选择域名后读取路由状态</span>
        </div>
      </div>
    );
  }

  if (statusLoading) {
    return (
      <div className="email-routing-status" data-email-domain-settings>
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>正在读取域名状态…</strong>
        </div>
      </div>
    );
  }

  if (statusQuery.isError) {
    return (
      <div
        className="email-routing-status is-blocked"
        data-email-domain-settings
      >
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-warn" />
          <strong>无法读取域名状态</strong>
          <span>读取失败：{errorText(statusQuery.error)}</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshAll()}
            disabled={statusQuery.isFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            刷新状态
          </button>
        </div>
        <div className="email-routing-blocked">
          <AlertTriangle size={13} aria-hidden="true" />
          <span>请刷新状态，或检查 API Token 的 Email Routing 权限。</span>
        </div>
      </div>
    );
  }

  if (settingsError) {
    return (
      <div
        className="email-routing-status is-blocked"
        data-email-domain-settings
      >
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-warn" />
          <strong>无法读取域名邮箱设置</strong>
          <span>读取失败：{settingsError}</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshAll()}
            disabled={statusQuery.isFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            刷新状态
          </button>
        </div>
        <div className="email-routing-blocked">
          <AlertTriangle size={13} aria-hidden="true" />
          <span>设置状态未知，已阻断启用与停用；请刷新或检查 API Token 权限。</span>
        </div>
      </div>
    );
  }

  if (status && !zoneActive) {
    return (
      <div
        className="email-routing-status is-blocked"
        data-email-domain-settings
      >
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-warn" />
          <strong>域名未激活</strong>
          <span>
            当前 {zoneStatus || "未知"}，Email Routing 要求 active
          </span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshAll()}
            disabled={statusQuery.isFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            刷新状态
          </button>
        </div>
        <div className="inline-warning">
          <AlertTriangle size={13} aria-hidden="true" />
          <span>请先完成 nameserver 激活，再回来刷新状态。</span>
        </div>
        <div className="email-routing-action-row">
          <button className="button primary" type="button" disabled>
            等待域名激活
          </button>
          <span className="field-hint">激活后刷新状态再配置。</span>
        </div>
      </div>
    );
  }

  const settingsMeta = (
    <span>
      zone {zoneStatus || "—"} · 设置 {status?.settings_status || "—"}
    </span>
  );

  if (routingEnabled) {
    return (
      <div className="email-routing-domain-settings" data-email-domain-settings>
        <div className="email-routing-status is-on">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-on" />
            <strong>已启用</strong>
            {settingsMeta}
            <button
              className="button ghost"
              type="button"
              onClick={() => void refreshAll()}
              disabled={statusQuery.isFetching}
            >
              <RefreshCw size={13} aria-hidden="true" />
              刷新状态
            </button>
          </div>
        </div>

        {subaddressBlock}

        <div className="email-routing-disable">
          {confirmingDisable ? (
            <div
              className="email-routing-confirm"
              role="group"
              aria-labelledby="email-routing-disable-title"
            >
              <strong id="email-routing-disable-title">
                确认停用 Email Routing？
              </strong>
              <p>
                停用后将停止接收 {activeZone} 的邮件，并移除 Cloudflare
                管理的 MX、SPF、DKIM 路由 DNS 记录；现有转发规则与 catch-all
                不会删除。
              </p>
              <div className="button-row">
                <button
                  ref={cancelDisableRef}
                  className="button"
                  type="button"
                  onClick={() => {
                    setConfirmingDisable(false);
                    window.requestAnimationFrame(() =>
                      disableButtonRef.current?.focus(),
                    );
                  }}
                  disabled={disable.isPending}
                >
                  取消
                </button>
                <button
                  className="button danger-solid"
                  type="button"
                  onClick={() => void runDisable()}
                  disabled={disable.isPending}
                  data-email-disable-confirm
                >
                  {disable.isPending ? "停用中…" : "确认停用"}
                </button>
              </div>
            </div>
          ) : (
            <div className="email-routing-action-row">
              <button
                ref={disableButtonRef}
                className="button danger"
                type="button"
                onClick={() => setConfirmingDisable(true)}
                data-email-disable
              >
                停用 Email Routing
              </button>
              <span className="field-hint">
                停用会移除 Cloudflare 管理的路由 DNS 记录并停止收信。
              </span>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (!target) {
    return (
      <div className="email-routing-domain-settings" data-email-domain-settings>
        <div className="email-routing-status is-blocked">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>等待目标邮箱</strong>
            <span>先在上方添加并验证目标邮箱</span>
          </div>
          <div className="email-routing-blocked">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>验证完成前不能启用域名转发；不要先切换 MX。</span>
          </div>
        </div>
        {subaddressBlock}
      </div>
    );
  }

  if (targetPendingNonAccount) {
    return (
      <div className="email-routing-domain-settings" data-email-domain-settings>
        <div className="email-routing-status is-blocked">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>未启用</strong>
            {settingsMeta}
            <span>{target.email} 尚未验证</span>
            <button
              className="button ghost"
              type="button"
              onClick={() => void handleRefreshAddress(target.email)}
              disabled={refreshingEmail === target.email}
            >
              <RefreshCw size={13} aria-hidden="true" />
              {refreshingEmail === target.email ? "刷新中…" : "刷新验证状态"}
            </button>
          </div>
          <div className="email-routing-blocked">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>验证完成前不能完成 catch-all 配置；请不要先切换 MX。</span>
          </div>
        </div>
        {subaddressBlock}
      </div>
    );
  }

  return (
    <div className="email-routing-domain-settings" data-email-domain-settings>
      <div className="email-routing-status">
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>未启用</strong>
          {settingsMeta}
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshAll()}
            disabled={statusQuery.isFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            刷新状态
          </button>
        </div>
        {target && !targetVerified && target.isAccountEmail && (
          <div className="inline-warning email-routing-account-email-warning">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>
              {target.email} 是账号注册邮箱但尚未确认已验证；点击启用会先添加并回读验证状态，仍待验证则停止，不修改
              DNS/MX/路由。
            </span>
          </div>
        )}
        {conflict && catchAllTo.length > 0 && (
          <div className="inline-warning">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>
              当前 catch-all 指向 {catchAllTo.join(", ")}；启用并转发到{" "}
              {target.email} 会覆盖现有 catch-all。
            </span>
          </div>
        )}
        {confirming ? (
          <ConfirmBox
            conflict={conflict}
            catchAllTo={catchAllTo}
            nonCloudflareMx={nonCloudflareMx}
            activeZone={activeZone}
            target={target}
            cancelConfirmRef={cancelConfirmRef}
            handleCancelConfirm={handleCancelConfirm}
            runComplete={async () => {
              await runComplete();
            }}
            completePending={complete.isPending}
          />
        ) : (
          <div className="email-routing-action-row">
            <button
              ref={completeButtonRef}
              className="button primary"
              type="button"
              onClick={handleCompleteClick}
              disabled={!canAttemptComplete}
              data-email-enable
            >
              <ShieldCheck size={13} aria-hidden="true" />
              {complete.isPending
                ? "配置中…"
                : `启用并转发到 ${targetEmail}`}
            </button>
            <span className="field-hint">
              将补齐 MX、SPF、DKIM 并设置 catch-all；DNS 生效通常 5–15 分钟。
            </span>
          </div>
        )}
      </div>
      {subaddressBlock}
    </div>
  );
}
