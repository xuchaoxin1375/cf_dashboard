import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiDirectorySyncRequest,
  ApiDirectorySyncSnapshot,
  ApiZoneDirectoryMatchRequest,
  ApiZoneDirectoryMatchResponse,
  ApiZoneDirectorySnapshot,
  ApiZoneExportCreatePayload,
  ApiZoneExportSnapshot,
  ApiZoneRefreshCreatePayload,
  ApiZoneRefreshSnapshot,
} from "../../types";
import {
  ApiError,
  apiGet,
  apiPost,
  downloadFileWithMeta,
  downloadPostFileWithMeta,
} from "../client";

export const ZONE_DIRECTORY_KEY = ["zone-directory"] as const;
export const ZONE_DIRECTORY_SYNC_KEY = ["zone-directory-sync"] as const;

export function zoneRefreshTaskKey(taskId: string) {
  return ["zone-refresh-task", taskId] as const;
}

export function zoneExportTaskKey(taskId: string) {
  return ["zone-export-task", taskId] as const;
}

export const ZONE_EXPORT_ACTIVE_STATUSES = [
  "pending",
  "discovering",
  "running",
  "cancelling",
] as const;

export const ZONE_EXPORT_TERMINAL_STATUSES = [
  "done",
  "partial",
  "failed",
  "cancelled",
] as const;

export function isZoneExportActive(status: string | undefined): boolean {
  return Boolean(
    status &&
      (ZONE_EXPORT_ACTIVE_STATUSES as readonly string[]).includes(status),
  );
}

export function isZoneExportTerminal(status: string | undefined): boolean {
  return Boolean(
    status &&
      (ZONE_EXPORT_TERMINAL_STATUSES as readonly string[]).includes(status),
  );
}

export const ZONE_REFRESH_ACTIVE_STATUSES = [
  "pending",
  "running",
  "cancelling",
] as const;

export const ZONE_REFRESH_TERMINAL_STATUSES = [
  "done",
  "partial",
  "failed",
  "cancelled",
] as const;

export function isZoneRefreshActive(status: string | undefined): boolean {
  return Boolean(
    status &&
      (ZONE_REFRESH_ACTIVE_STATUSES as readonly string[]).includes(status),
  );
}

export function isZoneRefreshTerminal(status: string | undefined): boolean {
  return Boolean(
    status &&
      (ZONE_REFRESH_TERMINAL_STATUSES as readonly string[]).includes(status),
  );
}

export const DIRECTORY_SYNC_ACTIVE_STATUSES = [
  "pending",
  "running",
  "cancelling",
] as const;

export const DIRECTORY_SYNC_TERMINAL_STATUSES = [
  "done",
  "partial",
  "failed",
  "cancelled",
] as const;

export function isDirectorySyncActive(status: string | undefined): boolean {
  return Boolean(
    status &&
      (DIRECTORY_SYNC_ACTIVE_STATUSES as readonly string[]).includes(status),
  );
}

export function isDirectorySyncTerminal(status: string | undefined): boolean {
  return Boolean(
    status &&
      (DIRECTORY_SYNC_TERMINAL_STATUSES as readonly string[]).includes(status),
  );
}

export function useZoneDirectory(enabled = true) {
  return useQuery({
    queryKey: ZONE_DIRECTORY_KEY,
    queryFn: async ({ signal }): Promise<ApiZoneDirectorySnapshot> =>
      apiGet<ApiZoneDirectorySnapshot>("/api/v1/zones/directory", { signal }),
    enabled,
    staleTime: 10_000,
    refetchOnWindowFocus: true,
  });
}

export function useMatchZoneDirectory() {
  return useMutation({
    mutationFn: async (
      payload: ApiZoneDirectoryMatchRequest,
    ): Promise<ApiZoneDirectoryMatchResponse> =>
      apiPost<ApiZoneDirectoryMatchResponse>(
        "/api/v1/zones/directory/match",
        payload,
        { timeoutMs: 30_000 },
      ),
  });
}

