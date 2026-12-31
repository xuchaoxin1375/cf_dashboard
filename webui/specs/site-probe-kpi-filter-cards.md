## site-probe-kpi-filter-cards 拨测概览 KPI 卡片即筛选（合并状态按钮行）

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览区筛选入口与表格内筛选回显/单一状态源；不改后端接口、数据库、实时有效结论派生、排序/导出/详情语义、轮次状态机或数据存储。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[frontend/README.md](../frontend/README.md)、[specs/site-probe-kpi-dedupe.md](site-probe-kpi-dedupe.md)、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md)

### 目标与用户结果

- 目标：拨测站点清单下方独立一行结论筛选按钮（全部/正常/疑似停止解析/解析异常/无法访问/探测失败/未拨测）没有计数，和上方 9 张 KPI 卡片重复表达同一组分类；改为“卡片即筛选”，让计数与筛选入口合一并合并两行。
- 用户/角色：在 `/probes` 站点清单查看健康分布、按结论筛选并观察拨测实时进度的运维使用者。
- 成功结果：9 张 KPI 卡片中“全部站点 / 需要关注 / 未拨测 / 正常 / 疑似停止解析 / 解析异常 / 无法访问 / 探测失败”8 张可直接点击筛选并显示激活态（`aria-pressed`、可见焦点）；“已启用”保持只读统计；独立结论按钮行移除；计数只在 KPI 卡片出现一次；筛选生效时表格面板内显示共享 `ActiveFilterBar`（可移除搜索/仅看异常/条件 chips、`筛选后 x / 全部 y 个站点`、清除全部筛选），表尾显示筛选前总数，空态提供清除全部筛选；结论筛选与条件面板“结论”行为单一状态源。

### 范围

