import { ArrowRight, Layers, ListChecks, Trash2 } from "lucide-react";
import type { ActionMode, DnsRecord } from "../../types";
import { shortName } from "../../shared/names";
import { ACTION_CARDS } from "./actionConfig";

export default function ActionPicker({
  selectedCount,
  selectedRecords,
  zone,
  onPick,
  onBulkContentOpen,
  onBulkDeleteOpen,
  onClearSelection,
}: {
  selectedCount: number;
  selectedRecords: DnsRecord[];
  zone: string;
  onPick: (mode: ActionMode) => void;
  onBulkContentOpen: () => void;
  onBulkDeleteOpen: () => void;
  onClearSelection: () => void;
}) {
  return (
    <div className="action-picker">
      <div className="inspector-intro">
        <span className="eyebrow">CONTEXT</span>
        <h2>{selectedCount > 0 ? "批量操作" : "选择一个动作"}</h2>
        <p>
          {selectedCount > 0
            ? `已选 ${selectedCount} 条用于预填或核对；按域名批量操作仍先预览再执行。`
            : "也可以不选记录，直接对当前域名发起批量操作。"}
        </p>
      </div>

      {selectedCount > 0 ? (
        <section className="selected-records" aria-label="已选记录">
          <div className="selected-records-head">
            <span>
              <ListChecks size={14} aria-hidden="true" />
              已选 {selectedCount} 条
            </span>
            <button
              type="button"
              className="link-button"
              onClick={onClearSelection}
            >
              清除
            </button>
          </div>
          <div className="selected-list">
            {selectedRecords.slice(0, 5).map((record) => (
              <div className="selected-item" key={record.id}>
                <span className="selected-item-name">
                  {shortName(record.name, zone)}
                  <em>{record.type}</em>
                </span>
                <code title={record.content}>{record.content}</code>
              </div>
            ))}
            {selectedRecords.length > 5 && (
              <p className="selected-more">
                另有 {selectedRecords.length - 5} 条已选记录
              </p>
            )}
          </div>
          <div className="selected-record-actions">
            <button
              type="button"
              className="button"
              onClick={onBulkContentOpen}
            >
              <Layers size={15} aria-hidden="true" />
              改选中内容
            </button>
            <button
              type="button"
              className="button danger"
              onClick={onBulkDeleteOpen}
            >
              <Trash2 size={15} aria-hidden="true" />
              删除选中
            </button>
          </div>
          <p className="form-hint">
            直接批量写入，不经过预览任务；按域名批量操作仍走预览。
          </p>
        </section>
      ) : (
        <p className="form-hint">
          在表格中勾选记录可查看已选清单，并预填批量动作。
        </p>
      )}

      <div className="action-list">
        {ACTION_CARDS.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.mode}
              type="button"
              className={`action-card ${card.tone === "danger" ? "danger" : ""}`}
              onClick={() => onPick(card.mode)}
            >
              <span className="action-icon">
                <Icon size={17} aria-hidden="true" />
              </span>
              <span className="action-copy">
                <strong>{card.title}</strong>
                <small>{card.copy}</small>
              </span>
              <ArrowRight size={15} className="action-arrow" aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </div>
  );
}
