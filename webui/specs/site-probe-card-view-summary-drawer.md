## site-probe-card-view-summary-drawer 网站拨测站点清单卡片视图、单行分档工具栏与摘要抽屉

### 状态

- 状态：VERIFIED（2026-12-31 用户验收通过；构建、定向与全量验证及真实实例只读走查通过；行操作入口已由后续规格替代）；本规格的行操作入口（原行内“立即拨测/详情/移出”文字按钮、卡片底部动作行与行内详情直达）已由后续规格 [site-probe-row-quick-actions.md](site-probe-row-quick-actions.md) 完整收敛为 `76px` 单 `⋯`、主机名悬停/聚焦气泡、右键菜单、卡片头部 `⋯` 与 `buildSiteActions` 单一动作源，其余视图/密度/工具栏/摘要字段/两级交接规则继续有效。
- 日期：2026-12-31
- 风险/等级：T2 / L2；理由与影响面：仅改动前端 `SiteProbesPage`、共享摘要抽屉/样式与浏览器验收；不改后端、API、数据库、认证与拨测执行语义；复用域名管理页已验收的视图/密度/工具栏分档/底部弹窗/摘要抽屉原语，并需回归共享抽屉与卡片样式。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：让网站拨测的站点清单页签符合当前表格/卡片/摘要抽屉规范；把表格视图工具栏收敛为单行分档 + “更多操作”浮层；卡片视图改为简洁/详细摘要卡 + 摘要详情面板 + 完整站点详情两级结构。
- 用户/角色：单机单用户运维人员，在桌面与窄屏上筛选、对比、快速查看多个拨测站点并进入完整详情或执行单站动作。
- 成功结果：
  - 未手动选择时 `≤800px` 默认卡片、`>800px` 默认表格；手动选择后写入 `cf-site-probes-view-mode` 并跨断点保持；只挂载一种视图 DOM。
  - 工具栏所有宽度单行，按容器实际宽度分档，内联动作与“更多操作”同源互斥；`≤800px` 搜索收为图标按钮 + 底部搜索弹窗，`>800px` 保留内联搜索。
  - 卡片支持简洁/详细密度，密度键 `cf-site-probes-card-display-mode` 与视图偏好独立；默认简洁，详细模式固定顺序展示全部业务字段与原始状态并忽略列显隐/顺序；密度入口只在卡片视图的“更多操作”中呈现“卡片显示”分区。
  - 点击表格行/主机名、卡片非交互区域/主机名或简洁卡“更多字段与操作”打开摘要抽屉：宽屏为非模态分层右侧覆盖抽屉，窄屏为模态底部弹窗；摘要字段按当前显示选项可见列顺序展示（主机名作标题、状态置顶、隐藏列不出现），打开期间随实时投影数据更新；提供“查看完整详情”“立即拨测”“打开网站”“移出清单”动作。
  - 表格行内“详情”、卡片行内“详情”已由 [site-probe-row-quick-actions.md](site-probe-row-quick-actions.md) 收敛为行快捷操作/摘要的“查看完整详情”并打开完整站点详情弹窗；从摘要进入完整详情或移除确认时先退出摘要、卸载后再打开目标层，不叠层、焦点不掉 `body`，关闭后回焦原触发元素；原行被移除时提供合理回退。
  - 既有搜索、结论筛选、条件筛选、排序、列宽/列顺序/显示选项、跨页选择、批量条、导出、刷新、详情与移除能力保持既有语义，不新增请求、不写 URL、零 `pageerror`。

### 范围

- 包含：
  - `/probes` 站点清单页签（`SiteProbesPage`）的视图切换、卡片简洁/详细密度、单行自适应工具栏与“更多操作”/窄屏搜索弹窗、行/卡片摘要抽屉与两级交接。
  - 共享原语扩展：`SideSummaryDrawer` 增加摘要类型/站点 data 属性、默认关闭文案与外链/危险动作支持（保持域名管理页 `data-zone-summary*` 锚点与行为兼容）；`table-sheets.css` 卡片协议与工具栏规则扩展到 `.site-probes-page`。
  - 浏览器验收用例、变更规格与设计/特性/操作/决策/前端 README 文档同步。
