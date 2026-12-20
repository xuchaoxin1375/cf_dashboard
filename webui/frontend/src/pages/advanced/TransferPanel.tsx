import { Download, FileJson } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import type { ApiImportItem, RuntimeSettings } from "../../types";
import {
  downloadJobExport,
  downloadRecordsJson,
  downloadZoneCsv,
  useImportRecords,
  useJob,
  useJobExports,
  useMeta,
  useSubmitJob,
} from "../../api/hooks";
import { errorText } from "./helpers";

export default function TransferPanel({
  account,
  zone,
  runtime,
  onOpenJob,
  onNotify,
}: {
  account: string;
  zone: string;
  runtime: RuntimeSettings;
  onOpenJob: (jobId: string) => void;
  onNotify: (message: string) => void;
}) {
  const meta = useMeta();
  const importRecords = useImportRecords();
  const submit = useSubmitJob();
  const fileRef = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<ApiImportItem[] | null>(null);
  const [fileName, setFileName] = useState("");
  const [prechecked, setPrechecked] = useState(false);
  const [importResult, setImportResult] = useState("");
  const [error, setError] = useState("");
  const [exportDir, setExportDir] = useState("");
  const [exportFormat, setExportFormat] = useState("json");
  const [exportJobId, setExportJobId] = useState<string | null>(null);
  const exportJobQuery = useJob(exportJobId);
  const exportJob = exportJobQuery.data ?? null;
  const exportsQuery = useJobExports(
    exportJobId,
    Boolean(
      exportJob &&
        ["done", "failed", "cancelled"].includes(exportJob.status),
    ),
  );

  useEffect(() => {
    if (!exportDir && meta.data?.dirs.export_dir) {
      setExportDir(meta.data.dirs.export_dir);
    }
  }, [exportDir, meta.data?.dirs.export_dir]);

  useEffect(() => {
    setItems(null);
    setPrechecked(false);
    setImportResult("");
    setFileName("");
    setError("");
    if (fileRef.current) fileRef.current.value = "";
  }, [account, zone]);

  const scopeReady = Boolean(account && zone);

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setPrechecked(false);
    setImportResult("");
    setError("");
    if (file.size > 1024 * 1024) {
      setError("JSON 文件超过 1MB 上限");
      return;
    }
    try {
      const parsed = JSON.parse(await file.text()) as unknown;
      if (!Array.isArray(parsed)) {
        setError("文件顶层须为数组");
        return;
      }
      if (parsed.length > 200) {
        setError("单次导入至多 200 条");
        return;
      }
      const records = parsed.map((raw) => {
        const item = raw as Record<string, unknown>;
        return {
          name: String(item.name ?? ""),
          type: String(item.type ?? "A"),
          content: String(item.content ?? ""),
          proxied: Boolean(item.proxied),
          ttl: Number(item.ttl ?? 1) || 1,
          comment: String(item.comment ?? ""),
          priority:
            item.priority === undefined || item.priority === null
              ? null
              : Number(item.priority),
        } satisfies ApiImportItem;
      });
      setItems(records);
      setFileName(file.name);
    } catch (err) {
      setError("JSON 解析失败：" + errorText(err));
      setItems(null);
    }
  }

  async function precheck() {
    if (!items || !scopeReady) return;
    setError("");
    try {
      const result = await importRecords.mutateAsync({
        account,
        zone,
        records: items,
        dry_run: true,
      });
      setPrechecked(true);
      onNotify(`预检通过：${result.checked ?? items.length} 条可写`);
    } catch (err) {
      setPrechecked(false);
      setError(errorText(err));
    }
  }

  async function runImport() {
    if (!items || !prechecked || !scopeReady) return;
    setError("");
    try {
      const result = await importRecords.mutateAsync({
        account,
        zone,
        records: items,
        dry_run: false,
      });
      setImportResult(
        `导入完成：新增 ${result.added ?? 0}，更新 ${result.updated ?? 0}，未变 ${result.unchanged ?? 0}，失败 ${result.failed?.length ?? 0}`,
      );
      setItems(null);
      setPrechecked(false);
      if (fileRef.current) fileRef.current.value = "";
      onNotify("记录导入完成");
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function runExportJob() {
    if (!scopeReady) return;
    setError("");
    try {
      const result = await submit.mutateAsync({
        mode: "export",
        accounts: [account],
        domains: [zone],
        export_dir: exportDir || meta.data?.dirs.export_dir || "",
        export_fmt: exportFormat,
        speed: runtime.speed,
        scope: runtime.scope,
        max_retries: runtime.maxRetries,
        dry_run: false,
        label: `导出 ${zone}`,
      });
      setExportJobId(result.job_id);
      onNotify("导出任务已提交：" + result.job_id);
    } catch (err) {
      setError(errorText(err));
    }
  }

  function downloadRecords() {
    if (!scopeReady) return;
    downloadRecordsJson({ account, zone })
      .then(() => onNotify("已导出当前域名记录 JSON"))
      .catch((err) => setError(errorText(err)));
  }

  function downloadZones() {
    if (!account) return;
    downloadZoneCsv(account)
      .then(() => onNotify("已导出 zone CSV"))
      .catch((err) => setError(errorText(err)));
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <FileJson size={17} />
        <div>
          <h2>导入 / 导出</h2>
          <p>导入先预检后写入；导出支持当前域名 JSON、zone CSV 与服务器目录任务。</p>
        </div>
      </div>
      {!scopeReady && (
        <div className="form-hint">
          先在左侧选择账号与域名，导入导出会使用当前范围。
        </div>
      )}
      <div className="subsection">
        <h3>导入记录 JSON</h3>
        <input
          ref={fileRef}
          type="file"
          accept=".json,application/json"
          aria-label="导入记录 JSON 文件"
          onChange={(event) => void chooseFile(event)}
          disabled={!scopeReady}
        />
        <p className="form-hint">
          数组，每项含 name/type/content，可含 ttl/proxied/comment/priority；上限 200 条、1MB。
        </p>
        {fileName && (
          <p className="form-hint">
            {fileName} · {items?.length ?? 0} 条
          </p>
        )}
        <div className="button-row">
          <button
            className="button ghost"
            onClick={() => void precheck()}
            disabled={!items || !scopeReady || importRecords.isPending}
          >
            {importRecords.isPending && !prechecked ? "预检中…" : "预检记录"}
          </button>
          <button
            className="button primary"
            onClick={() => void runImport()}
            disabled={!prechecked || importRecords.isPending}
          >
            确认导入
          </button>
        </div>
        {importResult && <p className="success-inline">{importResult}</p>}
      </div>
      <div className="subsection">
        <h3>导出</h3>
        <div className="button-row">
          <button className="button ghost" onClick={downloadRecords} disabled={!scopeReady}>
            <Download size={15} /> 当前域名 JSON
          </button>
          <button className="button ghost" onClick={downloadZones} disabled={!account}>
            <Download size={15} /> zone CSV
          </button>
        </div>
        <div className="form-grid">
          <label className="field">
            <span className="field-label">服务器导出目录</span>
            <input
              value={exportDir}
              onChange={(event) => setExportDir(event.target.value)}
              placeholder={meta.data?.dirs.export_dir || "./cf_export"}
            />
          </label>
          <label className="field">
            <span className="field-label">格式</span>
            <select
              value={exportFormat}
              onChange={(event) => setExportFormat(event.target.value)}
            >
              <option value="json">json</option>
              <option value="bind">bind</option>
            </select>
          </label>
        </div>
        <button
          className="button"
          onClick={() => void runExportJob()}
          disabled={!scopeReady || submit.isPending}
        >
          {submit.isPending ? "提交中…" : "生成导出任务"}
        </button>
        {exportJob && (
          <div className="job-inline">
            <span className={`status-pill ${exportJob.status}`}>{exportJob.status}</span>
            <span>
              导出 {exportJob.id} · 失败 {exportJob.failures} · 文件{" "}
              {exportsQuery.data?.total ?? 0}
            </span>
            <button className="link-button" onClick={() => onOpenJob(exportJob.id)}>
              查看任务
            </button>
          </div>
        )}
        {exportsQuery.data?.items.map((item) => (
          <button
            key={item.index}
            className="export-row"
            onClick={() => void downloadJobExport(exportJobId!, item.index, item.zone)}
          >
            <span>{item.zone || `导出 ${item.index + 1}`}</span>
            <small title={item.path}>{item.path}</small>
            <Download size={14} />
          </button>
        ))}
      </div>
      {error && <div className="error-inline">{error}</div>}
    </section>
  );
}
