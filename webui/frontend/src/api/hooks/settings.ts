import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApiZoneDirectorySettings,
  ApiZoneDirectorySettingsUpdate,
} from "../../types";
import { apiGet, apiPut } from "../client";
import { ZONE_DIRECTORY_KEY } from "./zoneDirectory";

export const ZONE_DIRECTORY_SETTINGS_KEY = [
  "settings",
  "zone-directory",
] as const;

export function useZoneDirectorySettings(enabled = true) {
  return useQuery({
    queryKey: ZONE_DIRECTORY_SETTINGS_KEY,
    queryFn: async ({ signal }): Promise<ApiZoneDirectorySettings> =>
      apiGet<ApiZoneDirectorySettings>("/api/v1/settings/zone-directory", {
        signal,
      }),
    enabled,
    staleTime: 30_000,
    refetchOnWindowFocus: true,
  });
}

export function useSaveZoneDirectorySettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      payload: ApiZoneDirectorySettingsUpdate,
    ): Promise<ApiZoneDirectorySettings> =>
      apiPut<ApiZoneDirectorySettings>(
        "/api/v1/settings/zone-directory",
        payload,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(ZONE_DIRECTORY_SETTINGS_KEY, data);
      void queryClient.invalidateQueries({ queryKey: ZONE_DIRECTORY_KEY });
    },
  });
}
