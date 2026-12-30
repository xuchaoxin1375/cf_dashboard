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
  cf_account_id?: string;
  cf_account_name?: string;
  plan_name?: string;
  zone_type?: string;
  paused?: boolean | null;
  development_mode?: string;
  created_on?: string;
  activated_on?: string;
  modified_on?: string;
  original_name_servers?: string[];
  synced_at: string;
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

export type ApiZoneDirectoryMatchRequest = {
  scope: "all" | "account";
  account?: string;
  text: string;
  normalize?: boolean;
};

export type ApiZoneDirectoryMatchInvalidItem = {
  line: number;
  raw: string;
  reason: string;
};

export type ApiZoneDirectoryMatchMissingReason =
  | "unknown_account"
  | "out_of_scope"
  | "account_unsynced"
  | "not_found";

export type ApiZoneDirectoryMatchMissingItem = {
  account: string;
  zone: string;
  reason: ApiZoneDirectoryMatchMissingReason;
};

export type ApiZoneDirectoryMatchResponse = {
  revision: number;
  scope: "all" | "account";
  account: string;
  normalize: boolean;
  accounts_total: number;
  accounts_cached_total: number;
  unsynced_accounts: string[];
  entries_total: number;
  account_entries_total: number;
  duplicate_total: number;
  invalid_total: number;
  invalid_items: ApiZoneDirectoryMatchInvalidItem[];
  matched_entries_total: number;
  matched_total: number;
  items: ApiZoneDirectoryItem[];
  missing: ApiZoneDirectoryMatchMissingItem[];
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

export type ApiZoneDirectorySettings = {
  auto_sync_enabled: boolean;
  auto_sync_interval_minutes: number;
  sync_account_workers: number;
  sync_request_interval: number;
  updated_at: string;
};

export type ApiZoneDirectorySettingsUpdate = {
  auto_sync_enabled: boolean;
  auto_sync_interval_minutes: number;
  sync_account_workers: number;
  sync_request_interval: number;
};

export type ApiZoneRefreshStatus =
  | "pending"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiZoneRefreshItemStatus =
  | "pending"
  | "refreshing"
  | "done"
  | "removed"
  | "error"
  | "cancelled";

export type ApiZoneRefreshParams = {
  workers: number;
  interval: number;
  max_retries: number;
};

export type ApiZoneRefreshItem = {
  index: number;
  account: string;
  zone_id: string;
  zone: string;
  status: ApiZoneRefreshItemStatus;
  message: string;
  retryable: boolean;
  error_kind: ApiDirectorySyncErrorKind;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: ApiDirectorySyncRetryKind;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiZoneRefreshEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  account: string;
  zone_id: string;
  message: string;
};

export type ApiZoneRefreshSnapshot = {
  task_id: string;
  status: ApiZoneRefreshStatus;
  run_seq: number;
  params: ApiZoneRefreshParams;
  total: number;
  finished: number;
  done: number;
  removed: number;
  failed: number;
  retryable_failed: number;
  cancelled: number;
  in_flight: string[];
  items: ApiZoneRefreshItem[];
  events: ApiZoneRefreshEvent[];
  revision: number;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  can_cancel: boolean;
  can_retry: boolean;
  error: string;
};

export type ApiZoneRefreshCreatePayload = {
  items: Array<{ account: string; zone_id: string }>;
};

export type ApiZoneExportScope = "all" | "selected";

export type ApiZoneExportStatus =
  | "pending"
  | "discovering"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiZoneExportItemStatus =
  | "pending"
  | "running"
  | "done"
  | "error"
  | "cancelled";

export type ApiZoneExportAccountStatus =
  | "pending"
  | "discovering"
  | "done"
  | "error"
  | "cancelled";

export type ApiZoneExportEvent = {
  ts: string;
  level: "info" | "success" | "warning" | "error" | string;
  account: string;
  zone_id: string;
  message: string;
};

export type ApiZoneExportAccount = {
  account: string;
  status: ApiZoneExportAccountStatus;
  zones_total: number;
  error: string;
  error_kind: string;
  retryable: boolean;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiZoneExportItem = {
  index: number;
  account: string;
  zone_id: string;
  zone: string;
  kind: "zone" | "account";
  status: ApiZoneExportItemStatus;
  message: string;
  retryable: boolean;
  error_kind: string;
  attempts: number;
  retry_delay: number;
  retry_until: string;
  retry_kind: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  synced_at: string;
};

export type ApiZoneExportSnapshot = {
  task_id: string;
  scope: ApiZoneExportScope;
  status: ApiZoneExportStatus;
  run_seq: number;
  params: { workers: number; interval: number; max_retries: number };
  accounts_total: number;
  accounts_finished: number;
  accounts_failed: number;
  total: number;
  finished: number;
  done: number;
  failed: number;
  retryable_failed: number;
  cancelled: number;
  in_flight: string[];
  accounts: ApiZoneExportAccount[];
  items: ApiZoneExportItem[];
  events: ApiZoneExportEvent[];
  exported_at: string;
  filename: string;
  can_cancel: boolean;
  can_retry: boolean;
  can_download: boolean;
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiZoneExportCreatePayload = {
  scope: ApiZoneExportScope;
  items?: Array<{ account: string; zone_id: string }>;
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

export type ApiListRemovalScope = "account" | "all";
export type ApiListRemovalStatus = ApiMovedRemovalStatus;
export type ApiListRemovalItem = ApiMovedRemovalItem;
export type ApiListRemovalEvent = ApiMovedRemovalEvent;
export type ApiListRemovalAccountError = ApiMovedRemovalAccountError;
export type ApiListRemovalParams = ApiMovedRemovalParams;
export type ApiListRemovalUnmatchedReason =
  | "unknown_account"
  | "out_of_scope"
  | "not_found"
  | "account_unverified";

export type ApiListRemovalAccountScan = {
  account: string;
  status: ApiMovedRemovalAccountScanStatus;
  zones_total: number;
  matched_total: number;
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
};

export type ApiListRemovalPreviewItem = {
  account: string;
  zone: string;
};

export type ApiListRemovalInvalidItem = {
  line: number;
  raw: string;
  reason: string;
};

export type ApiListRemovalPreview = {
  entries_total: number;
  account_entries_total: number;
  duplicate_total: number;
  invalid_total: number;
  invalid_items: ApiListRemovalInvalidItem[];
  preview_items: ApiListRemovalPreviewItem[];
};

export type ApiListRemovalCreatePayload = {
  scope: ApiListRemovalScope;
  account?: string;
  text: string;
};

export type ApiListRemovalUnmatchedEntry = {
  account: string;
  zone: string;
  reason: ApiListRemovalUnmatchedReason;
};

export type ApiListRemovalSnapshot = {
  task_id: string;
  status: ApiListRemovalStatus;
  scope: ApiListRemovalScope;
  account: string;
  params: ApiListRemovalParams;
  accounts_total: number;
  accounts_scanned: number;
  current_account: string;
  entries_total: number;
  duplicate_total: number;
  invalid_total: number;
  unmatched_entries_total: number;
  unmatched_entries: ApiListRemovalUnmatchedEntry[];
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
  items: ApiListRemovalItem[];
  account_scans: ApiListRemovalAccountScan[];
  account_errors: ApiListRemovalAccountError[];
  events: ApiListRemovalEvent[];
  error: string;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  run_seq: number;
};

export type ApiListRemovalTarget = {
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

export type ApiRecordSelectionResponse = {
  account: string;
  zone: string;
  total: number;
  items: ApiRecord[];
};

export type ApiJobScope = {
  accounts?: string[];
  domains?: string[];
  whitelist_count?: number;
  record_ids_count?: number;
  zone_targets_count?: number;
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

export type ApiProxyTestResult = {
  index: number;
  id: string;
  ok: boolean;
  elapsed_ms: number;
  error: string;
};

export type ApiProxyTestResponse = {
  results: ApiProxyTestResult[];
  checked_at: string;
};

export type ApiProxyTestRequest = {
  entries: ApiProxyInput[];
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
  domain?: string;
  message: string;
};

export type ApiFindBatchStatus =
  | "pending"
  | "running"
  | "cancelling"
  | "done"
  | "partial"
  | "failed"
  | "cancelled";

export type ApiFindBatchParams = {
  speed: string;
  account_workers: number;
  request_interval: number;
  max_retries: number;
};

export type ApiFindBatchInFlight = {
  domain: string;
  account: string;
};

export type ApiFindBatchDomain = {
  index: number;
  domain: string;
  status: "pending" | "running" | "done" | "partial" | "failed" | "cancelled";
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
  in_flight: string[];
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  complete: boolean;
};

export type ApiFindBatchSnapshot = {
  scan_id: string;
  status: ApiFindBatchStatus;
  stop_on_first: boolean;
  stopped_early: boolean;
  stop_reason: string;
  domains_total: number;
  domains_completed: number;
  accounts_total: number;
  total: number;
  checked: number;
  unchecked: number;
  hits: number;
  misses: number;
  failed: number;
  domains: ApiFindBatchDomain[];
  events: ApiFindEvent[];
  in_flight: ApiFindBatchInFlight[];
  duplicate_total: number;
  invalid_total: number;
  params: ApiFindBatchParams;
  can_cancel: boolean;
  can_continue: boolean;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  complete: boolean;
};

export type ApiFindBatchRequest = {
  text: string;
  speed: string;
  max_retries: number;
  stop_on_first: boolean;
};

export type ApiFindDomainsInvalidItem = {
  line: number;
  raw: string;
  reason: string;
};

export type ApiFindDomainsPreview = {
  domains_total: number;
  duplicate_total: number;
  invalid_total: number;
  invalid_items: ApiFindDomainsInvalidItem[];
  preview_domains: string[];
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
  account_email: string;
  total: number;
  items: ApiEmailRoutingAddress[];
  target?: ApiEmailRoutingAddress | null;
};

export type ApiEmailRoutingCatchAll = {
  enabled: boolean;
  forward_to: string[];
  name: string;
  action_type: string;
};

export type ApiEmailRoutingRule = {
  id: string;
  name: string;
  enabled: boolean;
  matcher_type: string;
  address: string;
  action_type: string;
  forward_to: string[];
  source: string;
  priority?: number | null;
  editable: boolean;
  read_only_reason: string;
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
  settings_status: string;
  support_subaddress: boolean;
  settings_error: string;
  catch_all: ApiEmailRoutingCatchAll;
  catch_all_error: string;
  required_records: ApiEmailRoutingRequiredRecord[];
  mx_records: ApiEmailRoutingMxRecord[];
  non_cloudflare_mx: string[];
  records_error: string;
  rules: ApiEmailRoutingRule[];
  rules_error: string;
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

export type ApiEmailRoutingDisableResult = {
  account: string;
  zone: string;
  changed: boolean;
  message: string;
};

export type ApiEmailRoutingSettingsResult = {
  account: string;
  zone: string;
  enabled: boolean;
  support_subaddress: boolean;
  settings_status: string;
};

export type ApiEmailRoutingCatchAllUpdateResult = {
  account: string;
  zone: string;
  catch_all: ApiEmailRoutingCatchAll;
  message: string;
};

export type ApiEmailRoutingRuleMutationResult = {
  account: string;
  zone: string;
  rule: ApiEmailRoutingRule;
  message: string;
};

export type ApiEmailRoutingRuleDeleteResult = {
  account: string;
  zone: string;
  id: string;
  deleted: boolean;
  message: string;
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

export type ApiSiteProbeVerdict =
  | "ok"
  | "suspected_suspended"
  | "dns_error"
  | "web_unreachable"
  | "http_status_error"
  | "probe_error";
export type ApiSiteProbeOkStandard = "any_http" | "http_200";
export type ApiSiteProbeOkStandardOverride =
  | "inherit"
  | "any_http"
  | "http_200";

export type ApiSiteProbeTrigger = "manual" | "scheduled";
export type ApiSiteProbeLane = "batch" | "single";
export type ApiSiteProbeRunStatus =
  | "running"
  | "cancelling"
  | "done"
  | "cancelled"
  | "failed"
  | "interrupted";
export type ApiSiteProbeScope = "all" | "selected" | "hosts";
export type ApiSiteProbeEgressMode = "direct" | "proxy";
export type ApiSiteProbeEgressOverride = "inherit" | "direct" | "proxy";
export type ApiSiteProbeDohProvider = "cloudflare" | "google";
export type ApiSiteProbeProbeMode = "standard" | "head" | "minimal";
export type ApiSiteProbeModeOverride =
  | "inherit"
  | "standard"
  | "head"
  | "minimal";
export type ApiSiteProbeDnsStatus =
  | "ok"
  | "no_records"
  | "nxdomain"
  | "servfail"
  | "refused"
  | "error"
  | "unavailable"
  | "skipped";
export type ApiSiteProbeHttpErrorKind =
  | ""
  | "timeout"
  | "tls"
  | "connection"
  | "proxy"
  | "redirect"
  | "request";

export type ApiSiteProbeReason = {
  code: string;
  message: string;
};

export type ApiSiteProbeSignature = {
  code: string;
  label: string;
  source: "url" | "body";
};

export type ApiSiteProbeDns = {
  status: ApiSiteProbeDnsStatus;
  rcode: string;
  a: string[];
  aaaa: string[];
  cname: string[];
  provider: ApiSiteProbeDohProvider;
  fallback_used: boolean;
  elapsed_ms: number;
  error: string;
};

export type ApiSiteProbeHttpStage = {
  skipped: boolean;
  reachable: boolean;
  protocol: "" | "http" | "https";
  method: "" | "GET" | "HEAD";
  status_code: number | null;
  final_url: string;
  path: string;
  elapsed_ms: number;
  error_kind: ApiSiteProbeHttpErrorKind;
  error: string;
  challenge: boolean;
  signatures: ApiSiteProbeSignature[];
};

export type ApiSiteProbeResult = {
  site_id: number | null;
  host: string;
  run_id: string;
  trigger: ApiSiteProbeTrigger;
  egress_mode: ApiSiteProbeEgressMode;
  probe_mode: ApiSiteProbeProbeMode;
  probe_path: string;
  ok_standard: ApiSiteProbeOkStandard;
  checked_at: string;
  verdict: ApiSiteProbeVerdict;
  reasons: ApiSiteProbeReason[];
  dns: ApiSiteProbeDns;
  robots: ApiSiteProbeHttpStage;
  home: ApiSiteProbeHttpStage;
  signatures: ApiSiteProbeSignature[];
  elapsed_ms: number;
};

export type ApiSiteProbeSite = {
  id: number;
  host: string;
  note: string;
  enabled: boolean;
  source: string;
  source_label: string;
  probe_mode_override: ApiSiteProbeModeOverride;
  probe_path_override: string;
  probe_path: string;
  ok_standard_override: ApiSiteProbeOkStandardOverride;
  egress_override: ApiSiteProbeEgressOverride;
  created_at: string;
  updated_at: string;
  latest_result: ApiSiteProbeResult | null;
  consecutive_failures: number;
  first_failure_at: string;
};

export type ApiSiteProbeVerdictCounts = {
  ok: number;
  suspected_suspended: number;
  dns_error: number;
  web_unreachable: number;
  http_status_error: number;
  probe_error: number;
};

export type ApiSiteProbeOverviewCounts = {
  total: number;
  enabled: number;
  disabled: number;
  untested: number;
  verdicts: ApiSiteProbeVerdictCounts;
};

export type ApiSiteProbeRunItem = {
  site_id: number | null;
  host: string;
  status: "pending" | "running" | "done" | "cancelled";
  verdict: string;
  result: ApiSiteProbeResult | null;
  egress_mode: ApiSiteProbeEgressMode;
  probe_mode: ApiSiteProbeProbeMode;
  probe_path: string;
  ok_standard: ApiSiteProbeOkStandard;
  incomplete_reason: string;
  retryable: boolean;
};

export type ApiSiteProbeRun = {
  run_id: string;
  trigger: ApiSiteProbeTrigger;
  status: ApiSiteProbeRunStatus;
  scope: ApiSiteProbeScope;
  lane: ApiSiteProbeLane;
  egress_mode: ApiSiteProbeEgressMode;
  egress_override: ApiSiteProbeEgressOverride;
  retry_of: string;
  doh_provider: ApiSiteProbeDohProvider;
  probe_mode: ApiSiteProbeProbeMode;
  ok_standard: ApiSiteProbeOkStandard;
  concurrency: number;
  total: number;
  processed: number;
  counts: ApiSiteProbeVerdictCounts;
  retryable_count: number;
  current_hosts: string[];
  items: ApiSiteProbeRunItem[];
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  error: string;
  can_cancel: boolean;
};

export type ApiSiteProbeRunSummary = {
  run_id: string;
  trigger: ApiSiteProbeTrigger;
  status: ApiSiteProbeRunStatus;
  scope: ApiSiteProbeScope;
  lane: ApiSiteProbeLane;
  egress_mode: ApiSiteProbeEgressMode;
  egress_override: ApiSiteProbeEgressOverride;
  retry_of: string;
  doh_provider: ApiSiteProbeDohProvider;
  probe_mode: ApiSiteProbeProbeMode;
  ok_standard: ApiSiteProbeOkStandard;
  concurrency: number;
  total: number;
  counts: ApiSiteProbeVerdictCounts;
  retryable_count: number;
  started_at: string;
  finished_at: string;
  elapsed_ms: number;
  error: string;
};

export type ApiSiteProbeRunListResponse = {
  items: ApiSiteProbeRunSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type ApiSiteProbeProxyAvailability = {
  active: boolean;
  enabled_count: number;
  total: number;
};

export type ApiSiteProbeProxyEntry = {
  id: string;
  url: string;
  enabled: boolean;
};

export type ApiSiteProbeProxyConfig = {
  entries: ApiSiteProbeProxyEntry[];
  enabled_count: number;
  total: number;
  active: boolean;
};

export type ApiSiteProbeProxyInput = {
  id?: string;
  url?: string;
  enabled: boolean;
};

export type ApiSiteProbeProxyUpdate = {
  entries: ApiSiteProbeProxyInput[];
};

export type ApiSiteProbeProxyTestResult = {
  index: number;
  id: string;
  ok: boolean;
  elapsed_ms: number;
  error: string;
};

export type ApiSiteProbeProxyTestResponse = {
  results: ApiSiteProbeProxyTestResult[];
  checked_at: string;
};

export type ApiSiteProbeProxyTestRequest = {
  entries: ApiSiteProbeProxyInput[];
  doh_provider: ApiSiteProbeDohProvider;
};

export type ApiSiteProbeProxyDiscoverSource =
  | "mihomo_api"
  | "mihomo_config"
  | "process";

export type ApiSiteProbeProxyDiscoverCandidate = {
  url: string;
  source: ApiSiteProbeProxyDiscoverSource;
  label: string;
  group?: string;
  name?: string;
  elapsed_ms: number;
};

export type ApiSiteProbeProxyDiscoverResponse = {
  candidates: ApiSiteProbeProxyDiscoverCandidate[];
  discovered: number;
  skipped: number;
  verified: boolean;
  elapsed_ms: number;
  checked_at: string;
};

export type ApiSiteProbeSettings = {
  schedule_enabled: boolean;
  schedule_interval_minutes: number;
  egress_mode: ApiSiteProbeEgressMode;
  doh_provider: ApiSiteProbeDohProvider;
  probe_mode: ApiSiteProbeProbeMode;
  ok_standard: ApiSiteProbeOkStandard;
  probe_concurrency: number;
  single_probe_concurrency: number;
  updated_at: string;
  next_run_at: string;
  proxy: ApiSiteProbeProxyAvailability;
};

export type ApiSiteProbeOverview = {
  items: ApiSiteProbeSite[];
  counts: ApiSiteProbeOverviewCounts;
  active_run: ApiSiteProbeRun | null;
  active_single_runs: ApiSiteProbeRun[];
  latest_run: ApiSiteProbeRunSummary | null;
  settings: ApiSiteProbeSettings;
};

export type ApiSiteProbeInvalidItem = {
  index: number;
  raw: string;
  reason: string;
};

export type ApiSiteProbeBulkResponse = {
  added: number;
  existing: number;
  invalid: number;
  invalid_items: ApiSiteProbeInvalidItem[];
  added_hosts: string[];
  existing_hosts: string[];
};

export type ApiSiteProbeBulkStatusResponse = {
  updated: number;
  enabled: boolean;
};

export type ApiSiteProbeBulkDeleteResponse = {
  deleted: number;
};

export type ApiSiteProbeDeleteResponse = {
  deleted: boolean;
};

export type ApiSiteProbeHistoryResponse = {
  site_id: number;
  host: string;
  limit: number;
  items: ApiSiteProbeResult[];
};

export type ApiSiteProbeRunCreate = {
  scope?: ApiSiteProbeScope;
  site_ids?: number[];
  hosts?: string[];
  egress_override?: ApiSiteProbeEgressOverride;
};

export type ApiSiteProbeBulkCreate = {
  content: string;
  source?: string;
  source_label?: string;
};

export type ApiSiteProbeSettingsUpdate = {
  schedule_enabled: boolean;
  schedule_interval_minutes: number;
  egress_mode: ApiSiteProbeEgressMode;
  doh_provider: ApiSiteProbeDohProvider;
  probe_mode: ApiSiteProbeProbeMode;
  ok_standard?: ApiSiteProbeOkStandard;
  probe_concurrency: number;
  single_probe_concurrency: number;
};

export type ApiSiteProbeAnalyticsRange = "24h" | "7d" | "30d";
export type ApiSiteProbeAnalyticsTrigger = "all" | "scheduled" | "manual";
export type ApiSiteProbeAnalyticsGranularity = "run" | "bucket";

export type ApiSiteProbeAnalyticsPoint = {
  start: string;
  end: string;
  run_id: string;
  trigger: ApiSiteProbeTrigger | "";
  run_count: number;
  total: number;
  completed: number;
  counts: ApiSiteProbeVerdictCounts;
  site_abnormal: number;
  availability: number | null;
};

export type ApiSiteProbeAnalyticsSummary = {
  run_count: number;
  valid_run_count: number;
  total: number;
  completed: number;
  counts: ApiSiteProbeVerdictCounts;
  site_abnormal: number;
  availability: number | null;
  latest_run_id: string;
  latest_run_at: string;
  latest_availability: number | null;
};

export type ApiSiteProbeAnalyticsResponse = {
  range: ApiSiteProbeAnalyticsRange;
  trigger: ApiSiteProbeAnalyticsTrigger;
  window_start: string;
  window_end: string;
  generated_at: string;
  timezone_offset_minutes: number;
  granularity: ApiSiteProbeAnalyticsGranularity;
  bucket_seconds: number;
  retention_days: number;
  points: ApiSiteProbeAnalyticsPoint[];
  summary: ApiSiteProbeAnalyticsSummary;
};

export type ApiSiteProbeAnalyticsRunItem = {
  run_id: string;
  trigger: ApiSiteProbeTrigger;
  started_at: string;
  finished_at: string;
  ok_standard: ApiSiteProbeOkStandard;
  elapsed_ms: number;
  total: number;
  completed: number;
  counts: ApiSiteProbeVerdictCounts;
  site_abnormal: number;
  availability: number | null;
};

export type ApiSiteProbeAnalyticsRunListResponse = {
  items: ApiSiteProbeAnalyticsRunItem[];
  total: number;
  limit: number;
  offset: number;
  window_start: string;
  window_end: string;
};

export type ApiSiteProbeAnalyticsSiteItem = {
  site_id: number | null;
  host: string;
  in_sites: boolean;
  status: "pending" | "running" | "done" | "cancelled";
  verdict: string;
  ok_standard: ApiSiteProbeOkStandard;
  reasons: ApiSiteProbeReason[];
  elapsed_ms: number;
};

export type ApiSiteProbeAnalyticsRunSitesResponse = {
  run: ApiSiteProbeAnalyticsRunItem;
  items: ApiSiteProbeAnalyticsSiteItem[];
};
