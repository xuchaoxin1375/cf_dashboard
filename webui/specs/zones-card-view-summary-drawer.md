## zones-card-view-summary-drawer 域名管理列表卡片视图、单行自适应工具栏与摘要抽屉

### 状态

- 状态：IMPLEMENTED（2026-12-27 实现、构建、全量验证与真实实例只读走查通过；按用户验收反馈补充只读邮箱/DNS 摘要、宽屏点外关闭与浮层便捷关闭指导并重跑验证；待用户最终验收；skill 真源新改动待展示 diff 确认后提交推送）
- 日期：2026-12-27
- 风险/等级：T2 / L2；理由与影响面：仅改动前端 `ZonesPage` 与共享表格原语、样式和浏览器验收；不改后端、API、数据库、认证与数据结构；新增共享视图/卡片密度/工具栏分档/底部弹窗/摘要抽屉原语，需同步表格设计文档与 skill。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：让域名管理列表符合当前表格卡片视图规范；点击行/卡片可在右侧查看域名摘要与操作且不打断列表浏览；把“中间抽屉”形态补充为可复用的 skill 规范。
- 用户/角色：单机单用户运维人员，在桌面与窄屏上筛选、对比、快速查看多个域名并切换详情/邮箱/复制等操作。
- 成功结果：
  - 未手动选择时 `≤800px` 默认卡片、`>800px` 默认表格；手动选择后持久化并跨断点保持；只挂载一种视图。
  - 卡片支持简洁/详细密度和宽屏多列/窄屏单列；列表头等价入口（排序、状态、显示选项、条件筛选、按清单勾选、仅看已选、选择本页等）在所有宽度的“更多操作”弹窗可达，卡片视图不显示顶部控制条。
  - 工具栏所有宽度单行，按容器实际宽度分档，行内按钮与更多弹窗同源互斥；不把筛选字段摊成多行。
  - 点击表格行或卡片（或显式“更多字段与操作”）打开右侧摘要抽屉：宽屏为非模态分层覆盖，无遮罩、不推挤主内容、不抢焦点，允许适度阴影与聚焦层次；点击抽屉外部非触发区域默认关闭且不抢焦点，点击内部不关闭，点击另一行切换内容；`≤800px` 转为模态底部弹窗。
  - 摘要抽屉展示域名核心信息与目录快照已有字段，并提供进入详情、邮箱、复制 NS、复制 Zone ID、催激活等动作，行为与既有入口一致。
  - 摘要抽屉补充只读“邮箱转发”与“DNS 记录”摘要分区，优先复用会话缓存，缺失或过期时只读加载并缓存；含加载、失败重试与刷新失败保留缓存状态，不写 Cloudflare。
  - 宽屏摘要抽屉点击外部非触发区域默认关闭且不抢焦点（焦点留在实际点击目标），点击内部不关闭，点击另一行仍切换内容不重挂载；窄屏模态遮罩/Esc/关闭仍关闭并回焦。项目开发指导与相关 skill 补充“轻量普通浮层默认点外关闭，重要/危险/未保存例外”的通用约定。
  - skill 真源补充“中间抽屉（非模态分层侧边对话框）”的适用、约束与验收规范（允许适度阴影与聚焦层次、轻量浮层默认点外关闭且点外不抢焦点，高风险例外）。

### 范围

- 包含：
  - `ZonesPage` 域名管理列表（当前账号与全部账号范围）的卡片/表格视图切换、卡片简洁/详细密度、单行自适应工具栏与“更多操作”/窄屏搜索弹窗、行/卡片点击摘要抽屉。
  - 共享原语新增/扩展：`ViewModeToggle`、`useViewMode`、`CardDisplayModeToggle`、`useCardDisplayMode`、`CardListOptions`、`useToolbarTier`、`ToolbarMoreSheet`/`ToolbarInlineAction`、`planToolbarOverflow`、原生 `<dialog>` 底部弹窗外壳、非模态分层摘要抽屉外壳（新增 `sections` 附加分区槽位）、`ZoneSummarySections` 只读摘要组件、`TableDisplayControl` 受控/隐藏触发扩展、`useEmailRoutingStatus` 可选 `enabled` 参数。
  - `DirectoryZone` 映射目录快照已有可选字段（套餐、类型、暂停、开发模式、创建/激活/修改时间、原始 NS 等）供摘要抽屉展示。
  - 浏览器验收用例、设计/决策/前端 README 等文档同步。
  - `skills-for-developer` 真源补充“中间抽屉”规范、相关引用与浮层默认点外关闭/高风险例外约定；展示 diff 确认后再提交推送。
  - 项目开发指导（`AGENTS.md`、`webui/DECISIONS.md`、`webui/TABLE_DESIGN.md`）记录通用浮层关闭约定。
- 不包含：
  - 不改造 DNS 记录表、网站拨测表的卡片切换/工具栏/抽屉；它们保持既有 `1023px` 自动卡片行为。
  - 不增加后端接口、数据持久化、权限或真实 Cloudflare 写入。
  - 不提供第三态“自动”视图按钮或独立恢复默认视图入口（清除本地存储键回到断点默认）。
  - 摘要抽屉只展示只读邮箱转发与 DNS 记录摘要/预览，不承载记录编辑、邮箱设置写入或完整记录管理；进入详情/邮箱设置仍通过既有路由完成。
  - 本阶段不提供右键菜单、列头值筛、底部弹窗搜索全站统一改造等未影响域名页的能力。
