import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type {
  ActionDraft,
  Attachments,
  DnsRecord,
  InspectorTab,
  RecordCreateValues,
  RecordFilters,
  RecordPatchValues,
  RuntimeSettings,
} from "./types";
import type { ApiProxyUpdate } from "./types";
import { buildJobPayload } from "./shared/actions";
import { loadRuntime, saveRuntime } from "./shared/runtime";
import { readStoredZoneBatchId } from "./shared/zoneBatch";
import {
  downloadAnomaliesCsv,
  downloadFailuresCsv,
  downloadRecordsJson,
  useAccounts,
  useBulkDeleteRecords,
  useBulkUpdateRecords,
  useCancelJob,
  useChangePassword,
  useCreateRecord,
  useExecuteJob,
  useJob,
  useJobs,
  useMeta,
  usePatchRecord,
  useProxySettings,
  useRecordsBootstrap,
  useRecordsServerPage,
  useRerunJob,
  useSubmitJob,
  useUpdateProxySettings,
  useZones,
  refreshRecordsCache,
} from "./api/hooks";
import { proxyModeLabel } from "./shared/proxy";
import { AUTH_REQUIRED_EVENT, ApiError, setAuthToken } from "./api/client";
import AuthGate from "./components/AuthGate";
import AppChrome from "./app/AppChrome";
import AppOverlays from "./app/AppOverlays";
import AppRoutes from "./app/AppRoutes";
import { DEFAULT_FILTERS, messageOf } from "./app/constants";
import {
  normalizeFilterConditionState,
  serializeFilterCondition,
} from "./components/table/filter-condition-model";
import { RECORD_CONDITION_SPEC } from "./shared/recordFilterSpec";
import { useSidebarPinned, useThemePreference } from "./app/preferences";
import { useRecordPage } from "./app/useRecordPage";

