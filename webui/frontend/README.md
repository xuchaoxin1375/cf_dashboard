# WebUI 前端

Vite + React + TypeScript 单页前端。依赖、首次部署与升级见 [DEPLOY.md](../DEPLOY.md)。

## 启动

以下命令在仓库根目录执行：

```bash
# 首次或依赖变更后：按锁文件安装并构建
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
uv run --locked python start_web_ui.py --port 8601 --config <config-dir>/cf_config.json

# 或由 PowerShell 管理后台服务
.\serve-webui.ps1 -Port 8601 -Config <config-dir>/cf_config.json

# 开发模式：Vite 8612，/api 代理到 8600
npm --prefix webui/frontend run dev
```

前端所有请求直接访问真实 `/api/v1`；浏览器验收通过 Playwright 拦截 `/api/v1` 返回固定响应。
局域网访问与访问口令见 [USAGE.md](../USAGE.md) 的“局域网访问”；后端设了口令时前端 401 会显示访问口令页。

## 构建体积

- 路由页面 `ZonesPage`、`ZoneDetailPage`、`SiteProbesPage`、`SettingsPage`、`Advanced` 使用 `React.lazy` + `Suspense` 按路由加载；全局 `TaskDrawer` 在打开时按需懒加载；入口只保留应用壳、认证、顶栏、侧栏与公共弹窗。
- 入口预算：≤450 kB minified / ≤140 kB gzip。`npm run build` 末尾由 `scripts/check-bundle.mjs` 检查，超限直接失败；不通过调高 `chunkSizeWarningLimit` 静音。
- 当前基线：入口 325.75 kB / gzip 99.08 kB；`ZonesPage` 269.26 kB、`ZoneDetailPage` 54.17 kB、`SiteProbesPage` 102.21 kB、`Advanced` 25.57 kB、`SettingsPage` 25.99 kB、`TaskDrawer` 12.18 kB、`EmailRoutingWorkspace` 55.32 kB（共享 `emailRouting` 2.26 kB），以及共享 `PreviewPanel` chunk 22.97 kB 与 `useStickyFooterHeight` chunk 42.48 kB。新增顶层依赖、路由或重面板后重跑构建；超预算先拆首屏不需要的依赖或按需加载，再考虑调整预算并记录理由。

## 加载策略

- 记录表按总量分档：首次请求 50 条；`total <= 50` 时第一页就是全部，直接本地；
  `51–500` 再请求一次 `all=true` 取回全量后本地处理；`>500` 保持服务端分页，
  排序/筛选/翻页走请求，并以当前数据占位避免闪骨架。
- 本地模式下搜索 150ms 防抖，类型/代理/两态排序/分页全部即时完成，不请求后端。
- 编辑保存、批量改内容成功后直接更新本地缓存，不重新拉整表；批量删除更新本地并在
  服务端分页模式下后台刷新当前页；导入可能批量新增/更新，后台重拉一次且保留当前数据。
- 主数据表复用 `components/table/` 共享原语，表头 40px（14px/500）、行高 44px（正文 14px）；列宽拖动只改目标列，右缘为 10px 热区（触屏粗指针 16px）与 2×20px 短分隔线，拖动中通过 `useColumnWidthPreview` 直接改 `<col>` 与表格 `min-width` 做 DOM 即时预览，松手才提交到偏好与 localStorage，不逐帧重渲染整表；键盘方向键 8px（Shift 32px）、Home/End 最小/最大、Enter 或双击恢复默认、Esc 取消拖动；1023px 以下切记录卡片，不显示表头。
- 工具栏“显示选项”打开锚定三页签面板（显示列/列顺序/列宽）：固定列只读、可选列复选框即时生效并同步卡片视图，隐藏列保留顺序；操作说明默认收起，点击标题右侧信息图标展开且随页签切换内容；列宽页签展示各列当前宽度与范围；底栏按页签提供恢复默认显示列/列顺序/列宽、恢复全部默认（全默认禁用）与带图标的完成主按钮；表头整格拖动可调整数据列顺序（横向 ≥5px、忽略排序按钮与把手、Esc/取消恢复、触屏使用显示选项）；点外/Esc/完成关闭，Esc 与完成回焦触发按钮。共享规范见 [TABLE_DESIGN.md](../TABLE_DESIGN.md)。
- 三张主表统一复用共享 `TableFooter` + `TablePagination` + `useStickyFooterHeight`：范围统计、每页条数（`50/100/200`）、页码按钮与跳页同栏；表卡 `overflow: clip`，表尾进入可吸底区域后启用 `table-footer-sticky`，批量条按 `--sticky-footer-height` 停靠上方。工具栏“条件筛选”打开 560px 三段式条件面板，草稿/应用分离，生效条件以 chips 展示并可编辑/移除/清除；条件层与搜索、既有快捷筛选取 AND；记录查询/导出与域名目录导出支持 `condition`/`match` 条件参数（见 [API_CONTRACT.md](../API_CONTRACT.md)）。字段配置与本地匹配见 `shared/recordFilterSpec.ts`、`shared/zoneFilterSpec.ts`、`shared/siteProbeFilterSpec.ts`。
- 名称/类型/内容表头按钮两态排序：新列从升序开始，同列在升序/降序间切换，不再点回“未排序”；
  回到默认顺序用工具栏“重置排序”（排序激活时出现），DNS 记录与网站拨测在 1023px 以下用工具栏“排序”下拉的“默认顺序”；域名管理在“更多操作”弹窗提供“重置排序”，卡片视图在“排序”分区选择默认顺序。
- 预览面板读取任务的真实结果（`/api/v1/jobs/{id}/results`）。
- 任务列表有运行中任务时 3 秒轮询，空闲时 20 秒；单任务详情仅在运行中 2 秒轮询，
  任务日志仅在运行中自动刷新。
