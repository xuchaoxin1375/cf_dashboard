import type { DirectoryZone } from "../types";
import {
  ENUM_FILTER_OPERATORS,
  FILTER_CONDITION_OPERATOR_LABELS,
  type FilterConditionFieldConfig,
  type FilterConditionSpec,
  type FilterConditionState,
  TEXT_FILTER_OPERATORS,
  matchesFilterConditions,
} from "../components/table/filter-condition-model";
import { zoneStatusInfo } from "./zoneStatus";

export type ZoneConditionField =
  | "name"
  | "account"
  | "status"
  | "id"
  | "nameservers";

export type ZoneConditionState = FilterConditionState<ZoneConditionField>;

export const EMPTY_ZONE_CONDITION_STATE: ZoneConditionState = {
  match: "all",
  conditions: [],
};

export function buildZoneConditionSpec(
  accountNames: readonly string[],
  accountCounts?: ReadonlyMap<string, string>,
): FilterConditionSpec<ZoneConditionField> {
  const accounts = [...new Set(accountNames.filter(Boolean))].sort((a, b) =>
    a.localeCompare(b),
  );
  const fields: FilterConditionFieldConfig<ZoneConditionField>[] = [
    {
      field: "name",
      label: "域名",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "域名关键字，如 example",
      maxLength: 255,
      options: [],
    },
    {
      field: "account",
      label: "账号",
      kind: "enum",
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择账号",
      options: accounts.map((account) => ({
        value: account,
        label: account,
        count: accountCounts?.get(account) || undefined,
      })),
    },
    {
      field: "status",
      label: "状态",
      kind: "enum",
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择状态",
      options: [
        "active",
        "pending",
        "moved",
        "initializing",
        "deactivated",
        "deleted",
      ].map((value) => ({ value, label: zoneStatusInfo(value).label })),
    },
    {
      field: "id",
      label: "Zone ID",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "Zone ID 片段",
      maxLength: 64,
      options: [],
    },
    {
      field: "nameservers",
      label: "Nameservers",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "NS 关键字，如 ns1",
      maxLength: 255,
      options: [],
    },
  ];
  return {
    fields,
    fieldMap: Object.fromEntries(
      fields.map((field) => [field.field, field]),
    ) as Record<ZoneConditionField, FilterConditionFieldConfig<ZoneConditionField>>,
    maxConditions: 5,
    operatorLabels: FILTER_CONDITION_OPERATOR_LABELS,
  };
}

export function zoneConditionValues(
  zone: DirectoryZone,
): Record<ZoneConditionField, string> {
  return {
    name: zone.name,
    account: zone.account,
    status: zone.status,
    id: zone.id,
    nameservers: (zone.nameservers ?? []).join(" "),
  };
}

export function matchesZoneConditions(
  zone: DirectoryZone,
  state: ZoneConditionState,
  spec: FilterConditionSpec<ZoneConditionField>,
): boolean {
  return matchesFilterConditions(zoneConditionValues(zone), state, spec);
}
