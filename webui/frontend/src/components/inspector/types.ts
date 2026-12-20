import type {
  ActionDraft,
  ActionMode,
  DnsRecord,
  InspectorTab,
  Job,
  PreviewRow,
} from "../../types";

export type InspectorProps = {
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
