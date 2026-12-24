export type ApiAccount = {
  name: string;
  auth: string;
  email: string;
  secret: string;
  has_secret: boolean;
};

export type ApiZone = {
  id: string;
  name: string;
  status: string;
  name_servers?: string[];
};

export type ApiZoneDirectoryItem = {
  account: string;
  name: string;
  status: string;
  id: string;
  name_servers: string[];
};

export type ApiZoneDirectoryAccount = {
  account: string;
  zone_count: number;
  active_count: number;
  pending_count: number;
  moved_count: number;
  synced_at: string;
  last_attempt_at: string;
  last_error: string;
  stale: boolean;
  needs_sync: boolean;
  syncing: boolean;
};

export type ApiZoneDirectorySnapshot = {
  revision: number;
  generated_at: string;
  ttl_seconds: number;
  syncing: boolean;
  accounts: ApiZoneDirectoryAccount[];
  total: number;
  items: ApiZoneDirectoryItem[];
};

export type ApiDirectorySyncStatus =
  | "idle"
  | "pending"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiDirectorySyncAccountStatus =
  | "pending"
  | "syncing"
  | "done"
  | "error"
  | "cancelled";

export type ApiDirectorySyncErrorKind =
  | ""
  | "rate_limit"
  | "server_error"
  | "network_error"
  | "cancelled"
  | "manual";

export type ApiDirectorySyncRetryKind =
  | ""
  | "rate_limit"
  | "server_error"
  | "network_error";

export type ApiDirectorySyncParams = {
  account_workers: number;
  interval: number;
  max_retries: number;
};

export type ApiDirectorySyncAccount = {
  account: string;
  status: ApiDirectorySyncAccountStatus;
  zones_total: number;
  error: string;
  error_kind: ApiDirectorySyncErrorKind;
  retryable: boolean;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: ApiDirectorySyncRetryKind;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiDirectorySyncEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  account: string;
  message: string;
};

export type ApiDirectorySyncSnapshot = {
  sync_id: string;
  status: ApiDirectorySyncStatus;
  stale_only: boolean;
  params: ApiDirectorySyncParams;
  accounts_total: number;
  accounts_finished: number;
  accounts_done: number;
  accounts_failed: number;
  accounts_cancelled: number;
  zones_total: number;
  retryable_failed: number;
  in_flight: string[];
  can_cancel: boolean;
  can_retry: boolean;
  accounts: ApiDirectorySyncAccount[];
  events: ApiDirectorySyncEvent[];
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  revision: number;
};

export type ApiDirectorySyncRequest = {
  accounts?: string[];
  stale_only?: boolean;
};

export type ApiZoneBatchTaskStatus =
  | "pending"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiZoneBatchPhase =
  | "queued"
  | "checking_existing"
  | "creating"
  | "cancelling"
  | "finished";

export type ApiZoneBatchItemStatus =
  | "queued"
  | "in_flight"
  | "retrying"
  | "created"
  | "skipped"
  | "error"
  | "cancelled";

export type ApiZoneBatchErrorKind =
  | ""
  | "invalid_domain"
  | "already_exists"
  | "rate_limit"
  | "server_error"
  | "network_error"
  | "cancelled"
  | "manual";

export type ApiZoneBatchRetryKind =
  | ""
  | "rate_limit"
  | "server_error"
  | "network_error";

export type ApiZoneBatchParams = {
  workers: number;
  interval: number;
  max_retries: number;
};

export type ApiZoneBatchItem = {
  index: number;
  domain: string;
  status: ApiZoneBatchItemStatus;
  message: string;
  zone_id: string;
  zone_status: string;
  nameservers: string[];
  retryable: boolean;
  error_kind: ApiZoneBatchErrorKind;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: ApiZoneBatchRetryKind;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiZoneBatchEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  domain: string;
  message: string;
};

export type ApiZoneBatchSnapshot = {
  batch_id: string;
  account: string;
  status: ApiZoneBatchTaskStatus;
  phase: ApiZoneBatchPhase;
  params: ApiZoneBatchParams;
  skip_existing: boolean;
  total: number;
  processed: number;
  created: number;
  skipped: number;
  failed: number;
  cancelled: number;
  retryable_failed: number;
  queued: number;
  retrying: number;
  in_flight: string[];
  can_cancel: boolean;
  can_continue: boolean;
  can_retry: boolean;
  items: ApiZoneBatchItem[];
  events: ApiZoneBatchEvent[];
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  run_seq: number;
  create_total: number;
  create_done: number;
  create_elapsed_ms: number;
};

export type ApiZoneBatchCreatePayload = {
  account: string;
  domains: string[];
  skip_existing: boolean;
  workers: number;
  interval: number;
  max_retries: number;
};

