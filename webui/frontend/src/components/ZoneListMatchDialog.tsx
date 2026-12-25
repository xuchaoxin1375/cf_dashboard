import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Info,
  Loader2,
  Search,
  Upload,
  X,
} from "lucide-react";
import {
  type ChangeEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useMatchZoneDirectory } from "../api/hooks";
import type {
  ApiZoneDirectoryItem,
  ApiZoneDirectoryMatchResponse,
} from "../types";
import { apiErrorText } from "../shared/errors";
import { useDialogFocus } from "../shared/useDialogFocus";
import { isAllAccounts, zoneSelectionKey } from "../shared/zoneDirectory";
import {
  MAX_ZONE_MATCH_BYTES,
  byteLengthOfText,
  zoneMatchMissingReasonLabel,
} from "../shared/zoneListMatch";
import { zoneListStatusLabel } from "../shared/zoneStatus";

type MatchApplyOptions = {
  replaceExisting: boolean;
  unmatchedCount: number;
  invalidCount: number;
};

function formatScopeLabel(scope: string, accountCount: number): string {
  if (isAllAccounts(scope)) return `全部账号（${accountCount} 个）`;
  return `当前账号 ${scope}`;
}

export default function ZoneListMatchDialog({
  scope,
  accountCount,
  selectedKeys,
  onApply,
  onClose,
}: {
  scope: string;
  accountCount: number;
  selectedKeys: ReadonlySet<string>;
  onApply: (items: ApiZoneDirectoryItem[], options: MatchApplyOptions) => void;
  onClose: () => void;
}) {
  const allScope = isAllAccounts(scope);
  const scopeLabel = formatScopeLabel(scope, accountCount);
  const [listText, setListText] = useState("");
  const [fileName, setFileName] = useState("");
  const [normalize, setNormalize] = useState(true);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [result, setResult] = useState<ApiZoneDirectoryMatchResponse | null>(
    null,
  );
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);
  const applyRef = useRef<HTMLButtonElement>(null);
  const lockRef = useRef(false);

  const matchMutation = useMatchZoneDirectory();
  const matching = matchMutation.isPending;

  function requestClose() {
    if (matching || lockRef.current) return;
    onClose();
  }

  const dialogRef = useDialogFocus(requestClose);

  const uniqueMatched = useMemo(() => {
    if (!result) return [];
    const seen = new Set<string>();
    const entries: Array<{ key: string; item: ApiZoneDirectoryItem }> = [];
    for (const item of result.items) {
      const key = zoneSelectionKey(item, allScope);
      if (seen.has(key)) continue;
      seen.add(key);
      entries.push({ key, item });
    }
    return entries;
  }, [result, allScope]);

  const alreadySelected = useMemo(
    () => uniqueMatched.filter((entry) => selectedKeys.has(entry.key)).length,
    [uniqueMatched, selectedKeys],
  );
  const newCount = uniqueMatched.length - alreadySelected;
  const projected = replaceExisting
    ? uniqueMatched.length
    : selectedKeys.size + newCount;

  useEffect(() => {
    if (!result) {
      textareaRef.current?.focus();
      return;
    }
    if (uniqueMatched.length > 0) applyRef.current?.focus();
    else backRef.current?.focus();
  }, [result, uniqueMatched.length]);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    void importFile(file);
  }

  async function importFile(file: File) {
    if (file.size > MAX_ZONE_MATCH_BYTES) {
      setError("清单内容过大（上限 2MB）");
      return;
    }
    try {
      const raw = await file.text();
      const text = raw.replace(/^\ufeff/, "");
      if (byteLengthOfText(text) > MAX_ZONE_MATCH_BYTES) {
        setError("清单内容过大（上限 2MB）");
        return;
      }
      setListText(text);
      setFileName(file.name);
      setResult(null);
      setError("");
      textareaRef.current?.focus();
    } catch (err) {
      setError(
        "读取文件失败：" +
          (err instanceof Error ? err.message : String(err)),
      );
    }
  }

  function handleTextChange(value: string) {
    setListText(value);
    setFileName("");
    setResult(null);
    setError("");
  }

  async function runMatch() {
    if (matching || lockRef.current) return;
    const trimmed = listText.trim();
    if (!trimmed) {
      setError("请提供域名清单");
      return;
    }
    if (byteLengthOfText(listText) > MAX_ZONE_MATCH_BYTES) {
      setError("清单内容过大（上限 2MB）");
      return;
    }
    setError("");
    lockRef.current = true;
    try {
      const data = await matchMutation.mutateAsync({
        scope: allScope ? "all" : "account",
        account: allScope ? "" : scope,
        text: listText,
        normalize,
      });
      setResult(data);
    } catch (err) {
      setResult(null);
      setError(apiErrorText(err));
    } finally {
      lockRef.current = false;
    }
  }

  function backToSetup() {
    if (matching) return;
    setResult(null);
    setError("");
  }

  function apply() {
    if (!result || uniqueMatched.length === 0 || matching) return;
    onApply(
      uniqueMatched.map((entry) => entry.item),
      {
        replaceExisting,
        unmatchedCount: result.missing.length,
        invalidCount: result.invalid_total,
      },
    );
  }

  function renderSetup() {
    return (
      <div className="list-removal-setup zone-match-setup" data-zone-match-setup>
        <div className="inline-warning remove-zones-warning" role="note">
          <Info size={16} aria-hidden="true" />
          <div>
            <strong>
              {`在${scopeLabel}的完整目录缓存中匹配，不访问 Cloudflare`}
            </strong>
            <p>
              忽略当前搜索、状态筛选与分页；只读本地目录快照，不修改缓存或
              zone。命中后在域名列表中勾选，再使用现有批量操作。
            </p>
          </div>
        </div>

        <section className="list-removal-input" aria-label="域名清单">
          <label className="field">
            <span className="field-label">域名清单</span>
            <textarea
              ref={textareaRef}
              rows={7}
              value={listText}
              onChange={(event) => handleTextChange(event.target.value)}
              placeholder={
                "每行一个域名或 URL，例如 example.com\nhttps://www.example.net/path\n或 CSV：account,zone"
              }
              aria-describedby="zone-match-list-hint"
              spellCheck={false}
              autoComplete="off"
              data-dialog-initial
              data-zone-match-input
              disabled={matching}
            />
            <span className="field-hint" id="zone-match-list-hint">
              {`每行一个域名/URL，或 CSV（表头含 \`zone\` 或 \`domain\` 列，可选 \`account\` 列）；2MB 内、最多 500 个有效条目，自动去重并提示无效行。不把子域名截成根域名。`}
            </span>
          </label>
          <div className="list-removal-file-row">
            <label className="button ghost list-removal-file-button">
              <Upload size={14} aria-hidden="true" />
              选择 .txt / .csv 文件
              <input
                ref={fileRef}
                type="file"
                accept=".txt,.csv"
                aria-label="选择域名清单文件"
                onChange={handleFileChange}
                disabled={matching}
              />
            </label>
            {fileName && (
              <span
                className="list-removal-file-name"
                title={fileName}
                data-zone-match-file
              >
                {fileName}
              </span>
            )}
          </div>
        </section>

        <div className="find-options">
          <label className="checkbox-line">
            <input
              type="checkbox"
              checked={normalize}
              onChange={(event) => {
                setNormalize(event.target.checked);
                setResult(null);
                setError("");
              }}
              disabled={matching}
              data-zone-match-normalize
            />
            清理清单写法（默认勾选）
          </label>
          <span className="form-hint">
            统一小写并忽略协议、开头 www.、路径、端口与末尾点；关闭后按原始写法精确匹配。
          </span>
        </div>

        {error && (
          <div className="inline-warning" role="alert" data-zone-match-error>
            <AlertTriangle size={15} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
      </div>
    );
  }

  function renderResult(current: ApiZoneDirectoryMatchResponse) {
    const hasIssue =
      current.invalid_total > 0 ||
      current.missing.length > 0 ||
      current.unsynced_accounts.length > 0;
    const noMatch = uniqueMatched.length === 0;
    return (
      <div className="list-removal-setup zone-match-setup" data-zone-match-result>
        <div
          className={`remove-zones-result ${
            noMatch || hasIssue ? "is-warning" : "is-done"
          }`}
          role="status"
        >
          {noMatch || hasIssue ? (
            <AlertTriangle size={16} aria-hidden="true" />
          ) : (
            <CheckCircle2 size={16} aria-hidden="true" />
          )}
          <div>
            <strong>
              {noMatch
                ? "清单匹配完成，但没有可勾选的域名"
                : `清单匹配完成：命中 ${current.matched_entries_total} 条清单项，对应 ${current.matched_total} 个 zone`}
            </strong>
            <p data-zone-match-stats>
              有效 {current.entries_total} 条
              {current.account_entries_total > 0
                ? `（其中 ${current.account_entries_total} 条限定账号）`
                : ""}
              ；忽略重复 {current.duplicate_total} 条；无效{" "}
              {current.invalid_total} 条；未匹配 {current.missing.length} 条；
              范围 {current.accounts_cached_total}/{current.accounts_total}{" "}
              个账号有目录缓存。
            </p>
          </div>
        </div>

        {current.unsynced_accounts.length > 0 && (
          <div
            className="inline-warning"
            role="note"
            data-zone-match-unsynced
          >
            <AlertTriangle size={15} aria-hidden="true" />
            <div>
              <strong>
                有 {current.unsynced_accounts.length}{" "}
                个账号尚未同步目录缓存，匹配结果不包含这些账号
              </strong>
              <p>{current.unsynced_accounts.join("、")}</p>
            </div>
          </div>
        )}

        {noMatch && (
          <p className="form-hint" data-zone-match-empty>
            可返回修改清单与写法设置，或先在域名管理页同步相关账号后再匹配。
          </p>
        )}

        {current.invalid_items.length > 0 && (
          <details
            className="moved-removal-events moved-removal-errors find-details"
            data-zone-match-invalid
          >
            <summary>
              查看无效行（
              {current.invalid_items.length < current.invalid_total
                ? `显示前 ${current.invalid_items.length} 条 / 共 ${current.invalid_total} 条`
                : `共 ${current.invalid_total} 条`}
              ）
            </summary>
            <ul>
              {current.invalid_items.map((item, index) => (
                <li key={`${item.line}-${index}`}>
                  <strong>第 {item.line} 行</strong>
                  <span>{item.reason}</span>
                  <span title={item.raw}>{item.raw || "（空）"}</span>
                </li>
              ))}
            </ul>
          </details>
        )}

        {current.missing.length > 0 && (
          <details className="find-details" data-zone-match-missing>
            <summary>查看未匹配条目（{current.missing.length}）</summary>
            <div className="find-unchecked-list zone-match-list">
              {current.missing.map((item, index) => (
                <div
                  className="find-unchecked-row"
                  key={`${item.account}-${item.zone}-${index}`}
                >
                  <strong title={item.zone}>{item.zone}</strong>
                  <span className="zone-match-reason">
                    {item.account ? (
                      <code title={item.account}>{item.account}</code>
                    ) : null}
                    {zoneMatchMissingReasonLabel(item.reason)}
                  </span>
                </div>
              ))}
            </div>
          </details>
        )}

        {uniqueMatched.length > 0 && (
          <details className="find-details" data-zone-match-items>
            <summary>
              查看将勾选的 {uniqueMatched.length} 个域名
            </summary>
            <div className="find-unchecked-list zone-match-list">
              {uniqueMatched.map(({ key, item }) => (
                <div className="find-unchecked-row" key={key}>
                  <strong title={item.name}>{item.name}</strong>
                  <span className="zone-match-meta">
                    <span className="step-chip" title={item.account}>
                      {item.account}
                    </span>
                    <span
                      className={`status-badge ${item.status}`}
                      title={item.status}
                    >
                      {zoneListStatusLabel(item.status)}
                    </span>
                  </span>
                </div>
              ))}
            </div>
          </details>
        )}

        {selectedKeys.size > 0 && (
          <label className="checkbox-line" data-zone-match-replace>
            <input
              type="checkbox"
              checked={replaceExisting}
              onChange={(event) => setReplaceExisting(event.target.checked)}
            />
            先清空当前选择（当前已选 {selectedKeys.size} 个）
          </label>
        )}
        <p className="form-hint" data-zone-match-projected>
          {replaceExisting
            ? `将清空当前已选并改为命中项；勾选后共 ${projected} 个域名。`
            : `勾选后共 ${projected} 个域名${
                alreadySelected > 0
                  ? `（其中 ${alreadySelected} 个已在已选中）`
                  : ""
              }；默认追加，不会改动未勾选的域名。`}
        </p>

        {error && (
          <div className="inline-warning" role="alert" data-zone-match-error>
            <AlertTriangle size={15} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      className="modal-backdrop remove-zones-backdrop"
      role="presentation"
      onClick={requestClose}
    >
      <div
        className="modal remove-zones-modal zone-match-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="zone-match-title"
        ref={dialogRef}
        onClick={(event) => event.stopPropagation()}
        data-zone-match-dialog
        aria-busy={matching || undefined}
      >
        <header className="modal-head">
          <div className="modal-head-copy">
            <h2 id="zone-match-title">按清单勾选</h2>
            <p className="modal-subtitle">
              {scopeLabel} · 清单匹配本地目录缓存，不访问 Cloudflare
            </p>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={requestClose}
            disabled={matching}
            aria-label={
              matching ? "正在匹配清单，暂不能关闭弹窗" : "关闭按清单勾选弹窗"
            }
            title={matching ? "正在匹配清单，暂不能关闭弹窗" : "关闭"}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="modal-body remove-zones-body zone-match-body">
          {result ? renderResult(result) : renderSetup()}
        </div>

        <footer className="modal-actions remove-zones-actions">
          {result ? (
            <>
              <button
                ref={backRef}
                type="button"
                className="button ghost"
                onClick={backToSetup}
                disabled={matching}
                data-zone-match-back
              >
                返回修改
              </button>
              <button
                ref={applyRef}
                type="button"
                className="button primary"
                onClick={apply}
                disabled={uniqueMatched.length === 0 || matching}
                title={
                  uniqueMatched.length === 0
                    ? "没有可勾选的域名"
                    : `勾选 ${uniqueMatched.length} 个域名`
                }
                data-zone-match-apply
              >
                <Check size={15} aria-hidden="true" />
                勾选 {uniqueMatched.length} 个域名
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="button ghost"
                onClick={requestClose}
                disabled={matching}
              >
                取消
              </button>
              <button
                type="button"
                className="button primary"
                onClick={() => void runMatch()}
                disabled={matching}
                aria-busy={matching || undefined}
                data-zone-match-submit
              >
                {matching ? (
                  <Loader2 size={15} className="spin" aria-hidden="true" />
                ) : (
                  <Search size={15} aria-hidden="true" />
                )}
                {matching ? "匹配中…" : "匹配清单"}
              </button>
            </>
          )}
        </footer>
      </div>
    </div>
  );
}
