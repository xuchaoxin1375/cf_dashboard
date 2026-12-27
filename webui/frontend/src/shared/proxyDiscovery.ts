import type { ApiSiteProbeProxyDiscoverCandidate } from "../types";

export const PROXY_DISCOVERY_CACHE_KEY = "cf-site-probes-proxy-discovery";

const DISCOVERY_SOURCES = new Set(["mihomo_api", "mihomo_config", "process"]);

export type ProxyDiscoveryCache = {
  candidates: ApiSiteProbeProxyDiscoverCandidate[];
  discovered: number;
  skipped: number;
  verified: boolean;
  checkedAt: string;
  verifyConnectivity: boolean;
};

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function isNonNegativeInteger(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0
  );
}

function parseCandidate(
  value: unknown,
): ApiSiteProbeProxyDiscoverCandidate | null {
  if (!value || typeof value !== "object") return null;
  const item = value as Record<string, unknown>;
  if (!isString(item.url) || !item.url.trim()) return null;
  if (!isString(item.source) || !DISCOVERY_SOURCES.has(item.source)) {
    return null;
  }
  if (!isString(item.label)) return null;
  if (item.group !== undefined && !isString(item.group)) return null;
  if (item.name !== undefined && !isString(item.name)) return null;
  if (
    typeof item.elapsed_ms !== "number" ||
    !Number.isFinite(item.elapsed_ms) ||
    item.elapsed_ms < 0
  ) {
    return null;
  }
  return {
    url: item.url,
    source: item.source as ApiSiteProbeProxyDiscoverCandidate["source"],
    label: item.label,
    ...(item.group !== undefined ? { group: item.group } : {}),
    ...(item.name !== undefined ? { name: item.name } : {}),
    elapsed_ms: Math.max(0, Math.round(item.elapsed_ms)),
  };
}

export function loadProxyDiscoveryCache(): ProxyDiscoveryCache | null {
  try {
    const raw = localStorage.getItem(PROXY_DISCOVERY_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (!parsed || typeof parsed !== "object") return null;
    if (!Array.isArray(parsed.candidates)) return null;
    const candidates: ApiSiteProbeProxyDiscoverCandidate[] = [];
    for (const item of parsed.candidates) {
      const candidate = parseCandidate(item);
      if (!candidate) return null;
      candidates.push(candidate);
    }
    if (
      !isNonNegativeInteger(parsed.discovered) ||
      !isNonNegativeInteger(parsed.skipped) ||
      typeof parsed.verified !== "boolean" ||
      !isString(parsed.checkedAt) ||
      !parsed.checkedAt.trim() ||
      Number.isNaN(new Date(parsed.checkedAt).getTime())
    ) {
      return null;
    }
    const verifyConnectivity =
      typeof parsed.verifyConnectivity === "boolean"
        ? parsed.verifyConnectivity
        : parsed.verified;
    return {
      candidates,
      discovered: parsed.discovered,
      skipped: parsed.skipped,
      verified: parsed.verified,
      checkedAt: parsed.checkedAt,
      verifyConnectivity,
    };
  } catch {
    return null;
  }
}

export function saveProxyDiscoveryCache(cache: ProxyDiscoveryCache): void {
  try {
    localStorage.setItem(PROXY_DISCOVERY_CACHE_KEY, JSON.stringify(cache));
  } catch {
    // 隐私模式或存储不可用时保持当前页面内存状态即可。
  }
}
