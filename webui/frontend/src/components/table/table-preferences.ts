import { useEffect, useMemo, useState } from "react";
import {
  clampColumnWidth,
  defaultColumnWidths,
  type TableColumnSpec,
} from "./table-geometry";

export type BaseColumnConfig<K extends string = string> = TableColumnSpec<K>;

export interface TablePrefsState<K extends string, O extends string> {
  columns: Record<O, boolean>;
  columnOrder: K[];
  widths: Record<K, number>;
}

export interface TablePrefsController<
  C extends BaseColumnConfig<string> = BaseColumnConfig<string>,
  O extends string = string,
> {
  prefs: TablePrefsState<C["key"], O>;
  defaults: TablePrefsState<C["key"], O>;
  visibleColumns: C[];
  setWidth(key: C["key"], value: number): void;
  setVisible(key: O, visible: boolean): void;
  moveColumn(key: C["key"], direction: -1 | 1): void;
  moveColumnTo(key: C["key"], targetKey: C["key"], edge: "before" | "after"): void;
  resetColumns(): void;
  resetWidths(): void;
  resetOrder(): void;
  reset(): void;
}

export interface TablePrefsOptions<
  C extends BaseColumnConfig<string> = BaseColumnConfig<string>,
  O extends string = string,
> {
  storageKey: string;
  columns: readonly C[];
  optionalColumns: readonly O[];
  defaultVisible?: Partial<Record<O, boolean>>;
  /** 兼容旧版只保存可选列顺序的偏好结构。 */
  migrateLegacyOptionalOrder?: boolean;
  /** 兼容旧版只保存 { 列 id: 宽度 } 的平铺结构。 */
  migrateFlatWidths?: boolean;
  /** 旧偏好缺少新增列时，优先插入到指定锚点列之后（未命中则追加到末尾）。 */
  insertMissingAfter?: Partial<Record<string, string>>;
}

function isRequired<C extends BaseColumnConfig<string>, O extends string>(
  column: C,
  options: TablePrefsOptions<C, O>,
): boolean {
  return column.required ?? !options.optionalColumns.includes(column.key as unknown as O);
}

function defaultPrefs<C extends BaseColumnConfig<string>, O extends string>(
  options: TablePrefsOptions<C, O>,
): TablePrefsState<C["key"], O> {
  const columns = {} as Record<O, boolean>;
  for (const key of options.optionalColumns) {
    columns[key] = options.defaultVisible?.[key] ?? true;
  }
  return {
    columns,
    columnOrder: options.columns.map((column) => column.key),
    widths: defaultColumnWidths(options.columns) as Record<C["key"], number>,
  };
}

function dedupeKeys<K extends string>(keys: K[]): K[] {
  const seen = new Set<K>();
  const result: K[] = [];
  for (const key of keys) {
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(key);
  }
  return result;
}

function loadColumnOrder<C extends BaseColumnConfig<string>, O extends string>(
  options: TablePrefsOptions<C, O>,
  parsed: { columnOrder?: unknown[]; optionalOrder?: unknown[] },
): C["key"][] {
  const defaults = options.columns.map((column) => column.key);
  const validKeys = new Set(defaults);
  if (Array.isArray(parsed.columnOrder)) {
    const stored = dedupeKeys(
      parsed.columnOrder.filter(
        (key): key is C["key"] => typeof key === "string" && validKeys.has(key as C["key"]),
      ),
    );
    const result = [...stored];
    for (const key of defaults) {
      if (result.includes(key)) continue;
      const anchor = options.insertMissingAfter?.[key];
      const anchorIndex = anchor ? result.indexOf(anchor as C["key"]) : -1;
      if (anchorIndex >= 0) result.splice(anchorIndex + 1, 0, key);
      else result.push(key);
    }
    return result;
  }
  if (options.migrateLegacyOptionalOrder !== false && Array.isArray(parsed.optionalOrder)) {
    const required = options.columns
      .filter((column) => isRequired(column, options))
      .map((column) => column.key);
    const validOptional = dedupeKeys(
      parsed.optionalOrder.filter(
        (key): key is C["key"] =>
          typeof key === "string" && options.optionalColumns.includes(key as unknown as O),
      ),
    );
    const missingOptional = options.optionalColumns
      .map((key) => key as unknown as C["key"])
      .filter((key) => !validOptional.includes(key));
    const migrated = [...required, ...validOptional, ...missingOptional];
    return [...migrated, ...defaults.filter((key) => !migrated.includes(key))];
  }
  return defaults;
}

function clampWidth<C extends BaseColumnConfig<string>, O extends string>(
  options: TablePrefsOptions<C, O>,
  key: string,
  value: number,
): number {
  const column = options.columns.find((item) => item.key === key);
  return column ? clampColumnWidth(column, value) : value;
}

interface ParsedPrefs {
  columns?: Partial<Record<string, boolean>>;
  columnOrder?: unknown[];
  optionalOrder?: unknown[];
  widths?: Record<string, number>;
}

function isFlatWidths(
  value: unknown,
  columns: readonly BaseColumnConfig<string>[],
): value is Record<string, number> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const keys = Object.keys(value);
  if (!keys.length) return false;
  const known = new Set(columns.map((column) => column.key));
  return (
    keys.some((key) => known.has(key)) &&
    keys.every((key) => typeof (value as Record<string, unknown>)[key] === "number")
  );
}

