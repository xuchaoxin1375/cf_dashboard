import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Asterisk,
  CheckCircle2,
  Download,
  FileJson,
  Globe2,
  Info,
  Layers,
  ListChecks,
  Loader2,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
  Trash2,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type {
  ActionDraft,
  ActionMode,
  DnsRecord,
  InspectorTab,
  Job,
  PreviewRow,
} from "../types";
import { shortName } from "../shared/names";
import {
  downloadJobExport,
  useEmailRoutingAddresses,
  useJobExports,
  useJobLogs,
} from "../api/hooks";
import EmailRoutingNotes from "./EmailRoutingNotes";

type Props = {
  tab: InspectorTab;
  visible: boolean;
  account: string;
  zone: string;
  selectedRecords: DnsRecord[];
  selectedCount: number;
  onBulkContentOpen: () => void;
  onBulkDeleteOpen: () => void;
  onClearSelection: () => void;
  actionMode: ActionMode | null;
  onActionMode: (mode: ActionMode | null) => void;
  previewOpen: boolean;
  previewRows: PreviewRow[];
  previewTotal: number;
  previewPage: number;
  previewPages: number;
  previewLoading: boolean;
  previewError: string | null;
  previewExecuting: boolean;
  previewJobId: string | null;
  previewJob: Job | null;
  submitting: boolean;
  defaultBackupDir: string;
  defaultExportDir: string;
  onPreview: (draft: ActionDraft) => void;
  onPreviewPage: (page: number) => void;
  onBack: () => void;
  onExecute: () => void;
  jobs: Job[];
  jobsLoading: boolean;
  jobsError: string | null;
  selectedJob: Job | null;
  onSelectJob: (job: Job | null) => void;
  onRerun: (jobId: string) => Promise<void>;
  onCancel: (jobId: string) => Promise<void>;
  onDownload: (jobId: string, kind: "failures" | "anomalies") => Promise<void>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onRetryJobs: () => void;
};

const ACTION_CARDS: {
  mode: ActionMode;
  title: string;
  copy: string;
  icon: typeof RefreshCw;
  tone?: "danger";
}[] = [
  {
    mode: "update",
    title: "更新记录内容",
    copy: "把选中的 A / AAAA / CNAME 指向新内容",
    icon: RefreshCw,
  },
  {
    mode: "set_attrs",
    title: "设置代理 / TTL",
    copy: "批量改代理状态与 TTL，不改内容",
    icon: SlidersHorizontal,
  },
  {
    mode: "delete_wildcard",
    title: "删除通配符记录",
    copy: "清理名称以 * 开头的记录",
    icon: Asterisk,
    tone: "danger",
  },
  {
    mode: "delete_ip",
    title: "删除指向指定 IP",
    copy: "清理指向旧服务器 IP 的 A / AAAA",
    icon: Trash2,
    tone: "danger",
  },
  {
    mode: "add",
    title: "添加域名或记录",
    copy: "新建 zone，或向当前域名写入记录",
    icon: Plus,
  },
  {
    mode: "export",
    title: "导出 / 备份",
    copy: "导出 JSON / BIND，或生成变更前快照",
    icon: FileJson,
  },
  {
    mode: "provision",
    title: "域名配置向导",
    copy: "DNS + 激活 + 邮箱 + SSL + 安全",
    icon: Globe2,
  },
  {
    mode: "delete_zone",
    title: "清空或删除域名",
    copy: "清空解析，或彻底删除 zone",
    icon: ShieldAlert,
    tone: "danger",
  },
];

