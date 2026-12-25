import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiListRemovalCreatePayload,
  ApiListRemovalPreview,
  ApiListRemovalSnapshot,
  ApiListRemovalTarget,
} from "../../types";
import { ApiError, apiGet, apiPost, apiPostText } from "../client";

export function usePreviewListRemoval() {
  return useMutation({
    mutationFn: async (text: string): Promise<ApiListRemovalPreview> =>
      apiPostText<ApiListRemovalPreview>(
        "/api/v1/zones/list-removal-preview",
        text,
        { timeoutMs: 30_000 },
      ),
  });
}

export function useStartListRemovalTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiListRemovalCreatePayload,
    ): Promise<ApiListRemovalSnapshot> =>
      apiPost<ApiListRemovalSnapshot>(
        "/api/v1/zones/list-removal-tasks",
        payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(["list-removal", data.task_id], data);
    },
  });
}

export function useListRemovalTask(taskId: string | null) {
  return useQuery({
    queryKey: ["list-removal", taskId] as const,
    queryFn: async ({ signal }): Promise<ApiListRemovalSnapshot | null> => {
      if (!taskId) return null;
      return apiGet<ApiListRemovalSnapshot>(
        `/api/v1/zones/list-removal-tasks/${encodeURIComponent(taskId)}`,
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

function useListRemovalAction(
  mutationFn: (taskId: string) => Promise<ApiListRemovalSnapshot>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string): Promise<ApiListRemovalSnapshot> =>
      mutationFn(taskId),
    onSuccess: (data) => {
      queryClient.setQueryData(["list-removal", data.task_id], data);
    },
  });
}

export function useConfirmListRemovalTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      taskId: string;
      targets: ApiListRemovalTarget[];
    }): Promise<ApiListRemovalSnapshot> =>
      apiPost<ApiListRemovalSnapshot>(
        `/api/v1/zones/list-removal-tasks/${encodeURIComponent(payload.taskId)}/confirm`,
        { targets: payload.targets },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(["list-removal", data.task_id], data);
    },
  });
}

export function useCancelListRemovalTask() {
  return useListRemovalAction(
    (taskId) =>
      apiPost<ApiListRemovalSnapshot>(
        `/api/v1/zones/list-removal-tasks/${encodeURIComponent(taskId)}/cancel`,
      ),
  );
}

export function useRetryListRemovalTask() {
  return useListRemovalAction(
    (taskId) =>
      apiPost<ApiListRemovalSnapshot>(
        `/api/v1/zones/list-removal-tasks/${encodeURIComponent(taskId)}/retry`,
      ),
  );
}
