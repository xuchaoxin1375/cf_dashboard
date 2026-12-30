import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type {
  ApiSiteProbeAnalyticsRange,
  ApiSiteProbeAnalyticsResponse,
  ApiSiteProbeAnalyticsRunListResponse,
  ApiSiteProbeAnalyticsRunSitesResponse,
  ApiSiteProbeAnalyticsTrigger,
  ApiSiteProbeBulkCreate,
  ApiSiteProbeBulkDeleteResponse,
  ApiSiteProbeBulkResponse,
  ApiSiteProbeBulkStatusResponse,
  ApiSiteProbeDeleteResponse,
  ApiSiteProbeEgressOverride,
  ApiSiteProbeHistoryResponse,
  ApiSiteProbeModeOverride,
  ApiSiteProbeOkStandardOverride,
  ApiSiteProbeOverview,
  ApiSiteProbeProxyConfig,
  ApiSiteProbeProxyDiscoverResponse,
  ApiSiteProbeProxyTestRequest,
  ApiSiteProbeProxyTestResponse,
  ApiSiteProbeProxyUpdate,
  ApiSiteProbeRun,
  ApiSiteProbeRunCreate,
  ApiSiteProbeRunListResponse,
  ApiSiteProbeSettings,
  ApiSiteProbeSettingsUpdate,
  ApiSiteProbeSite,
} from "../../types";
import { ApiError, apiDelete, apiGet, apiPatch, apiPost, apiPut } from "../client";

export const SITE_PROBES_KEY = ["site-probes"] as const;
export const SITE_PROBE_PROXY_KEY = ["site-probe-proxy"] as const;
export const SITE_PROBE_RUNS_KEY = ["site-probe-runs"] as const;
export const SITE_PROBE_ANALYTICS_KEY = ["site-probe-analytics"] as const;

export function siteProbeAnalyticsRunSitesKey(runId: string) {
  return ["site-probe-analytics-run-sites", runId] as const;
}

export function siteProbeRunKey(runId: string) {
  return ["site-probe-run", runId] as const;
}

export function siteProbeHistoryKey(siteId: number) {
  return ["site-probe-history", siteId] as const;
}

export function isSiteProbeRunActive(status: string | undefined): boolean {
  return status === "running" || status === "cancelling";
}

export function isSiteProbeRunTerminal(status: string | undefined): boolean {
  return (
    status === "done" ||
    status === "cancelled" ||
    status === "failed" ||
    status === "interrupted"
  );
}

export function useSiteProbes() {
  return useQuery({
    queryKey: SITE_PROBES_KEY,
    queryFn: async ({ signal }): Promise<ApiSiteProbeOverview> =>
      apiGet<ApiSiteProbeOverview>("/api/v1/site-probes/sites", { signal }),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      return data.active_run ||
        (data.active_single_runs?.length ?? 0) > 0
        ? 1_000
        : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 500,
  });
}

export function useSiteProbeRuns(params: {
  status?: string;
  q?: string;
  limit?: number;
  offset?: number;
  sort?: string;
  order?: string;
} = {}) {
  const status = params.status ?? "";
  const q = params.q ?? "";
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  const sort = params.sort ?? "";
  const order = params.order ?? "";
  return useQuery({
    queryKey: [...SITE_PROBE_RUNS_KEY, status, q, limit, offset, sort, order],
    queryFn: async ({ signal }): Promise<ApiSiteProbeRunListResponse> => {
      const search = new URLSearchParams();
      if (status) search.set("status", status);
      if (q.trim()) search.set("q", q.trim());
      search.set("limit", String(limit));
      search.set("offset", String(offset));
      if (sort) search.set("sort", sort);
      if (order) search.set("order", order);
      return apiGet<ApiSiteProbeRunListResponse>(
        `/api/v1/site-probes/runs?${search.toString()}`,
        { signal },
      );
    },
    placeholderData: keepPreviousData,
    staleTime: 1_000,
    refetchOnWindowFocus: true,
  });
}

export function useSiteProbeAnalytics(params: {
  range: ApiSiteProbeAnalyticsRange;
  trigger: ApiSiteProbeAnalyticsTrigger;
}) {
  const tzOffset = -new Date().getTimezoneOffset();
  return useQuery({
    queryKey: [
      ...SITE_PROBE_ANALYTICS_KEY,
      "availability",
      params.range,
      params.trigger,
      tzOffset,
    ],
    queryFn: async ({ signal }): Promise<ApiSiteProbeAnalyticsResponse> => {
      const search = new URLSearchParams({
        range: params.range,
        trigger: params.trigger,
        tz_offset_minutes: String(tzOffset),
      });
      return apiGet<ApiSiteProbeAnalyticsResponse>(
        `/api/v1/site-probes/analytics/availability?${search.toString()}`,
        { signal },
      );
    },
    placeholderData: keepPreviousData,
    staleTime: 5_000,
    refetchOnWindowFocus: true,
  });
}

