## zones-filter-state-sync 域名管理筛选状态联动与单一状态源

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：调整 `/zones` 表格筛选回显、表尾计数、条件面板状态条件行与浏览器验收，及对应设计指导；不改后端接口、目录缓存、同步任务、权限或数据迁移。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[specs/zones-kpi-notices.md](zones-kpi-notices.md)

### 目标与用户结果

- 目标：修复快捷筛选（KPI 卡片/更多状态）点击后目标表格没有联动回显、容易被误读为“全部域名只有这些”的缺陷；将状态收口为条件列表中的单一状态条件行，并让搜索、状态、仅看已选、条件筛选在表格内共享统一可见的生效筛选条与计数。条件面板内部保持原生行设计，不插入独立下拉槽。
- 用户/角色：在 `/zones` 管理多账号域名的运维使用者，通过卡片、更多状态、搜索、仅看已选和条件面板缩小当前表格视图。
- 成功结果：筛选生效时表格面板内立即出现可移除的生效筛选条与 `筛选后 x / 全部 y 个域名`，表尾显示 `共 x 条（筛选前 y 条）`；点击“待激活”卡片、在更多中选状态、在条件面板“状态/等于/值”原生条件行选择状态，三处高亮/选中/文案同步；无筛选时这些常驻元素隐藏。

### 范围

