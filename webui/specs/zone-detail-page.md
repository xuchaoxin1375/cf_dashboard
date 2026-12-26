## zone-detail-page 域名详情页与全局任务抽屉

### 状态

- 状态：VERIFIED（历史记录；后续变更见 [zone-bulk-tools-scope.md](zone-bulk-tools-scope.md)：4 个记录级动作已移出勾选触发的批量模式，改为操作栏“批量工具”常驻菜单并支持已选/当前域名全部作用域）
- 日期：2026-12-26
- 风险/等级：T2 / L2；理由与影响面：前端路由、全局范围同步、记录表与批量动作交互、任务抽屉与文档/浏览器验收；不修改 `/api/v1` 契约与后端。
- 采用方式：轻量；复用设计文档/契约：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)

### 目标与用户结果

- 目标：移除独立 DNS 记录页与侧栏入口，把 DNS 记录编辑与复选框批量模式收进域名管理下的二级详情页，并把任务日志拆为全局右侧抽屉。
- 用户/角色：单机单用户运维人员，在域名管理页选择域名后进入详情页查看/编辑 DNS 记录、批量处理记录并查看后台任务。
- 成功结果：点击行“详情”进入 `/zones/:account/:zone` 二级页面（面包屑可返回并恢复列表视图）；记录表、快捷批量条、4 类记录级动作面板与全局任务抽屉可用；刷新/深链/后退行为正确；不向真实 Cloudflare 账号写入。

### 范围

- 包含：`/` 重定向 `/zones`；侧栏移除“DNS 记录”；`ZoneDetailPage` 路由、面包屑、头部 Zone 身份、记录表、单条新增/编辑/删除、复选框批量模式、页面内右侧动作面板、全局 `TaskDrawer`；统一入口（域名管理行、跨账号查找命中、高级页“打开域名详情”）；列表视图恢复；顶栏范围同步；响应式与可访问性；浏览器验收与文档同步。
- 不包含：修改 `/api/v1` 或后端模块；详情弹窗/展开全屏/模态遮罩；跨账号 DNS 批量操作；真实 Cloudflare 写入验收。
- 后续阶段：无。
- 支持范围：现有桌面/移动浏览器验收视口（1440/1280/1024/768/390）；单机单用户模式。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：`/` 重定向 `/zones`；详情路由 `/zones/:account/:zone`；顶栏账号/域名与详情路由同步；列表视图通过 history state 恢复；记录查询/写入沿用既有 `/api/v1/records*` 与 `/api/v1/jobs*` 契约；快捷设为已代理/仅 DNS 只提交 `A/AAAA/CNAME` 且启用代理显式 `ttl: 1`；动作面板按当前域名匹配，已选仅用于预填与核对。
- 错误与恢复：记录加载失败可重试；刷新失败保留旧数据；动作面板返回修改保留草稿、关闭保留已选、重新打开重置草稿；执行失败保留面板与输入；直接深链元信息不可得时显示占位符不阻塞记录加载。
- 质量目标：入口 JS ≤450 kB / gzip ≤140 kB；1440/1280/1024/768/390 无页面横向溢出；`prefers-reduced-motion` 关闭过渡；零 `pageerror`。
- Oracle：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)。

### 验收条件

