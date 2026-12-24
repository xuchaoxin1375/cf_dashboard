import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiMovedRemovalCreatePayload,
  ApiMovedRemovalSnapshot,
  ApiMovedRemovalTarget,
} from "../../types";
import { ApiError, apiGet, apiPost } from "../client";

export function useStartMovedRemovalTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiMovedRemovalCreatePayload,
    ): Promise<ApiMovedRemovalSnapshot> =>
      apiPost<ApiMovedRemovalSnapshot>(
        "/api/v1/zones/moved-removal-tasks",
        payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(["moved-removal", data.task_id], data);
    },
  });
}

export function useMovedRemovalTask(taskId: string | null) {
  return useQuery({
    queryKey: ["moved-removal", taskId] as const,
    queryFn: async ({ signal }): Promise<ApiMovedRemovalSnapshot | null> => {
      if (!taskId) return null;
      return apiGet<ApiMovedRemovalSnapshot>(
        `/api/v1/zones/moved-removal-tasks/${encodeURIComponent(taskId)}`,
        { signal },
      );
    },
    enabled: Boolean(taskId),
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
        ["pending", "scanning", "deleting", "cancelling"].includes(data.status)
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

function useMovedRemovalAction(
  mutationFn: (taskId: string) => Promise<ApiMovedRemovalSnapshot>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiMovedRemovalSnapshot> =>
      mutationFn(taskId),
    onSuccess: (data) => {
      queryClient.setQueryData(["moved-removal", data.task_id], data);
    },
  });
}

export function useConfirmMovedRemovalTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      taskId: string;
      targets: ApiMovedRemovalTarget[];
    }): Promise<ApiMovedRemovalSnapshot> =>
      apiPost<ApiMovedRemovalSnapshot>(
        `/api/v1/zones/moved-removal-tasks/${encodeURIComponent(payload.taskId)}/confirm`,
        { targets: payload.targets },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(["moved-removal", data.task_id], data);
    },
  });
}

export function useCancelMovedRemovalTask() {
  return useMovedRemovalAction(
    (taskId) =>
      apiPost<ApiMovedRemovalSnapshot>(
        `/api/v1/zones/moved-removal-tasks/${encodeURIComponent(taskId)}/cancel`,
      ),
  );
}

export function useRetryMovedRemovalTask() {
  return useMovedRemovalAction(
    (taskId) =>
      apiPost<ApiMovedRemovalSnapshot>(
        `/api/v1/zones/moved-removal-tasks/${encodeURIComponent(taskId)}/retry`,
      ),
  );
}
