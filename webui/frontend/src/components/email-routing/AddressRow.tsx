import { Check, Clock, RefreshCw } from "lucide-react";
import { useId } from "react";
import type { ApiEmailRoutingAddress } from "../../types";

export type AddressRowProps = {
  address: ApiEmailRoutingAddress;
  selected: boolean;
  refreshing: boolean;
  onSelect: (email: string) => void;
  onRefresh: (email: string) => void;
};

export default function AddressRow({
  address,
  selected,
  refreshing,
  onSelect,
  onRefresh,
}: AddressRowProps) {
  const verified = address.verified;
  const inputId = useId();
  return (
    <div
      className={`email-routing-address ${selected ? "is-selected" : ""} ${
        verified ? "" : "is-pending"
      }`}
    >
      <label className="email-routing-address-main" htmlFor={inputId}>
        <input
          id={inputId}
          className="email-routing-radio"
          type="radio"
          name="email-routing-target"
          checked={selected}
          onChange={() => onSelect(address.email)}
          aria-label={`选择 ${address.email}`}
        />
        <span
          className={`email-routing-address-icon ${
            verified ? "is-verified" : "is-pending"
          }`}
          aria-hidden="true"
        >
          {verified ? <Check size={13} /> : <Clock size={13} />}
        </span>
        <span className="email-routing-address-copy">
          <strong>{address.email}</strong>
          <small>
            {verified ? "已验证 · 本账号域名可直接复用" : "待验证 · 请检查收件箱和垃圾箱"}
          </small>
        </span>
        <span
          className={`email-routing-badge ${
            verified ? "is-success" : "is-warning"
          }`}
        >
          {verified ? "已验证" : "待验证"}
        </span>
      </label>
      {!verified && (
        <span className="email-routing-address-actions">
          <button
            className="button ghost"
            type="button"
            onClick={() => onRefresh(address.email)}
            disabled={refreshing}
          >
            <RefreshCw size={13} aria-hidden="true" />
            {refreshing ? "刷新中…" : "刷新验证"}
          </button>
        </span>
      )}
    </div>
  );
}