- AC-01 [MUST] Given 用户打开应用，When 访问 `/`，Then 重定向 `/zones` 且侧栏无“DNS 记录”入口；点击域名行“详情”导航到 `/zones/:account/:zone`，显示面包屑“域名管理 / 域名”、Zone 身份与记录表，初始焦点在页面标题，顶栏同步账号与域名。
- AC-02 [MUST] Given 用户直接打开或刷新 `/zones/t1/example.com`，When 页面加载，Then 详情页恢复并加载记录，从账号域名列表补全 Zone 状态/Zone ID/Nameservers；在详情页通过顶栏切换域名导航到新详情，切换账号返回 `/zones`。
- AC-03 [MUST] Given 用户在域名管理页设置搜索/筛选/分页后进入详情，When 点击面包屑“域名管理”或浏览器后退/刷新，Then 返回 `/zones` 并恢复之前的列表视图与选择；直接深链进入详情后返回默认 `/zones`。
- AC-04 [MUST] Given 详情页加载记录，When 用户操作记录表，Then 搜索、类型/代理/条件筛选、两态排序、列宽与列序、显示选项、分页、卡片视图、导出、单条新增/编辑/删除、加载失败重试与刷新失败保留旧数据均可用；无页签栏；分页底栏固定在记录面板底部；表格仅在自身容器内横滚。
- AC-05 [MUST] Given 用户勾选至少一条记录，When 进入批量模式，Then 显示快捷批量条与 4 张记录级动作卡片；快捷条直接写入已选（仅对可代理类型生效，无可代理类型禁用并说明，混合选择提示跳过，启用代理提交 `ttl: 1`）；改选中内容与删除所选有确认；成功后清空已选；移动端默认折叠动作卡片。
- AC-06 [MUST] Given 用户点击动作卡片，When 打开页面内右侧动作面板，Then 桌面推挤记录区且页面宽度不变、记录表锁定仅可滚动、批量区收起；`<=1024px` 覆盖带内遮罩，`<=768px` 占满记录区；4 类动作表单校验、真实预览、返回修改保留草稿、关闭保留已选、重新打开重置草稿、Esc 仅关闭面板并回焦卡片、执行成功关闭面板清空已选并 Toast 提示任务编号。
- AC-07 [MUST] Given 用户在任意页面或详情页，When 打开任务与日志抽屉，Then 抽屉按 400px 推开/覆盖显示，任务列表、详情、时间线、日志、重跑/取消/下载可用；详情页保持打开；打开任务抽屉收起动作面板，打开动作面板关闭任务抽屉；高级页任务链接直接打开并选中任务。
- AC-08 [MUST] Given 用户从跨账号查找命中或高级页“打开域名详情”进入详情，When 触发入口，Then 关闭查找弹窗并导航到统一详情页（终态清理 `cf-find-batch-scan`，活跃任务保留标识）；高级页浏览器后退可返回原页；其他页面顶栏选择域名不自动打开详情。
- AC-09 [MUST] Given 1440/1280/1024/768/390 视口与深浅色/减少动效，When 使用详情页与动作面板，Then 无页面横向溢出、卡片视图与移动端布局可用、键盘焦点与可访问名称完整、零 `pageerror`。
- AC-10 [MUST] Given 本次前端改动，When 运行构建、路径检查与全量验证，Then 入口体积不超预算、`test_webui_api_paths.py` 通过、`tools/verify.ps1` 全步骤通过且文档与实现同步。
- AC-11 [MUST] Given 本机常驻 WebUI，When 只读走查真实入口，Then 运行实例已加载最新构建，`/zones`、详情页与任务抽屉可访问；不向真实 Cloudflare 账号提交写入。

### 设计说明（如适用）