export type ApiMovedRemovalStatus =
  | "pending"
  | "scanning"
  | "awaiting_confirm"
  | "deleting"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiMovedRemovalItemStatus =
  | "available"
  | "queued"
  | "in_flight"
  | "retrying"
  | "removed"
  | "skipped"
  | "error"
  | "cancelled";

export type ApiMovedRemovalErrorKind =
  | ""
  | "rate_limit"
  | "server_error"
  | "network_error"
  | "cancelled"
  | "manual";

export type ApiMovedRemovalRetryKind =
  | ""
  | "rate_limit"
  | "server_error"
  | "network_error";

export type ApiMovedRemovalParams = {
  scan_workers: number;
  workers: number;
  interval: number;
  max_retries: number;
};

export type ApiMovedRemovalScope = "account" | "all";

export type ApiMovedRemovalCreatePayload = {
  scope: ApiMovedRemovalScope;
  account?: string;
};

export type ApiMovedRemovalItem = {
  index: number;
  account: string;
  zone: string;
  zone_id: string;
  zone_status: string;
  status: ApiMovedRemovalItemStatus;
  message: string;
  retryable: boolean;
  error_kind: ApiMovedRemovalErrorKind;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: ApiMovedRemovalRetryKind;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiMovedRemovalEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  account: string;
  zone: string;
  message: string;
};

export type ApiMovedRemovalAccountScanStatus =
  | "pending"
  | "scanning"
  | "done"
  | "error"
  | "cancelled";

export type ApiMovedRemovalAccountScan = {
  account: string;
  status: ApiMovedRemovalAccountScanStatus;
  zones_total: number;
  moved_total: number;
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiMovedRemovalAccountError = {
  account: string;
  error: string;
};

export type ApiMovedRemovalSnapshot = {
  task_id: string;
  status: ApiMovedRemovalStatus;
  scope: ApiMovedRemovalScope;
  account: string;
  params: ApiMovedRemovalParams;
  accounts_total: number;
  accounts_scanned: number;
  current_account: string;
  total: number;
  processed: number;
  available: number;
  queued: number;
  retrying: number;
  in_flight: string[];
  removed: number;
  skipped: number;
  failed: number;
  cancelled: number;
  retryable_failed: number;
  can_confirm: boolean;
  can_cancel: boolean;
  can_retry: boolean;
  items: ApiMovedRemovalItem[];
  account_scans: ApiMovedRemovalAccountScan[];
  account_errors: ApiMovedRemovalAccountError[];
  events: ApiMovedRemovalEvent[];
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  run_seq: number;
};

export type ApiMovedRemovalTarget = {
  account: string;
  zone_id: string;
};

export type ApiRecord = {
  id: string;
  type: string;
  name: string;
  content: string;
  ttl: number;
  proxied: boolean;
  comment: string;
  priority: number | null;
};

export type ApiPage<T> = {
  total: number;
  page: number;
  per_page: number;
  items: T[];
  truncated?: boolean;
};

export type ApiJobScope = {
  accounts?: string[];
  domains?: string[];
  whitelist_count?: number;
  add_domain?: string | null;
  delete_ip?: string | null;
};

export type ApiJob = {
  job_id: string;
  id: string;
  label: string;
  kind: "preview" | "execute";
  mode: string;
  status: string;
  accounts_done: number;
  accounts_total: number;
  current_account: string;
  account_status: Record<string, string>;
  zone_summary: Record<string, { total: number; done: number }>;
  result_count: number;
  failure_count: number;
  anomaly_count: number;
  dry_run: boolean;
  scope: ApiJobScope;
  exit_code: number | null;
  error: string;
  created_at: string;
  finished_at: string;
  verdict: string[];
};

export type ApiJobResult = {
  account: string;
  zone: string;
  name: string;
  type: string;
  old: string | null;
  new: string | null;
  status: string;
  message: string;
};

export type ApiFailure = {
  account: string;
  zone: string;
  name: string;
  type: string;
  status: string;
  error: string;
};

export type ApiAnomaly = {
  account: string;
  zone: string;
  zone_id: string;
  method: string;
  endpoint: string;
  kind: string;
  http_status: string;
  attempts: number;
  resolved: string;
  error: string;
  timestamp: string;
};

export type ApiMeta = {
  version: string;
  speed_presets: Record<string, Record<string, number>>;
  defaults: Record<string, unknown>;
  dirs: { backup_dir: string; export_dir: string };
  requires_auth: boolean;
  config_path: string;
  proxy: {
    mode: string;
    count: number;
    total: number;
    enabled: boolean;
    enabled_count: number;
  };
};

export type ApiPasswordChange = {
  current_password: string;
  new_password: string;
};

export type ApiPasswordChangeResult = {
  ok: boolean;
  requires_auth: boolean;
};

export type ApiProxyEntry = {
  id: string;
  url: string;
  enabled: boolean;
};

export type ApiProxySettings = {
  enabled: boolean;
  mode: string;
  proxies: ApiProxyEntry[];
  count: number;
  total: number;
  enabled_count: number;
  active: boolean;
  persisted: boolean;
};

export type ApiProxyInput = {
  id?: string;
  url?: string;
  enabled: boolean;
};

export type ApiProxyUpdate = {
  enabled: boolean;
  mode: string;
  proxies: ApiProxyInput[];
};

export type ApiHistoryRow = {
  id: string;
  mode: string;
  status: string;
  label: string;
  accounts: string;
  exit_code: number | null;
  created_at: string;
  finished_at: string;
};

export type ApiAuditRow = {
  id: number;
  ts: string;
  kind: string;
  account: string;
  detail: string;
};

export type ApiPageResult<T> = {
  total: number;
  limit: number;
  offset: number;
  items: T[];
};

export type ApiFindHit = {
  account: string;
  zone: string;
  zone_id: string;
  status: string;
  elapsed_ms: number;
  nameservers?: string[];
};

export type ApiFindError = {
  account: string;
  error: string;
  elapsed_ms: number;
};

export type ApiFindEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  account: string;
  message: string;
};

