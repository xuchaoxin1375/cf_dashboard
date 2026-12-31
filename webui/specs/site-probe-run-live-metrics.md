## site-probe-run-live-metrics 拨测站点清单分离“最近结论”与“本轮实时进度”

### 状态

- 状态：DONE
- 日期：2026-12-31
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览 KPI 口径标注、内嵌运行面板与单站汇总的实时指标展示、站点行状态悬浮说明及对应浏览器验收/文档；不改后端接口、数据库、轮次状态机、判定逻辑、实时有效结论派生、筛选/排序/导出/详情语义。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md)、[specs/site-probe-overview-run-merge.md](site-probe-overview-run-merge.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：解决拨测进行中“站点最近结论 KPI 看起来不动、没有等待拨测数量位置、本轮进度与历史结论混在一起”的歧义：将“站点最近结论（稳定健康清单，筛选口径）”与“本轮拨测实时进度/本轮结果”明确分开呈现，统一状态词与说明。
- 用户/角色：在 `/probes` 站点清单查看健康分布、发起批量/单站拨测并在运行中观察进度的运维使用者。
- 成功结果：
  - KPI 区明确标注为“站点最近结论”，说明“按最近一次已完成结果统计；本轮未完成站点沿用上次结论”，保留 10 张卡片、筛选与计数不变量；不再让用户误以为这组数字应当随本轮逐项完成而必然变化。
  - 批量运行面板新增独立“本轮实时”区：显示等待拨测（pending）、正在拨测（running）、未完成（cancelled，终态显示）数量，并以“本轮已出结果：正常 a · 异常 b”为摘要，展开或悬停查看六类结论明细；数值随 1 秒快照更新，进度条仍保留唯一“已完成 x/y”。
  - 活动单站轮次在概览区新增“单站拨测实时（N 项）”汇总条，显示等待拨测/正在拨测/已完成、本轮已出结果摘要与六类明细；无活动单站时消失，仍不显示页面运行面板。
  - 站点行状态为等待拨测中/正在拨测/未完成时，状态胶囊悬浮说明补充“上次结论：X（仍计入‘站点最近结论’）”；无历史结论时说明“尚无历史结论（仍计入‘未拨测’）”。
  - 状态词统一：`未拨测`（从未有结果）、`等待拨测`（本轮排队）、`正在拨测`、`未完成`（本轮取消/中断）、`最近结论`（正常/异常等）分属不同口径，互不替代。

### 范围

- 包含：`SiteProbesPage.tsx` 概览 KPI 口径标注、内嵌运行面板实时区、活动单站汇总条、站点行状态胶囊 title 悬浮说明；新增共享实时汇总组件与派生函数；`site-probes.css` 紧凑样式与 390 响应式、减少动效；`probe` 浏览器验收与文档正本同步。
- 不包含：不修改后端接口/数据库/轮次状态机/判定逻辑；不改变 KPI 实时有效结论派生、筛选/排序/导出/站点详情/历史分析口径；不把等待/正在/未完成并入 KPI 计数；不新增本轮状态筛选（后续需要时另立变更）；不修改未跟踪原型文件。
- 后续阶段：如用户需要“点击本轮等待拨测/正在拨测筛出站点”，另行变更条件筛选与 `ActiveFilterBar`，本次不实现。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单桌面与窄屏（含 390）、深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 最近结论口径：KPI 仍由 `displaySites`（最新已知结论，活动轮次已完成项覆盖旧结论，等待/正在/未完成保留落库结论或未拨测）派生，10 张卡片与筛选、计数不变量保持既有规则；页面仅在 KPI 上方增加可见口径标题/说明与属性 `data-site-probe-kpi-head`。
- 本轮实时口径：运行面板/单站汇总分别由各自 `RunSnapshot.items` 派生：`pending` 计数等待拨测，`running` 计数正在拨测，`cancelled` 计数未完成，`done` 计数已完成并按结果结论计入六类；六类顺序固定为正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败；摘要“正常”仅 `ok`，“异常”为其余五类之和；读取失败写入历史失败的 `failed` 快照不参与 KPI 既有规则（运行面板仍按快照展示本轮结果，不写回 KPI）。
- 展示互斥与去重：KPI 区不新增待拨测卡片、不把等待/正在/未完成计入 10 张卡片；批量运行面板进度条旁仍只有唯一“已完成 x/y”；实时区不重复“已完成 x/y”，仅提供阶段计数与“本轮已出结果”摘要/六类明细；单站汇总条独立于批量运行面板。
- 交互与可访问性：六类明细使用原生 `<details>/<summary>` 可键盘展开/收起，并设置完整六类计数的 `title` 悬浮说明；等待/正在/未完成状态词与站点行/运行面板/文档一致；减少动效下不依赖动画传达状态；390 无页面级横向溢出。
- Oracle：用户 2026-12-31 确认“分开设计（推荐）+ 摘要与六类明细（推荐）+ 概览区完整方案（推荐）”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 的 KPI 实时结论与运行进度规则；[API_CONTRACT.md](../API_CONTRACT.md) `RunSnapshot.items` / `RunItemView` 既有字段。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单加载完成，When 概览区渲染，Then KPI 区显示“站点最近结论”标题与“按最近一次已完成结果统计；本轮未完成站点沿用上次结论”说明（`[data-site-probe-kpi-head]`），仍为 10 张 KPI 卡片与既有 9 张可筛选卡，计数不变量与实时有效结论派生不变，且不新增待拨测 KPI 卡。
- AC-02 [MUST] Given 活动批量轮次运行中，When 概览轮询到快照，Then 运行面板内 `[data-site-probe-run-live="batch"]` 显示等待拨测数、正在拨测数与“本轮已出结果：正常 a / 异常 b”摘要，展开明细或读取 `title` 可得到六类结论计数；数值与 `RunSnapshot.items` 一致并随轮询变化；进度条仍只有一处“已完成 x/y”；取消后显示未完成数量与已完成结果，关闭/终态行为保持。
- AC-03 [MUST] Given 活动单站轮次（含并行单站），When 概览刷新，Then 概览区渲染 `[data-site-probe-single-live]` 单站汇总条，显示单站数量、等待拨测、正在拨测、已完成 x/y、“本轮已出结果”摘要与六类明细；不显示页面运行面板；所有单站结束后汇总条与实时徽标一起消失且 KPI 不跳变。
- AC-04 [MUST] Given 站点在活动轮次中处于等待拨测/正在拨测/未完成，When 查看或悬停站点状态胶囊，Then 状态文案与动画保持，`title` 含“上次结论：X（仍计入‘站点最近结论’）”或“尚无历史结论（仍计入‘未拨测’）”；筛选/导出/详情仍使用同一份有效结论。
- AC-05 [MUST] Given 上方实现与文档同步，When 交付，Then `npm --prefix webui/frontend run build`、`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe`、`tools/verify.ps1` 通过；390 无页面横向溢出、深色与减少动效不回归；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与本记录同步；真实常驻实例加载新构建并完成只读走查。

### 设计说明

- 设计文档/ADR：复用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 站点清单概览规则与实时有效结论派生；不新增 ADR，本次取舍写入 [DECISIONS.md](../DECISIONS.md)。
- 关键决策：采用“两套口径分开呈现”（用户确认）——KPI 保持站点最近结论并加口径标注；本轮等待/正在/未完成与本轮结论集中放在运行面板/单站汇总的“本轮实时”区；六类明细用摘要加原生 `<details>` 展开，避免把待拨测塞入 KPI 造成重叠计数与筛选歧义。
- 替代方案与取舍：活动期间 KPI 改按本轮状态桶（开始/取消时数字大幅跳动，与历史筛选口径冲突）；KPI 新增第 11 张“待拨测”卡（与结论卡重叠、破坏 `总数=未拨测+六类` 不变量）；只在 tooltip 解释当前口径（无法看到待拨测数量变化）——均未采用。
- 失败与回滚：纯前端展示与派生，无接口/数据/持久化变更；回退新增组件、`siteProbeLive.ts` 汇总函数、`SiteProbesPage.tsx`/样式/测试与文档即可恢复原呈现。概览读取失败沿用上次数据与现有错误提示；实时汇总只读快照，不写回 KPI/历史。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-04 | 新增实时汇总派生/组件、KPI 口径标注、运行面板与单站实时区、行状态上次结论说明与样式 | `webui/frontend/src/shared/siteProbeLive.ts`、`components/site-probes/SiteProbeRunLiveMetrics.tsx`、`pages/SiteProbesPage.tsx`、`styles/site-probes.css` | PASS |
| T-02 | AC-01..AC-05 | 更新 `probe` 浏览器验收：KPI 口径标题、批量/单站实时区、六类展开与 title、等待/正在/取消数量、行状态上次结论、390 无溢出；保留既有实时 KPI/筛选/导出/详情断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py` | PASS |
| T-03 | AC-05 | 构建、`probe` 组、`tools/verify.ps1`、真实常驻实例只读走查；同步设计/功能/使用/决策/前端文档 | 验证记录 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认分开设计；SITE_PROBE_DESIGN KPI 规则 | `SiteProbesPage.tsx` KPI head、`site-probes.css` | `probe` 概览 KPI 段断言 | 当前工作区 | PASS |
| AC-02 | 用户确认摘要+六类明细；`RunSnapshot.items` | `siteProbeLive.ts` 汇总、`SiteProbeRunLiveMetrics.tsx`、`RunProgressPanel` | `probe` 批量 live_kpi 段与取消/失败态断言 | 当前工作区 | PASS |
| AC-03 | 用户确认概览区完整方案；单站通道契约 | `SiteProbesPage.tsx` 单站汇总条、`SiteProbeRunLiveMetrics.tsx` | `probe` 单站 live_single_hold 段断言 | 当前工作区 | PASS |
| AC-04 | 用户确认行内提示；`displaySites` 口径 | `SiteProbesPage.tsx` `resolveSiteRowStatus`/`siteRowView` | `probe` 活动行状态 title 断言与既有状态动画断言 | 当前工作区 | PASS |
| AC-05 | SPEC_WORKFLOW 与项目验证门禁 | 文档正本、测试、规格 | 构建、`probe`、`verify.ps1`、常驻实例只读走查 | 当前工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-04 | 将“运行面板不展示本轮结果”等旧呈现断言更新为分离口径断言，新增 KPI 口径、批量/单站实时区、六类明细、取消/失败数量与行状态 title 覆盖；保留既有 KPI 实时派生、筛选/导出/详情与响应式断言 |

### 验证记录与变更

- 用户验收：2026-12-31 会话确认“分开设计（推荐）”“摘要 + 六类明细（推荐）”“概览区完整方案（推荐）”；讨论简化提议时确认“保持已确认的分开设计”，批量与单站活动轮次均保留本轮实时汇总。用户验收通过并要求提交。
- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b`、Vite 构建与入口预算检查；入口 343.17 kB / gzip 105.83 kB，预算 450 kB / 140 kB；产物 `index-ypDEzbrd.js`、`index-CE4wPoMA.css`、`SiteProbesPage-D3-3is3v.js`）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe`：`BROWSER PASS`（98.55s；批量/单站实时区、六类明细展开与 title、取消/写入失败、行状态 title 与 390 无溢出断言通过；截图目录 `C:/Users/ADMINI~1/AppData/Local/Temp/cf_ui_accept_pvn3pbof`，含 `site_probes_live_kpi_1440.png`、`site_probes_run_done_1440.png`、`site_probes_390.png`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过；`backend-unittest` 390/390、`frontend-build`、`visual-accept` 全部 12 组含 `probe` 组 97.79s、`api-smoke`、`live-service`、`backend-ruff`/`pyright`、`whitespace-tracked`）。
  - 真实常驻实例：`serve-webui.ps1 -Status -RequireFresh` 通过（PID 836，`127.0.0.1:8600`，配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`，免口令、仅本机，版本 20260929）；只读 Playwright 走查 `http://127.0.0.1:8600/probes` 加载新构建资产 `/assets/index-ypDEzbrd.js` 与 `/assets/index-CE4wPoMA.css`，KPI 上方显示“站点最近结论 按最近一次已完成结果统计；本轮未完成站点沿用上次结论”、10 张 KPI 卡片（全部站点 910 / 已启用 910 / 需要关注 12 / 未拨测 0 / 正常 898 / 疑似停止解析 1 / 解析异常 0 / 无法访问 5 / HTTP 状态异常 6 / 探测失败 0）、无活动轮次故运行面板与单站汇总条数量为 0、1280/390 横向溢出均为 -15、零 `pageerror`/控制台错误；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_run_live_metrics_1280.png`、`site_probes_run_live_metrics_390.png`，脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_site_probe_run_live_metrics_check.py`。未在真实实例触发拨测。
- 未运行项与原因：真实实例未发起拨测（避免向真实站点发网络请求与写结果/历史）；活动/取消/失败/单站实时态由 `probe` 路由拦截覆盖；Firefox/Safari、真实触屏与读屏软件未实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本记录取代 `specs/site-probe-overview-run-merge.md` 中“运行进度不展示本轮结果计数”的呈现要求与该记录对应的旧浏览器断言；KPI 实时有效结论与全链路一致规则继续有效。旧 `probe` 组截图与断言在本轮重跑后更新。
- 反向检查：`webui/frontend/src/shared/siteProbeLive.ts`、`webui/frontend/src/components/site-probes/SiteProbeRunLiveMetrics.tsx`、`webui/frontend/src/pages/SiteProbesPage.tsx`、`webui/frontend/src/styles/site-probes.css` → AC-01..AC-04；`webui/frontend/tests/browser_accept_lib/suites/probe.py` → AC-01..AC-05；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md`、`specs/site-probe-overview-run-merge.md` 后续变更、本记录 → AC-05；未触碰工作区既有未跟踪原型 `webui/frontend/prototype/bulk-dock-compare.html` 与 `webui/frontend/prototype/site-probes-redesign.html`。