- 任务抽屉关闭（卸载 `TaskPanel`）时，预览任务详情与任务日志停止轮询；重新打开后再拉取。
- 高级页按分区路由加载，只请求当前分区需要的数据；离开域名详情页后卸载记录 hooks，不再继续加载当前域名记录。
- 账号默认不选中，需在顶栏账号选择器显式选择；域名目录默认不读取，打开顶栏域名选择器、进入 `/zones` 或邮箱转发面板时才按需加载。顶栏域名选择器不要求先选账号：未选账号时只展示“全部账号”标签，选中账号时提供“当前账号/全部账号”标签，搜索同时匹配域名与账号，选择后一次更新顶栏账号与域名但不自动打开详情。添加域名直接打开建域弹窗，不依赖已有域名列表，也不会自动选中第一个域名。
- 域名详情页与任务抽屉：`/` 重定向 `/zones`，域名管理行“详情”使用 `Link` 导航到 `/zones/:account/:zone`，跨账号查找命中与高级页“打开域名详情”导航到同一路由并同步顶栏账号与域名；页面顶部为面包屑“域名管理 / 域名”，进入后滚动到顶部并聚焦 `h1`。从域名管理进入时把列表视图（范围/搜索/状态/条件/排序/页码/每页条数/仅看已选）写入 history state，面包屑/后退/刷新恢复；直接深链通过 `useZones(account)` 补全 Zone 元信息。记录表复用 `RecordsTable`（`bulkSlot`、`locked`、`footerSticky={false}`），勾选记录进入页面内批量模式（仅快捷条直接写入已选）；操作栏常驻“批量工具”菜单（`BulkToolsMenu`，更新/清理分组）打开页面内右侧 `RecordActionDrawer`，按表单→预览→执行；已勾选时默认作用域“已选记录”并提交 `record_ids`，可切换“当前域名全部记录”不提交 `record_ids`，未勾选时仅当前域名全部可用；范围附件在动作面板作用域区展示并可移除。执行预览不再自动打开任务抽屉，Toast 提示任务编号。`TaskDrawer` 为全局右侧抽屉（400px、宽屏推开主内容、`≤1180px` 覆盖带遮罩），侧栏“任务与日志”与顶栏活动按钮任意页面可开，高级页任务链接通过 `openJob(jobId)` 直接打开并选中；详情页与任务抽屉共存，打开任务抽屉收起动作面板，打开动作面板关闭任务抽屉。动作面板打开时记录表锁定交互仅可滚动；Esc 仅关闭动作面板并回焦“批量工具”触发按钮，桌面推挤模式不困住焦点，`≤1024px` 覆盖模式在面板内循环焦点；批量工具菜单支持方向键/Home/End/Esc/点击外部。快捷设为已代理/仅 DNS 只提交可代理类型并在启用代理时显式携带 `ttl: 1`。
- 域名详情页邮箱设置面板：动作栏在“批量工具”与“刷新”之间提供“邮箱设置”（`data-email-settings-trigger`），打开页面内右侧 `EmailRoutingDrawer`（`#zone-detail-email-drawer[data-email-settings-panel]`），与 `RecordActionDrawer` 互斥，复用 `zone-detail-action-drawer` 外壳与推挤/覆盖/占满断点；记录表保持可见并锁定交互，批量条收起且关闭后恢复已选；打开邮箱面板关闭任务抽屉并收起动作面板；打开任务抽屉收起任意右侧面板；Esc/遮罩/关闭按钮关闭并回焦“邮箱设置”触发按钮，桌面推挤不困焦点，≤1024px 覆盖模式在面板内循环焦点。面板单列渲染共享 `EmailRoutingWorkspace`（账号级目标邮箱、域名设置与子地址开关、catch-all、按前缀规则、高级详情与注意事项），固定当前账号/域名并显示当前启用状态；域名管理行操作“邮箱”（`data-open-zone-email`）使用 `Link` 进入 `/zones/:account/:zone`，route state 携带 `zoneMeta`、`zonesView` 与 `openEmail: true`，详情页自动展开邮箱面板，面包屑返回仍恢复原列表筛选/分页；卡片视图同样提供“邮箱”。域名邮箱设置支持未启用时“启用并转发到 `<目标>`”、停用内联二次确认（失败保留启用）、子地址开关即时保存与失败回滚重试；启用/停用成功后失效 `records-bootstrap`/`records-page` 查询；转发设置支持账号注册邮箱候选行与默认选择、页面加载不自动创建目标、显式写入前确保账号邮箱经 Cloudflare `verified` 回读（仍待验证则停止且不改 DNS/MX/路由/规则）、catch-all 覆盖确认与停用保留动作、规则创建/编辑/启停/删除/只读原因展示与重复/校验错误内联保留输入。
- 域名管理页跨域名批量工具：`ZonesPage` 页头“按清单移除”之后、“导出全部”之前放置共享 `BulkToolsMenu`（四类记录级动作、更新/清理分组、上下文提示与附件摘要、账号读取中/无账号时禁用并说明），无需勾选即可打开 `ZoneBulkActionDialog`（`min(760px, 100%)` 模态弹窗，复用 `useDialogFocus`、Esc/遮罩回焦触发按钮）。作用域三档：已选域名（精确 `(account, zone)`，单次上限 1000，单账号标签“已选域名（N 个）”、跨账号追加“，跨 M 个账号”）、当前账号全部域名（页面范围非全部账号且有可用账号时可用，否则真禁用并显示原因）、全部账号所有域名（按配置账号生成 `{account, zone: ""}`）；有勾选默认已选域名，无勾选按页面范围默认当前账号或全部账号。预览中/提交中/执行中锁定作用域，切换作用域清除旧预览与结果但保留草稿；搜索/状态/条件筛选不缩小全部域名范围。`buildZoneBulkJobPayload` 生成 `zone_targets` 与对应 `accounts` 载荷（不提交 `domains`/`record_ids`）并保留动作参数、runtime 与范围附件；`ActionForm` 支持 `domainScope` 跨域名范围文案与首焦适配，`PreviewPanel` 支持范围摘要、账号/域名上下文、分页与分页宽表容器内横滚；预览/执行复用现有任务 hooks 与 Toast，预览打开聚焦返回控件，返回表单恢复首字段/标题焦点，执行成功关闭弹窗并保留页面勾选；作用域区显示范围附件并支持移除，移除后把焦点移回当前作用域或关闭控件。
- 域名列表加载态：顶栏账号/域名选择器与域名管理页使用骨架行/骨架卡片，加载中不显示误导性的 0 计数并显示读取中状态；刷新时保留当前列表并显示刷新中，刷新失败保留上次结果并可就地重试；邮箱转发域名下拉在加载中显示“正在读取域名…”。加载样式收在 `src/styles/loading.css`，复用 `.skeleton-line`、`.progress-track` 等现有原语。
- 批量建域为后台任务：提交后弹窗进入执行/结果面板，按 1 秒轮询 `GET /api/v1/zones/batch-tasks/{id}`（页面进入后台时暂停轮询，恢复焦点时立即刷新），展示真实进度、已用时与估算剩余、本轮生效参数、“正在处理”域名（含限流退避倒计时与重试次数）、结构化执行记录与逐项明细表；支持需关注筛选、取消、继续未处理项、重试可重试失败项、复制 NS 与导出 CSV，执行中禁止关闭，终态聚焦完成。任务标识写入 `sessionStorage`（`cf-zone-batch`），刷新后自动恢复弹窗与轮询；服务重启导致任务 `404` 时保留最后快照并提示重新填写。上次参数写入 `cf-zone-batch-params`。
- 域名表复用共享主数据表原语与 `records-table` 协议：固定列组 + 填充列吸收剩余空间，勾选列粘左、操作列粘右；域名/账号/状态/Zone ID/Nameservers 表头两态排序，排序激活时在“更多操作”弹窗提供“重置排序”；列宽拖动/键盘调整（Esc 取消）、表头整格拖动列顺序与“显示选项”三页签（显示列/列顺序/列宽）；当前账号范围偏好写入 `cf-zones-cols`，全部账号范围单独写入 `cf-zones-directory-cols`，兼容旧平铺列宽自动迁移。
- 域名管理列表视图与卡片：`useViewMode` 读取 `cf-zones-view-mode`，无显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格，手动切换写入显式选择并跨断点/刷新保持；只挂载表格或卡片一套 DOM，切换不重置筛选/排序/分页/选择/列偏好、不发额外请求、不写 URL。卡片宽屏响应式多列、窄屏单列，无顶部控制条；`useCardDisplayMode` 读取 `cf-zones-card-display-mode`（默认简洁）。简洁卡片按当前可见列生成带键名摘要并提供“更多字段与操作”按钮；详细卡片固定顺序展示账号/状态/Zone ID/Nameservers/原始状态，忽略列显隐与列顺序且不渲染展开按钮。切换视图/密度保留已打开摘要内容，窄屏显式表格视图仅在 `.zones-table-wrap` 内横滚。
- 域名管理单行工具栏与“更多操作”弹窗：工具栏 `flex-wrap: nowrap`，按容器 `clientWidth` 三档（`<740px` 紧凑、`740–919px` 中档、`≥920px` 宽档；视口 `≤800px` 强制紧凑），常驻账号范围、内联搜索（`≤800px` 为搜索图标按钮 + 模态底部搜索弹窗）与右对齐“更多”。中/宽档内联条件筛选与显示选项，宽档再内联表格/卡片视图切换，内联项不在弹窗重复；状态快捷筛选位于弹窗“状态”分区，卡片视图在弹窗内提供排序、卡片显示、选择/取消本页；动作列表承载未内联的条件筛选/显示选项、按清单勾选、仅看已选、重置排序（排序激活时）。`planToolbarOverflow` 在无附加分区且仅剩一个动作时用 `ToolbarInlineAction` 回放行内、无内容不渲染“更多”；计数在范围摘要与弹窗摘要可见。
- 行/卡片摘要抽屉（中间抽屉）：点击表格行/卡片非交互区域、名称按钮或简洁卡片“更多字段与操作”在右侧打开 `SideSummaryDrawer`；`>800px` 为非模态分层覆盖层（`role="dialog" aria-modal="false"`、固定右侧、`z-index: 65`、无遮罩、无 body 让位、不抢/不困焦点，主内容与侧栏可点击），允许适度阴影与聚焦层次（阴影令牌、`:focus-within` 描边、活动行左侧强调条/活动卡片描边）；宽屏点击抽屉外部非触发区域默认关闭且不抢焦点（焦点留在实际点击目标），点击内部不关闭；点击另一行/卡片摘要触发器只替换内容并更新活动行标识，不重挂载、不重播动画；`≤800px` 切换为模态底部弹窗（原生 `<dialog>`、遮罩、焦点圈定、正文内滚）。Esc/关闭按钮（窄屏含遮罩）关闭后回焦当前行/卡片触发元素，宽屏点外关闭不强制回焦；被删除或切换范围自动关闭，仅被筛选临时隐藏时保留。抽屉展示域名、账号、状态、原始状态、Zone ID、Nameservers 与目录快照已有字段（Cloudflare 账号/ID、套餐、类型、暂停、开发模式、创建/激活/修改时间、原始 Nameservers；缺失省略），字段区下方由 `ZoneSummarySections` 追加只读“邮箱转发”（启用/子地址/catch-all/规则数/MX 与非 Cloudflare MX 提醒）与“DNS 记录”（总数/类型分布/代理数/前 3 条预览）分区：复用与详情页相同的 React Query 缓存键，缺失或过期时只读 GET 并缓存，加载/失败可重试，刷新失败保留缓存并提示；不写 Cloudflare。操作含详情、邮箱、复制 NS、复制 Zone ID、催激活（仅 `pending`/`moved`），复用行入口路由与 Toast。点击勾选框、链接、按钮、标签或存在文本选区不触发打开。
- 跨账号域名目录：域名管理页账号范围默认取顶栏已选账号，顶栏未选账号时默认“全部账号（N 个）”；页面内切换范围不改变顶栏账号与域名。账号范围选择器 `ZoneAccountScopePicker` 为自定义下拉（复用共享 `AnchoredPopover`）：账号名左对齐、目录缓存域名数量列右对齐（固定列宽 `tabular-nums`）且数字不带单位，顶部信息图标说明“数字为目录缓存中的域名数量”；有缓存时全部账号显示缓存域名总数（触发与选项标题补充完整账号数与缓存域名数）、单账号显示缓存域名数；未同步账号显示 `未同步`（同步中且无缓存显示 `同步中`），目录加载中或读取失败时数量列留空，不显示误导性的 0；计数不随搜索/状态/条件筛选变化，也不发额外请求，目录 revision 变化后自动更新；支持点外关闭不抢焦点、Esc 回焦、方向键/Home/End、Enter/Space 选择并回焦。条件筛选面板“账号”值选项以 `账号（N）` 显示同一缓存计数，chips 摘要与可访问名保持纯账号名。页头状态行（`zones-context`）集中展示范围、域名总数、待激活/待迁移、已缓存账号覆盖、缓存时间/未同步/待更新与筛选计数；页眉状态行右侧提供页面级“重要提示”铃铛（`ZoneNoticesBell`，默认收起，有 warning/error 提示时显示角标；固定在 `/zones` 页眉而不放全局顶栏，避免全站加载目录/同步数据或顶栏入口随路由显隐，详见 [CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)），浮层列出手动/自动拉取说明、同步失败/取消、未同步/待更新账号与待激活/待迁移快捷筛选，支持点外关闭不抢焦点、Esc/关闭/Tab 回焦；严格手动长说明只在浮层内展开，不再常驻表格上方。`ZoneDirectorySyncPanel` 位于页眉与工具栏之间：空闲（`idle`/`done`）默认收起为单行摘要（状态 + 同步/重试操作 + “查看详情”），不渲染进度、槽位、明细与日志；点击“查看详情”后展开真实账号完成计数与进度条、并发 4 槽位、已读取域名数、用时、上次同步时间、逐账号明细紧凑表与自动跟随的同步日志；活跃或部分失败/取消时自动展开，全部成功后自动收起，提供取消同步、重试失败账号与同步当前范围/全部；`useZoneDirectory` / `useZoneDirectorySync` / `useZoneDirectorySettings` 使用查询键 `["zone-directory"]`、`["zone-directory-sync"]`、`["settings", "zone-directory"]`，活跃运行每 1 秒轮询，`revision` 变化时重读目录并在终态刷新受影响账号查询。设置页同时维护同步账号并发（默认 8，范围 1–20）与账号内请求间隔（默认 0.5 秒，范围 0.1–5 秒），数字项失焦/回车校验并即时保存；同步面板并发徽标与槽位按当前运行快照 `params.account_workers` 展示。首次进入先展示缓存行与旧数据；自动拉取默认关闭（严格手动），关闭时页眉状态行、重要提示浮层、同步面板与顶栏选择器提示手动模式，进入页面、切换范围与打开选择器均不自动 `POST` `stale_only` 同步，无缓存时显示手动同步空态与选择器跳转入口；开启后仅对缺失或超过设置间隔的账号触发一次 `stale_only=true` 自动同步，失败后不自动循环重试。
- 独立设置页（`/settings`）：`SettingsPage` 懒加载路由与侧栏“系统”分组入口，采用铺满宿主内容区的 VS Code 式设置工作台（`SettingsPanel`）：`.main:has(.settings-page)` 取消外层 padding，工作台占满顶栏下、侧栏右到视口右/下边缘，无居中最大宽、卡片外边距/阴影或夸张外缘留白。顶栏为两行：第一行通栏搜索框（含清空、Esc 清空与右侧漏斗筛选按钮，筛选浮层“仅显示已修改”含计数、点外/Esc 关闭并回焦与激活态），第二行为“设置”标题与“共 N 项设置 / 找到 M 项 / 已修改 M 项”计数；左侧分类树（`SettingsNav`，208px、`role=tree`、方向键/Home/End/展开折叠、选中白底蓝描边与计数、当前分类默认展开），右侧一次展示一节内容，分组内提供自动拉取开关与间隔、同步账号并发与账号内请求间隔，内容区左留 24px 以上给行首图标槽位。首期分类“域名目录”下分组“自动同步”包含纯文本当前生效/最近保存摘要、启用自动拉取复选框、间隔 5–1440 分钟（默认 60）与严格手动/自动拉取规则说明；数值非法输入内联报错并保留输入。修改即时保存：复选框点击立即提交、间隔失焦或 Enter 提交，保存中禁用控件并显示“保存中…”；失败回滚到确认值并在行内显示纯文本错误与“重试保存”，重试按当前确认值合并目标项不覆盖其他已保存项；确认值相对默认值不同时在行首显示恢复默认图标（悬停/读屏名称含“已修改”），成功后以带勾图标的纯文本短提示显示 4.5 秒后收起；不设整页保存按钮、未保存草稿或 `beforeunload`。搜索/筛选时右侧改为扁平结果（分类 › 分组上下文）与可清除空态，无结果隐藏左树；窄屏（`<=760px`）左树收为分类选择器，完整铺满视口且只滚内容区。外观使用设置工作台局部 VS Code 风格令牌（浅/深色分别映射中性表面、蓝色交互色、自绘白底蓝勾方形复选框、2px 控件/菜单圆角、左树选中蓝描边与 26/22px 分组标题；摘要、说明、保存/错误提示不做彩色卡片或胶囊），不改动应用外壳与公共组件外观。保存后通过 `useSaveZoneDirectorySettings` 更新设置缓存并失效目录查询；设置查询失败时全局按自动拉取关闭处理，首次读取失败在内容区提供重试。
- 所选域名刷新：域名管理页批量条“刷新所选”创建后台任务并打开 `ZoneRefreshDialog`；弹窗复用 `.remove-zones-*` / `.moved-removal-*` / `zone-result-table` 协议展示真实计数进度条、并发 4 槽位、活动项、逐项紧凑表（序号、账号、域名、状态、说明）与执行记录，支持取消刷新、终态重试可重试失败项与关闭；活动期间禁止关闭（Esc/遮罩/按钮给出提示），终态自动聚焦关闭按钮。`useZoneRefreshTask` 使用查询键 `["zone-refresh-task", taskId]`，活跃每 1 秒轮询，`revision` 变化或终态时失效目录查询与受影响账号 `["zones"]` 缓存；标识写入 `sessionStorage`（`cf-zone-refresh-task`）并在刷新后恢复弹窗，`404` 时保留最后快照、提示已失效并清理标识，不重复提交。
- 全部账号范围表格增加“账号”列，支持表头域名/账号/状态/Zone ID/Nameservers 两态排序、本地分页（默认 50，可选 50/100/200）与跨页选择；选择按账号与 `zone_id` 标识并保存到 `sessionStorage` 的 `cf-zones-directory-selected`。当前账号范围沿用原列集合与 `cf-zones-selected`。页头与批量条导出改为 `SplitButton`：页头主按钮“导出全部”创建在线详细导出任务，下拉为“离线导出全部（缓存）”与“离线导出当前筛选（缓存）”；批量条主按钮“导出所选”在线导出所选，下拉“离线导出所选（缓存）”。离线导出调用 `GET /api/v1/zones/directory/export-offline.csv` 或 `POST /api/v1/zones/directory/export-offline-selected.csv`，只读目录缓存并解析覆盖/缺失/过期与行数响应头提示数据使用缓存时间；在线导出弹窗 `ZoneExportDialog` 复用刷新弹窗与紧凑表格协议，展示账号发现明细表、真实进度、并发槽位、逐项状态与说明、邮箱转发告警与执行记录，支持取消、重试可重试失败项、下载 CSV（显示行数与错误行提示）、`sessionStorage`（`cf-zone-export-task`）刷新恢复与 404 失效；CSV 列、`source`、`synced_at`、`exported_at` 与错误行语义以 [API_CONTRACT.md](../API_CONTRACT.md) 与 [ZONE_EXPORT_DESIGN.md](../ZONE_EXPORT_DESIGN.md) 为准。复制 NS 跨账号使用 `账号/域名: ns1 ns2`。
- 域名管理页支持勾选域名（表头复选框全选当前页/当前筛选结果并显示半选，切换搜索/状态清空选择；卡片视图同样可勾选，且“更多操作”弹窗提供选择/取消本页全部），底部批量条提供复制 NS、导出所选 split button（在线详细导出所选/离线导出所选）、批量催激活与移除域名；批量催激活只对所选 `pending`/`moved` 域名按所属账号逐项调用 `POST /api/v1/zones/activation-check`（最多 4 并发），运行中禁用勾选与操作并显示进度，结束后汇总成功与失败明细并支持重试失败项。
- 按清单勾选与仅看已选：`ZonesPage` 的“更多操作”弹窗提供“按清单勾选”动作（`data-zone-list-select-trigger`，目录首次加载或无可用账号时禁用），打开 `ZoneListMatchDialog`；弹窗说明当前账号范围并调用只读 `POST /api/v1/zones/directory/match`，支持多行粘贴与 `.txt`/`.csv` 文件导入（2MB 上限、默认清理写法可关闭），匹配中禁用关闭与操作、失败保留输入。结果展示命中条目/Zone 数、有效/重复/无效/未匹配与未同步账号提示，可展开无效行、未匹配原因（账号未配置/不在当前范围/账号尚未同步/未找到该域名）和将勾选域名列表；已有选择时可勾选“先清空当前选择”，默认追加并显示勾选后总数。确认后写入现有本机选择、清空搜索与状态筛选、回到第 1 页并自动进入“仅看已选（N）”视图；弹窗内“仅看已选（N）”动作（`data-zones-selected-only`，`aria-pressed`）只显示当前范围已选行（退出保留选择），清空选择、切换账号范围或修改搜索/状态筛选时退出。弹窗宽度 `min(760px, 100%)`，390px 下底栏换行且页面无横滚，复用 `useDialogFocus` 初始聚焦、Esc 关闭与结果主按钮回焦。
- 批量移除所选域名（任意状态）：确认弹窗列出域名与状态、警示不可恢复，说明最多同时移除的并发数，点击移除按钮二次确认（默认焦点在取消）；执行阶段冻结目标快照并以最多 4 个并发调用 `POST /api/v1/zones/delete`，展示并发槽位、并发数、进行中/等待/已移除/失败计数与逐项状态（不显示百分比数值，进度条仅作视觉反馈），成功后行淡出并从列表缓存移除，失败项保留错误与“重试失败项”；弹窗入场、进度条宽度、并发槽位、状态项与结果提示使用 CSS 过渡，`prefers-reduced-motion` 下由全局规则关闭。关闭弹窗后清空已移除项选择并按需刷新列表。
- 批量移除所选域名（任意状态）：确认弹窗列出域名与状态、警示不可恢复，说明最多同时移除的并发数，点击移除按钮二次确认（默认焦点在取消）；执行阶段冻结目标快照并以最多 4 个并发调用 `POST /api/v1/zones/delete`，展示并发槽位、并发数、进行中/等待/已移除/失败计数与逐项状态（不显示百分比数值，进度条仅作视觉反馈），成功后行淡出并从列表缓存移除，失败项保留错误与“重试失败项”；弹窗入场、进度条宽度、并发槽位、状态项与结果提示使用 CSS 过渡，`prefers-reduced-motion` 下由全局规则关闭。关闭弹窗后清空已移除项选择并按需刷新列表。
- 跨账号待迁移域名移除：域名管理页顶部“移除待迁移”打开 `MovedRemovalDialog`，先展示范围选择（“当前账号”仅在顶栏已选账号时可用并默认选中，否则默认“全部账号”；顶栏已选账号时默认“当前账号”），点击“扫描待迁移域名”后调用 `POST /api/v1/zones/moved-removal-tasks`（提交 `scope` 与 `account`）并按 1 秒轮询快照（`scanning` / `deleting` / `cancelling` 活跃，`awaiting_confirm` 停止自动轮询）。扫描阶段后端最多 4 个账号并发，前端展示扫描并发槽位（复用 `remove-zones-slots`）、正在扫描数量/已扫描计数、各账号扫描明细紧凑表（序号、账号、状态、Zone 总数、待迁移、说明）以及按发现顺序实时列出已发现待迁移域名的紧凑表（序号、域名、账号、Zone ID、状态），并显示结构化“扫描进度日志”面板（自动跟随最新事件、限高滚动）；扫描完成用发现表格展示并默认全选，支持逐项勾选、表格上方按账号快速勾选、清空与“更换范围”（取消待确认任务并返回范围选择）；点击移除按钮二次确认后提交 `confirm`。删除阶段展示并发槽位（固定 4 并发）、进行中/等待/跳过/已移除/失败计数与“删除进度日志”，并用同一紧凑表格展示序号、域名、账号、Zone ID、状态与说明，支持取消任务与重试可重试失败项；终态刷新受影响账号的 `["zones", account]` 缓存并提示结果。任务标识写入 `sessionStorage`（`cf-moved-removal-task`），刷新后自动恢复弹窗；服务重启 `404` 时保留最后状态并提示重新选择范围；关闭等待确认的弹窗会请求取消任务并清理标识。弹窗宽度 `min(720px, 100%)`，表格在容器内限高滚动、窄屏容器内横滚且页面不横滚。
- 按清单移除域名：域名管理页顶部“按清单移除”打开 `ListRemovalDialog`（复用 `ZoneRemovalShared` 的进度日志、账号明细表、紧凑条目表与结果事件渲染，沿用 `.remove-zones-*` / `.moved-removal-*` 样式协议，弹窗宽度 `min(720px, 100%)`，`.remove-zones-body` 以 `minmax(0, 1fr)` 约束窄屏容器内横滚）。设置阶段选择当前账号/全部账号范围，提供 `textarea` 与 `.txt`/`.csv` 文件选择（浏览器按 UTF-8 读取、2MB 上限）；文件选择后自动填入并调用 `POST /api/v1/zones/list-removal-preview` 解析，手工粘贴需点“解析清单”。预览展示有效/重复/无效条数、限定账号条数、无效行与有效条目折叠明细，无效或空清单禁用“扫描匹配域名”。创建任务调用 `POST /api/v1/zones/list-removal-tasks`（`scope`、`account`、`text`），按 1 秒轮询快照（`awaiting_confirm` 停止轮询）；扫描阶段展示并发 4 槽位、账号进度条、清单有效数/已匹配数、账号扫描明细（匹配数列）、实时匹配紧凑表与扫描日志；确认阶段默认全选，支持逐项/按账号快速勾选（半选）、全选/清除、“更换清单/范围”（取消任务并清空已解析清单、保留范围），并展示未匹配清单条目原因折叠表与失败账号；删除阶段显示并发槽位、计数、当前账号、进度日志与逐项表，支持取消与失败重试；终态刷新受影响账号 `["zones", account]` 与目录缓存。任务标识写入 `sessionStorage`（`cf-list-removal-task`），刷新恢复；服务重启 `404` 时保留最后状态并提示重新选择清单与范围；关闭等待确认弹窗会取消任务并清理标识。
- 网站拨测（`/probes`）：独立工作区页签 `站点清单 / 拨测记录 / 出口配置`。站点清单复用共享主数据表原语、1023px 以下默认 `zone-cards` 卡片与手动表格/卡片切换（`cf-site-probes-view-mode`），表头 40px/行高 44px、七列（站点 190 含备注与来源标签、结论与原因、DNS 解析、robots.txt、首页、生效出口 138、异常 / 最近）、列宽调整（Esc 取消）、表头整格拖动列顺序与“显示选项”三页签（显示列/列顺序/列宽，偏好 `cf-site-probes-cols`）；顶部摘要展示全部/启用/需要关注/正常/未拨测与各结论计数、定时/默认出口与代理可用状态/默认探测方式/DoH/最近轮次；结论快捷 chips 可与搜索（带清空）、仅看异常、条件筛选（站点/备注/结论/启用状态）、表头两态排序与“重置排序”叠加；工具栏提供表格/卡片切换、显示选项、刷新与导出当前筛选后的最新结果 CSV（`site_probe_latest_<时间戳>.csv`，UTF-8 BOM 与公式注入防护）；本地分页默认 50（50/100/200），勾选跨页保留，底部批量条支持立即拨测所选（含暂停站点）、启用/暂停自动拨测与移出清单。站点详情弹窗展示最新结论与原因、测量条件（生效出口/探测方式及覆盖来源、DoH、最近拨测、连续异常）、DNS/`robots.txt`/首页明细与最近 5 条历史（读取 `/api/v1/site-probes/sites/{id}/history`，含加载/失败重试/空态），并维护备注、参与自动拨测、探测方式覆盖与出口覆盖（无启用代理时提示并拒绝保存）；暂停站点仍可手动立即拨测。添加弹窗保留单个添加与粘贴/`.txt`/`.csv` 批量导入（展示新增/已存在/无效统计与无效明细）；设置弹窗仅维护定时开关、间隔（5–1440）、默认探测方式（标准 GET / 轻量 HEAD 默认 / 极简）与 DoH 主解析器，并提示出口配置已移至独立页签。运行面板按 1 秒轮询 `/api/v1/site-probes/runs/{id}` 展示真实处理计数、各结论计数、当前处理站点、已用时、冻结参数、进度条与“取消本轮”，终态提供“查看记录”“重试失败/未完成（N）”与关闭；活动轮次期间禁止重复启动，刷新页面按总览 `active_run` 恢复。`拨测记录` 页签调用 `GET /api/v1/site-probes/runs`（状态筛选、run_id/主机名搜索、分页），行操作可打开轮次详情弹窗或重试；详情展示元信息、结论计数、逐项紧凑表格（序号、站点、状态、结论/原因/未完成原因、逐项生效出口/方式）、搜索与类型筛选，并支持导出全部或所选 CSV（`site_probe_run_<run_id>_all|selected_<时间戳>.csv`）及重试。已中断轮次列表与详情显示服务重启中断原因。`出口配置` 页签维护默认出口模式与独立拨测代理（批量添加、单项开关、删除、“发现本机代理”按代理实例与监听端口两级下拉选择后添加、保存前逐条测试连通性、地址脱敏、默认/单站覆盖校验不回退直连、先保存设置再保存代理避免旧设置拦截）；默认直连且无单站代理覆盖时代理池区域折叠为摘要（已保存/启用数量）并提供“展开配置代理池”，切到代理模式或存在单站覆盖时自动展开，手动展开后可收起；发现区提供“发现时用 DoH 验证可用性（较慢）”开关，默认关闭按本机候选可用处理并标注未验证，开启后逐个经 DoH 验证并显示可用/耗时；发现、测试、候选添加与保存按钮均带语义图标并使用可见按钮样式。域名管理页批量条“发送到拨测”打开同步弹窗：展示来源标签、将新增/已在清单预览、三种动作（加入清单 / 立即拨测 / 加入并拨测）、单次出口选择、结果提示与“打开网站拨测”入口；不建立持续同步。
- 其他批量操作执行反馈：批量改内容/删除在弹窗顶部显示忙态条并给按钮加 spinner；批量设代理在批量条按钮上显示“设置中…”并防重入；预览任务与任务详情用真实进度条、中文状态与骨架占位，提交执行/重跑/取消在请求期间禁用并显示忙态。
- 局域网/口令模式：后端要求 `X-Auth-Token` 时，前端在 401 后显示访问口令页；验证成功写入 `localStorage`（`cf_token`），刷新免输。登录后顶栏钥匙图标可修改口令，校验当前口令后把新口令写入后端口令文件（PBKDF2 哈希），本浏览器自动改用新口令，其他设备旧口令立即失效。服务为 HTTP 明文，只用于可信局域网。
- 跨账号查找位于域名管理页页头“跨账号查找”弹窗（`FindDialog`），创建批量后台任务后每 1 秒轮询进度；支持单/多域名清单粘贴与 `.txt`/`.csv` 文件导入（解析预览有效/重复/无效行），按域名汇总命中、未找到、读取失败与未检查账号；默认每个域名“找到第一个就停止”，可切换扫描全部账号，命中后终态可“继续查询剩余”；活动期间禁止关闭弹窗，可取消并保留已完成域名结果。任务标识写入 `sessionStorage`（`cf-find-batch-scan`），刷新后自动恢复弹窗与轮询；服务重启导致任务失效（`404`）时保留最后快照并提示重新查找，清单表单仍可重新输入。`/advanced` 默认进入配置向导，旧 `/advanced/find` 重定向到 `/zones`。
- 跨账号查找命中明细表可单击（或点域名按钮、键盘 Enter、操作列“管理 DNS”）关闭查找弹窗并导航到统一可编辑域名详情页 `ZoneDetailPage`（Zone 信息、nameservers 与 DNS 记录）；记录复用 `useRecordsBootstrap` / `useRecordsServerPage` 分档加载与缓存（加载态、失败重试、空态；超过 500 条走服务端分页）。已移除只读 `FindDetailDialog` 与“打开工作台”入口；查找终态打开详情或关闭弹窗后清理 `cf-find-batch-scan`，活跃任务保留标识供返回域名管理时恢复。
- 记录、域名、账号分别显示加载/失败状态，失败可单独重试，不会互相遮住。

