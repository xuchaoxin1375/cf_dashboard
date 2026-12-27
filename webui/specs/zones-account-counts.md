## zones-account-counts 域名管理页账号范围与条件筛选缓存计数

### 状态

- 状态：VERIFIED（自动化验证与用户验收均通过）
- 日期：2026-12-27
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/zones` 前端账号范围选择器与条件筛选选项文案/展示，读取既有目录缓存字段，不改后端接口、缓存结构、同步状态机或筛选语义。
- 采用方式：轻量；复用设计文档/契约：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：在域名管理页的账号选择器中补上各账号的域名数量参考，避免只能凭账号名猜测规模；参照 Excel 表头筛选器的值计数思路，计数直接来自已拉取的域名目录缓存，并以右对齐计数列呈现。
- 用户/角色：单机运维使用者在 `/zones` 浏览、筛选和切换账号范围时快速比较各账号域名规模。
- 成功结果：账号范围选择器的触发按钮与下拉选项将账号名左对齐、目录缓存域名计数右对齐（固定计数列、等宽数字），数字后不带单位；下拉顶部有信息说明“数字为目录缓存中的域名数量”；有缓存时“全部账号”显示缓存域名总数（标题属性补充完整账号数与缓存域名数）、单账号显示缓存域名数；未同步账号以“未同步/同步中”代替 0，加载中或读取失败时数量列留空；条件筛选的“账号”值下拉以 `账号（N）` 显示同样计数，生效 chips 仍保持纯账号名。

### 范围

- 包含：工具栏账号范围自定义下拉（触发按钮、右对齐计数列、计数口径信息说明、勾选态、键盘/点外/Esc 交互）；全部账号/单账号选项缓存计数；条件筛选面板“账号”枚举值选项缓存计数；未同步与同步中的无缓存文案；加载/失败不显示计数；目录缓存更新后的计数刷新；相关文档与浏览器验收。
- 不包含：新增后端接口或改变目录缓存结构；按当前搜索/状态/条件筛选动态重算的分面计数；状态枚举或其它页面的筛选计数；顶栏账号选择器；条件筛选 chips 显示计数。
- 后续阶段：若后续需要状态分面计数或按当前筛选动态重算计数，另立变更记录。
- 支持范围：现有 React/Vite 前端、`/zones` 桌面与 1024/801/768/390/320 视口；不访问真实 Cloudflare 账号。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：计数来自 `GET /api/v1/zones/directory` 的 `accounts[].zone_count` 与 `total`；`synced_at` 为空的账号不显示 `0`，目录行 `syncing=true` 的数量列显示“同步中”，否则显示“未同步”；目录未加载、读取失败时数量列留空；无任何缓存时“全部账号”不显示数字，标题仍保留账号数；计数不随当前搜索、状态或条件筛选变化；不产生额外 API 请求。
- 错误与恢复：目录加载中或读取失败时数量列留空；已有旧缓存时继续显示旧计数参考，目录 revision 变化（同步完成、建域、移除、所选刷新）后自动更新。
- 质量目标：1440/1024/801/768/390/320 工具栏保持单行且无横向溢出；下拉选项计数列右边缘对齐且 `text-align: right`、使用 `tabular-nums`；下拉不超出视口且选项可滚动；触发按钮标题属性可读完整账号数与缓存域名数；点外关闭不抢焦点，Esc 关闭回焦触发按钮，方向键/Home/End 移动选项，Enter/Space 选择并回焦；条件筛选 chips 不因计数污染摘要或可访问名。
- Oracle：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的“入口与范围规则”“域名管理页结构”；[TABLE_DESIGN.md](../TABLE_DESIGN.md) 的“单行自适应工具栏（仅域名管理）”；[API_CONTRACT.md](../API_CONTRACT.md) 的目录视图账号摘要；既有浏览器验收组 `zones`、`directory`、`core`、`responsive`、`removal`、`settings`。

### 验收条件

- AC-01 [MUST] Given 目录缓存已加载且账号已有缓存快照，When 域名管理页账号范围选择器渲染，Then 触发按钮与下拉选项将账号名左对齐、缓存域名数量列右对齐（固定列宽、`tabular-nums`）且不带单位；全部账号显示缓存域名总数、单账号显示缓存域名数，触发/选项标题属性包含完整账号数与缓存域名数；下拉顶部信息说明“数字为目录缓存中的域名数量”；计数不随搜索、状态或条件筛选变化，也不产生额外请求。
- AC-02 [MUST] Given 目录请求加载中、读取失败或账号没有缓存快照，When 账号范围选择器渲染，Then 加载中/失败时数量列留空且不显示误导性的 0；未同步账号数量列显示“未同步”，正在同步且无缓存的账号显示“同步中”；无任何缓存时全部账号数量列留空且标题仍显示账号数。
- AC-03 [MUST] Given 同步完成、批量建域成功或批量移除域名后目录 revision 更新，When 目录查询重新加载，Then 触发按钮与下拉选项的全部账号/单账号计数同步更新为最新缓存数量。
- AC-04 [MUST] Given 打开条件筛选并选择“账号”字段，When 查看值下拉，Then 账号选项以 `账号（N）` 显示与账号范围一致的缓存计数（无单位）；应用该条件后 chips 摘要与可访问名保持“账号 等于 t1”，不包含计数。
- AC-05 [MUST] Given 各验收视口，When 渲染工具栏，Then 账号范围触发按钮可见且工具栏保持单行、页面无横向溢出，下拉面板不越出视口，原有切换范围、条件筛选与账号枚举筛选行为不变。
- AC-06 [MUST] Given 账号范围自定义下拉，When 用户点击外部、按 Esc、按方向键/Home/End 或按 Enter/Space，Then 点外关闭不抢焦点、Esc 关闭并回焦触发按钮、焦点在选项间按序循环移动、选择后更新范围并关闭回焦；触发按钮具备 `aria-haspopup="listbox"`、`aria-expanded`、`aria-controls` 与包含当前标签/数量的可访问名，选项具备 `role="option"` 与 `aria-selected`。

### 设计说明（如适用）

- 设计文档/ADR：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的“入口与范围规则”“域名管理页结构”；[TABLE_DESIGN.md](../TABLE_DESIGN.md) 的“单行自适应工具栏（仅域名管理）”。
- 机制图/关键决策/替代方案/失败与回滚：复用 `ZoneDirectorySnapshot.accounts[].zone_count/total/synced_at/syncing`，不新增接口或二次聚合请求；计数口径定为目录缓存全量参考而非当前筛选结果，避免单账号范围下其它账号恒为 0 或随筛选抖动。未同步账号以“未同步/同步中”代替 0，目录加载/失败时数量列留空，避免误判为空账号。原始原生 `<select>` 无法对选项内的计数列单独右对齐；改为独立组件 `ZoneAccountScopePicker` 复用共享 `AnchoredPopover`（portal 到 body，避免被 `.zones-panel` 的 `overflow: clip` 裁切），下拉选项使用固定计数列网格与 `tabular-nums`，顶部信息图标承载计数口径说明；保留原生按钮键盘与回焦语义。条件筛选选项通过可选 `count` 字段与 `label` 分离，保证 chips 摘要与可访问名不混入计数。替代方案 `GET /zones/directory/stats` 或按筛选动态统计需要新接口与额外请求，本次不采用。回滚为还原 `ZonesPage.tsx`、新增选择器组件与样式、共享格式化辅助与筛选选项渲染，无数据或接口迁移。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-06 | 新增 `ZoneAccountScopePicker`、`zoneDirectory.ts` 计数辅助、`ZonesPage` 选项与标题/空态分支、右对齐计数列与计数说明 | 浏览器 `zones`/`directory` 组 | VERIFIED |
| T-02 | AC-04 | 条件筛选枚举 `count` 渲染与 `zoneFilterSpec` 账号计数注入（无单位） | 浏览器 `core` 组 | VERIFIED |
| T-03 | AC-03 | 同步完成、建域、移除后的目录更新计数断言 | 浏览器 `directory`/`core` 组 | VERIFIED |
| T-04 | AC-05, AC-06 | 工具栏宽度、下拉对齐/信息/键盘/回焦/点外与响应式回归、全量验证与真实实例只读走查 | `tools/verify.ps1`、常驻实例走查 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | CROSS_ACCOUNT_DESIGN.md 账号范围规则 | `webui/frontend/src/components/ZoneAccountScopePicker.tsx`、`shared/zoneDirectory.ts`、`pages/ZonesPage.tsx` | browser `zones` 触发按钮/选项/搜索不变；`directory` 跨账号同步前后 | 2026-12-27 `verify.ps1` + 构建 | PASS |
| AC-02 | API_CONTRACT.md 目录账号摘要 | `zoneDirectory.ts`、`ZonesPage.tsx`、`ZoneAccountScopePicker.tsx` | browser `directory` 加载中与未同步账号 | 2026-12-27 `verify.ps1` + 构建 | PASS |
| AC-03 | 既有目录查询失效与 revision 刷新 | `ZonesPage.tsx` 目录查询派生 | browser `directory` 同步/移除；`core` 建域 | 2026-12-27 `verify.ps1` + 构建 | PASS |
| AC-04 | TABLE_DESIGN.md 条件筛选 | `filter-condition-model.ts`、`FilterConditionsPanel.tsx`、`zoneFilterSpec.ts` | browser `core` 条件筛选账号计数与 chips | 2026-12-27 `verify.ps1` + 构建 | PASS |
| AC-05 | TABLE_DESIGN.md 单行工具栏 | `table-sheets.css`、`ZoneAccountScopePicker.tsx`、`ZonesPage.tsx` | browser `zones`/`responsive` 全视口 | 2026-12-27 `verify.ps1` + 构建 | PASS |
| AC-06 | CROSS_ACCOUNT_DESIGN.md 账号下拉交互 | `ZoneAccountScopePicker.tsx`、`table-sheets.css` | browser `zones` 计数列对齐/说明/键盘/Esc 回焦 | 2026-12-27 `verify.ps1` + 构建 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/page_helpers.py`、`browser_accept.py` | 行为/重构 | AC-01..AC-06 | 新账号范围下拉的打开/读取/选择共享辅助；替换原原生 select 交互，不弱化断言 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为 | AC-01, AC-05, AC-06 | 新增触发按钮/计数列右对齐/口径说明/键盘与 Esc 回焦断言；保留原布局与交互断言 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-01, AC-02, AC-03 | 新增加载中不显示计数、加载后计数、跨账号未同步与同步后/移除后计数更新断言；适配自定义下拉选择 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 | AC-03, AC-04 | 新增建域后计数更新、条件筛选无单位计数与 chips 不附计数断言 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py`、`removal.py`、`settings.py` | 重构 | 原 `.zones-account select` 交互适配 | 仅将账号范围切换改为共享辅助，保持原有业务断言与等待不变 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 325.74 kB / gzip 99.06 kB，`ZonesPage` 264.57 kB / gzip 60.15 kB。
  - 定向浏览器验收：`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones,core,directory,responsive,settings,removal`：`BROWSER PASS`，各组 exit=0。
  - 最终全量验证：`powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过，`backend-unittest` 329 用例全通过，`frontend-build` 通过，`live-service` 端口 8600 最新且路由一致，`visual-accept` 全 11 组浏览器验收通过，总耗时 58.55s）。
  - 真实实例只读走查：`http://127.0.0.1:8600/zones`（61 个账号、910 个域名缓存）加载新构建；触发按钮显示“全部账号”与右对齐 `910`，标题为“全部账号：61 个账号，目录缓存 910 个域名”；下拉顶部说明“数字为目录缓存中的域名数量”，选项计数列右边缘一致（实测全部 62 项右边缘 546、`text-align: right`）、无单位，单账号如 `ndf00 277`、`cf10 317`；条件筛选“账号”值选项为 `cf10（317）` 等无单位格式；页面无横向溢出，`/api/v1/meta` 200，无 `pageerror`/控制台错误。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/zones-account-counts-toolbar.png`、`zones-account-scope-menu.png`、`zones-condition-account-options.png`。
- 未运行项与原因：未对真实 Cloudflare 账号提交任何写入或触发同步；真实实例走查只读既有缓存。用户已确认验收（右对齐计数列、无单位与计数口径说明）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：已按用户反馈（去掉数字单位、增加计数口径 information、计数列右对齐）调整实现并更新 AC/RTM；已同步 [CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)。无后端接口、契约、依赖或门禁配置改动。
- 反向检查：全部变更文件均可追溯至 AC-01..AC-06 或明确测试/文档同步理由；未触及无关的未跟踪原型文件 `webui/frontend/prototype/site-probes-redesign.html`。
