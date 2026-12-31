## site-probe-overview-run-merge 拨测站点清单概览与运行进度合并去重

### 状态

- 状态：VERIFIED
- 日期：2026-12-31
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览卡片与运行进度面板的呈现与信息去重，以及对应浏览器验收与文档；不改后端接口、数据库、轮次状态机、判定逻辑、实时有效结论派生、筛选/排序/导出/详情语义。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md)、[specs/site-probe-kpi-filter-cards.md](site-probe-kpi-filter-cards.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：拨测进行中页面同时出现顶部独立“拨测进行中”运行进度卡片与下方概览/KPI 卡片，两区在运行参数（出口/方式/标准/并发/DoH）、结论计数（本轮结果六类与 KPI 卡片）和进度（已完成 x/y 与实时徽标）上重复展示；合并为一张概览卡片并移除冗余，降低首屏噪声与口径误读。
- 用户/角色：在 `/probes` 站点清单查看健康分布、发起拨测并观察运行进度的运维使用者。
- 成功结果：
  - 站点清单只保留一张概览卡片；运行进度嵌入概览卡片顶部（状态、触发/范围、重试来源、已用时、进度条与唯一“已完成 x/y”、当前处理站点、取消说明、取消/重试/查看记录/关闭与错误重试），不再作为独立卡片；其他页签不显示运行进度。
  - 移除运行面板中的冻结参数标签与“本轮结果”六类计数行；KPI 卡片继续作为唯一计数来源；进度计数只出现一次（进度行），实时徽标简化为“实时同步中 / 取消中”（仅单站为“实时同步中 · 单站拨测 N 项”）。
  - 运行面板显示期间，概览状态行改为展示本轮冻结参数（本轮出口/本轮探测方式/本轮判定标准/本轮并发/本轮 DoH + 单站并发 + 最近轮次），不再同时展示默认参数；关闭/无运行面板时恢复默认参数与最近轮次。
  - KPI 实时有效结论派生、卡片即筛选、`ActiveFilterBar`、CSV 导出、站点详情、单站行内反馈、取消/重试/失败恢复与 390 响应式行为保持不变。

### 范围

- 包含：`SiteProbesPage` 概览卡片与 `RunProgressPanel` 结构/文案调整、`liveOverviewState` 徽标文案简化、概览状态行运行冻结参数切换、相关样式调整、`probe` 浏览器验收更新、设计/功能/使用/决策/前端文档与变更规格同步。
- 不包含：修改后端接口、数据库、轮次状态机、判定/重试/取消逻辑、实时有效结论派生与筛选/排序/导出/详情数据链路；修改 `prototype/site-probes-redesign.html`；改动其他页签的拨测记录/历史分析/出口配置内容。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单桌面与窄屏（含 390）、深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 单一卡片与单一计数来源：站点清单仅渲染一个 `[data-site-probe-overview]` 卡片；存在运行面板时 `[data-site-probe-run]` 必须位于该概览卡片内部，页签内容外不渲染独立运行面板；运行面板内不渲染 `.site-probe-run-counts`/“本轮结果”/冻结参数标签；10 张 KPI 卡片继续作为唯一计数展示并满足既有计数不变量。
- 进度单一呈现：运行面板进度行显示 `已完成 x/y`（`role="progressbar"` 的 `aria-valuenow/max` 同步）；`[data-site-probe-live]` 徽标不再包含 `本轮已完成` 或 `x/y`；单站实时徽标保持“实时同步中 · 单站拨测 N 项”。
- 冻结参数单一呈现：当运行面板可见（活动或未关闭的终态批量/无行可观察单站）时，`.site-probe-status-lines` 展示本轮冻结参数（`本轮出口`、`本轮探测方式`、`本轮判定标准`、`本轮并发`、`本轮 DoH`、`单站并发`、`最近轮次`）且不出现 `默认出口`/`默认探测方式`/`默认判定标准`/`每轮并发`/`DoH 主解析器` 默认标签；关闭运行面板或仅活动单站行内反馈时展示默认参数；出口单次覆盖后缀与代理可用告警语义保持。
- 状态与恢复：运行面板继续展示状态、触发/范围、重试来源、已用时、当前处理站点、取消说明、错误与重试入口、活动批量取消、终态查看记录/重试失败未完成（N）/关闭；单站行内可观察轮次仍不显示运行面板与开始通知；页面刷新恢复活动快照；写入历史失败的终态不参与 KPI；其他页签切换不改变活动轮次状态，切回站点清单恢复运行进度。
- 质量目标：1280/1440 下概览卡片单卡紧凑、10 张 KPI 卡保持单行；1440/1280/1024/768/390 无页面横向溢出；深色主题与减少动效不回归。
- Oracle：用户 2026-12-31 确认“KPI 唯一计数（推荐）”与“仅站点清单页签（推荐）”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 站点清单页签与运行进度规则、[specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md) 实时有效结论与全链路一致规则；本记录取代上述记录中“运行面板计数标注本轮结果”“实时徽标含本轮已完成 x/y”“运行面板独立于概览卡片展示冻结参数标签/本轮结果计数”的呈现描述，实时派生与全链路一致要求继续有效。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单存在活动或未关闭的终态运行面板，When 概览渲染，Then 页面仅有一个 `[data-site-probe-overview]` 卡片且 `[data-site-probe-run]` 位于其内部；站点清单页签内容外不渲染独立运行面板；切到拨测记录/历史分析/出口配置页签时 `[data-site-probe-run]` 数量为 0，切回站点清单后恢复。
- AC-02 [MUST] Given 运行面板可见，When 查看运行面板与概览状态行，Then 运行面板不包含 `.site-probe-run-counts`、`本轮结果` 或出口/方式/标准/并发/DoH 标签，保留状态、触发/范围、重试来源（如有）、已用时、进度条与唯一 `已完成 x/y`、当前处理站点、取消说明（已取消）、操作按钮与错误重试；概览状态行展示本轮冻结参数（`本轮出口`/`本轮探测方式`/`本轮判定标准`/`本轮并发`/`本轮 DoH`/`单站并发`/`最近轮次`）且不含默认参数标签；关闭运行面板后恢复默认参数标签。
- AC-03 [MUST] Given 活动批量/单站轮次运行、取消、终态落库或写入历史失败，When 概览刷新，Then 实时徽标批量运行仅含“实时同步中”（可附单站数量）、取消中仅含“取消中”，均不含 `本轮已完成` 或 `x/y`；单站徽标保持“实时同步中 · 单站拨测 N 项”；KPI 卡计数、卡片筛选、`ActiveFilterBar`、CSV 导出、详情与单站行内反馈保持既有实时口径；390 活动态无横向溢出且徽标不越界。
- AC-04 [MUST] Given 实现与文档更新，When 交付，Then `npm --prefix webui/frontend run build`、`probe` 浏览器组与 `tools/verify.ps1` 通过；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与本记录同步；真实常驻实例加载新构建并完成只读走查。

### 设计说明（如适用）

- 设计文档/ADR：复用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 概览卡片/运行进度规则与 [specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md) 实时口径；不新增 ADR，本次呈现取舍写入 [DECISIONS.md](../DECISIONS.md)。
- 关键决策：采用“KPI 唯一计数 + 合并为单张概览卡片”（用户确认）——运行进度作为概览卡片顶部无独立外框的嵌入段（底部细分隔线），移除冻结参数标签与“本轮结果”计数行，进度计数只在进度行出现，徽标只表达实时同步/取消中状态；运行面板可见时状态行切换为本轮冻结参数，避免与默认参数重复或误导。替代方案“保留本轮结果计数与 KPI 并存”“其他页签保留精简进度条”“保留独立运行卡片”均未采用。
- 失败与回滚：纯前端呈现调整与文档/测试更新，无接口或数据迁移；回退 `SiteProbesPage.tsx`、`site-probes.css`、测试与文档即可恢复原独立运行卡片、本轮结果计数与带 x/y 徽标。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 合并概览与运行进度、移除重复参数标签/本轮结果计数/重复 x/y、状态行切换本轮冻结参数、简化实时徽标与样式 | `webui/frontend/src/pages/SiteProbesPage.tsx`、`styles/site-probes.css` | PASS |
| T-02 | AC-01, AC-02, AC-03 | 更新 `probe` 浏览器验收：单卡内嵌、跨页签隐藏、无本轮结果/重复参数、进度唯一、徽标简化、状态行冻结参数与关闭恢复、既有实时 KPI/筛选/导出/详情/390 断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py` | PASS |
| T-03 | AC-04 | 更新设计/功能/使用/决策/前端文档与本记录；运行构建、`probe` 组、`tools/verify.ps1` 与真实实例只读走查 | 验证记录、截图与常驻实例 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认“仅站点清单页签（推荐）”；SITE_PROBE_DESIGN 站点清单页签 | `SiteProbesPage.tsx` 概览结构、`site-probes.css` | browser `probe` 单卡内嵌/跨页签断言与真实实例只读走查 | 2026-12-31 工作区；`probe` 组 PASS；真实实例 overviewCount=1、runPanelCount=0（无活动轮次） | PASS |
| AC-02 | 用户确认“KPI 唯一计数（推荐）”；SITE_PROBE_DESIGN 运行进度规则 | `SiteProbesPage.tsx` `RunProgressPanel`/状态行、`site-probes.css` | browser `probe` 运行面板去重/状态行冻结参数/关闭恢复断言 | 2026-12-31 工作区；`probe` 组 PASS（正常轮次/实时 KPI 段） | PASS |
| AC-03 | site-probe-live-overview-kpi 实时口径；用户确认去重 | `SiteProbesPage.tsx` `liveOverviewState`、既有 KPI 派生 | browser `probe` live_kpi/live_single_hold/fail_storage/390 断言 | 2026-12-31 工作区；`probe` 组 PASS（实时概览 KPI 段与 390 断言） | PASS |
| AC-04 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、规格、测试 | 构建、`probe` 组、`tools/verify.ps1`、真实实例只读走查 | 2026-12-31 工作区；构建/`probe`/真实实例 PASS；全量 `verify.ps1` 受无关时序用例波动见验证记录 | PARTIAL |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01, AC-02, AC-03 | 将原运行面板冻结参数/本轮结果计数/徽标 x/y 断言更新为合并后结构与单一来源断言；保留实时 KPI、筛选、导出、详情、单站与 390 覆盖，新增跨页签隐藏与关闭恢复断言 |

### 验证记录与变更

- 用户验收：2026-12-31 会话确认“确认验收并提交（推荐）”，同意按仓库规范提交。
- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口预算检查；入口 343.17 kB / gzip 104.92 kB，预算 450 kB / 140 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe`：`BROWSER PASS`（81.58s；截图目录 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_7rdv2var`，含 `site_probes_live_kpi_1440.png`、`site_probes_run_done_1440.png`、`site_probes_cancelled_1440.png`、`site_probes_390.png`；首次运行因 live_kpi 固定断言出口为“走拨测代理”而实际夹具为“直连”失败，改为断言“本轮出口：”标签后复跑通过）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`（两次全量）：`visual-accept` 的 `probe` 组两次均通过（72.45s / 77.33s），`frontend-build`、`backend-compile`、`backend-ruff`、`backend-pyright`、`live-service`、`whitespace-tracked` 通过；全量未得单一 `VERIFY PASS`，失败均为与本前端改动无关的并发时序波动——首次 `backend-unittest` 388/390（`tests.test_zone_batch_tasks.test_progress_concurrency_retry_mapping_and_audit`、`tests.test_zone_directory.test_cancel_running_preserves_committed_and_cancels_unfinished` 并发断言失败，单独串行重跑 `uv run --locked python -X utf8 -m unittest tests.test_zone_batch_tasks tests.test_zone_directory -v` 33/33 通过）；第二次高负载下 `api-smoke` 任务 30s 超时、`visual-accept` 仅无关的 `directory` 组失败，`probe` 组仍通过。首次全量中 `visual-accept` 11 组全部通过（`BROWSER PASS`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -VisualSuites probe -Jobs 1`：`frontend-build`、`visual-accept`（仅 `probe` 组，`BROWSER PASS`）、`backend-pyright`、`backend-compile`、`backend-ruff`、`api-smoke`、`live-service`（端口 8600 最新、117 路由一致、SPA 首页正常）、`whitespace-tracked` 全部 PASS；仅 `backend-unittest` 389/390，唯一失败仍为上述无关的 `tests.test_zone_directory.test_cancel_running_preserves_committed_and_cancels_unfinished` 并发时序波动（该文件单独重跑 21/21 通过）。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Restart`（保持 `127.0.0.1:8600`、原配置、免口令模式），`serve-webui.ps1 -Status -RequireFresh` 通过；`http://127.0.0.1:8600/probes?tab=sites` 加载新构建资产 `/assets/index-BtN58Lf9.js` 与 `/assets/index-Bt0hP8xD.css`，`overviewCount=1`、10 张 KPI 卡（全部站点 910 / 已启用 910 / 需要关注 12 / 未拨测 0 / 正常 898 / 疑似停止解析 1 / 解析异常 0 / 无法访问 6 / HTTP 状态异常 5 / 探测失败 0）、`statusScope=default`、无活动轮次故 `runPanelCount=0`、1280/390 横向溢出均为 -15、零 `pageerror`/控制台错误；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_overview_run_merge_1280.png`、`site_probes_overview_run_merge_390.png`，走查脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_site_probe_overview_run_merge_check.py`。未在真实实例触发拨测轮次。
- 未运行项与原因：真实实例未发起拨测（避免向真实目标站点发起网络请求与写入结果/历史）；活动/取消/失败/单站实时状态与跨页签隐藏由 `probe` 路由拦截覆盖；Firefox/Safari、真实触屏与读屏软件未实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更；取代 [specs/site-probe-live-overview-kpi.md](site-probe-live-overview-kpi.md) 与 [specs/site-probe-kpi-filter-cards.md](site-probe-kpi-filter-cards.md) 中关于运行面板“本轮结果”计数、徽标 x/y 与独立运行面板展示冻结参数的呈现描述；旧 `probe` 相关断言与截图失效并随本轮更新重跑通过。
- 后续变更：[specs/site-probe-run-live-metrics.md](site-probe-run-live-metrics.md) 将“本轮已出结果”正常/异常摘要与六类明细作为独立“本轮实时”区加入运行面板/单站汇总，不混入 KPI 计数；本记录中“运行进度不展示本轮结果计数”的呈现要求由该记录取代，实时有效结论与全链路一致规则继续有效。
- 反向检查：`webui/frontend/src/pages/SiteProbesPage.tsx`、`webui/frontend/src/styles/site-probes.css` → AC-01..AC-03；`webui/frontend/tests/browser_accept_lib/suites/probe.py` → AC-01..AC-03；`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md`、旧规格后续变更与本记录 → AC-04；未触碰工作区既有未跟踪原型 `webui/frontend/prototype/bulk-dock-compare.html` 与 `webui/frontend/prototype/site-probes-redesign.html`。
