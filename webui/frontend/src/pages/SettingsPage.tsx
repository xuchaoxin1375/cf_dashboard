import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  useSaveZoneDirectorySettings,
  useZoneDirectorySettings,
} from "../api/hooks";
import { apiErrorText } from "../shared/errors";
import SettingsPanel from "../components/settings/SettingsPanel";
import type {
  SettingsCategoryModel,
  SettingsItemModel,
} from "../components/settings/types";

const DEFAULT_ENABLED = false;
const DEFAULT_INTERVAL = 60;
const INTERVAL_MIN = 5;
const INTERVAL_MAX = 1440;
const DEFAULT_WORKERS = 8;
const WORKERS_MIN = 1;
const WORKERS_MAX = 20;
const DEFAULT_REQUEST_INTERVAL = 0.5;
const REQUEST_INTERVAL_MIN = 0.1;
const REQUEST_INTERVAL_MAX = 5;

type Confirmed = {
  enabled: boolean;
  interval: number;
  workers: number;
  requestInterval: number;
};

type NumericKey = "interval" | "workers" | "request-interval";
type SettingKey = "enabled" | NumericKey;

type SaveAttempt = {
  key: SettingKey;
  next: Confirmed;
  notice: string;
};

type SaveFailure = SaveAttempt & {
  message: string;
};

function validateInterval(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "请输入自动拉取间隔（5–1440 分钟）";
  if (!/^\d+$/.test(trimmed)) {
    return "自动拉取间隔需为 5~1440 分钟的整数";
  }
  const value = Number(trimmed);
  if (value < INTERVAL_MIN || value > INTERVAL_MAX) {
    return `自动拉取间隔需为 ${INTERVAL_MIN}~${INTERVAL_MAX} 分钟`;
  }
  return "";
}

function validateWorkers(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "请输入同步账号并发（1–20）";
  if (!/^\d+$/.test(trimmed)) {
    return "同步账号并发需为 1~20 的整数";
  }
  const value = Number(trimmed);
  if (value < WORKERS_MIN || value > WORKERS_MAX) {
    return "同步账号并发需为 1~20 的整数";
  }
  return "";
}

function validateRequestInterval(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "请输入账号内请求间隔（0.1–5 秒）";
  if (!/^\d+(?:\.\d+)?$/.test(trimmed)) {
    return "账号内请求间隔需为 0.1~5 秒";
  }
  const value = Number(trimmed);
  if (
    !Number.isFinite(value) ||
    value < REQUEST_INTERVAL_MIN ||
    value > REQUEST_INTERVAL_MAX
  ) {
    return "账号内请求间隔需为 0.1~5 秒";
  }
  return "";
}