export default function Inspector(props: Props) {
  const {
    tab,
    visible,
    account,
    zone,
    selectedRecords,
    selectedCount,
    onBulkContentOpen,
    onBulkDeleteOpen,
    onClearSelection,
    actionMode,
    onActionMode,
    previewOpen,
    previewRows,
    previewTotal,
    previewPage,
    previewPages,
    previewLoading,
    previewError,
    previewExecuting,
    previewJobId,
    previewJob,
    submitting,
    defaultBackupDir,
    defaultExportDir,
    onPreview,
    onPreviewPage,
    onBack,
    onExecute,
    jobs,
    jobsLoading,
    jobsError,
    selectedJob,
    onSelectJob,
    onRerun,
    onCancel,
    onDownload,
    onExecutePreview,
    onRetryJobs,
  } = props;

  return (
    <div className="inspector">
      <div
        className="inspector-body"
        id="drawer-panel-action"
        role="tabpanel"
        aria-labelledby="drawer-tab-action"
        hidden={tab !== "action"}
        tabIndex={0}
      >
        {actionMode && (
          <div hidden={previewOpen}>
            <ActionForm
              mode={actionMode}
              account={account}
              zone={zone}
              selectedCount={selectedCount}
              selectedRecords={selectedRecords}
              submitting={submitting}
              defaultBackupDir={defaultBackupDir}
              defaultExportDir={defaultExportDir}
              onBack={() => onActionMode(null)}
              onPreview={onPreview}
            />
          </div>
        )}
        {previewOpen && (
          <PreviewPanel
            rows={previewRows}
            offerCount={previewTotal}
            zone={zone}
            jobId={previewJobId}
            job={previewJob}
            loading={previewLoading}
            error={previewError}
            executing={previewExecuting}
            page={previewPage}
            pages={previewPages}
            onPage={onPreviewPage}
            onBack={onBack}
            onExecute={onExecute}
          />
        )}
        {!actionMode && !previewOpen && (
          <ActionPicker
            selectedCount={selectedCount}
            selectedRecords={selectedRecords}
            zone={zone}
            onPick={onActionMode}
            onBulkContentOpen={onBulkContentOpen}
            onBulkDeleteOpen={onBulkDeleteOpen}
            onClearSelection={onClearSelection}
          />
        )}
      </div>

      <div
        className="inspector-body"
        id="drawer-panel-tasks"
        role="tabpanel"
        aria-labelledby="drawer-tab-tasks"
        hidden={tab !== "tasks"}
        tabIndex={0}
      >
        {visible && tab === "tasks" && (
          <TaskPanel
            jobs={jobs}
            jobsLoading={jobsLoading}
            jobsError={jobsError}
            selectedJob={selectedJob}
            onSelectJob={onSelectJob}
            onRerun={onRerun}
            onCancel={onCancel}
            onDownload={onDownload}
            onExecutePreview={onExecutePreview}
            onRetryJobs={onRetryJobs}
          />
        )}
      </div>
    </div>
  );
}

function ActionPicker({
  selectedCount,
  selectedRecords,
  zone,
  onPick,
  onBulkContentOpen,
  onBulkDeleteOpen,
  onClearSelection,
}: {
  selectedCount: number;
  selectedRecords: DnsRecord[];
  zone: string;
  onPick: (mode: ActionMode) => void;
  onBulkContentOpen: () => void;
  onBulkDeleteOpen: () => void;
  onClearSelection: () => void;
}) {
  return (
    <div className="action-picker">
      <div className="inspector-intro">
        <span className="eyebrow">CONTEXT</span>
        <h2>{selectedCount > 0 ? "批量操作" : "选择一个动作"}</h2>
        <p>
          {selectedCount > 0
            ? `已选 ${selectedCount} 条用于预填或核对；按域名批量操作仍先预览再执行。`
            : "也可以不选记录，直接对当前域名发起批量操作。"}
        </p>
      </div>

      {selectedCount > 0 ? (
        <section className="selected-records" aria-label="已选记录">
          <div className="selected-records-head">
            <span>
              <ListChecks size={14} aria-hidden="true" />
              已选 {selectedCount} 条
            </span>
            <button
              type="button"
              className="link-button"
              onClick={onClearSelection}
            >
              清除
            </button>
          </div>
          <div className="selected-list">
            {selectedRecords.slice(0, 5).map((record) => (
              <div className="selected-item" key={record.id}>
                <span className="selected-item-name">
                  {shortName(record.name, zone)}
                  <em>{record.type}</em>
                </span>
                <code title={record.content}>{record.content}</code>
              </div>
            ))}
            {selectedRecords.length > 5 && (
              <p className="selected-more">
                另有 {selectedRecords.length - 5} 条已选记录
              </p>
            )}
          </div>
          <div className="selected-record-actions">
            <button
              type="button"
              className="button"
              onClick={onBulkContentOpen}
            >
              <Layers size={15} aria-hidden="true" />
              改选中内容
            </button>
            <button
              type="button"
              className="button danger"
              onClick={onBulkDeleteOpen}
            >
              <Trash2 size={15} aria-hidden="true" />
              删除选中
            </button>
          </div>
          <p className="form-hint">
            直接批量写入，不经过预览任务；按域名批量操作仍走预览。
          </p>
        </section>
      ) : (
        <p className="form-hint">
          在表格中勾选记录可查看已选清单，并预填批量动作。
        </p>
      )}

      <div className="action-list">
        {ACTION_CARDS.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.mode}
              type="button"
              className={`action-card ${card.tone === "danger" ? "danger" : ""}`}
              onClick={() => onPick(card.mode)}
            >
              <span className="action-icon">
                <Icon size={17} aria-hidden="true" />
              </span>
              <span className="action-copy">
                <strong>{card.title}</strong>
                <small>{card.copy}</small>
              </span>
              <ArrowRight size={15} className="action-arrow" aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </div>
  );
}

