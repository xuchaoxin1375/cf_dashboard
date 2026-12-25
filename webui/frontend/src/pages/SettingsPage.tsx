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

type Confirmed = {
  enabled: boolean;
  interval: number;
};

type SettingKey = "enabled" | "interval";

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

function formatSavedAt(value: string): string {
  if (!value) return "尚未保存过";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

export default function SettingsPage() {
  const settingsQuery = useZoneDirectorySettings();
  const saveSettings = useSaveZoneDirectorySettings();
  const [confirmed, setConfirmed] = useState<Confirmed | null>(null);
  const [enabled, setEnabled] = useState(DEFAULT_ENABLED);
  const [intervalText, setIntervalText] = useState(String(DEFAULT_INTERVAL));
  const [hydrated, setHydrated] = useState(false);
  const [savingKey, setSavingKey] = useState<SettingKey | null>(null);
  const [saveFailures, setSaveFailures] = useState<
    Partial<Record<SettingKey, SaveFailure>>
  >({});
  const [fieldError, setFieldError] = useState("");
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
    };
    hydratedRef.current = true;
    confirmedRef.current = base;
    setConfirmed(base);
    setEnabled(base.enabled);
    setIntervalText(String(base.interval));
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

  async function runSave(attempt: SaveAttempt) {
    if (savingRef.current) return;
    const before = confirmedRef.current;
    if (!before) return;
    savingRef.current = true;
    setSavingKey(attempt.key);
    setSavedNotice("");
    setSaveFailures((current) => {
      if (!current[attempt.key]) return current;
      const next = { ...current };
      delete next[attempt.key];
      return next;
    });
    if (attempt.key === "interval") setFieldError("");
    if (attempt.key === "enabled") setEnabled(attempt.next.enabled);
    else setIntervalText(String(attempt.next.interval));
    try {
      const saved = await saveSettings.mutateAsync({
        auto_sync_enabled: attempt.next.enabled,
        auto_sync_interval_minutes: attempt.next.interval,
      });
      const base: Confirmed = {
        enabled: saved.auto_sync_enabled,
        interval: saved.auto_sync_interval_minutes,
      };
      updateConfirmed(base);
      if (attempt.key === "enabled") setEnabled(base.enabled);
      else setIntervalText(String(base.interval));
      setSavedNotice(attempt.notice);
    } catch (error) {
      if (attempt.key === "enabled") setEnabled(before.enabled);
      else setIntervalText(String(before.interval));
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

  function commitInterval() {
    if (savingRef.current) return;
    const base = confirmedRef.current;
    if (!base) return;
    const trimmed = intervalText.trim();
    if (trimmed === String(base.interval)) {
      setFieldError("");
      return;
    }
    const validation = validateInterval(intervalText);
    if (validation) {
      setFieldError(validation);
      return;
    }
    const minutes = Number(trimmed);
    setFieldError("");
    void runSave({
      key: "interval",
      next: { ...base, interval: minutes },
      notice: `设置已保存：自动拉取间隔为 ${minutes} 分钟`,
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
    void runSave({
      key: "interval",
      next: { ...base, interval: DEFAULT_INTERVAL },
      notice: `已恢复默认：自动拉取间隔为 ${DEFAULT_INTERVAL} 分钟`,
    });
  }

  function retrySave(key: SettingKey) {
    const failure = saveFailures[key];
    const base = confirmedRef.current;
    if (!failure || !base || savingRef.current) return;
    const next: Confirmed =
      key === "enabled"
        ? { ...base, enabled: failure.next.enabled }
        : { ...base, interval: failure.next.interval };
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
      control: (
        <div className="setting-number-wrap">
          <div
            className={`setting-number-field${
              fieldError ? " is-invalid" : ""
            }`}
          >
            <input
              id="zone-directory-interval"
              type="number"
              inputMode="numeric"
              min={INTERVAL_MIN}
              max={INTERVAL_MAX}
              step={1}
              value={intervalText}
              disabled={saving}
              aria-label="自动拉取间隔（分钟）"
              aria-invalid={fieldError ? true : undefined}
              aria-describedby={
                fieldError ? "zone-directory-interval-error" : undefined
              }
              onChange={(event) => {
                const next = event.target.value;
                setIntervalText(next);
                setSavedNotice("");
                setSaveFailures((current) => {
                  if (!current.interval) return current;
                  const updated = { ...current };
                  delete updated.interval;
                  return updated;
                });
                if (fieldError) setFieldError(validateInterval(next));
              }}
              onBlur={commitInterval}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  event.currentTarget.blur();
                }
              }}
              data-auto-sync-interval
            />
            <span className="setting-number-unit" aria-hidden="true">
              分钟
            </span>
          </div>
          {fieldError && (
            <span
              id="zone-directory-interval-error"
              className="setting-field-error"
              role="alert"
              data-settings-field-error
            >
              {fieldError}
            </span>
          )}
        </div>
      ),
      status: renderStatus("interval"),
      modified: confirmed.interval !== DEFAULT_INTERVAL,
      onReset:
        confirmed.interval !== DEFAULT_INTERVAL
          ? () => handleReset("interval")
          : undefined,
      resetDisabled: saving,
      resetTitle: "自动拉取间隔：已修改，恢复默认值（60 分钟）",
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
            items: [enabledItem, intervalItem],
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