- 后续阶段：如需把本套单行工具栏/卡片/中间抽屉推广到 DNS 记录或网站拨测，另建变更记录与回归；若需摘要抽屉展示 DNS 记录/邮箱实时状态再评估接口与加载态。
- 支持范围：现有桌面/移动验收视口（1440/1280/1024/801/800/768/390/320）；浅色与深色主题；`prefers-reduced-motion: reduce`；Chromium 浏览器验收；入口体积预算 minified ≤450 kB / gzip ≤140 kB。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 视图偏好键 `cf-zones-view-mode`（`"table"`/`"card"`），卡片密度键 `cf-zones-card-display-mode`（`"compact"`/`"detailed"`），与列偏好键 `cf-zones-cols`/`cf-zones-directory-cols` 独立；合法显式偏好优先于断点默认，非法值/读取异常回退断点默认（密度回退简洁），写入失败保留本次会话内存态。
  - 只挂载一种视图 DOM；切换视图/密度不重置或修改 `scope/filter/status/conditions/sort/page/perPage/selection/selectedOnly` 与列偏好，不发额外 API 请求，不写 URL。
  - 行/卡片点击只响应非交互区域；复选框、链接、按钮、标签与文本选择不得触发抽屉；打开/切换摘要不打断列表滚动与点击。
  - 抽屉打开不改变主内容布局宽度（不设置 body 推挤类、不迁移列表/分页状态）；宽屏无遮罩、无焦点陷阱，允许适度阴影、`:focus-within` 强调与活动行/卡片高亮；宽屏点击抽屉外部非触发区域默认关闭且不抢焦点（焦点留在实际点击目标，如搜索框），点击内部不关闭，点击另一行/卡片摘要触发器切换内容且不重挂载/不重播进入；Esc/关闭按钮关闭后回焦当前行名称按钮；窄屏模态底部弹窗锁背景滚动、焦点圈定并在遮罩/Esc/关闭后回焦触发元素。
  - 通用关闭约定：轻量普通气泡/摘要/选择/筛选浮层与普通信息弹窗默认支持点外或遮罩关闭（点外不抢焦点）；破坏性确认、含未保存草稿/修改、重要/危险信息、必须显式确认或不可中断执行的浮层不默认点外关闭，须显式取消/关闭或先确认。
  - 抽屉动作与原行操作同源：`详情`/`邮箱` 使用既有 `zoneDetailPath`、`zoneMeta` 与 `zonesView` state；`复制 NS`/`复制 Zone ID`/`催激活` 复用既有实现、Toast 与禁用/忙态规则。
  - 只读摘要分区：与域名详情页共用 React Query 缓存键 `["email-routing-status", account, zone]`/`["records-bootstrap", account, zone]`；打开抽屉有缓存立即展示，缺失或过期时只发起 GET `/api/v1/email-routing/status` 与 GET `/api/v1/records`（多条记录时沿用 `useRecordsBootstrap` 的本地/服务端分页策略），不发起写入；加载中显示状态，失败无缓存时显示错误与重试按钮，刷新失败有缓存时保留缓存并提示，不遮挡列表切换；DNS 摘要本地模式统计类型分布/代理数并预览前 3 条，服务端大列表模式不伪造全量分布，仅展示总数、提示去详情查看并预览当前页前 3 条。
  - 单行工具栏：`flex-wrap: nowrap`，按工具栏容器 `clientWidth` 三档（阈值按实际标签与间距标定，初始参考 `740/920`，最终以实测为准）；内联动作与更多弹窗动作同源互斥；无动作且无分区不渲染更多；单动作且无附加分区时回放行内并隐藏更多；窄屏搜索收为图标按钮 + 底部搜索弹窗，>800px 保留内联搜索。状态快捷筛选作为“状态”分区进入更多弹窗，不常驻平铺在工具栏。
  - 卡片视图：无顶部控制条/状态说明行；简洁默认，摘要仅保留身份与关键字段，其余字段通过“更多字段与操作”打开同一摘要抽屉；详细模式固定顺序展示全部业务字段与原始状态并忽略列显隐/顺序；卡片在所有宽度使用响应式多列网格（窄屏单列），字段保留键名/标签。
  - skill 补充：`frontend-design/references/modal-window.md` 新增“非模态分层侧边对话框（中间抽屉）”作为抽屉第三形态（允许适度阴影与聚焦层次、轻量摘要默认点外关闭且不抢焦点），并在 `frontend-design/{SKILL.md,references/{modal-window,interaction,checklist}.md}`、`adaptive-responsive-guide`、`admin-console-design` 同步默认便捷关闭与高风险例外；与已有推开式/覆盖式边界说明一致，不把中间抽屉写成模态或推开式。
- 错误与恢复：
  - `localStorage` 不可用/损坏按默认渲染，不阻塞列表；`ResizeObserver` 不可用回退首次宽度分档且所有动作仍可在更多弹窗到达。
  - 筛选/搜索后当前摘要域名不在 `zoneItems`（被删除/换范围/退出）时自动关闭抽屉；仅被筛选临时隐藏时保留并在列表恢复时重新标出当前行；路由离开自动清理。
  - 抽屉窄屏与宽屏切换时同一数据/状态只切换展现形态，不复制内容状态；关闭/遮罩/Esc 退出中重复触发只收尾一次。
  - 原操作失败沿用既有 Toast/内联提示，不伪造成功；不新增回滚或后端状态。
