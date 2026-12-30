export interface TableColumnSpec<K extends string = string> {
  key: K;
  label: string;
  width: number;
  min: number;
  max: number;
  required?: boolean;
  /** 可选单元格/表头对齐；数值列使用 right，默认 left。 */
  align?: "left" | "right" | "center";
}

export const COLUMN_MAX_WIDTH = 720;

export function clampColumnWidth(spec: TableColumnSpec<string>, value: number): number {
  return Math.min(spec.max, Math.max(spec.min, Math.round(value)));
}

export function defaultColumnWidths<K extends string>(
  specs: readonly TableColumnSpec<K>[],
): Record<K, number> {
  return Object.fromEntries(specs.map((spec) => [spec.key, spec.width])) as Record<K, number>;
}

export function sumColumnWidths<K extends string>(
  specs: readonly { key: K }[],
  widths: Record<K, number>,
): number {
  return specs.reduce((total, spec) => total + widths[spec.key], 0);
}

export function tableMinWidth<K extends string>(
  specs: readonly { key: K }[],
  widths: Record<K, number>,
  fixedWidth: number,
): number {
  return fixedWidth + sumColumnWidths(specs, widths);
}

const TABLE_HEADER_FONT_PX = 14;
const HEADER_HORIZONTAL_INSET = 32;
const HEADER_SORT_ALLOWANCE = 22;

/** 估算表头文案完整显示所需的列宽（14px 表头 + 左右内边距与把手安全区）。 */
export function headerFitWidth(label: string): number {
  let textWidth = 0;
  for (const char of label) {
    const code = char.codePointAt(0) ?? 0;
    if (code >= 0x2e80) textWidth += TABLE_HEADER_FONT_PX;
    else if ("ilI1.,:;'|!`".includes(char)) textWidth += 4;
    else if ("mwMW@_%".includes(char)) textWidth += 9.5;
    else if (char === " ") textWidth += 4;
    else textWidth += 8.5;
  }
  return Math.ceil(textWidth) + HEADER_HORIZONTAL_INSET;
}

/**
 * 列最小宽度安全值：保证表头文案、排序图标与列宽把手不重叠。
 * 页面仍可设置更大的业务最小宽度。
 */
export function headerSafeMinWidth(label: string, sortable = false): number {
  return headerFitWidth(label) + (sortable ? HEADER_SORT_ALLOWANCE : 0);
}