export default function App() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const workspaceActive = location.pathname === "/";
  const [theme, setTheme] = useThemePreference();
  const [navOpen, setNavOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [sidebarPinned, setSidebarPinned] = useSidebarPinned();
  const [account, setAccount] = useState("");
  const [zone, setZone] = useState("");
  const [zonesWanted, setZonesWanted] = useState(false);
  const [addZonesOpen, setAddZonesOpen] = useState(() =>
    Boolean(readStoredZoneBatchId()),
  );
  const [filters, setFilters] = useState<RecordFilters>(DEFAULT_FILTERS);
  const [selected, setSelected] = useState<Map<string, DnsRecord>>(new Map());
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("action");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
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
  const bootstrapQuery = useRecordsBootstrap(account, zone, workspaceActive);
  const recordsMode = bootstrapQuery.data?.mode ?? "local";
  const serverRecordsQuery = useRecordsServerPage(
    account,
    zone,
    filters,
    workspaceActive && recordsMode === "server",
  );
  const jobsQuery = useJobs();
  const jobQuery = useJob(
    selectedJobId,
    drawerOpen && inspectorTab === "tasks",
  );
  const submitJob = useSubmitJob();
  const executeJob = useExecuteJob();
  const rerunJob = useRerunJob();
  const cancelJob = useCancelJob();
  const bulkUpdateRecords = useBulkUpdateRecords();
  const bulkDeleteRecords = useBulkDeleteRecords();
  const patchRecord = usePatchRecord();
  const createRecord = useCreateRecord();

  const accounts = accountsQuery.data ?? [];
  const zones = zonesQuery.data ?? [];
  const allRecords =
    bootstrapQuery.data?.mode === "local" ? bootstrapQuery.data.items : [];
  const { bootstrapPage, pageCount, recordPage } = useRecordPage({
    allRecords,
    filters,
    recordsMode,
    bootstrapData: bootstrapQuery.data,
    serverData: serverRecordsQuery.data,
  });
  const jobs = jobsQuery.data ?? [];
  const selectedIds = useMemo(() => new Set(selected.keys()), [selected]);
  const selectedRecords = useMemo(() => [...selected.values()], [selected]);
  const selectedJob = selectedJobId
    ? jobQuery.data ?? jobs.find((job) => job.id === selectedJobId) ?? null
    : null;

  const accountsError = accountsQuery.error ? messageOf(accountsQuery.error) : null;
  const zonesError = zonesQuery.error ? messageOf(zonesQuery.error) : null;
  const recordsErrorSource =
    bootstrapQuery.error ??
    (recordsMode === "server" ? serverRecordsQuery.error : null);
  const recordsError = recordsErrorSource ? messageOf(recordsErrorSource) : null;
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
    setNavOpen(false);
    if (!workspaceActive) setDrawerOpen(false);
  }, [location.pathname, workspaceActive]);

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
    if (!account) return;
    if (!accounts.some((item) => item.name === account)) {
      setAccount("");
      setZone("");
      setZonesWanted(false);
    }
  }, [accounts, account]);

  useEffect(() => {
    setSelected(new Map());
    setFilters(DEFAULT_FILTERS);
    setInspectorTab("action");
    setDrawerOpen(false);
  }, [account, zone]);

  useEffect(() => {
    if (!workspaceActive) return;
    if (filters.page > pageCount) {
      setFilters((current) => ({ ...current, page: pageCount }));
    }
  }, [workspaceActive, filters.page, pageCount]);

  function notify(message: string) {
    setToast(message);
  }

  const updateFilters = useCallback((patch: Partial<RecordFilters>) => {
    setFilters((current) => ({
      ...current,
      ...patch,
      page: patch.page ?? 1,
    }));
  }, []);

  function chooseAccount(name: string) {
    setAccount(name);
    setZone("");
    setZonesWanted(false);
    setSelected(new Map());
    setFilters(DEFAULT_FILTERS);
    setNavOpen(false);
    setDrawerOpen(false);
  }

  function chooseScope(nextAccount: string, nextZone: string) {
    setAccount(nextAccount);
    setZone(nextZone);
    setZonesWanted(Boolean(nextZone));
    setSelected(new Map());
    setFilters(DEFAULT_FILTERS);
    setNavOpen(false);
    setDrawerOpen(false);
  }

  function toggleRecord(record: DnsRecord) {
    setSelected((current) => {
      const next = new Map(current);
      if (next.has(record.id)) next.delete(record.id);
      else next.set(record.id, record);
      return next;
    });
  }

  function toggleAll(items: DnsRecord[]) {
    setSelected((current) => {
      const next = new Map(current);
      const allSelected =
        items.length > 0 && items.every((item) => current.has(item.id));
      if (allSelected) {
        items.forEach((item) => next.delete(item.id));
      } else {
        items.forEach((item) => next.set(item.id, item));
      }
      return next;
    });
  }

  function clearSelection() {
    setSelected(new Map());
  }

  function openDrawer(tab?: InspectorTab) {
    if (tab) setInspectorTab(tab);
    setDrawerOpen(true);
    setNavOpen(false);
  }

  function closeDrawer() {
    setDrawerOpen(false);
  }

  function openTasks() {
    setInspectorTab("tasks");
    setSelectedJobId(null);
    setDrawerOpen(true);
    setNavOpen(false);
    if (!workspaceActive) navigate("/");
  }

  function openProxySettings() {
    setDrawerOpen(false);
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

  function openScope(nextAccount: string, nextZone: string) {
    setAccount(nextAccount);
    setZone(nextZone);
    setSelected(new Map());
    setFilters(DEFAULT_FILTERS);
    setInspectorTab("action");
    setSelectedJobId(null);
    setNavOpen(false);
    setDrawerOpen(false);
    navigate("/");
  }

  function openAddZones() {
    setNavOpen(false);
    setDrawerOpen(false);
    setAddZonesOpen(true);
  }

  function openJob(jobId: string) {
    setSelectedJobId(jobId);
    setInspectorTab("tasks");
    setDrawerOpen(true);
    setNavOpen(false);
    navigate("/");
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

  async function handleExecutePreview(jobId: string): Promise<boolean> {
    try {
      const result = await executeJob.mutateAsync(jobId);
      setSelectedJobId(result.job_id);
      setInspectorTab("tasks");
      setDrawerOpen(true);
      notify("已提交执行任务：" + result.job_id);
      return true;
    } catch (error) {
      notify("执行失败：" + messageOf(error));
      return false;
    }
  }

  async function handleRerun(jobId: string) {
    try {
      const result = await rerunJob.mutateAsync({ jobId, failedOnly: true });
      setSelectedJobId(result.job_id);
      setInspectorTab("tasks");
      setDrawerOpen(true);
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

  async function handleBulkProxy(proxied: boolean) {
    const ids = [...selectedIds];
    if (!ids.length) return;
    if (ids.length > 200) {
      notify("单次批量更新至多 200 条，请减少选择");
      return;
    }
    try {
      await bulkUpdateRecords.mutateAsync({ account, zone, ids, proxied });
      notify(`已设置 ${ids.length} 条记录为${proxied ? "已代理" : "仅 DNS"}`);
      clearSelection();
    } catch (error) {
      notify("批量设置失败：" + messageOf(error));
    }
  }

  async function handleBulkContent(
    ids: string[],
    content: string,
  ): Promise<boolean> {
    if (!ids.length) return false;
    if (ids.length > 200) {
      notify("单次批量更新至多 200 条，请减少选择");
      return false;
    }
    try {
      const result = await bulkUpdateRecords.mutateAsync({
        account,
        zone,
        ids,
        content,
      });
      const failed = result.failed?.length ?? 0;
      notify(
        failed
          ? `已更新 ${result.updated?.length ?? 0} 条，失败 ${failed} 条`
          : `已更新 ${result.updated?.length ?? 0} 条记录内容`,
      );
      clearSelection();
      return true;
    } catch (error) {
      notify("批量更新失败：" + messageOf(error));
      return false;
    }
  }

  async function handleBulkDelete(ids: string[]): Promise<boolean> {
    if (!ids.length) return false;
    if (ids.length > 200) {
      notify("单次批量删除至多 200 条，请减少选择");
      return false;
    }
    try {
      const result = await bulkDeleteRecords.mutateAsync({ account, zone, ids });
      const failed = result.failed?.length ?? 0;
      notify(
        failed
          ? `已删除 ${result.deleted?.length ?? 0} 条，失败 ${failed} 条`
          : `已删除 ${result.deleted?.length ?? 0} 条记录`,
      );
      clearSelection();
      return true;
    } catch (error) {
      notify("批量删除失败：" + messageOf(error));
      return false;
    }
  }

  async function handleCreateRecord(
    values: RecordCreateValues,
  ): Promise<boolean> {
    try {
      const result = await createRecord.mutateAsync({
        account,
        zone,
        ...values,
      });
      notify(
        result.status === "unchanged"
          ? "记录已存在且内容一致"
          : result.status === "updated"
            ? "记录已更新"
            : "记录已创建",
      );
      return true;
    } catch (error) {
      notify("新增失败：" + messageOf(error));
      return false;
    }
  }

  async function handleSaveRecord(
    recordId: string,
    patch: RecordPatchValues,
  ): Promise<boolean> {
    try {
      await patchRecord.mutateAsync({
        account,
        zone,
        id: recordId,
        ...patch,
      });
      setSelected((current) => {
        const next = new Map(current);
        next.delete(recordId);
        return next;
      });
      notify("记录已保存");
      return true;
    } catch (error) {
      notify("保存失败：" + messageOf(error));
      return false;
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

  async function handleRefresh() {
    if (!account || !zone) {
      notify("先选择账号与域名");
      return;
    }
    try {
      await refreshRecordsCache(account, zone);
    } catch (error) {
      notify("刷新缓存失败：" + messageOf(error));
      return;
    }
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["records-bootstrap", account, zone],
      }),
      queryClient.invalidateQueries({
        queryKey: ["records-page", account, zone],
      }),
      queryClient.invalidateQueries({ queryKey: ["zones", account] }),
    ]);
    notify("已刷新当前范围");
  }

  function handleExportRecords() {
    if (!account || !zone) {
      notify("先选择账号与域名");
      return;
    }
    const ids = [...selectedIds];
    const conditions = ids.length
      ? { match: "all" as const, conditions: [] }
      : normalizeFilterConditionState(
          filters.conditions,
          RECORD_CONDITION_SPEC,
        );
    downloadRecordsJson({
      account,
      zone,
      ids: ids.length ? ids : undefined,
      type: ids.length ? "ALL" : filters.type,
      search: ids.length ? "" : filters.search,
      proxied: ids.length ? "all" : filters.proxied,
      conditions: conditions.conditions.map(serializeFilterCondition),
      match: conditions.match,
    })
      .then(() =>
        notify(ids.length ? `已导出 ${ids.length} 条选中记录` : "已导出当前筛选范围"),
      )
      .catch((error) => notify("导出失败：" + messageOf(error)));
  }

  const runningJobs = jobs.filter(
    (job) => job.status === "running" || job.status === "pending",
  ).length;
  const zoneStatus = zones.find((item) => item.name === zone)?.status;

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
      } ${drawerOpen ? "drawer-open" : ""} ${
        selected.size > 0 ? "has-bulk" : ""
      }`}
    >
      <AppChrome
        theme={theme}
        setTheme={setTheme}
        navOpen={navOpen}
        setNavOpen={setNavOpen}
        drawerOpen={drawerOpen}
        setDrawerOpen={setDrawerOpen}
        sidebarPinned={sidebarPinned}
        setSidebarPinned={setSidebarPinned}
        canChangePassword={canChangePassword}
        setPasswordOpen={setPasswordOpen}
        runningJobs={runningJobs}
        metaQuery={metaQuery}
        openTasks={openTasks}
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
          setDrawerOpen(false);
          navigate("/zones");
        }}
        inspectorTab={inspectorTab}
        workspaceActive={workspaceActive}
        recordTotal={recordPage.total}
      />

      <main className="main" id="main" tabIndex={-1}>
        <AppRoutes
          account={account}
          zone={zone}
          zoneStatus={zoneStatus}
          accounts={accounts}
          runtime={runtime}
          recordPage={recordPage}
          recordsMode={recordsMode}
          workspaceActive={workspaceActive}
          bootstrapQuery={bootstrapQuery}
          serverRecordsQuery={serverRecordsQuery}
          zonesQuery={zonesQuery}
          bootstrapPage={bootstrapPage}
          recordsError={recordsError}
          filters={filters}
          selectedIds={selectedIds}
          selectedRecords={selectedRecords}
          selectedJob={selectedJob}
          jobs={jobs}
          jobsQuery={jobsQuery}
          jobsError={jobsError}
          inspectorTab={inspectorTab}
          attachments={attachments}
          metaQuery={metaQuery}
          drawerOpen={drawerOpen}
          setSelectedJobId={setSelectedJobId}
          setInspectorTab={setInspectorTab}
          setDrawerOpen={setDrawerOpen}
          setAttachments={setAttachments}
          setRuntime={setRuntime}
          openDrawer={openDrawer}
          closeDrawer={closeDrawer}
          toggleRecord={toggleRecord}
          toggleAll={toggleAll}
          clearSelection={clearSelection}
          updateFilters={updateFilters}
          handleRefresh={handleRefresh}
          openAddZones={openAddZones}
          openScope={openScope}
          openJob={openJob}
          notify={notify}
          handlePreview={handlePreview}
          handleExecutePreview={handleExecutePreview}
          handleRerun={handleRerun}
          handleCancel={handleCancel}
          handleDownload={handleDownload}
          handleBulkProxy={handleBulkProxy}
          handleBulkDelete={handleBulkDelete}
          handleBulkContent={handleBulkContent}
          handleSaveRecord={handleSaveRecord}
          handleCreateRecord={handleCreateRecord}
          handleExportRecords={handleExportRecords}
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
    </div>
  );
}