- 质量目标：320/390/801/800/1024/1280/1440/1594 无页面级横滚；工具栏单行高度一致；`≤800px` 卡片单列（`@media (max-width: 800px)`）；抽屉不遮挡主操作导致不可恢复；深色/减少动效下结构与焦点正常；零 `pageerror`；构建体积不超预算。
- Oracle：
  - skill：`adaptive-responsive-guide/references/table-to-card.md`、`admin-console-design/references/tables.md`、`frontend-design/references/modal-window.md`、`web-app-testing` 与 `ai-verified-delivery` 验收基线。
  - 参考实现：`domain-dashboard` 的 `DomainsPage`、`DomainTable`、`ViewModeToggle`、`CardDetailPanel`、`ToolbarMoreSheet`、`FilterBottomSheet`、`CardListOptions`、`use-toolbar-tier`、`toolbar-overflow` 及 `docs/design/domain-*.md`（仅作为同类规范参考，不复制其业务字段、样式类名或后端）。
  - 本项目既有表格原语与验收：`webui/frontend/src/components/table/`、`webui/TABLE_DESIGN.md`、`webui/frontend/tests/browser_accept_lib/`。

### 验收条件

- AC-01 [MUST] Given 未保存 `cf-zones-view-mode`，When 视口从 >800 缩到 ≤800 或反向，Then 列表自动在表格/卡片间切换；When 用户在可达的“表格视图/卡片视图”切换控件点击任一选项（含当前项），Then 写入显式值，刷新、重新打开与跨断点保持该选择；非法值、缺失存储或读写异常回退断点默认且不阻塞；切换只挂载一种视图，保留范围、搜索、状态、条件、排序、页码、每页条数、选择、仅看已选与列偏好，不额外请求、不重置页码。
- AC-02 [MUST] Given 卡片视图，When 用户查看卡片与“更多操作”弹窗，Then 无顶部控制条；简洁默认且字段带可见键名，详细模式按固定顺序展示账号/状态/Zone ID/Nameservers/原始状态并忽略列显隐/顺序且无展开按钮；所有宽度在“更多操作”弹窗可完成排序、状态筛选、显示选项、条件筛选、按清单勾选、仅看已选、选择/取消本页全部、卡片显示简洁/详细与视图切换；宽屏多列、窄屏单列，无页面横滚。
- AC-03 [MUST] Given 320/390/801/800/1024/1280/1440/1594 视口，When 打开域名管理页，Then 工具栏始终单行且页面无横向溢出；账号范围、搜索/搜索图标按钮与右对齐“更多”可达；按容器宽度分档内联条件筛选/显示选项/视图切换，内联项不在更多弹窗重复；无内容不渲染更多、仅剩一个动作且无附加分区时回放行内并隐藏更多；≤800 搜索图标按钮打开底部搜索弹窗（自动聚焦、输入实时更新过滤、清除后回焦输入、Enter/完成/Esc/遮罩关闭并回焦触发按钮、激活态与可访问名），>800 保留带清空按钮的内联搜索；“状态”筛选位于更多弹窗“状态”分区并保持原有清选择/回第 1 页语义；计数在页头/范围摘要与弹窗摘要可见。
- AC-04 [MUST] Given 表格或卡片中某域名行/卡片，When 点击非交互区域或可键盘访问的名称按钮/“更多字段与操作”入口，Then 右侧打开摘要抽屉：>800px 为固定右侧覆盖层（z 轴分层），带适度阴影与聚焦/活动行层次（计算样式 `box-shadow` 不为 `none`、焦点进入抽屉时 `:focus-within` 有强调），但无遮罩、无 body 让位类、无焦点陷阱、主内容宽度不变且抽屉外部（含侧栏与其他行）保持可点击；活动行/卡片有可辨标识；点击另一行/卡片直接切换抽屉内容且不重挂载、不重播进入或关闭；点击勾选框、链接、按钮、标签或拖选文本不触发；Esc 与关闭按钮关闭并把焦点回到当前行/卡片触发元素；≤800px 自动切换为模态底部弹窗（遮罩、焦点圈定、正文可滚动、关闭/Esc/遮罩回焦）；抽屉展示域名、账号、状态、原始状态、Zone ID、Nameservers、目录快照已有字段（缺失省略）与操作：详情、邮箱、复制 NS、复制 Zone ID、催激活（仅 pending/moved 且遵循忙态/禁用）；复制与催激活 Toast/请求与原入口一致；被删除或切换范围时自动关闭。
- AC-05 [MUST] Given 既有域名管理能力，When 切换视图/密度、打开/关闭/切换摘要抽屉或执行原有筛选、搜索、排序、分页、列宽、列顺序、显示选项、条件筛选、按清单勾选、仅看已选、选择跨页、批量条、导出、批量工具、详情/邮箱跳转，Then 全部行为保持既有语义且无新增 API 请求、零 `pageerror`、无页面横滚；深色主题、200% 缩放抽查与 `prefers-reduced-motion: reduce` 下结构/顺序/焦点不变。
- AC-06 [MUST] Given 本次改动，When 运行前端构建、受影响浏览器 `core`/`directory`/`responsive`/`email`/`removal`/`export`/`link`/`settings` 等套件与全量 `tools/verify.ps1`，Then 全部通过且入口体积不超预算；`TABLE_DESIGN.md`、`DECISIONS.md`、`frontend/README.md`、`FEATURES.md`/`USAGE.md` 相关说明与本规格同步；真实常驻实例加载最新构建并完成只读走查（确认 `/zones` 视图切换、更多弹窗、摘要抽屉与真实接口读取；不向真实 Cloudflare 写入）。
- AC-07 [SHOULD] Given 项目实现验证通过，When 更新 `skills-for-developer` 真源，Then `frontend-design/references/modal-window.md` 增补“中间抽屉”形态、约束、与推开式/覆盖式差异及验收；`adaptive-responsive-guide/references/table-to-card.md` 与 `admin-console-design/references/tables.md` 同步引用，示例与措辞不含本机路径/项目私有信息；展示 skill `git diff` 并经用户确认后提交推送；运行 `check-skills.py`、`check-links.py`、`link-skills.ps1 -VerifyOnly`。
- AC-08 [MUST] Given 表格或卡片摘要抽屉打开某域名，When 会话中已有域名详情页留下的邮箱/记录缓存或缓存缺失/过期，Then 抽屉字段区下方展示“邮箱转发”（启用状态、子地址、catch-all、转发规则数、MX 与非 Cloudflare MX 提醒，单项错误显示读取失败）与“DNS 记录”（记录总数、本地模式类型分布与代理记录数、前 3 条记录预览，超过 3 条提示仅预览）两块只读分区；优先展示缓存，缺失或过期时只读加载并缓存，加载中有状态、失败无缓存时就地显示错误与重试按钮并可重试恢复、刷新失败有缓存时保留缓存并提示；全程不发起写入请求，不改变主内容布局与抽屉非模态行为；窄屏模态底部弹窗内分区随正文滚动、页脚动作固定可达且页面无横向溢出。
- AC-09 [MUST] Given 宽屏（>800px）摘要抽屉打开，When 点击抽屉外部非触发区域（如搜索框或空白）或另一行摘要触发器，Then 点击外部非触发区域关闭抽屉且不抢实际点击目标的焦点（如搜索框保持焦点），点击抽屉内部不关闭，点击另一行/卡片摘要触发器切换内容且不重挂载、不重播进入动画；Esc 与关闭按钮关闭后回焦当前行/卡片触发元素；≤800px 模态底部弹窗遮罩/Esc/关闭仍关闭并回焦当前触发元素。
- AC-10 [MUST] Given 更新项目开发指导与 skill 真源，When 记录通用浮层关闭约定，Then `AGENTS.md`、`webui/DECISIONS.md`、`webui/TABLE_DESIGN.md` 与 `frontend-design`（`modal-window.md`、`interaction.md`、`checklist.md`、`SKILL.md`）、`adaptive-responsive-guide`、`admin-console-design` 同步“轻量普通浮层默认点外/遮罩关闭且点外不抢焦点；破坏性确认、未保存草稿/修改、重要/危险信息、必须显式确认或不可中断执行的浮层不默认点外关闭，须显式关闭/取消或先确认”；skill `check-skills.py`/`check-links.py`/`link-skills.ps1` 校验通过，展示 skill `git diff` 并经用户确认后提交推送。