- 包含：概览 KPI 卡片改为可点击筛选按钮与激活样式；移除独立结论 chips 行及相关状态/样式；结论快捷筛选并入条件状态 `verdict`（`unique` 单一条件行），新增 `siteProbeVerdictOfConditions`/`withSiteProbeVerdictCondition` 辅助；表格面板内复用共享 `ActiveFilterBar`（搜索/仅看异常/条件层 chips）与统一清除；表尾 `（筛选前 y 条）` 文案；筛选空态按钮改为“清除全部筛选”；更新 `probe` 浏览器验收断言、规格及设计/功能/使用/决策/前端文档。
- 不包含：修改 9 张 KPI 指标集合与数量、“已启用”不增加筛选；改造后端接口与数据库；改造 `仅看异常` 复选框为条件字段；新增/修改导出字段、详情弹窗、轮次状态机；改动 `prototype/site-probes-redesign.html`。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单桌面与窄屏（含 390）、深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 单一计数来源：9 张 KPI 卡片继续是唯一计数展示（无顶部纯文本计数行、主按钮“立即拨测全部启用”不带数量、无独立结论按钮行）；KPI 卡计数由 `displayCounts` 派生并满足既有不变量，点击筛选不发额外请求。
- 单一状态源：结论筛选只保存在条件状态的原生 `verdict` 条件（操作符 `equals`，值 `ok/suspected_suspended/dns_error/web_unreachable/probe_error/untested`，字段 `unique` 只保留一条）；概览结论卡片、条件面板“结论”行、表内条件 chip 读写同一条件；不再维护独立 `verdictFilter` 状态或“快捷结论筛选与结论条件重叠”提示；“需要关注”卡片与工具栏“仅看异常”复选框共用 `onlyIssues` 状态并同步激活/勾选。
- 筛选回显与操作：任意筛选生效且站点非空时，表格面板内显示共享 `ActiveFilterBar`（`data-active-filter-bar`）：搜索/仅看异常为可移除 chip，结论与其他条件为可编辑/可移除条件 chip，摘要 `筛选后 x / 全部 y 个站点`，提供“清除全部筛选”；单 chip 移除只清对应层（搜索/仅看异常/对应条件）；统一清除清空搜索、仅看异常与全部条件并回第 1 页，不清空已选集合、不重置排序；“需要关注”卡片再次点击关闭仅看异常，点击结论卡片设置该结论并关闭仅看异常，点击“全部站点”清除结论条件与仅看异常。
- 状态与数据不变量：保持“站点最新已知结论”实时派生与全链路一致（筛选/仅看异常/条件/导出/详情共用有效结论；等待/进行中/未完成保留上次落库结论；写入历史失败的终态不计入）；筛选、排序、分页不清空已选集合。
- 质量目标：1280/1440 桌面宽度 9 张 KPI 卡保持单行；1440/1280/1024/768/390 无页面横向溢出；卡片可键盘聚焦/触发并有可见焦点；深色主题与减少动效不回归。
- Oracle：用户 2026-12-29 确认“卡片即筛选，合并两行”；[TABLE_DESIGN.md](../TABLE_DESIGN.md)“条件筛选”“生效筛选与单一状态源”及筛选一致性约束、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“站点清单页签”、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md) 实时派生与全链路一致规则；本记录取代 [specs/site-probe-kpi-dedupe.md](site-probe-kpi-dedupe.md) AC-02 的“结论 chips 纯标签无数字”呈现（KPI 唯一计数与主按钮无数量继续有效）。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单加载完成，When 概览区渲染，Then 9 张 KPI 卡片仍单行（1280 及以上）并作为唯一计数来源；其中全部站点/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/探测失败 8 张为 `button[data-site-probe-metric]` 筛选按钮，带 `aria-pressed` 与可见激活态，已启用保持只读 `div`；页面不渲染 `[data-verdict-chip]`/`.site-probe-verdict-chips` 独立状态按钮行，主按钮仍为“立即拨测全部启用”且无数量。
- AC-02 [MUST] Given 站点清单存在多种结论，When 点击概览结论卡、需要关注卡、全部站点卡或工具栏“仅看异常”复选框、或在条件面板编辑/移除/清除“结论”条件行，Then 上述入口读写同一结论/状态：结论卡与条件面板原生“结论/等于/值”行同步、条件面板只允许一条结论行且无重叠提示；需要关注卡与仅看异常复选框 `aria-pressed`/`checked` 同步；点击结论卡关闭仅看异常并替换结论条件，点击需要关注关闭结论条件并切换仅看异常，点击全部站点清除结论条件与仅看异常；列表结果、活跃态与计数一致且不发额外请求。
- AC-03 [MUST] Given 任意筛选生效（搜索/仅看异常/结论条件/其他条件）且站点非空，When 表格面板渲染，Then 工具栏下方显示共享 `ActiveFilterBar`：按层列出可移除 chip（搜索、仅看异常、条件 chip 含结论条件）、`筛选后 x / 全部 y 个站点` 与“清除全部筛选”；结果等于全量时仍显示，无筛选时不渲染；单 chip 移除只清对应层，统一清除清空搜索/仅看异常/全部条件并回第 1 页且不清空已选集合；表尾在筛选时显示 `第 a–b 条，共 x 条（筛选前 y 条）`，未筛选不显示括号；筛选 0 结果空态提供“清除全部筛选”按钮并恢复全量。
- AC-04 [MUST] Given 活动批量/单站轮次运行、取消、终态落库或写入历史失败，When 概览与列表刷新，Then KPI 卡计数按既有“最新已知结论”实时更新且终态连续不跳变，卡片筛选/仅看异常/条件筛选/导出的结果继续使用同一有效结论；实时标识、运行面板“本轮结果”与写入历史失败不计入语义保持不变。
- AC-05 [MUST] Given 实现与文档更新，When 交付，Then `probe` 浏览器组（含 1440/1280/1024/768/390 无页面横滚、深色/减少动效既有覆盖）与前端构建通过，`tools/verify.ps1` 全量通过；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`TABLE_DESIGN.md`、`frontend/README.md` 与变更规格同步；真实常驻实例加载新构建并完成只读走查。

### 设计说明（如适用）

