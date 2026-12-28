import type { FilterConditionState } from "../components/table/filter-condition-model";

export type ZoneStatus = "active" | "pending" | "moved" | string;

export type Account = {
  name: string;
  email: string;
  auth: string;
  zoneCount?: number;
};

export type Zone = {
  id: string;
  name: string;
  status: ZoneStatus;
  nameservers?: string[];
};

export type DirectoryZone = Zone & {
  account: string;
  /** 该条目最近一次成功同步或所选刷新的时间。 */
  syncedAt: string;
  /** 以下为目录快照已有的可选字段，供行/卡片摘要抽屉展示。 */
  cfAccountId?: string;
  cfAccountName?: string;
  planName?: string;
  zoneType?: string;
  paused?: boolean | null;
  developmentMode?: string;
  createdOn?: string;
  activatedOn?: string;
  modifiedOn?: string;
  originalNameServers?: string[];
};

/** DNS 记录级批量动作（详情页动作面板只承载这四类）。 */
export type RecordActionMode =
  | "update"
  | "set_attrs"
  | "delete_wildcard"
  | "delete_ip";

/** 记录级动作作用域：已选记录（精确按 ID）或当前域名全部记录（按条件匹配）。 */
export type RecordActionScope = "selected" | "zone";

/** 域名管理页跨域名批量工具作用域。 */
export type ZoneBulkScope = "selected" | "account" | "all";

/** 跨域名任务目标项；zone 为空表示该账号全部域名。 */
export type ZoneBulkTarget = {
  account: string;
  zone: string;
};

/** 动作表单使用的域名级作用域说明。 */
export type ActionFormDomainScope = {
  scope: ZoneBulkScope;
  label: string;
  pageAccount: string;
  accountCount: number;
  selectedCount: number;
};

export type DnsRecord = {
  id: string;
  name: string;
  type: string;
  content: string;
  ttl: number;
  proxied: boolean;
  comment: string;
  priority?: number | null;
};

export type RecordPatchValues = Omit<DnsRecord, "id">;

/** 新增记录与编辑共用同一份写入值，区别只是新增还没有记录 id。 */
export type RecordCreateValues = RecordPatchValues;

export type RecordConditionField =
  | "name"
  | "type"
  | "content"
  | "proxied"
  | "comment";

export type RecordConditionState = FilterConditionState<RecordConditionField>;

export type RecordFilters = {
  search: string;
  type: string;
  proxied: string;
  conditions: RecordConditionState;
  sort: string;
  page: number;
  perPage: number;
};

export type RecordsBootstrap = {
  mode: "local" | "server";
  items: DnsRecord[];
  total: number;
  page: number;
  perPage: number;
  truncated: boolean;
};

export type RecordsPageData = {
  items: DnsRecord[];
  total: number;
  page: number;
  perPage: number;
};

export type WhitelistAttachment = {
  path: string;
  count: number;
  domains: string[];
};

export type ResumeAttachment = {
  path: string;
  rows: number;
  zones: string[];
};

export type Attachments = {
  whitelist: WhitelistAttachment | null;
  resume: ResumeAttachment | null;
};

export type RuntimeSettings = {
  speed: string;
  scope: string;
  maxRetries: number;
};

export type ActionMode =
  | "update"
  | "delete_wildcard"
  | "delete_ip"
  | "delete_zone"
  | "add"
  | "set_attrs"
  | "export"
  | "provision";

export type JobStatus = "pending" | "running" | "done" | "failed" | "cancelled";

export type ActionDraft = {
  mode: ActionMode;
  scope?: RecordActionScope;
  recordIds?: string[];
  newContent?: string;
  oldContent?: string;
  recordType?: string;
  deleteIp?: string;
  deleteZoneMode?: string;
  backupDir?: string;
  confirm?: string;
  setProxied?: string;
  setTtl?: string;
  addDomain?: string;
  addRecords?: string;
  proxied?: boolean;
  ttl?: number;
  exportDir?: string;
  exportFormat?: string;
  serverIp?: string;
  forwardEmail?: string;
  sslMode?: string;
};

export type Job = {
  id: string;
  mode: string;
  kind: "preview" | "execute";
  status: JobStatus;
  scope: string;
  createdAt: string;
  duration: string;
  progress: number;
  accounts: number;
  zones: number;
  records: number;
  failures: number;
  cancelable: boolean;
  verdict: string;
  causes: string[];
  anomalies: number;
};

export type PreviewRow = {
  id: string;
  name: string;
  type: string;
  oldContent: string;
  newContent: string;
  action: string;
  status?: string;
  message?: string;
  account?: string;
  zone?: string;
};