### 设计说明（如适用）

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)；本规格补充下列关键决策与机制图。
- 参考实现与复用清单（动手门禁）：
  - 参考实现：`domain-dashboard` 的域名/账号卡片视图设计（`DomainsPage`、`DomainTable`、`CardDetailPanel`、`ToolbarMoreSheet`、`FilterBottomSheet`、`CardListOptions`、`useToolbarTier`、`toolbarOverflow`）与 skills 表格工作台参考；本项目 `ZonesPage` 的筛选/选择/分页/批量/导出接线与 `components/table/` 共享原语（`DataTableHead`、`ResizableColgroup`、`useTablePreferences`、`DisplayPanel`、`FilterConditionsPanel`、`TableFooter`、`AnchoredPopover`、`useStickyFooterHeight`）。
  - 复用原语：现有表格表头/列宽/列序/显示选项/条件筛选/底部表尾/锚定气泡/回焦协议；`useStickyFooterHeight`、`useDialogFocus`、Toast 与既有路由/状态快照。
  - 新增共享原语：`ViewModeToggle`/`useViewMode`、`CardDisplayModeToggle`/`useCardDisplayMode`、`CardListOptions`、`useToolbarTier`/`resolveToolbarTier`、`ToolbarMoreSheet`/`ToolbarInlineAction`/`planToolbarOverflow`、`BottomSheetDialog`（原生 `<dialog>` 模态底部弹窗，含退出保持与 `onExited`）、`SideSummaryDrawer`（非模态分层侧边对话框，允许适度阴影与聚焦层次，宽屏点外关闭且点外不抢焦点/内部点击不误关/窄屏模态底部弹窗，新增 `sections` 附加分区）、`ZoneSummarySections`（只读邮箱转发/DNS 记录摘要分区）。
  - 差异：仅改 `/zones`；沿用项目的 `.button`/`.button.ghost`/`.status-badge`/`--line`/`--surface` 等令牌，不复刻参考工程类名；状态快捷筛选纳入“更多操作”弹窗“状态”分区；摘要抽屉采用用户指定的非模态分层覆盖形态（不推挤、不抢焦点，轻量摘要默认点外关闭且点外不抢焦点，允许适度阴影与聚焦层次；高风险/未保存例外），并与卡片“更多字段与操作”共用；不引入列头值筛/右键菜单。
