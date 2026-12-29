## display-column-fit 显示选项列宽自适应与分隔线双击最适合列宽

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T2 / L2；理由与影响面：三张主数据表共用的列宽交互与显示选项（`DisplayPanel`、`TableDisplayControl`、`DataTableHead`、`ColumnResizer` 与共享列宽测量），仅前端交互/样式、偏好写入与浏览器验收，不改后端、API 契约、数据结构或权限。
- 采用方式：轻量；复用设计文档/契约：`webui/TABLE_DESIGN.md`、`admin-console-design/references/tables.md`（Display options 与精确宽度）、`admin-console-design/references/table-baseline.md`（列宽调整与双入口）、用户确认的入口/双击/口径选择。

### 目标与用户结果

- 目标：优化“显示选项”的列宽页签，提供类似 Excel 的“最适合的列宽”能力，并让表头列宽分隔线支持双击自适应。
- 用户/角色：在域名管理、网站拨测站点清单与域名详情 DNS 记录表中调整列宽的用户。
- 成功结果：用户可在列宽页签逐列或一次将所有可见列适配为当前页内容所需宽度；双击列宽分隔线可自适应该列；隐藏列与卡片视图明确不可用并说明原因；自适应结果即保存并立即作用于表格。

### 范围

- 包含：共享列宽自然宽度测量与自动适配 Hook、列宽页签每列“最适合”与“全部自适应”、表头分隔线双击自适应、Enter 仍恢复默认、隐藏列/卡片视图/加载中禁用与原因展示、面板样式、三张主表接线、浏览器验收与正本文档同步。
- 不包含：列宽数值输入框与 ±8 步进、离屏测量隐藏列或卡片视图、修改表格最小/最大宽度规则、后端或 API 变更、真实触屏硬件/读屏软件/Firefox/Safari 实测。
- 后续阶段：无。
- 支持范围：三张主数据表（`/zones` 当前账号与全部账号、`/probes` 站点清单、域名详情 DNS 记录表）；当前页已渲染的表格视图；Chromium 浏览器验收与真实常驻实例只读走查。

### 约束与正确结果依据（Oracle）

- 计算口径：按表头与当前页表格中已渲染数据行的实际内容宽度分别测量，取列内最大值并向上取整，再夹取到该列配置的 `min`/`max`；长内容不超过 `max`，窄内容不低于 `min`；仅影响可见列，隐藏列保持原宽度、显隐与顺序不变。
- 入口：显示选项“列宽”页签提供每列“最适合”按钮与顶部“全部自适应”按钮；每列按钮只调整该列，全部自适应一次调整所有当前可见列；两者即时写入现有列宽偏好与 localStorage，保持 `TABLE_DESIGN.md` 偏好存储结构与旧结构迁移不变。
- 禁用与原因：隐藏列仍列在列宽页签并标注“（隐藏）”，该列“最适合”禁用；卡片视图（域名管理/网站拨测显式卡片视图；DNS 记录页 `≤1023px` 卡片布局）与当前页加载中时所有自适应入口禁用，面板内显示可见原因（卡片视图：“当前为卡片视图，切换到表格视图后可用”；加载中：“正在读取，加载完成后可用”）；禁用状态不执行测量、不改变宽度。
- 双击分工：表格视图可见列右缘列宽分隔线双击自适应该列，保持焦点在分隔线且不触发排序或列序拖动；`Enter` 仍恢复该列默认宽度，底栏“恢复默认列宽”仍整体恢复默认；拖拽、键盘步进、Home/End、Esc 取消、取消恢复与持久化保持既有契约。
- 反馈与无障碍：显示选项原有 `role="dialog"`、页签键盘、焦点管理、底栏恢复与 `aria-live` 播报保持；自适应结果更新面板当前宽度值、表格列宽与 `aria-live`；320/390 面板不横向溢出、按钮不越界。
- 错误与恢复：表头缺失、无表格、无可见列或测量失败时不改变宽度；存储不可用按既有规则保留内存态；恢复默认与旧偏好迁移继续有效。
- Oracle：`webui/TABLE_DESIGN.md` 表头、列宽调整、显示选项与验收清单；用户确认：仅每列/全部最适合入口、双击列宽分隔线自适应、当前页可见内容口径与隐藏列/卡片视图禁用说明。