## 功能与接口

- 账号、zone、DNS 记录（小 zone 全量本地、大 zone 服务端分页）、meta、任务列表与详情。
- 访问口令：`meta.requires_auth` 决定是否显示口令页；登录后 `POST /api/v1/auth/password` 校验当前口令并写入哈希口令文件，成功后前端更新 `localStorage` 令牌。
- 预览任务提交（`POST /api/v1/jobs`，`dry_run=true`）。
- 预览结果分页读取、预览转执行（`POST /api/v1/jobs/{id}/execute`）。
- 失败域重跑、取消任务、失败清单 CSV、请求异常 CSV。
- 任务详情：结构化执行时间线 + 折叠的原始日志；`/api/v1/jobs/{id}/logs`
  同时返回 `events` 与 `logs`。
- 单条记录编辑（`PATCH /api/v1/records`）与新增（`POST /api/v1/records`）都在弹窗内直接写入，不经过预览任务。
- 网站拨测（`/probes`）：站点清单/添加/批量导入/来源与覆盖编辑/批量状态/移除、站点历史、轮次启动（`all`/`selected`/`hosts` + 单次出口）/轮询/取消/重试、轮次列表与持久化详情、设置与独立拨测代理（`/api/v1/site-probes/sites`、`/sites/bulk`、`/sites/bulk-status`、`/sites/bulk-delete`、`/sites/{id}`、`/sites/{id}/history`、`/runs`、`/runs/{id}`、`/runs/{id}/cancel`、`/runs/{id}/retry`、`/settings`、`/proxy`、`/proxy/test`、`/proxy/discover`）；活动轮次轮询失败时保留最后快照并提示，终态/中断轮次从持久化详情读取；保存与变更后失效相应查询缓存。
- 域名管理（`/zones`）：跨账号域名目录（`/api/v1/zones/directory`、`/api/v1/zones/directory/sync`、`/api/v1/zones/directory/sync/cancel`、`/api/v1/zones/directory.csv`、`/api/v1/zones/directory/export-offline.csv`、`/api/v1/zones/directory/export-offline-selected.csv`、`/api/v1/zones/directory/match`、`/api/v1/zones/directory/refresh-tasks` 及 `/{task_id}`、`/{task_id}/cancel`、`/{task_id}/retry`、`/api/v1/zones/directory/export-tasks` 及 `/{task_id}`、`/{task_id}/cancel`、`/{task_id}/retry`、`/{task_id}/download`），支持全部账号/当前账号范围、页内同步面板、账号列与本地分页、跨账号选择/复制 NS/详细导出 split button（在线/离线）/刷新所选/批量催激活/移除、按清单勾选与仅看已选；页头“跨账号查找”弹窗调用 `/api/v1/find/domains-preview` 与 `/api/v1/find/batch-scans`（及 `/{scan_id}`、`/{scan_id}/cancel`、`/{scan_id}/continue`），支持清单解析、按域名汇总、命中详情、取消、继续与刷新恢复；勾选域名后可在批量条“发送到拨测”打开弹窗并调用站点批量添加与轮次接口（加入清单 / 立即拨测 / 加入并拨测，带来源标签与单次出口）；账号级后台批量建 zone（`/api/v1/zones/batch-tasks`），只创建域名、不写 DNS 记录；弹窗可调并发、请求间隔与最大重试次数，执行中展示真实进度、限流退避、逐项状态与执行记录，支持取消、继续、重试失败项，结果包含 zone id、状态与 nameservers，可复制或导出 CSV；待激活域名可单条催激活，也可勾选后批量复制 NS、导出所选 CSV、刷新所选目录信息、批量催激活或移除所选域名（`POST /api/v1/zones/delete`，请求携带行内 `zone_id`，弹窗二次确认，最多 4 个并发、并发槽位与逐项状态展示，成功行淡出移除、失败可重试；跨账号时按目标账号路由并显示账号标签）。顶部“移除待迁移”并行扫描全部账号的 `moved` zone（最多 4 个账号并发），展示并发槽位、账号扫描明细与进度日志，按账号勾选确认后由后端任务复核删除（`/api/v1/zones/moved-removal-tasks`），支持取消、失败重试、刷新恢复与状态变化跳过。侧栏“域名”→“添加域名”直接打开同一建域弹窗，不需要先加载已有域名。
- 设置（`/settings`）：`GET/PUT /api/v1/settings/zone-directory` 读写域名目录自动拉取开关、间隔与同步速度；默认关闭、间隔默认 60 分钟（5–1440）、同步账号并发默认 8（1–20）、账号内请求间隔默认 0.5 秒（0.1–5），保存后同步更新设置与目录查询缓存，速度设置只影响之后新建的同步运行。
- 选中记录批量设置代理、按 ID 批量改内容、按 ID 批量删除
  （`POST /api/v1/records/bulk-update` / `bulk-delete`）。
