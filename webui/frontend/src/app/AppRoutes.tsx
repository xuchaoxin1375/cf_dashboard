import { lazy, Suspense } from "react";
import { LoaderCircle } from "lucide-react";
import { Route, Routes, Navigate, useNavigate } from "react-router-dom";
import type { Dispatch, SetStateAction } from "react";
import type {
  Account,
  ActionDraft,
  Attachments,
  DnsRecord,
  InspectorTab,
  Job,
  RecordCreateValues,
  RecordFilters,
  RecordPatchValues,
  RuntimeSettings,
} from "../types";
import type { ApiMeta } from "../types";

const Workspace = lazy(() => import("../pages/Workspace"));
const ZonesPage = lazy(() => import("../pages/ZonesPage"));
const SiteProbesPage = lazy(() => import("../pages/SiteProbesPage"));
const SettingsPage = lazy(() => import("../pages/SettingsPage"));
const Advanced = lazy(() => import("../pages/Advanced"));

type QueryFlag = {
  isPending: boolean;
  isFetching: boolean;
  refetch: () => unknown;
};

type Props = {
  account: string;
  zone: string;
  zoneStatus: string | undefined;
  accounts: Account[];
  runtime: RuntimeSettings;
  recordPage: {
    items: DnsRecord[];
    total: number;
    page: number;
    perPage: number;
  };
  recordsMode: "local" | "server";
  workspaceActive: boolean;
  bootstrapQuery: QueryFlag;
  serverRecordsQuery: QueryFlag;
  zonesQuery: QueryFlag;
  bootstrapPage: DnsRecord[];
  recordsError: string | null;
  filters: RecordFilters;
  selectedIds: Set<string>;
  selectedRecords: DnsRecord[];
  selectedJob: Job | null;
  jobs: Job[];
  jobsQuery: QueryFlag;
  jobsError: string | null;
  inspectorTab: InspectorTab;
  attachments: Attachments;
  metaQuery: { data?: ApiMeta | null };
  drawerOpen: boolean;
  setSelectedJobId: Dispatch<SetStateAction<string | null>>;
  setInspectorTab: Dispatch<SetStateAction<InspectorTab>>;
  setDrawerOpen: Dispatch<SetStateAction<boolean>>;
  setAttachments: Dispatch<SetStateAction<Attachments>>;
  setRuntime: Dispatch<SetStateAction<RuntimeSettings>>;
  openDrawer: (tab?: InspectorTab) => void;
  closeDrawer: () => void;
  toggleRecord: (record: DnsRecord) => void;
  toggleAll: (items: DnsRecord[]) => void;
  clearSelection: () => void;
  updateFilters: (patch: Partial<RecordFilters>) => void;
  handleRefresh: () => Promise<void>;
  openAddZones: () => void;
  openScope: (account: string, zone: string) => void;
  openJob: (jobId: string) => void;
  notify: (message: string) => void;
  handlePreview: (draft: ActionDraft) => Promise<string | null>;
  handleExecutePreview: (jobId: string) => Promise<boolean>;
  handleRerun: (jobId: string) => Promise<void>;
  handleCancel: (jobId: string) => Promise<void>;
  handleDownload: (
    jobId: string,
    kind: "failures" | "anomalies",
  ) => Promise<void>;
  handleBulkProxy: (proxied: boolean) => Promise<void>;
  handleBulkDelete: (ids: string[]) => Promise<boolean>;
  handleBulkContent: (ids: string[], content: string) => Promise<boolean>;
  handleSaveRecord: (
    recordId: string,
    patch: RecordPatchValues,
  ) => Promise<boolean>;
  handleCreateRecord: (values: RecordCreateValues) => Promise<boolean>;
  handleExportRecords: () => void;
};

function RouteFallback() {
  return (
    <div className="page-fallback" role="status" aria-live="polite">
      <LoaderCircle className="spin" size={18} aria-hidden="true" />
      正在加载页面…
    </div>
  );
}

