## site-probe-kpi-dedupe 拨测站点清单 KPI 去重

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览区与结论筛选标签的呈现及对应浏览器验收/文档；不改后端接口、实时有效结论派生、筛选/排序/导出/详情语义、轮次状态机或数据存储。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：站点清单同一组计数在顶部摘要、9 宫格 KPI 与结论 chips 中重复出现（如站点总数 `910` 出现 4 次），信息层级混乱、首屏噪声大；收敛为单一计数来源，保留 KPI 的即时健康判断与 chips 的快速筛选。
- 用户/角色：在 `/probes` 站点清单查看健康分布、筛选结论并观察拨测实时进度的运维使用者。
- 成功结果：9 宫格 KPI 卡是唯一数字计数来源；顶部不再重复纯文本计数行，结论 chips 只保留标签与筛选态（不带计数）；主按钮“立即拨测全部启用”不带重复数量；拨测实时标识、定时状态与状态说明行保留。

### 范围

- 包含：移除顶部 `site-probe-summary-counts` 纯文本计数行；保留并微调实时状态标识与摘要操作区布局；移除结论 chips 内计数与相关样式；主按钮去除括号数量；更新 `probe` 浏览器验收断言、规格与设计/功能/使用/决策/前端文档同步。
- 不包含：修改 9 宫格 KPI 的指标集合、实时有效结论派生与筛选/排序/导出/详情逻辑；改造 chips 为其他控件；新增/修改后端接口与数据库；改动 `prototype/site-probes-redesign.html`。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单桌面与窄屏（含 390）、深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 计数不变量与单一来源：9 张 KPI 卡片（全部站点/已启用/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/探测失败）继续由 `displayCounts`/`issueCount` 派生并满足既有不变量；页面顶部不再渲染相同数字的纯文本计数行；结论 chips 不再包含数字或 `<strong>`，仅保留标签、色点、`aria-pressed` 与筛选行为；主按钮“立即拨测全部启用”不再带数量。
- 状态与恢复：`liveOverviewState` 实时标识（`data-site-probe-live`、`data-overview-live`）、口径悬停提示、运行面板“本轮结果”、终态不跳变、写入历史失败不计入等语义保持不变；筛选 chips 与“仅看异常”、条件筛选、搜索、导出、详情继续共用同一有效结论。
- 质量目标：概览区在无活动轮次时摘要操作区仍靠右对齐，活动轮次时实时标识与定时/按钮在同一行或窄屏合理换行；9 张 KPI 卡片在 1280/1440 桌面宽度下保持单行紧凑展示（不出现最后一张单独换行）；1440/1280/1024/768/390 无页面横向溢出；深色主题与减少动效不回归；键盘可操作 chips。
- Oracle：用户确认“KPI 卡唯一计数 + chips 纯筛选”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“站点清单页签”、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md) 的实时派生与全链路一致规则（本记录仅取代其中“顶部摘要与 chips 带计数”的呈现取舍）。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单加载完成，When 概览区渲染，Then 9 宫格 KPI 卡片为唯一计数来源（全部站点/已启用/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/探测失败），并在 1280/1440 桌面宽度保持单行紧凑展示；顶部不渲染 `[data-site-probe-summary]`/`.site-probe-summary-counts` 纯文本计数行；主按钮文案为“立即拨测全部启用”且不含括号数量；定时状态行、实时标识与状态说明行仍显示。
- AC-02 [MUST] Given 站点清单存在结论筛选 chips，When 查看或操作，Then 7 个 chips 仅显示纯标签（全部/正常/疑似停止解析/解析异常/无法访问/探测失败/未拨测），不含数字、`<strong>` 或计数文本，保留色点、`aria-pressed` 与点击筛选/切回全部行为；筛选结果与列表、仅看异常、条件筛选叠加语义不变。
- AC-03 [MUST] Given 活动批量或单站轮次运行、取消、终态落库或写入历史失败，When 概览与列表刷新，Then KPI 卡片按既有“最新已知结论”实时更新且终态连续不跳变；实时标识文案与属性、口径提示、390 布局无横向溢出保持；结论 chips 不显示也不跟随数字变化。
- AC-04 [MUST] Given 实现与文档更新，When 交付，Then `probe` 浏览器组、前端构建与 `tools/verify.ps1` 通过；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与相关变更规格同步；真实常驻实例加载新构建并完成只读走查。

### 设计说明（如适用）

