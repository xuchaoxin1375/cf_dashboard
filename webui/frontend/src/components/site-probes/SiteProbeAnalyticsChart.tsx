import { useEffect, useRef, useState } from "react";
import { BarChart, LineChart } from "echarts/charts";
import type { BarSeriesOption, LineSeriesOption } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  TooltipComponent,
} from "echarts/components";
import type {
  GridComponentOption,
  TooltipComponentOption,
} from "echarts/components";
import * as echarts from "echarts/core";
import type { ComposeOption } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import type {
  ApiSiteProbeAnalyticsResponse,
  ApiSiteProbeVerdict,
  ApiSiteProbeVerdictCounts,
} from "../../types";
import {
  analyticsCompletedSample,
  analyticsGranularityLabel,
  formatAnalyticsAxisTime,
  formatAnalyticsClock,
  formatAnalyticsDateTime,
  formatAnalyticsPercent,
} from "../../shared/siteProbeAnalytics";
import {
  SITE_PROBE_VERDICT_LABELS,
  siteProbeTriggerLabel,
} from "../../shared/siteProbes";

echarts.use([
  LineChart,
  BarChart,
  GridComponent,
  TooltipComponent,
  AriaComponent,
  CanvasRenderer,
]);

type ChartOption = ComposeOption<
  | LineSeriesOption
  | BarSeriesOption
  | GridComponentOption
  | TooltipComponentOption
>;

export type AnalyticsChartView = "trend" | "composition";

const VERDICT_KEYS: ApiSiteProbeVerdict[] = [
  "ok",
  "suspected_suspended",
  "dns_error",
  "web_unreachable",
  "http_status_error",
  "probe_error",
];

type Palette = Record<
  | "ink"
  | "muted"
  | "line"
  | "surface"
  | "accent"
  | "accentStrong"
  | ApiSiteProbeVerdict,
  string
>;

function readCssVar(styles: CSSStyleDeclaration, name: string, fallback: string) {
  return styles.getPropertyValue(name).trim() || fallback;
}

function readPalette(): Palette {
  const styles = getComputedStyle(document.documentElement);
  return {
    ink: readCssVar(styles, "--ink", "#17202a"),
    muted: readCssVar(styles, "--muted", "#5d6977"),
    line: readCssVar(styles, "--line", "#d7dee5"),
    surface: readCssVar(styles, "--surface", "#ffffff"),
    accent: readCssVar(styles, "--accent", "#0f6e8c"),
    accentStrong: readCssVar(styles, "--accent-strong", "#0a5269"),
    ok: readCssVar(styles, "--success", "#0f7a3d"),
    suspected_suspended: readCssVar(styles, "--danger", "#b42318"),
    dns_error: readCssVar(styles, "--warning", "#946200"),
    web_unreachable: readCssVar(styles, "--accent", "#0f6e8c"),
    http_status_error: readCssVar(styles, "--danger", "#b42318"),
    probe_error: readCssVar(styles, "--muted", "#5d6977"),
  };
}

function escapeHtml(value: unknown): string {
  return String(value).replace(/[&<>"']/g, (char) => {
    if (char === "&") return "&amp;";
    if (char === "<") return "&lt;";
    if (char === ">") return "&gt;";
    if (char === '"') return "&quot;";
    return "&#39;";
  });
}

function tooltipPointIndex(
  params: unknown,
  points: ApiSiteProbeAnalyticsResponse["points"],
): number {
  const first = Array.isArray(params) ? params[0] : params;
  if (!first || typeof first !== "object") return -1;
  const record = first as { dataIndex?: unknown; value?: unknown };
  if (
    typeof record.dataIndex === "number" &&
    Number.isInteger(record.dataIndex) &&
    record.dataIndex >= 0 &&
    record.dataIndex < points.length
  ) {
    return record.dataIndex;
  }
  if (Array.isArray(record.value)) {
    const timestamp = Number(record.value[0]);
    if (Number.isFinite(timestamp)) {
      return points.findIndex(
        (point) => Math.abs(new Date(point.start).getTime() - timestamp) < 1000,
      );
    }
  }
  return -1;
}

