import {
  Activity,
  AlertTriangle,
  Check,
  Loader2,
  Trash2,
  X,
} from "lucide-react";
import type { ReactNode } from "react";
import { MAX_PROXIES } from "../shared/proxy";
import type {
  ProxyAvailabilityResult,
  ProxyTableEntry,
} from "../shared/useProxyTable";
import {
  formatSiteProbeRelativeTime,
  formatSiteProbeTime,
} from "../shared/siteProbes";

type Props = {
  entries: ProxyTableEntry[];
  selectedKeys: Set<string>;
  testingKeys: Set<string>;
  results: Record<string, ProxyAvailabilityResult>;
  lastCheckedAt: string;
  nowMs: number;
  disabled?: boolean;
  entityLabel: string;
  emptyText: ReactNode;
  onToggleSelect: (key: string) => void;
  onToggleSelectAll: () => void;
  onClearSelection: () => void;
  onToggleEntry: (key: string) => void;
  onTest: (keys: string[]) => void;
  onSetEnabled: (keys: string[], enabled: boolean) => void;
  onDelete: (keys: string[]) => void;
  onTestAll?: () => void;
};

export function ProxyTable({
  entries,
  selectedKeys,
  testingKeys,
  results,
  lastCheckedAt,
  nowMs,
  disabled = false,
  entityLabel,
  emptyText,
  onToggleSelect,
  onToggleSelectAll,
  onClearSelection,
  onToggleEntry,
  onTest,
  onSetEnabled,
  onDelete,
  onTestAll,
}: Props) {
  const selectedEntries = entries.filter((entry) =>
    selectedKeys.has(entry.key),
  );
  const selectedCount = selectedEntries.length;
  const selectedKeysList = selectedEntries.map((entry) => entry.key);
  const allSelected = entries.length > 0 && selectedCount === entries.length;
  const someSelected = selectedCount > 0 && !allSelected;
  const enabledCount = entries.filter((entry) => entry.enabled).length;
  const allTesting =
    entries.length > 0 &&
    entries.every((entry) => testingKeys.has(entry.key));
  const selectedAllTesting =
    selectedCount > 0 &&
    selectedEntries.every((entry) => testingKeys.has(entry.key));

  return (
    <div className="proxy-table-block">
      <div className="proxy-list-head">
        <span>
          代理列表（{entries.length}/{MAX_PROXIES}）
        </span>
        <div className="proxy-list-meta">
          <span
            title={
              lastCheckedAt
                ? `上次测试：${formatSiteProbeTime(lastCheckedAt)}`
                : undefined
            }
          >
            {lastCheckedAt
              ? `上次测试：${formatSiteProbeRelativeTime(lastCheckedAt, nowMs)}（${formatSiteProbeTime(lastCheckedAt)}） · `
              : ""}
            {enabledCount} 启用
          </span>
          {onTestAll && (
            <button
              type="button"
              className="button ghost proxy-test-all-button"
              onClick={onTestAll}
              disabled={disabled || entries.length === 0 || allTesting}
              aria-busy={allTesting}
              data-proxy-test-all
            >
              {allTesting ? (
                <Loader2 size={13} className="spin" aria-hidden="true" />
              ) : (
                <Activity size={13} aria-hidden="true" />
              )}
              {allTesting ? "测试中…" : "测试全部"}
            </button>
          )}
        </div>
      </div>

      <div
        className={`proxy-batch-bar${selectedCount > 0 ? " is-active" : ""}`}
        role="toolbar"
        aria-label={`${entityLabel}批量操作`}
        data-proxy-batch-bar
      >
        <span className="proxy-batch-count">
          {selectedCount > 0 ? `已选 ${selectedCount} 项` : "未选择代理"}
        </span>
        <div className="proxy-batch-actions">
          <button
            type="button"
            className="button ghost proxy-batch-button"
            onClick={() => onTest(selectedKeysList)}
            disabled={disabled || selectedCount === 0 || selectedAllTesting}
            aria-busy={selectedAllTesting}
            data-proxy-batch-test
          >
            {selectedAllTesting ? (
              <Loader2 size={13} className="spin" aria-hidden="true" />
            ) : (
              <Activity size={13} aria-hidden="true" />
            )}
            测试所选
          </button>
          <button
            type="button"
            className="button ghost proxy-batch-button"
            onClick={() => onSetEnabled(selectedKeysList, true)}
            disabled={disabled || selectedCount === 0}
            data-proxy-batch-enable
          >
            <Check size={13} aria-hidden="true" />
            启用
          </button>
          <button
            type="button"
            className="button ghost proxy-batch-button"
            onClick={() => onSetEnabled(selectedKeysList, false)}
            disabled={disabled || selectedCount === 0}
            data-proxy-batch-disable
          >
            <X size={13} aria-hidden="true" />
            停用
          </button>
          <button
            type="button"
            className="button ghost danger-text proxy-batch-button"
            onClick={() => onDelete(selectedKeysList)}
            disabled={disabled || selectedCount === 0}
            data-proxy-batch-delete
          >
            <Trash2 size={13} aria-hidden="true" />
            删除
          </button>
          <button
            type="button"
            className="button ghost proxy-batch-button"
            onClick={onClearSelection}
            disabled={selectedCount === 0}
            data-proxy-batch-clear
          >
            清除选择
          </button>
        </div>
      </div>

      {entries.length === 0 ? (
        <p className="proxy-empty">{emptyText}</p>
      ) : (
        <div
          className="proxy-table-wrap"
          role="region"
          aria-label={`${entityLabel}列表`}
          tabIndex={0}
        >
          <table className="zone-result-table proxy-table">
            <caption className="sr-only">
              {entityLabel}列表，含可用性检查与批量操作
            </caption>
            <thead>
              <tr>
                <th scope="col" className="proxy-col-check">
                  <label className="checkbox-hit">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      ref={(element) => {
                        if (element) element.indeterminate = someSelected;
                      }}
                      onChange={onToggleSelectAll}
                      disabled={disabled}
                      aria-label={`全选${entityLabel}`}
                      data-proxy-select-all
                    />
                  </label>
                </th>
                <th scope="col" className="proxy-col-address">
                  代理
                </th>
                <th scope="col" className="proxy-col-enabled">
                  启用
                </th>
                <th scope="col" className="proxy-col-availability">
                  可用性
                </th>
                <th scope="col" className="proxy-col-action">
                  操作
                </th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => {
                const testing = testingKeys.has(entry.key);
                const result = results[entry.key];
                const selected = selectedKeys.has(entry.key);
                return (
                  <tr
                    key={entry.key}
                    className={selected ? "selected" : undefined}
                    data-proxy-row={entry.displayUrl}
                    data-proxy-key={entry.key}
                  >
                    <td className="proxy-col-check">
                      <label className="checkbox-hit">
                        <input
                          type="checkbox"
                          checked={selected}
                          onChange={() => onToggleSelect(entry.key)}
                          disabled={disabled}
                          aria-label={`选择${entityLabel} ${entry.displayUrl}`}
                          data-proxy-select={entry.key}
                        />
                      </label>
                    </td>
                    <td className="proxy-col-address">
                      <code title={entry.displayUrl}>{entry.displayUrl}</code>
                    </td>
                    <td className="proxy-col-enabled">
                      <label className="switch" title="启用此代理">
                        <input
                          type="checkbox"
                          checked={entry.enabled}
                          disabled={disabled}
                          onChange={() => onToggleEntry(entry.key)}
                          aria-label={`启用${entityLabel} ${entry.displayUrl}`}
                        />
                        <span aria-hidden="true" />
                      </label>
                    </td>
                    <td className="proxy-col-availability">
                      {testing ? (
                        <span
                          className="proxy-availability is-testing"
                          role="status"
                        >
                          <Loader2
                            size={12}
                            className="spin"
                            aria-hidden="true"
                          />
                          检查中…
                        </span>
                      ) : result ? (
                        <div className="proxy-availability-cell">
                          <span
                            className={`proxy-availability ${
                              result.ok ? "is-ok" : "is-bad"
                            }`}
                            title={`${
                              result.ok
                                ? `可用，耗时 ${result.elapsed_ms}ms`
                                : result.error || "连接失败"
                            }${
                              result.checkedAt
                                ? `；检查时间 ${formatSiteProbeTime(result.checkedAt)}`
                                : ""
                            }`}
                          >
                            {result.ok ? (
                              <Check size={12} aria-hidden="true" />
                            ) : (
                              <AlertTriangle size={12} aria-hidden="true" />
                            )}
                            {result.ok
                              ? `可用 · ${result.elapsed_ms}ms`
                              : `不可用：${result.error || "连接失败"}`}
                          </span>
                          <button
                            type="button"
                            className="button ghost proxy-check-button"
                            onClick={() => onTest([entry.key])}
                            disabled={disabled}
                            aria-label={`重新检查${entityLabel} ${entry.displayUrl}`}
                            data-proxy-test={entry.key}
                          >
                            <Activity size={12} aria-hidden="true" />
                            重测
                          </button>
                        </div>
                      ) : (
                        <div className="proxy-availability-cell">
                          <span className="proxy-availability is-idle">
                            未测试
                          </span>
                          <button
                            type="button"
                            className="button ghost proxy-check-button"
                            onClick={() => onTest([entry.key])}
                            disabled={disabled}
                            aria-label={`检查${entityLabel} ${entry.displayUrl}`}
                            data-proxy-test={entry.key}
                          >
                            <Activity size={12} aria-hidden="true" />
                            检查
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="proxy-col-action">
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onDelete([entry.key])}
                        disabled={disabled}
                        aria-label={`删除${entityLabel} ${entry.displayUrl}`}
                        title="删除此代理"
                        data-proxy-delete={entry.key}
                      >
                        <Trash2 size={15} aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