export type ApiFindScanStatus =
  | "pending"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiFindScan = {
  scan_id: string;
  domain: string;
  status: ApiFindScanStatus;
  stop_on_first: boolean;
  stopped_early: boolean;
  stop_reason: string;
  total: number;
  checked: number;
  unchecked: number;
  hits: number;
  misses: number;
  failed: number;
  results: ApiFindHit[];
  errors: ApiFindError[];
  missed_accounts: string[];
  unchecked_accounts: string[];
  events: ApiFindEvent[];
  in_flight: string[];
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  complete: boolean;
};

export type ApiFindScanRequest = {
  domain: string;
  speed: string;
  max_retries: number;
  stop_on_first: boolean;
};

export type ApiWhitelistUpload = {
  path: string;
  count: number;
  domains: string[];
};

export type ApiResumeUpload = {
  path: string;
  rows: number;
  zones: string[];
};

export type ApiImportItem = {
  name: string;
  type: string;
  content: string;
  proxied?: boolean;
  ttl?: number;
  comment?: string;
  priority?: number | null;
};

export type ApiImportResult = {
  added?: number;
  updated?: number;
  unchanged?: number;
  checked?: number;
  errors: unknown[];
  failed: unknown[];
  total: number;
};

export type ApiBulkResult = {
  updated?: string[];
  deleted?: Array<{ id: string }>;
  failed: unknown[];
  total: number;
};

export type ApiEmailRoutingAddress = {
  id: string;
  email: string;
  verified: boolean;
  created: string;
  modified: string;
};

export type ApiEmailRoutingAddresses = {
  account: string;
  total: number;
  items: ApiEmailRoutingAddress[];
  target?: ApiEmailRoutingAddress | null;
};

export type ApiEmailRoutingCatchAll = {
  enabled: boolean;
  forward_to: string[];
  name: string;
};

export type ApiEmailRoutingRequiredRecord = {
  type: string;
  name: string;
  content: string;
  priority?: number | null;
};

export type ApiEmailRoutingMxRecord = {
  name: string;
  content: string;
  priority?: number | null;
};

export type ApiEmailRoutingStatus = {
  account: string;
  zone: string;
  zone_id: string;
  zone_status: string;
  routing_enabled: boolean;
  catch_all: ApiEmailRoutingCatchAll;
  required_records: ApiEmailRoutingRequiredRecord[];
  mx_records: ApiEmailRoutingMxRecord[];
  non_cloudflare_mx: string[];
  records_error: string;
};

export type ApiEmailRoutingAddressResult = {
  account: string;
  email: string;
  found: boolean;
  verified: boolean;
  created: boolean;
  message: string;
};

export type ApiEmailRoutingCompleteResult = {
  account: string;
  zone: string;
  email: string;
  status: string;
  message: string;
  records: string[];
};

export type ApiJobEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  title: string;
  detail: string;
  account: string;
  zone: string;
  meta: Record<string, string>;
};

export type ApiJobLogs = {
  job_id: string;
  total: number;
  offset: number;
  logs: string[];
  events?: ApiJobEvent[];
};

export type ApiJobExportItem = {
  index: number;
  zone: string;
  path: string;
};

export type ApiJobExports = {
  job_id: string;
  total: number;
  items: ApiJobExportItem[];
};

export type JobSubmitPayload = Record<string, unknown>;
