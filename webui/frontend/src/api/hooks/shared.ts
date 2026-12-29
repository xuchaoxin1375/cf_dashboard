import type { QueryClient } from "@tanstack/react-query";
import type {
  Account,
  ApiAccount,
  ApiJob,
  ApiJobResult,
  ApiPage,
  ApiRecord,
  ApiZone,
  DnsRecord,
  Job,
  PreviewRow,
  RecordFilters,
  RecordsBootstrap,
  RecordsPageData,
  Zone,
} from "../../types";
import { apiGet } from "../client";
import {
  normalizeFilterConditionState,
  serializeFilterCondition,
} from "../../components/table/filter-condition-model";
import { RECORD_CONDITION_SPEC } from "../../shared/recordFilterSpec";

const ZONE_MAX_ITEMS = 3000;
const LOCAL_RECORDS_LIMIT = 500;

export function mapAccount(item: ApiAccount): Account {
  return {
    name: item.name,
    email: item.email,
    auth: item.auth,
  };
}

export function mapZone(item: ApiZone): Zone {
  return {
    id: item.id,
    name: item.name,
    status: item.status,
    nameservers: item.name_servers ?? [],
  };
}

export function mapRecord(item: ApiRecord): DnsRecord {
  return {
    id: item.id,
    name: item.name,
    type: item.type,
    content: item.content,
    ttl: item.ttl,
    proxied: item.proxied,
    comment: item.comment ?? "",
    priority: item.priority,
  };
}

export function mapRecordPage(data: ApiPage<ApiRecord>): RecordsPageData {
  return {
    items: (data.items ?? []).map(mapRecord),
    total: data.total ?? 0,
    page: data.page ?? 1,
    perPage: data.per_page ?? 50,
  };
}

export function recordsBootstrapKey(account: string, zone: string) {
  return ["records-bootstrap", account, zone] as const;
}

export function recordsPageKey(account: string, zone: string) {
  return ["records-page", account, zone] as const;
}

function appendRecordFilterParams(
  params: URLSearchParams,
  filters: RecordFilters,
) {
  params.set("type", filters.type);
  params.set("search", filters.search);
  params.set("proxied", filters.proxied);
  const normalized = normalizeFilterConditionState(
    filters.conditions ?? { match: "all", conditions: [] },
    RECORD_CONDITION_SPEC,
  );
  for (const condition of normalized.conditions) {
    params.append("condition", serializeFilterCondition(condition));
  }
  if (normalized.match === "any" && normalized.conditions.length >= 2) {
    params.set("match", "any");
  }
}

export function recordsQueryString(
  account: string,
  zone: string,
  filters: RecordFilters,
  all: boolean,
): string {
  const params = new URLSearchParams({
    account,
    zone,
    page: String(filters.page),
    per_page: String(filters.perPage),
  });
  appendRecordFilterParams(params, filters);
  if (filters.sort) params.set("sort", filters.sort);
  if (all) params.set("all", "true");
  return params.toString();
}

/** 选择快照只带筛选参数，不带 page/per_page/sort/order。 */
export function recordSelectionQueryString(
  account: string,
  zone: string,
  filters: RecordFilters,
): string {
  const params = new URLSearchParams({ account, zone });
  appendRecordFilterParams(params, filters);
  return params.toString();
}

export function updateCachedRecords(
  queryClient: QueryClient,
  account: string,
  zone: string,
  update: (items: DnsRecord[]) => DnsRecord[],
) {
  queryClient.setQueryData<RecordsBootstrap>(
    recordsBootstrapKey(account, zone),
    (current) => {
      if (!current || current.mode !== "local") return current;
      const items = update(current.items);
      return { ...current, items, total: items.length };
    },
  );
  queryClient.setQueriesData<RecordsPageData>(
    { queryKey: recordsPageKey(account, zone) },
    (current) => {
      if (!current) return current;
      const items = update(current.items);
      return { ...current, items };
    },
  );
}

function progressOf(api: ApiJob): number {
  const zones = Object.values(api.zone_summary ?? {});
  const total = zones.reduce((sum, item) => sum + item.total, 0);
  const done = zones.reduce((sum, item) => sum + item.done, 0);
  if (total > 0) return Math.min(100, Math.round((done / total) * 100));
  if (api.accounts_total > 0) {
    return Math.min(100, Math.round((api.accounts_done / api.accounts_total) * 100));
  }
  return 0;
}