- 设计文档/ADR：复用 [TABLE_DESIGN.md](../TABLE_DESIGN.md) 已落地的“卡片即筛选 + 条件单一状态源 + 共享 `ActiveFilterBar`”模式（参考 `ZonesPage.tsx` 概览状态卡与 `.zones-kpi-card.is-filter`）以及现有拨测概览 KPI 结构；不新增 ADR，记录本次呈现取舍。
- 关键决策与替代方案：采用“卡片即筛选，合并两行”（用户确认）——8 张 KPI 卡直接作为筛选入口、结论存入条件状态单一源、复用共享 `ActiveFilterBar`；替代方案“计数回到按钮、KPI 只留汇总”与“仅计数加回按钮”均未采用（前者丢失彩色结论卡概览，后者恢复相邻两行重复计数且违背去重目标）。回滚为恢复独立结论 chips 行与独立 `verdictFilter` 状态，无接口/数据迁移。
- 复用原语：`.site-probe-metric`/`.site-probe-metrics` 既有 KPI 视觉、共享 `ActiveFilterBar`、`FilterConditionChips`、`normalizeFilterConditionState`、`FilterConditionsPanel` 原生条件行与 `unique` 字段约束、`Error`/空态共享样式；不新增组件或视觉令牌。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 结论字段 `unique` 与 `siteProbeFilterSpec` 单一状态辅助；KPI 卡片改按钮筛选、移除独立 chips、接入 `ActiveFilterBar`/空态/表尾文案与样式 | `webui/frontend/src/shared/siteProbeFilterSpec.ts`、`SiteProbesPage.tsx`、`styles/site-probes.css` | PASS |
| T-02 | AC-01..AC-04 | 更新 `probe` 浏览器验收：KPI 卡片集合/只读已启用/无独立 chips、卡片-条件面板-回显条同步、仅看异常卡片/复选框同步、清除/空态/表尾与实时筛选断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py` | PASS |
| T-03 | AC-05 | 文档正本与旧规格后续变更同步；运行构建、`probe` 组、`tools/verify.ps1` 与真实实例只读走查截图 | 验证记录、截图与常驻实例 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN 筛选一致性、用户确认 | `SiteProbesPage.tsx` 概览 KPI 区、`site-probes.css` | browser `probe` 结构/卡片筛选/1280 单行断言与真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS；真实实例 8 按钮 + 已启用只读 + 无独立 chips + 1280 单行 | PASS |
| AC-02 | SITE_PROBE_DESIGN 站点清单、TABLE_DESIGN 条件筛选单一状态源 | `siteProbeFilterSpec.ts`、`SiteProbesPage.tsx` 卡片处理与条件面板接线 | browser `probe` 卡片/条件行/仅看异常/条件 chip 同步断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-03 | TABLE_DESIGN 生效筛选与单一状态源 | `SiteProbesPage.tsx` ActiveFilterBar/空态/表尾 | browser `probe` 回显条/移除/清除/空态/表尾断言 | 2026-12-29 工作区；verify 9/9 PASS；真实实例回显条/表尾只读走查 | PASS |
| AC-04 | site-probe-live-overview-kpi 实时口径 | `SiteProbesPage.tsx`、`siteProbeLive.ts`（不改派生） | browser `probe` live_kpi/live_single_hold/fail_storage/导出/详情断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-05 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、规格、测试 | 构建、`probe` 组、`tools/verify.ps1`、真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-04 | 将原结论 chips 选择器/纯标签断言替换为 KPI 卡片筛选、单一状态源、ActiveFilterBar 与空态/表尾断言；保留实时 KPI、导出、详情、390 与无横滚覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 340.18 kB / gzip 103.85 kB，`SiteProbesPage` 123.84 kB / gzip 32.57 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe`：`BROWSER PASS`（44.33s；覆盖 KPI 卡片即筛选/唯一计数/已启用只读/无独立按钮行、卡片-条件面板-表内回显单一结论源、需要关注卡片与仅看异常复选框同步、ActiveFilterBar 单层移除/清除全部/空态/表尾筛选前计数、实时有效结论一致与 1440/1280/1024/768/390 无横滚）。迭代中修正新增“仅看异常”筛选 chip 的 `aria-label` 与复选框标签重名导致的测试定位问题；一次复跑出现页签切换等待超时，原样重跑通过，最终全量 `verify.ps1` 中 `probe` 再次通过。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过，总耗时 90.70s；`backend-unittest` 22 文件 374/374 通过，`frontend-build` 通过，`backend-compile`/`backend-ruff`/`backend-pyright`/`api-smoke`/`live-service`（端口 8600 最新、114 个 METHOD/path 路由一致、SPA 首页正常）/`visual-accept`（11 组全通过，88.98s）/`whitespace-tracked` 通过。
  - 真实常驻实例只读走查：`http://127.0.0.1:8600/probes?tab=sites` 加载新构建资产 `/assets/index-BtBSNubG.js` 与 `/assets/SiteProbesPage-9G8oT7to.js`；9 张 KPI 卡单行（1280 下 `tops=[280]`），8 张为 `button[data-site-probe-metric]`（全部站点/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/探测失败）、已启用为只读 `DIV`、`[data-verdict-chip]`/`.site-probe-verdict-chips` 计数为 0、主按钮“立即拨测全部启用”；初始数值 全部站点 910 / 已启用 910 / 需要关注 5 / 未拨测 1 / 正常 904 / 疑似停止解析 0 / 解析异常 0 / 无法访问 5 / 探测失败 0，仅“全部站点”`aria-pressed=true`；点击“正常”后 `aria-pressed` 切换、生效筛选条显示 `已筛选 / 结论 等于 正常 / 筛选后 904 / 全部 910 个站点 / 清除全部筛选`、条件筛选触发计数 1、表尾显示 `第 1–50 条，共 904 条（筛选前 910 条）`；移除该条件 chip 后回显条消失且“全部站点”恢复激活；点击“需要关注”后回显条显示 `仅看异常`、`筛选后 5 / 全部 910 个站点`，工具栏复选框同步勾选；390 视口 `scrollWidth - innerWidth = -15`、9 张卡片均在视口内；零 `pageerror`、零控制台错误。未触发任何真实拨测轮次或写入操作；服务保持原进程运行、绑定 127.0.0.1:8600 与免口令模式未变。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_kpi_filter_cards_1280.png`、`site_probes_kpi_filter_cards_filtered_1280.png`、`site_probes_kpi_filter_cards_390.png`；走查脚本：`C:/Users/Administrator/AppData/Local/Temp/opencode/real_site_probe_kpi_filter_check.py`。
- 未运行项与原因：真实实例上未发起拨测轮次（只读走查，避免向真实站点发请求与写入结果/历史）；活动轮次实时筛选、取消与写入历史失败口径由 `probe` 组路由拦截覆盖；Firefox/Safari、真实触屏与读屏软件未实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更；取代 [site-probe-kpi-dedupe.md](site-probe-kpi-dedupe.md) AC-02 的“结论 chips 纯标签无数字”呈现，其 AC-01 KPI 唯一计数与主按钮无数量继续有效；旧 `probe` 中 `[data-verdict-chip]` 选择器/纯标签断言与旧概览截图失效并已更新重跑；未修改后端接口、数据库、实时结论派生、CSV 字段、轮次状态机或门禁配置。
- 反向检查：`webui/frontend/src/shared/siteProbeFilterSpec.ts`、`webui/frontend/src/pages/SiteProbesPage.tsx`、`webui/frontend/src/styles/site-probes.css` → AC-01..AC-04；`webui/frontend/tests/browser_accept_lib/suites/probe.py` → AC-01..AC-04；文档正本（`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`TABLE_DESIGN.md`、`webui/frontend/README.md`）、旧规格后续变更与本记录 → AC-05；未触碰工作区既有未跟踪原型 `webui/frontend/prototype/site-probes-redesign.html`。
- 后续变更：[specs/site-probe-overview-run-merge.md](site-probe-overview-run-merge.md) 合并站点清单概览卡片与运行进度并移除重复的运行参数标签、“本轮结果”计数与徽标 x/y；本记录 AC-04 中“运行面板‘本轮结果’语义保持不变”由该记录取代，KPI 唯一计数与实时全链路一致继续有效。
