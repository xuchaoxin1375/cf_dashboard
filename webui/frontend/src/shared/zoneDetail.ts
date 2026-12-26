import type { ZoneConditionState } from "./zoneFilterSpec";

/** 域名详情页头部可用的 Zone 元信息；入口可得或从账号域名列表补全。 */
export type ZoneDetailMeta = {
  status?: string;
  zoneId?: string;
  nameservers?: string[];
};

/** 从域名管理页进入详情前保存的列表视图，返回时恢复筛选/分页。 */
export type ZonesViewState = {
  scope: string;
  filter: string;
  status: string;
  conditions: ZoneConditionState;
  sort: string;
  page: number;
  perPage: number;
  selectedOnly: boolean;
};

export type ZoneDetailRouteState = {
  zoneMeta?: ZoneDetailMeta;
  zonesView?: ZonesViewState;
  openEmail?: boolean;
};

export function zoneDetailPath(account: string, zone: string): string {
  return `/zones/${encodeURIComponent(account)}/${encodeURIComponent(zone)}`;
}
