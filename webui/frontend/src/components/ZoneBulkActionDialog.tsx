import { X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type {
  Account,
  ActionDraft,
  Attachments,
  DirectoryZone,
  RecordActionMode,
  RuntimeSettings,
  ZoneBulkScope,
} from "../types";
import { useJob, useJobResults } from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import { buildZoneBulkJobPayload } from "../shared/actions";
import { useDialogFocus } from "../shared/useDialogFocus";
import {
  buildZoneBulkTargets,
  zoneBulkDefaultScope,
  zoneBulkScopeDisabledReason,
  zoneBulkScopeLabel,
  zoneBulkScopeNote,
  zoneBulkScopeTargetText,
} from "../shared/zoneBulkTools";
import { isAllAccounts } from "../shared/zoneDirectory";
import { ACTION_CARDS } from "./inspector/actionConfig";
import ActionForm from "./inspector/ActionForm";
import PreviewPanel from "./inspector/PreviewPanel";

type ZoneBulkActionDialogProps = {
  mode: RecordActionMode;
  pageScope: string;
  selectedZones: DirectoryZone[];
  accounts: Account[];
  runtime: RuntimeSettings;
  attachments: Attachments;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onPreview: (payload: Record<string, unknown>) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onClose: () => void;
  onExecuted: () => void;
};

/** 域名管理页跨域名记录动作弹窗：作用域选择 → 表单 → 真实预览 → 执行。 */
export default function ZoneBulkActionDialog({
  mode,
  pageScope,
  selectedZones,
  accounts,
  runtime,
  attachments,
  onClearAttachment,
  onPreview,
  onExecutePreview,
  onClose,
  onExecuted,
}: ZoneBulkActionDialogProps) {
  const selectedCount = selectedZones.length;
  const selectedAccountCount = useMemo(
    () => new Set(selectedZones.map((zone) => zone.account)).size,
    [selectedZones],
  );
  const accountCount = accounts.length;
  const allAccountsPage = isAllAccounts(pageScope);
  const scopeInput = { selectedCount, pageScope, accountCount };
  const fullScopeInput = { ...scopeInput, selectedAccountCount };
  const [scope, setScope] = useState<ZoneBulkScope>(() =>
    zoneBulkDefaultScope(scopeInput),
  );
  const [previewJobId, setPreviewJobId] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewPage, setPreviewPage] = useState(1);
  const [submitting, setSubmitting] = useState(false);
  const [executing, setExecuting] = useState(false);
  const submittingRef = useRef(false);
  const executingRef = useRef(false);
  const previewFocusRef = useRef(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  const card = ACTION_CARDS.find((item) => item.mode === mode);
  const title = card?.title ?? "批量工具";
  const isDanger = card?.tone === "danger";
  const scopeLocked = previewOpen || submitting || executing;
  const hasAttachments = Boolean(attachments.whitelist || attachments.resume);

  const scopeLabel = zoneBulkScopeLabel(scope, fullScopeInput);
  const scopeTargetText = zoneBulkScopeTargetText(scope, fullScopeInput);
  const scopeNote = zoneBulkScopeNote(scope, fullScopeInput);
  const selectedAccountSuffix =
    selectedAccountCount > 1 ? `，跨 ${selectedAccountCount} 个账号` : "";
  const selectedButtonLabel =
    selectedCount > 0
      ? `已选域名（${selectedCount} 个${selectedAccountSuffix}）`
      : "已选域名（0 个）";

  const disabledReasons = (["selected", "account"] as ZoneBulkScope[])
    .map((option) => ({
      scope: option,
      label: option === "selected" ? "已选域名" : "当前账号全部域名",
      reason: zoneBulkScopeDisabledReason(option, scopeInput),
    }))
    .filter(
      (item): item is { scope: ZoneBulkScope; label: string; reason: string } =>
        Boolean(item.reason),
    );

  function requestClose() {
    if (submittingRef.current || executingRef.current) return;
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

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

  useEffect(() => {
    if (previewOpen) {
      scrollRef.current?.scrollTo({ top: 0 });
    }
  }, [previewOpen]);

  useEffect(() => {
    const root = dialogRef.current;
    if (!root) return;
    if (previewOpen) {
      previewFocusRef.current = true;
      const target =
        root.querySelector<HTMLElement>(".preview-panel .back-link") ??
        root.querySelector<HTMLElement>(".preview-panel button");
      target?.focus();
      return;
    }
    if (!previewFocusRef.current) return;
    previewFocusRef.current = false;
    const target =
      root.querySelector<HTMLElement>("[data-dialog-initial]") ??
      root.querySelector<HTMLElement>(
        '[data-zone-bulk-scroll] > div:not([hidden]) input, [data-zone-bulk-scroll] > div:not([hidden]) select, [data-zone-bulk-scroll] > div:not([hidden]) button',
      ) ??
      root.querySelector<HTMLElement>("#zone-bulk-action-title");
    target?.focus();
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

  function changeScope(next: ZoneBulkScope) {
    if (scopeLocked || next === scope) return;
    if (zoneBulkScopeDisabledReason(next, scopeInput)) return;
    setScope(next);
    setPreviewOpen(false);
    setPreviewJobId(null);
    setPreviewPage(1);
  }

  function handleClearAttachment(kind: "whitelist" | "resume") {
    const root = dialogRef.current;
    const target =
      root?.querySelector<HTMLElement>(
        '[data-zone-bulk-scope-option][aria-pressed="true"]',
      ) ?? root?.querySelector<HTMLElement>("[data-zone-bulk-close]");
    target?.focus();
    onClearAttachment(kind);
  }

  async function handlePreview(draft: ActionDraft) {
    if (submittingRef.current) return;
    const targets = buildZoneBulkTargets({
      scope,
      selectedZones,
      pageScope,
      accounts,
    });
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const jobId = await onPreview(
        buildZoneBulkJobPayload(draft, targets, { attachments, runtime }),
      );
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
    <div
      className="modal-backdrop remove-zones-backdrop"
      role="presentation"
      onClick={requestClose}
    >
      <div
        className="modal remove-zones-modal zone-bulk-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="zone-bulk-action-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
        data-zone-bulk-dialog
        data-zone-bulk-mode={mode}
        data-zone-bulk-scope={scope}
        data-zone-bulk-step={previewOpen ? "preview" : "form"}
        aria-busy={submitting || executing || undefined}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <span className="zone-bulk-eyebrow">ZONE BULK ACTION</span>
            <div className="zone-bulk-title-line">
              <h2
                id="zone-bulk-action-title"
                tabIndex={-1}
                data-dialog-initial={
                  mode === "delete_wildcard" ? "" : undefined
                }
              >
                {title}
              </h2>
              <span
                className={`status-pill zd-drawer-step ${
                  previewOpen ? "warning" : "muted"
                }`}
              >
                {previewOpen ? "2 / 2 预览确认" : "1 / 2 填写参数"}
              </span>
            </div>
            <p className="modal-subtitle">
              {scopeLabel} · 先预览后写入
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={submitting || executing}
            aria-label={
              submitting || executing
                ? "正在提交任务，暂不能关闭弹窗"
                : "关闭批量工具弹窗"
            }
            title={
              submitting || executing
                ? "正在提交任务，暂不能关闭弹窗"
                : "关闭"
            }
            data-zone-bulk-close
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="zone-bulk-scope">
          <div className="zone-bulk-scope-line">
            <span className="label">作用域</span>
            <strong>{scopeLabel}</strong>
            <span>
              页面账号范围：
              {allAccountsPage
                ? `全部账号（${accountCount} 个）`
                : pageScope || "未选择"}
            </span>
          </div>
          <div
            className="zd-scope-switch"
            role="group"
            aria-label="记录动作作用域"
          >
            <button
              type="button"
              className={`zd-scope-option ${
                scope === "selected" ? "active" : ""
              }`}
              aria-pressed={scope === "selected"}
              disabled={Boolean(
                zoneBulkScopeDisabledReason("selected", scopeInput),
              ) || scopeLocked}
              title={
                zoneBulkScopeDisabledReason("selected", scopeInput) ??
                undefined
              }
              data-zone-bulk-scope-option="selected"
              onClick={() => changeScope("selected")}
            >
              {selectedButtonLabel}
            </button>
            <button
              type="button"
              className={`zd-scope-option ${
                scope === "account" ? "active" : ""
              }`}
              aria-pressed={scope === "account"}
              disabled={Boolean(
                zoneBulkScopeDisabledReason("account", scopeInput),
              ) || scopeLocked}
              title={
                zoneBulkScopeDisabledReason("account", scopeInput) ??
                undefined
              }
              data-zone-bulk-scope-option="account"
              onClick={() => changeScope("account")}
            >
              当前账号全部域名
            </button>
            <button
              type="button"
              className={`zd-scope-option ${scope === "all" ? "active" : ""}`}
              aria-pressed={scope === "all"}
              disabled={Boolean(
                zoneBulkScopeDisabledReason("all", scopeInput),
              ) || scopeLocked}
              title={
                zoneBulkScopeDisabledReason("all", scopeInput) ?? undefined
              }
              data-zone-bulk-scope-option="all"
              onClick={() => changeScope("all")}
            >
              全部账号所有域名
            </button>
          </div>
          {disabledReasons.length > 0 && (
            <div className="zone-bulk-scope-reasons" data-zone-bulk-scope-reasons>
              {disabledReasons.map((item) => (
                <span
                  key={item.scope}
                  data-zone-bulk-scope-disabled={item.scope}
                >
                  {item.label}不可用：{item.reason}
                </span>
              ))}
            </div>
          )}
          {selectedCount > 0 && (
            <div className="zd-drawer-selected">
              <span>
                {scope === "selected" ? "已选域名" : "已选参考"}{" "}
                <strong>{selectedCount}</strong> 个
                {selectedAccountCount > 0
                  ? `（跨 ${selectedAccountCount} 个账号）`
                  : ""}
              </span>
              {selectedZones.slice(0, 3).map((zone) => (
                <span
                  className="zd-drawer-chip"
                  key={`${zone.account}:${zone.id || zone.name}`}
                  title={`${zone.account} / ${zone.name}`}
                >
                  {zone.account} / {zone.name}
                </span>
              ))}
              {selectedZones.length > 3 && (
                <span className="zd-drawer-chip">
                  +{selectedZones.length - 3}
                </span>
              )}
            </div>
          )}
          <span className="zd-drawer-scope-note" data-zone-bulk-scope-note>
            {scopeNote}
          </span>
          {hasAttachments && (
            <div className="zd-scope-attachments">
              <span>范围附件：</span>
              {attachments.whitelist && (
                <span className="zd-scope-chip">
                  白名单 {attachments.whitelist.count} 域
                  <button
                    type="button"
                    onClick={() => handleClearAttachment("whitelist")}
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
                    onClick={() => handleClearAttachment("resume")}
                    aria-label="移除重跑清单附件"
                  >
                    <X size={11} aria-hidden="true" />
                  </button>
                </span>
              )}
              <span className="zd-scope-attachments-note">
                与当前作用域取交集；只随下一次任务使用
              </span>
            </div>
          )}
        </div>

        <div
          className="zone-bulk-scroll modal-body"
          ref={scrollRef}
          data-zone-bulk-scroll
        >
          <div hidden={previewOpen}>
            <ActionForm
              mode={mode}
              account={allAccountsPage ? "全部账号" : pageScope}
              zone=""
              domainScope={{
                scope,
                label: zoneBulkScopeLabel("selected", fullScopeInput),
                pageAccount: pageScope,
                accountCount,
                selectedCount,
              }}
              selectedCount={selectedCount}
              selectedRecords={[]}
              submitting={submitting}
              onBack={requestClose}
              onPreview={(draft) => void handlePreview(draft)}
            />
          </div>
          {previewOpen && (
            <PreviewPanel
              rows={previewResults.data?.rows ?? []}
              offerCount={previewTotal}
              zone=""
              scopeLabel={scopeTargetText}
              showZoneContext
              jobId={previewJobId}
              job={previewJob}
              loading={previewJobQuery.isPending || previewResults.isFetching}
              error={previewError}
              executing={executing}
              page={previewPage}
              pages={previewPages}
              onPage={setPreviewPage}
              onBack={() => {
                if (!executingRef.current) setPreviewOpen(false);
              }}
              onExecute={() => void handleExecute()}
              danger={isDanger}
            />
          )}
        </div>
      </div>
    </div>
  );
}