- 记录 JSON 导出（`POST /api/v1/records/export`）与 zone CSV 导出。
- 高级页：provision 预览/执行、JSON 导入预检/写入、服务器导出任务与文件下载、
  白名单/重跑清单上传、任务历史与审计分页、运行参数（`/advanced` 默认进入配置向导，旧 `/advanced/find` 重定向 `/zones`）。
- 邮箱设置与转发：域名详情页右侧 `EmailRoutingDrawer` 与高级页 `EmailRoutingPanel` 共用 `EmailRoutingWorkspace`；账号级目标地址库（已验证默认优先、待验证折叠、添加与刷新、账号注册邮箱候选行）与域名级邮箱设置（启用/停用确认、子地址即时保存与失败回滚重试、状态/MX/所需记录）及转发设置（catch-all 启停/覆盖确认、按前缀 literal 转发规则创建/编辑/启停/删除、只读原因）双列分层，1024px 及以下堆叠。启用/停用失效记录查询；配置向导默认预选账号注册邮箱，未验证时阻断并可添加/刷新状态；记录级动作表单邮箱目标仍只从账号内已验证地址中选择。
- 出口代理：顶栏/侧栏打开设置，`GET/PUT /api/v1/proxy` 在当前进程保存 Cloudflare API 代理列表；总开关与单项开关分离，总开关关闭时只保存不启用。URL 脱敏回显，已有条目按 id 切换不会丢凭据，不落盘。拨测代理在“出口配置”页签通过 `/api/v1/site-probes/proxy` 独立维护并持久化到 SQLite，支持 `/api/v1/site-probes/proxy/test` 连通性测试与 `/api/v1/site-probes/proxy/discover` 本机代理只读发现（默认 `verify_connectivity=false` 按本机候选可用处理，`true` 时全部并发经 DoH 验证）。
- 白名单/重跑清单上传后附加到下一次任务，不写入账号配置。