- 设计文档/ADR：见上方 Oracle 与 [DECISIONS.md](../DECISIONS.md) 网站拨测概览决策；不新增 ADR，直接记录本次呈现取舍。
- 关键决策与替代方案：保留 9 宫格 KPI 的紧凑卡片作为唯一计数载体（覆盖总览/启用/异常汇总与五种结论，便于一眼判断健康度），将最小卡宽从 100px 调整为 92px 使 9 张卡在 1280/1440 桌面宽度单行展示，结论 chips 继续承担一键筛选但不重复展示数字，顶部只保留实时标识与“定时状态 + 立即拨测全部启用”操作区；替代方案“KPI 卡可点击合并 chips”（交互与测试改动大、需要重构卡片语义）与“保留顶部摘要 + chips 移除 KPI 宫格”（丢失 9 项健康分布概览、视觉变化大）均未采用。失败回滚为恢复顶部计数行、chips 计数与按钮数量，无接口/数据迁移。
- 复用原语：既有 `.site-probe-overview`、`.site-probe-metrics/.site-probe-metric`、`.site-probe-verdict-chip` 与 `site-probe-overview-top` 响应式布局；不新增组件或视觉令牌。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 移除顶部纯文本计数行、chips 计数与按钮括号数量，调整概览顶部布局与样式 | `webui/frontend/src/pages/SiteProbesPage.tsx`、`styles/site-probes.css` | PASS |
| T-02 | AC-01, AC-02, AC-03 | 更新 `probe` 浏览器验收：断言无重复计数行、chips 纯标签无数字、按钮无数量，保留实时 KPI/筛选/无横滚断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py` | PASS |
| T-03 | AC-04 | 更新设计/功能/使用/决策/前端文档与旧规格后续变更，运行构建、`probe` 组、`tools/verify.ps1` 与真实实例只读走查 | 验证记录、截图与常驻实例 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | SITE_PROBE_DESIGN 站点清单页签、用户确认 | `SiteProbesPage.tsx` 概览顶部与 KPI 区、`site-probes.css` | browser `probe` 结构/单行断言与真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-02 | 用户确认、`probe` 结束筛选一致性 | `SiteProbesPage.tsx` `verdictChips` 与 chips JSX、`site-probes.css` | browser `probe` chips 文本/无计数/筛选断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-03 | site-probe-live-overview-kpi 实时口径 | `SiteProbesPage.tsx`、`siteProbeLive.ts`（不改派生） | browser `probe` live_kpi/live_single_hold/fail_storage/390 断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-04 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、规格、测试 | 构建、`probe` 组、`tools/verify.ps1`、真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01, AC-02, AC-03 | 更新去重结构断言与 chips 纯标签断言；将原 chips 计数同步断言改为实时标识 + 无重复计数断言，保留实时 KPI/筛选/导出/详情/390 断言 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 340.18 kB / gzip 103.85 kB，`SiteProbesPage` 123.02 kB / gzip 32.38 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe`：两次运行均 `BROWSER PASS`（首次 43.65s；调整为 92px 最小卡宽并补 1280/1440 单行断言后复跑 43.97s；实时概览 KPI 段 8.39s 通过，含无顶部计数行、chips 纯标签无数字、主按钮无数量、单行 KPI 卡与 390 无横滚）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过，总耗时 98.96s；`backend-unittest` 22 文件 374/374 通过，`frontend-build` 通过，`live-service` 端口 8600 最新、114 个 METHOD/path 路由一致、SPA 首页正常，`visual-accept` 11 组全通过（97.24s），`whitespace-tracked` 通过。
  - 真实常驻实例只读走查：`http://127.0.0.1:8600/probes?tab=sites` 加载新构建资产 `/assets/index-DUTP1txz.js`；`summaryCount=0`（无顶部纯文本计数行），9 张 KPI 卡单行（1280 下 `metricTops=[280]`）且数值为全部站点 910 / 已启用 910 / 需要关注 5 / 未拨测 1 / 正常 904 / 疑似停止解析 0 / 解析异常 0 / 无法访问 5 / 探测失败 0；7 个结论 chips 纯标签（全部/正常/疑似停止解析/解析异常/无法访问/探测失败/未拨测），无 `<strong>`、无数字、保留 `aria-pressed`；主按钮文案“立即拨测全部启用”；1280 与 390 横向溢出均为 -15、390 所有 chips 在视口内，50 行站点正常，零 `pageerror`、零控制台错误。未在真实实例触发拨测轮次。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_kpi_dedupe_1280.png`、`site_probes_kpi_dedupe_overview.png`、`site_probes_kpi_dedupe_390.png`。
- 未运行项与原因：真实实例上未发起拨测（只读走查，避免向真实站点发请求与写入结果/历史）；实时拨测轮次与取消/失败口径由 `probe` 组路由拦截覆盖；Firefox/Safari、真实触屏与读屏软件未实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更；`specs/site-probe-live-overview-kpi.md` 中“顶部摘要与结论 chips 带计数”的呈现描述由本记录取代，其有效结论实时派生与全链路一致要求继续有效；旧 `probe` 中断言顶部摘要数值与 chips 计数的部分已按新去重结构更新并随全量 `verify.ps1` 重跑，旧证据失效。
- 反向检查：全部变更文件可追溯 AC-01 至 AC-04 或文档同步理由；未修改后端接口、数据库、实时结论派生、筛选/排序/导出/详情逻辑；未触碰工作区既有未跟踪原型 `webui/frontend/prototype/site-probes-redesign.html`。
- 后续变更：[specs/site-probe-kpi-filter-cards.md](site-probe-kpi-filter-cards.md) 将独立结论 chips 行改为“概览 KPI 卡片即筛选”并合并两行、结论筛选并入条件单一状态源且复用共享 `ActiveFilterBar`；本记录 AC-02“结论 chips 纯标签无数字”由该记录取代，AC-01 的 KPI 唯一计数与主按钮无数量继续有效。
