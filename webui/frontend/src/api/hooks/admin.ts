import { useMutation, useQuery } from "@tanstack/react-query";
import type {
  ApiAuditRow,
  ApiHistoryRow,
  ApiPageResult,
  ApiResumeUpload,
  ApiWhitelistUpload,
} from "../../types";
import { apiGet, apiUpload, downloadFile, downloadPostFile } from "../client";

export function useHistory(enabled: boolean, limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["history", limit, offset] as const,
    queryFn: async ({ signal }): Promise<ApiPageResult<ApiHistoryRow>> =>
      apiGet<ApiPageResult<ApiHistoryRow>>(
        `/api/v1/history?limit=${limit}&offset=${offset}`,
        { signal },
      ),
    enabled,
    staleTime: 30_000,
  });
}

export function useAudit(enabled: boolean, limit = 50, offset = 0) {
  return useQuery({
    queryKey: ["audit", limit, offset] as const,
    queryFn: async ({ signal }): Promise<ApiPageResult<ApiAuditRow>> =>
      apiGet<ApiPageResult<ApiAuditRow>>(
        `/api/v1/audit?limit=${limit}&offset=${offset}`,
        { signal },
      ),
    enabled,
    staleTime: 30_000,
  });
}

export function useUploadWhitelist() {
  return useMutation({
    mutationFn: async (file: File): Promise<ApiWhitelistUpload> =>
      apiUpload<ApiWhitelistUpload>("/api/v1/whitelist-upload", file),
  });
}

export function useUploadResume() {
  return useMutation({
    mutationFn: async (file: File): Promise<ApiResumeUpload> =>
      apiUpload<ApiResumeUpload>("/api/v1/resume-upload", file),
  });
}

export async function downloadZoneCsv(account: string): Promise<void> {
  await downloadFile(
    `/api/v1/zones.csv?account=${encodeURIComponent(account)}&status=all`,
    `zones_${account}.csv`,
  );
}

export async function downloadRecordsJson(payload: {
  account: string;
  zone: string;
  ids?: string[];
  type?: string;
  search?: string;
  proxied?: string;
  conditions?: string[];
  match?: "all" | "any";
}): Promise<void> {
  await downloadPostFile(
    "/api/v1/records/export",
    `records_${payload.zone}.json`,
    {
      account: payload.account,
      zone: payload.zone,
      ids: payload.ids ?? [],
      type: payload.type ?? "ALL",
      search: payload.search ?? "",
      proxied: payload.proxied ?? "all",
      conditions: payload.conditions ?? [],
      match: payload.match ?? "all",
    },
  );
}