## 限制与未覆盖

- 邮箱设置与转发的真实 Cloudflare 写入（添加目标地址、账号注册邮箱自动验证例外、邮箱验证、启用/停用路由、子地址、catch-all 与按前缀规则 CRUD）尚未在真实账号验收；当前通过后端契约/引擎测试、假 updater 与浏览器 `email` 路由拦截验收，首次真实使用需按 [USAGE.md](../USAGE.md) 走一遍。
- 运行参数只保存本机浏览器，不写回账号配置文件。
- 超过 500 条的 zone 仍走服务端分页；超大 zone 的上游分页/分段加载需要后端支持。
- 账号级批量建 zone 已通过后端契约测试与浏览器路由拦截验收（执行中、限流退避、取消继续、失败重试、刷新恢复与失效流程）；尚未在真实账号创建域名，首次使用请先用测试域名确认 nameservers 与注册商流程。
- 跨账号域名目录与同步已通过后端契约测试、假客户端与浏览器路由拦截验收（缓存行先展示、页眉状态行、重要提示铃铛默认收起与点外/Esc/Tab 焦点、待激活快捷筛选、空闲同步面板单行收起且不渲染明细、开启自动拉取后的 `stale_only` 自动同步、并发槽位与账号明细、部分失败重试只提交失败账号、取消与重新同步、同步终态自动收起、全部账号分页与跨页选择、复制 NS、离线导出全部/当前筛选/所选与缺失账号提示、在线详细导出任务进度/重试/下载/取消/刷新恢复/404、顶栏跨账号选择器、跨账号批量催激活与移除并发槽位/部分失败重试/`zone_id` 冲突提示、390 同步面板容器横滚与减少动效），不访问真实 Cloudflare；首次真实使用请监控账号同步与批量操作范围。
- 目录自动拉取设置与所选域名刷新已通过后端契约测试（`tests/test_zone_directory_refresh.py`）与浏览器路由拦截验收（设置工作台加载失败重试/默认关闭、严格手动说明仅在页眉重要提示浮层展示、分类树选中与计数/搜索匹配与无结果清除回焦/仅已修改筛选空态与清除/开关失败回滚与重试/失败项重试不覆盖另一项已保存值/数字校验与失焦回车即时保存/恢复默认/成功提示/离开重进无草稿且读取已保存值、390 分类选择器且无页面横滚或拉长、严格手动不自动同步与选择器空缓存提示、手动同步、刷新所选创建失败不弹窗、进度与并发槽位、逐项更新表格、部分失败保留旧行、重试失败项、取消保留已完成项、刷新恢复与 404 失效保留最后快照并清理标识、390 弹窗与表格容器内横滚与减少动效），不访问真实 Cloudflare。
- 跨账号待迁移域名移除已通过后端契约测试、假客户端与浏览器路由拦截验收（范围选择当前账号/全部账号、最多 4 个账号并行扫描与并发槽位、账号扫描明细表与待迁移数量、扫描/删除进度日志、扫描中实时发现表格与序号、紧凑预览表格与失败账号提示、账号快速勾选与更换范围、删除前跳过状态变化/不存在、部分失败重试、取消、刷新恢复与服务重启失效），不访问真实 Cloudflare；首次真实使用请先在测试账号确认 `moved` 状态与删除结果。
- 按清单移除域名已通过后端契约测试、假客户端与浏览器路由拦截验收（入口与范围选择、文件读取自动解析与无效行提示、有效/重复/无效预览、扫描并发槽位/账号匹配明细与实时匹配表、未匹配原因与失败账号、默认全选与按账号半选勾选、更换清单/范围取消等待确认任务、确认删除与部分失败重试、刷新恢复与 404 失效、390 弹窗容器内横滚且页面不横滚），不访问真实 Cloudflare；首次真实使用请先用测试账号与测试域名核对清单解析和删除范围。
- 网站拨测已通过后端契约/判定矩阵/调度/出口/轮次持久化与重试/启动恢复测试与 Playwright 路由拦截验收（`probe` 与 `link` 组）：`probe` 覆盖三页签、空态、单个添加与批量导入、站点详情覆盖与历史、出口配置按需发现/手动粘贴添加/脱敏/测试/校验/保存、设置弹窗与出口独立、正常轮次与单站覆盖/暂停站点手动拨测、取消与刷新恢复、拨测记录筛选/搜索/详情/导出全部与所选/重试（`probe_error`、取消、中断）、CSV 公式注入防护、删除站点保留快照、390/768/1024/1280/1440 无页面横滚与表格/卡片切换；`link` 覆盖域名管理页“发送到拨测”三种动作、预览、单次出口、来源标签与不建立持续同步；`responsive` 覆盖响应式与弹窗可访问性。不访问真实目标站点与真实 Cloudflare；真实外网拨测、目标 Linux 服务器上的 systemd 守护与上游 DoH 可用性需在部署环境明确授权后验证。
- 域名管理页跨域名记录级动作已通过后端契约/runner 测试与浏览器路由拦截验收（菜单常驻/上下文/键盘/回焦、三档作用域默认与禁用原因、跨账号同名域名精确 `(account, zone)` 载荷、预览锁定作用域与返回修改、提交执行 Toast/回焦/保留勾选、重新打开重置、范围附件展示/移除与载荷、390 菜单/弹窗/预览正文内滚），不向真实 Cloudflare 账号提交预览、执行或写入；首次真实使用请先在测试账号核对作用域与预览命中范围。

