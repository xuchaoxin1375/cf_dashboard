import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type {
  ActionDraft,
  ApiProxyUpdate,
  Attachments,
  RuntimeSettings,
} from "./types";
import { buildJobPayload } from "./shared/actions";
import { loadRuntime, saveRuntime } from "./shared/runtime";
import { readStoredZoneBatchId } from "./shared/zoneBatch";
import { zoneDetailPath } from "./shared/zoneDetail";
import {
  downloadAnomaliesCsv,
  downloadFailuresCsv,
  useAccounts,
  useCancelJob,
  useChangePassword,
  useExecuteJob,
  useJob,
  useJobs,
  useMeta,
  useProxySettings,
  useRerunJob,
  useSubmitJob,
  useUpdateProxySettings,
  useZones,
} from "./api/hooks";
import { proxyModeLabel } from "./shared/proxy";
import { AUTH_REQUIRED_EVENT, ApiError, setAuthToken } from "./api/client";
import AuthGate from "./components/AuthGate";
import AppChrome from "./app/AppChrome";
import AppOverlays from "./app/AppOverlays";
import AppRoutes from "./app/AppRoutes";
import { messageOf } from "./app/constants";
import { useSidebarPinned, useThemePreference } from "./app/preferences";

const TaskDrawer = lazy(() => import("./components/TaskDrawer"));

