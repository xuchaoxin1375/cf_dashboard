import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiEmailRoutingAddressResult,
  ApiEmailRoutingAddresses,
  ApiEmailRoutingCatchAllUpdateResult,
  ApiEmailRoutingCompleteResult,
  ApiEmailRoutingDisableResult,
  ApiEmailRoutingRuleDeleteResult,
  ApiEmailRoutingRuleMutationResult,
  ApiEmailRoutingSettingsResult,
  ApiEmailRoutingStatus,
} from "../../types";
import { apiDelete, apiGet, apiPost, apiPut } from "../client";

type QueryClientLike = ReturnType<typeof useQueryClient>;

function invalidateEmailRoutingQueries(
  queryClient: QueryClientLike,
  account: string,
  zone?: string,
) {
  void queryClient.invalidateQueries({
    queryKey: ["email-routing-addresses", account],
  });
  if (zone) {
    void queryClient.invalidateQueries({
      queryKey: ["email-routing-status", account, zone],
    });
  }
}

function invalidateZoneRecordQueries(
  queryClient: QueryClientLike,
  account: string,
  zone: string,
) {
  void queryClient.invalidateQueries({
    queryKey: ["records-bootstrap", account, zone],
  });
  void queryClient.invalidateQueries({
    queryKey: ["records-page", account, zone],
  });
}

export function useEmailRoutingAddresses(account: string, enabled = true) {
  return useQuery({
    queryKey: ["email-routing-addresses", account] as const,
    queryFn: async ({ signal }): Promise<ApiEmailRoutingAddresses> => {
      if (!account) {
        return { account: "", account_email: "", total: 0, items: [] };
      }
      return apiGet<ApiEmailRoutingAddresses>(
        `/api/v1/email-routing/addresses?account=${encodeURIComponent(account)}`,
        { signal, timeoutMs: 60_000 },
      );
    },
    enabled: Boolean(account) && enabled,
    staleTime: 15_000,
  });
}

export function useEmailRoutingStatus(
  account: string,
  zone: string,
  enabled = true,
) {
  return useQuery({
    queryKey: ["email-routing-status", account, zone] as const,
    queryFn: async ({ signal }): Promise<ApiEmailRoutingStatus> =>
      apiGet<ApiEmailRoutingStatus>(
        `/api/v1/email-routing/status?account=${encodeURIComponent(account)}&zone=${encodeURIComponent(zone)}`,
        { signal, timeoutMs: 60_000 },
      ),
    enabled: Boolean(account && zone) && enabled,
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
      invalidateEmailRoutingQueries(queryClient, variables.account);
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
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
      invalidateZoneRecordQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}

export function useDisableEmailRouting() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
    }): Promise<ApiEmailRoutingDisableResult> =>
      apiPost<ApiEmailRoutingDisableResult>(
        "/api/v1/email-routing/disable",
        payload,
        { timeoutMs: 120_000 },
      ),
    onSuccess: (data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
      if (data.changed) {
        invalidateZoneRecordQueries(
          queryClient,
          variables.account,
          variables.zone,
        );
      }
    },
  });
}

export function useUpdateEmailRoutingSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      support_subaddress: boolean;
    }): Promise<ApiEmailRoutingSettingsResult> =>
      apiPut<ApiEmailRoutingSettingsResult>(
        "/api/v1/email-routing/settings",
        payload,
      ),
    onSuccess: (_data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}

export function useSetEmailRoutingCatchAll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      enabled: boolean;
      email?: string;
    }): Promise<ApiEmailRoutingCatchAllUpdateResult> =>
      apiPut<ApiEmailRoutingCatchAllUpdateResult>(
        "/api/v1/email-routing/catch-all",
        payload,
      ),
    onSuccess: (_data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}

export function useCreateEmailRoutingRule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      address: string;
      forward_to: string;
      enabled: boolean;
      name?: string;
    }): Promise<ApiEmailRoutingRuleMutationResult> =>
      apiPost<ApiEmailRoutingRuleMutationResult>(
        "/api/v1/email-routing/rules",
        payload,
      ),
    onSuccess: (_data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}

export function useUpdateEmailRoutingRule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      ruleId: string;
      address?: string;
      forward_to?: string;
      enabled?: boolean;
    }): Promise<ApiEmailRoutingRuleMutationResult> => {
      const { ruleId, ...body } = payload;
      return apiPut<ApiEmailRoutingRuleMutationResult>(
        `/api/v1/email-routing/rules/${encodeURIComponent(ruleId)}`,
        body,
      );
    },
    onSuccess: (_data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}

export function useDeleteEmailRoutingRule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      account: string;
      zone: string;
      ruleId: string;
    }): Promise<ApiEmailRoutingRuleDeleteResult> =>
      apiDelete<ApiEmailRoutingRuleDeleteResult>(
        `/api/v1/email-routing/rules/${encodeURIComponent(payload.ruleId)}?account=${encodeURIComponent(payload.account)}&zone=${encodeURIComponent(payload.zone)}`,
      ),
    onSuccess: (_data, variables) => {
      invalidateEmailRoutingQueries(
        queryClient,
        variables.account,
        variables.zone,
      );
    },
  });
}