## 结构

- `src/main.tsx`：BrowserRouter 路径路由；引入样式入口。
- `src/App.tsx` + `src/app/`：应用壳与编排。`AppRoutes.tsx` 按路由懒加载 ZonesPage/ZoneDetailPage/SiteProbesPage/SettingsPage/Advanced，`/` 重定向 `/zones`，`/zones/:account/:zone` 渲染 `ZoneDetailPage`；`App.tsx` 管全局范围、任务抽屉开关与选中任务、任务查询/预览/执行并懒加载 `TaskDrawer`，详情页路由通过 `syncDetailScope` 同步顶栏范围，详情页内切换顶栏域名导航到新详情、切换账号返回 `/zones`；`AppOverlays.tsx` 挂载登录后弹窗与 toast；`useRecordPage.ts` 负责记录本地筛选/排序/分页与服务端分页合并；`preferences.ts` 管理主题与侧栏固定；`constants.ts` 保存默认筛选与错误文案映射。
- `src/types/`：`domain.ts` 为页面模型，`api.ts` 为后端接口形状，`index.ts` 统一导出。
- `src/api/client.ts`：请求、取消、超时、原始文本提交（`apiPostText`）、下载、带响应头下载与 `X-Auth-Token` 口令；`src/api/hooks/` 按领域组织：`meta`（meta/口令/代理）、`accounts`（账号/域名/催激活/单账号移除）、`settings`（域名目录自动拉取设置查询与保存）、`zoneDirectory`（目录查询、目录按清单匹配、同步快照轮询、同步/取消、目录 CSV 下载头解析与所选刷新任务查询/创建/取消/重试）、`zoneBatch`、`movedRemoval`、`listRemoval`（清单预览、任务创建/轮询/确认/取消/重试）、`siteProbes`（拨测站点/设置/轮次/代理/历史/重试与缓存失效）、`emailRouting`（目标地址/状态查询，添加/完成/停用/设置/catch-all/规则写入，启用与停用失效状态、地址及记录查询）、`records`、`jobs`、`find`（域名清单解析预览与批量查找任务查询/创建/取消/继续）、`admin`（历史/审计/上传/下载）与共享映射 `shared.ts`。
- `src/shared/`：动作 payload、运行参数、跨域名作用域默认/禁用/标签/精确目标构造（`zoneBulkTools.ts`）、批量建域与待迁移/按清单移除辅助（`movedRemoval.ts`、`listRemoval.ts`）、跨账号查找任务标识与命中行辅助（`findScan.ts`）、域名目录范围/时间/状态与选择键辅助（`zoneDirectory.ts`）、域名详情路由/元信息/列表视图类型与路径辅助（`zoneDetail.ts`）、按清单勾选限额与未命中原因文案（`zoneListMatch.ts`）、所选刷新任务标识辅助（`zoneRefresh.ts`）、网站拨测标签/摘要/时间辅助（`siteProbes.ts`）、三张主表条件字段配置与匹配辅助（`recordFilterSpec.ts`、`zoneFilterSpec.ts`、`siteProbeFilterSpec.ts`）、`useMediaQuery.ts` 媒体查询订阅、代理/域名/格式化工具与弹窗焦点 Hook。
- `src/styles/`：按区域组织 `base/shell/workspace/buttons/split-button/records/table-tools/table-sheets/table-filters/table-footer/inspector/email-routing/drawer/preview/tasks/dialogs-tables/find-details/advanced/toast/auth/responsive/zones/settings/site-probes/loading/zone-detail.css`，`index.css` 按顺序汇总。
- `src/components/AuthGate.tsx`、`PasswordDialog.tsx`：局域网口令页与登录后修改口令弹窗。
- `src/components/Sidebar.tsx`：全局导航（桌面默认展开 264，页脚按钮收起为 Rail 64；Rail 悬停/键盘进入临时展开，只覆盖不推挤主内容；折叠态点击导航保持到指针离开；高级工具按分区列出；“域名”二级菜单默认折叠；网站拨测主导航入口；系统分组“设置”入口；窄屏抽屉）。
- `src/pages/SettingsPage.tsx`：独立设置页（映射域名目录分类/自动同步分组的开关、间隔、同步账号并发与账号内请求间隔，即时保存/回滚重试/恢复默认、加载失败重试与搜索筛选描述模型）。
- `src/components/settings/SettingsPanel.tsx`、`SettingsNav.tsx`、`SettingRow.tsx`、`types.ts`：可复用设置工作台原语（搜索/筛选/分类树键盘导航/单节或扁平结果/空态/窄屏分类选择器、设置项行标题说明与已修改/恢复/状态槽位）。
- `src/components/ZoneRefreshDialog.tsx`：所选域名刷新进度弹窗（进度条、并发槽位、活动项、逐项紧凑表、执行记录、取消/重试/关闭限制、会话恢复与 404 失效）。
- `src/components/ResourceSwitcher.tsx`：顶栏账号与域名两个独立选择器（搜索、加载与重试、空态）；域名选择器支持“当前账号/全部账号”标签、账号标签、跨账号选择与简短同步状态，打开时才读取目录。
- `src/components/ZoneAccountScopePicker.tsx`：域名管理页账号范围自定义下拉（触发按钮显示当前范围与右对齐缓存计数、下拉选项账号名左对齐/计数右对齐、计数口径说明、勾选态、键盘导航与点外/Esc 关闭回焦）。
- `src/pages/ZoneDetailPage.tsx` + `src/components/zone-detail/`：域名管理下的二级详情页（面包屑、Zone 身份头部、记录表、路由范围同步、深链元信息补全、列表视图 state 恢复、动作面板/邮箱面板互斥与子模态）、`BulkMode.tsx`（复选框触发的快捷条）、`BulkToolsMenu.tsx`（详情页与域名管理页共用的常驻“批量工具”菜单，更新/清理分组、上下文/禁用/附件摘要、键盘与回焦）、`RecordActionDrawer.tsx`（页面内右侧动作面板，作用域选择、表单→真实预览→执行）、`EmailRoutingDrawer.tsx`（页面内右侧邮箱设置面板外壳与标题/关闭/滚动区，渲染共享邮箱工作区）、`BulkContentDialog.tsx` / `BulkDeleteDialog.tsx`（改选中内容与删除所选确认）。
- `src/components/ZoneBulkActionDialog.tsx`：域名管理页跨域名记录动作弹窗（三档作用域与禁用原因、已选摘要与范围附件、账号/域名上下文预览、预览/执行、焦点恢复与提交忙态）。
- `src/components/TaskDrawer.tsx`：全局任务与日志右侧抽屉（400px、宽屏推开主内容、`≤1180px` 覆盖与遮罩、焦点陷阱、任务列表/详情/时间线/日志）。
- `src/components/RecordsTable.tsx`、`RecordDialogs.tsx`：按总量分档的记录表、两态排序与工具栏重置、可调列宽、显示选项、表头列序拖动、1023px 以下记录卡片、单条编辑与新增弹窗；支持 `bulkSlot`、`locked`、`footerSticky`、`elevatedPopovers` 扩展（详情页使用 `bulkSlot`、`locked`、`footerSticky={false}`）。
- `src/components/table/`：主数据表共享原语（`DataTableHead`、`ResizableColgroup`/填充列、`ColumnResizer`、`useColumnWidthPreview`、`useColumnOrderDrag`、`table-geometry`、`useTablePreferences`、`AnchoredPopover`/`useAnchoredPopover`、`DisplayPanel`、`TableDisplayControl`、`TableFooter`、`TablePagination`/`pagination`、`useStickyFooterHeight`、`FilterConditionsPanel`、`FilterConditionChips`、`FilterConditionsTrigger`、`useFilterConditions`、`filter-condition-model`/`filter-conditions`，以及视图/密度/工具栏原语 `view-mode`、`useViewMode`、`ViewModeToggle`、`card-display-mode`、`useCardDisplayMode`、`CardDisplayModeToggle`、`CardListOptions`、`toolbar-tier`、`useToolbarTier`、`toolbar-overflow`、`BottomSheetDialog`、`ToolbarMoreSheet`/`ToolbarInlineAction`、`SideSummaryDrawer`），统一表头/列宽/列序/显示列偏好、吸底分页表尾、条件筛选与拖动 DOM 预览、旧平铺列宽迁移、卡片视图/单行工具栏/摘要抽屉原语；规范见 [TABLE_DESIGN.md](../TABLE_DESIGN.md)。
- `src/components/inspector/`：动作与任务面板共享件。`ActionForm` 参数表单与校验、`PreviewPanel` 真实 Diff 预览与执行、`TaskPanel` 任务列表/详情/时间线/导出、`Field` 与 `actionConfig` 共享定义（已移除 `Inspector.tsx`、`OperationsDrawer.tsx`、`ActionPicker` 与旧 `types`）。
- `src/components/ProxySettingsDialog.tsx`：出口代理设置弹窗（代理列表、总开关、单项开关、脱敏状态与未保存修改提示）。
- `src/components/ZoneDirectorySyncPanel.tsx`：页内域名目录同步面板（空闲/完成默认单行收起，展开后显示摘要、真实计数进度条、并发槽位、账号同步明细紧凑表、自动跟随日志；取消/重试/同步与详情切换）。
- `src/components/ZoneNoticesBell.tsx`：域名管理页眉的页面级“重要提示”铃铛与锚定浮层（手动/自动拉取说明、同步失败/取消、未同步/待更新账号、待激活/待迁移快捷筛选、设置入口与焦点管理）。
- `src/components/SiteProbeDialogs.tsx`、`AddToProbesDialog.tsx`：网站拨测添加/批量导入、拨测设置（仅定时/探测方式/DoH）与移除确认弹窗，以及域名管理页“发送到网站拨测”弹窗（加入清单 / 立即拨测 / 加入并拨测、预览、单次出口、来源标签与结果入口）。
- `src/components/site-probes/`：拨测工作区子组件——`SiteProbeSiteDetailDialog`（站点详情、阶段明细、最近历史与单站覆盖）、`SiteProbeRunsPanel`（拨测记录列表、筛选/搜索/分页与行操作）、`SiteProbeRunDetailDialog`（轮次元信息、逐项紧凑表格、筛选/导出与重试）、`SiteProbeEgressPanel`（默认出口与独立拨测代理维护、发现/测试/校验/保存）。
- `src/pages/SiteProbesPage.tsx`：网站拨测三页签工作区（站点清单摘要/筛选/排序/列宽/显示选项/表格卡片切换/分页/批量条/CSV 导出、运行进度与取消/重试/查看记录、刷新恢复、站点详情/轮次详情/添加/设置/移除弹窗接线）。
- `src/components/RemoveZonesDialog.tsx`、`MovedRemovalDialog.tsx`、`ListRemovalDialog.tsx`、`ZoneRemovalShared.tsx`：单账号/跨账号移除所选域名弹窗（冻结账号、域名、状态与 `zone_id`，按目标账号路由并发队列与失败重试）、跨账号待迁移域名移除弹窗（范围选择、并行扫描槽位、账号扫描明细、实时发现与进度日志、按账号勾选、删除进度、取消/重试与刷新恢复）、按清单移除域名弹窗（范围选择、清单输入与解析预览、扫描匹配、未匹配明细、勾选确认、删除与失败重试）及两者共用的进度日志、账号明细表、紧凑条目表与事件渲染。
- `src/components/AddZonesDialog.tsx` + `src/components/add-zones/`：批量建 zone 弹窗。`ComposeForm` 填写表单与参数档位、`TaskFooter` 执行/结果操作、`ResumeSection` 会话恢复加载、`helpers.ts` 域名解析/参数档位/导出命名辅助。
- `src/components/ZoneBatchTaskView.tsx`：批量建域执行/结果面板（进度、计数、参数条、正在处理与限流退避、执行记录、需关注筛选、逐项明细表与滚动提示）。
- `src/components/EmailRoutingPanel.tsx` + `src/components/email-routing/`：邮箱转发与域名邮箱设置共享组件。`EmailRoutingWorkspace` 统一账号/域名选择、查询、默认目标与显式确保账号注册邮箱流程，供高级页面板与详情页抽屉复用；`AccountTargetsSection` 账号级目标邮箱列表/添加/刷新与账号邮箱候选行、`AddressRow` 目标地址行、`AddAddressForm` 添加表单、`DomainSettingsSection` 域名状态/启用/停用确认/子地址开关与失败回滚重试、`CatchAllSection` catch-all 启停与覆盖确认、`RulesSection` 按前缀规则列表/内联表单/只读原因/删除确认与启停、`ConfirmBox` 启用覆盖确认、`AdvancedDetails` 高级详情、`types.ts` 查询/目标类型、`helpers.ts` 邮箱比较与错误文案。
- `src/components/FindDialog.tsx`、`FindResultTables.tsx`、`EmailRoutingNotes.tsx`：域名管理页跨账号批量查找弹窗、按域名汇总/命中明细表与邮箱转发注意事项（命中导航到 `ZoneDetailPage`，无独立只读详情组件）。
- `src/components/ZoneListMatchDialog.tsx`、`src/shared/zoneListMatch.ts`：域名管理页按清单勾选弹窗、匹配结果/未命中原因展示与清单限额/原因文案。
- `src/pages/ZonesPage.tsx`：跨账号域名管理页（全部账号/当前账号范围、页眉状态行与页面级重要提示铃铛、页内同步面板、账号列与本地分页、列宽/列序/显示选项与偏好持久化、表头排序与“更多操作”弹窗重置、搜索筛选（窄屏底部搜索弹窗）、当前账号与目录两套会话选择恢复、列表视图写入 history state 并在返回时恢复、表格/卡片视图与简洁/详细卡片切换、单行自适应工具栏与“更多操作”弹窗（按清单勾选/仅看已选/状态/排序/卡片显示/视图切换/选择本页）、行/卡片/简洁卡片展开共用摘要抽屉（含只读邮箱转发与 DNS 摘要分区）与详情/邮箱/复制 NS/复制 Zone ID/催激活动作、行“详情”链接与行“邮箱”链接（自动展开详情邮箱面板）导航到 `ZoneDetailPage`、单条与批量催激活、页头跨账号查找弹窗、页头常驻“批量工具”菜单与跨域名动作弹窗及回焦/附件接线、多选复制 NS/导出所选 split button（在线详细导出/离线导出）/发送到拨测/移除域名、成功行淡出、页头导出 split button（在线导出全部/离线导出全部/当前筛选）、导出弹窗与批量建域入口）。
- `src/pages/Advanced.tsx` + `src/pages/advanced/`：高级页路由壳与各分区面板（`ProvisionPanel`、`TransferPanel`、`AttachmentPanel`、`HistoryPanel`、`RuntimePanel`、`helpers.ts`、`types.ts`）。
- `src/shared/zoneBatch.ts`、`actions.ts`、`runtime.ts`、`advancedSections.ts`：批量建域辅助、动作 payload（含跨域名 `zone_targets` 构造）、本机运行参数与高级工具分区定义。

