import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  ApiBulkResult,
  ApiImportItem,
  ApiImportResult,
  ApiPage,
  ApiRecord,
  ApiRecordSelectionResponse,
  DnsRecord,
  RecordFilters,
  RecordsBootstrap,
  RecordsPageData,
} from "../../types";
import { fullName } from "../../shared/names";
import { apiGet, apiPatch, apiPost } from "../client";
import {
  LOCAL_RECORDS_LIMIT,
  mapRecord,
  mapRecordPage,
  recordSelectionQueryString,
  recordsBootstrapKey,
  recordsPageKey,
  recordsQueryString,
  updateCachedRecords,
} from "./shared";

export type RecordSelectionSnapshot = {
  account: string;
  zone: string;
  total: number;
  items: DnsRecord[];
};

/** 服务端分页记录表的选择快照：只读、只带筛选参数、不截断。 */
export async function fetchRecordSelectionSnapshot(
  account: string,
  zone: string,
  filters: RecordFilters,
  signal?: AbortSignal,
): Promise<RecordSelectionSnapshot> {
  const data = await apiGet<ApiRecordSelectionResponse>(
    `/api/v1/records/selection?${recordSelectionQueryString(
      account,
      zone,
      filters,
    )}`,
    { signal },
  );
  if (
    !data ||
    data.account !== account ||
    data.zone !== zone ||
    !Array.isArray(data.items) ||
    typeof data.total !== "number" ||
    data.total !== data.items.length
  ) {
    throw new Error("选择快照响应无效，请重试");
  }
  return {
    account: data.account,
    zone: data.zone,
    total: data.total,
    items: data.items.map(mapRecord),
  };
}

const PROBE_FILTERS: RecordFilters = {
  search: "",
  type: "ALL",
  proxied: "all",
  conditions: { match: "all", conditions: [] },
  sort: "",
  page: 1,
  perPage: 50,
};

/** 首个请求看总量：<=50 直接本地，<=500 再拉一次全量，超过阈值转服务端分页。 */
export function useRecordsBootstrap(
  account: string,
  zone: string,
  enabled: boolean,
) {
  return useQuery({
    queryKey: recordsBootstrapKey(account, zone),
    queryFn: async ({ signal }): Promise<RecordsBootstrap> => {
      if (!account || !zone) {
        return {
          mode: "local",
          items: [],
          total: 0,
          page: 1,
          perPage: 50,
          truncated: false,
        };
      }
      const first = await apiGet<ApiPage<ApiRecord>>(
        `/api/v1/records?${recordsQueryString(account, zone, PROBE_FILTERS, false)}`,
        { signal },
      );
      const firstPage = mapRecordPage(first);
      if (firstPage.total <= 50) {
        return {
          mode: "local",
          items: firstPage.items,
          total: firstPage.total,
          page: 1,
          perPage: firstPage.perPage,
          truncated: false,
        };
      }
      if (firstPage.total <= LOCAL_RECORDS_LIMIT) {
        const all = await apiGet<ApiPage<ApiRecord>>(
          `/api/v1/records?${recordsQueryString(
            account,
            zone,
            { ...PROBE_FILTERS, perPage: LOCAL_RECORDS_LIMIT },
            true,
          )}`,
          { signal },
        );
        const collection = mapRecordPage(all);
        return {
          mode: "local",
          items: collection.items,
          total: collection.total,
          page: 1,
          perPage: collection.perPage,
          truncated: Boolean(all.truncated),
        };
      }
      return {
        mode: "server",
        items: firstPage.items,
        total: firstPage.total,
        page: 1,
        perPage: firstPage.perPage,
        truncated: false,
      };
    },
    enabled: enabled && Boolean(account && zone),
    staleTime: 30_000,
  });
}

export function useRecordsServerPage(
  account: string,
  zone: string,
  filters: RecordFilters,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["records-page", account, zone, filters] as const,
    queryFn: async ({ signal }): Promise<RecordsPageData> => {
      if (!account || !zone) {
        return { items: [], total: 0, page: 1, perPage: filters.perPage };
      }
      const data = await apiGet<ApiPage<ApiRecord>>(
        `/api/v1/records?${recordsQueryString(account, zone, filters, false)}`,
        { signal },
      );
      return mapRecordPage(data);
    },
    enabled: enabled && Boolean(account && zone),
    placeholderData: (previousData, previousQuery) => {
      const key = previousQuery?.queryKey;
      if (!key || key[1] !== account || key[2] !== zone) return undefined;
      return previousData;
    },
    staleTime: 15_000,
  });
}