export default function AppRoutes({
  account,
  zone,
  zoneStatus,
  accounts,
  runtime,
  recordPage,
  recordsMode,
  workspaceActive,
  bootstrapQuery,
  serverRecordsQuery,
  zonesQuery,
  bootstrapPage,
  recordsError,
  filters,
  selectedIds,
  selectedRecords,
  selectedJob,
  jobs,
  jobsQuery,
  jobsError,
  inspectorTab,
  attachments,
  metaQuery,
  drawerOpen,
  setSelectedJobId,
  setInspectorTab,
  setDrawerOpen,
  setAttachments,
  setRuntime,
  openDrawer,
  closeDrawer,
  toggleRecord,
  toggleAll,
  clearSelection,
  updateFilters,
  handleRefresh,
  openAddZones,
  openScope,
  openJob,
  notify,
  handlePreview,
  handleExecutePreview,
  handleRerun,
  handleCancel,
  handleDownload,
  handleBulkProxy,
  handleBulkDelete,
  handleBulkContent,
  handleSaveRecord,
  handleCreateRecord,
  handleExportRecords,
}: Props) {
  const navigate = useNavigate();
  return (
<Suspense fallback={<RouteFallback />}>
          <Routes>
          <Route
            path="/"
            element={
              <Workspace
                account={account}
                zone={zone}
                zoneStatus={zoneStatus}
                records={recordPage.items}
                total={recordPage.total}
                page={recordPage.page}
                perPage={recordPage.perPage}
                recordsMode={recordsMode}
                loading={
                  workspaceActive &&
                  Boolean(account && zone) &&
                  (bootstrapQuery.isPending ||
                    (recordsMode === "server" &&
                      serverRecordsQuery.isPending &&
                      bootstrapPage.length === 0))
                }
                fetching={
                  bootstrapQuery.isFetching || serverRecordsQuery.isFetching
                }
                recordsError={recordsError}
                filters={filters}
                selectedIds={selectedIds}
                selectedRecords={selectedRecords}
                selectedJob={selectedJob}
                jobs={jobs}
                jobsLoading={jobsQuery.isPending}
                jobsError={jobsError}
                inspectorTab={inspectorTab}
                attachments={attachments}
                defaultBackupDir={metaQuery.data?.dirs.backup_dir ?? ""}
                defaultExportDir={metaQuery.data?.dirs.export_dir ?? ""}
                refreshing={
                  bootstrapQuery.isFetching ||
                  serverRecordsQuery.isFetching ||
                  zonesQuery.isFetching
                }
                drawerOpen={drawerOpen}
                onDrawerOpen={openDrawer}
                onDrawerClose={closeDrawer}
                onTab={setInspectorTab}
                onToggleRecord={toggleRecord}
                onToggleAll={toggleAll}
                onClearSelection={clearSelection}
                onFilters={updateFilters}
                onPage={(page) => updateFilters({ page })}
                onRetryRecords={() => {
                  void bootstrapQuery.refetch();
                  if (recordsMode === "server") {
                    void serverRecordsQuery.refetch();
                  }
                }}
                onRetryJobs={() => void jobsQuery.refetch()}
                onSelectJob={(job) => {
                  setSelectedJobId(job?.id ?? null);
                  setInspectorTab("tasks");
                  setDrawerOpen(true);
                }}
                onRefresh={handleRefresh}
                onAddZone={openAddZones}
                onManageZones={() => navigate("/zones")}
                onPreview={handlePreview}
                onExecutePreview={handleExecutePreview}
                onRerun={handleRerun}
                onCancel={handleCancel}
                onDownload={handleDownload}
                onBulkProxy={handleBulkProxy}
                onBulkDelete={handleBulkDelete}
                onBulkContent={handleBulkContent}
                onSaveRecord={handleSaveRecord}
                onCreateRecord={handleCreateRecord}
                onExportRecords={handleExportRecords}
                onClearAttachment={(kind) =>
                  setAttachments((current) => ({
                    ...current,
                    [kind]: null,
                  }))
                }
                onNotify={notify}
              />
            }
          />
          <Route
            path="/zones"
            element={
              <ZonesPage
                account={account}
                runtime={runtime}
                onOpenZone={openScope}
                onAddZone={openAddZones}
                onNotify={notify}
              />
            }
          />
          <Route
            path="/probes"
            element={<SiteProbesPage onNotify={notify} />}
          />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/advanced/find" element={<Navigate to="/zones" replace />} />
          <Route
            path="/advanced/:section?"
            element={
              <Advanced
                accounts={accounts}
                account={account}
                zone={zone}
                attachments={attachments}
                runtime={runtime}
                onOpenScope={openScope}
                onOpenJob={openJob}
                onAttachmentChange={(kind, value) =>
                  setAttachments((current) => ({
                    ...current,
                    [kind]: value,
                  }))
                }
                onRuntimeChange={setRuntime}
                onNotify={notify}
              />
            }
          />
        </Routes>
        </Suspense>
  );
}
