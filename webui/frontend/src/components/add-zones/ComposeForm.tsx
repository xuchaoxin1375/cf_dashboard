import { AlertTriangle, Gauge, Globe2, Loader2 } from "lucide-react";
import type { ChangeEvent, FormEvent, RefObject } from "react";
import type { Account } from "../../types";
import type { ZoneBatchParamText } from "../../shared/zoneBatch";
import { MAX_DOMAINS, PRESET_LABELS } from "./helpers";

type Props = {
  accounts: Account[];
  targetAccount: string;
  onTargetAccountChange: (value: string) => void;
  composeBusy: boolean;
  fileRef: RefObject<HTMLInputElement | null>;
  onChooseFile: (event: ChangeEvent<HTMLInputElement>) => void;
  domainsText: string;
  onDomainsTextChange: (value: string) => void;
  parsed: string[];
  uniqueDomains: string[];
  tooMany: boolean;
  preset: string;
  presetOptions: string[];
  onApplyPreset: (name: string) => void;
  paramsText: ZoneBatchParamText;
  onChangeParam: (key: keyof ZoneBatchParamText, value: string) => void;
  skipExisting: boolean;
  onSkipExistingChange: (value: boolean) => void;
  expired: boolean;
  error: string;
  onCloseIfIdle: () => void;
  modalBusy: boolean;
  canSubmit: boolean;
  onSubmit: (event: FormEvent) => void;
};

export default function ComposeForm({
  accounts,
  targetAccount,
  onTargetAccountChange,
  composeBusy,
  fileRef,
  onChooseFile,
  domainsText,
  onDomainsTextChange,
  parsed,
  uniqueDomains,
  tooMany,
  preset,
  presetOptions,
  onApplyPreset,
  paramsText,
  onChangeParam,
  skipExisting,
  onSkipExistingChange,
  expired,
  error,
  onCloseIfIdle,
  modalBusy,
  canSubmit,
  onSubmit,
}: Props) {
  return (
  <form className="modal-form" onSubmit={onSubmit} noValidate>
    <div className="modal-body">
      {expired && (
        <div className="inline-warning" role="status">
          <AlertTriangle size={14} aria-hidden="true" />
          <span>
            上次批量建域任务已失效（WebUI 服务可能已重启）。请重新填写并提交。
          </span>
        </div>
      )}

      <div className="form-grid">
        <label className="field">
          <span className="field-label">目标账号</span>
          <select
            value={targetAccount}
            onChange={(event) => onTargetAccountChange(event.target.value)}
            disabled={composeBusy}
            aria-label="目标账号"
          >
            <option value="">选择账号</option>
            {accounts.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
          <span className="field-hint">
            域名会创建在这个 Cloudflare 账号下。
          </span>
        </label>
        <label className="field">
          <span className="field-label">从文件导入（可选）</span>
          <input
            ref={fileRef}
            type="file"
            accept=".txt,.csv,.conf"
            onChange={(event) => void onChooseFile(event)}
            disabled={composeBusy}
            aria-label="导入域名文件"
          />
          <span className="field-hint">
            每行第一列是域名；支持 txt / csv / conf，最大 512KB。
          </span>
        </label>
      </div>

      <label className="field">
        <span className="field-label">域名（每行一个）</span>
        <textarea
          rows={6}
          value={domainsText}
          onChange={(event) => onDomainsTextChange(event.target.value)}
          placeholder={"example.com\nexample.net"}
          disabled={composeBusy}
          data-dialog-initial
          aria-describedby="add-zones-hint"
          spellCheck={false}
          autoComplete="off"
        />
        <span className="field-hint" id="add-zones-hint">
          可直接粘贴 URL，自动取根域名并去掉 www.；单次最多{" "}
          {MAX_DOMAINS} 个。
        </span>
      </label>

      <div className="zone-add-count">
        <span>
          已识别 <strong>{parsed.length}</strong> 个，去重后{" "}
          <strong>{uniqueDomains.length}</strong> 个
        </span>
        {tooMany && (
          <span className="zone-add-over">
            超过 {MAX_DOMAINS} 个，请分批提交
          </span>
        )}
      </div>

      <fieldset className="zone-params-fieldset">
        <legend>
          <Gauge size={14} aria-hidden="true" /> 执行参数
        </legend>
        <div className="zone-params-grid">
          <label className="field">
            <span className="field-label">档位</span>
            <select
              value={preset}
              onChange={(event) => onApplyPreset(event.target.value)}
              disabled={composeBusy}
              aria-label="参数档位"
            >
              {presetOptions.map((name) => (
                <option key={name} value={name}>
                  {PRESET_LABELS[name]
                    ? `${PRESET_LABELS[name]}（${name}）`
                    : name}
                </option>
              ))}
              {preset === "custom" && (
                <option value="custom">自定义</option>
              )}
            </select>
          </label>
          <label className="field">
            <span className="field-label">并发数</span>
            <input
              type="number"
              min={1}
              max={20}
              step={1}
              inputMode="numeric"
              value={paramsText.workers}
              onChange={(event) =>
                onChangeParam("workers", event.target.value)
              }
              disabled={composeBusy}
            />
          </label>
          <label className="field">
            <span className="field-label">请求间隔（秒）</span>
            <input
              type="number"
              min={0}
              max={60}
              step={0.1}
              inputMode="decimal"
              value={paramsText.interval}
              onChange={(event) =>
                onChangeParam("interval", event.target.value)
              }
              disabled={composeBusy}
            />
          </label>
          <label className="field">
            <span className="field-label">最大重试</span>
            <input
              type="number"
              min={0}
              max={10}
              step={1}
              inputMode="numeric"
              value={paramsText.maxRetries}
              onChange={(event) =>
                onChangeParam("maxRetries", event.target.value)
              }
              disabled={composeBusy}
            />
          </label>
        </div>
        <p className="form-hint">
          并发越高、间隔越短越容易触发 Cloudflare
          限流；遇到 429 会按 Retry-After 或指数退避自动重试。默认保守档位：2
          并发、0.5 秒间隔、5 次重试。执行中仍可随时取消。
        </p>
      </fieldset>

      <label className="checkbox-line">
        <input
          type="checkbox"
          checked={skipExisting}
          onChange={(event) => onSkipExistingChange(event.target.checked)}
          disabled={composeBusy}
        />
        已存在的域名跳过，不记为失败
      </label>

      <div className="inline-warning">
        <AlertTriangle size={14} aria-hidden="true" />
        <span>
          只检查目标账号。若域名已在其他 Cloudflare
          账号，创建会失败；域名成功后仍需到注册商修改 NS，zone 才会从
          pending 变为 active。后台创建期间可查看实时进度并随时取消。
        </span>
      </div>

      {error && (
        <div className="error-inline" role="alert">
          {error}
        </div>
      )}
    </div>
    <footer className="modal-actions">
      <button
        type="button"
        className="button ghost"
        onClick={onCloseIfIdle}
        disabled={modalBusy}
      >
        取消
      </button>
      <button
        type="submit"
        className="button primary"
        disabled={!canSubmit}
        aria-busy={composeBusy || undefined}
      >
        {composeBusy ? (
          <>
            <Loader2 size={15} className="spin" aria-hidden="true" />{" "}
            正在提交…
          </>
        ) : (
          <>
            <Globe2 size={15} aria-hidden="true" />{" "}
            {uniqueDomains.length
              ? `开始创建 ${uniqueDomains.length} 个域名`
              : "开始创建"}
          </>
        )}
      </button>
    </footer>
  </form>
  );
}
