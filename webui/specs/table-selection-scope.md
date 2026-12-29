## table-selection-scope 主数据表选择作用域与跨页全选

### 状态

- 状态：VERIFIED（自动化验证、真实实例只读走查与用户界面验收均已通过）
- 后续变更：反选文案、全部反选动作与批量条“反选当前页”命名按最新表格标准调整，见 [table-selection-invert.md](table-selection-invert.md)
- 日期：2026-12-29
- 风险/等级：T3 / L2；理由与影响面：改动三张主数据表的选择、批量条、工具栏菜单与筛选联动；为服务端分页 DNS 记录新增只读选择快照接口（新增 `/api/v1/records/selection` 契约、后端测试与前端拦截夹具）；新增共享选择纯函数、选择范围菜单与禁用动作原因气泡，并同步表格/详情/拨测/清单选择文档与浏览器验收。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[ZONE_LIST_SELECTION_DESIGN.md](../ZONE_LIST_SELECTION_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：把三张主数据表的“全选当前页”补全为明确的 P/F/S 选择作用域模型，提供常驻工具栏“选择范围”菜单、跨页当前筛选结果动作、筛选内/外计数、批量条反选本页与清除、卡片视图本页等价入口，以及有依据的动作上限原因气泡。
- 用户/角色：单机运维人员在域名管理、网站拨测站点清单与 DNS 记录表中筛选大量数据后，需要只处理当前筛选结果或跨页集合，并能随时看清实际作用对象。
- 成功结果：
  - 表头与卡片本页动作只切换当前页 P，可见文案与可访问名包含“本页”与数量，不冒充全库。
  - 工具栏常驻“选择范围”菜单（未选中也可打开），提供全选/取消当前筛选结果、反选本页、反选当前筛选结果，以及存在筛选外已选时的一步“仅选当前筛选结果”。
  - 搜索/筛选只改变 F 与筛选内外计数，不清空 S；批量条显示 `已选 X（当前筛选内 Y · 筛选外 Z）`，提供“反选本页（N）”与“清除选择”。
  - DNS 记录超过 500 条走服务端分页时，“全选当前筛选结果”以只读选择快照接口获取当前筛选全部匹配记录，不使用当前页冒充全量。
  - 选择保持精确；记录 200、任务 `record_ids` 500、域名在线导出/刷新所选 1000 等既有接口上限只在对应动作上禁用，并用共享锚定原因气泡按需说明，其他动作仍可用。
  - 三张主表的筛选/搜索/分页/排序/每页条数/视图切换不丢选择；卡片视图提供本页全选/取消本页已选等价入口。

### 范围

- 包含：
  - 三张主数据表：域名管理 `/zones`（当前账号与全部账号范围、表格与卡片视图）、网站拨测站点清单 `/probes`（表格与卡片视图）、DNS 记录 `/zones/:account/:zone`（本地模式与服务端分页模式）。
  - 共享原语：选择集合纯函数、选择范围菜单与触发按钮、禁用动作原因气泡；扩展 `AnchoredPopover` 支持 `role="menu"`/`role="tooltip"`；`DataTableHead` 本页全选文案与禁用原因；`SplitButton` 主按钮超限原因气泡；`BulkMode`、`RecordsTable` 与三页工具栏/批量条接线。
  - 后端只读接口 `GET /api/v1/records/selection`：只接收 `account`、`zone`、`type`、`search`、`proxied`、`condition`、`match`，返回当前筛选全部匹配的精简记录与总数；严格拒绝分页/排序/未知参数；复用 30 秒记录缓存与同一筛选函数，不访问写接口。
  - 文档同步：`TABLE_DESIGN.md`、`DECISIONS.md`、`API_CONTRACT.md`、`ZONE_DETAIL_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`ZONE_LIST_SELECTION_DESIGN.md`、`frontend/README.md`、`FEATURES.md`/`USAGE.md` 受影响条目。
  - 浏览器验收与后端契约测试、前端构建与全量验证。
- 不包含：
  - 弹窗/页内紧凑表（代理列表、按清单移除、待迁移移除、轮次详情）的“全选”行为；它们没有分页与跨页语义，保持现有全部条目全选。
  - 新增选择上限、截断选择集合或客户端自行估算大表；服务端快照不设无依据的截断上限。
  - 跨刷新持久化 DNS 记录选择（保持离开详情页或切换域名清空）与域名页既有账号范围隔离的 `sessionStorage` 策略不变。
  - 将三张表的筛选入口/筛选面板形态改造为新套餐；保留既有筛选交互与状态源。
  - 引入新的 acquire/依赖或持久化表结构。
- 后续阶段：如后续需要把选择作用域菜单推广到弹窗紧凑表或新增跨域名记录选择，另建变更记录与作用域定义。
- 支持范围：现有桌面与移动验收视口（1440/1280/1024/801/800/768/390/320）、浅色/深色主题、`prefers-reduced-motion: reduce`、Chromium 浏览器验收；入口体积预算 minified ≤450 kB / gzip ≤140 kB。

### 约束与正确结果依据（Oracle）

- 集合定义：P 为当前页可见且可选项；F 为当前列表查询与全部生效条件（搜索、快捷筛选、条件筛选、域名范围）下的全部结果，跨页/跨每页条数/跨排序，不受“仅看已选”视图影响；S 为已选集合（域名按账号范围区分选择键，站点按 ID，记录按 ID）；Y = |S ∩ F|，Z = |S ∖ F|，X = |S| = Y + Z。
- 本页动作：表头复选框与卡片本页动作只切换 P；文案与可访问名包含“本页”与数量（`选择本页全部 N 个…`/`取消本页已选 N 个…`）；`checked` 仅 P 全选时真，`indeterminate` 表达部分选中；P 为空或动作进行中禁用并给出原因。
- 筛选保留：筛选/搜索/排序/分页/每页条数/表格卡片视图切换只改变 F 与 Y/Z，不清空或改写 S；“仅看已选”只影响可见页 P，不改变 F；域名管理“按清单勾选”仍按既有程序化规则清空搜索与状态、写入选择并进入仅看已选。
- 作用域菜单：受控锚定 `role="menu"` 非模态菜单，复用共享 `AnchoredPopover`；触发按钮常驻工具栏并与显示选项同档（域名页中/宽档行内，紧凑/窄屏经“更多操作”退出后锚定“更多”按钮；拨测站与 DNS 记录页无“更多操作”弹窗，工具栏行内提供）；未选中可打开、不保存默认作用域；条目含 `全选当前筛选结果（M）`/`取消当前筛选已选（M）`（同一动作两态）、`反选本页（N）`、`反选当前筛选结果（M）`，仅 Z > 0 时显示 `仅选当前筛选结果（M）` 并说明移除筛选外 Z 项；禁用项保留 `aria-disabled="true"` 与可见原因，不设原生 `disabled`，点击/回车不执行不关闭；打开聚焦首个可用项（全禁用聚焦首项），方向键/Home/End 含禁用项，Enter/Space 仅执行可用项，Esc 与执行动作后关闭并回焦触发按钮/“更多”按钮，点外/Tab/焦点移出自然关闭不抢焦点；打开其他工具栏面板/筛选/视图切换时关闭菜单。
- 集合运算：共享纯函数 `toggle(selected, ids)`（目标全选移除否则全部并入）、`invert(selected, ids)`（只切换 ids）、`replace(ids)`、`summarize(selected, filteredIds)`（总数/筛选内/筛选外/是否全选/筛选总数）；域名、站点、记录与本地/服务端路径共用，不各页重写。
- 批量条：存在已选时停靠表尾上方；显示已选摘要，存在生效筛选或 Z > 0 时同屏显示 `已选 X（当前筛选内 Y · 筛选外 Z）`；包含“反选本页（N）”“清除选择”与宿主动作；不放置“选择范围”入口、不常驻单个动作的上限原因；反选本页只切换 P 并保留页外与筛选外已选；当前页无可选项或任务进行中禁用并说明原因。
- 服务器快照（调整后决策）：DNS 记录超过 500 条服务端分页时，F 的完整集合在用户触发跨页/当前筛选动作时按点击瞬间筛选参数调用只读快照接口获取；请求只带筛选参数（不带 page/perPage/sort/order），未知参数返回 `400`；响应 `{account, zone, total, items: SlimRecord[]}`，`total === len(items)` 且不截断；请求期间触发按钮显示忙态并防重复，失败/非法响应/筛选签名已变化时保留原 S、筛选与分页并提示重试，不应用半套选择；本地模式（≤500 条）直接使用本地筛选集合，不调用快照接口。
- 动作上限：保留既有有依据的后端/接口上限（记录快捷批量更新/删除 200 条，任务 `record_ids` 500 条，域名在线导出所选 1000 条、刷新所选 1000 条、离线导出所选 5000 条）；选择集合不预先截断；超限时只禁用对应动作（保留 S），按钮保持可聚焦 `aria-disabled="true"`，悬停/聚焦/点击时通过共享锚定 `role="tooltip"` 气泡说明限制值、实际对象数量与下一步，自定义气泡存在时移除同内容原生 `title`；同一时刻只显示一个气泡，Esc/移出（未聚焦）/失焦/点外关闭，不触发请求；其他未超限动作仍可用。
- 错误与恢复：快照接口失败保留原选择并提供重试；筛选变化后出现筛选外已选时 S 保留、摘要显示 Y/Z、可一步“仅选当前筛选结果”；动作执行成功后的清空/保留沿用各页现有语义（域名批量操作保留勾选，记录快捷批量写入成功清空，站点从清单移除后移除对应 ID）；存储写入失败只影响持久化不阻断交互。
- 持久化兼容：域名管理 `cf-zones-selected`/`cf-zones-directory-selected`（sessionStorage，按账号/全部账号隔离）、偏好键与视图切换逻辑保持不变；站点与 DNS 记录的会话内选择行为不变（DNS 记录切换域名/离开详情页清空）。
- 质量目标：1440/1280/1024/818/801/800/768/390/320 无页面级横向溢出；菜单与气泡 portal 到 body、翻转/夹取在视口内且不被表格容器裁剪；禁用原因与辅助文字保持可读对比度（不靠整项 opacity 压暗）；零 `pageerror`；构建体积不超预算。
- Oracle：`admin-console-design/references/table-selection-scope.md`（按本记录调整后的服务端快照与原因气泡落地）、`references/tables.md`、`references/feature-patterns.md`；项目既有 `webui/TABLE_DESIGN.md`、`webui/API_CONTRACT.md`、`ZONE_DETAIL_DESIGN.md`、`SITE_PROBE_DESIGN.md` 与浏览器验收基线；用户 2026-12-29 确认的范围与行为选择。

### 验收条件

- AC-01 [MUST] Given 三张主数据表任一表存在多页数据，When 勾选/取消本页表头复选框或卡片本页动作，Then 只切换当前页 P；`checked` 仅 P 全选为真、`indeterminate` 表达部分选中；文案与可访问名含“本页”与数量（`选择本页全部 N 个…`/`取消本页已选 N 个…`），不自动选中其他页或当前筛选结果全集。
- AC-02 [MUST] Given 三张主表工具栏，When 用户查看或操作“选择范围”入口，Then 入口常驻可达（域名页中/宽档行内、紧凑/窄屏从“更多操作”退出后锚定“更多”按钮打开；拨测站与 DNS 记录页行内），未选中也可打开；菜单为锚定 `role="menu"`，提供全选/取消当前筛选结果（两态、保留 Z）、反选本页、反选当前筛选结果，仅 Z > 0 时显示“仅选当前筛选结果（M）”并说明移除筛选外 Z 项；禁用项带 `aria-disabled` 与可见原因；打开聚焦首项/首个可用项，方向键/Home/End 含禁用项，Enter/Space 仅执行可用项，Esc/动作回焦触发按钮（从更多打开回焦“更多”），点外/Tab/焦点移出关闭不抢焦点，打开其他工具栏面板/视图切换时关闭。
- AC-03 [MUST] Given 三张主表已勾选部分条目，When 修改搜索、快捷筛选、条件筛选、排序、每页条数、页码或切换表格/卡片视图，Then S 保持不变；存在生效筛选或 Z > 0 时批量条显示 `已选 X（当前筛选内 Y · 筛选外 Z）`；“反选本页（N）”只切换当前页 P 并保留其他页与筛选外已选；“清除选择”清空 S；“仅看已选”只影响可见页 P 且不改变 F。
- AC-04 [MUST] Given 域名管理列表当前页/卡片视图与筛选状态，When 执行选择范围菜单动作或批量条“反选本页”，Then 集合运算与共享纯函数 `toggle/invert/replace/summarize` 一致；只筛选后使用“全选当前筛选结果”或“仅选当前筛选结果”再执行批量导出/催激活/移除时，请求对象、确认弹窗与摘要计数一致，不依赖清空已选再全选；卡片视图“选择本页全部/取消本页已选（N）”可达且不重置选择。
- AC-05 [MUST] Given 网站拨测站点清单跨页与筛选状态，When 使用选择范围菜单、批量条反选本页/清除选择、卡片视图本页全选/取消本页已选，Then 行为与 AC-02/AC-03 一致；筛选后保留选择并显示筛选内/外计数；立即拨测所选、启用/暂停自动拨测、移出清单的目标集合与摘要一致；卡片视图在所有宽度提供本页选择等价入口。
- AC-06 [MUST] Given DNS 记录本地模式（≤500 条）与服务端分页模式（>500 条），When 使用选择范围菜单或批量条，Then 本地模式用本地筛选集合；服务端模式在触发跨页/当前筛选动作时调用 `GET /api/v1/records/selection`（仅带 account/zone/type/search/proxied/condition/match），请求期间显示忙态并防重复，成功后按返回完整记录与总数合并/替换/反选 S；失败、非法响应或筛选签名已变化时保留原 S、筛选与分页并提示可重试；表头/卡片视图本页选择、批量条反选本页与清除选择可用；记录快捷批量写入 200 条上限与任务 `record_ids` 500 条上限在超限时只禁用对应动作并显示原因气泡，未超限动作可用。
- AC-07 [MUST] Given 后端契约测试，When 调用 `/api/v1/records/selection`，Then 仅接受筛选参数并严格拒绝未知/分页/排序参数（`400` 字符串 `detail`）；按 `type/search/proxied/condition/match` 与列表同口径过滤，`total === len(items)` 且不截断（>500 条也可返回完整集合）；只读复用记录缓存，不调用写入或 updater；未知账号/域名与引擎错误沿用 `400/404/502`；OpenAPI 路径与前端路径检查通过，浏览器拦截夹具覆盖成功/失败响应。
- AC-08 [MUST] Given 记录快捷批量操作、任务动作面板已选作用域、域名批量条在线导出/刷新所选等等待动作处于超限或前置禁用状态，When 用户悬停、聚焦或点击禁用按钮，Then 按钮保持可聚焦 `aria-disabled="true"`，仅显示一个共享锚定 `role="tooltip"` 气泡说明限制值、对象数量与下一步；存在自定义气泡时不保留同内容原生 `title`；Esc/移出（未聚焦）/失焦/点外关闭且不触发请求；其他未超限动作与选择保持可用；确认/预览/请求目标仍为精确集合。
- AC-09 [MUST] Given 1440/1280/1024/768/390/320 视口与浅色/深色、减弱动效环境，When 打开选择范围菜单与禁用原因气泡、切换表格/卡片视图、打开“更多操作”弹窗，Then 页面无横向溢出；菜单/气泡不被表格容器裁剪、不越出视口、不遮挡触发按钮或批量条操作按钮/表尾/Toast；焦点与回焦正确；控制台与零 `pageerror`；构建体积不超预算。
- AC-10 [MUST] Given 本次改动，When 同步文档并运行后端单测、前端构建、受影响浏览器验收与全量 `tools/verify.ps1`，Then 全部通过；`TABLE_DESIGN.md`、`DECISIONS.md`、`API_CONTRACT.md`、`ZONE_DETAIL_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`ZONE_LIST_SELECTION_DESIGN.md`、`frontend/README.md` 与 `FEATURES.md`/`USAGE.md` affected 条目与实现一致；真实常驻实例若运行则加载最新构建并完成只读走查（不向真实 Cloudflare 写入）。

### 设计说明（如适用）

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[API_CONTRACT.md](../API_CONTRACT.md)；本记录作为本次变更规格。
- 参考实现与复用清单（动手门禁）：
  - 参考实现：项目内 `ZonesPage`/`RecordsTable`/`SiteProbesPage` 既有筛选、表格、工具栏、锚定气泡、批量条与回焦接线；`components/table/AnchoredPopover`、`DisplayPanel`、`TableDisplayControl`、`FilterConditionsPanel`、`RowActionMenu`、`ToolbarMoreSheet`/`BottomSheetDialog`、`TableFooter`、`DataTableHead`；`components/zone-detail/BulkMode`、`SplitButton`、`RecordActionDrawer`；`admin-console-design` 的 `table-selection-scope.md` 与 `feature-patterns.md`（选择范围菜单、禁用动作原因气泡）。
  - 复用原语：共享 `AnchoredPopover`（扩展 `role` 与键盘透传）、`DataTableHead` 选择列、`ToolbarMoreSheet` 退出后执行动作与回焦、`SplitButton`、`.button`/`.bulk-bar`/`.popover-panel`/`.sort-*` 令牌与样式、`useStickyFooterHeight`、`useDialogFocus` 无关。
  - 新增共享原语：`components/table/selection.ts`（纯函数与菜单动作构建）、`components/table/SelectionScopeControl.tsx`（常驻触发按钮 + role=menu 菜单）、`components/table/ReasonTooltipButton.tsx`（可聚焦禁用按钮 + 共享 role=tooltip 气泡）、`styles/table-selection.css`（菜单与气泡视觉、窄屏）；扩展 `AnchoredPopover`、`DataTableHead`、`SplitButton`。
  - 差异：不为弹窗紧凑表引入选择作用域；域名页工具栏新增“选择范围”位于显示选项同档并在紧凑档进“更多操作”；拨测站与 DNS 记录页工具栏行内常驻；DNS 服务端分页使用只读 `/api/v1/records/selection` 完整精简记录，不引入 ID 分批限制；禁用动作气泡仅在对应动作 hover/聚焦/点击按需显示，不常驻批量条。

#### 关键决策

1. **选择集合模型**：统一以 P/F/S 与 `summarize` 输出驱动表头、卡片本页按钮、选择范围菜单、批量条摘要与最终动作；域名页按现有账号范围隔离持久化，站点与记录保持内存集合并按现有生命周期清理。筛选/搜索变化不再清空选择（改动域名页既有行为），仅重置页码；按清单勾选应用时仍按既有显式规则清条件并进入仅看已选。
2. **域名页工具栏分档**：选择范围与显示选项同档，中/宽档行内按钮直接锚定自身；紧凑/窄屏进入“更多操作”弹窗，弹窗退出后锚定“更多”按钮打开同一受控菜单，关闭/Esc/动作后回到“更多”按钮；选择范围与条件筛选/显示选项/视图切换/搜索弹窗互斥。
3. **拨测站/DNS 记录入口**：这两张表没有“更多操作”弹窗，选择范围触发按钮行内常驻（保持可见“选择范围”文本），在窄屏工具栏随现有换行布局排列；卡片视图（记录 ≤1023、拨测卡）额外显示本页全部/取消本页已选按钮。
4. **服务端选择快照（调整 skill 以实现可行与完整）**：新增只读 `GET /api/v1/records/selection`，复用 `load_records` 30 秒缓存与 `_filtered_records`，返回全部匹配精简记录（`{account, zone, total, items}`，不截断）而非仅 ID；这样前端可同步补全 `Map<id, DnsRecord>` 供选择范围菜单/批量条摘要、批量内容/删除确认与代理可代理计数使用，且不逐条请求详情。请求强制只允许筛选参数（显式检查 `request.query_params` 键集合），拒绝 `page`/`per_page`/`sort` 等分页排序与未知参数并返回 `400` 字符串 `detail`；不访问 Cloudflare 写路径、不写审计/数据库。前端按筛选签名（不含 page/perPage/sort/order）核对过期响应并丢弃，失败或不一致保留原 S 并可重试。
5. **摘要展示**：批量条主计数保持 `已选 X 个域名/站点/记录`，在已选附加信息（跨账号/含暂停）后，当存在生效筛选或 Z > 0 时追加 `（当前筛选内 Y · 筛选外 Z）`；无筛选且无筛选外已选时保持简洁原文，兼容既有计数文案测试。菜单头同时展示 `已选 X · 当前筛选内 Y · 筛选外 Z`。
6. **超限动作**：保留既有后端/接口上限（记录快捷批量 200、任务 `record_ids` 500、在线导出所选 1000、刷新所选 1000、离线导出所选 5000 等），不截断 S；对应按钮改为共享 `ReasonTooltipButton`（`aria-disabled` + 点击/Enter/Space 拦截 + 锚定 tooltip），有自定义气泡时移除同内容 `title`；`splits` 主按钮与菜单项分别处理；其他未超限动作不受影响。
7. **禁用原因气泡定位与互斥**：复用共享 `AnchoredPopover`（portal 到 body、箭头、上下翻转、水平夹取、视口/横向滚动重算）与模块级单一活动气泡管理；锚定对应按钮或稳定批量条容器；`role="tooltip"` 且 `aria-describedby` 关联；悬停/键盘聚焦/点击打开，Esc、未聚焦移出、失焦、点外关闭，点外不抢焦点，触发按钮保留。

#### 机制图

```mermaid
flowchart TD
  A["表格数据与筛选状态"] --> B["P 当前页可选项"]
  A --> C["F 当前筛选全部结果<br/>跨页/跨每页/跨排序<br/>不含仅看已选视图"]
  S["S 已选集合<br/>跨页/跨筛选保留"] --> U["summarize(S, F) → X/Y/Z, allFilteredSelected"]
  C --> U
  B --> H["表头/卡片本页动作<br/>仅切换 P，文案含本页与数量"]
  U --> M["工具栏选择范围菜单"]
  M --> T1["全选/取消当前筛选结果（M）<br/>保留 Z"]
  M --> T2["反选本页（N） / 反选当前筛选结果（M）"]
  M --> T3["仅选当前筛选结果（M）<br/>仅 Z > 0 显示并移除 Z"]
  U --> D["批量条摘要<br/>已选 X（当前筛选内 Y · 筛选外 Z）"]
  D --> I["反选本页（N） / 清除选择"]
  D --> ACT["宿主批量动作<br/>目标冻结为精确 S"]
```

```mermaid
sequenceDiagram
  actor U as 用户
  participant M as 选择范围菜单
  participant P as 页面状态 S
  participant API as GET /api/v1/records/selection
  U->>M: 触发“全选当前筛选结果（M）”或“仅选当前筛选结果”
  M-->>U: 关闭菜单并回焦触发按钮
  M->>P: 捕获点击瞬间筛选签名与 S
  alt 本地模式（≤500 条）
    P->>P: 用本地 F 与 selection 纯函数更新 S
  else 服务端分页（>500 条）
    P->>API: 仅发送 account/zone/type/search/proxied/condition/match
    P-->>U: 触发按钮忙态并防重复
    API-->>P: 完整 SlimRecord[] + total
    alt 响应有效且筛选签名未变
      P->>P: 合并/反选/替换 Map，更新摘要与复选态
    else 失败/非法/筛选已变化
      P->>P: 保留原 S/筛选/分页，丢弃响应并提示重试
    end
  end
```

#### 失败与回滚

- 新接口失败或前端构建/验收失败时回退到已稳定实现（本地模式仍可用，服务端动作提示重试）；不迁移数据库、不改既有持久化键，可直接回退代码与文档。
- 选择保留是行为变更，浏览器验收与文档同步更新；若发现筛选保留影响既有自然路径（如按清单勾选、仅看已选、跨范围切换），以共享纯函数与页面测试逐项核对并修正，不静默改变清空策略。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01/02/03/04 | 新增共享 `selection.ts`、`SelectionScopeControl`、`ReasonTooltipButton`、扩展 `AnchoredPopover`/`DataTableHead`，接入域名管理页表格/卡片/批量条/菜单并移除筛选清选空 | `npm --prefix webui/frontend run build`；`zones`/`core`/`directory` 浏览器验收 | `webui/frontend/src/components/table/selection.ts`、`SelectionScopeControl.tsx`、`ZonesPage.tsx` | PASS |
| T-02 | AC-01/02/03/05 | 接入网站拨测站点清单（工具栏菜单、批量条反选本页/摘要、卡片本页全选、筛选保留） | `probe` 浏览器验收 | `webui/frontend/src/pages/SiteProbesPage.tsx` | PASS |
| T-03 | AC-07 | 实现 `GET /api/v1/records/selection`、模型与严格参数拒绝；更新 `API_CONTRACT.md`、路径检查与后端单测 | `uv run --locked python -X utf8 -m unittest tests.test_records_api tests.test_webui_api_paths -v` | `webui/backend/routers/records.py`、`tests/test_records_api.py` | PASS |
| T-04 | AC-01/02/03/06/08 | DNS 记录页接入选择范围菜单、快照查询与过期丢弃、表头/卡片本页入口、`BulkMode` 摘要/反选本页、记录 200 与任务 500 超限原因气泡、`SplitButton` 主按钮原因气泡 | `core`/`responsive` 浏览器验收；`tests.test_records_api` | `ZoneDetailPage.tsx`、`RecordActionDrawer.tsx`、`BulkMode.tsx`、`RecordsTable.tsx`、`SplitButton.tsx` | PASS |
| T-05 | AC-04/08 | 域名批量条超限原因气泡（在线导出 1000、刷新 1000、离线导出所选 5000、批量催激活前置）、卡片本页选择与菜单互斥 | `zones`/`export`/`core` 浏览器验收 | `ZonesPage.tsx`、`SplitButton.tsx` | PASS |
| T-06 | AC-09 | 新增选择菜单与原因气泡样式、深浅主题与窄屏/减弱动效适配，量测视口几何与对比度 | 浏览器 `zones`/`probe`/`responsive` 截图/量测 | `styles/table-selection.css`、`styles/index.css` | PASS |
| T-07 | AC-10 | 更新文档、浏览器夹具与验收用例，补服务端快照/选择作用域/原因气泡覆盖；运行全量 `tools/verify.ps1` 与真实实例只读走查 | 验证记录与浏览器输出；真实实例状态记录 | `TABLE_DESIGN.md`、`DECISIONS.md`、`API_CONTRACT.md`、`ZONE_DETAIL_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`ZONE_LIST_SELECTION_DESIGN.md`、`frontend/README.md`、`FEATURES.md`、`tests/` | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | table-selection-scope.md 集合定义/动作表 | `selection.ts`、三页/`DataTableHead`/`RecordsTable` | 浏览器 `zones` 卡片/表格本页全选与计数、`probe` 卡片本页按钮、`core` 记录表头与卡片本页断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-02 | table-selection-scope.md 入口与菜单；feature-patterns.md 工具栏选择范围菜单 | `SelectionScopeControl.tsx`、`ZonesPage.tsx`、`SiteProbesPage.tsx`、`RecordsTable.tsx` | 浏览器 `directory`/`probe`/`core` 菜单 `role=menu`、键盘/Home/End/Esc/回焦、禁用原因与 `zones` 紧凑档“更多”锚定断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-03 | table-selection-scope.md 集合语义/摘要 | `selection.ts`、三页筛选与批量条 | 浏览器 `zones`/`directory`/`probe`/`core` 筛选保留、筛选内外计数、反选本页、清除选择与仅选当前筛选结果断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-04 | table-selection-scope.md 作用域与批量动作一致 | `ZonesPage.tsx`、`selection.ts` | 浏览器 `directory` 按清单勾选后手动筛选保留/仅选当前筛选结果、`core` 1001 条选择范围与导出/刷新原因气泡、`zones` 卡片本页选择/反选断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-05 | table-selection-scope.md 动作表；SITE_PROBE_DESIGN.md | `SiteProbesPage.tsx`、`selection.ts` | 浏览器 `probe` 站点选择范围/筛选保留摘要/反选本页/清除/卡片本页入口断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-06 | table-selection-scope.md 服务端分页与集合计算 | `ZoneDetailPage.tsx`、`RecordsTable.tsx`、`BulkMode.tsx`、`RecordActionDrawer.tsx`、`api/hooks/records.ts` | 浏览器 `core` 本地 201 条/服务端 620 条快照筛选参数、失败重试与保留、任务 500 条回退、200 条原因气泡断言 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-07 | API_CONTRACT.md 记录选择快照；table-selection-scope.md 服务端快照 | `routers/records.py`、`services/records.py`、`records.py` hook | `tests.test_records_api`、`tests.test_webui_api_paths`、浏览器 `fixtures.py` 选择快照 mock（过滤/无截断/严格参数/只读/404/502） | 2026-12-29 工作区；verify 374/374 | PASS |
| AC-08 | table-selection-scope.md 动作上限；feature-patterns.md 禁用动作原因气泡 | `ReasonTooltipButton.tsx`、`BulkMode.tsx`、`RecordActionDrawer.tsx`、`SplitButton.tsx`、`ZonesPage.tsx` | 浏览器 `core` 记录快捷 200/任务 500/域名在线导出与刷新 1000、`probe`/`zones` 前置禁用原因断言：唯一 tooltip、`aria-disabled`、无重复 `title`、不触发请求、其他动作可用 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-09 | table-selection-scope.md 验收；tables.md 交付前检查 | `table-selection.css`、三页布局 | 浏览器 `zones`/`probe`/`responsive` 视口分档、深色、减弱动效、无页面横向溢出、菜单/气泡几何与最终截图走查 | 2026-12-29 工作区；verify 全组 PASS | PASS |
| AC-10 | SPEC_WORKFLOW.md 验证与文档正本 | 文档与测试文件 | `tools/verify.ps1 -Jobs 2` 全量 9/9 PASS、真实实例 `-Status -RequireFresh` 与只读浏览器走查 | 2026-12-29 工作区；见验证记录 | PASS（待用户验收） |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 新增覆盖/夹具 | AC-06/AC-07/AC-02 | 增加记录选择快照 mock 与失败/大表场景；不改变既有断言强度 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py`、`core.py`、`probe.py`、`directory.py`、`responsive.py`、`export.py`、`link.py` 等 | 行为变更 + 新增覆盖 | AC-01/02/03/04/05/06/08/09 | 更新筛选保留与文案变更断言；新增选择范围/快照/原因气泡/卡片全选覆盖与关键截图。`zones.py` 的“不应发起额外 API 请求”断言排除顶栏 `GET /api/v1/jobs` 20s 后台轮询，并在关闭显示选项后等待焦点恢复回调完成再输入，修复并行/慢机下的测试竞态；仍保留域名数据请求零新增的强度 |
| `tests/test_records_api.py`、`tests/test_webui_api_paths.py` | 新增覆盖 | AC-07 | 新增 `/api/v1/records/selection` 过滤、严格参数、无截断、只读与路径检查；保留既有用例 |
| `webui/frontend/src/components/table/*` 新增与扩展 | 实现 | AC-01/02/08/09 | 共享原语由三张主表复用，页面不复制近似实现 |
| 文档正本与规格记录 | 文档/规格 | AC-10 | 与行为同步，不把历史变更写成当前行为 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 JS 340.18 kB / gzip 103.85 kB，低于 450 kB / 140 kB 预算；`ZonesPage` 296.16 kB、`ZoneDetailPage` 60.48 kB、`SiteProbesPage` 120.70 kB）。
  - `uv run --locked python -X utf8 -m unittest tests.test_records_api tests.test_webui_api_paths -v`：通过（覆盖选择快照过滤/无截断/严格参数拒绝/只读缓存与 OpenAPI 路径检查）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only core,zones,probe,directory --jobs 2`（含截图）：`BROWSER PASS`，产出全部新增与既有截图（目录 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_dw9x5sxe`），并量测/断言选择菜单、快照、原因气泡与卡片本页入口。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -Jobs 2`：`VERIFY PASS`，9/9 步骤通过、退出码 0、总耗时 84.51s：backend-unittest 374/374、backend-compile、backend-ruff、backend-pyright（0 errors）、frontend-build、api-smoke、live-service（8600 最新、运行实例路由一致 114 个 METHOD/path、SPA 首页正常）、visual-accept 全部 11 组 PASS（82.52s，零 `pageerror` 失败）、whitespace-tracked。首次默认 `-Jobs 4` 在并行高负载下出现 `zones` 额外请求/卡片刷新超时与旧 `probe` 出口缓存断言超时，定位为测试竞态（后台 `GET /api/v1/jobs` 轮询、显示选项焦点恢复 rAF 晚于输入、加载期 5s 超时）而非应用缺陷；修正测试竞态后全量与定向重跑均通过，未降低断言强度。
  - 真实常驻实例：`serve-webui.ps1 -Restart -Port 8600` 按当前模式重启为 PID 48792（仍绑定 `127.0.0.1`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`、未设口令、服务保持运行）；独立调用 `serve-webui.ps1 -Status -RequireFresh -Port 8600` 退出码 0。只读浏览器走查 `http://127.0.0.1:8600/zones`：渲染 50 行、工具栏“选择范围”可见，菜单 `role=menu`、3 个动作、计数 `已选 0 · 当前筛选内 0 · 筛选外 0`、Esc 回焦触发按钮；`http://127.0.0.1:8600/probes`：“选择范围”可见；只读请求 `GET /api/v1/records/selection?account=__probe__&zone=example.com` 返回 `400 未知账号: ['__probe__']`，附加 `&page=2` 返回 `400 不支持的查询参数: page`；`/api/v1/meta` 200；浏览器 `errors=[]`，`webui.log` 无本次异常。未执行任何 Cloudflare 写入。
  - 关键验收截图（桌面 1440，临时证据目录 `C:/Users/Administrator/AppData/Local/Temp/opencode/table-selection-evidence`）：`zones_selection_scope_filtered_1440.png`（筛选外已选与“仅选当前筛选结果”）、`zones_selection_bulk_card_1440.png`（卡片批量条摘要/反选本页）、`zones_selection_scope_1440.png`、`probe_selection_scope_1440.png`、`probe_selection_bulk_filtered_1440.png`、`records_selection_scope_1440.png`、`records_limit_reason_tooltip_1440.png`（200 条上限原因气泡）、`zones_export_limit_reason_tooltip_1440.png`（1000 条在线导出上限原因气泡）。
- 未运行项与原因：Firefox/Safari、真实触屏硬件、读屏软件未实测（沿用项目浏览器验收环境说明）；真实常驻实例只做只读走查，未向真实 Cloudflare 账号提交写入，真实账号下有效大 zone 的选择快照与写入路径由后端单测/浏览器拦截夹具覆盖。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本次新增行为变更使既有“筛选清空选择”断言与文案断言失效（如“清除”改为“清除选择”、表头/卡片本页动作名称含数量），随实现同步更新并在测试归属中登记；`admin-console-design/table-selection-scope.md` 的服务端快照部分按“只读选择快照 + 前端完整记录”实现调整，理由与边界记入本文“关键决策”第 4 条。
- 反向检查：全部源码、测试、夹具、文档改动均可追溯至 AC-01 至 AC-10 或已登记的测试基础设施理由；未提交，保留既有未跟踪用户文件 `webui/frontend/prototype/site-probes-redesign.html` 不变。
