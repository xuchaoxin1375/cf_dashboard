import type { ApiSiteProbeSite, ApiSiteProbeVerdict } from "../types";
import {
  ENUM_FILTER_OPERATORS,
  FILTER_CONDITION_OPERATOR_LABELS,
  type FilterConditionFieldConfig,
  type FilterConditionSpec,
  type FilterConditionState,
  TEXT_FILTER_OPERATORS,
  matchesFilterConditions,
} from "../components/table/filter-condition-model";
import {
  SITE_PROBE_VERDICT_LABELS,
  SITE_PROBE_VERDICTS,
} from "./siteProbes";

export type SiteProbeConditionField = "host" | "note" | "verdict" | "enabled";

export type SiteProbeConditionState = FilterConditionState<SiteProbeConditionField>;

export type SiteProbeVerdictFilterValue = ApiSiteProbeVerdict | "untested";

export const SITE_PROBE_VERDICT_FILTER_OPTIONS = [
  ...SITE_PROBE_VERDICTS.map((value) => ({
    value,
    label: SITE_PROBE_VERDICT_LABELS[value] ?? value,
  })),
  { value: "untested", label: "未拨测" },
] as const;

export function isSiteProbeVerdictFilterValue(
  value: string,
): value is SiteProbeVerdictFilterValue {
  return SITE_PROBE_VERDICT_FILTER_OPTIONS.some(
    (option) => option.value === value,
  );
}

export const EMPTY_SITE_PROBE_CONDITION_STATE: SiteProbeConditionState = {
  match: "all",
  conditions: [],
};

const SITE_PROBE_CONDITION_FIELDS: readonly FilterConditionFieldConfig<SiteProbeConditionField>[] =
  [
    {
      field: "host",
      label: "站点",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "主机名关键字",
      maxLength: 255,
      options: [],
    },
    {
      field: "note",
      label: "备注",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "备注关键字",
      maxLength: 200,
      options: [],
    },
    {
      field: "verdict",
      label: "结论",
      kind: "enum",
      unique: true,
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择结论",
      options: SITE_PROBE_VERDICT_FILTER_OPTIONS,
    },
    {
      field: "enabled",
      label: "启用状态",
      kind: "enum",
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择启用状态",
      options: [
        { value: "enabled", label: "已启用" },
        { value: "disabled", label: "已暂停" },
      ],
    },
  ];

export const SITE_PROBE_CONDITION_SPEC: FilterConditionSpec<SiteProbeConditionField> = {
  fields: SITE_PROBE_CONDITION_FIELDS,
  fieldMap: Object.fromEntries(
    SITE_PROBE_CONDITION_FIELDS.map((field) => [field.field, field]),
  ) as Record<
    SiteProbeConditionField,
    FilterConditionFieldConfig<SiteProbeConditionField>
  >,
  maxConditions: 5,
  operatorLabels: FILTER_CONDITION_OPERATOR_LABELS,
};

export function siteProbeConditionValues(
  site: ApiSiteProbeSite,
): Record<SiteProbeConditionField, string> {
  return {
    host: site.host,
    note: site.note,
    verdict: site.latest_result?.verdict ?? "untested",
    enabled: site.enabled ? "enabled" : "disabled",
  };
}

export function matchesSiteProbeConditions(
  site: ApiSiteProbeSite,
  state: SiteProbeConditionState,
): boolean {
  return matchesFilterConditions(
    siteProbeConditionValues(site),
    state,
    SITE_PROBE_CONDITION_SPEC,
  );
}

/** 概览结论卡片与表内结论 chip 读取的唯一结论值；结论仅保存在条件行的 verdict 条件中。 */
export function siteProbeVerdictOfConditions(
  state: SiteProbeConditionState,
): SiteProbeVerdictFilterValue | "all" {
  const condition = state.conditions.find(
    (item) => item.field === "verdict" && item.operator === "equals",
  );
  return condition && isSiteProbeVerdictFilterValue(condition.value)
    ? condition.value
    : "all";
}

/** 概览结论卡片写入条件行的 verdict 条件：替换已有结论行或追加，全部站点则移除该行。 */
export function withSiteProbeVerdictCondition(
  state: SiteProbeConditionState,
  value: SiteProbeVerdictFilterValue | "all",
): SiteProbeConditionState {
  const nextConditions: SiteProbeConditionState["conditions"] = [];
  let replaced = false;
  for (const condition of state.conditions) {
    if (condition.field !== "verdict") {
      nextConditions.push(condition);
      continue;
    }
    if (!replaced && value !== "all") {
      nextConditions.push({
        field: "verdict",
        operator: "equals",
        value,
      });
      replaced = true;
    }
  }
  if (value !== "all" && !replaced) {
    nextConditions.push({
      field: "verdict",
      operator: "equals",
      value,
    });
  }
  return {
    match: nextConditions.length >= 2 ? state.match : "all",
    conditions: nextConditions,
  };
}
