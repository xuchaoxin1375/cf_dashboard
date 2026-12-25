import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiFindBatchRequest,
  ApiFindBatchSnapshot,
  ApiFindDomainsPreview,
} from "../../types";
import { apiGet, apiPost, apiPostText } from "../client";

const BATCH_QUERY_KEY = "find-batch-scan" as const;

export function usePreviewFindDomains() {
  return useMutation({
    mutationFn: async (text: string): Promise<ApiFindDomainsPreview> =>
      apiPostText<ApiFindDomainsPreview>(
        "/api/v1/find/domains-preview",
        text,
        { timeoutMs: 30_000 },
      ),
  });
}

export function useStartFindBatch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiFindBatchRequest,
    ): Promise<ApiFindBatchSnapshot> =>
      apiPost<ApiFindBatchSnapshot>("/api/v1/find/batch-scans", payload, {
        timeoutMs: 30_000,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData([BATCH_QUERY_KEY, data.scan_id], data);
    },
  });
}

export function useFindBatchScan(scanId: string | null) {
  return useQuery({
    queryKey: [BATCH_QUERY_KEY, scanId] as const,
    queryFn: async ({ signal }): Promise<ApiFindBatchSnapshot | null> => {
      if (!scanId) return null;
      return apiGet<ApiFindBatchSnapshot>(
        `/api/v1/find/batch-scans/${encodeURIComponent(scanId)}`,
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

function useFindBatchAction(
  action: (scanId: string) => Promise<ApiFindBatchSnapshot>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: (data) => {
      queryClient.setQueryData([BATCH_QUERY_KEY, data.scan_id], data);
    },
  });
}

export function useCancelFindBatch() {
  return useFindBatchAction((scanId) =>
    apiPost<ApiFindBatchSnapshot>(
      `/api/v1/find/batch-scans/${encodeURIComponent(scanId)}/cancel`,
    ),
  );
}

export function useContinueFindBatch() {
  return useFindBatchAction((scanId) =>
    apiPost<ApiFindBatchSnapshot>(
      `/api/v1/find/batch-scans/${encodeURIComponent(scanId)}/continue`,
    ),
  );
}