### 验收条件

- AC-01 [MUST] Given 三张主数据表任一处于表格视图且已加载当前页，When 打开显示选项“列宽”页签并点击某列“最适合”或顶部“全部自适应”，Then 该列/所有可见列宽度按表头与当前页行内容取最大自然宽度、向上取整并夹取到列 `min`–`max`；表头与 `<col>`/表格 `min-width`、面板宽度值与 localStorage 一致；长内容列不超过 `max`、窄内容列不低于 `min`，未封顶列单元格内容完整容纳（不因列宽不足截断）；单列动作只改目标列，全部动作只改可见列且不改变隐藏列宽度、显隐与列顺序；播报可见/读屏状态。
- AC-02 [MUST] Given 显示选项“列宽”页签中存在隐藏列，When 查看该列并尝试自适应，Then 行标注“（隐藏）”、该列“最适合”按钮禁用且不改变宽度；顶部“全部自适应”仍可执行且只适配当前可见列，隐藏列宽度保持不变。
- AC-03 [MUST] Given 当前为卡片视图（域名管理或网站拨测卡片视图；DNS 记录页宽度 `≤1023px`）或当前页加载中，When 打开显示选项“列宽”页签，Then “全部自适应”与每列“最适合”均禁用，面板内显示对应可见原因；点击不测量、不改变列宽；切到表格视图（或加载完成）后重新打开，自适应入口恢复可用。
- AC-04 [MUST] Given 表格视图可见列右缘列宽分隔线，When 双击分隔线，Then 该列按 AC-01 口径自适应，结果与同列“最适合”一致，焦点留在分隔线且不触发排序或列序拖动；按 Enter 仍恢复该列默认宽度，底栏“恢复默认列宽”仍恢复全部默认；既有拖动/键盘/Esc 取消/取消恢复/持久化通过。
- AC-05 [MUST] Given 本次改动，When 运行前端构建、受影响浏览器组与 `tools/verify.ps1`，并在真实常驻实例只读走查 `/zones` 的列宽页签与双击分隔线，Then 构建与测试通过、入口体积不超预算、真实实例加载新代码且只读走查结果符合预期；`TABLE_DESIGN.md`、`frontend/README.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md` 与本记录同步。

### 设计说明（如适用）