function loadPrefs<C extends BaseColumnConfig<string>, O extends string>(
  options: TablePrefsOptions<C, O>,
): TablePrefsState<C["key"], O> {
  const fallback = defaultPrefs(options);
  try {
    const raw = localStorage.getItem(options.storageKey);
    if (!raw) return fallback;
    const parsedValue: unknown = JSON.parse(raw);
    if (!parsedValue || typeof parsedValue !== "object" || Array.isArray(parsedValue)) {
      return fallback;
    }
    let parsed: ParsedPrefs;
    if (
      options.migrateFlatWidths !== false &&
      isFlatWidths(parsedValue, options.columns)
    ) {
      parsed = { widths: parsedValue };
    } else {
      parsed = parsedValue as ParsedPrefs;
    }
    if (parsed.columns) {
      for (const key of options.optionalColumns) {
        const visible = parsed.columns[key];
        if (typeof visible === "boolean") fallback.columns[key] = visible;
      }
    }
    fallback.columnOrder = loadColumnOrder(options, parsed);
    if (parsed.widths) {
      const widths = fallback.widths as Record<string, number>;
      for (const column of options.columns) {
        const value = parsed.widths[column.key];
        if (typeof value === "number" && Number.isFinite(value)) {
          widths[column.key] = clampWidth(options, column.key, value);
        }
      }
    }
    return fallback;
  } catch {
    return fallback;
  }
}

export function useTablePreferences<
  C extends BaseColumnConfig<string>,
  O extends string,
>(options: TablePrefsOptions<C, O>): TablePrefsController<C, O> {
  const { storageKey, columns } = options;
  const [state, setState] = useState(() => ({
    storageKey,
    prefs: loadPrefs(options),
  }));

  // 存储键切换（例如域名表单账号/全部账号两套列集合）时同步加载对应偏好。
  let active = state;
  if (state.storageKey !== storageKey) {
    active = { storageKey, prefs: loadPrefs(options) };
    setState(active);
  }

  useEffect(() => {
    try {
      localStorage.setItem(state.storageKey, JSON.stringify(state.prefs));
    } catch {
      /* Storage can be unavailable in private or restricted contexts. */
    }
  }, [state]);

  const prefs = active.prefs;
  const defaults = useMemo(
    () => defaultPrefs(options),
    [columns, options.optionalColumns, options.defaultVisible],
  );

  const visibleColumns = useMemo(() => {
    const byKey = new Map(columns.map((column) => [column.key, column]));
    const ordered: C[] = [];
    const seen = new Set<string>();
    for (const key of prefs.columnOrder) {
      const column = byKey.get(key);
      if (!column || seen.has(key)) continue;
      ordered.push(column);
      seen.add(key);
    }
    for (const column of columns) {
      if (!seen.has(column.key)) ordered.push(column);
    }
    return ordered.filter(
      (column) =>
        isRequired(column, options) ||
        prefs.columns[column.key as unknown as O],
    );
  }, [columns, options, prefs]);

  function update(updater: (current: TablePrefsState<C["key"], O>) => TablePrefsState<C["key"], O>) {
    setState((current) => {
      const next = updater(current.prefs);
      return next === current.prefs ? current : { ...current, prefs: next };
    });
  }

  return {
    prefs,
    defaults,
    visibleColumns,
    setWidth(key, value) {
      update((current) => {
        const next = clampWidth(options, key, value);
        if (current.widths[key] === next) return current;
        return { ...current, widths: { ...current.widths, [key]: next } };
      });
    },
    setVisible(key, visible) {
      update((current) => ({
        ...current,
        columns: { ...current.columns, [key]: visible },
      }));
    },
    moveColumn(key, direction) {
      update((current) => {
        const index = current.columnOrder.indexOf(key);
        const nextIndex = index + direction;
        if (index < 0 || nextIndex < 0 || nextIndex >= current.columnOrder.length) {
          return current;
        }
        const next = [...current.columnOrder];
        const currentKey = next[index];
        const targetKey = next[nextIndex];
        if (currentKey === undefined || targetKey === undefined) return current;
        next[index] = targetKey;
        next[nextIndex] = currentKey;
        return { ...current, columnOrder: next };
      });
    },
    moveColumnTo(key, targetKey, edge) {
      update((current) => {
        if (key === targetKey) return current;
        const next = current.columnOrder.filter((item) => item !== key);
        const targetIndex = next.indexOf(targetKey);
        if (targetIndex < 0) return current;
        next.splice(edge === "before" ? targetIndex : targetIndex + 1, 0, key);
        const unchanged =
          next.length === current.columnOrder.length &&
          next.every((item, index) => item === current.columnOrder[index]);
        return unchanged ? current : { ...current, columnOrder: next };
      });
    },
    resetColumns() {
      update((current) => ({
        ...current,
        columns: defaultPrefs(options).columns,
      }));
    },
    resetWidths() {
      update((current) => ({ ...current, widths: defaultPrefs(options).widths }));
    },
    resetOrder() {
      update((current) => ({ ...current, columnOrder: defaultPrefs(options).columnOrder }));
    },
    reset() {
      update(() => defaultPrefs(options));
    },
  };
}
