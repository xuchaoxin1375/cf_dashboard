import { Pencil, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type RefObject } from "react";
import {
  useCreateEmailRoutingRule,
  useDeleteEmailRoutingRule,
  useUpdateEmailRoutingRule,
} from "../../api/hooks";
import type {
  ApiEmailRoutingAddress,
  ApiEmailRoutingRule,
  ApiEmailRoutingStatus,
} from "../../types";
import { errorText, sameEmail } from "./helpers";
import type { TargetEnsureResult } from "./types";

type Props = {
  account: string;
  activeZone: string;
  status: ApiEmailRoutingStatus | undefined;
  statusLoading: boolean;
  statusError: unknown;
  statusFetching: boolean;
  refreshStatus: () => Promise<void>;
  addresses: ApiEmailRoutingAddress[];
  accountEmail: string;
  selectedEmail: string;
  ensureTargetVerified: (email: string) => Promise<TargetEnsureResult>;
  onMessage: (message: string) => void;
  onNotify?: (message: string) => void;
};

type RuleFormState =
  | {
      mode: "create";
      address: string;
      forwardTo: string;
      enabled: boolean;
    }
  | {
      mode: "edit";
      ruleId: string;
      currentRule: ApiEmailRoutingRule;
      address: string;
      forwardTo: string;
      enabled: boolean;
    };