function tooltipHeader(
  point: ApiSiteProbeAnalyticsResponse["points"][number],
  data: ApiSiteProbeAnalyticsResponse,
): string {
  const range =
    `${formatAnalyticsDateTime(point.start)} 至 ` +
    formatAnalyticsClock(point.end);
  const title =
    data.granularity === "run"
      ? `${formatAnalyticsDateTime(point.start)} · ${siteProbeTriggerLabel(point.trigger)}`
      : `${range} · ${analyticsGranularityLabel(data.granularity, data.bucket_seconds)}`;
  const sub =
    data.granularity === "run"
      ? `轮次 ${point.run_id}`
      : point.run_count > 0
        ? `桶内 ${point.run_count} 轮`
        : "无拨测轮次";
  return (
    `<div class="site-probe-analytics-tooltip-title">${escapeHtml(title)}</div>` +
    `<div class="site-probe-analytics-tooltip-sub">${escapeHtml(sub)}</div>`
  );
}

function swatchStyle(color: string): string {
  return `background:${escapeHtml(color)}`;
}

function verdictTooltipRows(
  counts: ApiSiteProbeVerdictCounts,
  palette: Palette,
): string {
  return VERDICT_KEYS.map((key) => {
    const label = SITE_PROBE_VERDICT_LABELS[key] ?? key;
    return (
      `<div class="site-probe-analytics-tooltip-row">` +
      `<span class="site-probe-analytics-tooltip-label">` +
      `<i class="site-probe-analytics-swatch" style="${swatchStyle(palette[key])}"></i>` +
      `${escapeHtml(label)}</span>` +
      `<strong>${counts[key]}</strong></div>`
    );
  }).join("");
}

function buildTrendTooltip(
  params: unknown,
  data: ApiSiteProbeAnalyticsResponse,
  palette: Palette,
): string {
  const index = tooltipPointIndex(params, data.points);
  const point = data.points[index];
  if (!point) return "";
  const completed = analyticsCompletedSample(point.counts);
  const availabilityText =
    data.granularity === "bucket" && point.run_count === 0
      ? "无拨测轮次"
      : point.availability === null
        ? "—（无完成样本）"
        : formatAnalyticsPercent(point.availability);
  return (
    `<div class="site-probe-analytics-tooltip">` +
    tooltipHeader(point, data) +
    `<div class="site-probe-analytics-tooltip-row"><span>可用率</span><strong>${escapeHtml(availabilityText)}</strong></div>` +
    `<div class="site-probe-analytics-tooltip-row"><span>正常 / 完成样本</span><strong>${point.counts.ok} / ${completed}</strong></div>` +
    `<div class="site-probe-analytics-tooltip-breakdown">` +
    `站点异常 ${point.site_abnormal}（疑似停止解析 ${point.counts.suspected_suspended} · 解析异常 ${point.counts.dns_error} · 无法访问 ${point.counts.web_unreachable} · HTTP 状态异常 ${point.counts.http_status_error}）` +
    ` · 探测失败 ${point.counts.probe_error}` +
    `</div>` +
    `<div class="site-probe-analytics-tooltip-row"><span>样本量（完成 / 目标）</span><strong>${point.completed} / ${point.total}</strong></div>` +
    `</div>`
  );
}

function buildCompositionTooltip(
  params: unknown,
  data: ApiSiteProbeAnalyticsResponse,
  palette: Palette,
): string {
  const index = tooltipPointIndex(params, data.points);
  const point = data.points[index];
  if (!point) return "";
  return (
    `<div class="site-probe-analytics-tooltip">` +
    tooltipHeader(point, data) +
    verdictTooltipRows(point.counts, palette) +
    `<div class="site-probe-analytics-tooltip-row site-probe-analytics-tooltip-total"><span>合计 / 目标站点</span><strong>${point.completed} / ${point.total}</strong></div>` +
    `</div>`
  );
}

