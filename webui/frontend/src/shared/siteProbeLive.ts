import type {
  ApiSiteProbeOverviewCounts,
  ApiSiteProbeResult,
  ApiSiteProbeRun,
  ApiSiteProbeSite,
  ApiSiteProbeVerdict,
  ApiSiteProbeVerdictCounts,
} from "../types";
import { SITE_PROBE_VERDICTS } from "./siteProbes";

const STORAGE_FAILURE_PREFIX = "写入轮次历史失败";

export function isSiteProbeStorageFailedRun(run: ApiSiteProbeRun): boolean {
  return (
    run.status === "failed" &&
    (run.error ?? "").startsWith(STORAGE_FAILURE_PREFIX)
  );
}

function resultCheckedMs(result: ApiSiteProbeResult): number {
  const value = Date.parse(result.checked_at ?? "");
  return Number.isFinite(value) ? value : 0;
}

/** 汇总活动/桥接轮次中已完成项的最新结果，供概览实时派生。 */
export function collectLiveDoneResults(
  runs: readonly ApiSiteProbeRun[],
): Map<number, ApiSiteProbeResult> {
  const latest = new Map<number, ApiSiteProbeResult>();
  for (const run of runs) {
    for (const item of run.items) {
      if (item.site_id === null || item.status !== "done") continue;
      const result = item.result;
      if (!result || !result.verdict) continue;
      const current = latest.get(item.site_id);
      if (!current || resultCheckedMs(result) > resultCheckedMs(current)) {
        latest.set(item.site_id, result);
      }
    }
  }
  return latest;
}

/**
 * 以“最新已知结论”覆盖站点 latest_result：仅当活动/桥接结果比落库结果更新时生效，
 * 避免旧快照回退已落库的新结果。
 */
export function applyLiveResultsToSites(
  sites: ApiSiteProbeSite[],
  liveResults: ReadonlyMap<number, ApiSiteProbeResult>,
): ApiSiteProbeSite[] {
  if (liveResults.size === 0 || sites.length === 0) return sites;
  let changed = false;
  const next = sites.map((site) => {
    const live = liveResults.get(site.id);
    if (!live) return site;
    const persisted = site.latest_result;
    if (persisted) {
      // 同一轮次结果已落库时以落库记录为准，避免终态快照覆盖后续修正/新结果。
      if (live.run_id && persisted.run_id === live.run_id) return site;
      if (resultCheckedMs(live) <= resultCheckedMs(persisted)) return site;
    }
    changed = true;
    return { ...site, latest_result: live };
  });
  return changed ? next : sites;
}

export function emptySiteProbeVerdictCounts(): ApiSiteProbeVerdictCounts {
  return {
    ok: 0,
    suspected_suspended: 0,
    dns_error: 0,
    web_unreachable: 0,
    http_status_error: 0,
    probe_error: 0,
  };
}

export type SiteProbeRunLiveSummary = {
  pending: number;
  running: number;
  done: number;
  cancelled: number;
  total: number;
  verdicts: ApiSiteProbeVerdictCounts;
};

/** 汇总活动/终态轮次快照中的逐项实时进度与本轮结论（不写回站点最近结论）。 */
export function summarizeSiteProbeRuns(
  runs: readonly ApiSiteProbeRun[],
): SiteProbeRunLiveSummary {
  const verdicts = emptySiteProbeVerdictCounts();
  let pending = 0;
  let running = 0;
  let done = 0;
  let cancelled = 0;
  let total = 0;
  for (const run of runs) {
    for (const item of run.items) {
      total += 1;
      if (item.status === "pending") {
        pending += 1;
      } else if (item.status === "running") {
        running += 1;
      } else if (item.status === "cancelled") {
        cancelled += 1;
      } else {
        done += 1;
        const verdict = item.result?.verdict || item.verdict;
        if (SITE_PROBE_VERDICTS.includes(verdict as ApiSiteProbeVerdict)) {
          verdicts[verdict as ApiSiteProbeVerdict] += 1;
        } else {
          // 与站点概览兜底口径一致：未知结论归入探测失败，保持六类之和等于已完成数。
          verdicts.probe_error += 1;
        }
      }
    }
  }
  return { pending, running, done, cancelled, total, verdicts };
}

export function deriveSiteProbeOverviewCounts(
  sites: readonly ApiSiteProbeSite[],
): ApiSiteProbeOverviewCounts {
  const verdicts = emptySiteProbeVerdictCounts();
  let enabled = 0;
  let untested = 0;
  for (const site of sites) {
    if (site.enabled) enabled += 1;
    const verdict = site.latest_result?.verdict;
    if (!verdict) {
      untested += 1;
    } else if (SITE_PROBE_VERDICTS.includes(verdict as ApiSiteProbeVerdict)) {
      verdicts[verdict as ApiSiteProbeVerdict] += 1;
    } else {
      // 与站点状态标签的兜底色一致，未知结论归入探测失败，保持总和等于总数。
      verdicts.probe_error += 1;
    }
  }
  const total = sites.length;
  return {
    total,
    enabled,
    disabled: total - enabled,
    untested,
    verdicts,
  };
}