- 不包含：
  - 不改造拨测记录、历史分析、出口配置三个页签，不改造概览 KPI 卡片与自动拨测卡片。
  - 不增加后端接口、数据持久化、权限或真实 Cloudflare 写入；不改变拨测执行、重试、轮次与设置保存语义。
  - 不引入域名管理页的账号范围、按清单勾选、仅看已选、催激活等能力。
  - 不提供第三态“自动”视图按钮或独立恢复默认视图入口（清除本地存储键回到断点默认）。
- 后续阶段：如需把本套卡片/摘要协议推广到拨测记录或历史分析，另建变更记录与回归。
- 支持范围：现有桌面/移动验收视口（1440/1280/1024/801/800/768/390/320）；浅色与深色主题；`prefers-reduced-motion: reduce`；Chromium 浏览器验收；入口体积预算 minified ≤450 kB / gzip ≤140 kB。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 视图偏好键 `cf-site-probes-view-mode`（`"table"`/`"card"`），卡片密度键 `cf-site-probes-card-display-mode`（`"compact"`/`"detailed"`），与列偏好键 `cf-site-probes-cols` 独立；合法显式偏好优先于断点默认，非法值/读取异常回退断点默认（密度回退简洁），写入失败保留本次会话内存态。
  - 只挂载一种视图 DOM；切换视图/密度不重置或修改搜索、筛选、条件、排序、页码、每页条数、跨页选择与列偏好，不发额外 API 请求，不写 URL。
  - 行/卡片点击只响应非交互区域；复选框、链接、按钮、标签与文本选择不得触发抽屉；打开/切换摘要不打断列表滚动与点击。
  - 摘要抽屉打开不改变主内容布局宽度（不设置 body 推挤类、不迁移列表/分页状态）；宽屏无遮罩、无焦点陷阱，允许适度阴影、`:focus-within` 强调与活动行/卡片高亮；宽屏点击抽屉外部非触发区域默认关闭且不抢焦点，点击内部不关闭，点击另一行/卡片摘要触发器切换内容且不重挂载；Esc/关闭按钮关闭后回焦当前行/卡片名称按钮；窄屏模态底部弹窗锁背景滚动、焦点圈定并在遮罩/Esc/关闭后回焦触发元素。
  - 摘要字段：标题为主机名，头部状态徽标（状态列可见时置顶）；其余字段严格按当前显示选项的可见列顺序展示，隐藏列不出现；打开期间随实时投影数据更新；摘要动作与行快捷操作/详情入口同源（`buildSiteActions`）：`查看完整详情` 打开既有 `SiteProbeSiteDetailDialog`，`立即拨测` 复用单站拨测与忙/占用禁用规则且不关闭摘要，`打开网站` 为 `target="_blank" rel="noopener noreferrer"` 外链，`移出清单` 复用移除确认弹窗并遵循进行中禁用规则。
  - 两级交接：点击摘要“查看完整详情”/“移出清单”先令摘要进入 `closing` 并经动画结束或超时兜底退出，`onExited` 后再打开完整详情/移除确认；不叠层；模态打开前焦点位于原触发元素，关闭后回到原触发元素；原行/卡片已移除时回退到当前列表首个站点触发元素或页面回退按钮，焦点不掉 `body`；`prefers-reduced-motion` 保持顺序与终态。
  - 单行工具栏：`flex-wrap: nowrap`，按容器宽度三档（阈值按实际标签与间距标定，最终以实测为准）；内联动作与更多弹窗动作同源互斥；窄屏搜索收为图标按钮 + 底部搜索弹窗（自动聚焦、输入实时更新过滤、清除后回焦输入、Enter/完成/Esc/遮罩关闭并回焦触发按钮、激活态与可访问名），`>800px` 保留带清空按钮的内联搜索；卡片视图无独立顶部控制条/状态行。
  - 卡片视图：简洁默认，仅保留身份、状态徽标、原因与最近拨测摘要及显式“更多字段与操作”入口，不内联展开；详细模式固定顺序展示全部业务字段与原始状态并忽略列显隐/顺序且无展开入口；字段用 `dl/dt/dd` 保留可见标签；宽屏多列网格、`≤800px` 单列。
  - 表格视图：保留表头排序、表头列宽/列序/显示选项；行操作入口已按 [site-probe-row-quick-actions.md](site-probe-row-quick-actions.md) 收敛为 `76px` 单 `⋯`、主机名气泡与右键菜单，`立即拨测`/`详情`/`移出` 的 data 属性保留在菜单项，行外链 `data-site-probe-open-site` 保留；卡片视图“更多操作”提供排序、卡片显示、列表视图切换（未内联时）、选择本页全部/取消、条件筛选/显示选项/选择范围（紧凑档）、仅看异常、刷新与导出 CSV 等价入口。