- 关键决策：
  1. **视图与密度状态**：`useViewMode("cf-zones-view-mode", "(max-width: 800px)")` 与 `useCardDisplayMode("cf-zones-card-display-mode")`；未显式选择时跟随断点，点击即显式持久化；页面根据 `viewMode` 条件渲染表格或卡片一套 DOM；卡片样式不依赖窄屏媒体查询才生效，仅列数在 `≤800px` 用媒体查询收为单列，宽屏由 `auto-fill minmax(320px, 1fr)` 形成多列网格。
  2. **工具栏分档**：工具栏 `flex-wrap: nowrap`，`useToolbarTier` 观察容器宽度并受 `isNarrow` 强制紧凑；紧凑 = 账号范围 + 搜索（窄屏图标按钮）/内联搜索 + 更多；中档 = + 条件筛选 + 显示选项；宽档 = + 表格/卡片视图切换；更多弹窗承载未内联动作与状态/列表视图（非行内时）/卡片排序与卡片显示分区；`planToolbarOverflow` 处理单动作回放与空更多隐藏；内联面板与更多弹窗通过同一个 `actionAnchorRef` 锚定/回焦。
  3. **摘要抽屉（中间抽屉）**：新建 `SideSummaryDrawer`：`>800px` 渲染为 `role="dialog" aria-modal="false"` 的 `position: fixed; top: var(--topbar-h); right: 0; bottom: 0; width: clamp(300px, 28vw, 360px); z-index: 65` 侧栏；仅 `border-left` 分隔边并带适度 `box-shadow: var(--shadow-2)`，`:focus-within` 时叠加 accent 描边，活动行使用左侧 accent 内阴影条、活动卡片使用 accent 描边，形成克制层次；无 backdrop、无 `inert`、不锁 body 滚动、不自动聚焦/不困焦点，阴影与高亮不接收指针事件；宽屏点击抽屉外部默认关闭且不抢焦点（见关键决策 8）；`z-index` 低于锚定气泡（86）与模态（200/300），保证更多弹窗外层不被遮挡；`≤800px` 改用模态底部弹窗（遮罩、`aria-modal`、焦点圈定与恢复、正文唯一滚动、底部操作可达）。点击其他行切换传入的 zone 数据并保留同一挂载；关闭动画期间保持挂载与 `data-state="closing"` 并在动画结束/超时后卸载回焦。
  4. **行/卡片点击与可访问性**：行 `onClick` 与卡片 `onClick` 在目标处于 `a/button/input/label/select/textarea` 或存在文本选区时直接返回；域名名称本身为 `<button>`（表格名称单元格与卡片标题）作为键盘入口并带 `aria-haspopup="dialog"`/`aria-expanded`；卡片简洁模式另有“更多字段与操作”按钮；`data-zone-row`/`data-zone-card` 及既有 actions data 属性保留以兼容验收。
  5. **目录快照字段**：扩展 `DirectoryZone` 可选字段并由 `ZonesPage` 映射；缺失或空值不渲染该字段；时间按本地时间格式化，显示不了回退原值；不改变 API 契约。
  6. **数据不变**：无后端/接口/数据库改动；所有筛选/排序/分页/选择/批量/导出逻辑继续由 `ZonesPage` 现有状态与 hooks 承载，仅调整展示与交互入口。
  7. **抽屉只读摘要**：新增 `ZoneSummarySections`，复用详情页的 `useEmailRoutingStatus`（扩展可选 `enabled`）与 `useRecordsBootstrap` 查询键，在抽屉打开时传入 `enabled`；有缓存立即展示，缺失/过期只读加载并按 query 元信息显示只读更新时间、加载中、失败重试与刷新失败缓存提示；`SideSummaryDrawer` 增加 `sections` 槽位置于字段列表之后，宽屏覆盖层与窄屏底部弹窗共用同一内容，只读摘要不改变抽屉非模态/阴影聚焦/外部可点击语义。
  8. **点外关闭与焦点**：`SideSummaryDrawer` 增加 `SideSummaryCloseReason = "close" | "escape" | "outside"`；宽屏捕获 `pointerdown`，目标在抽屉外且不在顶层 `dialog[open]`/`.popover-panel` 内时调用 `onClose("outside")`，内部点击忽略；`ZonesPage` 以 `summaryRestoreFocusRef` 区分原因，宽屏点外关闭跳过回焦（实际点击目标保持焦点），Esc/关闭按钮/窄屏遮罩或关闭仍回焦当前行名称按钮；点击另一行时 `pointerdown` 触发关闭后紧接的 row click 会 `openZoneSummary` 重置状态并保持同一挂载；`openZoneSummary` 每次重置恢复标记。通用便捷关闭与高风险例外同步写入项目 `AGENTS.md`/`DECISIONS.md` 与 skill。
- 机制图：

```mermaid
flowchart TD
  A["进入 /zones 域名管理"] --> B{"localStorage 有合法 cf-zones-view-mode?"}
  B -- "是（table/card）" --> C["采用显式视图"]
  B -- "否 / 非法 / 读取异常" --> D{"视口 ≤800px?"}
  D -- "是" --> E["默认卡片视图"]
  D -- "否" --> F["默认表格视图"]
  C --> G["按 viewMode 仅挂载一种视图"]
  E --> G
  F --> G
  G --> H["单行工具栏：useToolbarTier 按容器宽度分档<br/>内联动作 / 更多操作弹窗 / ≤800 搜索弹窗"]
  H --> I["点击视图切换：写入 cf-zones-view-mode，保留筛选/排序/分页/选择"]
  G --> J{"点击表项（非交互区域/名称按钮/更多字段）"}
  J --> K{">800px?"}
  K -- "是" --> L["非模态分层右侧覆盖抽屉<br/>无遮罩/不推挤/不抢焦点/适度阴影与聚焦层次/点外关闭不抢焦点/点另一行切换"]
  K -- "否" --> M["模态底部弹窗<br/>遮罩 + 焦点圈内 + 正文内滚 + 关闭回焦"]
  L --> N["展示域名摘要、目录快照字段、只读邮箱/DNS 摘要与操作<br/>详情 / 邮箱 / 复制 NS / 复制 Zone ID / 催激活"]
  M --> N
```