## 验收

以下命令在仓库根目录执行：

```bash
npm --prefix webui/frontend run build
uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py
uv run --locked python -X utf8 -m unittest tests.test_webui_email_routing tests.test_webui_api_paths tests.test_zones_api tests.test_zone_directory tests.test_zone_directory_refresh tests.test_zone_directory_match tests.test_zone_batch_tasks tests.test_zone_list_removal_tasks tests.test_site_probes
```

浏览器验收启动新的 FastAPI 进程托管真实 `dist`，但用 Playwright 拦截 `/api/v1` 返回固定 JSON；
它验证界面状态与交互，不验证运行中的后端是否存在这些路由，也不访问 Cloudflare。
`test_webui_api_paths.py` 比对前端源码里的 `/api/v1` 路径与后端 OpenAPI 路由表；
`serve-webui.ps1 -Status` 会提示后端进程早于代码更新的情况。
浏览器验收默认采集截图并保留临时目录；快速回归可加 `--no-shots` 跳过截图，`--timing` 输出逐分段耗时，`--cleanup-shots` 在成功后清理截图目录（失败时保留）；默认输出总耗时与最慢 5 段。多 suite 默认按 suite 多进程并行（`--jobs N`，0=自动按 CPU 上限 4，`--jobs 1` 回退串行），每个 worker 使用独立服务、浏览器与夹具；`verify.ps1` 默认传 `--no-shots`，需要截图时加 `-Shots`。所有 `/api/v1` 请求由路由拦截返回固定 JSON，不访问真实 Cloudflare 账号或外网。

用例按业务域分层，可用 `--only core,export` 只跑本次改动触达的组，`--smoke` 跑约 3 秒的核心冒烟：`smoke`、`core`（详情页/记录/批量/查找/域名表）、`email`（邮箱设置与转发：行入口/详情右侧面板/互斥与回焦/启停与子地址回滚/catch-all/规则 CRUD 与只读/账号邮箱确保与阻断/高级页与配置向导/响应式主题）、`removal`（按清单与待迁移移除）、`responsive`（响应式/390/大列表）、`directory`（加载态/查找详情/跨账号目录/按清单勾选/跨域名批量工具）、`zones`（域名管理卡片视图、单行自适应工具栏与摘要抽屉）、`settings`、`export`、`probe`、`link`、`auth`；默认不加 `--only` 运行除 `smoke` 外的全部组。改共享布局、路由、契约或测试基础设施时再跑 `all`。

`browser_accept.py` 只负责参数、服务与浏览器生命周期；固定样本与 API 路由夹具在 `browser_accept_lib/fixtures_data.py`、`fixtures.py`，共享页面辅助在 `page_helpers.py`，按业务域拆分的用例在 `browser_accept_lib/suites/<组>.py`。新增或调整场景优先修改对应组模块，共享状态改动通过夹具上下文传递。

