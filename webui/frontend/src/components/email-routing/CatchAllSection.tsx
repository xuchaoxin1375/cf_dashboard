import { AlertTriangle, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSetEmailRoutingCatchAll } from "../../api/hooks";
import type { ApiEmailRoutingStatus } from "../../types";
import { errorText, sameEmail } from "./helpers";
import type { EmailRoutingTarget, TargetEnsureResult } from "./types";

type Props = {
  account: string;
  activeZone: string;
  status: ApiEmailRoutingStatus | undefined;
  statusLoading: boolean;
  statusError: unknown;
  statusFetching: boolean;
  refreshStatus: () => Promise<void>;
  target: EmailRoutingTarget | null;
  targetVerified: boolean;
  ensureTargetVerified: (email: string) => Promise<TargetEnsureResult>;
  onMessage: (message: string) => void;
  onError: (message: string) => void;
  onNotify?: (message: string) => void;
};

export default function CatchAllSection({
  account,
  activeZone,
  status,
  statusLoading,
  statusError,
  statusFetching,
  refreshStatus,
  target,
  targetVerified,
  ensureTargetVerified,
  onMessage,
  onError,
  onNotify,
}: Props) {
  const setCatchAll = useSetEmailRoutingCatchAll();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const cancelConfirmRef = useRef<HTMLButtonElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  const catchAll = status?.catch_all;
  const catchAllEnabled = Boolean(catchAll?.enabled);
  const actionType = catchAll?.action_type ?? "";
  const forwardTo = catchAll?.forward_to ?? [];
  const isForward = !actionType || actionType === "forward";
  const matchesTarget = Boolean(
    target &&
      catchAllEnabled &&
      isForward &&
      forwardTo.some((email) => sameEmail(email, target.email)),
  );
  const canSetTarget = Boolean(
    target && activeZone && (targetVerified || target.isAccountEmail),
  );
  const replacing = Boolean(catchAllEnabled && !matchesTarget);

  useEffect(() => {
    setConfirming(false);
    setBusy(false);
  }, [account, activeZone]);

  useEffect(() => {
    if (confirming) cancelConfirmRef.current?.focus();
  }, [confirming]);

  async function runEnable() {
    if (!account || !activeZone || !target || busy) return;
    setConfirming(false);
    setBusy(true);
    let addedAccountEmail = false;
    try {
      let effectiveEmail = target.email;
      if (!target.verified) {
        const ensured = await ensureTargetVerified(target.email);
        if (!ensured.verified) {
          onError(
            ensured.message ||
              "目标邮箱尚未验证；未启用 catch-all，也未修改现有规则。",
          );
          return;
        }
        effectiveEmail = ensured.email;
        addedAccountEmail = ensured.created;
      }
      const result = await setCatchAll.mutateAsync({
        account,
        zone: activeZone,
        enabled: true,
        email: effectiveEmail,
      });
      const text =
        result.message || `catch-all 已启用并转发到 ${effectiveEmail}`;
      onMessage(text);
      onNotify?.(text);
    } catch (err) {
      const detail = errorText(err);
      onError(
        addedAccountEmail
          ? `账号注册邮箱已添加，但设置 catch-all 失败：${detail}`
          : `设置 catch-all 失败：${detail}`,
      );
    } finally {
      setBusy(false);
    }
  }

  function handleEnableClick() {
    if (!canSetTarget || busy) return;
    if (replacing) {
      setConfirming(true);
      return;
    }
    void runEnable();
  }

  function handleCancelConfirm() {
    setConfirming(false);
    window.requestAnimationFrame(() => triggerRef.current?.focus());
  }

  async function runDisable() {
    if (!account || !activeZone || busy) return;
    setBusy(true);
    try {
      const result = await setCatchAll.mutateAsync({
        account,
        zone: activeZone,
        enabled: false,
      });
      const text = result.message || "catch-all 已停用（保留现有动作）";
      onMessage(text);
      onNotify?.(text);
    } catch (err) {
      onError(`停用 catch-all 失败：${errorText(err)}`);
    } finally {
      setBusy(false);
    }
  }

  const sectionHead = (
    <div className="email-routing-subhead">
      <h4 id="email-routing-catchall-title">catch-all 转发</h4>
      <span
        className={`email-routing-badge ${
          catchAllEnabled ? "is-success" : "is-warning"
        }`}
      >
        {catchAllEnabled ? "catch-all 开启" : "catch-all 关闭"}
      </span>
    </div>
  );

  if (!account || !activeZone) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-catchall-title"
        data-email-catchall
      >
        {sectionHead}
        <p className="field-hint">选择账号与域名后管理 catch-all 转发。</p>
      </section>
    );
  }

  if (statusLoading) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-catchall-title"
        data-email-catchall
      >
        {sectionHead}
        <p className="field-hint">正在读取 catch-all 状态…</p>
      </section>
    );
  }

  if (statusError) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-catchall-title"
        data-email-catchall
      >
        {sectionHead}
        <div className="error-inline email-routing-notice" role="alert">
          <span>读取 catch-all 状态失败：{errorText(statusError)}</span>
          <button
            className="link-button"
            type="button"
            onClick={() => void refreshStatus()}
            disabled={statusFetching}
          >
            重试
          </button>
        </div>
      </section>
    );
  }

  if (status?.catch_all_error) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-catchall-title"
        data-email-catchall
      >
        {sectionHead}
        <div className="error-inline email-routing-notice" role="alert">
          <span>读取 catch-all 失败：{status.catch_all_error}</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshStatus()}
            disabled={statusFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            {statusFetching ? "刷新中…" : "刷新状态"}
          </button>
        </div>
      </section>
    );
  }

  const targetLabel = target
    ? `${target.email}（${
        target.verified
          ? "已验证"
          : target.isAccountEmail
            ? "账号注册邮箱，待验证"
            : "待验证"
      }）`
    : "未选择目标邮箱";

  return (
    <section
      className="email-routing-forward-block"
      aria-labelledby="email-routing-catchall-title"
      data-email-catchall
    >
      {sectionHead}
      <p className="field-hint email-routing-catchall-target-line">
        当前转发目标：<strong>{targetLabel}</strong>
      </p>

      {catchAllEnabled ? (
        <>
          {isForward ? (
            <div className="email-routing-catchall-state">
              <strong className="email-routing-catchall-target">
                catch-all → {forwardTo.join(", ") || "（无目标）"}
              </strong>
              <span>动作：forward {actionType || ""}</span>
            </div>
          ) : (
            <div className="email-routing-catchall-state is-warning">
              <strong>catch-all 动作：{actionType}</strong>
              <span>当前不是 forward 动作；改为转发会覆盖现有动作，需确认。</span>
            </div>
          )}
          {target && !targetVerified && (
            <div className="inline-warning">
              <AlertTriangle size={13} aria-hidden="true" />
              <span>
                {target.email} 尚未验证；验证完成前不会改动当前 catch-all。
              </span>
            </div>
          )}
          {target && !matchesTarget && confirming ? (
            <div
              className="email-routing-confirm"
              role="group"
              aria-labelledby="email-routing-catchall-confirm-title"
            >
              <strong id="email-routing-catchall-confirm-title">
                确认覆盖现有 catch-all？
              </strong>
              <p>
                {isForward
                  ? `当前 catch-all 指向 ${forwardTo.join(", ") || "（无目标）"}，确认后将改为 ${target.email}。`
                  : `当前 catch-all 动作是 ${actionType}，确认后将改为转发到 ${target.email}。`}
              </p>
              <div className="button-row">
                <button
                  ref={cancelConfirmRef}
                  className="button"
                  type="button"
                  onClick={handleCancelConfirm}
                  disabled={busy || setCatchAll.isPending}
                >
                  取消
                </button>
                <button
                  className="button danger-solid"
                  type="button"
                  onClick={() => void runEnable()}
                  disabled={busy || setCatchAll.isPending}
                  data-email-catchall-confirm
                >
                  {busy || setCatchAll.isPending
                    ? "保存中…"
                    : "确认覆盖并启用"}
                </button>
              </div>
            </div>
          ) : (
            <div className="email-routing-action-row">
              {matchesTarget ? (
                <span className="field-hint">
                  当前 catch-all 已转发到 {target?.email}。
                </span>
              ) : (
                <button
                  ref={triggerRef}
                  className="button primary"
                  type="button"
                  onClick={handleEnableClick}
                  disabled={!canSetTarget || busy || setCatchAll.isPending}
                  data-email-catchall-enable
                >
                  {busy || setCatchAll.isPending
                    ? "保存中…"
                    : `将 catch-all 改为 ${target?.email ?? "当前目标"}`}
                </button>
              )}
              <button
                className="button ghost"
                type="button"
                onClick={() => void runDisable()}
                disabled={busy || setCatchAll.isPending}
                data-email-catchall-disable
              >
                停用 catch-all
              </button>
              {target && !canSetTarget && (
                <span className="field-hint">
                  当前目标未验证；请先完成验证后刷新状态。
                </span>
              )}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="email-routing-catchall-state">
            <span>catch-all 当前未启用；未匹配命名规则的邮件会被拒绝。</span>
          </div>
          {target && !canSetTarget && (
            <div className="inline-warning">
              <AlertTriangle size={13} aria-hidden="true" />
              <span>
                目标邮箱 {target.email} 尚未验证；验证完成前不能启用 catch-all。
              </span>
            </div>
          )}
          <div className="email-routing-action-row">
            <button
              className="button primary"
              type="button"
              onClick={handleEnableClick}
              disabled={!canSetTarget || busy || setCatchAll.isPending}
              data-email-catchall-enable
            >
              {busy || setCatchAll.isPending
                ? "保存中…"
                : target
                  ? `启用 catch-all 转发到 ${target.email}`
                  : "启用 catch-all 转发"}
            </button>
            <span className="field-hint">
              启用前会确认目标邮箱已验证；账号注册邮箱可按需自动添加并回读验证状态。
            </span>
          </div>
        </>
      )}
    </section>
  );
}
