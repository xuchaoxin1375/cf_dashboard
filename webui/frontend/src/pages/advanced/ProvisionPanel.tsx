import { Wand2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { Account, RuntimeSettings } from "../../types";
import { useEmailRoutingAddresses, useExecuteJob, useJob, useSubmitJob } from "../../api/hooks";
import EmailRoutingNotes from "../../components/EmailRoutingNotes";
import { errorText, linesOf } from "./helpers";

export default function ProvisionPanel({
  accounts,
  defaultAccount,
  defaultZone,
  runtime,
  onOpenJob,
  onNotify,
}: {
  accounts: Account[];
  defaultAccount: string;
  defaultZone: string;
  runtime: RuntimeSettings;
  onOpenJob: (jobId: string) => void;
  onNotify: (message: string) => void;
}) {
  const [account, setAccount] = useState(defaultAccount);
  const [domainsText, setDomainsText] = useState(defaultZone);
  const [serverIp, setServerIp] = useState("");
  const [forwardEmail, setForwardEmail] = useState("");
  const [sslMode, setSslMode] = useState("");
  const [createZone, setCreateZone] = useState(false);
  const [steps, setSteps] = useState({
    dns: true,
    activation: true,
    email: true,
    ssl: true,
    security: true,
    optimize: true,
  });
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const submit = useSubmitJob();
  const execute = useExecuteJob();
  const jobQuery = useJob(jobId);
  const job = jobQuery.data ?? null;
  const addressesQuery = useEmailRoutingAddresses(account);
  const verifiedAddresses = useMemo(
    () => (addressesQuery.data?.items ?? []).filter((item) => item.verified),
    [addressesQuery.data],
  );
  const forwardTarget = useMemo(() => {
    const wanted = forwardEmail.trim().toLowerCase();
    if (!wanted) return null;
    return (
      verifiedAddresses.find((item) => item.email.toLowerCase() === wanted) ??
      null
    );
  }, [verifiedAddresses, forwardEmail]);
  const emailStepBlocked = Boolean(
    steps.email &&
      (addressesQuery.isLoading ||
        addressesQuery.isError ||
        !forwardTarget?.verified),
  );

  useEffect(() => {
    if (!account && defaultAccount) setAccount(defaultAccount);
  }, [account, defaultAccount]);

  useEffect(() => {
    setForwardEmail("");
    setJobId(null);
    setError("");
  }, [account]);

  useEffect(() => {
    if (!domainsText && defaultZone) setDomainsText(defaultZone);
  }, [domainsText, defaultZone]);

  const domains = useMemo(() => linesOf(domainsText), [domainsText]);

  async function submitPreview() {
    if (!account) {
      setError("先选择账号");
      return;
    }
    if (!domains.length) {
      setError("至少填写一个域名");
      return;
    }
    if (steps.email && !forwardTarget?.verified) {
      setError(
        addressesQuery.isLoading
          ? "正在读取目标邮箱验证状态，请稍候"
          : addressesQuery.isError
            ? "无法读取目标邮箱验证状态；请先在邮箱转发面板处理"
            : "邮箱步骤已开启，但没有已验证目标地址；请选择已验证地址或关闭邮箱步骤",
      );
      return;
    }
    setError("");
    try {
      const result = await submit.mutateAsync({
        mode: "provision",
        accounts: [account],
        domains,
        server_ip: serverIp.trim(),
        forward_email: forwardEmail.trim(),
        ssl_mode: sslMode,
        create_zone: createZone,
        do_dns: steps.dns,
        do_activation: steps.activation,
        do_email: steps.email,
        do_ssl: steps.ssl,
        do_security: steps.security,
        do_optimize: steps.optimize,
        speed: runtime.speed,
        scope: runtime.scope,
        max_retries: runtime.maxRetries,
        dry_run: true,
        label: `provision 预览 x${domains.length}域名`,
      });
      setJobId(result.job_id);
      onNotify("provision 预览已提交：" + result.job_id);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function executePreview() {
    if (!jobId) return;
    try {
      const result = await execute.mutateAsync(jobId);
      onNotify("provision 执行已提交：" + result.job_id);
      onOpenJob(result.job_id);
    } catch (err) {
      setError(errorText(err));
    }
  }

  function toggleStep(key: keyof typeof steps) {
    setSteps((current) => ({ ...current, [key]: !current[key] }));
  }

  const ready = job
    ? job.status === "done" && job.failures === 0
    : false;

  return (
    <section className="panel wide">
      <div className="panel-head">
        <Wand2 size={17} />
        <div>
          <h2>域名配置向导</h2>
          <p>DNS → 等激活 → 邮箱 → SSL → 安全 / 加速；默认先预览再执行。</p>
        </div>
      </div>
      <div className="form-grid">
        <label className="field">
          <span className="field-label">账号</span>
          <select
            value={account}
            onChange={(event) => setAccount(event.target.value)}
          >
            <option value="">选择账号</option>
            {accounts.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field-label">SSL 模式</span>
          <select
            value={sslMode}
            onChange={(event) => setSslMode(event.target.value)}
          >
            <option value="">不改 SSL</option>
            <option value="flexible">flexible</option>
            <option value="full">full</option>
            <option value="strict">strict</option>
            <option value="off">off</option>
          </select>
        </label>
      </div>
      <label className="field">
        <span className="field-label">域名（每行一个）</span>
        <textarea
          rows={3}
          value={domainsText}
          onChange={(event) => setDomainsText(event.target.value)}
          placeholder="example.com"
        />
      </label>
      <div className="form-grid">
        <label className="field">
          <span className="field-label">默认服务器 IP</span>
          <input
            value={serverIp}
            onChange={(event) => setServerIp(event.target.value)}
            placeholder="198.51.100.10"
          />
        </label>
        <label className="field">
          <span className="field-label">邮箱转发目标</span>
          <select
            value={forwardEmail}
            onChange={(event) => setForwardEmail(event.target.value)}
            disabled={!steps.email || addressesQuery.isLoading}
          >
            <option value="">不配置邮箱转发（跳过邮箱步骤）</option>
            {verifiedAddresses.map((item) => (
              <option key={item.id || item.email} value={item.email}>
                {item.email}
              </option>
            ))}
          </select>
          <span className="field-hint">
            {!steps.email
              ? "邮箱步骤已关闭，不会修改 Email Routing。"
              : addressesQuery.isLoading
                ? "正在读取账号级目标地址…"
                : addressesQuery.isError
                  ? "无法读取目标地址验证状态；请先在邮箱转发面板处理。"
                  : verifiedAddresses.length === 0
                    ? (
                        <>
                          账号内没有已验证目标地址。先到{" "}
                          <Link to="/advanced/email-routing">邮箱转发</Link>{" "}
                          添加并验证。
                        </>
                      )
                    : `只列出已验证地址；当前账号 ${verifiedAddresses.length} 个，同账号域名可复用。`}
          </span>
        </label>
      </div>
      {emailStepBlocked && !addressesQuery.isLoading && (
        <div className="inline-warning">
          <span>
            {addressesQuery.isError ? (
              "无法读取目标地址验证状态；请先在邮箱转发面板处理。"
            ) : verifiedAddresses.length === 0 ? (
              <>
                邮箱步骤已开启，但当前账号没有已验证目标地址。先到{" "}
                <Link to="/advanced/email-routing">邮箱转发</Link>{" "}
                添加并验证，或关闭邮箱步骤。
              </>
            ) : (
              <>
                邮箱步骤已开启，请选择一个已验证目标地址后再预览。
                {verifiedAddresses.length === 1 && (
                  <>
                    {" "}
                    <button
                      type="button"
                      className="link-button"
                      onClick={() =>
                        setForwardEmail(verifiedAddresses[0].email)
                      }
                    >
                      使用 {verifiedAddresses[0].email}
                    </button>
                  </>
                )}
              </>
            )}
          </span>
        </div>
      )}
      <EmailRoutingNotes />
      <div className="step-toggle-row">
        {(
          [
            ["dns", "DNS"],
            ["activation", "等激活"],
            ["email", "邮箱"],
            ["ssl", "SSL"],
            ["security", "安全"],
            ["optimize", "加速"],
          ] as const
        ).map(([key, label]) => (
          <label className="checkbox-line" key={key}>
            <input
              type="checkbox"
              checked={steps[key]}
              onChange={() => toggleStep(key)}
            />
            {label}
          </label>
        ))}
        <label className="checkbox-line">
          <input
            type="checkbox"
            checked={createZone}
            onChange={(event) => setCreateZone(event.target.checked)}
          />
          不存在时创建 zone
        </label>
      </div>
      {error && <div className="error-inline">{error}</div>}
      <div className="button-row">
        <button
          className="button primary"
          onClick={() => void submitPreview()}
          disabled={submit.isPending || emailStepBlocked}
          title={
            emailStepBlocked ? "邮箱步骤缺少已验证目标地址" : undefined
          }
        >
          {submit.isPending ? "提交中…" : "预览配置"}
        </button>
        {jobId && (
          <button className="button ghost" onClick={() => onOpenJob(jobId)}>
            在任务中查看
          </button>
        )}
        {ready && (
          <button
            className="button"
            onClick={() => void executePreview()}
            disabled={execute.isPending || emailStepBlocked}
            title={
              emailStepBlocked ? "邮箱步骤缺少已验证目标地址" : undefined
            }
          >
            {execute.isPending ? "提交中…" : "执行此预览"}
          </button>
        )}
      </div>
      {job && (
        <div className="job-inline">
          <span className={`status-pill ${job.status}`}>{job.status}</span>
          <span>
            预览 {job.id} · 账号 {job.accounts} · 域名 {job.zones} · 结果 {job.records} ·
            失败 {job.failures}
          </span>
        </div>
      )}
    </section>
  );
}