export function useZoneDirectorySync(enabled = true) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ZONE_DIRECTORY_SYNC_KEY,
    queryFn: async ({ signal }): Promise<ApiDirectorySyncSnapshot> =>
      apiGet<ApiDirectorySyncSnapshot>("/api/v1/zones/directory/sync", {
        signal,
      }),
    enabled,
    refetchInterval: (current) => {
      const status = current.state.data?.status;
      return isDirectorySyncActive(status) ? 1_000 : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 300,
  });

  const lastRevision = useRef<number | null>(null);
  useEffect(() => {
    const revision = query.data?.revision;
    if (revision === undefined) return;
    if (lastRevision.current !== null && lastRevision.current !== revision) {
      void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
    }
    lastRevision.current = revision;
  }, [query.data?.revision, queryClient]);

  const previousStatus = useRef<string | null>(null);
  useEffect(() => {
    const status = query.data?.status;
    if (!status) return;
    const wasActive = isDirectorySyncActive(previousStatus.current ?? undefined);
    if (wasActive && isDirectorySyncTerminal(status)) {
      void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
      void queryClient.invalidateQueries({ queryKey: ["zones"] });
    }
    previousStatus.current = status;
  }, [query.data?.status, queryClient]);

  return query;
}

export function useStartDirectorySync() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiDirectorySyncRequest = {},
    ): Promise<ApiDirectorySyncSnapshot> =>
      apiPost<ApiDirectorySyncSnapshot>(
        "/api/v1/zones/directory/sync",
        payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(ZONE_DIRECTORY_SYNC_KEY, data);
      if (isDirectorySyncTerminal(data.status)) {
        void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
        void queryClient.invalidateQueries({ queryKey: ["zones"] });
      }
    },
  });
}

export function useCancelDirectorySync() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<ApiDirectorySyncSnapshot> =>
      apiPost<ApiDirectorySyncSnapshot>(
        "/api/v1/zones/directory/sync/cancel",
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(ZONE_DIRECTORY_SYNC_KEY, data);
    },
  });
}

function invalidateZoneRefreshCaches(
  queryClient: ReturnType<typeof useQueryClient>,
  snapshot: ApiZoneRefreshSnapshot,
) {
  void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
  const accounts = Array.from(
    new Set(snapshot.items.map((item) => item.account)),
  );
  for (const account of accounts) {
    void queryClient.invalidateQueries({ queryKey: ["zones", account] });
  }
}

export function useZoneRefreshTask(taskId: string | null) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: taskId
      ? zoneRefreshTaskKey(taskId)
      : (["zone-refresh-task", "none"] as const),
    queryFn: async ({ signal }): Promise<ApiZoneRefreshSnapshot> => {
      if (!taskId) throw new Error("缺少刷新任务标识");
      return apiGet<ApiZoneRefreshSnapshot>(
        `/api/v1/zones/directory/refresh-tasks/${encodeURIComponent(taskId)}`,
        { signal },
      );
    },
    enabled: Boolean(taskId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
    refetchInterval: (current) => {
      const error = current.state.error;
      if (error instanceof ApiError && error.status === 404) return false;
      return isZoneRefreshActive(current.state.data?.status) ? 1_000 : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 300,
  });

  const lastRevision = useRef<number | null>(null);
  useEffect(() => {
    lastRevision.current = null;
  }, [taskId]);
  useEffect(() => {
    const data = query.data;
    if (!data) return;
    if (lastRevision.current !== null && lastRevision.current !== data.revision) {
      invalidateZoneRefreshCaches(queryClient, data);
    }
    lastRevision.current = data.revision;
  }, [query.data, queryClient]);

  const previousStatus = useRef<string | null>(null);
  const terminalHandled = useRef("");
  useEffect(() => {
    previousStatus.current = null;
    terminalHandled.current = "";
  }, [taskId]);
  useEffect(() => {
    const data = query.data;
    if (!data) return;
    const wasActive = isZoneRefreshActive(previousStatus.current ?? undefined);
    previousStatus.current = data.status;
    if (!isZoneRefreshTerminal(data.status)) return;
    const key = `${data.task_id}:${data.run_seq}:${data.status}:${data.finished_at}`;
    if (!wasActive && terminalHandled.current === key) return;
    terminalHandled.current = key;
    invalidateZoneRefreshCaches(queryClient, data);
  }, [query.data, queryClient]);

  return query;
}

