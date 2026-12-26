import type {
  DnsRecord,
  RecordConditionField,
  RecordConditionState,
} from "../types";
import {
  ENUM_FILTER_OPERATORS,
  FILTER_CONDITION_OPERATOR_LABELS,
  type FilterConditionFieldConfig,
  type FilterConditionSpec,
  TEXT_FILTER_OPERATORS,
  matchesFilterConditions,
} from "../components/table/filter-condition-model";

export const RECORD_CONDITION_FIELDS: readonly FilterConditionFieldConfig<RecordConditionField>[] =
  [
    {
      field: "name",
      label: "名称",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "主机名，如 www 或 @",
      maxLength: 255,
      options: [],
    },
    {
      field: "type",
      label: "类型",
      kind: "enum",
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择记录类型",
      options: [
        "A",
        "AAAA",
        "CNAME",
        "MX",
        "TXT",
        "NS",
        "CAA",
        "SRV",
        "PTR",
        "HTTPS",
        "SVCB",
      ].map((value) => ({ value, label: value })),
    },
    {
      field: "content",
      label: "内容",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "IP、目标或文本",
      maxLength: 500,
      options: [],
    },
    {
      field: "proxied",
      label: "代理",
      kind: "enum",
      operators: ENUM_FILTER_OPERATORS,
      defaultOperator: "equals",
      placeholder: "选择代理状态",
      options: [
        { value: "proxied", label: "已代理" },
        { value: "dnsonly", label: "仅 DNS" },
      ],
    },
    {
      field: "comment",
      label: "备注",
      kind: "text",
      operators: TEXT_FILTER_OPERATORS,
      defaultOperator: "contains",
      placeholder: "备注关键字",
      maxLength: 200,
      options: [],
    },
  ];

export const RECORD_CONDITION_SPEC: FilterConditionSpec<RecordConditionField> = {
  fields: RECORD_CONDITION_FIELDS,
  fieldMap: Object.fromEntries(
    RECORD_CONDITION_FIELDS.map((field) => [field.field, field]),
  ) as Record<RecordConditionField, FilterConditionFieldConfig<RecordConditionField>>,
  maxConditions: 5,
  operatorLabels: FILTER_CONDITION_OPERATOR_LABELS,
};

export const EMPTY_RECORD_CONDITION_STATE: RecordConditionState = {
  match: "all",
  conditions: [],
};

export function recordConditionValues(
  record: DnsRecord,
): Record<RecordConditionField, string> {
  return {
    name: record.name,
    type: record.type,
    content: record.content,
    proxied: record.proxied ? "proxied" : "dnsonly",
    comment: record.comment ?? "",
  };
}

export function matchesRecordConditions(
  record: DnsRecord,
  state: RecordConditionState,
): boolean {
  return matchesFilterConditions(
    recordConditionValues(record),
    state,
    RECORD_CONDITION_SPEC,
  );
}
