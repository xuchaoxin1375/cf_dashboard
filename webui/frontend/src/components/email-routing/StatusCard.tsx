import type { RefObject } from "react";
import { AlertTriangle, RefreshCw, ShieldCheck } from "lucide-react";
import type { ApiEmailRoutingAddress } from "../../types";
import ConfirmBox from "./ConfirmBox";
import { errorText } from "./helpers";

type QueryLike = {
  isError: boolean;
  isFetching: boolean;
  refetch: () => unknown;
};

type Props = {
  account: string;
  addressesLoading: boolean;
  addressesQuery: QueryLike;
  target: ApiEmailRoutingAddress | null;
  activeZone: string;
  statusLoading: boolean;
  statusQuery: QueryLike & { error: unknown };
  refresh: () => Promise<void>;
  handleRefreshAddress: (email: string) => Promise<void>;
  zoneActive: boolean;
  zoneStatus: string;
  conflict: boolean;
  targetVerified: boolean;
  refreshingEmail: string;
  configured: boolean;
  catchAllTo: string[];
  nonCloudflareMx: string[];
  confirming: "catch-all" | "mx" | null;
  canComplete: boolean;
  completePending: boolean;
  completeButtonRef: RefObject<HTMLButtonElement | null>;
  handleCompleteClick: () => void;
  handleCancelConfirm: () => void;
  runComplete: () => Promise<void>;
  cancelConfirmRef: RefObject<HTMLButtonElement | null>;
};

export default function StatusCard({
  account,
  addressesLoading,
  addressesQuery,
  target,
  activeZone,
  statusLoading,
  statusQuery,
  refresh,
  handleRefreshAddress,
  zoneActive,
  zoneStatus,
  conflict,
  targetVerified,
  refreshingEmail,
  configured,
  catchAllTo,
  nonCloudflareMx,
  confirming,
  canComplete,
  completePending,
  completeButtonRef,
  handleCompleteClick,
  handleCancelConfirm,
  runComplete,
  cancelConfirmRef,
}: Props) {

    if (!account) {
      return (
        <div className="email-routing-status">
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
        <div className="email-routing-status">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-off" />
            <strong>正在读取目标地址…</strong>
          </div>
        </div>
      );
    }

    if (addressesQuery.isError) {
      return (
        <div className="email-routing-status is-blocked">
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

    if (!target) {
      return (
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
      );
    }

    if (!activeZone) {
      return (
        <div className="email-routing-status">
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
        <div className="email-routing-status">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-off" />
            <strong>正在读取域名状态…</strong>
          </div>
        </div>
      );
    }

    if (statusQuery.isError) {
      return (
        <div className="email-routing-status is-blocked">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>无法读取域名状态</strong>
            <span>读取失败：{errorText(statusQuery.error)}</span>
            <button
              className="button ghost"
              type="button"
              onClick={() => void refresh()}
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

    if (!zoneActive) {
      return (
        <div className="email-routing-status is-blocked">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>域名未激活</strong>
            <span>
              当前 {zoneStatus || "未知"}，Email Routing 要求 active
            </span>
            <button
              className="button ghost"
              type="button"
              onClick={() => void refresh()}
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

    if (conflict && !targetVerified) {
      return (
        <div className="email-routing-status is-warn">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>已启用</strong>
            <span>catch-all → {catchAllTo.join(", ")}</span>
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
          <div className="inline-warning">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>
              {target.email} 尚未验证；验证完成前不会改动当前 catch-all。
            </span>
          </div>
          <div className="email-routing-action-row">
            <span className="field-hint">
              当前域名仍转发到 {catchAllTo.join(", ")}。
            </span>
          </div>
        </div>
      );
    }

    if (!targetVerified) {
      return (
        <div className="email-routing-status is-blocked">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>等待验证</strong>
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
      );
    }

    if (configured) {
      return (
        <div className="email-routing-status is-on">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-on" />
            <strong>已启用</strong>
            <span>catch-all → {catchAllTo.join(", ")}</span>
            <button
              className="button ghost"
              type="button"
              onClick={() => void refresh()}
              disabled={statusQuery.isFetching}
            >
              <RefreshCw size={13} aria-hidden="true" />
              刷新状态
            </button>
          </div>
          <div className="email-routing-action-row">
            <button className="button" type="button" disabled>
              已配置
            </button>
            <span className="field-hint">
              如需更换目标地址，先在账号级选择另一个已验证地址。
            </span>
          </div>
        </div>
      );
    }

    if (conflict) {
      return (
        <div className="email-routing-status is-warn">
          <div className="email-routing-status-line">
            <span className="email-routing-dot is-warn" />
            <strong>已启用</strong>
            <span>catch-all → {catchAllTo.join(", ")}</span>
            <button
              className="button ghost"
              type="button"
              onClick={() => void refresh()}
              disabled={statusQuery.isFetching}
            >
              <RefreshCw size={13} aria-hidden="true" />
              刷新状态
            </button>
          </div>
          <div className="inline-warning">
            <AlertTriangle size={13} aria-hidden="true" />
            <span>
              完成配置会将 catch-all 改为 {target.email}；当前规则将停止转发到{" "}
              {catchAllTo.join(", ")}。
            </span>
          </div>
          {confirming ? (
            <ConfirmBox
              conflict={conflict}
              catchAllTo={catchAllTo}
              nonCloudflareMx={nonCloudflareMx}
              activeZone={activeZone}
              target={target}
              cancelConfirmRef={cancelConfirmRef}
              handleCancelConfirm={handleCancelConfirm}
              runComplete={runComplete}
              completePending={completePending}
            />
          ) : (
            <div className="email-routing-action-row">
              <button
                ref={completeButtonRef}
                className="button primary"
                type="button"
                onClick={handleCompleteClick}
                disabled={!canComplete}
              >
                <ShieldCheck size={13} aria-hidden="true" />
                {completePending
                  ? "配置中…"
                  : `改为转发到 ${target.email}`}
              </button>
              <span className="field-hint">需要确认后才会写入。</span>
            </div>
          )}
        </div>
      );
    }

    return (
      <div className="email-routing-status">
        <div className="email-routing-status-line">
          <span className="email-routing-dot is-off" />
          <strong>未启用</strong>
          <span>catch-all 尚未设置</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refresh()}
            disabled={statusQuery.isFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            刷新状态
          </button>
        </div>
        {confirming ? (
          <ConfirmBox
            conflict={conflict}
            catchAllTo={catchAllTo}
            nonCloudflareMx={nonCloudflareMx}
            activeZone={activeZone}
            target={target}
            cancelConfirmRef={cancelConfirmRef}
            handleCancelConfirm={handleCancelConfirm}
            runComplete={runComplete}
            completePending={completePending}
          />
        ) : (
          <div className="email-routing-action-row">
            <button
              ref={completeButtonRef}
              className="button primary"
              type="button"
              onClick={handleCompleteClick}
              disabled={!canComplete}
            >
              <ShieldCheck size={13} aria-hidden="true" />
              {completePending ? "配置中…" : "启用转发并设置 catch-all"}
            </button>
            <span className="field-hint">
              将添加/接管 MX、SPF、DKIM；DNS 生效通常 5–15 分钟。
            </span>
          </div>
        )}
      </div>
    );
  }
