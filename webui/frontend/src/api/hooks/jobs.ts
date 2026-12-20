import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  ApiJob,
  ApiJobExports,
  ApiJobLogs,
  ApiJobResult,
  ApiPage,
  Job,
  JobSubmitPayload,
  PreviewRow,
} from "../../types";
import { apiGet, apiPost, downloadFile } from "../client";
import { mapJob, mapJobResult } from "./shared";

export function useJobs() {
  return useQuery({
    queryKey: ["jobs"] as const,
    queryFn: async ({ signal }): Promise<Job[]> => {
      const data = await apiGet<{ jobs: ApiJob[] }>("/api/v1/jobs", { signal });
      return (data.jobs ?? []).map(mapJob);
    },
    refetchInterval: (query) => {
      const jobs = query.state.data;
      if (!jobs) return false;
      return jobs.some(
        (job) => job.status === "running" || job.status === "pending",
      )
        ? 3_000
        : 20_000;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 3_000,
  });
}

export function useJob(jobId: string | null, enabled = true) {
  return useQuery({
    queryKey: ["job", jobId] as const,
    queryFn: async ({ signal }): Promise<Job | null> => {
      if (!jobId) return null;
      const data = await apiGet<ApiJob>(`/api/v1/jobs/${jobId}`, { signal });
      return mapJob(data);
    },
    enabled: Boolean(jobId) && enabled,
    refetchInterval: (query) => {
      const data = query.state.data;
      return data && (data.status === "running" || data.status === "pending")
        ? 2_000
        : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
  });
}

export function useJobResults(
  jobId: string | null,
  page: number,
  perPage: number,
  enabled: boolean,
  mode = "",
) {
  return useQuery({
    queryKey: ["job-results", jobId, page, perPage] as const,
    queryFn: async ({ signal }): Promise<{ rows: PreviewRow[]; total: number }> => {
      if (!jobId) return { rows: [], total: 0 };
      const data = await apiGet<ApiPage<ApiJobResult>>(
        `/api/v1/jobs/${jobId}/results?page=${page}&per_page=${perPage}`,
        { signal },
      );
      return {
        rows: (data.items ?? []).map((item, index) =>
          mapJobResult(item, index, mode),
        ),
        total: data.total ?? 0,
      };
    },
    enabled: Boolean(jobId) && enabled,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });
}

export function useJobLogs(jobId: string | null, live: boolean) {
  return useQuery({
    queryKey: ["job-logs", jobId] as const,
    queryFn: async ({ signal }): Promise<ApiJobLogs> => {
      if (!jobId) return { job_id: "", total: 0, offset: 0, logs: [] };
      return apiGet<ApiJobLogs>(`/api/v1/jobs/${jobId}/logs?offset=0&limit=500`, {
        signal,
      });
    },
    enabled: Boolean(jobId),
    refetchInterval: live ? 3_000 : false,
    refetchIntervalInBackground: false,
    staleTime: 1_000,
  });
}

export function useJobExports(jobId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["job-exports", jobId] as const,
    queryFn: async ({ signal }): Promise<ApiJobExports> => {
      if (!jobId) return { job_id: "", total: 0, items: [] };
      return apiGet<ApiJobExports>(`/api/v1/jobs/${jobId}/exports`, { signal });
    },
    enabled: Boolean(jobId) && enabled,
    staleTime: 10_000,
  });
}

export function useSubmitJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: JobSubmitPayload) =>
      apiPost<{ job_id: string }>("/api/v1/jobs", payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useExecuteJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (jobId: string) =>
      apiPost<{ job_id: string }>(`/api/v1/jobs/${jobId}/execute`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useRerunJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      jobId,
      failedOnly,
    }: {
      jobId: string;
      failedOnly: boolean;
    }) =>
      apiPost<{ job_id: string }>(
        `/api/v1/jobs/${jobId}/rerun?failed_only=${failedOnly ? "true" : "false"}`,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useCancelJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (jobId: string) =>
      apiPost<{ cancelled: boolean }>(`/api/v1/jobs/${jobId}/cancel`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export async function downloadFailuresCsv(jobId: string): Promise<void> {
  await downloadFile(
    `/api/v1/jobs/${jobId}/failures.csv`,
    `failures_${jobId}.csv`,
  );
}

export async function downloadAnomaliesCsv(jobId: string): Promise<void> {
  await downloadFile(
    `/api/v1/jobs/${jobId}/anomalies.csv`,
    `anomalies_${jobId}.csv`,
  );
}

export async function downloadJobExport(
  jobId: string,
  index: number,
  zone: string,
): Promise<void> {
  await downloadFile(
    `/api/v1/jobs/${jobId}/exports/${index}`,
    `export_${jobId}_${zone || index}.json`,
  );
}
