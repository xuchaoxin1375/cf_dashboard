import { Layers, ListChecks, Loader2, Trash2, X } from "lucide-react";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import type {
  ActionDraft,
  ActionMode,
  Attachments,
  DnsRecord,
  InspectorTab,
  Job,
  RecordCreateValues,
  RecordFilters,
  RecordPatchValues,
} from "../types";
import { useJob, useJobResults } from "../api/hooks";
import ScopeBar from "../components/ScopeBar";
import RecordsTable from "../components/RecordsTable";
import Inspector from "../components/Inspector";
import OperationsDrawer from "../components/OperationsDrawer";
import {
  AddRecordDialog,
  RecordEditDialog,
} from "../components/RecordDialogs";
import BulkContentDialog from "./workspace/BulkContentDialog";
import BulkDeleteDialog from "./workspace/BulkDeleteDialog";

type Props = {
  account: string;
  zone: string;
  zoneStatus?: string;
  records: DnsRecord[];
  total: number;
  page: number;
  perPage: number;
  recordsMode: "local" | "server";
  loading: boolean;
  fetching: boolean;
  recordsError: string | null;
  filters: RecordFilters;
  selectedIds: Set<string>;
  selectedRecords: DnsRecord[];
  selectedJob: Job | null;
  jobs: Job[];
  jobsLoading: boolean;
  jobsError: string | null;
  inspectorTab: InspectorTab;
  attachments: Attachments;
  defaultBackupDir: string;
  defaultExportDir: string;
  refreshing: boolean;
  drawerOpen: boolean;
  onDrawerOpen: (tab?: InspectorTab) => void;
  onDrawerClose: () => void;
  onTab: (tab: InspectorTab) => void;
  onToggleRecord: (record: DnsRecord) => void;
  onToggleAll: (items: DnsRecord[]) => void;
  onClearSelection: () => void;
  onFilters: (patch: Partial<RecordFilters>) => void;
  onPage: (page: number) => void;
  onRetryRecords: () => void;
  onRetryJobs: () => void;
  onSelectJob: (job: Job | null) => void;
  onRefresh: () => void;
  onAddZone: () => void;
  onManageZones: () => void;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onRerun: (jobId: string) => Promise<void>;
  onCancel: (jobId: string) => Promise<void>;
  onDownload: (jobId: string, kind: "failures" | "anomalies") => Promise<void>;
  onBulkProxy: (proxied: boolean) => Promise<void>;
  onBulkDelete: (ids: string[]) => Promise<boolean>;
  onBulkContent: (ids: string[], content: string) => Promise<boolean>;
  onSaveRecord: (
    recordId: string,
    patch: RecordPatchValues,
  ) => Promise<boolean>;
  onCreateRecord: (values: RecordCreateValues) => Promise<boolean>;
  onExportRecords: () => void;
  onClearAttachment: (kind: "whitelist" | "resume") => void;
  onNotify: (message: string) => void;
};

