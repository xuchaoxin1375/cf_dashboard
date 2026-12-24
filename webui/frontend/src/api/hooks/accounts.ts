import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Account, ApiAccount, ApiZone, Zone } from "../../types";
import { apiGet, apiPost } from "../client";
import { fetchAll, mapAccount, mapZone } from "./shared";

export function useAccounts() {
  return useQuery({
    queryKey: ["accounts"] as const,
    queryFn: async ({ signal }): Promise<Account[]> => {
      const data = await apiGet<{ items: ApiAccount[] }>("/api/v1/accounts", {
        signal,
      });
      return (data.items ?? []).map(mapAccount);
    },
    staleTime: 5 * 60_000,
  });
}

export function useZones(account: string, enabled = true) {
  return useQuery({
    queryKey: ["zones", account] as const,
    queryFn: async ({ signal }): Promise<Zone[]> => {
      if (!account) return [];
      const items = await fetchAll<ApiZone>(
        "/api/v1/zones",
        { account, status: "all" },
        signal,
      );
      return items.map(mapZone);
    },
    // 账号内域名列表只在需要时读取：打开顶栏域名切换器、域名管理页或邮箱转发。
    enabled: Boolean(account) && enabled,
    staleTime: 60_000,
  });
}

export async function requestZoneActivation(
  payload: { account: string; zone: string },
  signal?: AbortSignal,
): Promise<{ triggered: boolean }> {
  return apiPost<{ triggered: boolean }>(
    "/api/v1/zones/activation-check",
    payload,
    { signal },
  );
}

export type ZoneDeleteResult = {
  account: string;
  zone: string;
  zone_id: string;
  deleted: boolean;
};

export async function requestZoneDelete(
  payload: { account: string; zone: string; zone_id?: string },
  signal?: AbortSignal,
): Promise<ZoneDeleteResult> {
  return apiPost<ZoneDeleteResult>("/api/v1/zones/delete", payload, {
    signal,
  });
}

export function useZoneActivationCheck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { account: string; zone: string }) =>
      requestZoneActivation(payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["zones", variables.account],
      });
    },
  });
}
