import { AlertTriangle, ArrowLeft, Loader2, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { ActionDraft, ActionMode, DnsRecord } from "../../types";
import { useEmailRoutingAddresses } from "../../api/hooks";
import EmailRoutingNotes from "../EmailRoutingNotes";
import { ACTION_CARDS } from "./actionConfig";
import Field from "./Field";

export default function ActionForm({
  mode,
  account,
  zone,
  selectedCount,
  selectedRecords,
  submitting,
  defaultBackupDir,
  defaultExportDir,
  onBack,
  onPreview,
}: {
  mode: ActionMode;
  account: string;
  zone: string;
  selectedCount: number;
  selectedRecords: DnsRecord[];
  submitting: boolean;
  defaultBackupDir: string;
  defaultExportDir: string;
  onBack: () => void;
  onPreview: (draft: ActionDraft) => void;
}) {
  const sharedType =
    selectedRecords.length > 0 &&
    selectedRecords.every((record) => record.type === selectedRecords[0].type)
      ? selectedRecords[0].type
      : "auto";
  const sharedContent =
    selectedRecords.length > 0 &&
    selectedRecords.every((record) => record.content === selectedRecords[0].content)
      ? selectedRecords[0].content
      : "";
  const [newContent, setNewContent] = useState("");
  const [oldContent, setOldContent] = useState(sharedContent);
  const [recordType, setRecordType] = useState(sharedType);
  const [deleteIp, setDeleteIp] = useState("");
  const [deleteZoneMode, setDeleteZoneMode] = useState("dns");
  const [confirm, setConfirm] = useState("");
  const [backupDir, setBackupDir] = useState(
    defaultBackupDir || "./cf_backup",
  );
  const [proxy, setProxy] = useState("keep");
  const [ttl, setTtl] = useState("");
  const [domain, setDomain] = useState("");
  const [recordsText, setRecordsText] = useState("");
  const [addProxied, setAddProxied] = useState("on");
  const [addTtl, setAddTtl] = useState("1");
  const [exportDir, setExportDir] = useState(
    defaultExportDir || "./cf_export",
  );
  const [exportFormat, setExportFormat] = useState("json");
  const [serverIp, setServerIp] = useState("");
  const [forwardEmail, setForwardEmail] = useState("");
  const [sslMode, setSslMode] = useState("");
  const [formError, setFormError] = useState("");
  const addressesQuery = useEmailRoutingAddresses(account, mode === "provision");
  const verifiedAddresses = (addressesQuery.data?.items ?? []).filter(
    (item) => item.verified,
  );
  const forwardTarget =
    verifiedAddresses.find(
      (item) => item.email.toLowerCase() === forwardEmail.trim().toLowerCase(),
    ) ?? null;
  const provisionEmailBlocked = Boolean(
    mode === "provision" &&
      forwardEmail.trim() &&
      (addressesQuery.isLoading ||
        addressesQuery.isError ||
        !forwardTarget?.verified),
  );

  useEffect(() => {
    setForwardEmail("");
    setFormError("");
  }, [account]);

  const card = ACTION_CARDS.find((item) => item.mode === mode);
  const title = card?.title ?? "批量操作";
  const isDanger = card?.tone === "danger";
  const scopeText = "当前域名下匹配记录";
  const addTarget = mode === "add" ? domain.trim() : "";
  const hasAddRecords = recordsText.trim().length > 0;
  const displayScope = addTarget ? `新建域名 ${addTarget}` : scopeText;

  function submitPreview() {
    if (mode === "update" && !newContent.trim()) {
      setFormError("请填写新内容，例如 198.51.100.10 或目标域名");
      return;
    }
    if (mode === "delete_ip" && !deleteIp.trim()) {
      setFormError("请填写要删除的 IP");
      return;
    }
    if (mode === "add" && !domain.trim() && !recordsText.trim()) {
      setFormError("请填写新域名，或至少一条要添加的记录");
      return;
    }
    if (mode === "delete_zone" && confirm.trim() !== "DELETE") {
      setFormError("删除域名需输入 DELETE 确认");
      return;
    }
    if (mode === "set_attrs" && proxy === "keep" && !ttl.trim()) {
      setFormError("属性设置至少改一项：代理或 TTL");
      return;
    }
    if (mode === "delete_zone" && !backupDir.trim()) {
      setFormError("删域名必须填写快照目录");
      return;
    }
    if (mode === "export" && !exportDir.trim()) {
      setFormError("导出模式必须填写导出目录");
      return;
    }
    if (mode === "provision" && forwardEmail.trim() && !forwardTarget) {
      setFormError("目标邮箱未验证或已失效；请重新选择已验证地址");
      return;
    }
    setFormError("");
    onPreview({
      mode,
      newContent,
      oldContent,
      recordType,
      deleteIp,
      deleteZoneMode,
      backupDir,
      confirm,
      setProxied: proxy,
      setTtl: ttl,
      addDomain: domain,
      addRecords: recordsText,
      proxied: addProxied === "on",
      ttl: Number(addTtl) || 1,
      exportDir,
      exportFormat,
      serverIp,
      forwardEmail,
      sslMode,
    });
  }

  return (
    <div className="action-form">
      <button className="back-link" onClick={onBack}>
        <ArrowLeft size={15} /> 返回动作列表
      </button>
      <div className="inspector-intro">
        <span className="eyebrow">ACTION</span>
        <h2>{title}</h2>
        <p>
          {account} / {addTarget || zone} · {displayScope}
        </p>
      </div>

      <div className={`scope-note ${isDanger ? "danger" : ""}`}>
        <span className="scope-note-title">本次范围</span>
        <strong>
          {account} / {addTarget || zone}
        </strong>
        <span>
          {addTarget ? (
            <>
              将在账号 {account} 下新建域名 {addTarget}；不会向当前域名 {zone}{" "}
              写入记录
              {hasAddRecords ? "，下方记录会写入新域名" : "，留空记录则只创建 zone"}。
            </>
          ) : (
            <>
              {scopeText}，不会超出当前账号与域名。
              {selectedCount > 0
                ? ` 已选 ${selectedCount} 条仅用于预填/核对，实际按域名范围执行。`
                : ""}
            </>
          )}
        </span>
      </div>

      {mode === "update" && (
        <>
          <Field label="新内容" hint="A/AAAA 填 IP；CNAME 填目标域名">
            <input
              value={newContent}
              onChange={(event) => setNewContent(event.target.value)}
              placeholder="198.51.100.10 或 target.example.net"
            />
          </Field>
          <Field label="旧内容过滤（可选）" hint="只更新内容匹配的记录">
            <input
              value={oldContent}
              onChange={(event) => setOldContent(event.target.value)}
              placeholder="203.0.113.10"
            />
          </Field>
          {selectedCount > 0 && (
            <p className="form-hint">
              {sharedContent
                ? `已用所选记录预填旧内容：${sharedContent}`
                : "所选记录内容不一致，未自动预填旧内容；请手动填写或留空按类型匹配。"}
            </p>
          )}
          <Field label="记录类型">
            <select value={recordType} onChange={(event) => setRecordType(event.target.value)}>
              <option value="auto">auto（按 IP 推断）</option>
              <option value="A">A</option>
              <option value="AAAA">AAAA</option>
              <option value="CNAME">CNAME</option>
            </select>
          </Field>
        </>
      )}

      {mode === "delete_wildcard" && (
        <div className="inline-warning">
          <AlertTriangle size={16} />
          将删除名称以 <code>*</code> 开头的记录。先预览，再执行；执行后可在任务页下载失败清单。
        </div>
      )}

      {mode === "delete_ip" && (
        <Field label="要删除的 IP" hint="IPv4 扫描 A，IPv6 扫描 AAAA">
          <input
            value={deleteIp}
            onChange={(event) => setDeleteIp(event.target.value)}
            placeholder="203.0.113.10"
          />
        </Field>
      )}

      {mode === "delete_zone" && (
        <div className="danger-box">
          <div className="inline-warning">
            <ShieldAlert size={16} />
            删除域名不可恢复。必须先写快照，再输入 DELETE 确认。
          </div>
          <Field label="删除方式">
            <select
              value={deleteZoneMode}
              onChange={(event) => setDeleteZoneMode(event.target.value)}
            >
              <option value="dns">dns：仅清空解析，保留域名</option>
              <option value="full">full：清空后彻底删除域名</option>
            </select>
          </Field>
          <Field label="快照目录">
            <input value={backupDir} onChange={(event) => setBackupDir(event.target.value)} />
          </Field>
          <Field label="二次确认" hint="输入 DELETE">
            <input
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              placeholder="DELETE"
            />
          </Field>
        </div>
      )}

      {mode === "set_attrs" && (
        <div className="form-grid">
          <Field label="代理状态">
            <select value={proxy} onChange={(event) => setProxy(event.target.value)}>
              <option value="on">启用代理</option>
              <option value="off">仅 DNS</option>
              <option value="keep">不改</option>
            </select>
          </Field>
          <Field label="TTL" hint="空=不改；1=自动">
            <input
              type="number"
              min={1}
              value={ttl}
              onChange={(event) => setTtl(event.target.value)}
              placeholder="不改"
            />
          </Field>
        </div>
      )}

      {mode === "add" && (
        <>
          <Field label="新域名（可选）" hint="留空则向当前域名添加记录">
            <input
              value={domain}
              onChange={(event) => setDomain(event.target.value)}
              placeholder="example.com"
            />
          </Field>
          <Field
            label="记录（可选）"
            hint="每行 name:type:content；留空则只创建 zone"
          >
            <textarea
              rows={4}
              value={recordsText}
              onChange={(event) => setRecordsText(event.target.value)}
              placeholder="www:A:198.51.100.10"
            />
          </Field>
          <div className="form-grid">
            <Field label="代理" hint="仅对填写的记录生效">
              <select
                value={addProxied}
                onChange={(event) => setAddProxied(event.target.value)}
                disabled={!hasAddRecords}
              >
                <option value="on">启用代理</option>
                <option value="off">仅 DNS</option>
              </select>
            </Field>
            <Field label="TTL" hint="仅对填写的记录生效">
              <input
                type="number"
                value={addTtl}
                min={1}
                onChange={(event) => setAddTtl(event.target.value)}
                disabled={!hasAddRecords}
              />
            </Field>
          </div>
        </>
      )}

      {mode === "export" && (
        <>
          <Field label="导出目录">
            <input
              value={exportDir}
              onChange={(event) => setExportDir(event.target.value)}
            />
          </Field>
          <Field label="格式">
            <select value={exportFormat} onChange={(event) => setExportFormat(event.target.value)}>
              <option value="json">json（可读、可审计）</option>
              <option value="bind">bind（简化记录）</option>
            </select>
          </Field>
        </>
      )}

      {mode === "provision" && (
        <>
          <Field label="默认服务器 IP" hint="无记录配置时生成 @ 与 www">
            <input
              value={serverIp}
              onChange={(event) => setServerIp(event.target.value)}
              placeholder="198.51.100.10"
            />
          </Field>
          <Field label="邮箱转发目标">
            <select
              value={forwardEmail}
              onChange={(event) => setForwardEmail(event.target.value)}
              disabled={addressesQuery.isLoading}
            >
              <option value="">不配置邮箱转发</option>
              {verifiedAddresses.map((item) => (
                <option key={item.id || item.email} value={item.email}>
                  {item.email}
                </option>
              ))}
            </select>
            <span className="field-hint">
              {addressesQuery.isLoading
                ? "正在读取账号级目标地址…"
                : addressesQuery.isError
                  ? "无法读取目标地址验证状态；请先在邮箱转发面板处理。"
                  : verifiedAddresses.length === 0
                    ? (
                        <>
                          账号内没有已验证目标地址。先到{" "}
                          <Link to="/advanced/email-routing">邮箱转发</Link>{" "}
                          添加并验证。
                        </>
                      )
                    : "只列出已验证地址；留空则跳过邮箱步骤。"}
            </span>
          </Field>
          <Field label="SSL 模式">
            <select
              value={sslMode}
              onChange={(event) => setSslMode(event.target.value)}
            >
              <option value="">不改 SSL</option>
              <option value="flexible">flexible</option>
              <option value="full">full</option>
              <option value="strict">strict</option>
              <option value="off">off</option>
            </select>
          </Field>
          <Field label="步骤">
            <div className="step-chips">
              {["DNS", "等激活", "邮箱（可选）", "SSL", "安全", "加速"].map((step) => (
                <span key={step} className="step-chip">
                  {step}
                </span>
              ))}
            </div>
          </Field>
          <p className="form-hint">
            provision 只对当前域名执行；邮箱留空则跳过邮箱步骤；完整流程在高级页配置。
          </p>
          {provisionEmailBlocked && (
            <div className="inline-warning">
              所选目标邮箱未验证或已失效；请重新选择已验证地址。
            </div>
          )}
          <EmailRoutingNotes />
        </>
      )}

      {formError && <div className="inline-warning">{formError}</div>}

      <div className="form-actions">
        <button className="button ghost" onClick={onBack}>
          取消
        </button>
        <button
          className={`button ${isDanger ? "danger" : "primary"}`}
          onClick={submitPreview}
          disabled={submitting || provisionEmailBlocked}
          aria-busy={submitting || undefined}
          title={
            provisionEmailBlocked
              ? "所选目标邮箱未验证或已失效"
              : undefined
          }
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
    </div>
  );
}