- 设计文档/ADR：`webui/TABLE_DESIGN.md`、`webui/DECISIONS.md`。
- 机制图/关键决策/替代方案/失败与回滚：新增共享 `components/table/column-fit.ts`（克隆当前表格到离屏测量容器，去掉固定列组与固定列，使用自动布局按表头/数据单元格自然宽度取最大值）与 `useColumnAutoFit`（按列配置夹取并调用 `prefs.setWidth`）；`DisplayPanel` 与 `TableDisplayControl` 接收同一 `fit` 控制器与 `fitUnavailableReason`，列宽页签由只读列表扩展为最适入口；`DataTableHead`/`ColumnResizer` 增加可选 `onAutoFit`，双击优先自适应、未提供时保留恢复默认回退，Enter 保持恢复默认。隐藏列由 `DisplayPanel` 依据当前显隐判定，卡片/加载禁用原因由宿主（`ZonesPage`、`SiteProbesPage`、`RecordsTable`）按各自视图/加载态传入。未采用数值输入与 ±8 步进（用户选择仅最适合入口），未采用离屏测量隐藏列/卡片视图（用户选择当前页可见内容口径）；回滚为移除 fit 入口并恢复 `ColumnResizer` 双击默认恢复与旧列宽页签只读列表。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 共享测量与自适应 Hook：`column-fit.ts`、`useColumnAutoFit.ts`；接入 `RecordsTable`、`ZonesPage`、`SiteProbesPage` 的列配置、卡片/加载原因与 `useTablePreferences` | AC-01, AC-02, AC-03, AC-04 | 前端构建；浏览器组 `core`、`zones`、`probe`、`directory` 中自适应/禁用/双击验证 | 构建通过（入口 339.68 kB / gzip 103.66 kB，预算 450/140）；`core`、`probe`、`zones`、`directory` 均 `BROWSER PASS`，全量 `verify.ps1` 9/9 PASS | PASS |
| T-02 显示选项与表头交互：`DisplayPanel` 列宽页签入口/禁用原因/播报/说明，`TableDisplayControl` 透传，`DataTableHead`/`ColumnResizer` 双击自适应与 Enter 恢复，`table-tools.css` 样式 | AC-01, AC-02, AC-03, AC-04 | `core`、`zones`、`probe`、`responsive`、`directory` 浏览器组；320/390 面板边界与外溢断言 | `webui/frontend/tests/browser_accept_lib/suites/{core,zones,probe,responsive,directory}.py`；全量 visual-accept 11 组 BROWSER PASS | PASS |
| T-03 正本同步：`TABLE_DESIGN.md`、`frontend/README.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md` 与本变更记录 | AC-05 | 文档审阅与空白/链接检查 | 对应文档、[display-column-fit.md](display-column-fit.md)；`verify.ps1` whitespace-tracked PASS | PASS |
| T-04 全量验证与真实实例只读走查 | AC-05 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；真实入口 `/zones` 1440 表格与列宽页签、双击分隔线只读走查 | `verify.ps1` 9/9 PASS（后端 374/374、visual-accept 11 组 PASS、live-service 端口 8600 最新/114 路由一致）；只读走查见下 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN.md；tables.md Display options/精确宽度；用户确认 | `column-fit.ts`、`useColumnAutoFit.ts`、`DisplayPanel.tsx` | browser `core`/`probe`/`zones` 单列与全部自适应、宽度/持久化/容纳断言 | 2026-12-29 工作区；`verify.ps1` PASS | PASS |
| AC-02 | TABLE_DESIGN.md 隐藏列保留；用户确认 | `DisplayPanel.tsx`、`useColumnAutoFit.ts` | browser `core` 隐藏列“最适合”禁用与全部自适应保留宽度 | 2026-12-29 工作区；`core` BROWSER PASS | PASS |
| AC-03 | TABLE_DESIGN.md 视图切换/卡片；用户确认 | `ZonesPage.tsx`、`SiteProbesPage.tsx`、`RecordsTable.tsx`、`DisplayPanel.tsx` | browser `zones` 卡片禁用原因、`directory` 加载中禁用原因、`responsive` 390/320 禁用与边界 | 2026-12-29 工作区；对应组 BROWSER PASS | PASS |
| AC-04 | TABLE_DESIGN.md 列宽调整/双击；用户确认 | `ColumnResizer.tsx`、`DataTableHead.tsx`、`useColumnAutoFit.ts` | browser `core` 双击与 Enter/恢复默认/单列一致；既有列宽回归 | 2026-12-29 工作区；`core` 与全量 visual-accept PASS | PASS |
| AC-05 | AGENTS.md 验证入口；SPEC_WORKFLOW.md | 文档与测试文件 | 构建 + `verify.ps1` + 真实实例只读走查 | 2026-12-29 工作区；9 步 PASS + 真实实例只读走查 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 + 新增覆盖 | AC-01, AC-02, AC-04 | DNS 记录表单列/全部自适应、隐藏列禁用、双击与 Enter 分工；既有列宽/显示选项断言保持 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 + 新增覆盖 | AC-01 | 拨测表单列/全部自适应（范围、面板值、持久化、播报与渲染宽度一致）；既有列宽/显示选项断言保持 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为 + 新增覆盖 | AC-01, AC-03 | 域名表表格单列/全部自适应、卡片视图禁用与原因、隐藏列标记；既有卡片/显示选项断言保持 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 + 新增覆盖 + 测试基础设施 | AC-03；加载完成后等待改为非骨架行（避免骨架行匹配造成的既有竞态） | 加载中打开显示选项列宽页签验证禁用与原因；release 后用 `tr:not(.skeleton-row)` 等待真实记录再断言加载提示移除，不降低原断言 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为 + 新增覆盖 | AC-01, AC-03 | 1280 表格视图列宽入口可用且在面板内；390/320 列宽页签控件不越出面板、页面无横滚、卡片视图禁用与原因可见；既有显示选项边界断言保持 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 JS 339.68 kB（gzip 103.66 kB），预算 450 kB / gzip 140 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only core`：`BROWSER PASS`，44.82s。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --jobs 4 --only probe,zones,responsive,directory`：`probe`（43.86s）与 `responsive`（18.49s）通过；`zones` 因测试文件漏 `import json`、`directory` 因加载态等待命中骨架行失败，修正测试导入与等待真实行后复跑。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --jobs 2 --only zones,directory`：`BROWSER PASS`（zones 45.08s / directory 41.97s）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤 PASS（backend-unittest 374/374；visual-accept 11 组全 PASS，89.45s；live-service：端口 8600 最新、114 个 METHOD/path 路由一致、SPA 首页正常；总耗时 91.50s）。
- 真实实例只读走查：`serve-webui.ps1 -Status -RequireFresh` 通过（`http://localhost:8600/`，绑定 `127.0.0.1`，未设口令，原配置/模式未变）。最终构建静态资源为 `index-n8X2x54w.js` / `index-Ck6xGgSv.css`。Playwright 只读加载 `/zones`（1440×1000 默认表格）：默认列宽 `name/account/status/syncedAt/id/nameservers` 为 `210/120/96/120/200/220`；显示选项列宽页签点击“全部自适应”后渲染宽度与 localStorage 一致为 `215/84/84/110/231/329`，播报“已按当前页内容自适应 6 个可见列”，页面横向溢出 `-15`；恢复默认列宽回到 `210/120/96/120/200/220`；关闭面板后回焦触发按钮（等待 rAF 后断言）。双击 `Nameservers` 列宽分隔线由 `220` 变为 `329`（与“最适合”结果一致），焦点留在分隔线，排序 `aria-sort` 保持 `none`，存储写入 `329`；按 Enter 恢复默认 `220` 已验证。全程只读 GET，非 GET 请求 0，控制台/`pageerror` 0。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/column-fit-live-1440-panel.png`、`column-fit-live-1440-after.png`、`column-fit-live-1440-dblclick.png`。
- 未运行项与原因：真实触屏硬件、读屏软件与 Firefox/Safari 未实测（环境仅 Chromium 自动化）；未向真实 Cloudflare 账号提交任何写入（仅只读 GET 与本地偏好验证）；320 紧凑面板通过浏览器组 `responsive` 与人工只读截图验证，未单独做 200% 缩放走查。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新增本变更记录；`TABLE_DESIGN.md`/`frontend/README.md` 中“列宽页签列出当前宽度与范围”“双击恢复默认”等旧描述已由本次变更替代并同步；旧列宽/显示选项证据在最终版本上重跑；`directory.py` 加载完成等待改为非骨架行仅用于消除既有竞态，原断言保留。
- 反向检查：变更文件均映射到 AC——`column-fit.ts`/`useColumnAutoFit.ts`/`DisplayPanel.tsx`/`TableDisplayControl.tsx`/`DataTableHead.tsx`/`ColumnResizer.tsx`/`table-tools.css` 与三张表宿主接线 → AC-01..AC-04；`core.py`/`probe.py`/`zones.py`/`responsive.py`/`directory.py` → AC-01..AC-04 与加载等待竞态修复；`TABLE_DESIGN.md`/`frontend/README.md`/`DECISIONS.md`/`FEATURES.md`/`USAGE.md`/本记录 → AC-05；未改动后端、API 契约或数据结构；`webui/frontend/prototype/` 下既有未跟踪用户文件未触碰。
