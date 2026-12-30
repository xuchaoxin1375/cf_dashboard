import {
  ENUM_FILTER_OPERATORS,
  FILTER_CONDITION_OPERATOR_LABELS,
  type FilterConditionFieldConfig,
  type FilterConditionSpec,
  type FilterConditionState,
} from "../components/table/filter-condition-model";

export type SiteProbeRunConditionField = "status";

export type SiteProbeRunConditionState =
  FilterConditionState<SiteProbeRunConditionField>;

export const SITE_PROBE_RUN_STATUS_FILTER_OPTIONS = [
  { value: "done", label: "已完成" },
  { value: "cancelled", label: "已取消" },
  { value: "interrupted", label: "已中断" },
  { value: "failed", label: "失败" },
] as const;

export const EMPTY_SITE_PROBE_RUN_CONDITION_STATE: SiteProbeRunConditionState = {
  match: "all",
  conditions: [],
};

export const SITE_PROBE_RUN_CONDITION_SPEC: FilterConditionSpec<SiteProbeRunConditionField> =
  {
    fields: [
      {
        field: "status",
        label: "状态",
        kind: "enum",
        unique: true,
        operators: ENUM_FILTER_OPERATORS,
        defaultOperator: "equals",
        placeholder: "选择记录状态",
        options: SITE_PROBE_RUN_STATUS_FILTER_OPTIONS,
      },
    ],
    fieldMap: {
      status: {
        field: "status",
        label: "状态",
        kind: "enum",
        unique: true,
        operators: ENUM_FILTER_OPERATORS,
        defaultOperator: "equals",
        placeholder: "选择记录状态",
        options: SITE_PROBE_RUN_STATUS_FILTER_OPTIONS,
      },
    } satisfies Record<
      SiteProbeRunConditionField,
      FilterConditionFieldConfig<SiteProbeRunConditionField>
    >,
    maxConditions: 1,
    operatorLabels: FILTER_CONDITION_OPERATOR_LABELS,
  };

/** 状态筛选的唯一取值来源：条件状态中唯一 status 条件。 */
export function siteProbeRunStatusOfConditions(
  state: SiteProbeRunConditionState,
): string {
  const condition = state.conditions.find(
    (item) => item.field === "status" && item.operator === "equals",
  );
  return condition &&
    SITE_PROBE_RUN_STATUS_FILTER_OPTIONS.some(
      (option) => option.value === condition.value,
    )
    ? condition.value
    : "";
}
