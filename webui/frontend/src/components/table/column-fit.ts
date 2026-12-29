/**
 * 列宽自然宽度测量：把当前表格克隆到离屏测量容器，
 * 去掉固定列组/选择列/填充列/操作列与骨架行，改为自动布局后按表头与当前页
 * 已渲染数据单元格的自然宽度取最大值。只读 DOM，不修改原表格。
 */
export function measureTableColumnWidths(
  table: HTMLTableElement,
): Record<string, number> {
  const clone = table.cloneNode(true) as HTMLTableElement;
  clone
    .querySelectorAll(
      "caption, colgroup, .col-resizer, .check-cell, .filler-cell, .sticky-action",
    )
    .forEach((element) => element.remove());
  clone.querySelectorAll("tbody tr").forEach((row) => {
    if (
      row.classList.contains("skeleton-row") ||
      row.classList.contains("zone-row-exit") ||
      row.querySelector("td[colspan]")
    ) {
      row.remove();
    }
  });
  clone.querySelectorAll("[id]").forEach((element) => {
    element.removeAttribute("id");
  });
  clone.querySelectorAll("[tabindex]").forEach((element) => {
    element.removeAttribute("tabindex");
  });
  clone.style.tableLayout = "auto";
  clone.style.width = "max-content";
  clone.style.minWidth = "0";
  clone.style.maxWidth = "none";
  clone.style.margin = "0";
  clone.removeAttribute("aria-describedby");

  for (const cell of Array.from(
    clone.querySelectorAll<HTMLTableCellElement>("th, td"),
  )) {
    cell.style.position = "static";
    cell.style.width = "auto";
    cell.style.minWidth = "0";
    cell.style.maxWidth = "none";
    cell.style.overflow = "visible";
    cell.style.textOverflow = "clip";
  }

  const wrapper = document.createElement("div");
  wrapper.className = "column-fit-measure";
  wrapper.setAttribute("aria-hidden", "true");
  wrapper.inert = true;
  wrapper.style.cssText =
    "position:fixed;top:0;left:-100000px;visibility:hidden;pointer-events:none;z-index:-1;width:max-content;height:auto;overflow:visible;";
  wrapper.appendChild(clone);
  document.body.appendChild(wrapper);

  try {
    const headers = Array.from(
      clone.querySelectorAll<HTMLTableCellElement>(
        "thead th[data-column-key]",
      ),
    );
    const rows = Array.from(clone.querySelectorAll<HTMLTableRowElement>("tbody tr"));
    const widths: Record<string, number> = {};
    headers.forEach((header, index) => {
      const key = header.dataset.columnKey;
      if (!key) return;
      let maxWidth = header.getBoundingClientRect().width;
      for (const row of rows) {
        const cell = row.children[index];
        if (!(cell instanceof HTMLTableCellElement)) continue;
        maxWidth = Math.max(maxWidth, cell.getBoundingClientRect().width);
      }
      if (Number.isFinite(maxWidth) && maxWidth > 0) {
        widths[key] = Math.ceil(maxWidth);
      }
    });
    return widths;
  } finally {
    wrapper.remove();
  }
}