export function useStartZoneRefreshTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiZoneRefreshCreatePayload,
    ): Promise<ApiZoneRefreshSnapshot> =>
      apiPost<ApiZoneRefreshSnapshot>(
        "/api/v1/zones/directory/refresh-tasks",
        payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneRefreshTaskKey(data.task_id), data);
    },
  });
}

export function useCancelZoneRefreshTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiZoneRefreshSnapshot> =>
      apiPost<ApiZoneRefreshSnapshot>(
        `/api/v1/zones/directory/refresh-tasks/${encodeURIComponent(taskId)}/cancel`,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneRefreshTaskKey(data.task_id), data);
    },
  });
}

export function useRetryZoneRefreshTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiZoneRefreshSnapshot> =>
      apiPost<ApiZoneRefreshSnapshot>(
        `/api/v1/zones/directory/refresh-tasks/${encodeURIComponent(taskId)}/retry`,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneRefreshTaskKey(data.task_id), data);
    },
  });
}

export function useZoneExportTask(taskId: string | null) {
  return useQuery({
    queryKey: taskId
      ? zoneExportTaskKey(taskId)
      : (["zone-export-task", "none"] as const),
    queryFn: async ({ signal }): Promise<ApiZoneExportSnapshot> => {
      if (!taskId) throw new Error("缺少导出任务标识");
      return apiGet<ApiZoneExportSnapshot>(
        `/api/v1/zones/directory/export-tasks/${encodeURIComponent(taskId)}`,
        { signal },
      );
    },
    enabled: Boolean(taskId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
    refetchInterval: (current) => {
      const error = current.state.error;
      if (error instanceof ApiError && error.status === 404) return false;
      return isZoneExportActive(current.state.data?.status) ? 1_000 : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 300,
  });
}

export function useStartZoneExportTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiZoneExportCreatePayload,
    ): Promise<ApiZoneExportSnapshot> =>
      apiPost<ApiZoneExportSnapshot>(
        "/api/v1/zones/directory/export-tasks",
        payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneExportTaskKey(data.task_id), data);
    },
  });
}

export function useCancelZoneExportTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiZoneExportSnapshot> =>
      apiPost<ApiZoneExportSnapshot>(
        `/api/v1/zones/directory/export-tasks/${encodeURIComponent(taskId)}/cancel`,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneExportTaskKey(data.task_id), data);
    },
  });
}

export function useRetryZoneExportTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiZoneExportSnapshot> =>
      apiPost<ApiZoneExportSnapshot>(
        `/api/v1/zones/directory/export-tasks/${encodeURIComponent(taskId)}/retry`,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(zoneExportTaskKey(data.task_id), data);
    },
  });
}

export type ZoneExportDownloadMeta = {
  filename: string;
  rows: number;
  errors: number;
  exportedAt: string;
};

export async function downloadZoneExportTask(
  taskId: string,
): Promise<ZoneExportDownloadMeta> {
  const meta = await downloadFileWithMeta(
    `/api/v1/zones/directory/export-tasks/${encodeURIComponent(taskId)}/download`,
    "zones_detail.csv",
  );
  const numberHeader = (name: string): number => {
    const value = Number(meta.headers.get(name) ?? 0);
    return Number.isFinite(value) ? value : 0;
  };
  return {
    filename: meta.filename,
    rows: numberHeader("x-zone-export-rows"),
    errors: numberHeader("x-zone-export-errors"),
    exportedAt: meta.headers.get("x-zone-export-exported-at") ?? "",
  };
}

