import { X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type {
  ActionDraft,
  Attachments,
  DnsRecord,
  RecordActionMode,
  RecordActionScope,
} from "../../types";
import { apiErrorText } from "../../shared/errors";
import { shortName } from "../../shared/names";
import { useJob, useJobResults } from "../../api/hooks";
import { ReasonTooltipButton } from "../table/ReasonTooltipButton";
import { ACTION_CARDS } from "../inspector/actionConfig";
import ActionForm from "../inspector/ActionForm";
import PreviewPanel from "../inspector/PreviewPanel";

const MAX_RECORD_JOB_IDS = 500;

type DrawerShellProps = {
  open: boolean;
  mode: RecordActionMode | null;
  account: string;
  zone: string;
  selectedRecords: DnsRecord[];
  attachments: Attachments;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onClose: () => void;
};

/**
 * 域名详情页内右侧动作面板外壳：桌面推挤记录区，<=1024px 在记录区内覆盖。
 */
export default function RecordActionDrawer({
  open,
  mode,
  session,
  account,
  zone,
  selectedRecords,
  selectedCount,
  attachments,
  onClearAttachment,
  onClose,
  onPreview,
  onExecutePreview,
  onExecuted,
}: DrawerShellProps & {
  session: number;
  selectedCount: number;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onExecuted: () => void;
}) {
  return (
    <aside
      className={`zone-detail-action-drawer ${open ? "is-open" : ""}`}
      id="zone-detail-action-drawer"
      role="region"
      aria-label="记录批量动作面板"
      aria-hidden={!open || undefined}
    >
      {open && mode ? (
        <DrawerContent
          key={session}
          mode={mode}
          account={account}
          zone={zone}
          selectedRecords={selectedRecords}
          selectedCount={selectedCount}
          attachments={attachments}
          onClearAttachment={onClearAttachment}
          onClose={onClose}
          onPreview={onPreview}
          onExecutePreview={onExecutePreview}
          onExecuted={onExecuted}
        />
      ) : null}
    </aside>
  );
}

function DrawerContent({
  mode,
  account,
  zone,
  selectedRecords,
  selectedCount,
  attachments,
  onClearAttachment,
  onClose,
  onPreview,
  onExecutePreview,
  onExecuted,
}: Omit<DrawerShellProps, "open" | "mode"> & {
  mode: RecordActionMode;
  selectedCount: number;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onExecuted: () => void;
}) {
  const [previewJobId, setPreviewJobId] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewPage, setPreviewPage] = useState(1);
  const [submitting, setSubmitting] = useState(false);
  const [executing, setExecuting] = useState(false);
  const [scope, setScope] = useState<RecordActionScope>(
    selectedCount > 0 && selectedCount <= MAX_RECORD_JOB_IDS
      ? "selected"
      : "zone",
  );
  const selectedLimitReason =
    selectedCount > MAX_RECORD_JOB_IDS
      ? `已选 ${selectedCount} 条超过单次批量任务上限 ${MAX_RECORD_JOB_IDS} 条；请缩小选择范围，或改用“当前域名全部记录”。`
      : null;
  const submittingRef = useRef(false);
  const executingRef = useRef(false);
  const shellRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const card = ACTION_CARDS.find((item) => item.mode === mode);
  const title = card?.title ?? "记录批量动作";
  const isDanger = card?.tone === "danger";
  const scopeLocked = previewOpen || submitting || executing;
  const hasAttachments = Boolean(attachments.whitelist || attachments.resume);

  const previewJobQuery = useJob(
    previewJobId,
    previewOpen && Boolean(previewJobId),
  );
  const previewJob = previewJobQuery.data ?? null;
  const previewReady = Boolean(
    previewJob && !["pending", "running"].includes(previewJob.status),
  );
  const previewResults = useJobResults(
    previewJobId,
    previewPage,
    50,
    previewOpen && previewReady,
    previewJob?.mode ?? mode,
  );
  const previewTotal = previewResults.data?.total ?? 0;
  const previewPages = Math.max(1, Math.ceil(previewTotal / 50));

  const selectedChips = useMemo(
    () =>
      selectedRecords.slice(0, 3).map((record) => (
        <span
          className="zd-drawer-chip"
          key={record.id}
          title={`${record.name} ${record.type}`}
        >
          {shortName(record.name, zone)} {record.type}
        </span>
      )),
    [selectedRecords, zone],
  );

  useEffect(() => {
    const root = shellRef.current;
    const initial =
      root?.querySelector<HTMLElement>("[data-dialog-initial]") ??
      root?.querySelector<HTMLElement>("#zone-detail-action-title");
    initial?.focus();
  }, []);

  useEffect(() => {
    if (previewOpen) {
      scrollRef.current?.scrollTo({ top: 0 });
    }
  }, [previewOpen]);

  useEffect(() => {
    if (!previewJobId || !previewJob || previewPage <= 1) return;
    if (!["pending", "running"].includes(previewJob.status)) {
      const pages = Math.max(
        1,
        Math.ceil((previewResults.data?.total ?? 0) / 50),
      );
      if (previewPage > pages) setPreviewPage(pages);
    }
  }, [previewJob, previewJobId, previewPage, previewResults.data?.total]);

  function changeScope(next: RecordActionScope) {
    if (scopeLocked || next === scope) return;
    if (next === "selected" && selectedCount === 0) return;
    if (next === "selected" && selectedCount > MAX_RECORD_JOB_IDS) return;
    setScope(next);
    setPreviewOpen(false);
    setPreviewJobId(null);
    setPreviewPage(1);
  }

  async function handlePreview(draft: ActionDraft) {
    if (submittingRef.current) return;
    if (scope === "selected" && selectedRecords.length > MAX_RECORD_JOB_IDS) {
      return;
    }
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const jobId = await onPreview({
        ...draft,
        scope,
        recordIds:
          scope === "selected"
            ? selectedRecords.map((record) => record.id)
            : undefined,
      });
      if (!jobId) return;
      setPreviewJobId(jobId);
      setPreviewPage(1);
      setPreviewOpen(true);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  async function handleExecute() {
    if (!previewJobId || executingRef.current) return;
    executingRef.current = true;
    setExecuting(true);
    try {
      const ok = await onExecutePreview(previewJobId);
      if (ok) onExecuted();
    } finally {
      executingRef.current = false;
      setExecuting(false);
    }
  }

  const previewError = previewJobQuery.error
    ? apiErrorText(previewJobQuery.error)
    : previewResults.error
      ? apiErrorText(previewResults.error)
      : null;

  return (
    <div className="zd-drawer-shell" ref={shellRef}>
      <header className="zd-drawer-head">
        <div className="zd-drawer-head-copy">
          <span className="zd-drawer-eyebrow">RECORD ACTION</span>
          <span className="zd-drawer-title-line">
            <h3 id="zone-detail-action-title" tabIndex={-1}>
              {title}
            </h3>
            <span
              className={`status-pill zd-drawer-step ${
                previewOpen ? "warning" : "muted"
              }`}
            >
              {previewOpen ? "2 / 2 预览确认" : "1 / 2 填写参数"}
            </span>
          </span>
          <p className="zd-drawer-subtitle">
            {account} / {zone} · 先预览后写入
          </p>
        </div>
        <button
          type="button"
          className="icon-button"
          onClick={onClose}
          aria-label="关闭动作面板"
          title="关闭"
          data-action-drawer-close
        >
          <X size={18} aria-hidden="true" />
        </button>
      </header>

      <div className="zd-drawer-scope">
        <div className="zd-drawer-scope-line">
          <span className="label">作用域</span>
          <strong>
            {account} / {zone}
          </strong>
        </div>
        <div
          className="zd-scope-switch"
          role="group"
          aria-label="动作作用域"
        >
          <ReasonTooltipButton
            type="button"
            className={`zd-scope-option ${
              scope === "selected" ? "active" : ""
            }`}
            aria-pressed={scope === "selected"}
            disabled={
              selectedCount === 0 ||
              selectedCount > MAX_RECORD_JOB_IDS ||
              scopeLocked
            }
            disabledReason={
              selectedCount === 0
                ? "未勾选记录，无法使用已选作用域"
                : selectedLimitReason ??
                  (scopeLocked ? "预览或提交中，请先返回修改" : null)
            }
            onClick={() => changeScope("selected")}
          >
            已选记录（{selectedCount} 条）
          </ReasonTooltipButton>
          <button
            type="button"
            className={`zd-scope-option ${scope === "zone" ? "active" : ""}`}
            aria-pressed={scope === "zone"}
            disabled={scopeLocked}
            onClick={() => changeScope("zone")}
          >
            当前域名全部记录
          </button>
        </div>
        {selectedCount > 0 && (
          <div className="zd-drawer-selected">
            <span>
              {scope === "selected" ? "已选记录" : "已选参考"}{" "}
              <strong>{selectedCount}</strong> 条
            </span>
            {selectedChips}
            {selectedRecords.length > 3 && (
              <span className="zd-drawer-chip">
                +{selectedRecords.length - 3}
              </span>
            )}
          </div>
        )}
        <span className="zd-drawer-scope-note">
          {scope === "selected"
            ? `仅处理已选 ${selectedCount} 条记录；按动作条件筛选，不匹配的已选记录会跳过。先生成预览再确认。`
            : selectedLimitReason
              ? `${selectedLimitReason} 当前按当前域名全部记录匹配；先生成预览再确认。`
              : selectedCount > 0
                ? "按当前域名全部记录匹配；已选记录仅用于预填与核对，不限制执行范围。先生成预览再确认。"
                : "按当前域名全部记录匹配；先生成预览再确认。"}
        </span>
        {hasAttachments && (
          <div className="zd-scope-attachments">
            <span>范围附件：</span>
            {attachments.whitelist && (
              <span className="zd-scope-chip">
                白名单 {attachments.whitelist.count} 域
                <button
                  type="button"
                  onClick={() => onClearAttachment("whitelist")}
                  aria-label="移除白名单附件"
                >
                  <X size={11} aria-hidden="true" />
                </button>
              </span>
            )}
            {attachments.resume && (
              <span className="zd-scope-chip">
                重跑清单 {attachments.resume.rows} 行
                <button
                  type="button"
                  onClick={() => onClearAttachment("resume")}
                  aria-label="移除重跑清单附件"
                >
                  <X size={11} aria-hidden="true" />
                </button>
              </span>
            )}
            <span className="zd-scope-attachments-note">
              只随下一次任务使用
            </span>
          </div>
        )}
      </div>

      <div className="zd-drawer-scroll" ref={scrollRef}>
        <div hidden={previewOpen}>
          <ActionForm
            mode={mode}
            account={account}
            zone={zone}
            scope={scope}
            selectedCount={selectedCount}
            selectedRecords={selectedRecords}
            submitting={submitting}
            onBack={onClose}
            onPreview={(draft) => void handlePreview(draft)}
          />
        </div>
        {previewOpen && (
          <PreviewPanel
            rows={previewResults.data?.rows ?? []}
            offerCount={previewTotal}
            zone={zone}
            jobId={previewJobId}
            job={previewJob}
            loading={previewJobQuery.isPending || previewResults.isFetching}
            error={previewError}
            executing={executing}
            page={previewPage}
            pages={previewPages}
            onPage={setPreviewPage}
            onBack={() => setPreviewOpen(false)}
            onExecute={() => void handleExecute()}
            danger={isDanger}
          />
        )}
      </div>
    </div>
  );
}
