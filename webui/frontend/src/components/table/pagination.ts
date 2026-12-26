export type PaginationItem =
  | { type: "page"; page: number }
  | { type: "ellipsis"; side: "start" | "end" };

const MAX_VISIBLE_PAGES = 7;

export const TABLE_PAGE_SIZES = [50, 100, 200] as const;

export function clampPage(page: number, totalPages: number): number {
  const total = Math.max(1, Math.floor(totalPages) || 1);
  const numeric = Number.isFinite(page) ? Math.floor(page) : 1;
  return Math.min(total, Math.max(1, numeric));
}

/**
 * 生成页码项：始终保留首页与末页，超过 7 页时只在中间缺口使用省略号。
 * 边界附近保留连续页码，避免出现只剩一页却被省略号替代的情况。
 */
export function buildPaginationItems(
  currentPage: number,
  totalPages: number,
): PaginationItem[] {
  const total = Math.max(1, Math.floor(totalPages) || 1);
  const current = clampPage(currentPage, total);

  if (total <= MAX_VISIBLE_PAGES) {
    return Array.from({ length: total }, (_, index) => ({
      type: "page" as const,
      page: index + 1,
    }));
  }

  if (current <= 4) {
    return [
      ...Array.from({ length: 5 }, (_, index) => ({
        type: "page" as const,
        page: index + 1,
      })),
      { type: "ellipsis", side: "end" },
      { type: "page", page: total },
    ];
  }

  if (current >= total - 3) {
    return [
      { type: "page", page: 1 },
      { type: "ellipsis", side: "start" },
      ...Array.from({ length: 5 }, (_, index) => ({
        type: "page" as const,
        page: total - 4 + index,
      })),
    ];
  }

  return [
    { type: "page", page: 1 },
    { type: "ellipsis", side: "start" },
    { type: "page", page: current - 1 },
    { type: "page", page: current },
    { type: "page", page: current + 1 },
    { type: "ellipsis", side: "end" },
    { type: "page", page: total },
  ];
}
