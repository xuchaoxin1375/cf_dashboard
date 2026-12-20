import { Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import type {
  Attachments,
  ResumeAttachment,
  WhitelistAttachment,
} from "../../types";
import { useUploadResume, useUploadWhitelist } from "../../api/hooks";
import { errorText } from "./helpers";

export default function AttachmentPanel({
  account,
  zone,
  attachments,
  onAttachmentChange,
  onNotify,
}: {
  account: string;
  zone: string;
  attachments: Attachments;
  onAttachmentChange: (
    kind: "whitelist" | "resume",
    value: WhitelistAttachment | ResumeAttachment | null,
  ) => void;
  onNotify: (message: string) => void;
}) {
  const whitelistUpload = useUploadWhitelist();
  const resumeUpload = useUploadResume();
  const whitelistRef = useRef<HTMLInputElement>(null);
  const resumeRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");

  async function uploadWhitelist(file: File) {
    setError("");
    try {
      const data = await whitelistUpload.mutateAsync(file);
      onAttachmentChange("whitelist", {
        path: data.path,
        count: data.count,
        domains: data.domains,
      });
      onNotify(`白名单已解析：${data.count} 个域名`);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function uploadResume(file: File) {
    setError("");
    try {
      const data = await resumeUpload.mutateAsync(file);
      onAttachmentChange("resume", {
        path: data.path,
        rows: data.rows,
        zones: data.zones,
      });
      onNotify(`重跑清单已解析：${data.rows} 行`);
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <Upload size={17} />
        <div>
          <h2>白名单 / 重跑清单</h2>
          <p>上传后附加到下一次预览/执行；不写入账号配置，服务重启后需重传。</p>
        </div>
      </div>
      <div className="drop-row">
        <div className="drop-zone">
          <div>
            <strong>白名单 .txt / .csv</strong>
            <small>
              {attachments.whitelist
                ? `已附加 ${attachments.whitelist.count} 个域名`
                : "每行一个域名/URL，2MB 内"}
            </small>
          </div>
          <div className="drop-actions">
            <input
              ref={whitelistRef}
              type="file"
              accept=".txt,.csv"
              aria-label="上传白名单文件"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) {
                  void uploadWhitelist(file).finally(() => {
                    if (whitelistRef.current) whitelistRef.current.value = "";
                  });
                }
              }}
            />
            {attachments.whitelist && (
              <button
                className="icon-button"
                aria-label="移除白名单"
                onClick={() => onAttachmentChange("whitelist", null)}
              >
                <X size={14} />
              </button>
            )}
          </div>
        </div>
        <div className="drop-zone">
          <div>
            <strong>失败清单 .csv</strong>
            <small>
              {attachments.resume
                ? `已附加 ${attachments.resume.rows} 行 / ${attachments.resume.zones.length} 域名`
                : "account,zone 两列；用于限定重跑范围"}
            </small>
          </div>
          <div className="drop-actions">
            <input
              ref={resumeRef}
              type="file"
              accept=".csv"
              aria-label="上传失败清单 CSV"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) {
                  void uploadResume(file).finally(() => {
                    if (resumeRef.current) resumeRef.current.value = "";
                  });
                }
              }}
            />
            {attachments.resume && (
              <button
                className="icon-button"
                aria-label="移除重跑清单"
                onClick={() => onAttachmentChange("resume", null)}
              >
                <X size={14} />
              </button>
            )}
          </div>
        </div>
      </div>
      <p className="form-hint">
        当前范围 {account || "未选账号"} / {zone || "未选域名"}；白名单会与显式域名取交集，
        重跑清单按账号与域名过滤任务。
      </p>
      {attachments.whitelist && (
        <details className="attachment-detail">
          <summary>查看白名单域名（前 200 个）</summary>
          <div className="chip-row">
            {attachments.whitelist.domains.slice(0, 200).map((item) => (
              <span className="step-chip" key={item}>
                {item}
              </span>
            ))}
          </div>
        </details>
      )}
      {attachments.resume && (
        <details className="attachment-detail">
          <summary>查看重跑域名（前 100 个）</summary>
          <div className="chip-row">
            {attachments.resume.zones.slice(0, 100).map((item) => (
              <span className="step-chip" key={item}>
                {item}
              </span>
            ))}
          </div>
        </details>
      )}
      {error && <div className="error-inline">{error}</div>}
    </section>
  );
}
