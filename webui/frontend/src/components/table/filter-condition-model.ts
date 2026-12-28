export type FilterConditionOperator =
  | "contains"
  | "equals"
  | "startsWith"
  | "endsWith"
  | "is"
  | "isNot"
  | "gt"
  | "gte"
  | "lt"
  | "lte";

export type FilterConditionMatch = "all" | "any";

export interface FilterCondition<Field extends string = string> {
  field: Field;
  operator: FilterConditionOperator;
  value: string;
}

export interface FilterConditionState<Field extends string = string> {
  match: FilterConditionMatch;
  conditions: FilterCondition<Field>[];
}

export interface FilterConditionEnumOption {
  value: string;
  label: string;
  count?: string;
}

export interface FilterConditionFieldConfig<Field extends string = string> {
  field: Field;
  label: string;
  kind: "text" | "enum";
  /** 同一条件状态内只保留首条；用于与条件行外的单一入口共享同一字段状态。 */
  unique?: boolean;
  operators: readonly FilterConditionOperator[];
  defaultOperator: FilterConditionOperator;
  placeholder: string;
  maxLength?: number;
  options: readonly FilterConditionEnumOption[];
}

export interface FilterConditionSpec<Field extends string = string> {
  fields: readonly FilterConditionFieldConfig<Field>[];
  fieldMap: Readonly<Record<Field, FilterConditionFieldConfig<Field>>>;
  maxConditions: number;
  operatorLabels: Readonly<Record<FilterConditionOperator, string>>;
}

export const EMPTY_FILTER_CONDITION_STATE: FilterConditionState<string> = {
  match: "all",
  conditions: [],
};

export const FILTER_CONDITION_OPERATOR_LABELS: Readonly<
  Record<FilterConditionOperator, string>
> = {
  contains: "包含",
  equals: "等于",
  startsWith: "开头是",
  endsWith: "结尾是",
  is: "是",
  isNot: "不是",
  gt: "大于",
  gte: "大于等于",
  lt: "小于",
  lte: "小于等于",
};

export const TEXT_FILTER_OPERATORS: readonly FilterConditionOperator[] = [
  "contains",
  "equals",
  "startsWith",
  "endsWith",
];

export const ENUM_FILTER_OPERATORS: readonly FilterConditionOperator[] = [
  "equals",
];

export function normalizeFilterConditionState<Field extends string>(
  state: FilterConditionState<Field>,
  spec: FilterConditionSpec<Field>,
): FilterConditionState<Field> {
  const seen = new Set<string>();
  const seenUniqueFields = new Set<Field>();
  const conditions: FilterCondition<Field>[] = [];
  for (const row of state.conditions) {
    const config = spec.fieldMap[row.field];
    if (!config) continue;
    if (config.unique && seenUniqueFields.has(row.field)) continue;
    const operator = config.operators.includes(row.operator)
      ? row.operator
      : config.defaultOperator;
    const value = row.value.trim();
    if (!value) continue;
    if (config.kind === "enum" && config.options.length > 0) {
      if (!config.options.some((option) => option.value === value)) continue;
    }
    if (config.maxLength !== undefined && value.length > config.maxLength) {
      continue;
    }
    const key = `${row.field}:${operator}:${value}`;
    if (seen.has(key)) continue;
    seen.add(key);
    if (config.unique) seenUniqueFields.add(row.field);
    conditions.push({ field: row.field, operator, value });
    if (conditions.length >= spec.maxConditions) break;
  }
  return {
    match: conditions.length >= 2 ? state.match : "all",
    conditions,
  };
}

export function filterConditionKey(condition: FilterCondition): string {
  return `${condition.field}:${condition.operator}:${condition.value}`;
}

export function serializeFilterCondition(
  condition: FilterCondition,
): string {
  return `${condition.field}:${condition.operator}:${condition.value}`;
}

export function filterConditionSummary<Field extends string>(
  condition: FilterCondition<Field>,
  spec: FilterConditionSpec<Field>,
): string {
  const config = spec.fieldMap[condition.field];
  const fieldLabel = config?.label ?? condition.field;
  const operatorLabel =
    spec.operatorLabels[condition.operator] ?? condition.operator;
  const valueLabel =
    config?.kind === "enum"
      ? (config.options.find((option) => option.value === condition.value)
          ?.label ?? condition.value)
      : condition.value;
  return `${fieldLabel} ${operatorLabel} ${valueLabel}`;
}

export function matchesFilterCondition<Field extends string>(
  rawValue: string,
  condition: FilterCondition<Field>,
): boolean {
  const value = rawValue.trim().toLowerCase();
  const target = condition.value.trim().toLowerCase();
  switch (condition.operator) {
    case "contains":
      return value.includes(target);
    case "equals":
    case "is":
      return value === target;
    case "isNot":
      return value !== target;
    case "startsWith":
      return value.startsWith(target);
    case "endsWith":
      return value.endsWith(target);
    case "gt":
      return Number(rawValue) > Number(condition.value);
    case "gte":
      return Number(rawValue) >= Number(condition.value);
    case "lt":
      return Number(rawValue) < Number(condition.value);
    case "lte":
      return Number(rawValue) <= Number(condition.value);
    default:
      return false;
  }
}

export function matchesFilterConditions<Field extends string>(
  values: Record<Field, string>,
  state: FilterConditionState<Field>,
  spec: FilterConditionSpec<Field>,
): boolean {
  const normalized = normalizeFilterConditionState(state, spec);
  if (normalized.conditions.length === 0) return true;
  const results = normalized.conditions.map((condition) =>
    matchesFilterCondition(values[condition.field] ?? "", condition),
  );
  return normalized.match === "all"
    ? results.every(Boolean)
    : results.some(Boolean);
}
