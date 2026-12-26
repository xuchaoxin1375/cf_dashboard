import {
  type ReactNode,
  type Ref,
  useCallback,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

export interface TableFooterPageSize {
  value: number;
  options: readonly number[];
  onChange: (size: number) => void;
  disabled?: boolean;
}

export interface TableFooterProps {
  /** 左侧范围统计或摘要，允许传入文本或节点。 */
  summary: ReactNode;
  /** 通常传入 `TablePagination`；也可在分页前使用 `children` 放置额外控件。 */
  pagination?: ReactNode;
  pageSize?: TableFooterPageSize;
  /** 可选的顶部代理横向滚动条槽位。 */
  scrollbar?: ReactNode;
  /** 传给 `useStickyFooterHeight` 的表尾 ref。 */
  footerRef?: Ref<HTMLDivElement>;
  className?: string;
  /** 页面级分页表默认吸底；流内表尾可传 false 关闭。 */
  sticky?: boolean;
  children?: ReactNode;
}

/**
 * 找到表格卡片最近的内部纵向滚动容器（例如弹窗 `.modal-body`）；
 * 页面级列表没有内部滚动容器时返回 null，改按浏览器视口判断。
 */
function findScrollRoot(element: HTMLElement): HTMLElement | null {
  let current = element.parentElement;
  while (
    current &&
    current !== document.body &&
    current !== document.documentElement
  ) {
    const overflowY = window.getComputedStyle(current).overflowY;
    if (
      overflowY === "auto" ||
      overflowY === "scroll" ||
      overflowY === "overlay"
    ) {
      return current;
    }
    current = current.parentElement;
  }
  return null;
}

/**
 * 表格基础配套组件：吸底分页表尾。
 * 把可选横向滚动条槽位、范围统计、每页条数与分页器组合在同一容器中，
 * 是否吸底、高度测量与批量条停靠仍由宿主决定。
 */
export function TableFooter({
  summary,
  pagination,
  pageSize,
  scrollbar,
  footerRef,
  className,
  sticky = true,
  children,
}: TableFooterProps) {
  const localRef = useRef<HTMLDivElement>(null);
  const [stickyReady, setStickyReady] = useState(sticky);

  const setFooterElement = useCallback(
    (node: HTMLDivElement | null) => {
      localRef.current = node;
      if (!footerRef) return;
      if (typeof footerRef === "function") footerRef(node);
      else (footerRef as { current: HTMLDivElement | null }).current = node;
    },
    [footerRef],
  );

  useLayoutEffect(() => {
    if (!sticky) {
      setStickyReady(false);
      return;
    }
    const footer = localRef.current;
    const card = footer?.parentElement;
    if (!footer || !card) {
      setStickyReady(true);
      return;
    }

    // 表卡片整块位于可视区下方时，sticky bottom 会被夹到卡片顶部；
    // 只有卡片顶部已在可视区底部留出表尾（及表头）空间后才启用吸底。
    const scrollRoot = findScrollRoot(card);
    let disposed = false;
    let intersectionObserver: IntersectionObserver | null = null;
    let dialogObserver: MutationObserver | null = null;
    const observe = () => {
      if (disposed) return;
      if (typeof IntersectionObserver === "undefined") {
        setStickyReady(true);
        return;
      }
      const footerHeight = Math.ceil(footer.getBoundingClientRect().height);
      const headerHeight = Math.ceil(
        card.querySelector("thead")?.getBoundingClientRect().height ?? 0,
      );
      const rootRect = scrollRoot?.getBoundingClientRect();
      const viewportTop = rootRect?.top ?? 0;
      const viewportBottom = rootRect?.bottom ?? window.innerHeight;
      const limit = viewportBottom - footerHeight - headerHeight;
      const cardRect = card.getBoundingClientRect();
      setStickyReady(cardRect.top <= limit && cardRect.bottom > viewportTop);
      intersectionObserver?.disconnect();
      intersectionObserver = new IntersectionObserver(
        (entries) => {
          const entry = entries[entries.length - 1];
          if (entry) setStickyReady(entry.isIntersecting);
        },
        {
          root: scrollRoot,
          rootMargin: `0px 0px -${footerHeight + headerHeight}px 0px`,
          threshold: 0,
        },
      );
      intersectionObserver.observe(card);
    };
    observe();
    const resizeObserver =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(observe);
    resizeObserver?.observe(footer);
    if (scrollRoot) resizeObserver?.observe(scrollRoot);
    const dialog = card.closest("dialog");
    if (dialog && typeof MutationObserver !== "undefined") {
      dialogObserver = new MutationObserver(() => {
        observe();
        window.requestAnimationFrame(observe);
      });
      dialogObserver.observe(dialog, {
        attributes: true,
        attributeFilter: ["open"],
      });
    }
    window.addEventListener("resize", observe);
    return () => {
      disposed = true;
      intersectionObserver?.disconnect();
      dialogObserver?.disconnect();
      resizeObserver?.disconnect();
      window.removeEventListener("resize", observe);
    };
  }, [sticky]);

  const classes = [
    "table-footer",
    "table-footer-structured",
    sticky && stickyReady ? "table-footer-sticky" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} ref={setFooterElement}>
      {scrollbar}
      <div className="table-footer-main">
        <span className="table-footer-summary">{summary}</span>
        <div className="table-footer-actions">
          {children}
          {pageSize ? (
            <label className="page-size">
              每页
              <select
                value={pageSize.value}
                disabled={pageSize.disabled}
                onChange={(event) => pageSize.onChange(Number(event.target.value))}
                aria-label="每页条数"
              >
                {pageSize.options.map((size) => (
                  <option key={size} value={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {pagination}
        </div>
      </div>
    </div>
  );
}