export function useImportRecords() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      records: ApiImportItem[];
      dry_run: boolean;
    }): Promise<ApiImportResult> =>
      apiPost<ApiImportResult>("/api/v1/records/import", payload, {
        timeoutMs: 120_000,
      }),
    onSuccess: (_data, variables) => {
      if (variables.dry_run) return;
      // 导入可能批量新增/更新，响应不带完整记录；后台重拉一次，保留旧数据不闪骨架。
      void queryClient.invalidateQueries({
        queryKey: recordsBootstrapKey(variables.account, variables.zone),
      });
      void queryClient.invalidateQueries({
        queryKey: recordsPageKey(variables.account, variables.zone),
      });
    },
  });
}

export function useBulkUpdateRecords() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      ids: string[];
      proxied?: boolean;
      ttl?: number;
      content?: string;
    }) =>
      apiPost<ApiBulkResult>("/api/v1/records/bulk-update", payload, {
        timeoutMs: 120_000,
      }),
    onSuccess: (data, variables) => {
      const updated = new Set(data.updated ?? []);
      updateCachedRecords(
        queryClient,
        variables.account,
        variables.zone,
        (items) =>
          items.map((item) =>
            updated.has(item.id)
              ? {
                  ...item,
                  ...(variables.content !== undefined
                    ? { content: variables.content }
                    : {}),
                  ...(variables.proxied !== undefined
                    ? {
                        proxied: variables.proxied,
                        ttl: variables.proxied ? 1 : item.ttl,
                      }
                    : {}),
                  ...(variables.ttl !== undefined
                    ? { ttl: variables.ttl }
                    : {}),
                }
              : item,
          ),
      );
    },
  });
}

export function useBulkDeleteRecords() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      ids: string[];
    }) =>
      apiPost<ApiBulkResult>("/api/v1/records/bulk-delete", payload, {
        timeoutMs: 120_000,
      }),
    onSuccess: (data, variables) => {
      const deleted = new Set((data.deleted ?? []).map((item) => item.id));
      updateCachedRecords(
        queryClient,
        variables.account,
        variables.zone,
        (items) => items.filter((item) => !deleted.has(item.id)),
      );
      // 服务端分页模式下当前页总数需要重算；后台刷新，保留旧行不闪骨架。
      void queryClient.invalidateQueries({
        queryKey: recordsPageKey(variables.account, variables.zone),
      });
    },
  });
}

export function useCreateRecord() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      name: string;
      type: string;
      content: string;
      proxied: boolean;
      ttl: number;
      comment: string;
      priority?: number | null;
    }): Promise<{ status: string; message: string }> =>
      apiPost<{ status: string; message: string }>(
        "/api/v1/records",
        payload,
        { timeoutMs: 60_000 },
      ),
    onSuccess: (_data, variables) => {
      // 新增没有可直接复用的记录 id：后台重拉当前范围，保留旧数据避免闪骨架。
      void queryClient.invalidateQueries({
        queryKey: recordsBootstrapKey(variables.account, variables.zone),
      });
      void queryClient.invalidateQueries({
        queryKey: recordsPageKey(variables.account, variables.zone),
      });
    },
  });
}

export function usePatchRecord() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      id: string;
      name: string;
      type: string;
      content: string;
      proxied: boolean;
      ttl: number;
      comment: string;
      priority?: number | null;
    }): Promise<{ status: string; message: string; record?: ApiRecord }> =>
      apiPatch<{ status: string; message: string; record?: ApiRecord }>(
        "/api/v1/records",
        payload,
      ),
    onSuccess: (data, variables) => {
      const effective = data.record
        ? mapRecord(data.record)
        : {
            id: variables.id,
            name: fullName(variables.name, variables.zone),
            type: variables.type,
            content: variables.content,
            proxied: variables.proxied,
            ttl: variables.ttl,
            comment: variables.comment,
            priority: variables.priority ?? null,
          };
      updateCachedRecords(
        queryClient,
        variables.account,
        variables.zone,
        (items) =>
          items.map((item) => (item.id === variables.id ? effective : item)),
      );
    },
  });
}

export async function refreshRecordsCache(
  account: string,
  zone: string,
): Promise<void> {
  if (!account || !zone) return;
  await apiPost("/api/v1/records/refresh", { account, zone });
}
