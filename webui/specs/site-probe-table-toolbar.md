## site-probe-table-toolbar 网站拨测表格工具栏整洁与计数单一来源

### 状态

- 状态：VERIFIED（自动化验证、全量门禁相称步骤、真实实例只读走查与用户界面验收均已完成）
- 日期：2026-12-30
- 风险/等级：T1 / L1；理由与影响面：网站拨测工作区表头工具栏的局部视觉与交互整理、共享视图切换控件的字号/高度一致性与 site-probe/table 设计规范与 skills 真源同步；不涉及接口契约、持久化数据、权限或真实 Cloudflare 写入。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、`admin-console-design/references/tables.md`、`frontend-design/references/interaction.md`、`frontend-qa/references/catalog.md`

### 目标与用户结果

- 目标：消除网站拨测表格面板头部因搜索字段可见标签独占一行、工具栏重复计数小字和控件字号不统一造成的杂乱；结果计数由表尾与生效筛选条统一承担，并把这些约束回写项目规范与 skills 真源，避免后续再次出现。
- 用户/角色：在 `/probes` 查看站点清单、拨测记录与历史分析的操作者。
- 成功结果：表头工具栏单行齐平；搜索框不另起可见标签行，保留可访问名、placeholder 与清空按钮；工具栏不再显示 `显示 x/y`、`共 N 条记录`、`共 N 轮` 等与表尾重复的小字；工具栏控件同高 32px、同字号 12px、垂直居中；表尾与 `ActiveFilterBar` 的计数/筛选回显继续完整可用。

### 范围