- 包含：共享 `ActiveFilterBar`（表格内生效筛选条、单 chip 移除、统一清除全部）；`ZonesPage` 聚合搜索/仅看已选/条件 chips、筛选后/全部计数与表尾文案；`FilterConditionsPanel` 保持原生条件行（移除固定状态槽、微调与固定槽相关的临时属性），通用字段配置增加 `unique` 限制同一字段只保留首条；`zoneFilterSpec` 恢复原生 `status` 字段与 6 种状态选项，新增 `zoneStatusOfConditions`/`withZoneStatusCondition` 让卡片、更多下拉、条件面板状态行与表内 chip 共用同一状态条件；空态清除全部筛选；文档、变更规格、`frontend-design`/`admin-console-design` 指导与浏览器验收更新。
- 不包含：其他页面（记录表、网站拨测）的筛选条改造；KPI 卡片按筛选结果重算（保持当前范围总数）；URL 持久化；后端接口变更；同步参数或缓存语义变更。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/zones` 与 `FilterConditionsPanel` 共享原语；1440/1280/1024/768/390 视口、表格与卡片两种视图。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：KPI 卡片统计仍为当前账号范围总数，不随搜索/状态/条件/仅看已选变化；筛选仅缩小当前可见集合并保持现有“修改搜索/状态/条件清空选择并回第 1 页”的语义，仅看已选退出不清空选择；默认手动模式下筛选与清除不发任何 API 请求、不隐式访问 Cloudflare。
- 单一状态源：状态只保存在条件列表的 `status` 条件（字段配置 `unique: true`，同一条件状态只保留首条）；概览卡片、更多操作状态下拉、条件面板原生状态条件行与表内条件 chip 读取/写入同一条件，选项与标签一致（已激活/待激活/待迁移/初始化中/已停用/已删除）；卡片/更多下拉设置状态时替换或删除状态条件行并保留其他条件，不再有独立快捷 `status` 状态层、固定状态槽或同字段重复 AND/重叠提示。
- 匹配与面板一致性：状态条件行与其他条件行使用同一套字段/操作符/值/移除控件、同一网格与同一 `match=all|any` 语义；面板字段选项中已被其他行占用的 `unique` 字段禁用，避免出现两条状态行；条件面板“清除全部”清空全部条件（含状态）并保持面板打开；离线导出当前筛选只把条件列表（含状态条件）与 `match` 提交后端，不再额外附带重复 `status` 参数改变 OR 语义。
- 错误与恢复：筛选 0 结果时表格仍显示生效筛选条、`筛选后 0 / 全部 y 个域名` 与空态“清除全部筛选”入口；移除单个 chip 只清除该层并保留其他层；清除全部筛选清空搜索、仅看已选与条件（含状态）并恢复全部行；删除某层导致筛选不再存在时生效筛选条隐藏；目录错误/加载/无账号分支行为不变。
- 质量目标：1440/390 无页面横向溢出；chips 在窄屏可换行且清除按钮可点击；筛选条与表尾、分页底栏、批量条互不遮挡；条件面板继续保持 560px 锚定三段式与窄屏两行条件行；复用现有令牌/chip 样式，不引入新的视觉体系。
- Oracle：[TABLE_DESIGN.md](../TABLE_DESIGN.md) 的表格筛选/工具栏/表尾契约、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的目录筛选与计数口径、`frontend-design` 动作与 IA 审计、`admin-console-design` 筛选标准套餐、既有浏览器验收组 `zones`、`directory`、`settings`、`responsive`、`core`、`export`。

### 验收条件

- AC-01 [MUST] Given 域名管理页有数据且任意筛选生效（搜索、状态、仅看已选、条件筛选任一或多个），When 表格或卡片视图渲染，Then 表格面板内（工具栏下方、数据区上方）显示生效筛选条 `data-active-filter-bar`，为每层显示可单独移除的 chip（搜索/仅看已选/条件，状态条件以条件 chip 展示），显示 `筛选后 x / 全部 y 个域名` 与 `清除全部筛选`；无筛选时整条不渲染但概览 `筛选 x/y` 规则保持；切换表格/卡片/分页不丢筛选条与状态。
- AC-02 [MUST] Given 当前范围有数据，When 用卡片、更多状态下拉、条件面板原生状态条件行或表内状态 chip 改变状态（含 `已激活/待激活/待迁移/初始化中/已停用/已删除`），Then 卡片 `aria-pressed`、更多下拉值、条件面板状态行字段/操作符/值与 `状态 等于 <标签>` chip 和行过滤结果一致；条件面板中状态以原生条件行呈现（字段“状态”、禁用操作符“等于”、值“选择状态”+6 项、移除按钮），不存在独立固定状态槽或额外下拉；点击待激活卡片后表内立即出现对应 chip，不发额外 API 请求；筛选结果等于全量时仍显示筛选条与 `筛选 x/y`。
- AC-03 [MUST] Given 状态/搜索/条件/仅看已选同时生效，When 移除任一 chip、点击 `清除全部筛选` 或使用条件面板 `清除全部`，Then 单 chip 只清对应层（移除状态 chip 使卡片/更多下拉回到全部状态），统一清除全部清空搜索、仅看已选与条件并恢复全部行/第 1 页/空搜索，条件面板清除全部清空全部条件（含状态）与草稿但保持面板打开；移除仅看已选保留已勾选集合。
- AC-04 [MUST] Given 域名管理筛选结果为空或非空，When 表尾/空态与条件面板渲染，Then 筛选生效时表尾显示 `第 a–b 条，共 x 条（筛选前 y 条）`，空态显示生效筛选条并提供 `清除全部筛选` 按钮；未筛选时表尾仍为 `第 a–b 条，共 y 条`，不出现 `（筛选前 y 条）`；条件面板字段选项为 域名/账号/状态/Zone ID/Nameservers，状态行与其他条件共用 AND/OR 匹配且其他行不能再选择已占用的状态字段，面板不出现状态同字段重叠说明。
- AC-05 [MUST] Given 390 窄屏或键盘/焦点路径，When 打开筛选条/条件面板状态行/下拉/移除 chip/清除全部，Then 筛选条与条件面板不越出视口、不造成页面横向溢出，键盘可到达芯片移除与清除全部按钮，焦点与面板关闭行为保持既有契约；既有工具菜单、通知、同步面板、摘要在内的其他 `/zones` 行为不回归。
- AC-06 [MUST] Given 本次实现完成，When 交付验证，Then 项目文档与变更规格同步更新，skills 真源补充“筛选状态单源与表格回显”指导（含原生状态条件行要求），`tools/verify.ps1` 通过，构建与真实常驻实例 `8600` 只读走查加载新版本且 `/zones` 无 `pageerror`。

### 动作与 IA 取舍论证

| 动作/元素 | 对应工作流与场景 | 频率/风险 | 决策与理由 | 路径与替代方案 |
| --- | --- | --- | --- | --- |
| 表内生效筛选条 | 用户点卡片/搜索/条件/仅看已选后确认“当前看到的是筛选子集”并恢复 | 高频、只读 | 新增在表格面板内部，聚合所有筛选层与 `筛选后 x / 全部 y`，每 chip 可移除并统一清除全部 | 1 次点击移除或清除；不把提示只留在概览头部/触发器角标，避免误读“共 1 条”为全量 |
| 状态单一来源 | 待激活/待迁移/已停用等状态查找 | 高频、只读 | 状态只存于条件列表的 `status` 条件；卡片、更多下拉、条件面板状态条件行、条件 chip 共用同一条件，任意入口修改后其余即时同步 | 删除“快捷状态 + 条件状态两层 AND + 重叠提示”的临时补丁，避免两个状态条件叠加造成误解；扩展 6 种状态纳入同一字段 |
| KPI 卡片口径 | 判断账号范围总量与待处理规模 | 高频、只读 | 保留当前范围总数，不随筛选重算；筛选后的结果数由表内筛选条与表尾表达 | 避免“全部域名”卡片在筛选后变 1 的语义漂移；如果未来需要结果统计另设明确口径 |
| 表尾计数 | 核对当前页与总量 | 高频、只读 | 筛选生效时追加 `（筛选前 y 条）`，未筛选不追加 | 不改分页与每页条数；与筛选条计数一致 |
| 条件面板原生状态条件行 | 在条件筛选面板内同时限定状态与其他条件 | 中频、只读 | 恢复“状态”为普通条件字段，使用既有字段/等于/值/移除行，与其他行共用 AND/OR 匹配；卡片/更多下拉作为快捷入口读写同一条件行，`unique` 阻止重复状态行 | 不另插固定状态下拉/附加槽（上一版被否决：视觉与交互不属于面板内部设计）；不再把状态排除在条件行外导致能力丢失或重复状态层 |

### 设计说明

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)；共享 `ActiveFilterBar` 放在 `frontend/src/components/table/`，复用 `.table-chips-row` / `.filter-condition-chip` / 令牌样式。
- 机制图/关键决策/替代方案/失败与回滚：状态统一为条件列表中的 `status` 条件（`zoneFilterSpec` 字段配置 `unique: true`），`ZonesPage` 只保留 `conditions` 状态，以 `zoneStatusOfConditions` 派生卡片/更多下拉值，以 `withZoneStatusCondition` 将卡片/更多下拉写回状态条件行；条件面板继续走通用 `FilterConditionsPanel`，其中 `unique` 字段在其他行已使用时禁用字段选项且规范化只保留首条。生效筛选条为派生视图，无独立持久化；历史视图恢复时若旧 `status` 字段存在且条件列表缺状态条件，则合并为状态条件。未采用替代方案（保留面板独立固定状态下拉、保留快捷状态与条件状态双层 AND、重算 KPI、把状态完全移出条件面板）分别因视觉不统一、重复筛选/提示补丁、计数口径漂移、丢失状态条件 OR/AND 能力。回滚为移除筛选条与 `unique` 限制并恢复原有条件字段配置，无数据迁移。
- 上一版“条件面板顶部固定状态槽（`leadingContent`/`leadingDirty`）”未通过验收，实现与证据已由本记录替代；项目未提交该中间版本。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03, AC-04 | 共享 ActiveFilterBar、条件面板原生状态行与单一状态条件、表尾/空态与文档实现 | 浏览器 `zones`/`directory`/`core`/`settings`/`responsive`/`export` 组 | VERIFIED |
| T-02 | AC-05, AC-06 | 窄屏/键盘回归、文档与 skills 指导同步、`tools/verify.ps1`、真实实例只读走查 | 验证记录与截图 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN.md、本记录 | `components/table/ActiveFilterBar.tsx`、`ZonesPage.tsx`、`table-filters.css` | browser `zones` 筛选条/视图切换/计数 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-02 | TABLE_DESIGN.md、CROSS_ACCOUNT_DESIGN.md | `zoneStatus.ts`、`zoneFilterSpec.ts`、`ZonesPage.tsx`、`FilterConditionsPanel.tsx`、`filter-condition-model.ts` | browser `zones` 卡片/更多/原生状态条件行同步与扩展状态、OR 匹配、唯一状态行 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-03 | TABLE_DESIGN.md、本记录 | `ZonesPage.tsx`、`ActiveFilterBar.tsx`、`FilterConditionsPanel.tsx` | browser `zones`/`directory`/`core` chips 与清除全部、面板清除全部 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-04 | TABLE_DESIGN.md、本记录 | `ZonesPage.tsx`、`TableFooter.tsx`、`zoneFilterSpec.ts`、`FilterConditionsPanel.tsx` | browser `zones` 表尾/空态/条件面板字段与 AND/OR、唯一字段禁用 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-05 | TABLE_DESIGN.md、frontend/README.md | `table-filters.css`、`ActiveFilterBar.tsx`、`zones.py` 390 流程 | browser `zones`/`responsive` 390 与焦点 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-06 | SPEC_WORKFLOW.md、AGENTS.md | 文档、spec、skills 真源 | `tools/verify.ps1`、真实实例 `8600`、skills 检查 | 2026-12-28 构建 + verify.ps1 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为/新增覆盖 | AC-01..AC-05 | 覆盖统一筛选条、单 chip 移除、清除全部、表尾、空态清除、卡片/更多/条件面板原生状态行双向同步与扩展状态、状态行 AND/OR 与唯一字段禁用、面板清除全部、390 筛选条布局 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为/新增覆盖 | AC-01, AC-03 | 按清单勾选进入仅看已选后断言筛选条/摘要/表尾，退出与移除 chip 保留已选集合 |
| `webui/frontend/src/pages/ZonesPage.tsx`、`components/table/ActiveFilterBar.tsx`、`FilterConditionsPanel.tsx`、`filter-condition-model.ts`、`shared/zoneStatus.ts`、`shared/zoneFilterSpec.ts`、`styles/table-filters.css` | 实现/重构 | AC-01..AC-05 | 复用现有筛选 chips/条件行/styles；状态作为原生条件字段与单一状态条件；无后端/API 变更；离线导出当前筛选随条件列表提交状态条件 |
| 文档正本与 skills 真源 | 文档 | AC-06 | 更新 TABLE_DESIGN、CROSS_ACCOUNT_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README、本变更规格；skills 真源更新 action-ia-audit、filter-presets、frontend-design/admin-console-design SKILL 与索引（未提交，等待确认） |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 341.68 kB / gzip 104.21 kB，`ZonesPage` 279.67 kB（均在预算内）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones`：通过（卡片/更多/原生状态条件行单一状态源、扩展状态、OR 匹配与唯一字段、统一筛选条、单层移除/清除全部、表尾与空态、390 筛选条布局）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only core,directory,responsive`：通过（记录表/详情页既有条件筛选与统一筛选条回归；按清单勾选进入/退出/移除仅看已选 chip 保留选择；条件面板与 390 布局回归）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过；后端 367 用例全通过；Lint/编译/Pyright/构建/API 冒烟通过；`live-service` 端口 8600 最新、113 条 METHOD/path 一致；11 个视觉组全通过；`elapsed_s=84.33`）。
  - skills 真源校验：`check-skills.py --no-harness --strict` 与 `check-links.py` 通过（58 个 skill、1830 个内部链接、0 问题；未提交）。
  - 真实实例只读走查：`http://127.0.0.1:8600/zones`（PID 24172，原配置/绑定/免密模式不变，`serve-webui.ps1 -Status -RequireFresh` 通过）点击“待激活”卡片后表内显示 `已筛选 | 状态 等于 待激活 | 筛选后 1 / 全部 910 个域名 | 清除全部筛选`，表尾显示 `第 1–1 条，共 1 条（筛选前 910 条）`，0 个新增 `/api/v1/` 请求；条件面板状态为原生行（字段 `status`、操作符 `equals` 禁用、值 `pending`、带移除按钮），无固定槽/额外下拉，条件行字段为 域名/账号/状态/Zone ID/Nameservers，添加第二行时其状态选项禁用；390 无横向溢出（`scrollWidth - innerWidth = -15`）且筛选条在视口内；1440/390 零 `pageerror`。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/zones-filter-sync-1440.png`、`zones-condition-status-panel-1440.png`（待激活状态行 + 添加条件后的第二行）、`zones-filter-sync-390.png`。