- 设计文档/ADR：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 机制图/关键决策/替代方案/失败与回滚：见设计文档“信息架构与入口”“机制与状态归属”；关键决策为二级页面替代居中弹窗、页面内动作面板替代弹窗内抽屉、任务抽屉与详情页共存、列表视图通过 history state 恢复、深链元信息通过 `useZones` 补全。替代方案（居中弹窗、独立 `/` DNS 页、弹窗内动作抽屉）及否决理由见设计文档。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 路由/入口/面包屑/顶栏同步 | AC-01, AC-02, AC-08 | `browser_accept.py --only smoke,core --no-shots` | 浏览器验收输出 | PASS |
| T-02 列表视图恢复与深链 | AC-02, AC-03 | `browser_accept.py --only core --no-shots` | 浏览器验收输出 | PASS |
| T-03 记录表与单条操作 | AC-04 | `browser_accept.py --only core --no-shots` | 浏览器验收输出 | PASS |
| T-04 批量模式与动作面板 | AC-05, AC-06 | `browser_accept.py --only core,responsive --no-shots` | 浏览器验收输出 | PASS |
| T-05 全局任务抽屉与共存 | AC-07 | `browser_accept.py --only core --no-shots` | 浏览器验收输出 | PASS |
| T-06 响应式/可访问性 | AC-09 | `browser_accept.py --only responsive --no-shots` | 浏览器验收输出 | PASS |
| T-07 构建/路径/全量验证 | AC-10 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` | 9/9 PASS（`VERIFY PASS`）；构建入口 362.81 kB / gzip 111.77 kB | PASS |
| T-08 真实实例只读走查 | AC-11 | `serve-webui.ps1 -Status -RequireFresh` + 只读页面走查 | 端口 8600 最新；Playwright 只读走查 15/15 PASS、零 console/pageerror；截图 `C:\Users\Administrator\AppData\Local\Temp\opencode\real_walkthrough\` | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | ZONE_DETAIL_DESIGN.md / DECISIONS.md | `src/App.tsx`、`src/app/AppRoutes.tsx`、`src/pages/ZonesPage.tsx`、`src/pages/ZoneDetailPage.tsx` | smoke/core 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-02 | ZONE_DETAIL_DESIGN.md | `src/pages/ZoneDetailPage.tsx`、`src/App.tsx`、`src/shared/zoneDetail.ts` | core 深链/顶栏切换/后退 | 2026-12-26 工作区 | PASS |
| AC-03 | ZONE_DETAIL_DESIGN.md | `src/pages/ZonesPage.tsx`、`src/shared/zoneDetail.ts` | core 面包屑恢复搜索 | 2026-12-26 工作区 | PASS |
| AC-04 | TABLE_DESIGN.md / ZONE_DETAIL_DESIGN.md | `src/pages/ZoneDetailPage.tsx`、`src/components/RecordsTable.tsx` | core 记录表/单条操作 | 2026-12-26 工作区 | PASS |
| AC-05 | ZONE_DETAIL_DESIGN.md | `src/components/zone-detail/BulkMode.tsx`、`src/pages/ZoneDetailPage.tsx` | core/directory 快捷条与混合类型 | 2026-12-26 工作区 | PASS |
| AC-06 | ZONE_DETAIL_DESIGN.md | `src/components/zone-detail/RecordActionDrawer.tsx`、`src/components/inspector/ActionForm.tsx`、`src/pages/ZoneDetailPage.tsx` | core/responsive 动作面板 | 2026-12-26 工作区 | PASS |
| AC-07 | ZONE_DETAIL_DESIGN.md | `src/components/TaskDrawer.tsx`、`src/App.tsx` | core 任务抽屉共存/收起动作面板 | 2026-12-26 工作区 | PASS |
| AC-08 | CROSS_ACCOUNT_FIND_DESIGN.md / ZONE_DETAIL_DESIGN.md | `src/components/FindDialog.tsx`、`src/pages/ZonesPage.tsx`、`src/pages/Advanced.tsx` | core 查找命中/高级页后退 | 2026-12-26 工作区 | PASS |
| AC-09 | ZONE_DETAIL_DESIGN.md / TABLE_DESIGN.md | `src/styles/zone-detail.css`、`src/pages/ZoneDetailPage.tsx` | responsive 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-10 | AGENTS.md / SPEC_WORKFLOW.md | 构建、测试、文档 | `tools/verify.ps1` 9/9 PASS；`npm run build` 入口 362.81 kB / gzip 111.77 kB | 2026-12-26 工作区 | PASS |
| AC-11 | AGENTS.md 常驻服务门禁 | 运行实例 | `serve-webui.ps1 -Status -RequireFresh` + Playwright 只读走查 15/15 PASS | 2026-12-26 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 | AC-01..AC-08 | 详情弹窗断言迁移为二级页面/路由/面包屑/深链/列表恢复/任务抽屉共存；保留原记录、批量、动作表单覆盖并新增深链与恢复断言 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为 | AC-06, AC-09 | 390 动作面板宽度改为与记录区等宽；详情页关闭改为面包屑返回；保留无横滚/卡片/折叠覆盖 |
| `webui/frontend/tests/browser_accept_lib/suites/smoke.py` | 行为 | AC-01 | 详情关闭改为面包屑返回并等待域名管理页 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-05, AC-08 | 查找命中/加载失败/混合类型快捷代理断言迁移到详情页选择器；保留原覆盖 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 新增覆盖 | AC-05 | 记录 `bulk_update_posts` 以断言快捷设为已代理载荷；不改变既有响应语义 |
| `webui/frontend/tests/browser_accept.py` 与 `browser_accept_lib/` 拆分 | 重构 | 测试基础设施（外部并行重构） | 保留原用例覆盖，按业务域拆分；本次只修改对应组模块 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service（端口 8600 最新；运行实例路由一致 104 个 METHOD/path；SPA 首页正常）、visual-accept（全组浏览器验收）、whitespace-tracked。
  - `npm --prefix webui/frontend run build` → 入口 JS 362.81 kB（gzip 111.77 kB），预算 450 kB / gzip 140 kB；`ZoneDetailPage` 68.23 kB、`TaskDrawer` 12.18 kB、`ZonesPage` 213.10 kB、`SiteProbesPage` 65.58 kB、`Advanced` 52.25 kB、`SettingsPage` 22.36 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots` → 全组通过；`--only core,responsive` 带截图通过并人工查看关键截图（`zone_detail_1440.png`、`bulk_mode_1440.png`、`preview_1440.png`、`action_drawer_390.png`、`find_detail_390.png`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File serve-webui.ps1 -Status -RequireFresh` → 端口 8600 最新、WebUI 200、`/api/v1/meta` 通（PID 1532，`http://localhost:8600/`）。
  - 真实实例只读走查（Playwright，1440×900，`http://127.0.0.1:8600/`）→ 15/15 PASS，零 console error / pageerror：`/` 重定向 `/zones`、侧栏无“DNS 记录”、行“详情”进入 `/zones/<account>/<zone>` 详情页、面包屑与 Zone 身份、记录加载、勾选进入批量模式（4 张动作卡片）、动作面板打开、Esc 关闭并回焦触发卡片、任务抽屉在详情页打开且详情保持挂载、Esc 关闭任务抽屉、面包屑返回 `/zones`；未点击任何保存/预览/执行/删除/代理写入按钮。截图位于 `C:\Users\Administrator\AppData\Local\Temp\opencode\real_walkthrough\`（`01_zones.png`、`02_detail.png`、`03_bulk.png`、`04_action_panel.png`、`05_task_drawer.png`、`06_back_zones.png`）。
- 未运行项与原因：未对真实 Cloudflare 账号执行任何写入/预览/执行（按项目约束只读走查）；无其他未运行项。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本次由弹窗方案改为二级页面方案，旧弹窗验收证据失效；已重跑 core/responsive/all 浏览器组（`--no-shots`）与全量 `tools/verify.ps1` 通过。外部并行改动（`tools/verify.ps1` 的 `-VisualSuites`/`-NoShots`、`browser_accept.py` 拆分到 `browser_accept_lib/`、`webui/BACKEND.md`、`webui/DEPLOY.md`、`webui/ZONE_DIRECTORY_REFRESH_DESIGN.md`、`AGENTS.md` 局部）保留未回退。
- 反向检查：逐项核对本次变更文件——前端源码（`App.tsx`、`AppChrome.tsx`、`AppRoutes.tsx`、`Sidebar.tsx`、`Topbar.tsx`、`ZonesPage.tsx`、`Advanced.tsx`、`FindDialog.tsx`、`FindResultTables.tsx`、`RecordsTable.tsx`、`inspector/*`、`table/*`、`types/domain.ts`、`styles/*`、新增 `ZoneDetailPage.tsx`、`TaskDrawer.tsx`、`zone-detail/*`、`shared/zoneDetail.ts`、`zone-detail.css`）→ AC-01..AC-09；删除的旧弹窗/工作台/旧抽屉组件（`FindDetailDialog.tsx`、`Inspector.tsx`、`OperationsDrawer.tsx`、`ScopeBar.tsx`、`Workspace.tsx`、`workspace/*`、`inspector/ActionPicker.tsx`、`inspector/types.ts`）→ 二级详情页与全局任务抽屉替代，AC-01/AC-06/AC-07；测试修改（`browser_accept_lib/suites/{core,responsive,smoke,directory}.py`、`fixtures.py`、`browser_accept.py` 拆分）→ AC-01..AC-09 或测试基础设施重构；文档（`ZONE_DETAIL_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`TABLE_DESIGN.md`、`CROSS_ACCOUNT_*.md`、`README.md`、`webui/README.md`、`webui/frontend/README.md`、`API_CONTRACT.md`、`AGENTS.md`、`ZONE_LIST_REMOVAL_DESIGN.md`）→ AC-10 文档同步；`webui/specs/zone-detail-page.md` → 本变更记录；`webui/frontend/prototype/zone-detail-dialog.html` 保留为历史原型（设计文档已注明最终实现为二级详情页）；`webui/frontend/prototype/site-probes-redesign.html` 为既有未跟踪用户文件，未改动。外部并行改动（`tools/verify.ps1`、`webui/BACKEND.md`、`webui/DEPLOY.md`、`webui/ZONE_DIRECTORY_REFRESH_DESIGN.md`、`browser_accept_lib/` 拆分、`AGENTS.md` 局部）非本次 AC 范围，已保留。
