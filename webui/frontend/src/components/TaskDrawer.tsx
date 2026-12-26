import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Job } from "../types";
import TaskPanel from "./inspector/TaskPanel";

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function focusableItems(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (element) =>
      element.getClientRects().length > 0 &&
      getComputedStyle(element).visibility !== "hidden",
  );
}

export default function TaskDrawer({
  open,
  onClose,
  jobs,
  jobsLoading,
  jobsError,
  selectedJob,
  onSelectJob,
  onRerun,
  onCancel,
  onDownload,
  onExecutePreview,
  onRetryJobs,
}: {
  open: boolean;
  onClose: () => void;
  jobs: Job[];
  jobsLoading: boolean;
  jobsError: string | null;
  selectedJob: Job | null;
  onSelectJob: (job: Job | null) => void;
  onRerun: (jobId: string) => Promise<void>;
  onCancel: (jobId: string) => Promise<void>;
  onDownload: (jobId: string, kind: "failures" | "anomalies") => Promise<void>;
  onExecutePreview: (jobId: string) => Promise<boolean>;
  onRetryJobs: () => void;
}) {
  const drawerRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const previousRef = useRef<HTMLElement | null>(null);
  const closeCallback = useRef(onClose);
  closeCallback.current = onClose;
  const [overlay, setOverlay] = useState(() =>
    window.matchMedia("(max-width: 1180px)").matches,
  );
  const overlayRef = useRef(overlay);
  overlayRef.current = overlay;

  useEffect(() => {
    const query = window.matchMedia("(max-width: 1180px)");
    const update = () => setOverlay(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    if (!open) return;
    previousRef.current = document.activeElement as HTMLElement | null;
    const timer = window.setTimeout(() => closeRef.current?.focus(), 20);

    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape") {
        if (document.querySelector(".modal-backdrop")) return;
        event.preventDefault();
        event.stopPropagation();
        closeCallback.current();
        return;
      }
      if (event.key !== "Tab" || !overlayRef.current) return;
      const root = drawerRef.current;
      if (!root) return;
      const items = focusableItems(root);
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("keydown", onKeyDown);
      if (document.querySelector(".zone-detail-layer")) return;
      const previous = previousRef.current;
      if (
        previous &&
        previous !== document.body &&
        document.contains(previous) &&
        previous.getClientRects().length > 0
      ) {
        previous.focus();
      } else {
        document.querySelector<HTMLElement>("[data-tasks-button]")?.focus();
      }
    };
  }, [open]);

  useEffect(() => {
    if (!open || !overlay) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open, overlay]);

  return (
    <>
      <aside
        ref={drawerRef}
        className={`drawer task-drawer ${open ? "open" : ""}`}
        role={overlay ? "dialog" : "region"}
        aria-modal={overlay && open ? true : undefined}
        aria-labelledby="task-drawer-title"
        aria-hidden={!open}
        inert={!open}
        data-task-drawer
      >
        <header className="drawer-head">
          <div className="drawer-head-row">
            <div className="drawer-head-copy">
              <h2 id="task-drawer-title">任务与日志</h2>
              <p>预览、执行与失败重跑 · 任意页面可打开</p>
            </div>
            <button
              type="button"
              className="icon-button"
              ref={closeRef}
              onClick={onClose}
              aria-label="关闭任务与日志"
              title="关闭任务与日志"
              data-task-drawer-close
            >
              <X size={18} aria-hidden="true" />
            </button>
          </div>
        </header>
        <div className="drawer-body task-drawer-body">
          {open && (
            <TaskPanel
              jobs={jobs}
              jobsLoading={jobsLoading}
              jobsError={jobsError}
              selectedJob={selectedJob}
              onSelectJob={onSelectJob}
              onRerun={onRerun}
              onCancel={onCancel}
              onDownload={onDownload}
              onExecutePreview={onExecutePreview}
              onRetryJobs={onRetryJobs}
            />
          )}
        </div>
      </aside>

      <button
        type="button"
        className="drawer-backdrop"
        onClick={onClose}
        aria-label="关闭任务与日志遮罩"
        tabIndex={-1}
      />
    </>
  );
}