export function useSiteProbeAnalyticsRuns(params: {
  range: ApiSiteProbeAnalyticsRange;
  trigger: ApiSiteProbeAnalyticsTrigger;
  limit?: number;
  offset?: number;
}) {
  const limit = params.limit ?? 20;
  const offset = params.offset ?? 0;
  return useQuery({
    queryKey: [
      ...SITE_PROBE_ANALYTICS_KEY,
      "runs",
      params.range,
      params.trigger,
      limit,
      offset,
    ],
    queryFn: async ({ signal }): Promise<ApiSiteProbeAnalyticsRunListResponse> => {
      const search = new URLSearchParams({
        range: params.range,
        trigger: params.trigger,
        limit: String(limit),
        offset: String(offset),
      });
      return apiGet<ApiSiteProbeAnalyticsRunListResponse>(
        `/api/v1/site-probes/analytics/runs?${search.toString()}`,
        { signal },
      );
    },
    placeholderData: keepPreviousData,
    staleTime: 5_000,
    refetchOnWindowFocus: true,
  });
}

export function useSiteProbeAnalyticsRunSites(runId: string | null) {
  return useQuery({
    queryKey: runId
      ? siteProbeAnalyticsRunSitesKey(runId)
      : ["site-probe-analytics-run-sites", "idle"],
    queryFn: async ({ signal }): Promise<ApiSiteProbeAnalyticsRunSitesResponse> => {
      if (!runId) throw new Error("缺少轮次标识");
      return apiGet<ApiSiteProbeAnalyticsRunSitesResponse>(
        `/api/v1/site-probes/analytics/runs/${encodeURIComponent(runId)}/sites`,
        { signal },
      );
    },
    enabled: Boolean(runId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
    staleTime: 5_000,
    refetchOnWindowFocus: true,
  });
}

export function useSiteProbeRun(runId: string | null) {
  return useQuery({
    queryKey: runId ? siteProbeRunKey(runId) : ["site-probe-run", "idle"],
    queryFn: async ({ signal }): Promise<ApiSiteProbeRun> => {
      if (!runId) throw new Error("缺少轮次标识");
      return apiGet<ApiSiteProbeRun>(
        `/api/v1/site-probes/runs/${encodeURIComponent(runId)}`,
        { signal },
      );
    },
    enabled: Boolean(runId),
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
    refetchInterval: (query) => {
      const error = query.state.error;
      if (error instanceof ApiError && error.status === 404) return false;
      return isSiteProbeRunActive(query.state.data?.status) ? 1_000 : false;
    },
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    staleTime: 300,
  });
}

export function useSiteProbeHistory(siteId: number | null) {
  return useQuery({
    queryKey: siteId !== null ? siteProbeHistoryKey(siteId) : ["site-probe-history", "none"],
    queryFn: async ({ signal }): Promise<ApiSiteProbeHistoryResponse> => {
      if (siteId === null) throw new Error("缺少站点标识");
      return apiGet<ApiSiteProbeHistoryResponse>(
        `/api/v1/site-probes/sites/${encodeURIComponent(String(siteId))}/history?limit=50`,
        { signal },
      );
    },
    enabled: siteId !== null,
    retry: (failureCount, error) => {
      if (error instanceof ApiError && error.status === 404) return false;
      return failureCount < 1;
    },
    staleTime: 2_000,
  });
}

export function useAddSiteProbe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      host: string;
      note: string;
    }): Promise<ApiSiteProbeSite> =>
      apiPost<ApiSiteProbeSite>("/api/v1/site-probes/sites", payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
    },
  });
}

export function useBulkAddSiteProbes() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiSiteProbeBulkCreate | string,
    ): Promise<ApiSiteProbeBulkResponse> =>
      apiPost<ApiSiteProbeBulkResponse>(
        "/api/v1/site-probes/sites/bulk",
        typeof payload === "string" ? { content: payload } : payload,
        { timeoutMs: 30_000 },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
    },
  });
}

export function useUpdateSiteProbe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      siteId: number;
      note?: string;
      enabled?: boolean;
      probe_mode_override?: ApiSiteProbeModeOverride;
      probe_path_override?: string;
      ok_standard_override?: ApiSiteProbeOkStandardOverride;
      egress_override?: ApiSiteProbeEgressOverride;
    }): Promise<ApiSiteProbeSite> => {
      const { siteId, ...patch } = payload;
      return apiPatch<ApiSiteProbeSite>(
        `/api/v1/site-probes/sites/${encodeURIComponent(String(siteId))}`,
        patch,
      );
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({
        queryKey: siteProbeHistoryKey(variables.siteId),
      });
    },
  });
}

