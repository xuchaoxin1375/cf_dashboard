import type { RefObject } from "react";
import type { ApiEmailRoutingAddress } from "../../types";

type Props = {
  conflict: boolean;
  catchAllTo: string[];
  nonCloudflareMx: string[];
  activeZone: string;
  target: ApiEmailRoutingAddress | null;
  cancelConfirmRef: RefObject<HTMLButtonElement | null>;
  handleCancelConfirm: () => void;
  runComplete: () => Promise<void>;
  completePending: boolean;
};

export default function ConfirmBox({
  conflict,
  catchAllTo,
  nonCloudflareMx,
  activeZone,
  target,
  cancelConfirmRef,
  handleCancelConfirm,
  runComplete,
  completePending,
}: Props) {

    const hasCatchAll = conflict && catchAllTo.length > 0;
    const hasMx = nonCloudflareMx.length > 0;
    const title = hasCatchAll ? "确认覆盖现有 catch-all？" : "确认替换现有 MX？";
    const lines: string[] = [];
    if (hasCatchAll && target) {
      lines.push(
        `${activeZone} 当前 catch-all 指向 ${catchAllTo.join(", ")}，确认后将改为 ${target.email}。`,
      );
    }
    if (hasMx) {
      lines.push(
        `检测到非 Cloudflare MX：${nonCloudflareMx.join(", ")}；启用后会替换现有 MX，原邮箱可能中断。`,
      );
    }
    if (!lines.length && target) {
      lines.push(`确认后将把 ${activeZone} 的 catch-all 设置为 ${target.email}。`);
    }
    return (
      <div
        className="email-routing-confirm"
        role="group"
        aria-labelledby="email-routing-confirm-title"
      >
        <strong id="email-routing-confirm-title">{title}</strong>
        <p>{lines.join(" ")}</p>
        <div className="button-row">
          <button
            ref={cancelConfirmRef}
            className="button"
            type="button"
            onClick={handleCancelConfirm}
          >
            取消
          </button>
          <button
            className="button danger-solid"
            type="button"
            onClick={() => void runComplete()}
            disabled={completePending}
          >
            {completePending ? "配置中…" : "确认替换并启用"}
          </button>
        </div>
      </div>
    );
  }