function ActionForm({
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

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

function PreviewPanel({
  rows,
  offerCount,
  zone,
  jobId,
  job,
  loading,
  error,
  executing,
  page,
  pages,
  onPage,
  onBack,
  onExecute,
}: {
  rows: PreviewRow[];
  offerCount: number;
  zone: string;
  jobId: string | null;
  job: Job | null;
  loading: boolean;
  error: string | null;
  executing: boolean;
  page: number;
  pages: number;
  onPage: (page: number) => void;
  onBack: () => void;
  onExecute: () => void;
}) {
  const running = job ? ["pending", "running"].includes(job.status) : false;
  const waiting = !error && (!job || running);
  const failed = job ? job.status === "failed" || job.failures > 0 : false;
  const ready = job ? job.status === "done" && job.failures === 0 : false;
  const total = job?.records ?? offerCount;
  const progress = job?.progress ?? 0;
  const hasProgress = Boolean(job) && progress > 0;
  return (
    <div className="preview-panel">
      <button className="back-link" onClick={onBack}>
        <ArrowLeft size={15} /> 返回修改
      </button>
      <div className="inspector-intro">
        <span className="eyebrow">PREVIEW</span>
        <h2>预览 · 尚未执行</h2>
        <p>
          {waiting
            ? `${zone} · ${job ? "预览任务正在读取并核对记录" : "正在提交预览任务"}，完成后显示真实 diff。`
            : error
              ? `${zone} · 预览任务读取失败，暂时无法执行。`
              : total > 0
                ? `${zone} · 预览任务返回 ${total} 条变更；确认后才写入 Cloudflare。`
                : `${zone} · 预览任务已结束，没有匹配到需要变更的记录。`}
        </p>
        {jobId && (
          <p className="preview-job">
            预览任务：{jobId} ·{" "}
            {waiting
              ? job
                ? `运行中 ${progress}%`
                : "读取状态中…"
              : error
                ? "读取失败"
                : failed
                  ? `有失败项 ${job?.failures ?? 0} 条`
                  : ready
                    ? "已完成，可执行"
                    : job
                      ? job.status
                      : "状态读取中…"}
          </p>
        )}
      </div>
      {error && (
        <div className="error-inline" role="alert">
          预览任务读取失败：{error}
        </div>
      )}
      {waiting && (
        <div
          className="task-progress preview-progress"
          role="status"
          aria-live="polite"
        >
          <div className="task-progress-head">
            <span className="inline-loading">
              <Loader2 size={12} className="spin" aria-hidden="true" />
              {job ? "预览任务运行中" : "正在读取预览任务…"}
            </span>
            <span>{job ? `${progress}%` : ""}</span>
          </div>
          <div
            className={`progress-track ${hasProgress ? "" : "indeterminate"}`}
            role="progressbar"
            aria-label="预览任务进度"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={job ? progress : undefined}
            aria-valuetext={job ? `${progress}%` : "读取中"}
          >
            <span
              style={hasProgress ? { width: `${progress}%` } : undefined}
            />
          </div>
          <div className="task-facts">
            <span>正在核对 {zone} 的记录；完成后才能执行变更。</span>
          </div>
        </div>
      )}
      <div
        className="preview-stats"
        aria-busy={waiting || undefined}
      >
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              total
            )}
          </strong>
          <span>预览结果</span>
        </div>
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              job?.failures ?? 0
            )}
          </strong>
          <span>失败</span>
        </div>
        <div>
          <strong>
            {error ? (
              "—"
            ) : waiting ? (
              <span className="skeleton-line skeleton-stat" aria-hidden="true" />
            ) : (
              rows.length
            )}
          </strong>
          <span>本页</span>
        </div>
      </div>
      <div className="diff-table" role="table" aria-label="变更预览">
        <div className="diff-head" role="row">
          <span role="columnheader">名称</span>
          <span role="columnheader">旧内容</span>
          <span role="columnheader">新内容</span>
        </div>
        {waiting || (loading && rows.length === 0) ? (
          Array.from({ length: waiting ? 4 : 3 }).map((_, index) => (
            <div className="diff-row skeleton-row" role="row" key={index}>
              <span className="skeleton-line" role="cell" />
              <span className="skeleton-line" role="cell" />
              <span className="skeleton-line" role="cell" />
            </div>
          ))
        ) : error ? (
          <div className="diff-row" role="row">
            <span role="cell">—</span>
            <span role="cell">预览结果不可用</span>
            <span role="cell">请返回修改后重新预览</span>
          </div>
        ) : rows.length > 0 ? (
          rows.map((row) => (
            <div className="diff-row" role="row" key={row.id}>
              <span className="diff-name" role="cell">
                {row.name} <em>{row.type}</em>
                {row.action !== "更新" && row.action !== "删除" && (
                  <small> · {row.action}</small>
                )}
              </span>
              <code role="cell">{row.oldContent}</code>
              <code
                role="cell"
                className={row.action === "删除" ? "diff-delete" : "diff-add"}
              >
                {row.newContent}
              </code>
            </div>
          ))
        ) : (
          <div className="diff-row" role="row">
            <span role="cell">—</span>
            <span role="cell">没有逐条变更</span>
            <span role="cell">可返回修改范围</span>
          </div>
        )}
      </div>
      {pages > 1 && (
        <div className="preview-pager">
          <button
            className="button ghost"
            onClick={() => onPage(page - 1)}
            disabled={page <= 1 || loading}
          >
            上一页
          </button>
          <span>
            {page} / {pages}
          </span>
          <button
            className="button ghost"
            onClick={() => onPage(page + 1)}
            disabled={page >= pages || loading}
          >
            下一页
          </button>
        </div>
      )}
      <div className="inline-warning">
        <AlertTriangle size={16} />
        预览任务不会写入 Cloudflare。Diff 来自预览任务结果；执行后会生成新的任务记录。
      </div>
      {(error || (job && !ready)) && (
        <p className="form-hint">
          {error
            ? "预览任务读取失败，请返回修改后重试。"
            : running
              ? "预览任务仍在运行，完成后才能执行。"
              : "预览任务有失败项或未完成，请先处理失败或重新预览。"}
        </p>
      )}
      <div className="form-actions">
        <button className="button ghost" onClick={onBack}>
          返回修改
        </button>
        <button
          className="button primary"
          onClick={onExecute}
          disabled={!ready || loading || executing || Boolean(error)}
          aria-busy={executing || waiting || undefined}
        >
          {executing ? (
            <>
              <Loader2 size={15} className="spin" aria-hidden="true" />
              正在提交执行…
            </>
          ) : waiting ? (
            <>
              <Loader2 size={15} className="spin" aria-hidden="true" />
              等待预览完成…
            </>
          ) : (
            <>
              <Play size={15} aria-hidden="true" />
              执行变更
            </>
          )}
        </button>
      </div>
    </div>
  );
}