export default function App() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const isDetailRoute = /^\/zones\/[^/]+\/[^/]+/.test(location.pathname);
  const locationState = location.state as { zonesView?: unknown } | null;
  const locationZonesView = locationState?.zonesView;
  const [theme, setTheme] = useThemePreference();
  const [navOpen, setNavOpen] = useState(false);
  const [taskDrawerOpen, setTaskDrawerOpen] = useState(false);
  const [taskDrawerMounted, setTaskDrawerMounted] = useState(false);
  const [sidebarPinned, setSidebarPinned] = useSidebarPinned();
  const [account, setAccount] = useState("");
  const [zone, setZone] = useState("");
  const [zonesWanted, setZonesWanted] = useState(false);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [addZonesOpen, setAddZonesOpen] = useState(() =>
    Boolean(readStoredZoneBatchId()),
  );
  const [attachments, setAttachments] = useState<Attachments>({
    whitelist: null,
    resume: null,
  });
  const [runtime, setRuntime] = useState<RuntimeSettings>(() => loadRuntime());
  const [proxyOpen, setProxyOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");

  const metaQuery = useMeta();
  const metaUnauthorized =
    metaQuery.error instanceof ApiError && metaQuery.error.status === 401;
  const needsAuth = authRequired || metaUnauthorized;
  const canChangePassword = Boolean(metaQuery.data?.requires_auth);
  const proxyQuery = useProxySettings(proxyOpen);
  const updateProxy = useUpdateProxySettings();
  const changePassword = useChangePassword();
  const accountsQuery = useAccounts();
  const zonesQuery = useZones(account, zonesWanted);
  const jobsQuery = useJobs();
  const jobQuery = useJob(
    selectedJobId,
    taskDrawerOpen && Boolean(selectedJobId),
  );
  const submitJob = useSubmitJob();
  const executeJob = useExecuteJob();
  const rerunJob = useRerunJob();
  const cancelJob = useCancelJob();

  const accounts = accountsQuery.data ?? [];
  const zones = zonesQuery.data ?? [];
  const jobs = jobsQuery.data ?? [];
  const selectedJob = selectedJobId
    ? jobQuery.data ?? jobs.find((job) => job.id === selectedJobId) ?? null
    : null;

  const accountsError = accountsQuery.error
    ? messageOf(accountsQuery.error)
    : null;
  const jobsError = jobsQuery.error ? messageOf(jobsQuery.error) : null;
  const seenJobs = useRef<Set<string> | null>(null);

  useEffect(() => {
    if (!jobs.length) return;
    if (!seenJobs.current) {
      // 首次加载只记录历史任务，不因已有任务触发记录重拉。
      seenJobs.current = new Set(jobs.map((job) => job.id));
      return;
    }
    let executeFinished = false;
    let zonesChanged = false;
    for (const job of jobs) {
      if (job.kind !== "execute") continue;
      if (!["done", "failed", "cancelled"].includes(job.status)) continue;
      if (seenJobs.current.has(job.id)) continue;
      seenJobs.current.add(job.id);
      executeFinished = true;
      if (["add", "delete_zone", "provision"].includes(job.mode)) {
        zonesChanged = true;
      }
    }
    if (executeFinished) {
      // 执行任务完成后后台同步一次记录，保留旧数据，不闪整表骨架。
      void queryClient.invalidateQueries({
        queryKey: ["records-bootstrap", account, zone],
      });
      void queryClient.invalidateQueries({
        queryKey: ["records-page", account, zone],
      });
    }
    if (zonesChanged) {
      void queryClient.invalidateQueries({ queryKey: ["zones", account] });
      void queryClient.invalidateQueries({ queryKey: ["zone-directory"] });
    }
  }, [jobs, account, zone, queryClient]);

  useEffect(() => {
    saveRuntime(runtime);
  }, [runtime]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 3600);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    function onAuthRequired() {
      setAuthRequired(true);
    }
    window.addEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
    return () => window.removeEventListener(AUTH_REQUIRED_EVENT, onAuthRequired);
  }, []);

  useEffect(() => {
    if (!account || !accountsQuery.isSuccess) return;
    if (!accounts.some((item) => item.name === account)) {
      setAccount("");
      setZone("");
      setZonesWanted(false);
      if (isDetailRoute) {
        navigate("/zones", {
          replace: true,
          state: locationZonesView
            ? { zonesView: locationZonesView }
            : undefined,
        });
      }
    }
  }, [
    accounts,
    accountsQuery.isSuccess,
    account,
    isDetailRoute,
    locationZonesView,
    navigate,
  ]);

  const syncDetailScope = useCallback(
    (nextAccount: string, nextZone: string) => {
      setAccount((current) => (current === nextAccount ? current : nextAccount));
      setZone((current) => (current === nextZone ? current : nextZone));
      setZonesWanted(true);
    },
    [],
  );

  const navigateToDetail = useCallback(
    (nextAccount: string, nextZone: string) => {
      if (!nextAccount || !nextZone) return;
      setNavOpen(false);
      navigate(zoneDetailPath(nextAccount, nextZone));
    },
    [navigate],
  );

  function notify(message: string) {
    setToast(message);
  }

  function chooseAccount(name: string) {
    setAccount(name);
    setZone("");
    setZonesWanted(false);
    setNavOpen(false);
    if (isDetailRoute) {
      // 切换账号后回到域名管理，按新账号默认范围展示，不沿用旧账号的列表视图。
      navigate("/zones");
    }
  }

  function chooseScope(nextAccount: string, nextZone: string) {
    setAccount(nextAccount);
    setZone(nextZone);
    setZonesWanted(Boolean(nextZone));
    setNavOpen(false);
    if (!isDetailRoute) return;
    if (!nextAccount || !nextZone) {
      navigate("/zones");
      return;
    }
    navigate(zoneDetailPath(nextAccount, nextZone), {
      state: locationZonesView ? { zonesView: locationZonesView } : undefined,
    });
  }

  function openTasks(jobId?: string) {
    setTaskDrawerMounted(true);
    setTaskDrawerOpen(true);
    setSelectedJobId(jobId ?? null);
    setNavOpen(false);
  }

  const closeTaskDrawer = useCallback(() => {
    setTaskDrawerOpen(false);
  }, []);

  function openJob(jobId: string) {
    openTasks(jobId);
  }

  function openProxySettings() {
    setTaskDrawerOpen(false);
    setProxyOpen(true);
  }

  async function handleProxySave(
    payload: ApiProxyUpdate,
  ): Promise<string | null> {
    try {
      const data = await updateProxy.mutateAsync(payload);
      setProxyOpen(false);
      setNavOpen(false);
      if (data.total === 0) {
        notify("代理配置已清空");
      } else if (!data.enabled) {
        notify(`代理配置已保存：${data.total} 个（未启用）`);
      } else if (data.count === 0) {
        notify("代理总开关已开，但没有启用任何代理，当前仍直连");
      } else {
        notify(
          `代理已启用：${data.count}/${data.total} 个（${proxyModeLabel(data.mode)}）`,
        );
      }
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  function openAddZones() {
    setNavOpen(false);
    setTaskDrawerOpen(false);
    setAddZonesOpen(true);
  }

  async function handlePreview(draft: ActionDraft): Promise<string | null> {
    try {
      const result = await submitJob.mutateAsync(
        buildJobPayload(draft, account, zone, { attachments, runtime }),
      );
      notify("预览任务已提交：" + result.job_id);
      return result.job_id;
    } catch (error) {
      notify("提交预览失败：" + messageOf(error));
      return null;
    }
  }

  async function handleZoneBulkPreview(
    payload: Record<string, unknown>,
  ): Promise<string | null> {
    try {
      const result = await submitJob.mutateAsync(payload);
      notify("预览任务已提交：" + result.job_id);
      return result.job_id;
    } catch (error) {
      notify("提交预览失败：" + messageOf(error));
      return null;
    }
  }

  async function executePreviewJob(jobId: string): Promise<string | null> {
    try {
      const result = await executeJob.mutateAsync(jobId);
      notify(
        "已提交执行任务：" + result.job_id + "（可在任务与日志查看）",
      );
      return result.job_id;
    } catch (error) {
      notify("执行失败：" + messageOf(error));
      return null;
    }
  }

  async function handleRerun(jobId: string) {
    try {
      const result = await rerunJob.mutateAsync({ jobId, failedOnly: true });
      setTaskDrawerMounted(true);
      setTaskDrawerOpen(true);
      setSelectedJobId(result.job_id);
      notify("已提交失败域重跑：" + result.job_id);
    } catch (error) {
      notify("重跑失败：" + messageOf(error));
    }
  }

  async function handleCancel(jobId: string) {
    try {
      await cancelJob.mutateAsync(jobId);
      notify("已请求取消：" + jobId);
    } catch (error) {
      notify("取消失败：" + messageOf(error));
    }
  }

  async function handleDownload(jobId: string, kind: "failures" | "anomalies") {
    try {
      if (kind === "failures") await downloadFailuresCsv(jobId);
      else await downloadAnomaliesCsv(jobId);
      notify(kind === "failures" ? "已下载失败清单" : "已下载请求异常 CSV");
    } catch (error) {
      notify("下载失败：" + messageOf(error));
    }
  }

  async function handleAuthSubmit(
    password: string,
  ): Promise<string | null> {
    if (authBusy) return "正在验证，请稍候";
    setAuthBusy(true);
    setAuthError("");
    setAuthToken(password);
    const result = await metaQuery.refetch();
    if (result.error) {
      const unauthorized =
        result.error instanceof ApiError && result.error.status === 401;
      const message = unauthorized
        ? "口令不正确，请重试"
        : "无法连接 WebUI：" + messageOf(result.error);
      setAuthError(message);
      setAuthBusy(false);
      return message;
    }
    setAuthRequired(false);
    setAuthBusy(false);
    setAuthError("");
    await queryClient.invalidateQueries();
    notify("已进入控制台");
    return null;
  }

  async function handlePasswordChange(
    current: string,
    next: string,
  ): Promise<string | null> {
    try {
      await changePassword.mutateAsync({
        current_password: current,
        new_password: next,
      });
      // 新口令立即成为本浏览器的令牌；旧令牌的迟到 401 不会清掉它。
      setAuthToken(next);
      setAuthRequired(false);
      setPasswordOpen(false);
      notify("访问口令已修改，其他设备需用新口令重新登录");
      await metaQuery.refetch();
      return null;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setPasswordOpen(false);
        setAuthRequired(true);
        return "当前口令已失效，请重新输入";
      }
      return "修改失败：" + messageOf(error);
    }
  }

  const runningJobs = jobs.filter(
    (job) => job.status === "running" || job.status === "pending",
  ).length;

  if (needsAuth) {
    return (
      <AuthGate
        busy={authBusy}
        error={authError}
        onSubmit={handleAuthSubmit}
      />
    );
  }

  return (
    <div
      className={`app ${sidebarPinned ? "" : "rail"} ${
        navOpen ? "nav-open" : ""
      } ${taskDrawerOpen ? "drawer-open" : ""} ${
        isDetailRoute ? "zone-detail-route" : ""
      }`}
    >
      <AppChrome
        theme={theme}
        setTheme={setTheme}
        navOpen={navOpen}
        setNavOpen={setNavOpen}
        sidebarPinned={sidebarPinned}
        setSidebarPinned={setSidebarPinned}
        canChangePassword={canChangePassword}
        setPasswordOpen={setPasswordOpen}
        runningJobs={runningJobs}
        metaQuery={metaQuery}
        tasksOpen={taskDrawerOpen}
        openTasks={() => openTasks()}
        openProxySettings={openProxySettings}
        accounts={accounts}
        zones={zones}
        account={account}
        zone={zone}
        accountsQuery={accountsQuery}
        zonesQuery={zonesQuery}
        accountsError={accountsError}
        chooseAccount={chooseAccount}
        chooseScope={chooseScope}
        openAddZones={openAddZones}
        onManageZones={() => {
          setNavOpen(false);
          navigate("/zones");
        }}
      />

      <main className="main" id="main" tabIndex={-1}>
        <AppRoutes
          account={account}
          zone={zone}
          accounts={accounts}
          runtime={runtime}
          attachments={attachments}
          taskDrawerOpen={taskDrawerOpen}
          onDetailScope={syncDetailScope}
          onOpenDetail={navigateToDetail}
          onCloseTasks={closeTaskDrawer}
          onPreview={handlePreview}
          onZoneBulkPreview={handleZoneBulkPreview}
          onExecutePreview={async (jobId) =>
            Boolean(await executePreviewJob(jobId))
          }
          onAddZone={openAddZones}
          onOpenJob={openJob}
          setAttachments={setAttachments}
          setRuntime={setRuntime}
          notify={notify}
        />
      </main>

      <AppOverlays
        toast={toast}
        addZonesOpen={addZonesOpen}
        accounts={accounts}
        account={account}
        chooseAccount={chooseAccount}
        setAddZonesOpen={setAddZonesOpen}
        notify={notify}
        proxyOpen={proxyOpen}
        proxyQuery={proxyQuery}
        handleProxySave={handleProxySave}
        setProxyOpen={setProxyOpen}
        passwordOpen={passwordOpen}
        handlePasswordChange={handlePasswordChange}
        setPasswordOpen={setPasswordOpen}
      />

      {taskDrawerMounted && (
        <Suspense fallback={null}>
          <TaskDrawer
            open={taskDrawerOpen}
            onClose={closeTaskDrawer}
            jobs={jobs}
            jobsLoading={jobsQuery.isPending}
            jobsError={jobsError}
            selectedJob={selectedJob}
            onSelectJob={(job) => setSelectedJobId(job?.id ?? null)}
            onRerun={handleRerun}
            onCancel={handleCancel}
            onDownload={handleDownload}
            onExecutePreview={async (jobId) => {
              const nextId = await executePreviewJob(jobId);
              if (!nextId) return false;
              setSelectedJobId(nextId);
              return true;
            }}
            onRetryJobs={() => void jobsQuery.refetch()}
          />
        </Suspense>
      )}
    </div>
  );
}
