export type SiteProbeTab = "sites" | "runs" | "analytics" | "egress";

export const SITE_PROBE_TABS: readonly SiteProbeTab[] = [
  "sites",
  "runs",
  "analytics",
  "egress",
];

export const SITE_PROBE_TAB_STORAGE_KEY = "cf-site-probes-tab";
export const SITE_PROBE_TAB_QUERY_KEY = "tab";

export function isSiteProbeTab(value: unknown): value is SiteProbeTab {
  return (
    value === "sites" ||
    value === "runs" ||
    value === "analytics" ||
    value === "egress"
  );
}

/** 读取 URL 查询参数中的页签；缺失或非法时返回 null，由调用方回退。 */
export function readSiteProbeTabFromSearch(search: string): SiteProbeTab | null {
  try {
    const value = new URLSearchParams(search).get(SITE_PROBE_TAB_QUERY_KEY);
    return isSiteProbeTab(value) ? value : null;
  } catch {
    return null;
  }
}

export function readStoredSiteProbeTab(): SiteProbeTab | null {
  try {
    const value = localStorage.getItem(SITE_PROBE_TAB_STORAGE_KEY);
    return isSiteProbeTab(value) ? value : null;
  } catch {
    return null;
  }
}

export function writeStoredSiteProbeTab(tab: SiteProbeTab): void {
  try {
    localStorage.setItem(SITE_PROBE_TAB_STORAGE_KEY, tab);
  } catch {
    // 隐私模式或存储不可用时，URL 查询参数仍可保持刷新后的页签。
  }
}

/** 站点清单为默认页签并省略查询参数，避免默认地址被改写；保留其他查询参数。 */
export function buildSiteProbeTabSearch(
  search: string,
  tab: SiteProbeTab,
): string {
  const params = new URLSearchParams(search);
  if (tab === "sites") params.delete(SITE_PROBE_TAB_QUERY_KEY);
  else params.set(SITE_PROBE_TAB_QUERY_KEY, tab);
  const next = params.toString();
  return next ? `?${next}` : "";
}
