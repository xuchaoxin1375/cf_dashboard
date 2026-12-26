import {
  type FilterCondition,
  type FilterConditionFieldConfig,
  type FilterConditionMatch,
  type FilterConditionSpec,
  type FilterConditionState,
  normalizeFilterConditionState,
} from "./filter-condition-model";

export interface FilterConditionDraftRow<Field extends string = string>
  extends FilterCondition<Field> {
  /** 仅用于草稿行 key 与焦点定位，不进入查询参数。 */
  id: number;
}

export interface FilterConditionDraft<Field extends string = string> {
  match: FilterConditionMatch;
  conditions: FilterConditionDraftRow<Field>[];
}

let nextDraftRowId = 0;

function newDraftRowId(): number {
  nextDraftRowId += 1;
  return nextDraftRowId;
}

export function blankFilterConditionRow<Field extends string>(
  field: Field,
  fieldMap: Readonly<Record<Field, FilterConditionFieldConfig<Field>>>,
  fallbackField: Field,
): FilterConditionDraftRow<Field> {
  const safeField = fieldMap[field] ? field : fallbackField;
  const config = fieldMap[safeField];
  return {
    id: newDraftRowId(),
    field: safeField,
    operator: config.defaultOperator,
    value: "",
  };
}

/** 打开面板时从生效条件深拷贝草稿；无生效条件时保留一行默认空白行。 */
export function createFilterConditionDraft<Field extends string>(
  applied: FilterConditionState<Field>,
  spec: FilterConditionSpec<Field>,
): FilterConditionDraft<Field> {
  const normalized = normalizeFilterConditionState(applied, spec);
  const fallbackField = spec.fields[0]?.field;
  if (!fallbackField) {
    throw new Error("Filter condition spec requires at least one field.");
  }
  if (normalized.conditions.length === 0) {
    return {
      match: "all",
      conditions: [blankFilterConditionRow(fallbackField, spec.fieldMap, fallbackField)],
    };
  }
  return {
    match: normalized.match,
    conditions: normalized.conditions.map((condition) => ({
      ...condition,
      id: newDraftRowId(),
    })),
  };
}

export function changeFilterConditionRowField<Field extends string>(
  row: FilterConditionDraftRow<Field>,
  field: Field,
  fieldMap: Readonly<Record<Field, FilterConditionFieldConfig<Field>>>,
  fallbackField: Field,
): FilterConditionDraftRow<Field> {
  const safeField = fieldMap[field] ? field : fallbackField;
  const config = fieldMap[safeField];
  return {
    ...row,
    field: safeField,
    operator: config.defaultOperator,
    value: "",
  };
}

export function draftToFilterConditionState<Field extends string>(
  draft: FilterConditionDraft<Field>,
  spec: FilterConditionSpec<Field>,
): FilterConditionState<Field> {
  return normalizeFilterConditionState(
    {
      match: draft.match,
      conditions: draft.conditions.map(({ field, operator, value }) => ({
        field,
        operator,
        value,
      })),
    },
    spec,
  );
}

export function removeFilterConditionAt<Field extends string>(
  state: FilterConditionState<Field>,
  index: number,
  spec: FilterConditionSpec<Field>,
): FilterConditionState<Field> {
  return normalizeFilterConditionState(
    {
      match: state.match,
      conditions: state.conditions.filter(
        (_, conditionIndex) => conditionIndex !== index,
      ),
    },
    spec,
  );
}

export function filterConditionStateTouchesField<Field extends string>(
  state: FilterConditionState<Field>,
  field: Field,
  spec: FilterConditionSpec<Field>,
): boolean {
  return normalizeFilterConditionState(state, spec).conditions.some(
    (condition) => condition.field === field,
  );
}