```mermaid
sequenceDiagram
  actor U as 用户
  participant P as ZonesPage
  participant D as SideSummaryDrawer
  participant M as MoreSheet / BottomSheet
  U->>P: 点击行/卡片（或“更多字段与操作”）
  P->>D: 设置 inspectedKey（同一挂载，不重开动画）
  Note over P,D: >800px：无遮罩/无让位/点外关闭不抢焦点，点击另一行切换；≤800px：模态底部弹窗
  U->>P: 点击另一行/卡片或抽屉外部非触发区域
  P->>D: 外部非触发：关闭且不抢焦点；点另一行：切换内容与活动标识（同挂载）
  U->>D: Esc / 关闭按钮 / 遮罩（仅窄屏）
  D->>P: 关闭动画结束或超时后卸载并回焦当前行名称按钮
  U->>M: 更多操作 → 视图切换/状态/排序/显示选项等
  M-->>M: 退出动画完成、卸载并回焦“更多”
  M->>P: 执行动作或打开目标面板
```

- 失败与回滚：存储/ResizeObserver 不可用按默认降级；抽屉动画缺失由超时兜底；仅前端展示层与文档改动，回退相关提交即可恢复，无数据迁移。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 设计/规格确认与 skill 落点规划 | AC-01..AC-07 | 人工审阅本规格与机制图；首轮反馈确认适度阴影/聚焦层次，第二轮反馈补点外关闭/不抢焦点与高风险例外指导；只读走查后补 `≤800px` 卡片单列 | 用户确认与反馈 | PASS |
| T-02 共享原语：视图/密度/工具栏分档/底部弹窗/摘要抽屉 | AC-01..AC-04 | `npm --prefix webui/frontend run build` | 构建通过（入口 325.74 kB / gzip 99.06 kB，`ZonesPage` 255.61 kB） | PASS |
| T-03 `ZonesPage` 工具栏、卡片/表格单挂载与摘要抽屉接线 | AC-01..AC-05 | 构建 + 受影响浏览器套件 | `webui/frontend/tests/`；`core`/`directory`/`responsive`/`zones` PASS | PASS |
| T-04 浏览器验收用例更新与新增（view/card/more/search/drawer/responsive） | AC-01..AC-05 | `browser_accept.py --only zones --timing` 带截图；共 `core`/`directory`/`responsive`/`zones` 与全量浏览器组 | `BROWSER PASS`（26.82s，退出码 0）；截图 5 张 | PASS |
| T-05 文档同步与全量验证、常驻实例只读走查 | AC-06 | `tools/verify.ps1`、`serve-webui.ps1 -Status -RequireFresh`、真实 8600 只读 Playwright 走查 | 全量 9/9 PASS（323 tests OK）；8600 实例最新；桌面/800/390 只读走查通过 | PASS |
| T-06 skill 真源补充中间抽屉规范并校验 | AC-07 | `check-skills.py --no-harness --strict`、`check-links.py`、`link-skills.ps1 -Harness all -VerifyOnly`、diff 展示；用户确认后提交推送 | 3 项校验通过；提交 `7126441` 已推送 origin/github/gitee | PASS |
| T-07 抽屉只读邮箱转发与 DNS 摘要分区（缓存优先、加载/失败重试、窄屏滚动） | AC-08 | 构建 + `browser_accept.py --only zones` + 全量 `tools/verify.ps1` + 真实实例只读走查 | 构建通过；`zones` 26.83s PASS；全量 9/9 PASS；8600 只读走查两分区与 3 条预览加载、零控制台错误 | PASS |
| T-08 宽屏摘要抽屉点外关闭、不抢焦点、内部不误关与行切换保持 | AC-09 | 构建 + `browser_accept.py --only zones` + 全量 `tools/verify.ps1` + 真实实例只读走查 | `zones` 27.18s PASS（点搜索框关闭且焦点保留、内部点击不关闭、点他行切换不重挂载）；全量 9/9 PASS（57.22s）；真实 8600 只读走查 `outsideClickCloses/KeepsFocus=true` | PASS |
| T-09 项目浮层关闭约定与 skill 真源同步（点外关闭/高风险例外） | AC-10 | 文档同步 + `check-skills.py --no-harness --strict`、`check-links.py`、`link-skills.ps1 -Harness all -VerifyOnly`、diff 展示 | 项目文档与 8 个 skill 文件已更新；3 项校验通过；diff 待用户确认后提交推送 | PARTIAL |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | table-to-card.md / 本规格 | `webui/frontend/src/components/table/view-mode.ts`、`useViewMode.ts`、`ZonesPage.tsx` | 浏览器 `zones`（默认/手动/刷新/跨断点/单挂载/状态保持）；`core`/`responsive` 回归 | 2026-12-27 工作区 | PASS |
| AC-02 | table-to-card.md / tables.md | `ZonesPage.tsx`、`CardListOptions.tsx`、`CardDisplayModeToggle.tsx`、`table-sheets.css` | 浏览器 `zones`（简洁/详细、列显隐、800/390 单列与 1440 多列、更多弹窗分区）；`core`/`directory`/`responsive` 回归 | 2026-12-27 工作区 | PASS |
| AC-03 | tables.md / adaptive-responsive-guide | `ToolbarMoreSheet.tsx`、`BottomSheetDialog.tsx`、`toolbar-overflow.ts`、`useToolbarTier.ts`、`ZonesPage.tsx` | 浏览器 `zones`（1594/1440/1280/1024/801/800/390/320 单行分档、内联/更多互斥、搜索弹窗、状态筛选）；`directory` 按清单入口回归 | 2026-12-27 工作区 | PASS |
| AC-04 | 本规格 / modal-window.md | `SideSummaryDrawer.tsx`、`ZonesPage.tsx`、`table-sheets.css` | 浏览器 `zones`（宽屏阴影非 none、`:focus-within` 强调、活动行内阴影、无遮挡/外部点击切换不重挂载、点击守卫、字段/操作/Esc/关闭回焦；390 `:modal` 底部弹窗与宽窄切换） | 2026-12-27 工作区 | PASS |
| AC-05 | 既有设计文档与验收 | 全部改动 | 全量 `tools/verify.ps1`（11 个浏览器组 PASS）与 `zones` 深色/减少动效/窄屏表格容器横滚 | 2026-12-27 工作区 | PASS |
| AC-06 | SPEC_WORKFLOW / AGENTS.md | 文档、测试、运行实例 | `tools/verify.ps1` 9/9 PASS；`serve-webui.ps1 -Status -RequireFresh`；真实 8600 只读走查 1440/800/720/390 | 2026-12-27 工作区 | PASS |
| AC-07 | skill-authoring-sync / modal-window.md | `skills-for-developer` 6 个改动文件 | `check-skills.py --no-harness --strict`（58 skills）、`check-links.py`（1803 链接）、`link-skills.ps1 -Harness all -VerifyOnly` 全部通过；用户确认后提交并推送 origin/github/gitee（`7126441`） | 2026-12-27 工作区 | PASS |
| AC-08 | 本规格 / TABLE_DESIGN | `ZoneSummarySections.tsx`、`SideSummaryDrawer.tsx`、`ZonesPage.tsx`、`api/hooks/emailRouting.ts`、`table-sheets.css` | 浏览器 `zones`（邮箱/DNS 字段与 3 条预览、只读 GET 校验、DNS 失败错误态与重试恢复、390 弹窗两分区与滚动）；全量 11 组回归；真实 8600 只读走查两分区数据加载 | 2026-12-27 工作区 | PASS |
| AC-09 | 本规格 / AGENTS 浮层便捷关闭 / modal-window.md | `SideSummaryDrawer.tsx`、`ZonesPage.tsx`、`suites/zones.py` | 浏览器 `zones`（点外部搜索框关闭且焦点保留在输入框、内部点击不关闭、点击另一行切换不重挂载、Esc/关闭按钮回焦、390 遮罩关闭回焦）；真实 8600 只读走查点外关闭与焦点保留 | 2026-12-27 工作区 | PASS |
| AC-10 | AGENTS.md / DECISIONS.md / skill-authoring-sync | `AGENTS.md`、`webui/{DECISIONS,TABLE_DESIGN}.md`、`skills-for-developer` 8 个 skill 文件 | `check-skills.py` 58 skills、`check-links.py` 1803 links、`link-skills.ps1 -VerifyOnly` 全部通过；diff 待用户确认后提交推送 | 2026-12-27 工作区 | PARTIAL |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 新增覆盖 | AC-01..AC-05, AC-08, AC-09 | 独立 `zones` 组覆盖 view/card/toolbar/more/search/drawer/responsive；宽屏抽屉要求 `box-shadow` 非 `none`、`:focus-within` 有强调、活动行有内阴影、外部点击切换不重挂载；`≤800px` 视口卡片断言单列；断言只读邮箱/DNS 分区字段、3 条记录预览与 GET 请求、DNS 错误态与重试恢复、390 弹窗两分区；新增点外部搜索框关闭且不抢焦点、内部点击不关闭、关闭按钮回焦断言；全量通过 |
| `webui/frontend/tests/browser_accept_lib/cli.py`、`suites/__init__.py` | 测试基础设施 | AC-01..AC-06 | 注册 `zones` 验收组并纳入默认全量运行，仅新增分组，不改既有组选择语义 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 | AC-01..AC-05 | 域名表旧 1023px/状态下拉断言改为新视图/更多弹窗/抽屉断言；保留筛选、列宽、列序、显示选项、条件筛选、批量与导出断言 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为 | AC-01..AC-04 | 390 域名卡片排序改由更多弹窗；补充卡片/表格切换、摘要抽屉宽窄形态断言；其余响应式组保持 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py`、`email.py` 等引用旧工具栏入口的套件 | 行为/定位器 | AC-03, AC-05 | 仅把按清单勾选/仅看已选/状态筛选/重置排序改走更多弹窗或保留等价语义；所有既有断言保留并通过 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS 325.74 kB（gzip 99.06 kB，预算 450 kB / 140 kB），`ZonesPage` 256.05 kB，`EmailRoutingWorkspace` 55.11 kB 与共享 `emailRouting` 2.26 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only zones --timing`（带截图，最终含只读摘要分区与点外关闭）→ `BROWSER PASS`，27.18s，退出码 0；包含宽屏摘要抽屉阴影、`:focus-within` 聚焦层次、活动行内阴影、点击另一行切换不重挂载、点外部搜索框关闭且不抢焦点、内部点击不关闭、`≤800px` 卡片单列、邮箱/DNS 字段与 3 条预览、只读 GET 校验、DNS 失败错误态/重试恢复、390 弹窗两分区断言；截图复制到 `C:\Users\Administrator\AppData\Local\Temp\opencode\zones-card-view-acceptance\`（`zones_summary_drawer_1440.png`、`zones_card_wide_1440.png`、`zones_more_sheet_390.png`、`zones_summary_sheet_390.png`、`zones_table_explicit_390.png`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest（22 个文件、323 tests OK）、backend-compile、backend-ruff、backend-pyright（0 errors）、frontend-build、api-smoke、live-service（端口 8600 最新；110 个 METHOD/path；SPA 首页 200）、visual-accept（email/removal/export/core/responsive/directory/auth/link/settings/probe/zones 全部 PASS，zones 28.22s）、whitespace-tracked；总耗时 57.22s。
  - 真实实例只读走查：`serve-webui.ps1 -Status -RequireFresh` 通过（PID 32252，`http://localhost:8600/` 200，绑定 `127.0.0.1`，原配置与免口令模式未变）；Playwright 只读加载真实 `/zones`：1440 默认表格 50 行、摘要抽屉 `role=dialog aria-modal=false`、固定右侧、阴影可见、无 backdrop、主内容宽度/body 类不变、打开不自动聚焦、`:focus-within` 强调生效、点击另一行直接切换且不重挂载，邮箱与 DNS 两分区均加载、DNS 预览 3 条；点击外部搜索框后抽屉关闭且焦点保持在搜索框（`outsideClickCloses=true`、`outsideClickKeepsFocus=true`）；800/720/390 默认卡片 50 张且单列、`≤800` 抽屉为 `:modal` 底部弹窗且两分区加载；各视口工具栏单行、更多弹窗可开、无页面横滚、零控制台错误；全程仅只读 GET，未点击任何写入动作。
  - skill 真源校验与提交：`python -X utf8 scripts/check-skills.py --no-harness --strict` → 58 个 skill 全部通过；`python -X utf8 scripts/check-links.py` → 1803 个内部链接 0 问题；`powershell -NoProfile -ExecutionPolicy Bypass -File scripts/link-skills.ps1 -Harness all -VerifyOnly` → 全部 OK。上一轮中间抽屉规范经用户确认后提交 `7126441` 并推送 origin/github/gitee；本轮浮层默认点外关闭与高风险例外约定已更新 8 个 skill 文件并校验通过，diff 待用户确认后提交推送。
  - 用户验收：首轮验收反馈抽屉偏空旷，按确认补充只读邮箱转发与 DNS 摘要（缓存优先 + 缺失只读加载）；第二轮验收反馈宽屏抽屉缺少点击外部关闭与通用开发指导，已实现点外关闭/不抢焦点与高风险例外规则并同步项目文档及 skill，重跑全部验证；最终验收待确认。`cf_dashboard` 本次改动未提交，既有未跟踪 `webui/frontend/prototype/site-probes-redesign.html` 未触碰。