- 错误与恢复：
  - `localStorage` 不可用/损坏按默认渲染，不阻塞列表；`ResizeObserver` 不可用回退首次宽度分档且所有动作仍可在更多弹窗到达。
  - 当前摘要站点从 `displaySites` 消失（被删除/清单不可用）时自动关闭抽屉；退出动画期间保留快照内容。
  - 抽屉窄屏与宽屏切换时同一数据/状态只切换展现形态，不复制内容状态；关闭/遮罩/Esc 退出中重复触发只收尾一次。
  - 原操作失败沿用既有 Toast/内联提示，不伪造成功；不新增回滚或后端状态。
- 质量目标：320/390/801/800/1024/1280/1440 无页面级横滚；工具栏单行高度一致；`≤800px` 卡片单列（`@media (max-width: 800px)`）；抽屉不遮挡主操作导致不可恢复；深色/减少动效下结构与焦点正常；零 `pageerror`；构建体积不超预算。
- Oracle：
  - skill：`adaptive-responsive-guide/references/table-to-card.md`、`admin-console-design/references/tables.md`、`frontend-design/references/modal-window.md`、`web-app-testing` 与 `ai-verified-delivery` 验收基线。
  - 本项目既有实现与验收：`ZonesPage` 的卡片/工具栏/摘要抽屉接线、`webui/TABLE_DESIGN.md`、`webui/frontend/tests/browser_accept_lib/suites/{zones,probe}.py`。

### 验收条件

