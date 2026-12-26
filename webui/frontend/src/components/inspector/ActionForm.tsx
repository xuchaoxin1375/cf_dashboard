import { AlertTriangle, Asterisk, Loader2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  ActionDraft,
  ActionFormDomainScope,
  DnsRecord,
  RecordActionMode,
  RecordActionScope,
} from "../../types";
import { ACTION_CARDS } from "./actionConfig";
import Field from "./Field";

const PROXIABLE = new Set(["A", "AAAA", "CNAME"]);
const TTL_OPTIONS = [
  { value: "keep", label: "不改" },
  { value: "1", label: "自动（1）" },
  { value: "120", label: "120 秒" },
  { value: "300", label: "300 秒" },
  { value: "600", label: "600 秒" },
  { value: "3600", label: "3600 秒" },
  { value: "custom", label: "自定义…" },
];

function isProxiableType(type: string): boolean {
  return PROXIABLE.has(type.toUpperCase());
}

function isValidIpv4(value: string): boolean {
  const parts = value.split(".");
  if (parts.length !== 4) return false;
  return parts.every(
    (part) =>
      /^\d{1,3}$/.test(part) &&
      Number(part) <= 255 &&
      (part.length === 1 || !part.startsWith("0")),
  );
}

function isValidIp(value: string): boolean {
  if (isValidIpv4(value)) return true;
  if (!value.includes(":")) return false;
  return (
    /^[0-9a-fA-F:]+$/.test(value) &&
    value.indexOf("::") === value.lastIndexOf("::")
  );
}

function focusField(id: string) {
  window.requestAnimationFrame(() => {
    const element = document.getElementById(id);
    if (element instanceof HTMLElement) element.focus();
  });
}