export default function RulesSection({
  account,
  activeZone,
  status,
  statusLoading,
  statusError,
  statusFetching,
  refreshStatus,
  addresses,
  accountEmail,
  selectedEmail,
  ensureTargetVerified,
  onMessage,
  onNotify,
}: Props) {
  const createRule = useCreateEmailRoutingRule();
  const updateRule = useUpdateEmailRoutingRule();
  const deleteRule = useDeleteEmailRoutingRule();
  const [form, setForm] = useState<RuleFormState | null>(null);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [togglingId, setTogglingId] = useState("");
  const [deleteConfirmId, setDeleteConfirmId] = useState("");
  const [deletingId, setDeletingId] = useState("");
  const [actionError, setActionError] = useState("");
  const addButtonRef = useRef<HTMLButtonElement>(null);
  const addressInputRef = useRef<HTMLInputElement>(null);
  const cancelDeleteRef = useRef<HTMLButtonElement>(null);
  const deleteButtonRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const rules = status?.rules ?? [];
  const rulesError = status?.rules_error ?? "";

  useEffect(() => {
    setForm(null);
    setFormError("");
    setDeleteConfirmId("");
    setActionError("");
    setTogglingId("");
  }, [account, activeZone]);

  useEffect(() => {
    if (form) addressInputRef.current?.focus();
  }, [form?.mode]);

  useEffect(() => {
    if (deleteConfirmId) cancelDeleteRef.current?.focus();
  }, [deleteConfirmId]);

  function forwardOptions(currentTarget?: string) {
    const options: { value: string; label: string }[] = [];
    const seen = new Set<string>();
    for (const item of addresses) {
      if (!item.verified) continue;
      const key = item.email.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      options.push({ value: item.email, label: item.email });
    }
    if (accountEmail && !seen.has(accountEmail.toLowerCase())) {
      const existing = addresses.find((item) =>
        sameEmail(item.email, accountEmail),
      );
      options.push({
        value: accountEmail,
        label: `${accountEmail}（账号注册邮箱，${
          existing ? "待验证" : "未添加"
        }）`,
      });
      seen.add(accountEmail.toLowerCase());
    }
    if (
      currentTarget &&
      currentTarget.trim() &&
      !seen.has(currentTarget.trim().toLowerCase())
    ) {
      options.push({
        value: currentTarget.trim(),
        label: `${currentTarget.trim()}（当前目标）`,
      });
    }
    return options;
  }

  function defaultForwardTarget() {
    const options = forwardOptions();
    if (
      selectedEmail &&
      options.some((item) => sameEmail(item.value, selectedEmail))
    ) {
      return selectedEmail;
    }
    const verified = addresses.find((item) => item.verified);
    if (verified) return verified.email;
    if (accountEmail) return accountEmail;
    return options[0]?.value ?? "";
  }

  function openCreateForm() {
    if (form?.mode === "create") {
      setForm(null);
      setFormError("");
      return;
    }
    setDeleteConfirmId("");
    setActionError("");
    setFormError("");
    setForm({
      mode: "create",
      address: "",
      forwardTo: defaultForwardTarget(),
      enabled: true,
    });
  }

  function openEditForm(rule: ApiEmailRoutingRule) {
    setDeleteConfirmId("");
    setActionError("");
    setFormError("");
    setForm({
      mode: "edit",
      ruleId: rule.id,
      currentRule: rule,
      address: rule.address,
      forwardTo: rule.forward_to[0] ?? "",
      enabled: rule.enabled,
    });
  }

  function cancelForm() {
    setForm(null);
    setFormError("");
    window.requestAnimationFrame(() => addButtonRef.current?.focus());
  }

  async function saveForm() {
    if (!form || saving || !account || !activeZone) return;
    const address = form.address.trim();
    const forwardTo = form.forwardTo.trim();
    if (!address) {
      setFormError("请输入收件地址");
      addressInputRef.current?.focus();
      return;
    }
    if (!forwardTo) {
      setFormError("请选择转发目标邮箱");
      return;
    }
    setFormError("");
    setActionError("");
    setSaving(true);
    let addedAccountEmail = false;
    try {
      if (form.mode === "create") {
        let effectiveTarget = forwardTo;
        const existing = addresses.find((item) =>
          sameEmail(item.email, forwardTo),
        );
        if (!existing?.verified) {
          const ensured = await ensureTargetVerified(forwardTo);
          if (!ensured.verified) {
            setFormError(
              ensured.message || "转发目标邮箱尚未验证；未保存规则。",
            );
            return;
          }
          effectiveTarget = ensured.email;
          addedAccountEmail = ensured.created;
        }
        const result = await createRule.mutateAsync({
          account,
          zone: activeZone,
          address,
          forward_to: effectiveTarget,
          enabled: form.enabled,
        });
        const text =
          result.message || `已创建转发规则 ${result.rule.address}`;
        onMessage(text);
        onNotify?.(text);
        setForm(null);
        setFormError("");
      } else {
        const current = form.currentRule;
        const patch: {
          address?: string;
          forward_to?: string;
          enabled?: boolean;
        } = {};
        const predicted = address.includes("@")
          ? address.toLowerCase()
          : `${address.toLowerCase()}@${activeZone.toLowerCase()}`;
        if (predicted !== current.address.toLowerCase()) {
          patch.address = address;
        }
        const currentTarget = current.forward_to[0] ?? "";
        if (forwardTo.toLowerCase() !== currentTarget.toLowerCase()) {
          const existing = addresses.find((item) =>
            sameEmail(item.email, forwardTo),
          );
          if (!existing?.verified) {
            const ensured = await ensureTargetVerified(forwardTo);
            if (!ensured.verified) {
              setFormError(
                ensured.message || "转发目标邮箱尚未验证；未保存规则。",
              );
              return;
            }
            addedAccountEmail = ensured.created;
          }
          patch.forward_to = forwardTo;
        }
        if (form.enabled !== current.enabled) {
          patch.enabled = form.enabled;
        }
        if (Object.keys(patch).length === 0) {
          setFormError("没有需要保存的变更");
          return;
        }
        const result = await updateRule.mutateAsync({
          account,
          zone: activeZone,
          ruleId: form.ruleId,
          ...patch,
        });
        const text =
          result.message || `已保存转发规则 ${result.rule.address}`;
        onMessage(text);
        onNotify?.(text);
        setForm(null);
        setFormError("");
      }
    } catch (err) {
      const detail = errorText(err);
      setFormError(
        addedAccountEmail
          ? `账号注册邮箱已添加，但保存规则失败：${detail}`
          : detail,
      );
    } finally {
      setSaving(false);
    }
  }

  async function toggleRule(rule: ApiEmailRoutingRule) {
    if (!account || !activeZone || togglingId || saving) return;
    setActionError("");
    setTogglingId(rule.id);
    try {
      const result = await updateRule.mutateAsync({
        account,
        zone: activeZone,
        ruleId: rule.id,
        enabled: !rule.enabled,
      });
      const text = result.message || `已保存转发规则 ${result.rule.address}`;
      onMessage(text);
      onNotify?.(text);
    } catch (err) {
      setActionError(`切换规则状态失败：${errorText(err)}`);
    } finally {
      setTogglingId("");
    }
  }

  async function confirmDelete(rule: ApiEmailRoutingRule) {
    if (!account || !activeZone || deletingId) return;
    setActionError("");
    setDeletingId(rule.id);
    try {
      const result = await deleteRule.mutateAsync({
        account,
        zone: activeZone,
        ruleId: rule.id,
      });
      const text = result.message || `已删除转发规则 ${rule.address}`;
      onMessage(text);
      onNotify?.(text);
      setDeleteConfirmId("");
    } catch (err) {
      setActionError(`删除规则失败：${errorText(err)}`);
    } finally {
      setDeletingId("");
    }
  }

  function cancelDelete(ruleId: string) {
    setDeleteConfirmId("");
    window.requestAnimationFrame(() =>
      deleteButtonRefs.current[ruleId]?.focus(),
    );
  }

  function deleteImpact(rule: ApiEmailRoutingRule): string {
    const catchAll = status?.catch_all;
    const address = rule.address || rule.name || "该规则";
    if (!catchAll?.enabled) {
      return `删除后 ${address} 的邮件将被拒绝（catch-all 当前未启用）。`;
    }
    if ((catchAll.action_type || "forward") === "forward") {
      const targets = catchAll.forward_to.length
        ? `转发到 ${catchAll.forward_to.join(", ")}`
        : "转发（无目标）";
      return `删除后 ${address} 的邮件将落入已启用的 catch-all（${targets}）。`;
    }
    return `删除后 ${address} 的邮件将落入已启用的 catch-all（动作：${catchAll.action_type}）。`;
  }

  const head = (
    <div className="email-routing-subhead">
      <div className="email-routing-subhead-title">
        <h4 id="email-routing-rules-title">按前缀转发规则</h4>
        <span className="email-routing-scope-note">共 {rules.length} 条</span>
      </div>
      <button
        ref={addButtonRef}
        className="button ghost"
        type="button"
        onClick={openCreateForm}
        aria-expanded={form?.mode === "create"}
        disabled={saving || !account || !activeZone || Boolean(rulesError)}
        data-rule-add
      >
        <Plus size={13} aria-hidden="true" />
        {form?.mode === "create" ? "收起新增表单" : "新增转发规则"}
      </button>
    </div>
  );

  if (!account || !activeZone) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-rules-title"
        data-email-rules
      >
        {head}
        <p className="field-hint">选择账号与域名后管理按前缀转发规则。</p>
      </section>
    );
  }

  if (statusLoading) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-rules-title"
        data-email-rules
      >
        {head}
        <p className="field-hint">正在读取转发规则…</p>
      </section>
    );
  }

  if (statusError) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-rules-title"
        data-email-rules
      >
        {head}
        <div className="error-inline email-routing-notice" role="alert">
          <span>读取转发规则失败：{errorText(statusError)}</span>
          <button
            className="link-button"
            type="button"
            onClick={() => void refreshStatus()}
            disabled={statusFetching}
          >
            重试
          </button>
        </div>
      </section>
    );
  }

  if (rulesError) {
    return (
      <section
        className="email-routing-forward-block"
        aria-labelledby="email-routing-rules-title"
        data-email-rules
      >
        {head}
        <div className="error-inline email-routing-notice" role="alert">
          <span>读取转发规则失败：{rulesError}</span>
          <button
            className="button ghost"
            type="button"
            onClick={() => void refreshStatus()}
            disabled={statusFetching}
          >
            <RefreshCw size={13} aria-hidden="true" />
            {statusFetching ? "刷新中…" : "刷新状态"}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section
      className="email-routing-forward-block"
      aria-labelledby="email-routing-rules-title"
      data-email-rules
    >
      {head}
      {actionError && (
        <div className="error-inline email-routing-notice" role="alert">
          {actionError}
        </div>
      )}

      {form?.mode === "create" && (
        <form
          className="email-routing-rule-form"
          onSubmit={(event) => {
            event.preventDefault();
            void saveForm();
          }}
          data-rule-form="create"
        >
          <div className="email-routing-subhead">
            <h5>新增转发规则</h5>
          </div>
          <RuleFormFields
            form={form}
            setForm={setForm}
            activeZone={activeZone}
            options={forwardOptions()}
            saving={saving}
            formError={formError}
            addressInputRef={addressInputRef}
            onCancel={cancelForm}
            submitLabel="保存规则"
          />
        </form>
      )}

      {rules.length === 0 ? (
        <div className="email-routing-empty email-routing-rules-empty">
          <p className="field-hint">
            当前域名还没有按前缀转发规则。新增规则后可把指定收件地址转发到已验证目标邮箱。
          </p>
        </div>
      ) : (
        <ul className="email-routing-rule-list">
          {rules.map((rule) => {
            const editable = rule.editable;
            const forwardLabel = rule.forward_to.length
              ? `forward → ${rule.forward_to.join(", ")}`
              : rule.action_type === "forward"
                ? "forward → （无目标）"
                : rule.action_type || "未知动作";
            return (
              <li
                key={rule.id || `${rule.address}:${rule.name}`}
                className={`email-routing-rule ${
                  rule.enabled ? "" : "is-disabled"
                }`}
                data-rule-id={rule.id}
              >
                <div className="email-routing-rule-main">
                  <div className="email-routing-rule-copy">
                    <strong>
                      {rule.address || rule.name || "（非 literal 规则）"}
                    </strong>
                    <small>{forwardLabel}</small>
                    <span className="email-routing-rule-source">
                      来源：{rule.source || "api"}
                      {rule.name && rule.address ? ` · ${rule.name}` : ""}
                    </span>
                  </div>
                  <span
                    className={`email-routing-badge ${
                      rule.enabled ? "is-success" : "is-warning"
                    }`}
                  >
                    {rule.enabled ? "已启用" : "已停用"}
                  </span>
                </div>

                {!editable && (
                  <p className="email-routing-rule-readonly">
                    <span className="email-routing-badge is-muted">只读</span>
                    {rule.read_only_reason ||
                      "该规则只读，请在 Cloudflare 控制台维护"}
                  </p>
                )}

                {editable && (
                  <div className="email-routing-rule-actions">
                    <button
                      className="button ghost"
                      type="button"
                      onClick={() => void toggleRule(rule)}
                      disabled={
                        togglingId === rule.id ||
                        saving ||
                        deleteRule.isPending
                      }
                      data-rule-toggle
                    >
                      {togglingId === rule.id
                        ? "保存中…"
                        : rule.enabled
                          ? "停用"
                          : "启用"}
                    </button>
                    <button
                      className="button ghost"
                      type="button"
                      onClick={() => openEditForm(rule)}
                      disabled={saving || togglingId === rule.id}
                      data-rule-edit
                    >
                      <Pencil size={13} aria-hidden="true" />
                      编辑
                    </button>
                    <button
                      ref={(node) => {
                        deleteButtonRefs.current[rule.id] = node;
                      }}
                      className="button ghost"
                      type="button"
                      onClick={() => {
                        setActionError("");
                        setDeleteConfirmId(rule.id);
                      }}
                      disabled={saving || deletingId === rule.id}
                      data-rule-delete
                    >
                      <Trash2 size={13} aria-hidden="true" />
                      删除
                    </button>
                  </div>
                )}

                {editable && deleteConfirmId === rule.id && (
                  <div
                    className="email-routing-confirm"
                    role="group"
                    aria-labelledby={`email-routing-rule-delete-${rule.id}`}
                  >
                    <strong id={`email-routing-rule-delete-${rule.id}`}>
                      确认删除转发规则？
                    </strong>
                    <p>{deleteImpact(rule)}</p>
                    <div className="button-row">
                      <button
                        ref={cancelDeleteRef}
                        className="button"
                        type="button"
                        onClick={() => cancelDelete(rule.id)}
                        disabled={deletingId === rule.id}
                      >
                        取消
                      </button>
                      <button
                        className="button danger-solid"
                        type="button"
                        onClick={() => void confirmDelete(rule)}
                        disabled={deletingId === rule.id}
                        data-rule-delete-confirm
                      >
                        {deletingId === rule.id ? "删除中…" : "确认删除"}
                      </button>
                    </div>
                  </div>
                )}

                {form?.mode === "edit" && form.ruleId === rule.id && (
                  <form
                    className="email-routing-rule-form email-routing-rule-form-inline"
                    onSubmit={(event) => {
                      event.preventDefault();
                      void saveForm();
                    }}
                    data-rule-form="edit"
                  >
                    <div className="email-routing-subhead">
                      <h5>编辑转发规则</h5>
                    </div>
                    <RuleFormFields
                      form={form}
                      setForm={setForm}
                      activeZone={activeZone}
                      options={forwardOptions(form.currentRule.forward_to[0])}
                      saving={saving}
                      formError={formError}
                      addressInputRef={addressInputRef}
                      onCancel={cancelForm}
                      submitLabel="保存修改"
                    />
                  </form>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function RuleFormFields({
  form,
  setForm,
  activeZone,
  options,
  saving,
  formError,
  addressInputRef,
  onCancel,
  submitLabel,
}: {
  form: RuleFormState;
  setForm: (next: RuleFormState | null) => void;
  activeZone: string;
  options: { value: string; label: string }[];
  saving: boolean;
  formError: string;
  addressInputRef: RefObject<HTMLInputElement | null>;
  onCancel: () => void;
  submitLabel: string;
}) {
  return (
    <>
      <label className="field">
        <span className="field-label">收件地址</span>
        <input
          ref={addressInputRef}
          type="text"
          value={form.address}
          onChange={(event) =>
            setForm({ ...form, address: event.target.value })
          }
          placeholder={`support 或 support@${activeZone}`}
          disabled={saving}
          data-rule-address-input
        />
        <span className="field-hint">
          只填本地部分会自动补 @{activeZone}；完整邮箱须属于当前域名或其子域名，最多
          90 个字符。
        </span>
      </label>
      <label className="field">
        <span className="field-label">转发目标</span>
        <select
          value={form.forwardTo}
          onChange={(event) =>
            setForm({ ...form, forwardTo: event.target.value })
          }
          disabled={saving || options.length === 0}
          data-rule-forward-select
        >
          {options.length === 0 && (
            <option value="">先添加已验证目标邮箱</option>
          )}
          {options.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <span className="field-hint">
          只允许已验证目标；账号注册邮箱可在保存前显式添加并回读验证状态。
        </span>
      </label>
      <label className="checkbox-line">
        <input
          type="checkbox"
          checked={form.enabled}
          onChange={(event) =>
            setForm({ ...form, enabled: event.target.checked })
          }
          disabled={saving}
          data-rule-enabled-input
        />
        启用此规则
      </label>
      {formError && (
        <div className="error-inline" role="alert">
          {formError}
        </div>
      )}
      <div className="button-row">
        <button
          className="button primary"
          type="submit"
          disabled={saving}
          data-rule-save
        >
          {saving ? "保存中…" : submitLabel}
        </button>
        <button
          className="button ghost"
          type="button"
          onClick={onCancel}
          disabled={saving}
        >
          取消
        </button>
      </div>
    </>
  );
}