- AC-01 [MUST] Given 未保存 `cf-site-probes-view-mode`，When 视口从 >800 缩到 ≤800 或反向，Then 站点清单自动在表格/卡片间切换；When 用户通过可达的“表格视图/卡片视图”切换控件点击任一选项（含当前项），Then 写入显式值，刷新、重新打开与跨断点保持该选择；非法值、缺失存储或读写异常回退断点默认且不阻塞；切换只挂载一种视图，保留搜索、筛选、条件、排序、页码、每页条数、跨页选择与列偏好，不额外请求、不写 URL、不重置页码。
- AC-02 [MUST] Given 卡片视图，When 查看卡片与“更多操作”，Then 无独立顶部控制条/状态行；简洁默认仅显示身份、状态徽标、原因与最近拨测摘要及“更多字段与操作”入口，点击入口或卡片/主机名打开摘要抽屉且不内联撑开网格；详细模式按固定顺序展示全部业务字段与原始状态、忽略列显隐/顺序且无展开入口；密度选择位于“更多操作”的“卡片显示”分区且仅卡片视图渲染，选择后立即生效、关闭浮层并回焦“更多”；`cf-site-probes-card-display-mode` 独立持久化，非法值/读取异常回退简洁、写入失败保留会话内存态；宽屏多列、≤800 单列，无页面横滚。
- AC-03 [MUST] Given 320/390/801/800/1024/1280/1440 视口，When 打开站点清单页签，Then 工具栏始终单行且页面无横向溢出；按容器宽度分档内联条件筛选/显示选项/选择范围/视图切换，内联项不在更多弹窗重复；更多操作桌面锚定气泡/窄屏底部弹窗，含排序（表格视图排序下拉 + 重置排序，卡片视图排序下拉）、仅看异常、刷新、导出 CSV 与未内联的视图/显示/筛选/选择/卡片本页全选动作；≤800 搜索图标按钮打开底部搜索弹窗（自动聚焦、输入实时更新过滤、清除后回焦输入、Enter/完成/Esc/遮罩关闭并回焦触发按钮、激活态与可访问名），>800 保留带清空按钮的内联搜索；卡片视图无独立控制条且全部列表头等价入口可达。
- AC-04 [MUST] Given 表格或卡片中某站点，When 点击非交互区域或可键盘访问的主机名按钮/简洁卡“更多字段与操作”，Then 打开摘要抽屉：>800px 为固定右侧非模态覆盖层（`role=dialog aria-modal=false`，无遮罩、无 body 让位/滚动锁、不自动聚焦/困焦点、主内容宽度不变、阴影与聚焦层次可见、层级低于气泡与模态）；≤800px 自动切换为模态底部弹窗（遮罩、焦点圈定、正文内滚、底部动作可达）；标题为主机名、头部状态徽标、字段按当前显示选项可见列顺序且隐藏列不出现、打开期间随实时投影更新；动作“查看完整详情/立即拨测/打开网站（新标签外链）/移出清单（危险）”可用性与行快捷操作同源（`buildSiteActions`）；点击勾选框、链接、按钮、标签或拖选文本不触发；行快捷操作与右键菜单入口见 [site-probe-row-quick-actions.md](site-probe-row-quick-actions.md)。
- AC-05 [MUST] Given 摘要抽屉打开某站点，When 点击抽屉内部、点击外部非触发区域（如搜索框）或点击另一行/卡片摘要触发器，Then 点击内部不关闭；宽屏点外默认关闭且不抢实际点击目标焦点；点击另一行/卡片直接切换内容且不重挂载、不重播进入、活动标识同步；Esc/关闭按钮关闭后回焦当前行/卡片触发元素；≤800px 模态遮罩/Esc/关闭仍关闭并回焦触发元素；当前站点被删除或列表不可用时自动关闭。
- AC-06 [MUST] Given 摘要抽屉打开某站点，When 点击“查看完整详情”或“移出清单”，Then 摘要先进入 `closing` 并经动画结束/超时退出，卸载后才打开完整详情弹窗或移除确认弹窗，不叠层、焦点不掉 `body`；关闭/取消目标弹窗后焦点回原行/卡片触发元素；从摘要移出并确认后原行/卡片消失时焦点回退到当前列表首个站点触发元素或页面回退按钮；`prefers-reduced-motion: reduce` 下保持相同顺序与终态；摘要内“立即拨测”保持摘要打开并复用占用/忙态禁用。
- AC-07 [MUST] Given 既有站点清单能力，When 切换视图/密度、打开/关闭/切换摘要抽屉或执行搜索、结论筛选、条件筛选、排序、列宽、列顺序、显示选项、选择范围、跨页选择、批量条、导出、刷新、详情、移除与单站拨测，Then 全部行为保持既有语义且无新增 API 请求、零 `pageerror`、无页面横滚；深色主题与 `prefers-reduced-motion: reduce` 下结构/顺序/焦点不变。
- AC-08 [MUST] Given 本次改动，When 运行前端构建、受影响浏览器 `probe`/`zones` 套件与全量 `tools/verify.ps1`，Then 全部通过且入口体积不超预算；`SITE_PROBE_DESIGN.md`、`TABLE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与本规格同步；真实常驻实例加载最新构建并完成只读走查（确认 `/probes` 视图切换、更多操作、摘要抽屉与真实接口读取；不向真实 Cloudflare 写入）。

### 设计说明（如适用）

- 设计文档/ADR：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)；本规格补充下列关键决策与机制图。
- 参考实现与复用清单（动手门禁）：
  - 参考实现：`ZonesPage` 的单行分档工具栏、卡片简洁/详细协议、`SideSummaryDrawer` 摘要抽屉与两级焦点交接接线；共享 `ToolbarMoreSheet`、`CardListOptions`、`TableDisplayControl`、`SelectionScopeControl`、`BottomSheetDialog`、`useViewMode`、`useCardDisplayMode`、`useToolbarTier`、`SideSummaryDrawer`。
  - 复用原语：现有表头/列宽/列序/显示选项/条件筛选/表尾/锚定气泡/回焦协议；`useStickyFooterHeight`、`useDialogFocus`、Toast 与既有状态快照。
  - 差异：站点清单不引入账号范围/按清单勾选/仅看已选/催激活；工具栏无账号选择器，阈值按站点标签实测重新校准；摘要字段跟随当前显示选项可见列顺序，状态徽标置顶，其余动作复用站点行快捷操作 `buildSiteActions`；`SideSummaryDrawer` 仅做向后兼容的 data 属性/外链/危险样式扩展。
- 关键决策：
  1. **视图与密度状态**：`useViewMode("cf-site-probes-view-mode")`（默认 `(max-width: 800px)`）与 `useCardDisplayMode("cf-site-probes-card-display-mode")`；未显式选择时跟随断点，点击即显式持久化；页面按 `viewMode` 条件渲染表格或卡片一套 DOM；卡片样式不依赖窄屏媒体查询才生效，仅列数在 `≤800px` 收为单列。
  2. **工具栏分档**：工具栏 `zones-toolbar zones-toolbar-single site-probe-toolbar`，`useToolbarTier` 观察容器宽度并受 `isNarrow` 强制紧凑；紧凑 = 搜索（窄屏图标按钮）/内联搜索 + 更多；中档 = + 条件筛选 + 显示选项 + 选择范围；宽档 = + 视图切换；更多弹窗承载排序（卡片 `CardListOptions` / 表格排序下拉）、仅看异常、重置排序（已排序时）、卡片本页全选（卡片视图）、刷新、导出 CSV、未内联的条件/显示/选择/视图切换以及卡片显示分区；内联面板与更多弹窗通过 `moreTriggerRef` 锚定/回焦。
  3. **摘要抽屉**：沿用 `SideSummaryDrawer`；`summaryKind="site"` 输出 `data-summary-kind="site"`、`data-site-summary`、`data-site-summary-site`，保留 `data-zone-summary*` 仅用于域名页；宽屏沿用非模态分层覆盖（无遮罩/不让位/不抢焦点/点外关闭不抢焦点），窄屏沿用模态底部弹窗；摘要字段 `host` 作标题、`verdict` 作顶部状态徽标、其余可见列按当前列顺序生成 `fields`；关闭时保留快照与 `closing` 状态。
  4. **行/卡片点击与可访问性**：行/卡片 `onClick` 在目标处于 `a/button/input/label/select/textarea/[role='button']` 或存在文本选区时直接返回；主机名按钮作为键盘入口并带 `aria-haspopup="dialog"`/`aria-expanded`；简洁卡“更多字段与操作”按钮同样打开摘要；`data-site-row`/`data-site-card`/`data-site-id`/`data-active`/`data-display-mode` 与行快捷操作 data 属性按后续规格在菜单项保留。
  5. **两级交接与焦点**：摘要动作先设置交接意图并令 `summaryOpen=false` 进入 `closing`；`SideSummaryDrawer` 动画结束/超时调用 `onExited` 后清理摘要，先同步聚焦原触发元素再设置 `detailSiteId`/`removeSites`，使 `useDialogFocus` 捕获有效 `previousFocus`；关闭目标弹窗自然回焦原触发元素；原行/卡片移除时通过移除跟踪与 `[data-focus-fallback]` 回退到当前列表首个站点触发元素或“添加站点”按钮；`prefers-reduced-motion` 仍走 `closing` 与超时兜底保持顺序。
  6. **数据不变**：无后端/接口/数据库改动；所有筛选/排序/分页/选择/批量/导出/详情/移除逻辑继续由 `SiteProbesPage` 现有状态与 hooks 承载，仅调整展示与交互入口。
- 机制图：

```mermaid
flowchart TD
  A["进入 /probes 站点清单"] --> B{"localStorage 有合法 cf-site-probes-view-mode?"}
  B -- "是（table/card）" --> C["采用显式视图"]
  B -- "否 / 非法 / 读取异常" --> D{"视口 ≤800px?"}
  D -- "是" --> E["默认卡片视图（简洁）"]
  D -- "否" --> F["默认表格视图"]
  C --> G["按 viewMode 仅挂载一种视图"]
  E --> G
  F --> G
  G --> H["单行工具栏：useToolbarTier 分档<br/>内联动作 / 更多操作气泡或底部弹窗 / ≤800 搜索弹窗"]
  H --> I["视图/密度切换：独立持久化，保留筛选/排序/分页/选择/列偏好"]
  G --> J{"点击表项非交互区/主机名/更多字段与操作"}
  J --> K{">800px?"}
  K -- "是" --> L["非模态分层右侧摘要抽屉<br/>点外关闭不抢焦点/切行不重挂载"]
  K -- "否" --> M["模态底部摘要弹窗<br/>遮罩 + 焦点圈定 + 正文内滚"]
  L --> N["摘要字段按可见列顺序（主机名标题/状态置顶）+ 动作"]
  M --> N
  N --> O{"查看完整详情 / 移出清单"}
  O --> P["摘要 closing → 退出 → onExited"]
  P --> Q["回焦原触发元素 → 打开完整详情或移除确认"]