export default function ActionForm({
  mode,
  scope = "zone",
  domainScope,
  selectedCount,
  selectedRecords,
  submitting,
  onBack,
  onPreview,
}: {
  mode: RecordActionMode;
  account: string;
  zone: string;
  scope?: RecordActionScope;
  domainScope?: ActionFormDomainScope;
  selectedCount: number;
  selectedRecords: DnsRecord[];
  submitting: boolean;
  onBack: () => void;
  onPreview: (draft: ActionDraft) => void;
}) {
  const domainScopeTarget = domainScope
    ? domainScope.scope === "selected"
      ? domainScope.label
      : domainScope.scope === "account"
        ? `当前账号 ${domainScope.pageAccount} 的全部域名`
        : `全部 ${domainScope.accountCount} 个账号的所有域名`
    : null;
  const sharedType =
    selectedRecords.length > 0 &&
    selectedRecords.every(
      (record) => record.type === selectedRecords[0].type,
    ) &&
    isProxiableType(selectedRecords[0].type)
      ? selectedRecords[0].type
      : "auto";
  const sharedContent =
    selectedRecords.length > 0 &&
    selectedRecords.every(
      (record) => record.content === selectedRecords[0].content,
    )
      ? selectedRecords[0].content
      : "";
  const [newContent, setNewContent] = useState("");
  const [oldContent, setOldContent] = useState(sharedContent);
  const [recordType, setRecordType] = useState(sharedType);
  const [attrType, setAttrType] = useState(sharedType);
  const [proxy, setProxy] = useState("keep");
  const [ttl, setTtl] = useState("keep");
  const [ttlCustom, setTtlCustom] = useState("");
  const [deleteIp, setDeleteIp] = useState("");
  const [formError, setFormError] = useState("");

  const card = ACTION_CARDS.find((item) => item.mode === mode);
  const title = card?.title ?? "批量操作";
  const isDanger = card?.tone === "danger";
  const nonProxiableCount = useMemo(
    () =>
      selectedRecords.filter((record) => !isProxiableType(record.type)).length,
    [selectedRecords],
  );
  const ipCandidates = useMemo(
    () =>
      Array.from(
        new Set(
          selectedRecords
            .filter((record) =>
              ["A", "AAAA"].includes(record.type.toUpperCase()),
            )
            .map((record) => record.content),
        ),
      ).slice(0, 4),
    [selectedRecords],
  );

  useEffect(() => {
    setFormError("");
  }, [mode]);

  function validate(): { message: string; focusId: string } | null {
    if (mode === "update" && !newContent.trim()) {
      return {
        message: "请填写新内容，例如 198.51.100.10 或 target.example.net",
        focusId: "action-update-content",
      };
    }
    if (mode === "set_attrs") {
      if (proxy === "keep" && ttl === "keep") {
        return {
          message: "至少修改代理状态或 TTL 中的一项",
          focusId: "action-attrs-proxy",
        };
      }
      if (proxy !== "on" && ttl === "custom") {
        const value = ttlCustom.trim();
        const seconds = Number(value);
        if (!value || !Number.isFinite(seconds) || !Number.isInteger(seconds)) {
          return {
            message: "请输入有效的 TTL（1 表示自动，或 60–86400 秒）",
            focusId: "action-attrs-ttl-custom",
          };
        }
        if (seconds !== 1 && (seconds < 60 || seconds > 86400)) {
          return {
            message: "TTL 仅允许 1（自动）或 60–86400 秒",
            focusId: "action-attrs-ttl-custom",
          };
        }
      }
    }
    if (mode === "delete_ip") {
      const value = deleteIp.trim();
      if (!value) {
        return {
          message: "请填写要删除的 IP",
          focusId: "action-delete-ip",
        };
      }
      if (!isValidIp(value)) {
        return {
          message: "请填写有效的 IPv4 或 IPv6 地址",
          focusId: "action-delete-ip",
        };
      }
    }
    return null;
  }

  function submitPreview() {
    if (submitting) return;
    const failure = validate();
    if (failure) {
      setFormError(failure.message);
      focusField(failure.focusId);
      return;
    }
    setFormError("");
    const draft: ActionDraft = {
      mode,
      recordType:
        mode === "update"
          ? recordType
          : mode === "set_attrs"
            ? attrType
            : sharedType,
    };
    if (mode === "update") {
      draft.newContent = newContent.trim();
      draft.oldContent = oldContent.trim();
    }
    if (mode === "set_attrs") {
      draft.setProxied = proxy;
      draft.setTtl =
        proxy === "on"
          ? "1"
          : ttl === "keep"
            ? ""
            : ttl === "custom"
              ? ttlCustom.trim()
              : ttl;
    }
    if (mode === "delete_ip") {
      draft.deleteIp = deleteIp.trim();
    }
    onPreview(draft);
  }

  return (
    <form
      className="action-form"
      onSubmit={(event) => {
        event.preventDefault();
        submitPreview();
      }}
      noValidate
      aria-label={title}
    >
      {mode === "update" && (
        <>
          <p className="form-hint">
            {domainScope
              ? `仅更新${domainScopeTarget}中匹配的 A / AAAA / CNAME 记录指向新内容；不匹配的域名会跳过；不改名称与代理状态。`
              : scope === "selected"
                ? "仅更新已选记录中匹配的 A / AAAA / CNAME 记录指向新内容；不改名称与代理状态。"
                : "把当前域名下匹配的 A / AAAA / CNAME 记录指向新内容；不改名称与代理状态。"}
          </p>
          <Field label="新内容（必填）" hint="A / AAAA 填 IP；CNAME 填目标域名。">
            <input
              id="action-update-content"
              value={newContent}
              onChange={(event) => {
                setNewContent(event.target.value);
                if (formError) setFormError("");
              }}
              placeholder="198.51.100.10 或 target.example.net"
              autoComplete="off"
              spellCheck={false}
              data-dialog-initial
            />
          </Field>
          <div className="form-grid">
            <Field
              label="记录类型"
              hint="自动检测：IPv4 → A，IPv6 → AAAA，其他 → CNAME。"
            >
              <select
                value={recordType}
                onChange={(event) => setRecordType(event.target.value)}
              >
                <option value="auto">自动检测</option>
                <option value="A">A</option>
                <option value="AAAA">AAAA</option>
                <option value="CNAME">CNAME</option>
              </select>
            </Field>
            <Field label="旧内容过滤（可选）">
              <input
                value={oldContent}
                onChange={(event) => setOldContent(event.target.value)}
                placeholder="留空则不过滤"
                autoComplete="off"
                spellCheck={false}
              />
            </Field>
          </div>
          <p className="form-hint">
            {domainScope
              ? "留空表示不按旧内容过滤；按记录类型与旧内容匹配目标范围内的记录，实际命中以预览为准。"
              : scope === "selected"
                ? sharedContent
                  ? "已用所选记录的共同内容预填旧内容；清空表示匹配已选记录中所有同类型记录。"
                  : "所选记录内容不一致，未自动预填旧内容；留空表示匹配已选记录中所有同类型记录。"
                : selectedCount === 0
                  ? "未勾选记录；可按类型与旧内容匹配当前域名记录。"
                  : sharedContent
                    ? "已用所选记录的共同内容预填旧内容；清空表示不按旧内容过滤。"
                    : "所选记录内容不一致，未自动预填旧内容；留空表示只按类型匹配。"}
          </p>
          {nonProxiableCount > 0 && (
            <div className="inline-warning" role="note">
              <AlertTriangle size={15} aria-hidden="true" />
              <span>
                已选记录含 {nonProxiableCount} 条非 A / AAAA / CNAME 类型，按规则跳过；确切命中以预览为准。
              </span>
            </div>
          )}
        </>
      )}

      {mode === "set_attrs" && (
        <>
          <p className="form-hint">
            {domainScope
              ? `批量修改${domainScopeTarget}中匹配的 A / AAAA / CNAME 的代理状态与 TTL，不改记录内容；仅支持 A / AAAA / CNAME。`
              : scope === "selected"
                ? "仅修改已选记录中 A / AAAA / CNAME 的代理状态与 TTL，不改记录内容。"
                : "批量修改当前域名的代理状态与 TTL，不改记录内容；仅支持 A / AAAA / CNAME。"}
          </p>
          <div className="form-grid">
            <Field label="记录类型范围">
              <select
                value={attrType}
                onChange={(event) => setAttrType(event.target.value)}
                data-dialog-initial
              >
                <option value="auto">A / AAAA / CNAME</option>
                <option value="A">仅 A</option>
                <option value="AAAA">仅 AAAA</option>
                <option value="CNAME">仅 CNAME</option>
              </select>
            </Field>
            <Field label="代理状态">
              <select
                id="action-attrs-proxy"
                value={proxy}
                onChange={(event) => {
                  setProxy(event.target.value);
                  if (formError) setFormError("");
                }}
              >
                <option value="keep">不改</option>
                <option value="on">启用代理</option>
                <option value="off">仅 DNS</option>
              </select>
            </Field>
          </div>
          <div className="form-grid">
            <Field label="TTL">
              <select
                value={proxy === "on" ? "1" : ttl}
                disabled={proxy === "on"}
                onChange={(event) => {
                  setTtl(event.target.value);
                  if (formError) setFormError("");
                }}
              >
                {TTL_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </Field>
            {proxy !== "on" && ttl === "custom" && (
              <Field label="自定义 TTL（秒）" hint="1 或 60–86400">
                <input
                  id="action-attrs-ttl-custom"
                  type="number"
                  min={1}
                  max={86400}
                  value={ttlCustom}
                  onChange={(event) => {
                    setTtlCustom(event.target.value);
                    if (formError) setFormError("");
                  }}
                  placeholder="300"
                />
              </Field>
            )}
          </div>
          <p className="form-hint">
            至少修改代理状态或 TTL 中的一项；启用代理时 TTL 固定为自动（1）；TTL 仅允许 1（自动）或 60–86400 秒。
          </p>
          <div className="scope-note compact">
            <span className="scope-note-title">
              {domainScope
                ? "作用域"
                : scope === "selected"
                  ? "已选作用域"
                  : "已选对照"}
            </span>
            <span>
              {domainScope
                ? `目标范围为${domainScopeTarget}；仅处理符合记录类型且需要变更的记录，实际命中以预览为准。`
                : scope === "selected"
                  ? `已选 ${selectedCount} 条，其中 ${
                      selectedRecords.filter((record) =>
                        isProxiableType(record.type),
                      ).length
                    } 条属于可设置类型（A / AAAA / CNAME）；仅处理这些记录中符合条件且需要变更的记录。`
                  : selectedCount > 0
                    ? `已选 ${selectedCount} 条，其中 ${
                        selectedRecords.filter((record) =>
                          isProxiableType(record.type),
                        ).length
                      } 条属于可设置类型（A / AAAA / CNAME）。已选仅用于核对，不限制执行范围。`
                    : "未勾选记录；按当前域名全部记录匹配。"}
            </span>
          </div>
        </>
      )}

      {mode === "delete_wildcard" && (
        <div className="danger-box">
          <div className="inline-warning" role="note">
            <Asterisk size={15} aria-hidden="true" />
            <span>
              {domainScope
                ? `将删除${domainScopeTarget}中名称以 * 开头的全部记录，不限于当前勾选或筛选；请先生成预览核对命中列表。`
                : scope === "selected"
                  ? "将仅删除已选记录中名称以 * 开头的记录；不匹配的已选记录会跳过。请先生成预览核对命中列表。"
                  : "将删除当前域名下名称以 * 开头的全部记录，不限于已选记录；请先生成预览核对命中列表。"}
            </span>
          </div>
          <p className="form-hint">
            名称以 <code>*</code> 开头（例如 <code>*.dev</code>、<code>*.old</code>）的记录会被匹配；普通子域名与根域名不受影响。
          </p>
          <p className="form-hint">
            {domainScope
              ? "当前搜索、状态与条件筛选只影响列表显示，不改变目标范围；实际命中以预览为准。"
              : scope === "selected"
                ? `已选 ${selectedCount} 条中仅名称以 * 开头的记录会被处理。`
                : selectedCount > 0
                  ? `已选 ${selectedCount} 条仅用于核对，实际匹配以当前域名记录为准。`
                  : "未勾选记录，按当前域名全部记录匹配。"}
          </p>
        </div>
      )}

      {mode === "delete_ip" && (
        <>
          <p className="form-hint">
            {domainScope ? (
              <>
                删除{domainScopeTarget}中<strong>内容完全等于该 IP</strong> 的 A / AAAA 记录；不匹配的域名会跳过，不限于当前勾选或筛选。
              </>
            ) : scope === "selected" ? (
              <>
                仅删除已选记录中<strong>内容完全等于该 IP</strong> 的 A / AAAA 记录；不匹配的已选记录会跳过。
              </>
            ) : (
              <>
                删除当前域名下<strong>内容完全等于该 IP</strong> 的 A / AAAA 记录；不限于已选记录。
              </>
            )}
          </p>
          <Field label="要删除的 IP（必填）" hint="IPv4 扫描 A 记录，IPv6 扫描 AAAA 记录。">
            <input
              id="action-delete-ip"
              value={deleteIp}
              onChange={(event) => {
                setDeleteIp(event.target.value);
                if (formError) setFormError("");
              }}
              placeholder="203.0.113.10 或 2001:db8::10"
              autoComplete="off"
              spellCheck={false}
              data-dialog-initial
            />
          </Field>
          {ipCandidates.length > 0 && (
            <div className="chip-row">
              <span className="form-hint">从已选中填入：</span>
              {ipCandidates.map((ip) => (
                <button
                  key={ip}
                  type="button"
                  className="chip-button"
                  onClick={() => {
                    setDeleteIp(ip);
                    if (formError) setFormError("");
                  }}
                >
                  {ip}
                </button>
              ))}
            </div>
          )}
          <div className="scope-note compact">
            <span className="scope-note-title">
              {domainScope
                ? "作用域"
                : scope === "selected"
                  ? "已选作用域"
                  : "已选对照"}
            </span>
            <span>
              {domainScope
                ? `目标范围为${domainScopeTarget}；当前搜索、状态、条件筛选与分页不缩小该范围，实际命中以预览为准。`
                : scope === "selected"
                  ? ipCandidates.length > 0
                    ? `已选记录中有 ${ipCandidates.length} 个不同的 A / AAAA 内容，可快速填入；仅处理已选记录中匹配该 IP 的记录。`
                    : "已选记录中没有 A / AAAA 记录；仅处理已选记录中匹配该 IP 的记录。"
                  : selectedCount > 0
                    ? ipCandidates.length > 0
                      ? `已选记录中有 ${ipCandidates.length} 个不同的 A / AAAA 内容，可快速填入。`
                      : "已选中没有 A / AAAA 记录；如需从已选预填，请先勾选对应记录。"
                    : "未勾选记录；按当前域名全部记录匹配。"}
            </span>
          </div>
        </>
      )}

      {formError && (
        <div className="inline-warning" role="alert">
          <AlertTriangle size={15} aria-hidden="true" />
          <span>{formError}</span>
        </div>
      )}

      <div className="form-actions">
        <button
          type="button"
          className="button ghost"
          onClick={onBack}
          disabled={submitting}
        >
          取消
        </button>
        <button
          type="submit"
          className={`button ${isDanger ? "danger" : "primary"}`}
          disabled={submitting}
          aria-busy={submitting || undefined}
        >
          {submitting ? (
            <>
              <Loader2 size={15} className="spin" aria-hidden="true" />
              提交中…
            </>
          ) : (
            "预览变更"
          )}
        </button>
      </div>
    </form>
  );
}