覆盖记录分页、默认不选账号与不读取域名、顶栏账号/域名选择器分离、按需加载、空态入口、加载态（域名选择器与管理页骨架、刷新保留当前数据、批量建域执行中面板/取消继续/失败重试/会话恢复/过期提示、设代理/预览执行忙态）、访问口令页与错误口令、登录后修改口令（错误当前口令、两次输入不一致、成功后新令牌、旧口令 401、刷新免输、390 入口）、侧栏域名二级菜单默认折叠、资源切换、侧栏默认展开/页脚收起/Rail 悬停与键盘临时展开/Esc/快捷键、
新增与编辑弹窗焦点、域名详情页（`/` 重定向 `/zones` 与侧栏无 DNS 记录入口、行“详情”/跨账号查找命中/高级页“打开域名详情”统一入口与顶栏范围同步、路由 `/zones/t1/example.com`、面包屑与返回恢复列表搜索、直接深链补全元信息与顶栏切换域名导航、初始焦点标题、记录表分页/显示选项与条件筛选分层气泡及 Esc、单条新增/编辑/删除、快捷设为已代理显式 `ttl: 1` 与仅 TXT 禁用/混合跳过、复选框批量模式只保留快捷条、批量工具常驻菜单与键盘操作、未勾选仅当前域名全部作用域、已选作用域默认与 `record_ids` 载荷、切换当前域名全部不携带 `record_ids`、预览中作用域禁用、更新内容/设置代理与 TTL/删除通配符/删除指定 IP 校验、预览返回保留草稿、关闭保留已选、重新打开重置草稿与默认作用域、Esc 关闭动作面板并回焦“批量工具”触发按钮、执行成功关闭面板清空已选并 Toast 至刷新按钮、范围附件在动作面板展示与移除、动作面板推挤与移动端覆盖、全局任务抽屉与详情页共存/打开任务抽屉收起动作面板/任务详情/日志/重跑取消下载、跨账号查找命中导航到详情与终态清理标识）、侧栏高级工具分区与历史/上传（默认配置向导）、旧 `/advanced/find` 重定向域名管理页、
域名管理页跨账号查找弹窗（清单解析/预览/无效行、批量扫描进度与并发槽位、按域名汇总、命中明细、关闭查找打开统一域名详情、继续查询剩余、取消与进行中禁止关闭、会话恢复、404 失效与离线提示、390 弹窗与容器横滚）、
按清单勾选（更多操作弹窗入口、设置说明与初始焦点、空清单提示与文件导入/文件名、清理开关与单账号/关闭清理请求载荷、匹配失败保留输入、结果统计/未同步账号/无效行/四类未命中原因/命中明细、先清空与追加预计数、应用后清空筛选并进入仅看已选、退出仅看已选保留选择、手动搜索清空选择并退出、返回修改保留设置、无命中禁用确认、390 弹窗底栏与无页面横滚）、
域名管理页跨域名批量工具（常驻菜单与上下文提示、三档作用域默认、禁用原因与载荷、当前账号全部域名预览锁定与返回修改、全部账号所有域名默认与仅可用、已选域名跨账号同名按 `(account, zone)` 精确提交、预览打开聚焦返回与返回表单恢复焦点、执行成功 Toast 与回焦触发按钮并保留勾选、重新打开重置作用域、范围附件展示/移除与载荷、390 菜单/弹窗/预览正文内滚与回焦）、
邮箱转发目标验证与完成 catch-all（账号级/域名级双列在 1024/768/390 下堆叠、Provision 与动作表单只选已验证目标）、邮箱设置与转发（域名管理行“邮箱”跳详情自动展开与列表筛选恢复、详情动作栏“邮箱设置”与记录动作/任务抽屉互斥及 Esc/遮罩/关闭回焦、推挤/覆盖/占满与窄屏焦点循环、启用与停用确认/失败保留与记录刷新、子地址失败回滚重试、catch-all 停用保留动作/覆盖确认、规则创建/重复拒绝/编辑/启停/删除/只读原因、账号注册邮箱默认候选/加载不自动创建/显式写入自动验证后继续/待验证阻断且不改 catch-all 或规则、高级页复用与注意事项同步、配置向导默认预选与添加/刷新阻断、深色与减少动效、零 pageerror）、域名管理批量建 zone（默认参数、结果与 NS、执行中真实进度/限流退避事件与当前项、需关注筛选、取消与继续、失败结果与重试、390 弹窗与表格容器横滚、刷新恢复与 404 失效重填）、跨账号域名目录（缓存行先展示、开启自动拉取后的 stale_only 自动同步、并发槽位与账号明细表、部分失败重试只提交失败账号、取消与重新同步、同步终态自动收起详情、全部账号分页与跨页选择、复制 NS、导出全部/所选 CSV 与缺失账号提示、顶栏“当前账号/全部账号”选择器与跨账号切换、跨账号批量催激活与移除并发槽位/部分失败重试/`zone_id` 冲突提示、390 同步面板容器横滚与减少动效）、目录设置与所选刷新（VS Code 式设置工作台加载失败重试/默认关闭/分类树选中与计数/搜索与无结果清除回焦/仅已修改筛选空态与清除/开关失败回滚与重试/失败项重试不覆盖另一项已保存值/数字校验与即时保存/恢复默认/离开重进无草稿/390 分类选择器且无页面横滚或拉长、严格手动不自动同步与选择器空缓存提示、手动同步、刷新所选创建失败/进度槽位/逐项更新/部分失败重试/取消/刷新恢复/404 失效/390 容器横滚与减少动效）、域名列表表格协议与批量操作（表头两态排序/更多弹窗重置排序/状态升序、列宽键盘调整与 Esc 取消/拖动 DOM 预览不写存储与松手提交/刷新持久化与旧平铺列宽迁移、`cf-zones-cols`、勾选列粘左与操作列粘右、默认与最小列宽下表头文字与把手不重叠/单元格控件不越界、显示选项三页签隐藏与恢复列/列顺序上移下移与播报/恢复默认范围/关闭回焦/点外不抢焦点、表头整格拖动列顺序且不触发排序、偏好持久化、40px 表头/500 字重/44px 行高/10px 把手热区/2×20px 短分隔线量测、半选状态、批量催激活成功与失败汇总、复制 NS 剪贴板内容、导出所选 CSV 文件名与内容、筛选清空选择、刷新后重新选账号恢复勾选并裁剪失效项、移除域名弹窗二次确认/最多并发数说明/多域名（21 个）确认列表滚动可见不塌陷/并发 2 路请求同时挂起与并发槽位和进行中计数/不显示百分比数值/一项完成后槽位与计数更新/部分失败结果与重试失败项/完成态进度条/成功行淡出移除/390 弹窗与 390 多域名弹窗无横滚、390 卡片勾选/更多弹窗排序与批量条无横滚）、域名管理卡片视图/单行自适应工具栏/摘要抽屉（无显式偏好按 ≤800/800+ 断点默认、显式视图与卡片密度跨断点/刷新持久化、单挂载与状态保持、卡片简洁遵循列显隐/详细固定顺序忽略列显隐且无展开、宽屏多列/≤800 单列、工具栏 320/390/801/800/1024/1280/1440/1594 单行无溢出与三档内联/更多互斥、≤800 搜索弹窗实时过滤与 Enter/完成/Esc/遮罩关闭回焦及激活态、状态分区清选择/回第 1 页、计数摘要、宽屏摘要抽屉非模态有适度阴影与聚焦层次无遮罩无让位不抢焦点/点击外部关闭且不抢实际点击目标焦点/点击内部不误关/点击他行切换不重挂载/行与卡片点击守卫/文本选区不触发/Esc 与关闭回焦当前触发元素/复制 NS/复制 Zone ID/催激活与详情路由状态恢复/快照字段展示/只读邮箱与 DNS 摘要字段及前 3 条预览/只读请求校验/DNS 摘要失败错误态与重试恢复、390 模态底部弹窗 `:modal`/焦点圈定/正文滚动/关闭与遮罩回焦/展开按钮回焦、宽窄切换保持摘要、显式窄屏表格容器内横滚、深色与减少动效），1280/1440/1024/768/390 无页面横滚与显示选项气泡不越出视口、390 侧栏与抽屉、零 pageerror。

## 邮箱设置与转发限制

- 域名邮箱设置支持启用/停用与子地址 `support_subaddress` 开关；转发设置支持 catch-all 与按前缀 literal `to` + `forward` 命名规则（创建/编辑/启停/删除）。Drop/Worker 动作规则、非 literal 匹配规则与 Wrangler 管理规则只读展示并给出原因，需到 Cloudflare 控制台维护。
- 目标邮箱验证由 Cloudflare 发送邮件或按账号注册邮箱规则标记，最终以 API 返回的 `verified` 为准；页面加载不自动创建目标，仅在显式写入动作中确认为账号注册邮箱且未在目标列表时先添加并回读，仍待验证则停止且不修改 DNS/MX/路由/规则；未验证时不会启用路由或在 Provision 提交。
- 验证邮件重发、目标地址删除、验证状态修改、DNS 记录解锁/重锁与 Email Sending/子域名接入不在 WebUI 范围，仍在 Cloudflare 控制台 `Email Service > Email Routing > Destination Addresses` 等页面操作。
- 停用 Email Routing 会二次确认并停止收信、移除 Cloudflare 管理的 MX/SPF/DKIM 路由 DNS 记录；失败保留启用状态；catch-all 停用保留原动作且不删除规则。
- API Token 需要 Email Routing Addresses / Rules / Settings 权限；权限不足时接口返回 403。
- 域名必须使用 Cloudflare DNS 且已激活；已有其他 MX 时先确认是否保留原邮箱，避免启用后中断收信。