- 未运行项与原因：未在真实实例触发同步或任何 Cloudflare 写入；同步与写入交互继续由浏览器路由拦截测试覆盖。未做人工读屏软件实测；键盘与焦点由 Playwright 覆盖。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本变更规格替代已否决的“固定状态槽”中间版；[specs/zones-kpi-notices.md](zones-kpi-notices.md) 的卡片/通知/工具菜单规则继续有效，其“状态筛选独立于条件层/状态同字段重叠”描述由本记录替代。文档正本 [TABLE_DESIGN.md](../TABLE_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md) 已同步；skills 真源更新 `action-ia-audit.md`、`filter-presets.md`、`frontend-design/SKILL.md`、`admin-console-design/SKILL.md` 与索引（未提交，等待确认）。
- 反向检查：全部变更文件可追溯 AC-01..AC-06 或测试/文档基础设施理由；无后端接口、契约、同步参数或数据迁移改动；未触碰用户未跟踪的原型稿与 skills 仓库既有无关未提交改动。
- 后续变更：[specs/zones-more-status-removal.md](zones-more-status-removal.md) 已移除表格与卡片视图“更多操作”弹窗中的状态下拉分区；本记录中“更多下拉/更多操作状态下拉”作为筛选入口的描述由该记录替代，状态筛选现由概览状态卡（全部/待激活/待迁移）与条件面板原生“状态”条件行（完整 6 种状态）承担；单一状态源、原生条件行与筛选回显规则继续有效。
