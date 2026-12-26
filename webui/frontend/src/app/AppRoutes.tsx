import { lazy, Suspense } from "react";
import { LoaderCircle } from "lucide-react";
import { Route, Routes, Navigate, useParams } from "react-router-dom";
import type { Dispatch, SetStateAction } from "react";
import type {
  Account,
  ActionDraft,
  Attachments,
  RuntimeSettings,
} from "../types";

const ZonesPage = lazy(() => import("../pages/ZonesPage"));
const ZoneDetailPage = lazy(() => import("../pages/ZoneDetailPage"));
const SiteProbesPage = lazy(() => import("../pages/SiteProbesPage"));
const SettingsPage = lazy(() => import("../pages/SettingsPage"));
const Advanced = lazy(() => import("../pages/Advanced"));

type Props = {
  account: string;
  zone: string;
  accounts: Account[];
  runtime: RuntimeSettings;
  attachments: Attachments;
  taskDrawerOpen: boolean;
  onDetailScope: (account: string, zone: string) => void;
  onOpenDetail: (account: string, zone: string) => void;
  onCloseTasks: () => void;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onZoneBulkPreview: (payload: Record<string, unknown>) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onAddZone: () => void;
  onOpenJob: (jobId: string) => void;
  setAttachments: Dispatch<SetStateAction<Attachments>>;
  setRuntime: Dispatch<SetStateAction<RuntimeSettings>>;
  notify: (message: string) => void;
};

function RouteFallback() {
  return (
    <div className="page-fallback" role="status" aria-live="polite">
      <LoaderCircle className="spin" size={18} aria-hidden="true" />
      正在加载页面…
    </div>
  );
}

function ZoneDetailRoute({
  attachments,
  taskDrawerOpen,
  onDetailScope,
  onCloseTasks,
  onPreview,
  onExecutePreview,
  setAttachments,
  notify,
}: {
  attachments: Attachments;
  taskDrawerOpen: boolean;
  onDetailScope: (account: string, zone: string) => void;
  onCloseTasks: () => void;
  onPreview: (draft: ActionDraft) => Promise<string | null>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  setAttachments: Dispatch<SetStateAction<Attachments>>;
  notify: (message: string) => void;
}) {
  const params = useParams<{ account: string; zone: string }>();
  const account = params.account ?? "";
  const zone = params.zone ?? "";
  if (!account || !zone) return <Navigate to="/zones" replace />;
  return (
    <ZoneDetailPage
      key={`${account}\u0000${zone}`}
      account={account}
      zone={zone}
      attachments={attachments}
      taskDrawerOpen={taskDrawerOpen}
      onScope={onDetailScope}
      onCloseTasks={onCloseTasks}
      onClearAttachment={(kind) =>
        setAttachments((current) => ({ ...current, [kind]: null }))
      }
      onPreview={onPreview}
      onExecutePreview={onExecutePreview}
      onNotify={notify}
    />
  );
}

export default function AppRoutes({
  account,
  zone,
  accounts,
  runtime,
  attachments,
  taskDrawerOpen,
  onDetailScope,
  onOpenDetail,
  onCloseTasks,
  onPreview,
  onZoneBulkPreview,
  onExecutePreview,
  onAddZone,
  onOpenJob,
  setAttachments,
  setRuntime,
  notify,
}: Props) {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<Navigate to="/zones" replace />} />
        <Route
          path="/zones"
          element={
            <ZonesPage
              account={account}
              runtime={runtime}
              attachments={attachments}
              onClearAttachment={(kind) =>
                setAttachments((current) => ({ ...current, [kind]: null }))
              }
              onAddZone={onAddZone}
              onPreview={onZoneBulkPreview}
              onExecutePreview={onExecutePreview}
              onNotify={notify}
            />
          }
        />
        <Route
          path="/zones/:account/:zone"
          element={
            <ZoneDetailRoute
              attachments={attachments}
              taskDrawerOpen={taskDrawerOpen}
              onDetailScope={onDetailScope}
              onCloseTasks={onCloseTasks}
              onPreview={onPreview}
              onExecutePreview={onExecutePreview}
              setAttachments={setAttachments}
              notify={notify}
            />
          }
        />
        <Route path="/probes" element={<SiteProbesPage onNotify={notify} />} />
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
              onOpenDetail={onOpenDetail}
              onOpenJob={onOpenJob}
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
