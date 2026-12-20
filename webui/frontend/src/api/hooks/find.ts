import { useMutation, useQuery } from "@tanstack/react-query";
import type { ApiFindScan, ApiFindScanRequest } from "../../types";
import { apiGet, apiPost } from "../client";

export function useStartFindScan() {
  return useMutation({
    mutationFn: async (payload: ApiFindScanRequest): Promise<ApiFindScan> =>
      apiPost<ApiFindScan>("/api/v1/find/scans", payload, {
        timeoutMs: 30_000,
      }),
  });
}

export function useFindScan(scanId: string | null) {
  return useQuery({
    queryKey: ["find-scan", scanId] as const,
    queryFn: async ({ signal }): Promise<ApiFindScan | null> => {
      if (!scanId) return null;
      return apiGet<ApiFindScan>(
        `/api/v1/find/scans/${encodeURIComponent(scanId)}`,
        { signal },
      );
    },
    enabled: Boolean(scanId),
    refetchInterval: (query) => {
      const data = query.state.data;
      return data &&
        ["pending", "running", "cancelling"].includes(data.status)
        ? 1_000
        : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: false,
    staleTime: 500,
  });
}

export function useCancelFindScan() {
  return useMutation({
    mutationFn: async (scanId: string): Promise<ApiFindScan> =>
      apiPost<ApiFindScan>(
        `/api/v1/find/scans/${encodeURIComponent(scanId)}/cancel`,
      ),
  });
}

export function useContinueFindScan() {
  return useMutation({
    mutationFn: async (scanId: string): Promise<ApiFindScan> =>
      apiPost<ApiFindScan>(
        `/api/v1/find/scans/${encodeURIComponent(scanId)}/continue`,
      ),
  });
}