- 未运行项与原因：未向真实 Cloudflare 账号提交任何写入（只读走查 + API 拦截浏览器验收；真实走查仅 GET 邮箱摘要与记录摘要）；真实触屏硬件、读屏软件、Firefox/Safari 未实测；200% 浏览器缩放未单独走查（以真实实例 720px 等效窄视口与 320/390 回流验收近似覆盖，不宣称实测 200% 缩放；下一轮可补手动缩放走查）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本规格为新增；旧 `TABLE_DESIGN.md` “1023px 自动卡片”与域名页行为冲突，已改为断点默认 + 手动持久化；验收中按用户反馈将中间抽屉从“无阴影”调整为“允许适度阴影与聚焦层次”，同步修订项目文档与 skill 文案；只读走查发现 800/768 卡片两列后补充 `@media (max-width: 800px)` 单列规则与视口断言并重跑验证；首轮验收后按用户反馈新增 AC-08 只读邮箱/DNS 摘要分区；第二轮验收后新增 AC-09 宽屏点外关闭/不抢焦点与 AC-10 项目指导及 skill 浮层关闭约定，更新 `zones` 浏览器验收、构建基线与文档并重跑全量验证。
- 反向检查：逐项核对变更文件——共享原语（`shared/useMediaQuery.ts`、`components/table/{view-mode,useViewMode,ViewModeToggle,card-display-mode,useCardDisplayMode,CardDisplayModeToggle,CardListOptions,toolbar-tier,useToolbarTier,toolbar-overflow,BottomSheetDialog,ToolbarMoreSheet,SideSummaryDrawer,DisplayPanel,TableDisplayControl}`）→ AC-01..AC-04, AC-09；页面/类型/样式/摘要组件（`pages/ZonesPage.tsx`、`components/ZoneSummarySections.tsx`、`api/hooks/emailRouting.ts`、`types/domain.ts`、`styles/{table-sheets.css,index.css,responsive.css}`）→ AC-01..AC-05, AC-08, AC-09；浏览器验收（`tests/browser_accept_lib/{cli.py,suites/__init__.py,suites/{zones,core,directory,responsive}.py}`）→ AC-01..AC-06, AC-08, AC-09；项目文档与指导（`AGENTS.md`、`webui/{TABLE_DESIGN,DECISIONS,FEATURES,USAGE,ZONE_LIST_SELECTION_DESIGN}.md`、`webui/frontend/README.md`、本规格）→ AC-06, AC-08, AC-10；skill 真源（前轮 6 文件已提交 `7126441`；本轮 `frontend-design/{SKILL.md,references/{modal-window,interaction,checklist}.md}`、`adaptive-responsive-guide/{SKILL.md,references/table-to-card.md}`、`admin-console-design/{SKILL.md,references/tables.md}` 共 8 文件）→ AC-07, AC-10；`webui/frontend/prototype/site-probes-redesign.html` 为既有未跟踪用户文件，未改动。
- 后续变更：[specs/zones-more-status-removal.md](zones-more-status-removal.md) 已移除“更多操作”弹窗的“状态”分区；本记录中“状态筛选位于更多弹窗/更多弹窗承载状态”等入口描述由该记录替代，卡片排序/卡片显示/视图切换/选择本页/摘要抽屉与工具栏分档规则继续有效。另见 [specs/zones-more-popover.md](zones-more-popover.md)：工具栏“更多操作”外壳改为按视口分流（`>800px` 桌面锚定气泡 + 悬停预览/点击固定，`≤800px` 保持模态底部弹窗），本记录中桌面“更多操作弹窗”外壳描述由该记录替代。
