import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiEmailRoutingAddressResult,
  ApiEmailRoutingAddresses,
  ApiEmailRoutingCompleteResult,
  ApiEmailRoutingStatus,
} from "../../types";
import { apiGet, apiPost } from "../client";

export function useEmailRoutingAddresses(account: string, enabled = true) {
  return useQuery({
    queryKey: ["email-routing-addresses", account] as const,
    queryFn: async ({ signal }): Promise<ApiEmailRoutingAddresses> => {
      if (!account) return { account: "", total: 0, items: [] };
      return apiGet<ApiEmailRoutingAddresses>(
        `/api/v1/email-routing/addresses?account=${encodeURIComponent(account)}`,
        { signal, timeoutMs: 60_000 },
      );
    },
    enabled: Boolean(account) && enabled,
    staleTime: 15_000,
  });
}

export function useEmailRoutingStatus(account: string, zone: string) {
  return useQuery({
    queryKey: ["email-routing-status", account, zone] as const,
    queryFn: async ({ signal }): Promise<ApiEmailRoutingStatus> =>
      apiGet<ApiEmailRoutingStatus>(
        `/api/v1/email-routing/status?account=${encodeURIComponent(account)}&zone=${encodeURIComponent(zone)}`,
        { signal, timeoutMs: 60_000 },
      ),
    enabled: Boolean(account && zone),
    staleTime: 15_000,
  });
}

export function useAddEmailRoutingAddress() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      email: string;
    }): Promise<ApiEmailRoutingAddressResult> =>
      apiPost<ApiEmailRoutingAddressResult>(
        "/api/v1/email-routing/addresses",
        payload,
      ),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["email-routing-addresses", variables.account],
      });
    },
  });
}

export function useCompleteEmailRouting() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      email: string;
    }): Promise<ApiEmailRoutingCompleteResult> =>
      apiPost<ApiEmailRoutingCompleteResult>(
        "/api/v1/email-routing/complete",
        payload,
        { timeoutMs: 120_000 },
      ),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["email-routing-status", variables.account, variables.zone],
      });
      void queryClient.invalidateQueries({
        queryKey: ["email-routing-addresses", variables.account],
      });
    },
  });
}