function formatEventTime(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function JobEventIcon({ level }: { level: string }) {
  if (level === "success") return <CheckCircle2 size={13} />;
  if (level === "warning") return <AlertTriangle size={13} />;
  if (level === "error") return <XCircle size={13} />;
  return <Info size={13} />;
}

const JOB_STATUS_LABEL: Record<string, string> = {
  pending: "排队中",
  running: "运行中",
  done: "已完成",
  failed: "失败",
  cancelled: "已取消",
};

function jobStatusLabel(status: string): string {
  return JOB_STATUS_LABEL[status] ?? status;
}

function TaskPanel({
  jobs,
  jobsLoading,
  jobsError,
  selectedJob,
  onSelectJob,
  onRerun,
  onCancel,
  onDownload,
  onExecutePreview,
  onRetryJobs,
}: {
  jobs: Job[];
  jobsLoading: boolean;
  jobsError: string | null;
  selectedJob: Job | null;
  onSelectJob: (job: Job | null) => void;
  onRerun: (jobId: string) => Promise<void>;
  onCancel: (jobId: string) => Promise<void>;
  onDownload: (jobId: string, kind: "failures" | "anomalies") => Promise<void>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onRetryJobs: () => void;
}) {
  const [busyAction, setBusyAction] = useState<
    "execute" | "rerun" | "cancel" | null
  >(null);
  const selectedJobId = selectedJob?.id ?? null;
  const logsQuery = useJobLogs(
    selectedJobId,
    Boolean(
      selectedJob &&
        ["pending", "running"].includes(selectedJob.status),
    ),
  );
  const exportQuery = useJobExports(
    selectedJobId,
    Boolean(
      selectedJob &&
        selectedJob.mode === "export" &&
        ["done", "failed", "cancelled"].includes(selectedJob.status),
    ),
  );

  async function runJobAction(
    kind: "execute" | "rerun" | "cancel",
    action: () => Promise<unknown>,
  ) {
    if (busyAction) return;
    setBusyAction(kind);
    try {
      await action();
    } finally {
      setBusyAction(null);
    }
  }

  if (!selectedJob) {
    return (
      <div className="task-list">
        <div className="inspector-intro">
          <span className="eyebrow">TASKS</span>
          <h2>任务</h2>
          <p>预览、执行、失败重跑都在这里闭环。</p>
        </div>
        {jobsLoading && jobs.length === 0 && (
          <div className="task-loading" aria-busy="true">
            <p className="form-hint task-loading-note" role="status">
              <Loader2 size={12} className="spin" aria-hidden="true" />
              正在读取任务…
            </p>
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                className="task-row-skeleton"
                key={index}
                aria-hidden="true"
              >
                <span className="skeleton-line skeleton-dot" />
                <span className="task-skeleton-copy">
                  <span className="skeleton-line skeleton-w-55" />
                  <span className="skeleton-line skeleton-w-35 skeleton-second" />
                </span>
              </div>
            ))}
          </div>
        )}
        {jobsError && (
          <div className="error-inline">
            <span>任务读取失败：{jobsError}</span>
            <button className="link-button" onClick={onRetryJobs}>
              重试
            </button>
          </div>
        )}
        {!jobsLoading && !jobsError && jobs.length === 0 && (
          <p className="nav-empty">暂无任务。提交预览后会出现在这里。</p>
        )}
        {jobs.map((job) => (
          <button key={job.id} className="task-row" onClick={() => onSelectJob(job)}>
            <span className={`task-status ${job.status}`} />
            <span className="task-copy">
              <strong>
                {job.id} · {job.mode}
              </strong>
              <small>
                {job.kind === "preview" ? "预览" : "执行"} · {job.scope}
              </small>
            </span>
            <span className="task-meta">{jobStatusLabel(job.status)}</span>
          </button>
        ))}
      </div>
    );
  }

  const logs = logsQuery.data?.logs ?? [];
  const events = logsQuery.data?.events ?? [];
  const jobActive = ["pending", "running"].includes(selectedJob.status);
  const hasProgress = selectedJob.progress > 0;
  return (
    <div className="task-detail">
      <button className="back-link" onClick={() => onSelectJob(null)}>
        任务列表
      </button>
      <div className="inspector-intro">
        <span className="eyebrow">TASK DETAIL</span>
        <h2>
          {selectedJob.id} · {selectedJob.mode}
        </h2>
        <p>
          {selectedJob.kind === "preview" ? "预览任务" : "执行任务"} · {selectedJob.scope}
        </p>
      </div>
      <div className="task-progress" aria-busy={jobActive || undefined}>
        <div className="task-progress-head">
          <span className={`status-pill ${selectedJob.status}`}>
            {jobActive && (
              <Loader2 size={11} className="spin" aria-hidden="true" />
            )}
            {jobStatusLabel(selectedJob.status)}
          </span>
          <span>{selectedJob.progress}%</span>
        </div>
        <div
          className={`progress-track ${jobActive && !hasProgress ? "indeterminate" : ""}`}
          role="progressbar"
          aria-label="任务进度"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={selectedJob.progress}
          aria-valuetext={`${selectedJob.progress}%`}
        >
          <span
            style={
              jobActive && !hasProgress
                ? undefined
                : { width: `${selectedJob.progress}%` }
            }
          />
        </div>
        <div className="task-facts">
          <span>账号 {selectedJob.accounts}</span>
          <span>域名 {selectedJob.zones}</span>
          <span>记录 {selectedJob.records}</span>
          <span>失败 {selectedJob.failures}</span>
          {selectedJob.anomalies > 0 && <span>异常 {selectedJob.anomalies}</span>}
        </div>
        {jobActive && (
          <p className="task-live-note" role="status">
            任务正在执行，进度与时间线会自动刷新。
          </p>
        )}
      </div>
      <div className="verdict-box">
        <div className="verdict-title">
          {jobActive ? (
            <Loader2 size={16} className="spin" aria-hidden="true" />
          ) : selectedJob.status === "failed" ? (
            <XCircle size={16} aria-hidden="true" />
          ) : (
            <CheckCircle2 size={16} aria-hidden="true" />
          )}
          结论
        </div>
        <p>{selectedJob.verdict}</p>
        {selectedJob.causes.map((cause) => (
          <p className="cause-line" key={cause}>
            {cause}
          </p>
        ))}
      </div>
      <div className="task-actions">
        {selectedJob.failures > 0 && (
          <button
            className="button ghost"
            onClick={() => void onDownload(selectedJob.id, "failures")}
          >
            <Download size={15} aria-hidden="true" /> 失败清单
          </button>
        )}
        {selectedJob.anomalies > 0 && (
          <button
            className="button ghost"
            onClick={() => void onDownload(selectedJob.id, "anomalies")}
          >
            <Download size={15} aria-hidden="true" /> 异常 CSV
          </button>
        )}
        {selectedJob.failures > 0 && !jobActive && (
          <button
            className="button"
            onClick={() =>
              void runJobAction("rerun", () => onRerun(selectedJob.id))
            }
            disabled={busyAction !== null}
            aria-busy={busyAction === "rerun" || undefined}
          >
            {busyAction === "rerun" ? (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            ) : (
              <RotateCcw size={15} aria-hidden="true" />
            )}
            {busyAction === "rerun" ? "重跑中…" : "重跑失败域"}
          </button>
        )}
        {selectedJob.kind === "preview" &&
          selectedJob.mode !== "export" &&
          selectedJob.status === "done" &&
          selectedJob.failures === 0 && (
            <button
              className="button primary"
              onClick={() =>
                void runJobAction("execute", async () => {
                  await onExecutePreview(selectedJob.id);
                })
              }
              disabled={busyAction !== null}
              aria-busy={busyAction === "execute" || undefined}
            >
              {busyAction === "execute" ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <Play size={15} aria-hidden="true" />
              )}
              {busyAction === "execute" ? "正在提交执行…" : "执行此预览"}
            </button>
          )}
        {jobActive && (
          <button
            className="button danger"
            onClick={() =>
              void runJobAction("cancel", () => onCancel(selectedJob.id))
            }
            disabled={busyAction !== null}
            aria-busy={busyAction === "cancel" || undefined}
          >
            {busyAction === "cancel" && (
              <Loader2 size={15} className="spin" aria-hidden="true" />
            )}
            {busyAction === "cancel" ? "取消中…" : "取消任务"}
          </button>
        )}
      </div>
      {selectedJob.mode === "export" && (
        <div className="export-list">
          <div className="task-progress-head">
            <span>导出文件</span>
            <span className="muted">
              {exportQuery.data?.total ?? 0} 个
            </span>
          </div>
          {exportQuery.isFetching && (
            <p className="form-hint">正在读取导出文件…</p>
          )}
          {exportQuery.error && (
            <div className="error-inline">
              导出文件读取失败：{exportQuery.error.message}
            </div>
          )}
          {exportQuery.data?.items.map((item) => (
            <button
              key={item.index}
              className="export-row"
              onClick={() =>
                void downloadJobExport(selectedJob.id, item.index, item.zone)
              }
            >
              <span>{item.zone || `导出 ${item.index + 1}`}</span>
              <small title={item.path}>{item.path}</small>
              <Download size={14} />
            </button>
          ))}
          {!exportQuery.isFetching && exportQuery.data?.total === 0 && (
            <p className="form-hint">任务尚未产生导出文件。</p>
          )}
        </div>
      )}
      <div className="task-timeline-block">
        <div className="log-head">
          <span>执行时间线</span>
          <span className="muted">
            {logsQuery.isFetching ? (
              <span className="inline-loading">
                <Loader2 size={12} className="spin" /> 读取中
              </span>
            ) : (
              `${events.length} 个事件`
            )}
          </span>
        </div>
        {logsQuery.error ? (
          <p className="form-hint">
            日志读取失败：{logsQuery.error.message}
          </p>
        ) : events.length ? (
          <ol className="task-timeline">
            {events.map((event, index) => (
              <li
                className={`task-event ${event.level}`}
                key={`${event.ts}-${index}`}
              >
                <span className="task-event-icon">
                  <JobEventIcon level={event.level} />
                </span>
                <div className="task-event-body">
                  <div className="task-event-head">
                    <strong>{event.title}</strong>
                    <time>{formatEventTime(event.ts)}</time>
                    {event.account && (
                      <span className="step-chip">{event.account}</span>
                    )}
                    {event.zone && (
                      <span className="step-chip">{event.zone}</span>
                    )}
                  </div>
                  {event.detail && (
                    <p className="task-event-detail">{event.detail}</p>
                  )}
                  {Object.keys(event.meta).length > 0 && (
                    <div className="task-event-meta">
                      {Object.entries(event.meta)
                        .slice(0, 8)
                        .map(([key, value]) => (
                          <span key={key}>
                            <em>{key}</em>={value}
                          </span>
                        ))}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        ) : logsQuery.isLoading ? (
          <div
            className="task-timeline-skeleton"
            role="status"
            aria-label="正在读取执行事件"
          >
            {Array.from({ length: 2 }).map((_, index) => (
              <div
                className="task-event-skeleton"
                key={index}
                aria-hidden="true"
              >
                <span className="skeleton-line skeleton-dot" />
                <div className="task-event-skeleton-body">
                  <span className="skeleton-line skeleton-w-45" />
                  <span className="skeleton-line skeleton-w-70 skeleton-second" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="form-hint">
            暂无结构化事件；展开原始日志查看引擎输出。
          </p>
        )}
      </div>
      <details className="raw-log">
        <summary>
          原始日志（{logsQuery.data?.total ?? 0} 行，排障用）
        </summary>
        <pre>
          {logsQuery.error
            ? `日志读取失败：${logsQuery.error.message}`
            : logs.length
              ? logs.join("\n")
              : logsQuery.isLoading
                ? "正在读取日志…"
                : "暂无日志输出。"}
        </pre>
      </details>
    </div>
  );
}