- 包含：`/probes` 站点清单表头工具栏、拨测记录表工具栏、历史分析轮次站点明细工具栏与轮次列表头部计数、轮次详情弹窗紧凑表工具栏字号/对齐；共享 `ViewModeToggle` 控件字号/高度；`probe` 浏览器验收断言；`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`AGENTS.md`、`webui/frontend/README.md`、`webui/FEATURES.md`、`webui/DECISIONS.md` 与 skills 真源相关规范。
- 不包含：接口契约、后端探测逻辑、数据表结构、历史分析三张表的手写表头/列宽迁移（仍按 `TABLE_DESIGN.md` 盘点清单作为后续项）、真实目标站点拨测或真实 Cloudflare 写入。
- 后续阶段：历史分析三表与轮次详情逐项表按 `TABLE_DESIGN.md` 基础配置口径继续复核；本轮仅处理其工具栏整洁与字号，不改表头原语接入范围。
- 支持范围：Chromium Playwright 桌面 1440 与既有 390/320 响应式断言。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：筛选、搜索、排序、视图切换、列偏好、选择范围与分页行为不变；搜索框仍以 `aria-label="搜索站点"` / `搜索拨测记录` / `搜索站点主机` 提供可访问名称；表尾 `TableFooter` 与 `ActiveFilterBar` 仍显示范围/筛选前总数与清除入口。
- 错误与恢复：既有加载、刷新失败保留结果、空态、筛选无匹配空态与清除全部筛选行为不变；工具栏移除计数字段不影响数据加载状态与错误展示。
- 质量目标（如适用）：站点清单、拨测记录与历史分析明细工具栏无可见字段标签与重复计数；同一工具栏可见控件高度 32px（±1.5px）、垂直中心线偏差 ≤1.5px、字号 12px；轮次详情弹窗工具栏控件字号 12px；1440/1280/1024/768/390/320 页面无横向溢出。
- Oracle：用户 2026-12-30 截图反馈“搜索站点的标题单独占了一行高度、中间还有小字、显示 910/910 不必在页眉上显示，表格底部有更详细的内容代劳”；`TABLE_DESIGN.md` 表尾/生效筛选条计数协议、`frontend-design/references/interaction.md` 操作行同高同字号与最小 12px、`admin-console-design/references/tables.md` 表格工具栏与计数归属、`frontend-qa/references/catalog.md` D-09/D-22。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单已加载，When 查看表头工具栏，Then 不渲染“搜索站点/排序”等可见 `.field-label` 标签行；搜索框保留 `aria-label="搜索站点"`、placeholder 与清空按钮；工具栏不显示 `显示 x/y` 或 `读取中…` 小字计数；可见控件（搜索输入、仅看异常、表格/卡片切换、条件筛选、显示选项、选择范围、刷新、导出 CSV）同高 32px、垂直居中且字号均为 12px；结果与筛选计数只在 `ActiveFilterBar`、概览 KPI 与表尾 `TableFooter` 呈现。
- AC-02 [MUST] Given `/probes?tab=runs` 与 `/probes?tab=analytics` 已加载，When 查看记录表工具栏、轮次站点明细工具栏、轮次列表头部与轮次详情弹窗工具栏，Then 记录表不再显示“搜索记录”可见标签与工具栏 `共 N 条记录`/`筛选后 x / 全部 y 条` 小字（计数由 `ActiveFilterBar` 与表尾承担）；轮次站点明细不再显示“搜索主机”可见标签与工具栏 `全部 N 个站点` 小字（计数由 `ActiveFilterBar` 与表尾承担）；轮次列表头部不再显示与分页表尾重复的 `共 N 轮` 小字；轮次详情弹窗保留唯一的 `显示 x/y 项` 结果数（无分页表尾），其输入/筛选/计数控件统一 12px、垂直居中；记录表、筛选、详情与导出行为不变。
- AC-03 [MUST] Given 共享 `ViewModeToggle` 用于域名管理与网站拨测工具栏，When 渲染视图切换，Then 切换按钮字号为 12px、整体高度与 32px 工具栏控件一致，`aria-pressed`、键盘切换与域名管理单行工具栏既有行为不变。
- AC-04 [MUST] Given 开发者阅读项目规范与 skills 真源，When 新增或改造表头型数据表工具栏，Then 规范明确：搜索框不另设可见标签行（用 `sr-only`/`aria-label`/placeholder）；同排控件同高同字号且取控制档 ≥12px；结果总数/筛选计数只在表尾与生效筛选条显示，不在表头工具栏重复 `显示 x/y`/`共 N 条` 小字（无分页紧凑表可保留一处同字号结果数）；skills 中“计数可移到页头 meta”等冲突表述已替换。
- AC-05 [MUST] Given 最终构建，When 运行浏览器验收 `probe` 组与构建，Then 新增工具栏几何/字号/无重复计数断言通过，既有站点筛选、记录表筛选、历史分析明细与分页表尾断言不回归；文档与 skills 校验通过。

### 设计说明（如适用）

- 设计文档/ADR：主表基线与工具栏规则见 [TABLE_DESIGN.md](../TABLE_DESIGN.md)；拨测工作区行为回写 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)；决策记录新增于 [DECISIONS.md](../DECISIONS.md)。
- 机制图/关键决策/替代方案/失败与回滚：小改无需机制图。决策为复用 `ZonesPage` 单行工具栏与共享 `ViewSwitch`/`TableFooter`/`ActiveFilterBar`，不新增组件；移除工具栏重复计数与可见字段标签，保留搜索 `aria-label`/placeholder 与表尾详细计数；工具栏控件统一 12px/32px，修正共享切换按钮 11px/34px 的漂移。未采用“保留标签但改成同行内联标签”与“保留工具栏计数小字”的方案，因两者继续挤占工具栏高度/空间并与表尾重复。失败回滚仅涉及前端样式与模板文字，按 Git 回退即可，无数据影响。
- 测试与验收边界：`probe` 组新增工具栏 DOM/几何/字号断言，更新已移除计数的等待断言；共享 `ViewModeToggle` 变化由 `zones` 与 `probe` 两组浏览器验收覆盖；真实实例只读走查 `/probes` 站点清单与记录/历史分析页签。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-03 | 修改站点清单、记录表、历史分析工具栏/计数与共享视图切换样式 | `SiteProbesPage.tsx`、`SiteProbeRunsPanel.tsx`、`SiteProbeAnalyticsPanel.tsx`、`site-probes.css`、`table-sheets.css`；构建通过 | PASS |
| T-02 | AC-01..AC-05 | 更新 `probe` 浏览器断言与必要等待条件，检查测试归属 | `probe.py` 新增 `assert_table_toolbar_polish` 并对站点清单/记录/历史分析明细/轮次详情调用；记录表刷新等待改为行+表尾；`probe` 64.65s 通过 | PASS |
| T-03 | AC-04 | 回写项目规范/决策/frontend README/特性基线并修补 skills 真源 | `TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`AGENTS.md`、`webui/frontend/README.md`、`webui/FEATURES.md`、`webui/DECISIONS.md`；skills 真源 `admin-console-design/references/tables.md`、`adaptive-responsive-guide/references/{table-to-card,patterns}.md`、`frontend-qa/{SKILL.md,references/catalog.md}`、`frontend-design/references/{interaction,anti-patterns}.md`；`check-skills --strict`/`check-links`/`link-skills -VerifyOnly` 通过 | PASS |
| T-04 | AC-01..AC-05 | 前端构建、`probe` 组、相关浏览器组、全量门禁与真实实例只读走查 | 构建通过；`probe` 64.65s、`zones` 48.19s、全量 `visual-accept` 161.64s（`probe` 74.43s、`zones` 53.71s）通过；`verify.ps1` 仅后端并行偶发 2 项既有时序用例失败，单文件复核及串行 389/390 后单文件复核通过；真实实例 PID 27224 只读走查无 console/page error、工具栏 53px/控件 32px 居中/无可见标签与计数 | PASS（并行单测偶发已记录） |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户截图反馈；TABLE_DESIGN | `SiteProbesPage.tsx`、`site-probes.css` | `probe` 工具栏断言 + 真实实例只读走查 | 站点清单工具栏 `visibleLabels=[]`、`countText=null`、高度 53px、8 个可见控件均 32px 且中心线 486.2、输入/复选/切换/按钮均 12px；测试 mock 表尾显示 `共 6 条`、真实实例表尾显示 `共 910 条`；真实实例截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probe_toolbar_after_1440.png` | PASS |
| AC-02 | 同类场景一致性；TABLE_DESIGN | `SiteProbeRunsPanel.tsx`、`SiteProbeAnalyticsPanel.tsx`、`SiteProbeRunDetailDialog.tsx`、`site-probes.css` | `probe` 工具栏断言 + 真实实例只读走查 | 记录/历史分析明细/轮次详情工具栏无可见标签与重复计数，控件 32px/12px 居中；历史分析明细与记录表分页表尾保留计数；轮次列表头部 `.zones-count` 为 0；真实实例截图 `site_probe_runs_toolbar_after_1440.png`；`probe` 筛选/详情/导出/分页断言通过 | PASS |
| AC-03 | interaction 操作行一致性；最小 12px | `table-sheets.css` | `probe` + `zones` 浏览器组 + 全量浏览器验收 | `.view-switch-btn` 12px、`.view-switch` 32px；`probe` 64.65s 与 `zones` 48.19s 通过；全量 `visual-accept` 161.64s 12 组通过 | PASS |
| AC-04 | 用户要求规范与 skills 修补 | 项目文档与 skills 真源 | 文档 diff 审阅、`check-skills`/`check-links`/`link-skills -VerifyOnly` | 项目正本与 skills 6 个文件 + `frontend-design/references/interaction.md` 已补齐工具栏单行齐平/无可见标签/同高同字号≥12px/计数只在表尾与筛选条；已移除冲突的“计数可移到页头 meta”表述；全部校验通过 | PASS |
| AC-05 | SPEC_WORKFLOW 验证入口 | `probe.py`、构建、门禁 | `verify.ps1`、串行单测、单文件复核、真实实例 | 构建通过（入口 343.17 kB/gzip 104.92 kB，预算 450/140）；`probe`、`zones`、`visual-accept` 全部通过；`live-service` PASS（端口 8600 最新、117 路由一致）；后端并行偶发 2 项及串行偶发 1 项均属未改动的 `test_zone_directory`/`test_zone_removal_tasks`/`test_zone_list_removal_tasks` 时序用例，单文件复核全部通过；无真实 Cloudflare 写入 | PASS（偶发已记录） |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-03、AC-05 | 新增工具栏无标签/无重复计数/同高同字号几何断言；将等待已移除 `.zones-count` 改为等待表尾/行更新，不删弱既有筛选、排序、导出来覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b && vite build && node scripts/check-bundle.mjs`，入口 343.17 kB / gzip 104.92 kB，预算 450/140 kB；既有 `SiteProbeAnalyticsChart` 527.01 kB 警告不影响入口预算）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`：`BROWSER PASS`（64.65s）；首次运行因搜索框包装器被全局 `.field input` 撑到 34px 失败，补 `height:32px` 与输入 `min-height:0` 后重跑通过。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones --jobs 1`：`BROWSER PASS`（48.19s），共享视图切换与域名单行工具栏搜索高度调整无回归。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`frontend-build`、`backend-compile`、`backend-ruff`、`backend-pyright`、`api-smoke`、`live-service`（端口 8600 最新、117 个 METHOD/path 一致）、`visual-accept`（161.64s，12 组全部通过，`probe` 74.43s 含新增断言）、`whitespace-tracked` 全部 PASS；`backend-unittest` 并行 4 jobs 失败 2 项既有偶发时序用例（`tests.test_zone_directory.ZoneDirectoryApiTest.test_cancel_running_preserves_committed_and_cancels_unfinished`、`tests.test_zone_removal_tasks.MovedRemovalApiTest.test_scan_confirm_revalidate_delete_retry_cache_audit`，388/390），`VERIFY FAIL` 仅此项；串行全量 `tools/run_backend_tests.py --jobs 1` 389/390，剩余偶发项为 `tests.test_zone_list_removal_tasks.ListRemovalApiTest.test_scan_confirm_revalidate_delete_retry_cache_audit`；随后 `test_zone_list_removal_tasks`（8/8）及 `test_zone_directory`+`test_zone_removal_tasks`（30/30）单文件复核均通过（未改动的后端时序用例，与本次前端/文档变更无关）。
  - skills 真源校验：`python -X utf8 scripts/check-skills.py --no-harness --strict`（59 skill 全部通过）、`python -X utf8 scripts/check-links.py`（1960 个内部链接，0 问题）、`scripts/link-skills.ps1 -Harness all -VerifyOnly`（全部 OK）。
  - 真实常驻实例：`serve-webui.ps1 -Restart -Port 8600` 保持 127.0.0.1 / cf_config.csv / 免口令，PID 27224；独立调用 `serve-webui.ps1 -Status -RequireFresh -Port 8600` 正常；只读 Playwright 走查 `/probes`、`/probes?tab=runs`、`/probes?tab=analytics` 加载新资源 `index-DoaqwKWz.js`/`index-CMA3Iiiw.css`，console/page error 为 0，站点工具栏 `visibleLabels=[]`、`countText=null`、`toolbarHeight=53`、控件全部 32px/中心线 486.2；记录工具栏 53px/32px；历史分析轮次头部计数为 0；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probe_toolbar_after_1440.png`、`site_probe_runs_toolbar_after_1440.png`。
- 用户验收：2026-12-30 用户选择“验收通过并提交项目（推荐）”，确认本次界面与规范修改通过；skills 真源的本次修改按用户选择保留在工作区，待另行确认后提交/推送。
- 未运行项与原因：未向真实 Cloudflare 账号写入、未触发真实目标站点拨测（只读走查与路由拦截验收足够覆盖本次前端工具栏/样式）；未覆盖 Firefox/Safari、触屏硬件与读屏软件。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：首次 `probe` 断言与真实实例走查因 34px 搜索框失败后已修正 CSS 并重跑，旧失败记录保留于此；本次未改变接口/后端/数据库；`probe.py` 新增工具栏断言并替换已移除的 `.zones-count` 等待条件，属于行为验收同步；旧记录页“共 N 条记录/共 241 轮”头部计数断言与快照按新设计失效并更新。
- 反向检查：`SiteProbesPage.tsx`、`SiteProbeRunsPanel.tsx`、`SiteProbeAnalyticsPanel.tsx`、`SiteProbeRunDetailDialog.tsx`、`site-probes.css`、`table-sheets.css` 与 `probe.py` → AC-01..AC-03、AC-05；`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`AGENTS.md`、`webui/frontend/README.md`、`webui/FEATURES.md`、`webui/DECISIONS.md` 与 skills 真源 → AC-04。工作区未跟踪原型文件 `webui/frontend/prototype/bulk-dock-compare.html`、`webui/frontend/prototype/site-probes-redesign.html` 未触碰；skills 仓库既有未提交的玻璃材质/bar 相关改动未触碰。