function decalFor(
  key: ApiSiteProbeVerdict,
): Record<string, unknown> | undefined {
  if (key === "suspected_suspended") {
    return {
      symbol: "rect",
      dashArrayX: [1, 0],
      dashArrayY: [2, 4],
      rotation: Math.PI / 4,
      color: "rgba(255,255,255,0.32)",
    };
  }
  if (key === "dns_error") {
    return {
      symbol: "rect",
      dashArrayX: [1, 0],
      dashArrayY: [1, 0],
      rotation: 0,
      color: "rgba(255,255,255,0.34)",
    };
  }
  if (key === "web_unreachable") {
    return {
      symbol: "circle",
      dashArrayX: [1, 0],
      dashArrayY: [2, 3],
      rotation: 0,
      color: "rgba(255,255,255,0.32)",
    };
  }
  if (key === "http_status_error") {
    return {
      symbol: "rect",
      dashArrayX: [0, 2],
      dashArrayY: [1, 0],
      rotation: 0,
      color: "rgba(255,255,255,0.32)",
    };
  }
  if (key === "probe_error") {
    return {
      symbol: "rect",
      dashArrayX: [2, 2],
      dashArrayY: [2, 0],
      rotation: Math.PI / 4,
      color: "rgba(255,255,255,0.32)",
    };
  }
  return undefined;
}

function baseXAxis(
  data: ApiSiteProbeAnalyticsResponse,
  palette: Palette,
  boundaryGap: boolean,
) {
  return {
    type: "time" as const,
    boundaryGap: boundaryGap
      ? (["3%", "3%"] as [string, string])
      : ([0, 0] as [number, number]),
    axisLine: { lineStyle: { color: palette.line } },
    axisTick: { show: false },
    axisLabel: {
      color: palette.muted,
      hideOverlap: true,
      formatter: (value: number) => formatAnalyticsAxisTime(value, data.range),
    },
    splitLine: { show: false },
  };
}

function baseTooltip(palette: Palette) {
  return {
    trigger: "axis" as const,
    confine: true,
    transitionDuration: 0,
    backgroundColor: palette.surface,
    borderColor: palette.line,
    borderWidth: 1,
    padding: 10,
    textStyle: { color: palette.ink, fontSize: 12 },
    extraCssText: "border-radius:8px;box-shadow:var(--shadow-2);",
    axisPointer: {
      type: "line" as const,
      lineStyle: { color: palette.line },
    },
  };
}

function buildOption({
  data,
  view,
  hiddenSeries,
  selectedRunId,
  palette,
  reducedMotion,
}: {
  data: ApiSiteProbeAnalyticsResponse;
  view: AnalyticsChartView;
  hiddenSeries: Record<string, boolean>;
  selectedRunId: string;
  palette: Palette;
  reducedMotion: boolean;
}): ChartOption {
  const base = {
    animation: !reducedMotion,
    animationDuration: reducedMotion ? 0 : 280,
    aria: { enabled: true },
    grid: {
      left: 8,
      right: 28,
      top: 26,
      bottom: 8,
      containLabel: true,
    },
  };
  if (view === "trend") {
    const seriesData = data.points.map((point) => {
      const timestamp = new Date(point.start).getTime();
      const value =
        point.availability === null
          ? null
          : Math.round(point.availability * 1000) / 10;
      const selected =
        data.granularity === "run" &&
        Boolean(selectedRunId) &&
        point.run_id === selectedRunId;
      return {
        value: [timestamp, value],
        runId: data.granularity === "run" ? point.run_id : "",
        ...(selected
          ? {
              symbolSize: 10,
              itemStyle: {
                color: palette.accentStrong,
                borderColor: palette.surface,
                borderWidth: 2,
              },
            }
          : {}),
      };
    });
    const option: ChartOption = {
      ...base,
      xAxis: baseXAxis(data, palette, false),
      yAxis: {
        type: "value",
        min: 0,
        max: 100,
        interval: 25,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: palette.muted,
          formatter: "{value}%",
        },
        splitLine: {
          lineStyle: { color: palette.line, type: "dashed" },
        },
      },
      tooltip: {
        ...baseTooltip(palette),
        formatter: (params: unknown) => buildTrendTooltip(params, data, palette),
      },
      series: [
        {
          name: "站点可用率",
          type: "line",
          data: seriesData,
          smooth: false,
          connectNulls: false,
          showSymbol: data.granularity === "run",
          symbol: "circle",
          symbolSize: 6,
          cursor: data.granularity === "run" ? "pointer" : "default",
          lineStyle: { width: 2, color: palette.accent },
          itemStyle: {
            color: palette.accent,
            borderColor: palette.surface,
            borderWidth: 1,
          },
          emphasis: { focus: "series", scale: 1.4 },
          animation: !reducedMotion,
        },
      ],
    };
    return option;
  }
  const series: BarSeriesOption[] = [];
  for (const key of VERDICT_KEYS) {
    if (hiddenSeries[key]) continue;
    const label = SITE_PROBE_VERDICT_LABELS[key] ?? key;
    const decal = decalFor(key);
    series.push({
      name: label,
      type: "bar",
      stack: "verdict",
      barMaxWidth: data.granularity === "run" ? 18 : 12,
      emphasis: { focus: "series" },
      animation: !reducedMotion,
      itemStyle: {
        color: palette[key],
        ...(decal ? { decal: decal as never } : {}),
      },
      data: data.points.map((point) => [
        new Date(point.start).getTime(),
        point.counts[key],
      ]),
    });
  }
  return {
    ...base,
    xAxis: baseXAxis(data, palette, true),
    yAxis: {
      type: "value",
      min: 0,
      minInterval: 1,
      name: "站点数",
      nameTextStyle: { color: palette.muted, fontSize: 11 },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: palette.muted },
      splitLine: {
        lineStyle: { color: palette.line, type: "dashed" },
      },
    },
    tooltip: {
      ...baseTooltip(palette),
      formatter: (params: unknown) =>
        buildCompositionTooltip(params, data, palette),
    },
    series,
  };
}

