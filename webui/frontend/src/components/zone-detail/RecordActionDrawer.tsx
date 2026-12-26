import { X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ActionDraft, DnsRecord, RecordActionMode } from "../../types";
import { apiErrorText } from "../../shared/errors";
import { shortName } from "../../shared/names";
import { useJob, useJobResults } from "../../api/hooks";
import { ACTION_CARDS } from "../inspector/actionConfig";
import ActionForm from "../inspector/ActionForm";
import PreviewPanel from "../inspector/PreviewPanel";

type DrawerShellProps = {
  open: boolean;
  mode: RecordActionMode | null;
  account: string;
  zone: string;
  selectedRecords: DnsRecord[];
  onClose: () => void;
};

/**
 * 域名详情弹窗内右侧动作抽屉外壳：桌面推挤记录区，<=1024px 在弹窗正文内覆盖。
 */
export default function RecordActionDrawer({
  open,
  mode,
  session,
  account,
  zone,
  selectedRecords,
  selectedCount,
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
      className="zone-detail-action-drawer"
      id="zone-detail-action-drawer"
      role="region"
      aria-label="记录级批量动作抽屉"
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
  const submittingRef = useRef(false);
  const executingRef = useRef(false);
  const shellRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const card = ACTION_CARDS.find((item) => item.mode === mode);
  const title = card?.title ?? "记录级批量动作";
  const isDanger = card?.tone === "danger";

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

  async function handlePreview(draft: ActionDraft) {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const jobId = await onPreview(draft);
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
          aria-label="关闭动作抽屉（保留已选）"
          title="关闭（保留已选）"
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
        <div className="zd-drawer-selected">
          <span>
            已选 <strong>{selectedCount}</strong> 条
          </span>
          {selectedChips}
          {selectedRecords.length > 3 && (
            <span className="zd-drawer-chip">
              +{selectedRecords.length - 3}
            </span>
          )}
        </div>
        <span className="zd-drawer-scope-note">
          已选记录仅用于预填与核对；动作按当前域名匹配执行，先生成预览再确认。
        </span>
      </div>

      <div className="zd-drawer-scroll" ref={scrollRef}>
        <div hidden={previewOpen}>
          <ActionForm
            mode={mode}
            account={account}
            zone={zone}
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
