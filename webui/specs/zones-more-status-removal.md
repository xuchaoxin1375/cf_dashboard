## zones-more-status-removal 域名管理移除“更多操作”重复状态筛选

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/zones` 工具栏“更多操作”弹窗的入口收纳与对应测试/文档，不改筛选状态模型、后端接口、目录缓存、同步任务或权限。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[specs/zones-filter-state-sync.md](zones-filter-state-sync.md)

### 目标与用户结果

- 目标：移除表格与卡片视图中“更多操作”弹窗内重复的“状态”下拉分区，并移除“更多操作”触发按钮上“N 项筛选已生效”的计数徽标/动态可访问名，让“更多操作”只承载动作与视图特定选项；状态筛选由概览状态卡片（高频：全部、待激活、待迁移）与条件筛选面板原生“状态”行（完整 6 种状态，与其他条件共用 AND/OR）承担。
- 用户/角色：在 `/zones` 管理域名的运维使用者。
- 成功结果：表格与卡片视图打开“更多操作”后不再出现 `<select aria-label="状态筛选">`，触发按钮固定为“更多操作”且不显示筛选计数徽标；概览卡片、条件面板原生状态行、表内状态条件 chip 与筛选条/表尾保持一致；扩展状态筛选仍可从条件面板完成。

### 范围

- 包含：删除 `ZonesPage` 中 `ToolbarMoreSheet` 的“状态”分区及未再使用的 `ZONE_STATUS_FILTER_OPTIONS` 导入；删除“更多操作”触发按钮的 `activeMoreFilterCount` / `moreLabel` / `triggerBadge` 筛选计数与动态可访问名（固定为“更多操作”）；同步更新 `zoneFilterSpec`/`toolbar-overflow` 注释；更新浏览器验收断言（不再通过更多弹窗操作状态，改为断言其不存在并用卡片/条件面板覆盖状态筛选，同时断言筛选生效时更多按钮无计数徽标）；更新设计文档、功能基线、使用说明、决策记录与变更规格。
- 不包含：状态条件模型、`withZoneStatusCondition` / `zoneStatusOfConditions`、唯一状态条件约束、概览卡片、条件筛选面板原生状态行、生效筛选条、表尾/空态、其他页面筛选入口、后端与 API 契约。
- 后续阶段：无。
- 支持范围：1440/801/390 等既有 `/zones` 视口，表格与卡片视图。

### 约束与正确结果依据（Oracle）

- 状态单一源与语义不变：状态仍只保存在条件列表的 `status` 条件；概览卡片与条件面板原生状态行读写同一条件；状态行与其他条件共用 AND/OR；`unique` 限制只保留一条状态行；筛选变更清空选择并回第 1 页的既有语义不变。
- 入口收敛：`更多操作` 弹窗不渲染状态下拉、状态分区或状态字段控件；其触发按钮固定可访问名“更多操作”，不渲染筛选计数徽标或“N 项筛选已生效”文案，筛选回显由表内 `ActiveFilterBar` 与条件筛选触发按钮徽标承担（条件筛选动作自身仍可带 `conditionCount` 徽标）；`更多操作` 仍承载未内联的动作（条件筛选/显示选项在紧凑或中档时、按清单勾选、仅看已选、排序激活时的重置排序、卡片视图的选择本页）与卡片视图排序/卡片显示分区、非宽档列表视图切换、窄屏搜索弹窗不受影响。
- 筛选回显与计数：任意状态筛选生效时，表内 `ActiveFilterBar` 的状态条件 chip、`筛选后 x / 全部 y 个域名`、表尾 `（筛选前 y 条）` 及概览 `筛选 x/y` 保持一致；无筛选时不渲染筛选条；不新增 API 请求。
- 可访问性/浮层：移除分区后“更多操作”弹窗打开/关闭/Esc/遮罩/回焦与滚动行为不变；卡片视图排序与卡片显示分区、窄屏更多弹窗仍满足既有布局与视口要求。
- Oracle：[TABLE_DESIGN.md](../TABLE_DESIGN.md) 的筛选/工具栏契约、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的状态筛选与计数口径、[specs/zones-filter-state-sync.md](zones-filter-state-sync.md) 的单一状态源与原生状态条件行规则、既有浏览器组 `zones`/`core`/`directory`/`responsive`。

### 验收条件

- AC-01 [MUST] Given 域名管理页处于表格或卡片视图（宽/中/紧凑档）且有任意筛选生效（状态条件/搜索/仅看已选/条件），When 查看工具栏“更多操作”触发按钮并打开弹窗，Then 触发按钮可访问名为“更多操作”且不含 `.filter-trigger-count` 徽标或“N 项筛选已生效”文案；弹窗内不存在 `select[aria-label="状态筛选"]` 及“状态”筛选分区；动作项与卡片视图排序/卡片显示分区、非宽档列表视图切换仍按既有规则存在，弹窗摘要、关闭/Esc/遮罩与回焦行为不变。
- AC-02 [MUST] Given 当前范围有数据，When 使用概览状态卡片（全部/待激活/待迁移）或条件筛选面板原生“状态”行筛选状态（含 `已激活/待激活/待迁移/初始化中/已停用/已删除`），Then 卡片 `aria-pressed`、条件面板状态行值、表内状态条件 chip、`筛选后 x / 全部 y 个域名`、表尾 `（筛选前 y 条）` 与行过滤结果一致；点击卡片或应用状态条件不发额外 API 请求；筛选结果等于全量时仍显示筛选条与概览 `筛选 x/y`。
- AC-03 [MUST] Given 状态条件与其他条件（搜索/仅看已选/域名条件）组合生效，When 移除状态 chip、点击“清除全部筛选”或使用条件面板“清除全部”，Then 单层移除只清对应层并恢复其余层与卡片选中态，统一清除/面板清除行为与既有契约一致；仅看已选退出保留已选集合；状态条件仍与其他条件共用 AND/OR 且唯一状态行约束不变。
- AC-04 [MUST] Given 本次实现完成，When 交付验证，Then 相关测试断言已更新且不因移除入口而削弱状态筛选覆盖；文档正本（TABLE_DESIGN、CROSS_ACCOUNT_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README）与旧规格替代说明同步；`tools/verify.ps1` 通过，构建成功，真实常驻实例 `8600` 加载新构建且 `/zones` 只读走查无 `pageerror`、无横向溢出。

### 动作与 IA 取舍论证

| 动作/元素 | 对应工作流与场景 | 频率/风险 | 决策与理由 | 路径与替代方案 |
| --- | --- | --- | --- | --- |
| 概览状态卡片 | 快速查看/筛出待激活、待迁移与恢复全部 | 高频、只读 | 保留；一键切换高频状态并同步卡片选中态 | 已有已验证入口，不改为下拉 |
| 条件面板原生状态行 | 完整 6 种状态筛选及与其他条件 AND/OR 组合 | 中低频、只读 | 保留；唯一完整状态筛选入口，与其他条件行同构 | 扩展状态多一步进入，但避免重复入口与长期维护两套控件 |
| “更多操作”弹窗 | 收纳次要动作与卡片等价选项 | 中频、只读/动作 | 移除状态下拉分区；弹窗定位为动作与视图选项，不再混入重复筛选字段 | 不保留仅含扩展状态的第二状态下拉（仍与原生状态行重复且维持双控件）；不把状态移出条件面板（会丢失 AND/OR 与原生行统一） |

### 设计说明

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 机制与关键决策：仅删除 `ToolbarMoreSheet` 子节点中的状态 `<label>`/`<select>` 分区及相关未使用导入，并移除“更多操作”触发按钮上的筛选计数徽标与动态 `aria-label`（删除 `activeMoreFilterCount`/`moreLabel`，不传 `triggerBadge`/`label`，使用 `ToolbarMoreSheet` 默认“更多操作”）；不修改状态存储、派生与筛选逻辑，条件筛选触发按钮徽标、表内筛选条、表尾与弹窗摘要计数保持原逻辑。未采用“只移除表格视图、卡片保留”的方案，避免两视图入口不一致与卡片视图仍重复；未采用“保留更多下拉、移除条件面板状态”的方案，保留原生条件行与其他条件的 AND/OR 组合能力；“更多操作”作为动作/视图菜单不再承载筛选计数提示。回滚为恢复该分区、按钮计数及相关测试/文档引用，无数据迁移。
- 替代/历史记录：[specs/zones-card-view-summary-drawer.md](zones-card-view-summary-drawer.md) 与 [specs/zones-filter-state-sync.md](zones-filter-state-sync.md) 中关于“更多操作弹窗状态下拉/状态分区”的入口描述由本记录替代；其余卡片、条件行、单一状态源与摘要抽屉规则继续有效。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 移除更多状态分区与“更多”筛选计数徽标、更新注释与测试断言 | 浏览器 `zones`/`core`/`directory` 组与全量视觉组通过 | VERIFIED |
| T-02 | AC-04 | 文档/规格同步、`tools/verify.ps1`、真实实例 `8600` 只读走查 | 验证记录与截图 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN.md、CROSS_ACCOUNT_DESIGN.md | `ZonesPage.tsx`、`toolbar-overflow.ts` | browser `zones` 表格/卡片/390/801 更多弹窗与无状态分区断言 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-02 | TABLE_DESIGN.md、zones-filter-state-sync.md | `ZonesPage.tsx`、`zoneFilterSpec.ts`、`zoneStatus.ts`、`FilterConditionsPanel.tsx` | browser `zones` 卡片/条件面板原生状态行/扩展状态/筛选条与表尾 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-03 | TABLE_DESIGN.md、zones-filter-state-sync.md | `ZonesPage.tsx`、`ActiveFilterBar.tsx`、`FilterConditionsPanel.tsx` | browser `zones`/`core`/`directory` 单层移除、清除全部、仅看已选、唯一状态行与 AND/OR | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-04 | SPEC_WORKFLOW.md、AGENTS.md | 文档、spec、测试 | `tools/verify.ps1`、真实实例 `8600` 只读走查 | 2026-12-28 构建 + verify.ps1 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为/断言调整 | AC-01..AC-03 | 断言表格/卡片/390 更多弹窗不再含状态分区，筛选生效时更多按钮保持“更多操作”且无计数徽标；用卡片与条件面板覆盖状态切换、扩展状态、筛选条/表尾与清除；保留条件面板、分页、工具栏与布局断言 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为/定位器调整 | AC-01, AC-03 | 域名表旧“更多状态下拉”步骤改为卡片/条件筛选等价路径，保留筛选清空选择语义 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为/定位器调整 | AC-01, AC-03 | 按清单勾选后的“恢复全部状态”断言改为确认无状态条件且更多弹窗无状态下拉 |
| `webui/frontend/src/pages/ZonesPage.tsx`、`shared/zoneFilterSpec.ts`、`components/table/toolbar-overflow.ts` | 实现/注释 | AC-01, AC-02 | 仅移除重复入口、“更多”筛选计数徽标与更新注释；筛选状态逻辑不改 |
| 文档正本与变更规格 | 文档 | AC-04 | 更新 TABLE_DESIGN、CROSS_ACCOUNT_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README 与旧规格替代说明 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 340.16 kB / gzip 103.85 kB（check-bundle），`ZonesPage` 279.07 kB（预算内）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones,core,directory`：`BROWSER PASS`（zones 33.79s / core 37.59s / directory 45.40s；表格/卡片/390 更多弹窗无状态分区、筛选生效时更多按钮无计数徽标、卡片与条件面板状态切换/扩展状态/AND/OR/清除/筛选条/表尾/仅看已选回归通过）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过；后端 367 用例全通过；Lint/编译/Pyright/构建/API 冒烟通过；`live-service` 端口 8600 最新、113 条 METHOD/path 一致；11 个视觉组全通过；`elapsed_s=90.4`）。首次全量运行 `settings` 组在并行负载下等待 `[data-auto-sync-toggle]` 超时，单独复跑 `settings` 通过，随后全量复跑全部通过。
  - 真实实例只读走查：`http://127.0.0.1:8600/zones`（PID 24172，原配置/绑定/免密模式不变，`serve-webui.ps1 -Status -RequireFresh` 通过）。1440 表格视图打开“更多操作”：`select[aria-label="状态筛选"]` 数量 0、`.toolbar-sheet-section` 数量 0、动作仅 `paste-zones`/`selected-only`；点击“待激活”卡片后更多按钮 `aria-label="更多操作"`、`.filter-trigger-count` 数量 0，筛选条显示 `已筛选 | 状态 等于 待激活 | 筛选后 1 / 全部 910 个域名 | 清除全部筛选`、行数 1，随后可清除恢复。390 默认卡片视图打开“更多操作”：状态下拉 0、分区标签仅 `排序/卡片显示/列表视图`、`scrollWidth - innerWidth = -15`、无横向溢出。1440/390 均零 `pageerror`。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/zones-more-no-status-1440.png`、`zones-more-trigger-no-badge-1440.png`、`zones-more-no-status-390.png`。
- 未运行项与原因：未在真实实例触发同步或任何 Cloudflare 写入；未做人工读屏软件实测，键盘/焦点与浮层关闭由 Playwright 覆盖。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更记录；[specs/zones-card-view-summary-drawer.md](zones-card-view-summary-drawer.md)、[specs/zones-filter-state-sync.md](zones-filter-state-sync.md)、[specs/zones-kpi-notices.md](zones-kpi-notices.md) 已追加本记录对“更多操作状态下拉/状态分区”入口描述的替代说明，其余规则继续有效。文档正本 [TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md) 已同步；未修改 skills 仓库、后端接口、API 契约、同步参数或数据迁移。
- 反向检查：全部变更文件可追溯 AC-01..AC-04 或测试/文档基础设施理由；用户未跟踪的原型稿 `webui/frontend/prototype/site-probes-redesign.html` 未触碰。