export default function SiteProbeAnalyticsChart({
  data,
  view,
  hiddenSeries,
  selectedRunId,
  onSelectRun,
}: {
  data: ApiSiteProbeAnalyticsResponse;
  view: AnalyticsChartView;
  hiddenSeries: Record<string, boolean>;
  selectedRunId: string;
  onSelectRun: (runId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof echarts.init> | null>(null);
  const selectRef = useRef(onSelectRun);
  selectRef.current = onSelectRun;
  const [themeTick, setThemeTick] = useState(0);
  const [motionTick, setMotionTick] = useState(0);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const chart = echarts.init(element, undefined, { renderer: "canvas" });
    chartRef.current = chart;
    chart.on("click", (params: unknown) => {
      if (!params || typeof params !== "object") return;
      const datum = (params as { data?: unknown }).data;
      if (!datum || typeof datum !== "object") return;
      const runId = (datum as { runId?: unknown }).runId;
      if (typeof runId === "string" && runId) selectRef.current(runId);
    });
    const resizeObserver =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            if (!element.isConnected) return;
            const rect = element.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0) chart.resize();
          });
    resizeObserver?.observe(element);
    const themeObserver =
      typeof MutationObserver === "undefined"
        ? null
        : new MutationObserver(() => setThemeTick((value) => value + 1));
    themeObserver?.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "class", "style"],
    });
    const media =
      typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-reduced-motion: reduce)")
        : null;
    const onMotionChange = () => setMotionTick((value) => value + 1);
    media?.addEventListener?.("change", onMotionChange);
    return () => {
      media?.removeEventListener?.("change", onMotionChange);
      resizeObserver?.disconnect();
      themeObserver?.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const palette = readPalette();
    const reducedMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    chart.setOption(
      buildOption({
        data,
        view,
        hiddenSeries,
        selectedRunId,
        palette,
        reducedMotion,
      }),
      { notMerge: true },
    );
  }, [data, view, hiddenSeries, selectedRunId, themeTick, motionTick]);

  const granularityLabel = analyticsGranularityLabel(
    data.granularity,
    data.bucket_seconds,
  );
  const ariaLabel =
    view === "trend"
      ? `总体站点可用率趋势折线图，${granularityLabel}，共 ${data.points.length} 个数据点，区间可用率 ${formatAnalyticsPercent(data.summary.availability)}。`
      : `结论构成堆叠柱图，${granularityLabel}，共 ${data.points.length} 个数据点；可见系列：${VERDICT_KEYS.filter((key) => !hiddenSeries[key]).map((key) => SITE_PROBE_VERDICT_LABELS[key]).join("、") || "无"}。`;

  return (
    <div
      className="site-probe-analytics-chart"
      role="img"
      aria-label={ariaLabel}
      data-analytics-chart={view}
      data-analytics-granularity={data.granularity}
    >
      <div ref={containerRef} className="site-probe-analytics-chart-canvas" />
    </div>
  );
}
