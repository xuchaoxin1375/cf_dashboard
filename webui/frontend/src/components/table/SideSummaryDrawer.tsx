import { X } from "lucide-react";
import {
  Fragment,
  type ReactNode,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { useMediaQuery } from "../../shared/useMediaQuery";
import { BottomSheetDialog } from "./BottomSheetDialog";

export interface SideDrawerField {
  key: string;
  label: string;
  content: ReactNode;
  mono?: boolean;
}

export type SideSummaryCloseReason = "close" | "escape" | "outside";

export interface SideDrawerAction {
  key: string;
  label: string;
  icon?: ReactNode;
  /** 路由跳转动作使用 Link；与 onClick 互斥。 */
  to?: string;
  state?: unknown;
  /** 外链动作渲染为 a[href]；与 to/onClick 互斥。 */
  href?: string;
  target?: string;
  rel?: string;
  onClick?: () => void;
  primary?: boolean;
  danger?: boolean;
  disabled?: boolean;
  busy?: boolean;
  ariaLabel?: string;
  title?: string;
}

/**
 * 行/卡片摘要抽屉（中间抽屉）：
 * - 宽屏（>800px）为非模态分层右侧覆盖层：固定定位、无遮罩、不推挤主内容、
 *   不抢焦点、不困焦点，主内容/侧栏仍可点击；允许适度阴影与聚焦层次（阴影、focus-within
 *   强调、活动行/卡片标识），但不得阻断抽屉外部交互；点击抽屉外部默认关闭且不抢焦点，
 *   层级低于锚定气泡与模态；
 * - 窄屏（≤800px）切换为原生模态底部弹窗：遮罩、焦点圈定、正文内滚；
 * - 退出时保持挂载播放动画，结束后卸载并调用 onExited 供宿主清理内容与回焦触发元素；
 *   宽屏点外关闭由宿主保持实际点击目标的焦点。
 */
export function SideSummaryDrawer({
  open,
  title,
  summaryKind = "zone",
  closeLabel = summaryKind === "site" ? "关闭站点摘要" : "关闭域名摘要",
  badges,
  fields,
  sections,
  actions = [],
  dataZone,
  dataSite,
  className,
  onClose,
  onExited,
}: {
  open: boolean;
  title: string;
  /** 摘要对象类型：域名页保持 zone 既有 data-zone-summary* 锚点；站点清单使用 site。 */
  summaryKind?: "zone" | "site";
  closeLabel?: string;
  badges?: ReactNode;
  fields: readonly SideDrawerField[];
  /** 字段列表之后的附加分区（如只读摘要分组），随正文一起滚动。 */
  sections?: ReactNode;
  actions?: readonly SideDrawerAction[];
  dataZone?: string;
  dataSite?: string;
  className?: string;
  onClose: (reason?: SideSummaryCloseReason) => void;
  onExited: () => void;
}) {
  const isNarrow = useMediaQuery("(max-width: 800px)");
  const titleId = useId();
  const overlayRef = useRef<HTMLElement>(null);
  const [mounted, setMounted] = useState(open);
  const openRef = useRef(open);
  openRef.current = open;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onExitedRef = useRef(onExited);
  onExitedRef.current = onExited;
  const render = open || mounted;
  const closing = render && !open;

  useEffect(() => {
    if (open) setMounted(true);
  }, [open]);

  function finishClose() {
    if (openRef.current) return;
    setMounted(false);
    onExitedRef.current();
  }

  // 宽屏覆盖层退出动画结束或超时兜底后完成关闭；窄屏由 BottomSheetDialog 自己的动画收尾驱动。
  useLayoutEffect(() => {
    if (!closing || isNarrow) return;
    const overlay = overlayRef.current;
    if (!overlay) return;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      finishClose();
    };
    const handleAnimationEnd = (event: AnimationEvent) => {
      if (event.target !== overlay) return;
      if (event.animationName === "side-summary-out") finish();
    };
    overlay.addEventListener("animationend", handleAnimationEnd);
    const timer = window.setTimeout(finish, 240);
    return () => {
      window.clearTimeout(timer);
      overlay.removeEventListener("animationend", handleAnimationEnd);
    };
    // finishClose 每次渲染重新创建，但只依赖 refs；以 closing/isNarrow 驱动即可。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [closing, isNarrow]);

  // 非模态覆盖层：点击抽屉外部（非抽屉内、非顶层模态/气泡）默认关闭，点外关闭不抢焦点。
  useEffect(() => {
    if (isNarrow || !render || closing) return;
    const handlePointerDown = (event: PointerEvent) => {
      const overlay = overlayRef.current;
      if (!overlay) return;
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (overlay.contains(target)) return;
      if (
        target instanceof Element &&
        target.closest("dialog[open], .popover-panel")
      ) {
        return;
      }
      onCloseRef.current("outside");
    };
    document.addEventListener("pointerdown", handlePointerDown, true);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown, true);
    };
  }, [closing, isNarrow, render]);

  // 非模态覆盖层：Esc 关闭；若顶层存在模态弹窗或锚定气泡，让它们优先处理 Esc。
  useEffect(() => {
    if (isNarrow || !render || closing) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) {
        return;
      }
      if (document.querySelector("dialog[open], .popover-panel")) return;
      const target = event.target;
      if (target instanceof Element) {
        const dialog = target.closest('[role="dialog"]');
        if (dialog && dialog !== overlayRef.current) return;
      }
      event.preventDefault();
      onCloseRef.current("escape");
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [closing, isNarrow, render]);

  if (!render) return null;

  const body = (
    <>
      {badges ? <div className="side-summary-badges">{badges}</div> : null}
      <dl className="side-summary-fields">
        {fields.map((field) => (
          <Fragment key={field.key}>
            <dt data-summary-field={field.key}>{field.label}</dt>
            <dd
              data-summary-value={field.key}
              className={field.mono ? "is-mono" : undefined}
            >
              {field.content}
            </dd>
          </Fragment>
        ))}
      </dl>
      {sections}
    </>
  );

  const actionNodes =
    actions.length > 0 ? (
      <div className="side-summary-actions">
        {actions.map((action) => {
          const actionClass = `button ${
            action.primary ? "primary" : "ghost"
          }${action.danger ? " danger danger-text" : ""} side-summary-action`;
          const content = (
            <>
              {action.icon}
              <span>{action.label}</span>
            </>
          );
          if (action.to) {
            return (
              <Link
                key={action.key}
                className={actionClass}
                to={action.to}
                state={action.state}
                data-summary-action={action.key}
                aria-label={action.ariaLabel}
                title={action.title}
              >
                {content}
              </Link>
            );
          }
          if (action.href) {
            return (
              <a
                key={action.key}
                className={actionClass}
                href={action.href}
                target={action.target}
                rel={action.rel}
                data-summary-action={action.key}
                aria-label={action.ariaLabel}
                title={action.title}
              >
                {content}
              </a>
            );
          }
          return (
            <button
              key={action.key}
              type="button"
              className={actionClass}
              disabled={action.disabled}
              aria-busy={action.busy || undefined}
              data-summary-action={action.key}
              aria-label={action.ariaLabel}
              title={action.title}
              onClick={action.onClick}
            >
              {content}
            </button>
          );
        })}
      </div>
    ) : null;

  const summaryAttrs =
    summaryKind === "site"
      ? {
          "data-site-summary": "",
          "data-site-summary-site": dataSite,
        }
      : {
          "data-zone-summary": "",
          "data-zone-summary-zone": dataZone,
        };

  if (isNarrow) {
    return (
      <BottomSheetDialog
        title={title}
        closeLabel={closeLabel}
        className={`side-summary-sheet${className ? ` ${className}` : ""}`}
        dataAttributes={{
          "data-summary-kind": summaryKind,
          ...summaryAttrs,
        }}
        closing={closing}
        onClose={(reason) => {
          if (!closing) onCloseRef.current(reason);
        }}
        onExited={finishClose}
        footer={actionNodes}
      >
        <div
          className="side-summary-content"
          data-summary-kind={summaryKind}
          {...summaryAttrs}
        >
          {body}
        </div>
      </BottomSheetDialog>
    );
  }

  const overlay = (
    <aside
      ref={overlayRef}
      className={`side-summary-drawer${className ? ` ${className}` : ""}`}
      role="dialog"
      aria-modal="false"
      aria-labelledby={titleId}
      data-summary-kind={summaryKind}
      {...summaryAttrs}
      data-presentation="overlay"
      data-state={closing ? "closing" : "open"}
    >
      <header className="side-summary-header">
        <h2 id={titleId}>{title}</h2>
        <button
          type="button"
          className="icon-button side-summary-close"
          aria-label={closeLabel}
          title={closeLabel}
          onClick={() => {
            if (!closing) onCloseRef.current("close");
          }}
        >
          <X size={17} aria-hidden="true" />
        </button>
      </header>
      <div className="side-summary-body">{body}</div>
      {actionNodes ? (
        <footer className="side-summary-footer">{actionNodes}</footer>
      ) : null}
    </aside>
  );

  return createPortal(overlay, document.body);
}