function durationOf(api: ApiJob): string {
  if (!api.created_at) return "—";
  const start = Date.parse(api.created_at);
  const end = api.finished_at ? Date.parse(api.finished_at) : Date.now();
  if (Number.isNaN(start) || Number.isNaN(end)) return "—";
  const seconds = Math.max(0, Math.round((end - start) / 1000));
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function scopeText(api: ApiJob): string {
  const domains = api.scope?.domains ?? [];
  if (domains.length > 0) {
    return domains.length > 2
      ? `${domains.slice(0, 2).join(", ")} +${domains.length - 2}`
      : domains.join(", ");
  }
  if (api.scope?.add_domain) return api.scope.add_domain;
  if (api.scope?.delete_ip) return `IP ${api.scope.delete_ip}`;
  const accounts = api.scope?.accounts ?? [];
  const targetCount = api.scope?.zone_targets_count ?? 0;
  if (targetCount > 0) {
    return accounts.length > 0
      ? `${accounts.length} 个账号 · ${targetCount} 个目标`
      : `${targetCount} 个目标`;
  }
  return accounts.join(", ") || "—";
}

export function mapJob(api: ApiJob): Job {
  const verdictLines = (api.verdict ?? [])
    .map((line) => line.trim())
    .filter(Boolean);
  const finalLine = [...verdictLines]
    .reverse()
    .find((line) => line.startsWith("[VERDICT]"));
  const verdict = finalLine
    ? finalLine.replace(/^\[VERDICT\]\s*/, "")
    : verdictLines
        .filter((line) => !line.startsWith("- ["))
        .join(" ")
        .trim();
  const causes = verdictLines
    .filter((line) => line.startsWith("- ["))
    .slice(0, 3);
  return {
    id: api.job_id || api.id,
    mode: api.mode,
    kind: api.kind,
    status: api.status as Job["status"],
    scope: scopeText(api),
    createdAt: api.created_at
      ? new Date(api.created_at).toLocaleTimeString("zh-CN", {
          hour: "2-digit",
          minute: "2-digit",
        })
      : "—",
    duration: durationOf(api),
    progress: progressOf(api),
    accounts: api.accounts_total,
    zones: Object.values(api.zone_summary ?? {}).reduce(
      (sum, item) => sum + item.total,
      0,
    ),
    records: api.result_count,
    failures: api.failure_count,
    cancelable: api.status === "pending" || api.status === "running",
    verdict:
      verdict ||
      (api.status === "running" || api.status === "pending"
        ? "任务正在执行…"
        : api.error || "—"),
    causes,
    anomalies: api.anomaly_count ?? 0,
  };
}

function actionOfResult(api: ApiJobResult, mode: string): string {
  const status = (api.status || "").toLowerCase();
  if (status.includes("delete") || status.includes("clear")) return "删除";
  if (status.includes("add") || status.includes("create")) return "新增";
  if (
    status.includes("update") ||
    status.includes("migrate") ||
    status.includes("merge") ||
    status.includes("replace")
  ) {
    return "更新";
  }
  if (status.includes("export")) return "导出";
  if (mode.startsWith("delete") || mode === "delete_zone") return "删除";
  if (mode === "add") return "新增";
  return "变更";
}

export function mapJobResult(
  api: ApiJobResult,
  index: number,
  mode: string,
): PreviewRow {
  return {
    id: `${api.account}:${api.zone}:${api.name}:${api.type}:${index}`,
    name: api.name || api.zone || "—",
    type: api.type || "ZONE",
    oldContent: api.old ?? "—",
    newContent: api.new ?? "—",
    action: actionOfResult(api, mode),
    status: api.status,
    message: api.message,
    account: api.account,
    zone: api.zone,
  };
}

export async function fetchAll<T>(
  path: string,
  params: Record<string, string>,
  signal?: AbortSignal,
): Promise<T[]> {
  let page = 1;
  const items: T[] = [];
  while (items.length < ZONE_MAX_ITEMS) {
    const search = new URLSearchParams({
      ...params,
      page: String(page),
      per_page: "200",
    });
    const data = await apiGet<ApiPage<T>>(`${path}?${search.toString()}`, {
      signal,
    });
    const batch = data.items ?? [];
    items.push(...batch);
    if (items.length >= (data.total ?? 0) || batch.length === 0) break;
    page += 1;
  }
  return items.slice(0, ZONE_MAX_ITEMS);
}

export { LOCAL_RECORDS_LIMIT };