function formatSavedAt(value: string): string {
  if (!value) return "尚未保存过";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

function valueForKey(confirmed: Confirmed, key: SettingKey): number | boolean {
  if (key === "enabled") return confirmed.enabled;
  if (key === "interval") return confirmed.interval;
  if (key === "workers") return confirmed.workers;
  return confirmed.requestInterval;
}

function withValue(
  confirmed: Confirmed,
  key: SettingKey,
  value: number | boolean,
): Confirmed {
  if (key === "enabled") {
    return { ...confirmed, enabled: Boolean(value) };
  }
  if (key === "interval") {
    return { ...confirmed, interval: Number(value) };
  }
  if (key === "workers") {
    return { ...confirmed, workers: Number(value) };
  }
  return { ...confirmed, requestInterval: Number(value) };
}

export default function SettingsPage() {
  const settingsQuery = useZoneDirectorySettings();
  const saveSettings = useSaveZoneDirectorySettings();
  const [confirmed, setConfirmed] = useState<Confirmed | null>(null);
  const [enabled, setEnabled] = useState(DEFAULT_ENABLED);
  const [intervalText, setIntervalText] = useState(String(DEFAULT_INTERVAL));
  const [workersText, setWorkersText] = useState(String(DEFAULT_WORKERS));
  const [requestIntervalText, setRequestIntervalText] = useState(
    String(DEFAULT_REQUEST_INTERVAL),
  );
  const [hydrated, setHydrated] = useState(false);
  const [savingKey, setSavingKey] = useState<SettingKey | null>(null);
  const [saveFailures, setSaveFailures] = useState<
    Partial<Record<SettingKey, SaveFailure>>
  >({});
  const [fieldErrors, setFieldErrors] = useState<
    Partial<Record<SettingKey, string>>
  >({});
  const [savedNotice, setSavedNotice] = useState("");
  const hydratedRef = useRef(false);
  const confirmedRef = useRef<Confirmed | null>(null);
  const savingRef = useRef(false);

  useEffect(() => {
    if (hydratedRef.current || !settingsQuery.data) return;
    const data = settingsQuery.data;
    const base: Confirmed = {
      enabled: data.auto_sync_enabled,
      interval: data.auto_sync_interval_minutes,
      workers: data.sync_account_workers ?? DEFAULT_WORKERS,
      requestInterval:
        data.sync_request_interval ?? DEFAULT_REQUEST_INTERVAL,
    };
    hydratedRef.current = true;
    confirmedRef.current = base;
    setConfirmed(base);
    setEnabled(base.enabled);
    setIntervalText(String(base.interval));
    setWorkersText(String(base.workers));
    setRequestIntervalText(String(base.requestInterval));
    setHydrated(true);
  }, [settingsQuery.data]);

  useEffect(() => {
    if (!savedNotice) return;
    const timer = window.setTimeout(() => setSavedNotice(""), 4500);
    return () => window.clearTimeout(timer);
  }, [savedNotice]);

  function updateConfirmed(next: Confirmed) {
    confirmedRef.current = next;
    setConfirmed(next);
  }

  function setControlForKey(key: SettingKey, value: Confirmed) {
    if (key === "enabled") {
      setEnabled(value.enabled);
      return;
    }
    if (key === "interval") {
      setIntervalText(String(value.interval));
      return;
    }
    if (key === "workers") {
      setWorkersText(String(value.workers));
      return;
    }
    setRequestIntervalText(String(value.requestInterval));
  }

  function textFor(key: NumericKey): string {
    if (key === "interval") return intervalText;
    if (key === "workers") return workersText;
    return requestIntervalText;
  }

  function setTextFor(key: NumericKey, text: string) {
    if (key === "interval") setIntervalText(text);
    else if (key === "workers") setWorkersText(text);
    else setRequestIntervalText(text);
  }

  function validateFor(key: NumericKey, text: string): string {
    if (key === "interval") return validateInterval(text);
    if (key === "workers") return validateWorkers(text);
    return validateRequestInterval(text);
  }

  function clearFieldError(key: SettingKey) {
    setFieldErrors((current) => {
      if (!current[key]) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  }

  function clearSaveFailure(key: SettingKey) {
    setSaveFailures((current) => {
      if (!current[key]) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  }

  async function runSave(attempt: SaveAttempt) {
    if (savingRef.current) return;
    const before = confirmedRef.current;
    if (!before) return;
    savingRef.current = true;
    setSavingKey(attempt.key);
    setSavedNotice("");
    clearSaveFailure(attempt.key);
    if (attempt.key !== "enabled") clearFieldError(attempt.key);
    setControlForKey(attempt.key, attempt.next);
    try {
      const saved = await saveSettings.mutateAsync({
        auto_sync_enabled: attempt.next.enabled,
        auto_sync_interval_minutes: attempt.next.interval,
        sync_account_workers: attempt.next.workers,
        sync_request_interval: attempt.next.requestInterval,
      });
      const base: Confirmed = {
        enabled: saved.auto_sync_enabled,
        interval: saved.auto_sync_interval_minutes,
        workers: saved.sync_account_workers,
        requestInterval: saved.sync_request_interval,
      };
      updateConfirmed(base);
      setControlForKey(attempt.key, base);
      setSavedNotice(attempt.notice);
    } catch (error) {
      setControlForKey(attempt.key, before);
      setSaveFailures((current) => ({
        ...current,
        [attempt.key]: { ...attempt, message: apiErrorText(error) },
      }));
    } finally {
      savingRef.current = false;
      setSavingKey(null);
    }
  }

  function handleToggle(nextChecked: boolean) {
    if (savingRef.current) return;
    const base = confirmedRef.current;
    if (!base) return;
    void runSave({
      key: "enabled",
      next: { ...base, enabled: nextChecked },
      notice: nextChecked
        ? "设置已保存：自动拉取已开启，对后续请求立即生效"
        : "设置已保存：自动拉取已关闭，当前为严格手动模式",
    });
  }

  function commitNumeric(key: NumericKey) {
    if (savingRef.current) return;
    const base = confirmedRef.current;
    if (!base) return;
    const raw = textFor(key);
    const trimmed = raw.trim();
    const currentValue = valueForKey(base, key);
    if (trimmed === String(currentValue)) {
      clearFieldError(key);
      return;
    }
    const validation = validateFor(key, raw);
    if (validation) {
      setFieldErrors((current) => ({ ...current, [key]: validation }));
      return;
    }
    const value = Number(trimmed);
    clearFieldError(key);
    if (value === currentValue) {
      setTextFor(key, String(currentValue));
      return;
    }
    const notices: Record<NumericKey, string> = {
      interval: `设置已保存：自动拉取间隔为 ${value} 分钟`,
      workers: `设置已保存：同步账号并发为 ${value}`,
      "request-interval": `设置已保存：账号内请求间隔为 ${value} 秒`,
    };
    void runSave({
      key,
      next: withValue(base, key, value),
      notice: notices[key],
    });
  }

  function handleReset(key: SettingKey) {
    if (savingRef.current) return;
    const base = confirmedRef.current;
    if (!base) return;
    if (key === "enabled") {
      void runSave({
        key: "enabled",
        next: { ...base, enabled: DEFAULT_ENABLED },
        notice: "已恢复默认：自动拉取已关闭，当前为严格手动模式",
      });
      return;
    }
    if (key === "interval") {
      void runSave({
        key: "interval",
        next: { ...base, interval: DEFAULT_INTERVAL },
        notice: `已恢复默认：自动拉取间隔为 ${DEFAULT_INTERVAL} 分钟`,
      });
      return;
    }
    if (key === "workers") {
      void runSave({
        key: "workers",
        next: { ...base, workers: DEFAULT_WORKERS },
        notice: `已恢复默认：同步账号并发为 ${DEFAULT_WORKERS}`,
      });
      return;
    }
    void runSave({
      key: "request-interval",
      next: { ...base, requestInterval: DEFAULT_REQUEST_INTERVAL },
      notice: `已恢复默认：账号内请求间隔为 ${DEFAULT_REQUEST_INTERVAL} 秒`,
    });
  }

  function retrySave(key: SettingKey) {
    const failure = saveFailures[key];
    const base = confirmedRef.current;
    if (!failure || !base || savingRef.current) return;
    const next = withValue(base, key, valueForKey(failure.next, key));
    void runSave({
      key,
      next,
      notice: failure.notice,
    });
  }

  const saving = savingKey !== null;

  function renderStatus(key: SettingKey): ReactNode {
    if (savingKey === key) {
      return (
        <span className="setting-saving" role="status">
          <Loader2 size={12} className="spin" aria-hidden="true" />
          保存中…
        </span>
      );
    }
    const failure = saveFailures[key];
    if (!failure) return null;
    return (
      <div
        className="inline-warning setting-save-error"
        role="alert"
        data-settings-save-error
      >
        <AlertTriangle size={15} aria-hidden="true" />
        <span>保存失败：{failure.message}</span>
        <button
          type="button"
          className="button ghost"
          onClick={() => retrySave(key)}
          disabled={saving}
          data-settings-save-retry={key}
        >
          {saving ? (
            <Loader2 size={13} className="spin" aria-hidden="true" />
          ) : (
            <RefreshCw size={13} aria-hidden="true" />
          )}
          {saving ? "重试中…" : "重试保存"}
        </button>
      </div>
    );
  }

  function renderNumberControl(
    key: NumericKey,
    config: {
      id: string;
      ariaLabel: string;
      unit: string;
      min: number;
      max: number;
      step: number;
      inputMode: "numeric" | "decimal";
    },
  ): ReactNode {
    const error = fieldErrors[key] ?? "";
    const errorId = `${config.id}-error`;
    const text = textFor(key);
    return (
      <div className="setting-number-wrap">
        <div className={`setting-number-field${error ? " is-invalid" : ""}`}>
          <input
            id={config.id}
            type="number"
            inputMode={config.inputMode}
            min={config.min}
            max={config.max}
            step={config.step}
            value={text}
            disabled={saving}
            aria-label={config.ariaLabel}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            onChange={(event) => {
              const next = event.target.value;
              setTextFor(key, next);
              setSavedNotice("");
              clearSaveFailure(key);
              if (fieldErrors[key]) {
                setFieldErrors((current) => ({
                  ...current,
                  [key]: validateFor(key, next),
                }));
              }
            }}
            onBlur={() => commitNumeric(key)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                event.currentTarget.blur();
              }
            }}
            data-sync-account-workers={
              key === "workers" ? "" : undefined
            }
            data-sync-request-interval={
              key === "request-interval" ? "" : undefined
            }
            data-auto-sync-interval={key === "interval" ? "" : undefined}
          />
          <span className="setting-number-unit" aria-hidden="true">
            {config.unit}
          </span>
        </div>
        {error && (
          <span
            id={errorId}
            className="setting-field-error"
            role="alert"
            data-settings-field-error
          >
            {error}
          </span>
        )}
      </div>
    );
  }

  let categories: SettingsCategoryModel[] = [];
  if (hydrated && confirmed) {
    const summary = (
      <>
        <div className="settings-summary-row" data-zone-directory-settings>
          <span
            className={`settings-mode-badge ${
              confirmed.enabled ? "is-auto" : "is-manual"
            }`}
            data-settings-mode={confirmed.enabled ? "auto" : "manual"}
          >
            {confirmed.enabled
              ? "自动拉取已开启"
              : "手动模式 · 自动拉取已关闭"}
          </span>
          <span className="settings-current-text">
            {confirmed.enabled
              ? `按访问触发检查，间隔 ${confirmed.interval} 分钟一次`
              : `严格手动：仅手动同步或刷新所选时访问 Cloudflare；间隔 ${confirmed.interval} 分钟备用`}
            {" · "}
            同步并发 {confirmed.workers} 账号，账号内请求间隔{" "}
            {confirmed.requestInterval} 秒
          </span>
          <span className="settings-updated">
            <Clock size={12} aria-hidden="true" />
            最近保存：{formatSavedAt(settingsQuery.data?.updated_at ?? "")}
          </span>
        </div>
        {settingsQuery.isError && (
          <div className="inline-warning settings-refresh-error" role="alert">
            <AlertTriangle size={15} aria-hidden="true" />
            <span>
              刷新设置状态失败，当前显示上次读取值：
              {apiErrorText(settingsQuery.error)}
            </span>
            <button
              type="button"
              className="button ghost"
              onClick={() => void settingsQuery.refetch()}
              disabled={settingsQuery.isFetching}
            >
              {settingsQuery.isFetching ? "重试中…" : "重试"}
            </button>
          </div>
        )}
        {savedNotice && (
          <div className="settings-saved" role="status" data-settings-saved>
            <CheckCircle2 size={13} aria-hidden="true" />
            <span>{savedNotice}</span>
          </div>
        )}
      </>
    );

    const enabledItem: SettingsItemModel = {
      id: "enabled",
      title: "启用自动拉取",
      description:
        "开启后，进入域名管理页、打开域名选择器或读取账号域名时，快照超过间隔才自动回源；已有缓存仍会先展示。",
      keywords: ["自动同步", "自动拉取", "懒加载", "严格手动", "stale_only"],
      control: (
        <label className="setting-checkbox-control">
          <input
            type="checkbox"
            checked={enabled}
            disabled={saving}
            onChange={(event) => handleToggle(event.target.checked)}
            aria-label="启用自动拉取"
            data-auto-sync-toggle
          />
        </label>
      ),
      status: renderStatus("enabled"),
      modified: confirmed.enabled !== DEFAULT_ENABLED,
      onReset:
        confirmed.enabled !== DEFAULT_ENABLED
          ? () => handleReset("enabled")
          : undefined,
      resetDisabled: saving,
      resetTitle: "启用自动拉取：已修改，恢复默认值（关闭）",
    };

    const intervalItem: SettingsItemModel = {
      id: "interval",
      title: "自动拉取间隔",
      description:
        "快照超过该间隔后，在访问触发时自动回源；范围 5–1440 分钟，默认 60 分钟。自动拉取关闭时仍保留该值供后续开启使用。",
      keywords: ["间隔", "分钟", "ttl", "过期", "快照", "自动拉取"],
      control: renderNumberControl("interval", {
        id: "zone-directory-interval",
        ariaLabel: "自动拉取间隔（分钟）",
        unit: "分钟",
        min: INTERVAL_MIN,
        max: INTERVAL_MAX,
        step: 1,
        inputMode: "numeric",
      }),
      status: renderStatus("interval"),
      modified: confirmed.interval !== DEFAULT_INTERVAL,
      onReset:
        confirmed.interval !== DEFAULT_INTERVAL
          ? () => handleReset("interval")
          : undefined,
      resetDisabled: saving,
      resetTitle: "自动拉取间隔：已修改，恢复默认值（60 分钟）",
    };

    const workersItem: SettingsItemModel = {
      id: "workers",
      title: "同步账号并发",
      description:
        "同时读取域名目录的账号数量上限；每个账号仍使用独立限速器。范围 1–20，默认 8；只影响之后新建的同步运行。",
      keywords: ["并发", "账号并发", "同时", "同步速度", "workers"],
      control: renderNumberControl("workers", {
        id: "zone-directory-workers",
        ariaLabel: "同步账号并发",
        unit: "个账号",
        min: WORKERS_MIN,
        max: WORKERS_MAX,
        step: 1,
        inputMode: "numeric",
      }),
      status: renderStatus("workers"),
      modified: confirmed.workers !== DEFAULT_WORKERS,
      onReset:
        confirmed.workers !== DEFAULT_WORKERS
          ? () => handleReset("workers")
          : undefined,
      resetDisabled: saving,
      resetTitle: "同步账号并发：已修改，恢复默认值（8）",
    };

    const requestIntervalItem: SettingsItemModel = {
      id: "request-interval",
      title: "账号内请求间隔",
      description:
        "同一账号相邻两次 Cloudflare 请求的最小间隔（秒）；范围 0.1–5 秒，默认 0.5 秒，越大越保守。触发限流时仍按引擎自适应退避重试，只影响之后新建的同步运行。",
      keywords: ["请求间隔", "限速", "秒", "同步速度", "interval", "限流"],
      control: renderNumberControl("request-interval", {
        id: "zone-directory-request-interval",
        ariaLabel: "账号内请求间隔（秒）",
        unit: "秒",
        min: REQUEST_INTERVAL_MIN,
        max: REQUEST_INTERVAL_MAX,
        step: 0.1,
        inputMode: "decimal",
      }),
      status: renderStatus("request-interval"),
      modified: confirmed.requestInterval !== DEFAULT_REQUEST_INTERVAL,
      onReset:
        confirmed.requestInterval !== DEFAULT_REQUEST_INTERVAL
          ? () => handleReset("request-interval")
          : undefined,
      resetDisabled: saving,
      resetTitle: "账号内请求间隔：已修改，恢复默认值（0.5 秒）",
    };

    categories = [
      {
        id: "zone-directory",
        title: "域名目录",
        sections: [
          {
            id: "auto-sync",
            title: "自动同步",
            summary,
            items: [
              enabledItem,
              intervalItem,
              workersItem,
              requestIntervalItem,
            ],
            footer: (
              <div className="settings-note" role="note">
                <Info size={15} aria-hidden="true" />
                <div>
                  <strong>
                    {confirmed.enabled ? "自动拉取规则" : "当前为严格手动模式"}
                  </strong>
                  <p>
                    {confirmed.enabled
                      ? "不会后台定时请求 Cloudflare：仅在访问触发且快照达到设定间隔时，才对需要同步的账号发起 stale_only 同步；关闭开关后立即停止隐式回源。"
                      : "关闭后任何隐式读取都不访问 Cloudflare：已有缓存（即使过期）继续展示；没有缓存时请到域名管理页点击“同步”手动同步，或勾选域名后用“刷新所选”只更新所选域名。"}
                  </p>
                  <p>
                    同步速度设置只影响之后新建的手动同步、自动懒加载与失败重试；进行中的同步运行继续使用创建时的参数。
                  </p>
                </div>
              </div>
            ),
          },
        ],
      },
    ];
  }

  const loadFailedInitial = !hydrated && settingsQuery.isError;
  const loadingInitial = !hydrated && !loadFailedInitial;
  const loadErrorContent = loadFailedInitial ? (
    <div
      className="inline-warning settings-load-error"
      role="alert"
      data-settings-load-error
    >
      <AlertTriangle size={16} aria-hidden="true" />
      <span>读取设置失败：{apiErrorText(settingsQuery.error)}</span>
      <button
        type="button"
        className="button ghost"
        onClick={() => void settingsQuery.refetch()}
        disabled={settingsQuery.isFetching}
        data-settings-retry
      >
        {settingsQuery.isFetching ? (
          <Loader2 size={13} className="spin" aria-hidden="true" />
        ) : (
          <RefreshCw size={13} aria-hidden="true" />
        )}
        {settingsQuery.isFetching ? "重试中…" : "重试"}
      </button>
    </div>
  ) : undefined;

  return (
    <div className="settings-page" data-settings-page>
      <SettingsPanel
        title="设置"
        categories={categories}
        loading={loadingInitial}
        errorContent={loadErrorContent}
      />
    </div>
  );
}
