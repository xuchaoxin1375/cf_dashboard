import type {
  Account,
  DirectoryZone,
  ZoneBulkScope,
  ZoneBulkTarget,
} from "../types";
import { isAllAccounts } from "./zoneDirectory";

export const MAX_ZONE_BULK_TARGETS = 1000;

export type ZoneBulkScopeInput = {
  selectedCount: number;
  pageScope: string;
  accountCount: number;
};

export type ZoneBulkTargets = {
  accounts: string[];
  zoneTargets: ZoneBulkTarget[];
};

export function zoneBulkDefaultScope({
  selectedCount,
  pageScope,
  accountCount,
}: ZoneBulkScopeInput): ZoneBulkScope {
  if (selectedCount > 0 && selectedCount <= MAX_ZONE_BULK_TARGETS) {
    return "selected";
  }
  if (!isAllAccounts(pageScope) && pageScope && accountCount > 0) {
    return "account";
  }
  return "all";
}

export function zoneBulkScopeDisabledReason(
  scope: ZoneBulkScope,
  input: ZoneBulkScopeInput,
): string | null {
  if (scope === "selected") {
    if (input.selectedCount === 0) return "未勾选域名，无法使用已选域名";
    if (input.selectedCount > MAX_ZONE_BULK_TARGETS) {
      return `已选域名超过单次上限 ${MAX_ZONE_BULK_TARGETS} 个，请减少选择`;
    }
    return null;
  }
  if (scope === "account") {
    if (input.accountCount === 0) {
      return "暂无可用账号，无法使用当前账号全部域名";
    }
    if (isAllAccounts(input.pageScope) || !input.pageScope) {
      return "账号范围为全部账号，请先选择单个账号";
    }
    return null;
  }
  if (input.accountCount === 0) {
    return "暂无可用账号，无法使用全部账号所有域名";
  }
  return null;
}

export function zoneBulkScopeLabel(
  scope: ZoneBulkScope,
  input: ZoneBulkScopeInput & { selectedAccountCount: number },
): string {
  if (scope === "selected") {
    const suffix =
      input.selectedAccountCount > 1
        ? `，跨 ${input.selectedAccountCount} 个账号`
        : "";
    return `已选域名（${input.selectedCount} 个${suffix}）`;
  }
  if (scope === "account") {
    return `当前账号全部域名（${input.pageScope}）`;
  }
  return `全部账号所有域名（${input.accountCount} 个账号）`;
}

export function zoneBulkScopeTargetText(
  scope: ZoneBulkScope,
  input: ZoneBulkScopeInput & { selectedAccountCount: number },
): string {
  if (scope === "selected") return zoneBulkScopeLabel(scope, input);
  if (scope === "account") {
    return `当前账号 ${input.pageScope} 的全部域名`;
  }
  return `全部 ${input.accountCount} 个账号的所有域名`;
}

export function zoneBulkScopeNote(
  scope: ZoneBulkScope,
  input: ZoneBulkScopeInput & { selectedAccountCount: number },
): string {
  if (scope === "selected") {
    return `仅检查${zoneBulkScopeLabel(scope, input)}中符合动作条件的记录；不匹配的域名会跳过。当前搜索、状态与条件筛选只影响列表显示，不改变已选范围。实际命中以预览为准。`;
  }
  if (scope === "account") {
    return `检查当前账号 ${input.pageScope} 下全部域名中符合动作条件的记录，不受当前搜索、状态、条件筛选与分页影响；域名与记录以任务实时读取为准。`;
  }
  return `检查全部 ${input.accountCount} 个账号下全部域名中符合动作条件的记录，不受页面账号范围、搜索、状态、条件筛选与分页影响；域名与记录以任务实时读取为准。`;
}

export function buildZoneBulkTargets({
  scope,
  selectedZones,
  pageScope,
  accounts,
}: {
  scope: ZoneBulkScope;
  selectedZones: DirectoryZone[];
  pageScope: string;
  accounts: Account[];
}): ZoneBulkTargets {
  const configuredNames = accounts.map((item) => item.name);
  if (scope === "selected") {
    const selectedAccountSet = new Set(
      selectedZones.map((zone) => zone.account),
    );
    const orderedAccounts = configuredNames.filter((name) =>
      selectedAccountSet.has(name),
    );
    for (const zone of selectedZones) {
      if (!orderedAccounts.includes(zone.account)) {
        orderedAccounts.push(zone.account);
      }
    }
    const seen = new Set<string>();
    const zoneTargets: ZoneBulkTarget[] = [];
    for (const zone of selectedZones) {
      const key = `${zone.account}\u0000${zone.name}`;
      if (seen.has(key)) continue;
      seen.add(key);
      zoneTargets.push({ account: zone.account, zone: zone.name });
    }
    return { accounts: orderedAccounts, zoneTargets };
  }
  if (scope === "account") {
    if (isAllAccounts(pageScope) || !pageScope) {
      return { accounts: [], zoneTargets: [] };
    }
    return {
      accounts: [pageScope],
      zoneTargets: [{ account: pageScope, zone: "" }],
    };
  }
  const orderedAccounts = Array.from(new Set(configuredNames));
  return {
    accounts: orderedAccounts,
    zoneTargets: orderedAccounts.map((account) => ({ account, zone: "" })),
  };
}
