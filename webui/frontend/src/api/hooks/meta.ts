import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiMeta,
  ApiPasswordChange,
  ApiPasswordChangeResult,
  ApiProxySettings,
  ApiProxyTestRequest,
  ApiProxyTestResponse,
  ApiProxyUpdate,
} from "../../types";
import { apiGet, apiPost, apiPut } from "../client";

export function useMeta() {
  return useQuery({
    queryKey: ["meta"] as const,
    queryFn: async (): Promise<ApiMeta | null> => apiGet<ApiMeta>("/api/v1/meta"),
    staleTime: 5 * 60_000,
  });
}

export function useChangePassword() {
  return useMutation({
    mutationFn: async (
      payload: ApiPasswordChange,
    ): Promise<ApiPasswordChangeResult> =>
      apiPost<ApiPasswordChangeResult>("/api/v1/auth/password", payload),
  });
}

export function useProxySettings(enabled: boolean) {
  return useQuery({
    queryKey: ["proxy-settings"] as const,
    queryFn: async ({ signal }): Promise<ApiProxySettings> =>
      apiGet<ApiProxySettings>("/api/v1/proxy", { signal }),
    enabled,
    staleTime: 10_000,
  });
}

export function useUpdateProxySettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: ApiProxyUpdate): Promise<ApiProxySettings> =>
      apiPut<ApiProxySettings>("/api/v1/proxy", payload),
    onSuccess: (data) => {
      queryClient.setQueryData(["proxy-settings"], data);
      queryClient.setQueryData<ApiMeta | null>(["meta"], (current) =>
        current
          ? {
              ...current,
              proxy: {
                mode: data.mode,
                count: data.count,
                total: data.total,
                enabled: data.enabled,
                enabled_count: data.enabled_count,
              },
            }
          : current,
      );
      void queryClient.invalidateQueries({ queryKey: ["meta"] });
    },
  });
}

export function useTestProxySettings() {
  return useMutation({
    mutationFn: async (
      payload: ApiProxyTestRequest,
    ): Promise<ApiProxyTestResponse> =>
      apiPost<ApiProxyTestResponse>("/api/v1/proxy/test", payload, {
        timeoutMs: 120_000,
      }),
  });
}