export default function Workspace(props: Props) {
  const {
    account,
    zone,
    zoneStatus,
    records,
    total,
    page,
    perPage,
    recordsMode,
    loading,
    fetching,
    recordsError,
    filters,
    selectedIds,
    selectedRecords,
    selectedJob,
    jobs,
    jobsLoading,
    jobsError,
    inspectorTab,
    attachments,
    defaultBackupDir,
    defaultExportDir,
    refreshing,
    drawerOpen,
    onDrawerOpen,
    onDrawerClose,
    onTab,
    onToggleRecord,
    onToggleAll,
    onClearSelection,
    onFilters,
    onPage,
    onRetryRecords,
    onRetryJobs,
    onSelectJob,
    onRefresh,
    onAddZone,
    onManageZones,
    onPreview,
    onExecutePreview,
    onRerun,
    onCancel,
    onDownload,
    onBulkProxy,
    onBulkDelete,
    onBulkContent,
    onSaveRecord,
    onCreateRecord,
    onExportRecords,
    onClearAttachment,
    onNotify,
  } = props;

  const [actionMode, setActionMode] = useState<ActionMode | null>(null);
  const [editingRecord, setEditingRecord] = useState<DnsRecord | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewJobId, setPreviewJobId] = useState<string | null>(null);
  const [previewPage, setPreviewPage] = useState(1);
  const [submitting, setSubmitting] = useState(false);
  const [bulkContentOpen, setBulkContentOpen] = useState(false);
  const [bulkContentRecords, setBulkContentRecords] = useState<DnsRecord[]>(
    [],
  );
  const [deletingRecords, setDeletingRecords] = useState<DnsRecord[] | null>(
    null,
  );
  const [bulkProxyBusy, setBulkProxyBusy] = useState<
    "proxied" | "dnsonly" | null
  >(null);
  const [executingPreview, setExecutingPreview] = useState(false);
  const submittingRef = useRef(false);

  const previewJobQuery = useJob(previewJobId, drawerOpen);
  const previewJob = previewJobQuery.data ?? null;
  const previewReady = Boolean(
    previewJob && !["pending", "running"].includes(previewJob.status),
  );
  const previewResults = useJobResults(
    previewJobId,
    previewPage,
    50,
    previewReady && drawerOpen,
    previewJob?.mode ?? "",
  );

  useEffect(() => {
    setEditingRecord(null);
    setAddOpen(false);
    setPreviewOpen(false);
    setPreviewJobId(null);
    setActionMode(null);
    setBulkContentOpen(false);
    setBulkContentRecords([]);
    setDeletingRecords(null);
    setBulkProxyBusy(null);
    setExecutingPreview(false);
  }, [zone]);

  useEffect(() => {
    if (!previewJobId || !previewJob) return;
    if (
      !["pending", "running"].includes(previewJob.status) &&
      previewPage > 1
    ) {
      const pages = Math.max(
        1,
        Math.ceil((previewResults.data?.total ?? 0) / 50),
      );
      if (previewPage > pages) setPreviewPage(pages);
    }
  }, [previewJob, previewJobId, previewPage, previewResults.data?.total]);

  function startAction(mode: ActionMode) {
    setActionMode(mode);
    setPreviewOpen(false);
    setPreviewJobId(null);
    setEditingRecord(null);
    onTab("action");
    onDrawerOpen("action");
  }

  function openBatchPanel() {
    onTab("action");
    onDrawerOpen("action");
  }

  function openAddDialog() {
    // 新增在弹窗里直接写 Cloudflare；需要先预览时走右侧批量抽屉的添加动作。
    setAddOpen(true);
    setEditingRecord(null);
    setActionMode(null);
  }

  function openBulkContentDialog() {
    if (!selectedRecords.length) return;
    setBulkContentRecords(selectedRecords);
    setBulkContentOpen(true);
  }

  function openRecordEditor(record: DnsRecord) {
    setEditingRecord(record);
    setPreviewOpen(false);
    setPreviewJobId(null);
    setActionMode(null);
    onTab("action");
  }

  async function handlePreview(draft: ActionDraft): Promise<boolean> {
    if (submittingRef.current) return false;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const jobId = await onPreview(draft);
      if (!jobId) return false;
      setPreviewJobId(jobId);
      setPreviewPage(1);
      setPreviewOpen(true);
      onTab("action");
      onDrawerOpen("action");
      return true;
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  async function execute() {
    if (!previewJobId) {
      onNotify("预览任务尚未就绪");
      return;
    }
    if (executingPreview) return;
    setExecutingPreview(true);
    try {
      const ok = await onExecutePreview(previewJobId);
      if (!ok) return;
      setPreviewOpen(false);
      setActionMode(null);
      setPreviewJobId(null);
      onClearSelection();
    } finally {
      setExecutingPreview(false);
    }
  }

  async function runBulkProxy(proxied: boolean) {
    if (bulkProxyBusy) return;
    setBulkProxyBusy(proxied ? "proxied" : "dnsonly");
    try {
      await onBulkProxy(proxied);
    } finally {
      setBulkProxyBusy(null);
    }
  }

  function closePreview() {
    setPreviewOpen(false);
    setPreviewJobId(null);
  }

  const drawerModalOpen = Boolean(
    editingRecord || addOpen || bulkContentOpen || deletingRecords,
  );
  const runningJobs = jobs.filter(
    (job) => job.status === "running" || job.status === "pending",
  ).length;
  const deleting = deletingRecords;
  const [stickyFooterHeight, setStickyFooterHeight] = useState(0);
  const workspaceStyle = {
    "--sticky-footer-height": `${stickyFooterHeight}px`,
  } as CSSProperties;

  return (
    <>
      <div className="workspace" style={workspaceStyle}>
        <div className="workspace-main">
          <ScopeBar
            account={account}
            zone={zone}
            zoneStatus={zoneStatus}
            recordCount={total}
            selectedCount={selectedIds.size}
            refreshing={refreshing}
            mode={recordsMode}
            attachments={attachments}
            onRefresh={onRefresh}
            onAdd={openAddDialog}
            onAddZone={onAddZone}
            onManageZones={onManageZones}
            onBatch={openBatchPanel}
            onClearAttachment={onClearAttachment}
          />
          {loading && <div className="data-banner subtle">正在读取记录…</div>}
          <RecordsTable
            key={zone}
            zone={zone}
            records={records}
            total={total}
            page={page}
            perPage={perPage}
            loading={loading}
            fetching={fetching}
            error={recordsError}
            filters={filters}
            selectedIds={selectedIds}
            onFilters={onFilters}
            onPage={onPage}
            onToggle={onToggleRecord}
            onToggleAll={onToggleAll}
            onEdit={openRecordEditor}
            onDelete={(record) => setDeletingRecords([record])}
            onExport={onExportRecords}
            onRetry={onRetryRecords}
            onStickyFooterHeight={setStickyFooterHeight}
          />
          {selectedIds.size > 0 && (
            <div
              className="bulk-bar"
              role="toolbar"
              aria-label="批量操作"
              aria-busy={bulkProxyBusy !== null || undefined}
            >
              <span className="bulk-count">已选 {selectedIds.size} 条</span>
              <span className="bulk-divider" />
              <button
                type="button"
                className="button ghost"
                onClick={openBatchPanel}
              >
                <ListChecks size={15} aria-hidden="true" />
                批量面板
              </button>
              <button
                type="button"
                className="button ghost bulk-extra"
                onClick={openBulkContentDialog}
                disabled={bulkProxyBusy !== null}
              >
                <Layers size={15} aria-hidden="true" />
                改选中内容
              </button>
              <button
                type="button"
                className="button ghost bulk-extra"
                onClick={() => startAction("update")}
                disabled={bulkProxyBusy !== null}
              >
                按域名批量
              </button>
              <button
                type="button"
                className="button ghost bulk-extra"
                onClick={() => void runBulkProxy(true)}
                disabled={bulkProxyBusy !== null}
                aria-busy={bulkProxyBusy === "proxied" || undefined}
              >
                {bulkProxyBusy === "proxied" ? (
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                ) : null}
                {bulkProxyBusy === "proxied" ? "设置中…" : "设为已代理"}
              </button>
              <button
                type="button"
                className="button ghost bulk-extra"
                onClick={() => void runBulkProxy(false)}
                disabled={bulkProxyBusy !== null}
                aria-busy={bulkProxyBusy === "dnsonly" || undefined}
              >
                {bulkProxyBusy === "dnsonly" ? (
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                ) : null}
                {bulkProxyBusy === "dnsonly" ? "设置中…" : "设为仅 DNS"}
              </button>
              <button
                type="button"
                className="button ghost danger-text"
                onClick={() => setDeletingRecords(selectedRecords)}
                disabled={bulkProxyBusy !== null}
              >
                <Trash2 size={15} aria-hidden="true" />
                删除
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={onClearSelection}
              >
                <X size={15} aria-hidden="true" />
                清除
              </button>
            </div>
          )}
        </div>
      </div>

      <OperationsDrawer
        open={drawerOpen}
        tab={inspectorTab}
        onTab={onTab}
        onClose={onDrawerClose}
        modalOpen={drawerModalOpen}
        account={account}
        zone={zone}
        selectedCount={selectedIds.size}
        runningJobs={runningJobs}
      >
        <Inspector
          tab={inspectorTab}
          visible={drawerOpen}
          account={account}
          zone={zone}
          selectedRecords={selectedRecords}
          selectedCount={selectedIds.size}
          onBulkContentOpen={openBulkContentDialog}
          onBulkDeleteOpen={() => setDeletingRecords(selectedRecords)}
          onClearSelection={onClearSelection}
          actionMode={actionMode}
          onActionMode={(mode) => {
            setActionMode(mode);
            setPreviewOpen(false);
            setPreviewJobId(null);
            setEditingRecord(null);
          }}
          previewOpen={previewOpen}
          previewRows={previewResults.data?.rows ?? []}
          previewTotal={previewResults.data?.total ?? 0}
          previewPage={previewPage}
          previewPages={Math.max(
            1,
            Math.ceil((previewResults.data?.total ?? 0) / 50),
          )}
          previewLoading={
            previewJobQuery.isLoading || previewResults.isFetching
          }
          previewJobId={previewJobId}
          previewJob={previewJob}
          previewError={
            previewJobQuery.error
              ? previewJobQuery.error instanceof Error
                ? previewJobQuery.error.message
                : String(previewJobQuery.error)
              : null
          }
          previewExecuting={executingPreview}
          submitting={submitting}
          defaultBackupDir={defaultBackupDir}
          defaultExportDir={defaultExportDir}
          onPreview={handlePreview}
          onPreviewPage={setPreviewPage}
          onBack={closePreview}
          onExecute={execute}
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
      </OperationsDrawer>

      {editingRecord && (
        <RecordEditDialog
          record={editingRecord}
          zone={zone}
          onClose={() => setEditingRecord(null)}
          onSave={onSaveRecord}
        />
      )}

      {addOpen && (
        <AddRecordDialog
          zone={zone}
          onClose={() => setAddOpen(false)}
          onSave={onCreateRecord}
        />
      )}

      {bulkContentOpen && (
        <BulkContentDialog
          records={bulkContentRecords}
          zone={zone}
          onCancel={() => {
            setBulkContentOpen(false);
            setBulkContentRecords([]);
          }}
          onConfirm={(content) =>
            onBulkContent(
              bulkContentRecords.map((record) => record.id),
              content,
            )
          }
        />
      )}

      {deleting && (
        <BulkDeleteDialog
          records={deleting}
          zone={zone}
          onCancel={() => setDeletingRecords(null)}
          onConfirm={() => onBulkDelete(deleting.map((record) => record.id))}
        />
      )}
    </>
  );
}
