import { Gauge } from "lucide-react";
import type { RuntimeSettings } from "../../types";
import { useMeta } from "../../api/hooks";

export default function RuntimePanel({
  runtime,
  onRuntimeChange,
}: {
  runtime: RuntimeSettings;
  onRuntimeChange: (settings: RuntimeSettings) => void;
}) {
  const meta = useMeta();
  const presets = meta.data?.speed_presets ?? {};
  const preset = presets[runtime.speed] ?? {};
  return (
    <section className="panel">
      <div className="panel-head">
        <Gauge size={17} />
        <div>
          <h2>运行参数</h2>
          <p>保存在本机浏览器；速度档位与重试次数也用于跨账号扫描。</p>
        </div>
      </div>
      <div className="form-grid">
        <label className="field">
          <span className="field-label">速度档位</span>
          <select
            value={runtime.speed}
            onChange={(event) =>
              onRuntimeChange({ ...runtime, speed: event.target.value })
            }
          >
            {Object.keys(presets).length ? (
              Object.keys(presets).map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))
            ) : (
              <option value="eco">eco</option>
            )}
          </select>
        </label>
        <label className="field">
          <span className="field-label">限速范围</span>
          <select
            value={runtime.scope}
            onChange={(event) =>
              onRuntimeChange({ ...runtime, scope: event.target.value })
            }
          >
            <option value="account">账号内限速</option>
            <option value="global">全局限速</option>
          </select>
        </label>
        <label className="field">
          <span className="field-label">最大重试</span>
          <input
            type="number"
            min={0}
            value={runtime.maxRetries}
            onChange={(event) =>
              onRuntimeChange({
                ...runtime,
                maxRetries: Math.max(0, Number(event.target.value) || 0),
              })
            }
          />
        </label>
      </div>
      <p className="form-hint">
        {Object.keys(preset).length
          ? `workers=${preset.workers ?? "—"} · account_workers=${preset.account_workers ?? "—"} · interval=${preset.request_interval ?? "—"}s`
          : "档位参数由后端 meta 提供。"}
      </p>
    </section>
  );
}
