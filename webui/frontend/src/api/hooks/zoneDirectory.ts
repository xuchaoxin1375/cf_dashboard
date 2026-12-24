import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiDirectorySyncRequest,
  ApiDirectorySyncSnapshot,
  ApiZoneDirectorySnapshot,
} from "../../types";
import { apiGet, apiPost, downloadFileWithMeta } from "../client";

export const ZONE_DIRECTORY_KEY = ["zone-directory"] as const;
export const ZONE_DIRECTORY_SYNC_KEY = ["zone-directory-sync"] as const;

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

export type DirectoryCsvMeta = {
  filename: string;
  revision: number;
  covered: number;
  missing: number;
  stale: number;
};

export async function downloadDirectoryCsv(params: {
  filter?: string;
  status?: string;
} = {}): Promise<DirectoryCsvMeta> {
  const search = new URLSearchParams();
  if (params.filter?.trim()) search.set("filter", params.filter.trim());
  if (params.status && params.status !== "all") {
    search.set("status", params.status);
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