export type DirectoryCsvMeta = {
  filename: string;
  revision: number;
  covered: number;
  missing: number;
  stale: number;
};

export type DirectoryOfflineCsvMeta = DirectoryCsvMeta & {
  rows: number;
  errors: number;
};

function headerNumber(headers: Headers, name: string): number {
  const value = Number(headers.get(name) ?? 0);
  return Number.isFinite(value) ? value : 0;
}

export async function downloadOfflineDirectoryCsv(
  params: {
    account?: string;
    filter?: string;
    status?: string;
    conditions?: string[];
    match?: "all" | "any";
  } = {},
): Promise<DirectoryOfflineCsvMeta> {
  const search = new URLSearchParams();
  if (params.account?.trim()) search.set("account", params.account.trim());
  if (params.filter?.trim()) search.set("filter", params.filter.trim());
  if (params.status && params.status !== "all") {
    search.set("status", params.status);
  }
  for (const condition of params.conditions ?? []) {
    if (condition.trim()) search.append("condition", condition.trim());
  }
  if (params.match === "any" && (params.conditions?.length ?? 0) >= 2) {
    search.set("match", "any");
  }
  const query = search.toString();
  const path = query
    ? `/api/v1/zones/directory/export-offline.csv?${query}`
    : "/api/v1/zones/directory/export-offline.csv";
  const meta = await downloadFileWithMeta(path, "zones_detail_offline.csv");
  return {
    filename: meta.filename,
    revision: headerNumber(meta.headers, "x-zone-directory-revision"),
    covered: headerNumber(meta.headers, "x-zone-directory-covered-count"),
    missing: headerNumber(meta.headers, "x-zone-directory-missing-count"),
    stale: headerNumber(meta.headers, "x-zone-directory-stale-count"),
    rows: headerNumber(meta.headers, "x-zone-export-rows"),
    errors: headerNumber(meta.headers, "x-zone-export-errors"),
  };
}

export type OfflineSelectedCsvMeta = {
  filename: string;
  revision: number;
  rows: number;
  errors: number;
};

export async function downloadOfflineSelectedCsv(
  items: Array<{ account: string; zone_id: string }>,
): Promise<OfflineSelectedCsvMeta> {
  const meta = await downloadPostFileWithMeta(
    "/api/v1/zones/directory/export-offline-selected.csv",
    "zones_detail_offline_selected.csv",
    { items },
  );
  return {
    filename: meta.filename,
    revision: headerNumber(meta.headers, "x-zone-directory-revision"),
    rows: headerNumber(meta.headers, "x-zone-export-rows"),
    errors: headerNumber(meta.headers, "x-zone-export-errors"),
  };
}

export async function downloadDirectoryCsv(params: {
  filter?: string;
  status?: string;
  conditions?: string[];
  match?: "all" | "any";
} = {}): Promise<DirectoryCsvMeta> {
  const search = new URLSearchParams();
  if (params.filter?.trim()) search.set("filter", params.filter.trim());
  if (params.status && params.status !== "all") {
    search.set("status", params.status);
  }
  for (const condition of params.conditions ?? []) {
    if (condition.trim()) search.append("condition", condition.trim());
  }
  if (params.match === "any" && (params.conditions?.length ?? 0) >= 2) {
    search.set("match", "any");
  }
  const query = search.toString();
  const path = query
    ? `/api/v1/zones/directory.csv?${query}`
    : "/api/v1/zones/directory.csv";
  const meta = await downloadFileWithMeta(path, "zones_all.csv");
  const numberHeader = (name: string): number => {
    const value = Number(meta.headers.get(name) ?? 0);
    return Number.isFinite(value) ? value : 0;
  };
  return {
    filename: meta.filename,
    revision: numberHeader("x-zone-directory-revision"),
    covered: numberHeader("x-zone-directory-covered-count"),
    missing: numberHeader("x-zone-directory-missing-count"),
    stale: numberHeader("x-zone-directory-stale-count"),
  };
}
