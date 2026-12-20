import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiZoneBatchCreatePayload,
  ApiZoneBatchSnapshot,
} from "../../types";
import { ApiError, apiGet, apiPost } from "../client";

export function useStartZoneBatchTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiZoneBatchCreatePayload,
    ): Promise<ApiZoneBatchSnapshot> =>
      apiPost<ApiZoneBatchSnapshot>("/api/v1/zones/batch-tasks", payload, {
        timeoutMs: 30_000,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(["zone-batch", data.batch_id], data);
    },
  });
}

export function useZoneBatchTask(batchId: string | null) {
  return useQuery({
    queryKey: ["zone-batch", batchId] as const,
    queryFn: async ({ signal }): Promise<ApiZoneBatchSnapshot | null> => {
      if (!batchId) return null;
      return apiGet<ApiZoneBatchSnapshot>(
        `/api/v1/zones/batch-tasks/${encodeURIComponent(batchId)}`,
        { signal },
      );
    },
    enabled: Boolean(batchId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 2;
    },
    refetchInterval: (query) => {
      const error = query.state.error;
      if (error instanceof ApiError && error.status === 404) return false;
      const data = query.state.data;
      if (
        data &&
        ["pending", "running", "cancelling"].includes(data.status)
      ) {
        return 1_000;
      }
      return false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 300,
  });
}

function useZoneBatchAction(endpoint: (batchId: string) => string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (batchId: string): Promise<ApiZoneBatchSnapshot> =>
      apiPost<ApiZoneBatchSnapshot>(endpoint(batchId)),
    onSuccess: (data) => {
      queryClient.setQueryData(["zone-batch", data.batch_id], data);
    },
  });
}

export function useCancelZoneBatchTask() {
  return useZoneBatchAction(
    (batchId) =>
      `/api/v1/zones/batch-tasks/${encodeURIComponent(batchId)}/cancel`,
  );
}

export function useContinueZoneBatchTask() {
  return useZoneBatchAction(
    (batchId) =>
      `/api/v1/zones/batch-tasks/${encodeURIComponent(batchId)}/continue`,
  );
}

export function useRetryZoneBatchTask() {
  return useZoneBatchAction(
    (batchId) =>
      `/api/v1/zones/batch-tasks/${encodeURIComponent(batchId)}/retry`,
  );
}
