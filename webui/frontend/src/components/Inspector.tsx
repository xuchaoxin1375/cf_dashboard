import ActionForm from "./inspector/ActionForm";
import ActionPicker from "./inspector/ActionPicker";
import PreviewPanel from "./inspector/PreviewPanel";
import TaskPanel from "./inspector/TaskPanel";
import type { InspectorProps } from "./inspector/types";

export default function Inspector(props: InspectorProps) {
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