```

```mermaid
sequenceDiagram
  actor U as 用户
  participant P as SiteProbesPage
  participant D as SideSummaryDrawer
  participant M as SiteDetailDialog / SiteRemoveDialog
  U->>P: 点击行/卡片/主机名/更多字段与操作
  P->>D: summarySiteId + summaryOpen（同一挂载）
  Note over P,D: >800px 非模态覆盖层；≤800px 模态底部弹窗
  U->>D: 点击“查看完整详情”或“移出清单”
  D->>P: 记录交接意图，summaryOpen=false → closing
  D->>P: 动画结束/超时 → onExited
  P->>P: 聚焦原触发元素并清理摘要
  P->>M: 挂载完整详情/移除确认（previousFocus=原触发元素）
  U->>M: 关闭/取消/确认
  M-->>P: 卸载并按焦点规则回到原触发元素或回退目标
```

- 失败与回滚：存储/ResizeObserver 不可用按默认降级；抽屉动画缺失由超时兜底；仅前端展示层与文档改动，回退相关提交即可恢复，无数据迁移。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 变更规格与设计/测试追溯确认 | AC-01..AC-08 | 人工审阅本规格与已确认取舍 | 本规格 | PASS |
| T-02 共享层扩展：`SideSummaryDrawer` 泛化/外链/危险动作、`BottomSheetDialog` 语义属性与共享卡片样式 | AC-04, AC-05, AC-06 | 构建 + `zones` 套件回归 | 构建通过；`zones` 45.83s PASS（最终全量复验 PASS） | PASS |
| T-03 `SiteProbesPage` 视图/密度/工具栏/卡片/摘要抽屉与两级交接接线 | AC-01..AC-07 | 构建 + `probe` 套件 | 构建通过；`probe` 85.84s PASS（最终全量复验 PASS） | PASS |
| T-04 浏览器验收更新与新增覆盖（视图/密度/工具栏/摘要/交接/响应式） | AC-01..AC-07 | `browser_accept.py --only probe --jobs 1` 与 `--only zones --jobs 1` | 两套件 PASS；新增密度持久化/非法与读写异常、宽窄摘要、两级交接、减少动效与多视口工具栏断言 | PASS |
| T-05 文档同步、全量验证与常驻实例只读走查 | AC-08 | `tools/verify.ps1`、`serve-webui.ps1 -Status -RequireFresh`、只读走查 | 全量 9/9 PASS（`VERIFY PASS`）；8600 最新且只读走查 1440/800/390 通过 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | table-to-card.md / 本规格 | `SiteProbesPage.tsx`、`useViewMode.ts` | 浏览器 `probe`（默认 1440/1280/1024/801 表格与 800/768/390/320 卡片、手动持久化与跨断点、单挂载、状态保持） | 2026-12-31 工作区 | PASS |
| AC-02 | table-to-card.md / tables.md | `SiteProbesPage.tsx`、`CardListOptions.tsx`、`useCardDisplayMode.ts`、`table-sheets.css` | 浏览器 `probe`（简洁/详细字段顺序、列显隐、独立持久化、非法/读写异常回退与会话内存态、1440 多列/窄屏单列） | 2026-12-31 工作区 | PASS |
| AC-03 | tables.md / adaptive-responsive-guide | `ToolbarMoreSheet.tsx`、`BottomSheetDialog.tsx`、`useToolbarTier.ts`、`SiteProbesPage.tsx` | 浏览器 `probe`（320/390/800/801/1024/1280/1440 单行分档与无溢出、内联/更多互斥、搜索底部弹窗、更多操作入口） | 2026-12-31 工作区 | PASS |
| AC-04 | 本规格 / modal-window.md | `SideSummaryDrawer.tsx`、`SiteProbesPage.tsx`、`table-sheets.css` | 浏览器 `probe`（宽屏非模态形态、窄屏模态弹窗、字段顺序/隐藏列、实时更新、动作与属性、点击守卫、行快捷操作菜单详情入口（后续规格）） | 2026-12-31 工作区 | PASS |
| AC-05 | 本规格 / modal-window.md | `SideSummaryDrawer.tsx`、`SiteProbesPage.tsx` | 浏览器 `probe`（内部不关闭、点外不抢焦点、切行不重挂载、Esc/关闭回焦、窄屏遮罩、移除后自动关闭） | 2026-12-31 工作区 | PASS |
| AC-06 | 本规格 / AGENTS.md | `SiteProbesPage.tsx`、`SideSummaryDrawer.tsx`、`useDialogFocus.ts` | 浏览器 `probe`（两级交接顺序、MutationObserver 无叠层、焦点链、移出后回退、减少动效、摘要内立即拨测与忙态禁用） | 2026-12-31 工作区 | PASS |
| AC-07 | 既有设计文档与验收 | 全部改动 | 浏览器 `probe`/`zones` 与全量 `tools/verify.ps1`（390 后端单测、全量浏览器组） | 2026-12-31 工作区 | PASS |
| AC-08 | SPEC_WORKFLOW / AGENTS.md | 文档、测试、运行实例 | `tools/verify.ps1` 9/9 PASS；`serve-webui.ps1 -Status -RequireFresh`；真实 8600 只读走查 1440/800/390 | 2026-12-31 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/新增覆盖 | AC-01..AC-07 | 迁移旧卡片/工具栏定位器到新分档/更多/摘要协议；新增密度持久化/非法回退、宽窄摘要与两级交接、工具栏各视口断言；保留既有筛选/选择/排序/导出/详情/移除语义断言 |
| `webui/frontend/src/components/table/SideSummaryDrawer.tsx` | 行为/共享原语扩展 | AC-04, AC-05, AC-06 | 向后兼容域名页；新增 `summaryKind`/data 属性、外链与危险动作；`zones` 套件回归 |
| `webui/frontend/src/components/table/BottomSheetDialog.tsx` | 共享原语扩展 | AC-04 | 新增可选 `dataAttributes` 透传（摘要窄屏弹窗根节点输出 `data-summary-kind`/`data-site-summary*`），不改变既有调用与焦点/退出行为 |
| `webui/frontend/src/styles/table-sheets.css` | 样式 | AC-02, AC-04, AC-05 | 卡片协议扩展至 `.site-probes-page`；保持 `.zones-page` 既有视觉与几何 |
| `webui/frontend/src/styles/site-probes.css` | 样式 | AC-02, AC-03, AC-04 | 清理旧 1023px 卡片/工具栏覆盖；补充活动行与卡片字段换行样式；保留拨测记录面板所需样式 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS 343.18 kB（gzip 104.92 kB，预算 450 kB / 140 kB），`SiteProbesPage` 151.14 kB、`ZonesPage` 283.69 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1` → `BROWSER PASS`，85.84s，退出码 0（含新增卡片密度/非法与存储异常/宽窄摘要/两级交接/减少动效/多视口分档断言）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones --jobs 1` → `BROWSER PASS`，45.83s，退出码 0（共享摘要抽屉与卡片样式回归）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 最终 `VERIFY PASS`，9/9 PASS，退出码 0（`backend-unittest` 23 个文件 390 tests OK、`backend-pyright` 0 errors、`frontend-build`、`api-smoke`、`live-service` 端口 8600 最新且 117 个 METHOD/path 一致、`visual-accept` BROWSER PASS、`whitespace-tracked` 通过）；首次全量运行中既有 `tests.test_zone_directory.ZoneDirectoryApiTest.test_cancel_running_preserves_committed_and_cancels_unfinished` 在并发负载下出现时序偶发失败（`409 != 200`），单测重跑及最终全量均通过，未修改该测试。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Status -RequireFresh -Port 8600` 通过（PID 836，`http://localhost:8600/`，绑定 `127.0.0.1`，配置与免口令模式未变，首页引用最新构建 `assets/index-Be2QoAMu.js`）；Playwright 只读加载 `/probes?tab=sites`（910 个站点、每页 50 条）：1440 默认表格、工具栏 `wide` 单行高 53px、无横页滚，行摘要抽屉 `role=dialog aria-modal=false`、固定右侧、阴影可见、无遮罩、不抢焦点、主内容宽度/body 类不变、13 字段与 4 动作、Esc 回焦主机名按钮；更多操作气泡含排序/仅看异常/刷新/导出；卡片视图默认简洁、3 列、详细模式 15 字段；800 默认单列卡片、工具栏 `compact`、搜索图标；390 摘要为 `:modal` 底部弹窗（标题、4 动作、正文内滚、焦点圈内、底部贴合、关闭回焦）。全程 12 次站点接口请求均为 GET、零控制台/页面错误、未执行任何写入。截图保存于 `C:\Users\Administrator\AppData\Local\Temp\opencode\probe-card-view-acceptance\`（`probe_live_table_1440.png`、`probe_live_summary_1440.png`、`probe_live_more_1440.png`、`probe_live_cards_1440.png`、`probe_live_cards_800.png`、`probe_live_summary_390.png`）。
- 未运行项与原因：未向真实 Cloudflare 账号或真实拨测目标提交写入；真实触屏硬件、读屏软件与 Firefox/Safari 未实测；200% 浏览器缩放未单独走查（以 800/390/320 回流与真实 800/390 走查近似覆盖，不宣称实测缩放）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本规格为新增；既有站点清单 1023px 自动卡片与旧卡片全列堆叠设计由本规格替代；旧 `TABLE_DESIGN.md`/`SITE_PROBE_DESIGN.md`/`FEATURES.md`/`USAGE.md`/`DECISIONS.md`/`frontend/README.md` 对应描述已同步；`probe.py` 旧卡片全列断言、工具栏“仅看异常”复选框/卡片本页全选按钮/导出与刷新按钮定位器迁移为“更多操作”与摘要抽屉等价入口，保留既有筛选/选择/排序/导出/详情/移除语义断言并新增覆盖。
- 反向检查：逐项核对变更文件——`SiteProbesPage.tsx`、`site-probes.css`、`table-sheets.css` → AC-01..AC-07；`SideSummaryDrawer.tsx`、`BottomSheetDialog.tsx` → AC-04..AC-06；`probe.py` → AC-01..AC-07；项目文档（`SITE_PROBE_DESIGN.md`、`TABLE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md`）与本规格 → AC-08；既有未跟踪原型 `webui/frontend/prototype/bulk-dock-compare.html`、`webui/frontend/prototype/site-probes-redesign.html` 未触碰。
