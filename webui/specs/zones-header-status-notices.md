## zones-header-status-notices 域名管理页眉状态化、提示铃铛与同步区按需展开

### 状态

- 状态：VERIFIED
- 日期：2026-12-27
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/zones` 表格以上区域的页头、状态行、提示浮层与同步面板折叠形态，不改后端接口、缓存、同步状态机与表内工具栏。
- 采用方式：轻量；复用设计文档/契约：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：用渐进式披露重构域名管理页表格以上区域，把范围、数量与缓存状态收进页眉状态行；把手动同步说明与重要提示收进可点击的提示铃铛浮层；同步面板空闲时只保留单行摘要，运行中或失败时才展开进度与账号明细。
- 用户/角色：单机运维使用者在 `/zones` 浏览、筛选、同步与批量操作域名。
- 成功结果：首屏在表格上方只看到标题、操作、一行状态与一条同步摘要；需要时点击铃铛查看手动模式说明和重要提示，点击“查看详情”才展开同步明细；加载、失败、取消、重试与同步过程仍清晰可恢复。

### 范围

- 包含：页眉状态行（保留范围、域名数、待激活/待迁移、缓存账号覆盖、缓存时间/待更新/未同步、显示计数与加载态）；页眉“重要提示”铃铛浮层（手动/自动拉取说明、同步失败/取消、未同步与待更新账号、待激活/待迁移提示与筛选快捷动作、设置入口）；同步面板空闲收起与运行/失败自动展开；相关样式与浏览器验收。
- 不包含：表内工具栏（账号范围、搜索、条件筛选、显示选项、视图切换、更多操作）的布局与行为；后端接口、同步参数、缓存语义、目录快照结构与性能优化（另出分析结论，确认后实施）。
- 后续阶段：多账号拉取性能优化（账号并发、分页等待等）待分析结论确认后另立变更记录。
- 支持范围：现有 React/Vite 前端、`/zones` 页面；桌面与 1024/768/390 窄屏。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：目录读取仍只读缓存；手动模式不隐式访问 Cloudflare；同步单活动运行、取消/重试/失败保留旧快照与表内工具栏行为不变。
- 错误与恢复：加载态不显示误导性的 0 计数；同步失败、部分失败、取消、未同步与待更新在页眉提示与同步面板中仍可见且可重试/展开；铃铛浮层支持点外关闭不抢焦点、Esc 关闭回焦触发按钮、Tab 边界关闭回焦。
- 质量目标：1440/1024/768/390 无页面横向溢出；提示浮层不越出视口且正文可滚动；运行中同步面板仍显示真实账号计数、并发槽位、重试说明与日志。
- Oracle：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的“前端信息架构与交互”“域名管理页结构”“页内同步面板”；[frontend/README.md](../frontend/README.md) 的跨账号域名目录与加载态说明；既有浏览器验收组 `directory`、`settings`、`zones`、`responsive`。

### 验收条件

- AC-01 [MUST] Given 域名管理页首次加载或切换范围读取目录中，When 页眉渲染，Then 状态行显示“正在读取账号域名…”且数量显示“读取中…”，不出现“0 个域名”或 `0/…` 计数；加载完成后状态行显示当前范围、域名总数、待激活/待迁移（有值时）、已缓存账号覆盖、缓存时间或未同步/待更新信息与“显示 X/Y”筛选计数，不再重复显示“已加载 N 个”。
- AC-02 [MUST] Given 自动拉取关闭且设置已读取，When 页面渲染，Then 页眉状态行显示“自动拉取已关闭 · 手动同步”标签（保留 `data-zones-auto-sync="off"` 与 `data-directory-manual-mode`），黄色严格手动说明长文不再常驻表格上方；打开“重要提示”铃铛浮层后可读到完整严格手动说明与“前往设置”入口。
- AC-03 [MUST] Given 当前范围存在重要提示（同步失败/部分失败/取消、未同步账号、待更新账号、待激活/待迁移域名、手动或自动拉取说明），When 用户点击页眉铃铛，Then 浮层默认收起，打开后按级别列出提示；warning/error 条数显示为铃铛角标，无关注项时不显示角标；待激活/待迁移提示提供“筛选待激活/筛选待迁移”动作并更新状态筛选；铃铛点击切换、点外关闭不抢焦点、Esc 关闭并回焦触发按钮、Tab 离开浮层关闭并回焦，`aria-haspopup="dialog"`、`aria-expanded`、`aria-controls` 正确。
- AC-04 [MUST] Given 同步面板处于空闲（`idle` 或 `done`）且当前范围已有缓存/无活动运行，When 页面渲染，Then 面板默认收起为单行摘要（状态、同步操作、“查看详情”），不渲染进度条、并发槽位、账号明细与同步日志；点击“查看详情”后展开完整摘要（进度条、并发槽位、已读取域名数、用时、上次同步、逐账号明细与同步日志）并可“收起详情”。Given 同步为 `pending`/`running`/`cancelling` 或 `partial`/`failed`/`cancelled`，Then 自动展开完整摘要与明细；全部成功后自动收起；运行中的真实计数、并发槽位、重试等待、取消与重试失败账号行为保持不变。
- AC-05 [MUST] 表内工具栏功能与布局保持不变；页眉与状态行在 1440/1024/768/390 视口无页面横向溢出，提示浮层不越出视口且内容可滚动，取消、重试、刷新、批量操作、导出与顶栏选择器行为不回归。
- AC-06 [MUST] 严格手动空缓存状态、顶栏选择器手动模式提示、设置页切换自动拉取后回到域名管理页的状态与自动同步触发规则保持不变。

### 设计说明（如适用）

- 设计文档/ADR：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的“域名管理页结构”“页内同步面板”；页眉采用状态行 + 页面级“重要提示”铃铛（非全局顶栏通知），同步面板沿用既有 `TASK_PROGRESS_DESIGN.md` 原语。
- 机制图/关键决策/替代方案/失败与回滚：铃铛浮层复用共享 `AnchoredPopover` 与既有图标按钮/状态标签令牌，不新增视觉体系；手动模式说明与提示项由页面已有查询与同步快照计算，不下发写请求；同步面板收起仅条件渲染详情与进度/元信息，不改变状态机与轮询逻辑。铃铛定位为域名管理页页眉的页面级入口，不采用全局顶栏：提示项依赖 `/zones` 的目录/同步/设置查询与当前页面筛选动作，放全局顶栏会导致任意页面加载目录数据或顶栏入口随路由显隐，并与全局“任务与日志”入口混淆；独立横幅弹窗会重新常驻占用表格上方空间，表内工具栏联动超出本次边界。若未来需要跨页面通知中心，另设全局通知数据源与模型。回滚为恢复旧页头与常驻同步面板 JSX/CSS，无数据与接口迁移。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 新增 `ZoneNoticesBell` 与页眉状态行，替换常驻上下文条与黄色手动说明 | 浏览器 `directory`/`settings` 组、1440/390 截图 | VERIFIED |
| T-02 | AC-04 | `ZoneDirectorySyncPanel` 空闲单行收起、展开详情与运行/失败自动展开 | 浏览器 `directory` 组、`zones` 组 | VERIFIED |
| T-03 | AC-01..AC-06 | 更新受影响的浏览器验收选择器/断言并新增铃铛与折叠覆盖 | `tools/verify.ps1` visual-accept 全组通过 | VERIFIED |
| T-04 | AC-05 | 运行构建、`tools/verify.ps1` 与真实实例只读走查 | `tools/verify.ps1` `VERIFY PASS`；8600 只读走查 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | CROSS_ACCOUNT_DESIGN.md、frontend/README.md 加载态 | `webui/frontend/src/pages/ZonesPage.tsx` 页眉状态行 | browser `directory` 加载态/计数；`zones` 状态行 | 2026-12-27 构建 + verify.ps1 | PASS |
| AC-02 | CROSS_ACCOUNT_DESIGN.md 严格手动模式 | `ZonesPage.tsx`、`ZoneNoticesBell.tsx`、`zones.css` | browser `settings` 手动模式与铃铛说明；`zones` 铃铛场景 | 2026-12-27 构建 + verify.ps1 | PASS |
| AC-03 | 本轮确认的页眉状态化 + 铃铛方向 | `ZoneNoticesBell.tsx`、`ZonesPage.tsx`、`zones.css` | browser `directory` 部分失败提示/角标/焦点；`zones` 提示项/筛选/点外/Esc/Tab | 2026-12-27 构建 + verify.ps1 | PASS |
| AC-04 | CROSS_ACCOUNT_DESIGN.md 页内同步面板 | `ZoneDirectorySyncPanel.tsx`、`zones.css` | browser `directory` 收起态不渲染明细、运行中/部分失败/重试/取消/展开收起 | 2026-12-27 构建 + verify.ps1 | PASS |
| AC-05 | TABLE_DESIGN.md、frontend/README.md | `ZonesPage.tsx` 页眉布局、`zones.css` | build、browser `zones`/`responsive`/`core`；1440/1024/768/390 只读走查无横滚、浮层在视口内 | 2026-12-27 构建 + verify.ps1 | PASS |
| AC-06 | CROSS_ACCOUNT_DESIGN.md 手动模式与自动同步 | 既有实现回归 | browser `settings`/`directory`/`link` 全量回归 | 2026-12-27 构建 + verify.ps1 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-01..AC-04 | 保留原同步运行/失败/重试/取消/分页/响应式断言；仅按新 DOM 调整选择器并新增铃铛/折叠断言 |
| `webui/frontend/tests/browser_accept_lib/suites/settings.py` | 行为 | AC-02, AC-06 | 保留严格手动与刷新任务断言；按页眉标签调整等待条件，不弱化原有校验 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为 | AC-03, AC-05 | 补充页眉铃铛交互与状态行窄屏无溢出覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 325.74 kB / gzip 99.06 kB，`ZonesPage` 261.11 kB。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过，`backend-unittest` 323 用例全通过，`live-service` 端口 8600 最新且路由一致，`visual-accept` 全组浏览器验收通过，总耗时 58.42s）。
  - 真实实例只读走查：`http://127.0.0.1:8600/zones` 加载新构建；验证页眉状态行、重要提示铃铛打开/点外/Esc 回焦、同步面板默认单行收起与点击展开、无 `pageerror`；1440/1024/768/390 页面无横向溢出，390 提示浮层位于视口内且列表可滚。
- 未运行项与原因：未对真实 Cloudflare 账号执行手动同步或写入验收（仅只读走查页面缓存与 UI）；多处光标/焦点细节已由 Playwright 与只读走查覆盖，未做人工读屏软件实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更，无旧证据；文档正本 [CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[frontend/README.md](../frontend/README.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md) 已同步。
- 反向检查：全部变更文件可追溯 AC-01..AC-06 或测试/文档基础设施理由；无后端接口、契约或同步参数改动。