export function useBulkSiteProbeStatus() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: {
      site_ids: number[];
      enabled: boolean;
    }): Promise<ApiSiteProbeBulkStatusResponse> =>
      apiPost<ApiSiteProbeBulkStatusResponse>(
        "/api/v1/site-probes/sites/bulk-status",
        payload,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
    },
  });
}

export function useBulkDeleteSiteProbes() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      siteIds: number[],
    ): Promise<ApiSiteProbeBulkDeleteResponse> =>
      apiPost<ApiSiteProbeBulkDeleteResponse>(
        "/api/v1/site-probes/sites/bulk-delete",
        { site_ids: siteIds },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({
        queryKey: ["site-probe-history"],
      });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
    },
  });
}

export function useDeleteSiteProbe() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (siteId: number): Promise<ApiSiteProbeDeleteResponse> =>
      apiDelete<ApiSiteProbeDeleteResponse>(
        `/api/v1/site-probes/sites/${encodeURIComponent(String(siteId))}`,
      ),
    onSuccess: (_data, siteId) => {
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      queryClient.removeQueries({ queryKey: siteProbeHistoryKey(siteId) });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
    },
  });
}

export function useStartSiteProbeRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiSiteProbeRunCreate = {},
    ): Promise<ApiSiteProbeRun> =>
      apiPost<ApiSiteProbeRun>("/api/v1/site-probes/runs", payload, {
        timeoutMs: 30_000,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(siteProbeRunKey(data.run_id), data);
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
    },
  });
}

export function useCancelSiteProbeRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (runId: string): Promise<ApiSiteProbeRun> =>
      apiPost<ApiSiteProbeRun>(
        `/api/v1/site-probes/runs/${encodeURIComponent(runId)}/cancel`,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(siteProbeRunKey(data.run_id), data);
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
    },
  });
}

export function useRetrySiteProbeRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (runId: string): Promise<ApiSiteProbeRun> =>
      apiPost<ApiSiteProbeRun>(
        `/api/v1/site-probes/runs/${encodeURIComponent(runId)}/retry`,
        undefined,
        { timeoutMs: 30_000 },
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(siteProbeRunKey(data.run_id), data);
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
      void queryClient.invalidateQueries({ queryKey: SITE_PROBE_RUNS_KEY });
    },
  });
}

export function useUpdateSiteProbeSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiSiteProbeSettingsUpdate,
    ): Promise<ApiSiteProbeSettings> =>
      apiPut<ApiSiteProbeSettings>(
        "/api/v1/site-probes/settings",
        payload,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData<ApiSiteProbeOverview>(
        SITE_PROBES_KEY,
        (current) => (current ? { ...current, settings: data } : current),
      );
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
    },
  });
}

export function useSiteProbeProxy(enabled = true) {
  return useQuery({
    queryKey: SITE_PROBE_PROXY_KEY,
    queryFn: async ({ signal }): Promise<ApiSiteProbeProxyConfig> =>
      apiGet<ApiSiteProbeProxyConfig>("/api/v1/site-probes/proxy", {
        signal,
      }),
    enabled,
    staleTime: 2_000,
    refetchOnWindowFocus: false,
  });
}

export function useUpdateSiteProbeProxy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiSiteProbeProxyUpdate,
    ): Promise<ApiSiteProbeProxyConfig> =>
      apiPut<ApiSiteProbeProxyConfig>(
        "/api/v1/site-probes/proxy",
        payload,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(SITE_PROBE_PROXY_KEY, data);
      void queryClient.invalidateQueries({ queryKey: SITE_PROBES_KEY });
    },
  });
}

export function useTestSiteProbeProxy() {
  return useMutation({
    mutationFn: async (
      payload: ApiSiteProbeProxyTestRequest,
    ): Promise<ApiSiteProbeProxyTestResponse> =>
      apiPost<ApiSiteProbeProxyTestResponse>(
        "/api/v1/site-probes/proxy/test",
        payload,
        { timeoutMs: 120_000 },
      ),
  });
}

export function useDiscoverSiteProbeProxy() {
  return useMutation({
    mutationFn: async ({
      dohProvider,
      verifyConnectivity,
    }: {
      dohProvider: ApiSiteProbeProxyTestRequest["doh_provider"];
      verifyConnectivity: boolean;
    }): Promise<ApiSiteProbeProxyDiscoverResponse> => {
      const params = new URLSearchParams({
        doh_provider: dohProvider,
        verify_connectivity: verifyConnectivity ? "true" : "false",
      });
      return apiGet<ApiSiteProbeProxyDiscoverResponse>(
        `/api/v1/site-probes/proxy/discover?${params.toString()}`,
        { timeoutMs: 120_000 },
      );
    },
  });
}
