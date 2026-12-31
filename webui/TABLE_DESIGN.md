## 页内数据表表头与交互规范

本文定义项目页内数据表的档位选择、共享原语、表头、列宽、列顺序、显示列、排序与验收标准，覆盖 DNS 记录、域名管理、网站拨测站点清单三张主数据表，以及拨测记录、历史分析、轮次详情、出口配置等页内列表与弹窗紧凑表格；接口字段以 [API_CONTRACT.md](API_CONTRACT.md) 为正本。

视觉与交互基线参考 `admin-console-design` 的表格工作台基线与 `domain-dashboard` 的前端表格设计规范，共享原语位于 [webui/frontend/src/components/table/](frontend/src/components/table/)。

**基础配置口径**：表头排序、表头字段分隔线与可拖动列宽属于所有带表头数据表的基础配置，不是查找表或工作台表专属。基础/紧凑表与表格式列表同样默认复用共享表头、排序与列宽原语；按列语义配置可排序列，无排序语义的列保持普通表头，不渲染假排序按钮。

只有固定只读摘要、以固定流程顺序展示且不可重排的只读过程表（如 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 定义的进度类表）等确实不需要时，才在设计说明/盘点清单中写明理由后关闭；关闭列宽时不留拖动提示，关闭排序时不留假排序图标。服务端分页表的排序必须作用于全量结果并回第 1 页，不只排当前页。

### 页内数据表盘点与档位接入清单

新增或改版任何页内数据表（包括记录列表、历史分析表、详情逐项表与弹窗紧凑表）前，必须先在本清单登记档位、参照实现、复用原语、启用能力与显式差异；未登记不得直接写表格结构或私有样式。档位与能力分层沿用 `admin-console-design` 的 `table-baseline.md`/`table-capability-layers.md`，弹窗与任务进度内的紧凑表格协议仍按 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 执行。

| 页内表 | 档位 | 参照实现与共享原语 | 启用能力 | 未启用与差异 | 状态 |
| --- | --- | --- | --- | --- | --- |
| DNS 记录 / 域名管理 / 网站拨测站点清单（三张主数据表） | 按页面任务组合工作台/操作/查找能力 | `RecordsTable`、`ZonesPage`、`SiteProbesPage`；`DataTableHead`、`ResizableColgroup`+填充列、`TableDisplayControl`、`useTablePreferences`、`FilterConditions*`/`ActiveFilterBar`、`TableFooter` 等 | 排序、列宽/列序/显示选项、条件筛选与回显、选择/批量或卡片切换（按各表要求） | 见下文各表条款 | 已实现并验收 |
| 拨测记录表（`SiteProbeRunsPanel`，`/probes?tab=runs`） | 查找表 + 行操作列 | 参照 `ZonesPage`/`SiteProbesPage` 主表接线；共享 `records-table` 原生表、`DataTableHead`（含列 `align` 数值右对齐）、`ResizableColgroup`+填充列+196px 粘性操作列、`useTablePreferences`（`cf-site-probe-runs-cols`）、`TableDisplayControl`/`useColumnAutoFit`/`useColumnWidthPreview`/`useColumnOrderDrag`、`FilterConditionsTrigger/Panel`（唯一 `status` 条件）、`FilterConditionChips`、`ActiveFilterBar`、`ReasonTooltipButton`、`TableFooter`/`TablePagination`、结构化加载骨架 | 全部 21 个数据列表头排序（经 `GET /runs` 白名单 `sort`/`order`，含开始/结束时间、触发、重试来源、状态、范围、目标数、六项结论计数、出口、出口覆盖、探测方式、判定标准、并发、DoH、耗时、可重试）、列宽拖动与键盘恢复/双击/最适合、列序拖动、显示列/列顺序/列宽三页签持久化、搜索与状态条件筛选回显/清除、筛选前总数、详情/重试行操作与粘性操作列、空/加载/错态 | 不启用批量勾选/批量导出、表格卡片视图、卡片显示密度、Excel 列头值筛与双入口筛选；单字段拆列但保留全部原字段，列较宽时仅表内横滚 | 已实现（规格 [site-probe-runs-table.md](specs/site-probe-runs-table.md)），后续按本清单复核其余拨测子表 |
| 拨测轮次详情逐项表（`SiteProbeRunDetailDialog`） | 弹窗基础表（关闭操作列） | 参照 `SiteProbeRunsPanel` 与主表共享原语；`records-table` 原生表、`DataTableHead`（`showActionColumn=false`，保留填充列）、`ResizableColgroup` + 44px 选择列 + 填充列、`useTablePreferences`（`cf-site-probe-run-items-cols`，仅列宽）、`useColumnWidthPreview`/`useColumnAutoFit`、`ColumnResizer`、`FillerBodyCell`、`SiteProbeStatusBadge` | 序号/站点/状态/结论与原因/耗时/生效出口·方式·判定标准 6 个数据列全部本地两态排序与显式“重置排序”（默认序号升序，序号保持运行项原始下标，供导出 `position` 对照）、列宽拖动/键盘/双击自适应/Enter 恢复与持久化、勾选导出、类型筛选与搜索、连续序号/吸顶表头/容器限高滚动 | 不启用显示选项（列显隐/列序/列宽三页签）、列序拖动、卡片视图、分页表尾与粘性操作列；不访问后端排序；无行操作列；原因检查时间并入 `title`，不保留 9px 双行小字 | 已实现并验收（规格 [site-probe-run-detail-table.md](specs/site-probe-run-detail-table.md)） |
| 拨测历史分析三表（`SiteProbeAnalyticsPanel` 的数据表/轮次列表/站点明细） | 待评估（紧凑表或查找表） | 当前仍为手写 `<thead>` + `records-table` + 页面私有列宽；后续参照拨测记录表试点与新共享原语迁移 | 现有导出/筛选/分页 | **未按清单接入共享表头/基础表头排序与基础列宽、列偏好或紧凑协议**；登记为后续阶段，启动条件：拨测记录表试点验收通过且共享层无回退 | 后续项（不随本次一并改写） |
| 出口配置代理表（`ProxyTable`，弹窗与出口页签共用） | 弹窗/页内紧凑表 | `components/ProxyTable.tsx`、`shared/useProxyTable.ts`；`zone-result-table` 协议 | 选择/半选、批量测试/启停/删除、逐条检查、加载动画与迟到结果丢弃 | **待复核**：不提供显示选项/列宽拖动/列序拖动，但当前未按基础配置口径接入共享排序表头，也未记录关闭表头排序的理由；其余规范见 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md) 与 [API_CONTRACT.md](API_CONTRACT.md) | 已实现；按新基础配置口径待复核（本轮不改写） |

### 视觉几何

- 表卡保持现有面板边框与表面；表格使用原生 `<table>`、`table-layout: fixed` 与独立的 `<colgroup>`。
- 表头高 `40px`，`14px/500` 字重，正文色，不使用小号大写灰字；表体行高 `44px`，正文 `14px`，单元格左右内边距 `12px`，底边 `1px` 发丝线，表体不画竖向网格线。
- 表头文案通过 `.th-label` 单行省略并保留完整 `title`；表头右侧保留 `16px` 内边距，使文案、排序图标与列宽把手互不重叠。
- 表头工具栏保持单行齐平：搜索框不另起可见字段标签行，使用 `sr-only` label、`aria-label` 与 placeholder 承担名称；同一行控件同高（项目控制档 `32px`）、同字号（`12px`，不小于 `12px`）并垂直居中，不把按钮、开关或计数压成 `11px` 小字。结果总数与筛选计数只在 `ActiveFilterBar` 与表尾 `TableFooter` 呈现，工具栏不重复显示 `显示 x/y`、`共 N 条` 或“读取中…”小字（无分页的紧凑表可保留一处同字号结果数）。
- 数据列默认单行主值；长域名、Zone ID、URL、中文说明与徽标在内容盒内省略或换行，完整值经 `title`、展开或详情取得。
- 选择列固定 `44px` 并粘左；操作列粘右，两列背景不透明并跟随 hover 与选中态；数据列与操作列之间保留无宽度填充列吸收容器剩余宽度。
- 操作列宽度：DNS 记录 `144px`、拨测记录 `196px` 仍保留带文字的行操作；域名管理与网站拨测站点清单均收窄为 `76px` 的单 `⋯` 图标操作列（`32px` 按钮），行快捷操作气泡、卡片入口与右键上下文菜单见后文对应章节；其余表后续如收敛为图标操作，再同步调整列宽与布局验收。
- DNS 记录表在 `1023px` 及以下切卡片视图。网站拨测站点清单与域名管理列表均采用断点默认 + 手动持久化：未保存显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格，手动切换分别写入 `cf-site-probes-view-mode` / `cf-zones-view-mode` 并跨断点保持；卡片视图同步应用显示列偏好且只挂载一种视图 DOM，卡片密度分别保存于 `cf-site-probes-card-display-mode` / `cf-zones-card-display-mode`。表格视图只在自身 `.table-wrap` / `.zones-table-wrap` 内滚动，页面不横向溢出。

### 表头与交互能力

| 能力 | 交互与边界 | 持久化与无障碍 |
| --- | --- | --- |
| 排序 | 所有带表头数据表的基础配置：可排序列经共享表头原语渲染 `.th-sort` 并标 `aria-sort`，无排序语义列保持普通表头、不渲染假排序按钮；两态切换（新列升序，同列升序/降序切换）并提供显式重置入口；DNS 记录表/拨测记录表用工具栏“重置排序”或窄屏排序下拉；网站拨测站点表在“更多操作”提供表格排序下拉与激活时的“重置排序”，卡片视图在“更多操作”的“排序”分区选择；域名管理列表的表格视图在“更多操作”弹窗提供“重置排序”，卡片视图在“更多操作”弹窗“排序”分区选择升序/降序/默认顺序；关闭排序的表必须在盘点清单写明固定只读摘要/固定顺序过程表理由 | `aria-sort` 标在 `th`；按钮可访问名称为列名；排序状态不写入偏好存储；服务端分页表排序请求携带白名单 `sort`/`order`、回第 1 页且不排当前页冒充全量；重置排序恢复默认并回第 1 页 |
| 列宽调整 | 拖动通过 `onPreview` 直接改写 `<col>` 宽度与表格 `min-width` 即时预览，不触发整表重渲染或逐帧写入存储；松手才提交到偏好状态与存储；只修改目标列；每个可调列右缘为 `10px` 热区与常驻 `2×20px` 短分隔线，最后数据列常驻时隐藏短分隔线；触屏粗指针下热区扩到 `16px`；键盘 `←/→` 每次 `8px`、`Shift` 每次 `32px`、`Home/End` 到最小/最大、`Enter` 恢复默认、`Esc` 取消拖动；双击分隔线按表头和当前页已渲染行内容自适应为最适合列宽并夹取到列 `min/max`，保持焦点且不触发排序或列序拖动；指针取消、丢失捕获、窗口失焦或页面隐藏恢复起始宽度 | 按列 `key` 保存到 localStorage；最小值由 `headerSafeMinWidth` 保证表头文案、排序图标与把手安全区；把手 `role="separator"` 并提供 `aria-valuemin/max/now` |
| 列顺序拖动 | 在数据列表头空白区域按下并横向移动 `≥5px` 进入拖动；排序按钮、列宽把手、表单控件与链接不参与拖动；拖动结束抑制一次误触 click；`Esc`、失焦或指针取消不提交；靠近滚动容器边缘自动横滚；触屏不启用表头拖动 | 更新 `columnOrder` 且不改变列宽；调整完成后 `aria-live` 播报移动结果；显示选项的列顺序页签提供上移/下移等价入口 |
| 显示选项 | 工具栏“显示选项”按钮打开锚定气泡 `DisplayPanel`，按“显示列 / 列顺序 / 列宽”三页签组织；默认“显示列”；固定列只读，可选列复选框即时生效；隐藏列保留在顺序列表并标注“（隐藏）”；操作说明默认收起，点击标题右侧信息图标展开/收起，随当前页签显示对应说明；列宽页签列出各列当前宽度与允许范围，并提供每列“最适合”与顶部“全部自适应”：按表头和当前页已渲染数据行的自然宽度取最大值、向上取整并夹取到列 `min/max` 后即时保存；隐藏列标注“（隐藏）”且该列“最适合”禁用，顶部“全部自适应”只处理当前可见列并保留隐藏列原宽度；卡片视图与加载中所有自适应入口禁用并在面板内显示可见原因（当前为卡片视图，切换到表格视图后可用 / 正在读取，加载完成后可用），禁用态不测量不改宽；自适应结果更新面板宽度值、表格列宽与 `aria-live` 播报；底栏左侧为当前页签恢复按钮（显示列页签为“恢复默认显示列”），右侧“恢复全部默认”（全默认时禁用）与“完成”（主按钮），按钮均带图标 | 锚定触发按钮 `aria-haspopup="dialog"` 与 `aria-expanded`；操作说明按钮 `aria-expanded`/`aria-controls`；面板 `role="dialog"`，渲染到 `body` 以避免表卡裁切；点外/Esc/完成/再次点击触发按钮关闭；Esc 与完成回焦触发按钮，点外关闭不抢焦点；页签支持方向键、`Home/End` 与 roving tabindex |
| 列显隐 | 隐藏列从桌面表头、表体与卡片视图同步移除，可随时恢复（域名与网站拨测卡片详细模式固定展示全部业务字段并忽略列显隐与列顺序，摘要抽屉按当前可见列顺序展示并省略隐藏列）；固定列（`required`）不可隐藏；全部账号范围与当前账号范围分别保存偏好 | `columns` 记录按可选列 key 布尔值保存 |
| 吸顶表头与粘性列 | 表头在 `.table-wrap` 内 `position: sticky; top: 0`；宽度或横向滚动变化后仍保持表头与表体列对齐 | 粘性选择列与操作列背景不透明，hover/选中/表头状态均有对应背景 |
| 分页底栏与吸底 | 三张主表共用 `TableFooter` + `TablePagination`：范围统计、每页条数（`50/100/200`）、页码按钮（首末页常驻、中间省略号）、上一页/下一页与跳页表单同栏；表卡 `.records-panel`/`.zones-panel` 使用 `overflow: clip`，页面级表尾在卡片进入可吸底区域后追加 `table-footer-sticky` 并 `position: sticky; bottom: 0`，卡片整块在视口下方时保持流内；`ZonesPage`/`SiteProbesPage` 写入 `--sticky-footer-height` 使批量条停靠在表尾上方；`SiteProbesPage` 仅在表格视图启用表尾吸底，卡片视图表尾保持流内且不遮挡最后一张卡片。`ZoneDetailPage` 内记录面板为纵向 flex，通过 `RecordsTable` 的批量槽位与固定底栏协议把表尾固定在页面记录面板底部，不依赖页面级吸底测量 | 表尾背景不透明并含底部安全区；`TablePagination` 当前页 `aria-current="page"`，上一页/下一页有可访问名称；无分页不渲染假表尾 |
| 条件筛选 | 工具栏“条件筛选”按钮（带生效数量徽标）打开 560px 锚定三段式 `FilterConditionsPanel`；固定标题含 AND/OR 切换、唯一滚动条件区、固定底栏（添加条件/清除全部/应用筛选）；字段配置为文本/枚举，切换字段重置操作符与值、枚举显式选择、最多 5 条且至少保留 1 行、空值忽略、无有效条件禁用应用；草稿修改不改结果，点“应用筛选”或文本输入非组合 Enter 才提交；关闭/Esc/点外丢弃草稿并分别回焦触发按钮/不抢焦点；生效条件以 `FilterConditionChips` 显示，chip 文本可点击编辑并聚焦对应行、独立移除按钮即时生效、末尾“清除全部”只清条件层 | 与搜索及既有快捷筛选（类型/代理/状态/结论等）取 AND；同字段重叠时面板显示可见说明；`unique` 字段在同一条件状态中只保留首条，且在面板字段选项中禁用已被其他行占用的选项；清除条件后回第 1 页；记录条件字段 `名称/类型/内容/代理/备注`，域名条件字段 `域名/账号/状态/Zone ID/Nameservers`（状态行与概览状态卡片共用同一状态条件，只允许一条状态行），拨测条件字段 `站点/备注/结论/启用状态`（结论字段与概览结论卡片共用同一结论条件，`unique` 只保留一条结论行）；记录查询/导出与域名目录导出支持 `condition=field:operator:value` 与 `match=all|any`（见 [API_CONTRACT.md](API_CONTRACT.md)），页面筛选状态不写 URL |
| 生效筛选与单一状态源（域名管理） | 任意筛选生效（搜索/状态/仅看已选/条件）时，表格面板内工具栏下方渲染共享 `ActiveFilterBar`（`data-active-filter-bar`，复用 `.table-chips-row` 与 `.filter-condition-chip`）：按层列出可移除 chips（搜索/仅看已选/条件，状态条件以条件 chip 展示）、`筛选后 x / 全部 y 个域名` 与 `清除全部筛选`；筛选结果等于全量时仍显示，无筛选时不渲染；状态只在条件列表的 `status` 条件中保存：条件面板以原生“状态/等于/值/移除”行编辑，概览卡片、条件面板状态行与表内 chip 共用该单一状态条件（条件面板状态行覆盖 `已激活/待激活/待迁移/初始化中/已停用/已删除`，卡片设置时替换或删除该行并保留其他条件；“更多操作”不重复提供状态下拉） | 条件面板不插入独立固定状态槽，状态行与其他条件行共用同一网格、控件、AND/OR 匹配和唯一字段约束；单 chip 移除只清对应层，统一“清除全部筛选”清空搜索/仅看已选/条件（修改搜索/状态/条件仍清空选择并回第 1 页，移除仅看已选保留已勾选集合），条件面板“清除全部”清空全部条件（含状态）与草稿并保持面板打开；筛选时表尾显示 `第 a–b 条，共 x 条（筛选前 y 条）`，未筛选时不显示括号；筛选空态提供 `清除全部筛选` 按钮；其他表未标记 `unique` 字段时行为不变 |

| 生效筛选与单一状态源（网站拨测） | 任意筛选生效（搜索/结论/仅看异常/条件）且站点非空时，表格面板内工具栏下方渲染共享 `ActiveFilterBar`（`data-active-filter-bar`，复用 `.table-chips-row` 与 `.filter-condition-chip`）：搜索、仅看异常与条件 chips（结论条件以条件 chip 展示）、`筛选后 x / 全部 y 个站点` 与清除全部筛选；无筛选或空清单不渲染；结论保存在条件列表的 `verdict` 条件中（值覆盖 6 种结论与 `untested`），概览 9 张可筛选 KPI 卡片（全部站点/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败）、条件面板原生结论行与表内条件 chip 共用该单一结论条件；“需要关注”卡片与“更多操作”中的“仅看异常”动作共用 `onlyIssues` 状态并同步 `aria-pressed`；已启用卡片保持只读 | 结论条件行与其他条件共用 AND/OR 与 `unique` 唯一行约束，不插入固定槽位、不出现同字段重叠提示；单 chip 移除只清对应层（搜索/仅看异常/对应条件），统一清除清空搜索、仅看异常与全部条件并回第 1 页且不清空已选、不重置排序；筛选时表尾显示 `（筛选前 y 条）`，筛选空态提供“清除全部筛选”按钮；KPI 计数保持全量口径不随筛选变化 |

筛选一致性按上表“条件筛选”“生效筛选与单一状态源”“单行自适应工具栏”执行：域名管理与网站拨测站点清单已落地生效筛选条与单一状态源，其他主表新增或改造筛选入口时复用同一回显规则与共享 `ActiveFilterBar` 原语，不另写近似筛选条；`更多操作` 只承载动作与视图选项，不重复内嵌筛选字段，触发按钮不显示筛选计数徽标。

### 选择作用域与跨页选择

三张主数据表（域名管理、网站拨测站点清单、DNS 记录）共用同一套选择作用域模型与共享原语；弹窗/页内无分页的紧凑表保持现有全部条目全选，不套用跨页作用域菜单。

- **集合定义**：P 为当前页可见且可选项（受分页、排序、当前筛选与“仅看已选”视图影响）；F 为当前列表查询与全部生效条件（搜索、快捷筛选、条件筛选、账号范围）下的全部结果，跨页、跨每页条数、跨排序，不受“仅看已选”视图影响；
  - S 为已选集合，跨页跨筛选保留；Y = |S ∩ F|、Z = |S ∖ F|、X = |S| = Y + Z。共享纯函数位于 [selection.ts](frontend/src/components/table/selection.ts)（`toggle`/`invert`/`replace`/`summarize`）与菜单条目构造 `buildSelectionScopeActions`，页面与本地/服务端路径共用。
- **本页动作**：表头复选框与卡片“选择本页全部/取消本页已选”只切换当前页 P，`checked` 仅在 P 全选时为真、`indeterminate` 表达部分选中；可见文案与可访问名包含“本页”与数量（`选择本页全部 N 个域名/站点/记录`、`取消本页已选 N 个…`），P 为空或动作进行中禁用并说明原因，不自动升级为当前筛选结果或全库。卡片视图入口：域名与网站拨测卡片均在“更多操作”弹窗提供本页选择/取消动作；DNS 记录卡片（`≤1023px`）在工具栏提供本页选择/取消按钮。
- **筛选保留与摘要**：搜索、快捷筛选、条件筛选、排序、分页、每页条数与表格/卡片视图切换只改变 F、P 与 Y/Z，不清空或改写 S；“仅看已选”只缩小可见页 P，不改变 F。“按清单勾选”仍按既有规则程序化清空搜索/状态并进入仅看已选。存在生效筛选或 Z > 0 时批量操作浮条摘要显示 `已选 X 个域名/站点/记录…（当前筛选内 Y · 筛选外 Z）`，无筛选且 Z = 0 时保持简洁计数；菜单头同步显示 `已选 X · 当前筛选内 Y · 筛选外 Z`。
- **选择范围菜单**：工具栏常驻 `SelectionScopeControl`（受控锚定 `role="menu"`，复用 `AnchoredPopover`，portal 到 body、箭头、自动上下翻转与视口夹取，最大高度受视口约束且列表在内部滚动）。域名管理与网站拨测站点清单均与显示选项同档：中/宽档行内显示，紧凑/窄屏收进“更多操作”弹窗，弹窗退出后锚定“更多”按钮打开同一菜单并回焦“更多”；
  - DNS 记录页无“更多操作”弹窗，工具栏行内常驻。触发按钮可见文案与可访问名“选择范围”，带 `aria-haspopup="menu"`、`aria-expanded`、`aria-controls`；未选中也可打开、不保存默认作用域。
  - 菜单顺序固定为 `全选当前筛选结果（M）`/`取消当前筛选已选（M）`（同一动作两态，保留 Z）、`反选本页（N）`、`反选当前筛选结果（M）`、`全部反选（M-Y）`，仅 Z > 0 时在全部反选之后追加 `仅选当前筛选结果（M）` 并说明移除筛选外 Z 条。
  - 标签括号默认保持作用域总数，副文案按当前已选数说明结果：全选显示筛选内已选与新增选中数（全选态显示全部取消并保留筛选外已选），反选本页/反选当前筛选结果显示当前已选与取消/选中其余数（已选 0 显示将选中全部，已全选显示将全部取消），
  - `全部反选（M-Y）` 括号直接显示扣除已选后的剩余未选数，副文案为 `扣除已选 Y 条，选中其余 M-Y 条`（行为同反选当前筛选结果），仅选显示将移除筛选外已选 Z 条；
  - Y/Z 等异常计数夹取到有效范围且不显示负数。禁用项保留 `aria-disabled="true"`（不用原生 `disabled`），在副文案位置只显示原因文本、不叠加普通副文案，点击/回车不执行不关闭；
  - 打开聚焦首个可用项（全禁用聚焦首项并确保可见），方向键/Home/End 含禁用项并可滚动到焦点项，Enter/Space 仅执行可用项，Esc 与执行动作后关闭并回焦触发按钮（从更多打开回焦“更多”），点外/Tab/焦点移出自然关闭不抢焦点；打开其他工具栏面板/筛选/视图切换时互斥关闭。
- **批量操作浮条（批量条，Bulk Action Dock）**：存在已选时提供已选摘要、`反选当前页（N）`、`清除选择` 与宿主批量动作；不放置“选择范围”入口，不常驻单个动作上限原因；
  - 反选当前页只切换当前页 P 并保留其他页与筛选外已选，当前页无可选项或任务进行中禁用并说明原因。
  - 域名管理/网站拨测停靠型 `.bulk-bar` 与域名详情内嵌型 `.zd-quick-bar` 共用 `dock.css` 主题化磨砂材质与回退；
  - 完整术语、结构、材质、响应式、状态与验收见 [BULK_DOCK_DESIGN.md](BULK_DOCK_DESIGN.md)。
- **DNS 服务端分页选择快照**：记录超过 500 条走服务端分页时，跨页/当前筛选选择动作按点击瞬间筛选参数调用只读 `GET /api/v1/records/selection`（仅 `account`/`zone`/`type`/`search`/`proxied`/`condition`/`match`，不带 `page`/`per_page`/`sort`/`order`，拒绝未知参数并返回 `400` 字符串 `detail`）；
  - 响应 `{account, zone, total, items}` 返回当前筛选全部 `SlimRecord` 且 `total === len(items)`，不截断。
  - 前端请求期间显示忙态并防重复，按筛选签名核对丢弃过期响应；失败、非法响应或筛选变化时保留原 S、筛选与分页并提示重试；
  - ≤500 条本地模式直接使用本地筛选集合。契约见 [API_CONTRACT.md](API_CONTRACT.md)“记录选择快照”。
- **动作上限与原因气泡**：选择保持精确不截断；保留既有有依据的后端/接口上限（记录快捷批量更新/删除 200 条、任务 `record_ids` 500 条、在线导出所选 1000 条、刷新所选 1000 条、离线导出所选 5000 条、记录导出所选 5000 条），超出时只禁用对应动作并保留 S，其他未超限动作仍可用。
  - 禁用按钮使用共享 `ReasonTooltipButton`：可聚焦 `aria-disabled="true"`，悬停/聚焦/点击显示唯一锚定 `role="tooltip"` 气泡（含限制值、实际对象数量与下一步），存在自定义气泡时移除同内容原生 `title`，Esc/未聚焦移出/失焦/点外关闭且不触发请求；
  - 不常驻批量条摘要或全局通知。任务动作面板在已选记录超过 500 条时默认回退“当前域名全部记录”并禁用“已选记录”作用域（显示原因气泡）。

### 域名管理列表：卡片视图、单行工具栏与摘要抽屉

- **视图与卡片密度**：`useViewMode("cf-zones-view-mode", "(max-width: 800px)")` 决定表格/卡片，`useCardDisplayMode("cf-zones-card-display-mode")` 决定简洁/详细；两类偏好独立于列偏好与界面保存。
  - 切换视图/密度保留范围、搜索、状态、条件、排序、页码、每页条数、选择、仅看已选与列偏好，不发额外请求、不写 URL；非法值/读写异常按断点默认（密度回退简洁）。
  - 卡片视图在 `>800px` 为响应式多列网格、`≤800px` 单列（`@media (max-width: 800px)`），不渲染顶部控制条；
  - 简洁卡片按当前可见列生成带键名摘要，底部“更多字段与操作”与行/卡片点击共用摘要抽屉；
  - 详细卡片固定顺序展示账号、状态、同步时间、Zone ID、Nameservers、原始状态并隐藏展开按钮。
- **单行自适应工具栏（仅域名管理）**：工具栏 `flex-wrap: nowrap`，按容器 `clientWidth` 三档（`<740px` 紧凑、`740–919px` 中档、`≥920px` 宽档；视口 `≤800px` 强制紧凑）；常驻账号范围（自定义下拉：账号名左对齐、目录缓存域名计数右对齐且不带单位，顶部信息说明计数口径）、内联搜索（`≤800px` 为搜索图标按钮 + 原生 `<dialog>` 底部搜索弹窗）与右对齐“更多”。
  - 中/宽档内联条件筛选与显示选项，宽档再内联表格/卡片视图切换；行内项不在“更多操作”浮层重复。
  - 浮层外壳按视口分流：桌面 `>800px` 锚定“更多”按钮展开非模态气泡（`.popover-panel.toolbar-more-popover`，宽 `360px`、portal 到 `body`、箭头指向与上下翻转/视口夹取/推开抽屉避让，固定标题/摘要/关闭与唯一滚动正文）；`≤800px` 保持原生 `<dialog>` 模态底部弹窗（遮罩、焦点圈定、正文内滚）；
  - 两种外壳共用同一摘要、分区与动作源，展开期间跨断点直接关闭当前浮层，不瞬切换壳或双挂载。
  - 桌面精确鼠标悬停“更多”约 `120ms` 展开预览且不抢焦点，移入气泡保持、移出按钮与气泡约 `200ms` 宽限收起，触屏/笔不触发；
  - 点击/键盘打开为固定态、焦点进入面板（`tabIndex={-1}`，Tab 可达关闭与控件），悬停预览已展开时点击“更多”转为固定展开而非收起，固定展开时再次点击才关闭且不因移出收起；
  - `Esc`/关闭按钮/选择动作回焦“更多”，点外与焦点移出关闭不抢焦点；选择动作先关闭当前浮层并回焦“更多”，再打开目标面板/抽屉/弹窗并继续锚定“更多”（桌面气泡即时关闭，窄屏保留退出动画→卸载回焦→执行）；关闭/卸载清理悬停定时器，动作只执行一次。
  - “更多操作”浮层只承载动作与视图特定选项，不重复提供状态下拉，触发按钮固定为“更多操作”（可见“更多”）且不显示筛选计数徽标：状态筛选由概览状态卡（全部/待激活/待迁移）与条件面板原生“状态”行（完整 6 种状态）承担；
  - 卡片视图在浮层内提供排序与卡片显示分区；动作列表承载未内联的条件筛选/显示选项、按清单勾选、仅看已选、重置排序（排序激活时）与卡片视图的选择/取消本页。
  - `planToolbarOverflow` 负责无内容不渲染“更多”、无附加分区且仅剩一个动作时用 `ToolbarInlineAction` 回放行内。计数显示在范围摘要与“更多操作”浮层摘要。
- **摘要抽屉（中间抽屉）**：点击表格行/卡片非交互区域、名称按钮或简洁卡片“更多字段与操作”在右侧打开 `SideSummaryDrawer`；
  - `>800px` 为非模态分层覆盖层（`role="dialog" aria-modal="false"`、固定右侧、`z-index: 65` 低于锚定气泡 `86` 与模态 `200/300`、无遮罩、无 body 让位、不抢/不困焦点，主内容与侧栏保持可点击），允许适度阴影与聚焦层次（阴影令牌、`:focus-within` 描边、活动行左侧强调条/活动卡片描边）；
  - 宽屏点击抽屉外部非触发区域默认关闭且不抢焦点（焦点留在实际点击目标），点击内部不关闭；点击另一行/卡片摘要触发器只替换内容并更新活动行标识，不重挂载、不重播动画；
  - `≤800px` 切换为模态底部弹窗（原生 `<dialog>`、遮罩、焦点圈定、正文内滚）。Esc/关闭按钮（窄屏含遮罩）关闭后回焦当前行/卡片触发元素，宽屏点外关闭不强制回焦；被删除或切换范围自动关闭，仅被筛选临时隐藏时保留并在恢复时重新标出活动行。
  - 抽屉展示域名、账号、状态、同步时间、原始状态、Zone ID、Nameservers 与目录快照已有字段（Cloudflare 账号/ID、套餐、类型、暂停、开发模式、创建/激活/修改时间、原始 Nameservers；缺失省略），
  - 其中同步时间同时显示相对时间与精确本地时间（`YYYY-MM-DD HH:mm:ss`），字段区下方追加两块只读摘要分区（`ZoneSummarySections`，随正文滚动）：邮箱转发（启用状态、子地址、catch-all、转发规则数与启用数、MX/非 Cloudflare MX 提醒）与 DNS 记录（记录总数、类型分布、代理记录数、前 3 条预览）；
  - 优先复用与域名详情页共用的 React Query 会话缓存，缺失或过期时只读 GET 并缓存，加载/失败可重试，刷新失败保留缓存并标注；不写 Cloudflare。
  - 操作含详情、邮箱、复制域名、复制 NS、复制 Zone ID、催激活（仅 `pending`/`moved`），与行快捷操作同源复用同一动作构造器、路由与 Toast。
- **点击与可访问性**：行/卡片点击忽略 `a`、`button`、`input`、`label`、`select`、`textarea` 与文本选区；域名名称为 `<button>`，与简洁卡片“更多字段与操作”均带 `aria-haspopup="dialog"`/`aria-expanded`；抽屉动作与关闭按钮可键盘到达；保留 `data-zone-row`/`data-zone-card` 与行快捷操作 data 属性。

### 网站拨测站点清单：卡片视图、单行工具栏与摘要抽屉

- **视图与卡片密度**：`useViewMode("cf-site-probes-view-mode")` 未保存显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格，手动切换写入偏好并跨断点保持；`useCardDisplayMode("cf-site-probes-card-display-mode")` 默认简洁、显式选择持久化，非法值或读写异常回退简洁并保留会话内存态；
  - 两项偏好与列偏好独立，切换保留搜索、筛选、条件、排序、页码、每页条数、跨页选择与列偏好，不额外请求、不写 URL、只挂载一种视图。
  - 卡片在 `>800px` 为响应式多列网格、`≤800px` 单列；简洁卡仅显示身份、状态徽标、原因与最近拨测摘要、头部 `⋯` 入口与“更多字段与操作”，移除底部横排行内动作行且不内联展开；
  - 详细卡固定顺序展示 `拨测状态/原因/最近拨测/耗时/DNS 解析/探测路径/首页（可选）/生效出口/探测方式/判定标准/连续异常/自动拨测/来源/备注/原始状态` 并忽略列显隐/顺序，无展开入口；字段使用 `dl/dt/dd` 保留可见标签。
- **单行自适应工具栏**：工具栏 `flex-wrap: nowrap`，按容器 `clientWidth` 三档（站点清单阈值 `<620px` 紧凑、`620–839px` 中档、`≥840px` 宽档；视口 `≤800px` 强制紧凑）；`>800px` 内联搜索（`≤800px` 为搜索图标按钮 + 原生 `<dialog>` 底部搜索弹窗）与右对齐“更多操作”。
  - 中/宽档内联条件筛选、显示选项与选择范围，宽档再内联表格/卡片视图切换；行内项不在“更多操作”浮层重复。
  - 更多操作外壳复用 `ToolbarMoreSheet`（桌面锚定气泡、窄屏模态底部弹窗），承载表格排序下拉或卡片排序分区、卡片显示分区（仅卡片视图）、列表视图切换（未内联时）、紧凑档条件筛选/显示选项/选择范围、仅看异常动作、重置排序（排序激活时）、卡片本页全选/取消、刷新与导出 CSV；
  - 卡片视图无独立顶部控制条，列表头等价入口全部在工具栏/“更多操作”可达。桌面窄屏搜索弹窗与更多浮层焦点、退出和回焦沿用共享原语。
- **摘要抽屉与两级交接**：点击表格行/卡片非交互区域、主机名按钮或简洁卡“更多字段与操作”打开 `SideSummaryDrawer`（`summaryKind="site"`，`data-summary-kind="site"`、`data-site-summary`、`data-site-summary-site`）；
  - `>800px` 为非模态右侧覆盖（无遮罩、不推挤、不抢/不困焦点、点外关闭不抢焦点、点内部不关闭、切行/卡片不重挂载、Esc/关闭回焦触发元素），`≤800px` 为模态底部弹窗（遮罩、焦点圈定、正文内滚、关闭/Esc/遮罩回焦）。
  - 标题为主机名，头部状态徽标置顶（状态列可见时），其余字段严格按当前显示选项可见列顺序展示，隐藏列不出现，打开期间随实时投影数据更新；
  - 动作“查看完整详情”（主）、“立即拨测”、“打开网站”（新标签外链）、“移出清单”（危险，遵循活动运行禁用）与行快捷操作气泡、`⋯` 按钮、卡片入口共用同一 `buildSiteActions` 动作构造器、顺序、禁用原因与处理函数。
  - 摘要内“立即拨测”保持摘要打开；点击“查看完整详情”/“移出清单”先令摘要进入 `closing` 并经动画结束/超时退出，`onExited` 后回焦原触发元素再打开完整详情弹窗或移除确认弹窗，不叠层、焦点不掉 `body`；
  - 关闭/取消目标弹窗回原触发元素，原行被移除时回退当前列表首个站点触发元素或页面“添加站点”回退按钮；`prefers-reduced-motion` 保持相同顺序与终态。
  - 主标识单击/`Enter`/`Space` 仍打开摘要抽屉并先关闭行气泡；行快捷操作与右键菜单详见后文“网站拨测站点清单行快捷操作气泡与右键上下文菜单”。

### 域名管理行快捷操作气泡与右键上下文菜单

域名管理页表格行与卡片的单条动作统一由同一动作构造器提供，顺序固定为 `详情 → 邮箱 → 复制域名 → 复制 NS → 复制 Zone ID → 催激活`（催激活仅在 `pending`/`moved` 显示）。气泡、右键菜单、`⋯` 按钮、卡片入口与摘要抽屉共用该动作集的文案、图标、链接/route state、权限、禁用原因与处理函数，不各写一份列表。

- **操作列与卡片入口**：表格操作列固定 `76px` 并粘右，表头为“操作”，每行仅一个 `32px` 的 `⋯` 按钮（`class="row-quick-trigger"`，`aria-label="操作 {域名}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls`），不横排多个图标，不做 hover-only；操作列不纳入列宽持久化。卡片头部名称右侧放同一 `⋯` 按钮，移除底部横排动作行，简洁卡片“更多字段与操作”保留。
- **主标识气泡**：悬停或键盘聚焦域名名称（`150ms` 延迟）时在侧边打开纵向气泡；移出后 `180ms` 宽限供指针跨间隙移入，移入保持，失焦 `160ms`、点外部、`Esc`/`Tab` 或选择动作后关闭；
  - 纯临时态，不提供 pin 或持久化。触屏不触发悬停；
  - 单击/`Enter`/`Space` 域名仍打开摘要抽屉并先关闭气泡；已有模态 `dialog[open]` 时不弹出；没有可用动作时不打开空气泡。
  - `⋯` 按钮悬停不自动展开，点击切换；键盘 `Enter`/`Space`/`↑`/`↓` 或触屏点按展开同一气泡（键盘打开进入首项/末项，指针点击保持焦点在按钮）。
  - 已有气泡时在其触发元素上按 `↑`/`↓` 进入菜单；选择动作关闭并回焦触发元素，程序化回焦或摘要关闭回焦不重新触发展开；气泡打开时对应行/卡片以 `data-quick-open="true"` 高亮。
- **气泡结构与定位**：`role="menu"`、`aria-label="快捷操作 {域名}"`、`aria-describedby` 指向顶部提示行（“点击域名打开摘要”）；纵向动作列表，示例宽 `248px`、动作行高 `36px`、1px 边框、`var(--radius-md)` 圆角与 `var(--shadow-2)` 阴影；仅在提示行与动作列表之间保留一条 `1px` 分隔线，动作行之间不画分隔线、按钮不加边框；
  - 禁用项显示原因（如“无 NS 信息”“缺少 Zone ID”“批量操作中”）并用原生 `disabled` 跳过键盘循环；内容超出可用高度时只让动作列表滚动。
  - 定位优先触发元素右侧间隔 `12px` 并带 `12×12` 箭头指向触发元素中心；右侧不足翻到左侧，两侧都不足回退上/下方并水平夹取视口；
  - 视口宽 `≤640px` 直接回退上/下方，垂直居中也夹取在顶栏下方到视口底部；portal 到 `body` 用 `position: fixed`，不被 `.table-wrap`/`.zones-table-wrap` 裁剪；
  - 滚动、缩放、锚点/菜单/文档尺寸变化时重算并避让 `[data-popover-drawer="push"]`；`320/390` 完整位于视口内且不撑出页面横向滚动。
- **右键上下文菜单（表项级）**：仅在域名表格行（`tr[data-zone-row]`）或卡片（`article[data-zone-card]`）上有可用动作、且右键目标不是输入框、链接、按钮、标签、可编辑区、已有文本选区或空白区域时响应 `contextmenu` 并阻止原生菜单；
  - 右键作用于指针下当前行/卡片，不改变无关勾选、批量选择、行活动态或摘要抽屉，也不触发摘要抽屉。
  - 菜单为 `role="menu"`、`aria-label="操作 {域名}"`、`position: fixed`、portal 到 `body`、宽 `248px`，顶部为域名对象标识行 + 图标动作列表，无箭头；
  - 指针打开时以指针坐标为左上角，右侧或下方空间不足时向左/向上翻转，并夹取在视口安全边距 `10px` 内；
  - 键盘在行/卡片或其内控件聚焦时按 `ContextMenu` 或 `Shift+F10` 打开同一菜单（`tr`/卡片保留 `tabIndex=-1` 供关闭回焦，不新增整行 Tab 停靠点；输入框文本编辑区不拦截），打开锚定在焦点控件附近。
- **右键菜单键盘与关闭**：菜单打开后焦点进入首个可用动作（指针右键为菜单容器，方向键进入首项）；
  - `↑/↓` 循环并跳过禁用项、`Home`/`End` 到首末可用项、`Enter`/`Space` 激活（原生链接 `Space` 也触发点击）、`Esc`/`Tab` 关闭并回焦打开前的焦点控件或行/卡片；点外部关闭且不抢焦点；
  - 焦点离开菜单与触发元素延迟 `160ms` 关闭；菜单内列表滚动不关闭，页面/表格滚动或窗口缩放时关闭；
  - 选择动作先关闭并回焦再执行同一处理函数（链接继续正常导航，支持修饰键打开新标签）。
- **互斥与层级**：气泡与右键菜单互斥，打开任一即替换另一个，同一时间只保留一个菜单浮层；右键菜单滚动/缩放关闭；气泡打开摘要抽屉时关闭；摘要抽屉（`z-index: 65`）低于菜单（`z-index: 86`）、模态（`200/300`）与既有锚定气泡；`Esc` 优先关闭顶层菜单，不误关摘要抽屉或模态弹窗；菜单打开/关闭不改变行高、列宽、滚动位置、勾选或批量范围。
- **动作语义**：复制域名复制 `zone.name` 并提示 `已复制域名 {域名}`；复制 NS/Zone ID 沿用既有剪贴板与提示文案（禁用时提示“无 NS 信息”/“缺少 Zone ID”）；催激活沿用既有请求、忙态（打开时显示“催激活中…”且禁用）、成功提示与缓存失效；详情/邮箱沿用 `zoneDetailPath` 与 route state（含 `openEmail`）。摘要抽屉同步提供同一动作集与 `data-summary-action` 标识。

### 网站拨测站点清单行快捷操作气泡与右键上下文菜单

站点清单表格行与卡片的单条动作统一由同一动作构造器 `buildSiteActions` 提供，顺序固定为 `查看完整详情 → 立即拨测 → 打开网站 → 移出清单`。气泡、右键菜单、`⋯` 按钮、卡片头部入口与摘要抽屉共用该动作集的文案、图标、外链属性、危险样式、禁用条件与原因、`data-open-site`/`data-run-site`/`data-remove-site` 与处理函数，不各写一份列表。

- **操作列与卡片入口**：表格操作列固定 `76px` 并粘右，表头“操作”，每行仅一个 `32px` `⋯` 按钮（`class="row-quick-trigger"`，`aria-label="操作 {host}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls="site-probe-row-quick-menu"`、`data-site-quick-trigger`），不横排文字按钮或图标，不做 hover-only；操作列不纳入列宽持久化。卡片头部名称/外链/状态右侧放同一 `⋯` 按钮，移除底部横排动作行，简洁卡“更多字段与操作”保留。
- **主标识气泡**：悬停或键盘聚焦主机名（`150ms` 延迟）时在侧边打开纵向气泡；移出后 `180ms` 宽限供指针跨间隙移入，移入保持，失焦 `160ms`、点外部、`Esc`/`Tab` 或选择动作后关闭；
  - 纯临时态，不提供 pin 或持久化。触屏不触发悬停；
  - 单击/`Enter`/`Space` 主机名仍打开摘要抽屉并先关闭气泡；已有模态 `dialog[open]` 或站点 `.modal-backdrop` 时不弹出；没有可用动作时不打开空气泡。
  - `⋯` 按钮悬停不自动展开，点击切换；键盘 `Enter`/`Space`/`↑`/`↓` 或触屏点按展开同一气泡（键盘打开进入首项/末项，指针点击保持焦点在按钮）。
  - 已有气泡时在触发元素上按 `↑`/`↓` 进入菜单；选择动作关闭并回焦触发元素，程序化回焦（摘要/详情/移除弹窗关闭回焦）不重新触发展开；气泡打开时对应行/卡片以 `data-quick-open="true"` 高亮。
- **气泡结构与定位**：`role="menu"`、`aria-label="快捷操作 {host}"`、`aria-describedby` 指向顶部提示行（“点击主机名打开摘要”）；纵向动作列表，宽 `248px`、动作行高 `36px`、`var(--radius-md)` 圆角与共享浮层阴影；
  - 仅在提示行与动作列表之间保留一条 `1px` 分隔线，动作行之间不画分隔线、按钮不加边框；禁用项显示原因（`正在拨测`、`启动中`、`拨测进行中`）并用原生 `disabled` 跳过键盘循环；内容超出可用高度时只让动作列表滚动。
  - 复用共享 `RowActionMenu` 的 portal、箭头、右侧→左侧→上下回退与视口夹取；`≤640px` 回退上下方，`320/390` 完整位于视口内且不撑出页面横向滚动，不被表格横滚容器裁剪。
- **右键上下文菜单（表项级）**：仅在站点表格行（`tr[data-site-row]`）或卡片（`article[data-site-card]`）上有可用动作、且右键目标不是输入框、链接、按钮、标签、可编辑区、已有文本选区或空白区域时响应 `contextmenu` 并阻止原生菜单；
  - 右键作用于指针下当前行/卡片，不改变无关勾选、批量选择、行活动态或摘要抽屉，也不触发摘要抽屉；交互目标右键保留浏览器原生菜单。
  - 菜单为 `role="menu"`、`aria-label="操作 {host}"`、`position: fixed`、portal 到 `body`、宽 `248px`，顶部为对象标识行 + 图标动作列表，无箭头；指针打开按指针位置翻转夹取；
  - 键盘在行/卡片或其内控件聚焦时按 `ContextMenu` 或 `Shift+F10` 打开同一菜单并聚焦首项（`tr`/卡片保留 `tabIndex=-1` 供关闭回焦，不新增整行 Tab 停靠点；文本编辑区不拦截）。
- **右键菜单键盘与关闭**：菜单打开后焦点进入首个可用动作（指针右键为菜单容器，方向键进入首项）；
  - `↑/↓` 循环并跳过禁用项、`Home`/`End` 到首末可用项、`Enter`/`Space` 激活（原生链接 `Space` 也触发点击）、`Esc`/`Tab` 关闭并回焦打开前的焦点控件或行/卡片；点外部关闭且不抢焦点；
  - 焦点离开菜单与触发元素延迟 `160ms` 关闭；菜单内列表滚动不关闭，页面/表格真实滚动或窗口缩放时关闭（忽略聚焦可滚动行容器产生的无位移伪滚动事件）；
  - 选择动作先关闭并回焦再执行同一处理函数（外链继续正常新标签打开）。
- **互斥与层级**：气泡与右键菜单互斥，打开任一即替换另一个；气泡打开摘要抽屉时关闭；摘要抽屉与既有模态层级不变；`Esc` 优先关闭顶层菜单，不误关摘要抽屉或模态弹窗；菜单打开/关闭不改变行高、列宽、滚动位置、勾选或批量范围。
- **动作语义**：`查看完整详情` 打开 `SiteProbeSiteDetailDialog`；`立即拨测` 复用单站拨测与占用/忙态禁用（占用显示“正在拨测”，启动中显示“启动中”）；`打开网站` 为 `https://{host}/` 新标签外链（`target="_blank"`、`rel="noopener noreferrer"`）；`移出清单` 复用移除确认弹窗并在存在活动运行/启动中禁用（显示“拨测进行中”/“启动中”）。摘要抽屉同步提供同一动作集与 `data-summary-action` 标识，并保持两级交接。

### 三张主表的列定义

列配置集中在各页面常量，默认值与最小/最大值以代码为准；新增列时须同时更新可选列集合、卡片视图字段与验收。

| 数据表 | 数据列（默认宽度） | 固定列 | 可排序 | 可选列 | 偏好存储键 |
| --- | --- | --- | --- | --- | --- |
| DNS 记录 | 名称 `220`、类型 `84`、内容 `280`、代理 `96`、TTL `64`、备注 `120` | 名称 | 名称、类型、内容 | 类型、内容、代理、TTL、备注 | `cf-records-cols` |
| 域名管理（当前账号范围） | 域名 `210`、状态 `96`、同步时间 `120`、Zone ID `200`、Nameservers `220` | 域名 | 全部数据列 | 状态、同步时间、Zone ID、Nameservers | `cf-zones-cols` |
| 域名管理（全部账号范围） | 域名 `210`、账号 `120`、状态 `96`、同步时间 `120`、Zone ID `200`、Nameservers `220` | 域名 | 全部数据列 | 账号、状态、同步时间、Zone ID、Nameservers | `cf-zones-directory-cols` |
| 网站拨测 | 站点 `180`、拨测状态 `128`、原因 `160`、最近拨测 `112`、耗时 `82`、DNS 解析 `132`、探测路径 `112`、首页（可选）`112`、生效出口 `104`、探测方式 `136`、判定标准 `156`、连续异常 `112`、自动拨测 `88`、来源 `100`、备注 `128` | 站点 | 站点、拨测状态、最近拨测、连续异常 | 拨测状态、原因、最近拨测、耗时、DNS 解析、探测路径、首页（可选）、生效出口、探测方式、判定标准、连续异常、自动拨测、来源、备注 | `cf-site-probes-cols` |

- DNS 记录的名称/类型/内容在表头排序；代理、TTL、备注仅展示，可通过显示选项隐藏。
- 域名管理当前账号范围与全部账号范围使用不同列集合与偏好存储键，切换范围时加载各自偏好；全部账号范围的“账号”列只在全部账号范围出现并可排序。
- 域名管理“同步时间”列（key `syncedAt`）位于“状态”之后、Zone ID 之前，显示条目自身 `synced_at` 的相对时间（`刚刚` / `N 分钟前` / `N 小时前` / `N 天前`，每 30 秒刷新），`time[datetime]`、悬停 `title` 与 `aria-label` 提供精确本地时间，空值显示 `—`；
  - 卡片简洁模式按列显隐/顺序显示，摘要抽屉同时显示相对与精确时间，表格/卡片/摘要与工具栏排序均使用同一条目时间；整号同步写入账号同步时间，所选刷新只更新目标条目时间，旧快照缺失条目时间时后端回退账号 `synced_at`。
  - 旧列偏好缺少 `syncedAt` 时插入到 `status` 后并保留原顺序与宽度。
- 网站拨测表每个单元格只承载一个字段且保持单行主值（长文案省略并提供 `title`）：站点列只显示主机名与“打开网站”外链；
  - `拨测状态` 独立成列，活动轮次按运行项实时显示 `等待拨测中`（点状动画）、`正在拨测`（旋转图标）或该站完成后的结论，空闲时显示最近结论/未拨测；`最近拨测` 显示相对时间（`刚刚` / `分钟前` / `小时前` / `天前`，每 30 秒刷新，悬停显示绝对时间与探测方式）；
  - 卡片视图同步拆分字段并复用同一状态胶囊。
  - 轮次详情状态列复用相同文案与动画（`等待拨测中` / `正在拨测` / 未完成 / 结论），结论与原因列在未完成前显示 `—`。工具栏排序下拉与表头均可按最近拨测排序。

### 偏好存储与兼容

- 三种主表统一保存结构：`{ "columns": { "<可选列 key>": boolean }, "columnOrder": ["<全部数据列 key>"], "widths": { "<列 key>": number } }`。
- 读取到旧版平铺列宽结构（例如 `{ "name": 230 }`）时自动迁移为上述结构，保留旧列宽并补齐默认列顺序、显示列与其余宽度；损坏 JSON、未知列 key 或非法宽度回退默认并夹取到最小/最大范围。
- 旧版只保存 `optionalOrder` 的结构继续迁移为完整 `columnOrder`；隐藏列保留相对顺序。
- 域名管理列表另有独立的两项展示偏好：`cf-zones-view-mode`（`"table"`/`"card"`，显式选择优先于 `≤800px` 断点默认）、`cf-zones-card-display-mode`（`"compact"`/`"detailed"`，默认简洁）；两者与列偏好互不影响，清除键即回到断点默认视图/简洁密度。
- 网站拨测表格/卡片视图偏好存于 `cf-site-probes-view-mode`（`"table"`/`"card"`，显式选择优先于 `≤800px` 断点默认），卡片密度偏好存于 `cf-site-probes-card-display-mode`（`"compact"`/`"detailed"`，默认简洁）；两者与列偏好互不影响，清除键即回到断点默认视图/简洁密度；站点清单操作列固定 `76px` 单 `⋯`（`32px` 按钮），站点详情、轮次详情与拨测记录行操作仍采用带图标文字按钮（拨测记录操作列宽 `196px`）。
- 拨测轮次详情逐项表列宽偏好存于 `cf-site-probe-run-items-cols`（仅 `widths` 参与读取/恢复，沿用 `useTablePreferences` 结构；可选列/列序为空或默认顺序），损坏或越界回退默认宽度并夹取到列 `min/max`。
- 网站拨测旧列偏好缺少拆分后的新增列时，保留原顺序与宽度，并把 `原因` 插到 `拨测状态` 后、`最近拨测` 插到 `原因` 后、`探测方式` 插到 `生效出口` 后、`判定标准` 插到 `探测方式` 后、`自动拨测`/`来源`/`备注` 依次插到 `连续异常` 后；旧合并列键 `verdict`/`failures` 沿用为 `拨测状态`/`连续异常`。
- 偏好写入失败（隐私模式或存储不可用）时仅在内存生效，不阻断交互。

### 共享原语与扩展规则

| 文件 | 职责 |
| --- | --- |
| [table-geometry.ts](frontend/src/components/table/table-geometry.ts) | `TableColumnSpec`、`clampColumnWidth`、`defaultColumnWidths`、`tableMinWidth`、`headerFitWidth` 与 `headerSafeMinWidth` |
| [table-preferences.ts](frontend/src/components/table/table-preferences.ts) | `useTablePreferences` 控制器：显隐、列顺序、列宽、重置、存储键切换与旧结构迁移 |
| [ColumnResizer.tsx](frontend/src/components/table/ColumnResizer.tsx) | 列宽把手拖动、键盘、双击自适应（省略 `onAutoFit` 时回退恢复默认）、Enter 恢复默认、Esc/失焦/取消恢复与可访问属性；可选 `onPreview` 做 DOM 即时预览 |
| [column-fit.ts](frontend/src/components/table/column-fit.ts)、[useColumnAutoFit.ts](frontend/src/components/table/useColumnAutoFit.ts) | 列宽自然宽度测量（克隆当前表格到离屏容器，去固定列组/选择列/填充列/操作列/骨架行，自动布局按表头与当前页已渲染数据单元格取最大宽度）与共享自适应控制器（按列配置夹取并调用 `setWidth`）；供列宽页签每列/全部自适应与表头双击复用 |
| [useColumnWidthPreview.ts](frontend/src/components/table/useColumnWidthPreview.ts) | 拖动期间直接改写 `<col>` 与表格 `min-width` 的 DOM 预览，松手由偏好控制器提交 |
| [useColumnOrderDrag.ts](frontend/src/components/table/useColumnOrderDrag.ts) | 表头整格拖动列顺序、阈值、排除控件、边缘滚动、取消与播报 |
| [TableParts.tsx](frontend/src/components/table/TableParts.tsx) | `ResizableColgroup`、`FillerHeaderCell`、`FillerBodyCell` |
| [DataTableHead.tsx](frontend/src/components/table/DataTableHead.tsx) | 页内共享主表表头：选择列、排序、可配置列对齐（`TableColumnSpec.align`，数值列右对齐）、列宽把手、列序拖动与操作列；`showActionColumn` 可关闭粘性操作列（默认开启，无行操作的弹窗表继续保留填充列） |
| [TableFooter.tsx](frontend/src/components/table/TableFooter.tsx)、[TablePagination.tsx](frontend/src/components/table/TablePagination.tsx)、[pagination.ts](frontend/src/components/table/pagination.ts)、[useStickyFooterHeight.ts](frontend/src/components/table/useStickyFooterHeight.ts) | 共享吸底分页表尾、页码/跳页分页器、页码纯函数与表尾高度测量；表尾仅在进入可吸底区域后启用 sticky |
| [FilterConditionsPanel.tsx](frontend/src/components/table/FilterConditionsPanel.tsx)、[FilterConditionChips.tsx](frontend/src/components/table/FilterConditionChips.tsx)、[ActiveFilterBar.tsx](frontend/src/components/table/ActiveFilterBar.tsx)、[FilterConditionsTrigger.tsx](frontend/src/components/table/FilterConditionsTrigger.tsx)、[useFilterConditions.ts](frontend/src/components/table/useFilterConditions.ts)、[filter-condition-model.ts](frontend/src/components/table/filter-condition-model.ts)、[filter-conditions.ts](frontend/src/components/table/filter-conditions.ts) | 条件筛选触发按钮、三段式条件面板（原生条件行与 `unique` 字段限制）、生效条件 chips、表格内生效筛选条（按层移除 chip/摘要/统一清除）与宿主草稿/应用 Hook；通用条件模型 |
| [AnchoredPopover.tsx](frontend/src/components/table/AnchoredPopover.tsx)、[useAnchoredPopover.ts](frontend/src/components/table/useAnchoredPopover.ts)、[popover-position.ts](frontend/src/components/table/popover-position.ts) | 非模态锚定气泡外壳、定位、翻转、避免抽屉遮挡与关闭/回焦；默认 `z-index: 86` 高于应用外壳，`elevated` 可提升到 `z-index: 180` 供模态内场景使用；`popover-position` 同时提供推开抽屉右边界、指针定位夹取与行快捷气泡侧边/上下回退布局纯函数 |
| [RowActionMenu.tsx](frontend/src/components/table/RowActionMenu.tsx) | 行快捷操作共享菜单：同一纵向动作列表服务主标识侧边气泡（`variant="bubble"`）与右键菜单（`variant="context"`）；`RowActionItem` 动作类型（含内部路由 `to`、外链 `href/target/rel`、`danger` 危险样式与 `data-*` 透传）、portal 定位与重算、禁用原因、方向键循环/Home/End/Esc/Tab、点外/失焦/滚动关闭与回焦；`contextScopeEl` 供右键滚动快照忽略聚焦可滚动容器产生的无位移伪滚动事件；`focusRowActionEdge` 供宿主触发元素方向键进入首末项 |
| [DisplayPanel.tsx](frontend/src/components/table/DisplayPanel.tsx)、[TableDisplayControl.tsx](frontend/src/components/table/TableDisplayControl.tsx) | 三页签显示选项面板（含可收起操作说明、列宽页签每列“最适合”/“全部自适应”、隐藏列/卡片/加载禁用原因、带图标底栏与适配播报）与工具栏触发按钮；支持受控 `open`/`onOpenChange`、`triggerRef`/`anchorRef`、`fit`/`fitUnavailableReason` 与 `hideTrigger`，供“更多操作”弹窗展开后锚定打开 |
| [view-mode.ts](frontend/src/components/table/view-mode.ts)、[useViewMode.ts](frontend/src/components/table/useViewMode.ts)、[ViewModeToggle.tsx](frontend/src/components/table/ViewModeToggle.tsx)、[card-display-mode.ts](frontend/src/components/table/card-display-mode.ts)、[useCardDisplayMode.ts](frontend/src/components/table/useCardDisplayMode.ts)、[CardDisplayModeToggle.tsx](frontend/src/components/table/CardDisplayModeToggle.tsx)、[CardListOptions.tsx](frontend/src/components/table/CardListOptions.tsx)、[useMediaQuery.ts](frontend/src/shared/useMediaQuery.ts) | 表格/卡片视图偏好解析与持久化、两态切换、卡片简洁/详细密度切换与“更多操作”弹窗内排序/卡片显示分区、断点媒体查询订阅 |
| [toolbar-tier.ts](frontend/src/components/table/toolbar-tier.ts)、[useToolbarTier.ts](frontend/src/components/table/useToolbarTier.ts)、[toolbar-overflow.ts](frontend/src/components/table/toolbar-overflow.ts)、[ToolbarMoreSheet.tsx](frontend/src/components/table/ToolbarMoreSheet.tsx)、[BottomSheetDialog.tsx](frontend/src/components/table/BottomSheetDialog.tsx) | 按工具栏实际宽度三档阈值（域名默认 `740/920`，网站拨测站点清单传入 `620/840`）、单动作回放/空内容隐藏决策、工具栏“更多操作”响应式浮层与行内动作（桌面 `>800px` 锚定气泡 + 约 `120ms`/`200ms` 悬停预览与点击固定，窄屏 `≤800px` 原生 `<dialog>` 模态底部弹窗；同内容/动作源、跨断点关闭与回焦）；`BottomSheetDialog` 支持透传语义 `data-*` 属性 |
| [SideSummaryDrawer.tsx](frontend/src/components/table/SideSummaryDrawer.tsx)、[ZoneSummarySections.tsx](frontend/src/components/ZoneSummarySections.tsx) | 行/卡片摘要抽屉外壳：宽屏非模态分层右侧覆盖（无遮罩/不抢焦点，允许适度阴影与聚焦层次，点外关闭不抢焦点）与窄屏模态底部弹窗共用字段、附加 `sections` 分区与动作；退出动画后回调宿主回焦。`summaryKind="zone"` 保持域名页 `data-zone-summary*` 锚点，`summaryKind="site"` 输出 `data-summary-kind="site"`/`data-site-summary`/`data-site-summary-site`；动作支持内部路由 `to`、外链 `href/target/rel`、`onClick`、主按钮与危险样式。`ZoneSummarySections` 提供只读“邮箱转发”与“DNS 记录”摘要分区（缓存优先、缺失只读加载、失败可重试） |
| [selection.ts](frontend/src/components/table/selection.ts)、[SelectionScopeControl.tsx](frontend/src/components/table/SelectionScopeControl.tsx)、[ReasonTooltipButton.tsx](frontend/src/components/table/ReasonTooltipButton.tsx) | 选择集合纯函数（`toggle`/`invert`/`replace`/`summarize`/`normalizeSelectionSummary`）、选择范围菜单条目构造（全选/取消、反选本页、反选当前筛选结果、全部反选、仅选）与受控锚定 `role="menu"` 控件（与更多操作弹窗衔接、键盘/回焦/禁用原因替换副文案）、可聚焦 `aria-disabled` 禁用按钮与共享锚定 `role="tooltip"` 原因气泡；`AnchoredPopover` 扩展支持 `dialog`/`menu`/`tooltip` 角色与键盘透传；`DataTableHead` 支持本页全选禁用原因与数量文案；`SplitButton` 主按钮支持禁用原因气泡 |
| [records.css](frontend/src/styles/records.css)、[table-tools.css](frontend/src/styles/table-tools.css)、[table-sheets.css](frontend/src/styles/table-sheets.css)、[table-row-actions.css](frontend/src/styles/table-row-actions.css)、[table-footer.css](frontend/src/styles/table-footer.css)、[table-filters.css](frontend/src/styles/table-filters.css)、[table-selection.css](frontend/src/styles/table-selection.css) | 主数据表视觉基线、把手/列序拖动状态、显示选项气泡、视图切换/底部弹窗/摘要抽屉/域名卡片视图样式、行快捷操作气泡与 `⋯` 触发/行高亮样式、吸底分页表尾、条件筛选面板/ chips 样式、选择范围菜单与禁用原因气泡样式 |
| [recordFilterSpec.ts](frontend/src/shared/recordFilterSpec.ts)、[zoneFilterSpec.ts](frontend/src/shared/zoneFilterSpec.ts)、[siteProbeFilterSpec.ts](frontend/src/shared/siteProbeFilterSpec.ts) | 三张主表的条件字段配置、取值映射与本地匹配辅助；字段新增时同步更新后端条件校验与验收 |
| [SiteProbesPage.tsx](frontend/src/pages/SiteProbesPage.tsx)、[components/site-probes/](frontend/src/components/site-probes/) | 复用上述原语的四页签拨测工作区（站点清单 / 拨测记录 / 历史分析 / 出口配置）；站点清单接入单行分档工具栏、`ToolbarMoreSheet`、窄屏搜索弹窗、`zones-card-grid` 卡片（简洁/详细密度）、`SideSummaryDrawer` 站点摘要/两级交接与 `RowActionMenu` 行快捷操作（`buildSiteActions` 单一动作源、`76px` 单 `⋯` 操作列、卡片头部 `⋯`、主机名悬停/聚焦气泡、行/卡片右键菜单与 `ContextMenu`/`Shift+F10`）；`SiteProbeSiteDetailDialog` 与 `SiteProbeRunDetailDialog` 为页内模态弹窗，`SiteProbeRunsPanel` 按“查找表 + 行操作列”复用共享主表原语（`DataTableHead`/`ResizableColgroup`/`TableDisplayControl`/`useTablePreferences`/`FilterConditions*`/`ActiveFilterBar`/`TableFooter`/骨架与原因气泡），`SiteProbeRunDetailDialog` 逐项表按弹窗基础表复用 `records-table`/`DataTableHead`（`showActionColumn=false`）/`ResizableColgroup`/`useTablePreferences`（仅列宽，`cf-site-probe-run-items-cols`）/`useColumnWidthPreview`/`useColumnAutoFit`（不启用显示选项、列序拖动与分页表尾），`SiteProbeEgressPanel` 经 `ProxyTable` 复用紧凑表格协议；历史分析三表与出口配置代理表仍为后续盘点项 |

- 弹窗与页内代理列表共用 `components/ProxyTable.tsx` 与 `shared/useProxyTable.ts`，复用 `zone-result-table` 紧凑表格协议（不提供显示选项、列宽拖动与列序拖动；基础排序表头/列宽口径为待复核项，见盘点清单）；
  - 固定列为选择、代理、启用、可用性、操作，表头全选支持半选，常驻批量条提供测试所选/启用/停用/删除/清除选择且勾选不推动行；
  - 逐条检查仅当前条目显示加载动画，最多 4 并发按稳定 key 回填结果并丢弃已删除条目的迟到结果，规范见 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md) 与 [API_CONTRACT.md](API_CONTRACT.md)。
- `RecordsTable` 为详情页场景提供扩展：`bulkSlot` 在表格与底栏之间插入批量操作区；`locked` 由 `data-locked` 与禁用控件锁定记录表交互（仅保留滚动）；`footerSticky` 可关闭页面级吸底以使用面板固定底栏；`elevatedPopovers` 可提升显示选项与条件筛选气泡层级（详情页使用默认层级）。扩展只改变组合方式，不另写表头、列宽或显示选项实现。
- 新增或修改任何页内数据表时必须先在上方“页内数据表盘点与档位接入清单”登记档位、参照实现与复用原语；
  - 主表/查找/操作/工作台档必须复用 `DataTableHead`、`ResizableColgroup`、`TableDisplayControl` 与 `useTablePreferences`，弹窗/任务紧凑表按 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 复用 `zone-result-table`/`moved-removal-table` 协议；
  - 表头排序与基础列宽为所有带表头表默认配置（固定只读摘要/固定顺序过程表等须在盘点清单写明关闭理由），紧凑表可裁剪显示选项/列序/批量等增强，但仍不得手写近似表头、排序按钮、私有 `nth-child` 列宽或一次性单元格样式。
- 需要扩展共享能力时先修改 `components/table/` 原语并同步更新本文与浏览器验收，不在单页复制私有实现；共享层已支持 `TableColumnSpec.align` 与 `records.css` 的 `.align-right`/`.align-center` 数值与对齐列。
- 新增表格前按 `admin-console-design` 表格门禁选定最接近的参考实现并列出复用原语与差异；弹窗紧凑表格不使用本文的显示选项与列序拖动。浏览器验收须含共享原语真实挂载、表头/行几何、默认排序/方向切换/显式重置与 `aria-sort`、列偏好与粘性操作列的断言，不能用只检查表格存在/文案的用例替代。

### 验收清单

- 表头高度 `40px`、字号 `14px`、字重 `500`；表体行高 `44px`、表格字号 `14px`；把手热区 `10px`、短分隔线 `2×20px`。
- 默认与最小列宽下表头文案、排序图标、列宽把手矩形互不重叠；表体所有子元素不越过单元格边界，长值可通过 `title` 取得。
- 表头排序为基础配置：所有带表头表默认具备共享排序表头（固定只读摘要/固定顺序过程表等关闭理由可在盘点清单追溯）；默认排序、两态切换、显式重置与 `aria-sort` 正确；本地表排序不改发数据请求，服务端表排序携带白名单参数、回第 1 页且不排当前页冒充全量，非法参数有明确处理；无排序语义列不渲染假排序按钮；表头列序拖动不误触排序。
- 列宽拖动只改目标列，其他数据列宽度不变；拖动预览阶段不写入存储，松手提交后界面宽度与存储一致；键盘步进、边界、恢复、Esc 取消、刷新持久化与旧平铺列宽迁移通过。
- 表头整格拖动只改变 `columnOrder` 且刷新后保持；显示选项三页签默认值、隐藏/恢复列、隐藏列保留顺序、恢复范围、关闭与回焦矩阵、点外不抢焦点全部通过。
- 显示选项操作说明默认收起，标题右侧信息按钮可展开/收起且 `aria-expanded` 同步；底栏按钮均有图标并保持当前页签恢复、恢复全部默认与完成三类动作；全默认时恢复按钮禁用。
- 列宽自适应：列宽页签每列“最适合”与顶部“全部自适应”按表头和当前页已渲染数据行的自然宽度取最大值、向上取整并夹取到该列 `min/max`；
  - 单列只改目标列，全部自适应只改当前可见列；结果即时同步表头宽度、`<col>`/表格 `min-width`、面板当前宽度值与 localStorage，并更新 `aria-live` 播报；
  - 未封顶列单元格内容完整容纳；隐藏列标注“（隐藏）”且“最适合”禁用，全部自适应保持隐藏列原宽度；
  - 卡片视图与加载中所有自适应入口禁用并在面板内显示原因，禁用态不改列宽；
  - 双击表头列宽分隔线自适应该列且结果与同列“最适合”一致、保持焦点且不触发排序/列序拖动，Enter 与底栏仍恢复默认；
  - 320/390 面板内列宽控件不越界且页面无横滚。
- 分页底栏在三张主表与单账号/全部账号范围复用同一吸底结构；页面级主表卡片进入可吸底区域后计算样式为 `sticky` 且 `bottom: 0`，详情页记录面板通过 flex 固定底栏（`footerSticky={false}`），均显示范围统计、每页条数、页码与跳页；批量条停靠表尾上方且不遮挡最后一行；390 窄屏表尾可换行且页面无横向溢出。
- 条件筛选草稿与应用隔离：修改字段/操作符/值/行/Match 不改变结果与 chips；
  - 应用后徽标、chips 与结果一致并回第 1 页；关闭/Esc/点外丢弃草稿；chip 编辑聚焦对应行、移除与清除全部只清条件层；
  - 条件面板 560px 锚定、窄屏条件行两行布局、390 不越出视口；快捷筛选与条件层同字段重叠显示说明（域名状态与拨测结论均已统一为单一条件行，不产生重叠）；
  - 记录/域名导出条件参数与后端过滤语义一致。
- 域名管理筛选联动与单一状态源：点击概览状态卡、条件面板原生状态条件行或状态 chip 后，表格面板内立即出现 `ActiveFilterBar` 对应状态条件 chip 与 `筛选后 x / 全部 y 个域名`，卡片 `aria-pressed`、条件面板状态行、表内 chip 与行结果一致且不发请求；
  - 表格与卡片视图的“更多操作”弹窗均不出现状态下拉；
  - 状态单一源覆盖 6 种状态（表行状态文案本地化），条件面板不出现独立固定状态槽，状态行与其他条件共用 AND/OR，面板限制只保留一条状态条件行且无状态重叠提示；
  - 筛选结果等于全量时筛选条与 `筛选 x/y` 仍显示；单 chip 移除只清对应层，统一 `清除全部筛选` 清空搜索/仅看已选/条件，仅看已选 chip 移除保留已选；
  - 条件面板“清除全部”清空全部条件（含状态）并保持面板打开；筛选表尾显示 `（筛选前 y 条）`、未筛选省略，空态提供 `清除全部筛选`；
  - 390 筛选条与条件面板在视口内且无页面横向溢出。
- 网站拨测 KPI 卡片即筛选：9 张可点击卡片（全部站点/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败）带 `aria-pressed` 激活态与可见键盘焦点，“已启用”只读；无独立结论按钮行；
  - 结论卡片、条件面板原生“结论”行与表内条件 chip 共用单一 `verdict` 条件（只允许一条、无重叠提示），需要关注卡片与“更多操作”仅看异常动作同步 `aria-pressed`；
  - 任意筛选生效时显示共享 `ActiveFilterBar`（搜索/仅看异常/条件 chips、`筛选后 x / 全部 y 个站点`、清除全部筛选），单 chip 只清对应层，统一清除清空搜索/仅看异常/全部条件且不清空已选/不重置排序；
  - 表尾显示 `（筛选前 y 条）`，筛选空态提供“清除全部筛选”并恢复全量；1440/1280 十卡单行、1440/1280/1024/768/390 无页面横滚，实时有效结论计数与筛选连续。
- 拨测记录表（查找表 + 行操作列；表头排序/列宽属基础配置）：21 个单字段数据列 + 无宽度填充列 + `196px` 粘性操作列，表头 `40px/14px/500`、行高 `44px`、单行省略与 `title` 完整值、数值列右对齐；
  - `DataTableHead` 的 21 个数据列表头全部为可排序 `.th-sort` 并带 `aria-sort`（默认 `started_at` 降序，其余 `none`），同时有 21 个列宽把手，`ResizableColgroup` + `useTablePreferences`（`cf-site-probe-runs-cols`）在 1440/390/320 不撑宽页面且 390/320 横向滚动后粘性操作列左/右位置不变；
  - 排序请求携带白名单 `sort`/`order` 并同步 `aria-sort`，重置排序恢复 `started_at` 倒序；
  - 工具栏无平铺 select，单一条件筛选（唯一 `status` 条件）+ 搜索生成 `ActiveFilterBar` chips/`筛选后 x / 全部 y 条记录`，表尾显示筛选前总数，空态提供清除全部筛选；
  - 显示选项三页签（隐藏/恢复结束时间、列序上移下移、列宽键盘/最适合/恢复默认）、刷新与首次加载失败重试、同表头骨架行与 390/320 页面无横滚通过。
- 拨测轮次详情逐项表（弹窗基础表，关闭操作列）：使用原生 `records-table` 与 `ResizableColgroup`（44px 选择列 + 6 个数据列 + 填充列），`DataTableHead` 渲染序号/站点/状态/结论与原因/耗时/生效出口·方式·判定标准 6 个可排序列头，默认序号 `ascending`、其余 `none`，无假排序/操作列；
  - `40px/14px/500` 表头、`44px/14px` 表体与 10px 把手/2×20px 分隔线通过，私有 `nth-child` 列宽与 9px 列表小字已移除；
  - 6 个把手支持拖动/键盘/Enter 恢复/双击自适应并持久化 `cf-site-probe-run-items-cols`，刷新与关闭重开保持、只改目标列；
  - 站点/状态/结论与原因/耗时/生效出口列本地两态排序（不请求后端），复位按钮只在非默认排序出现并保持 32px/12px；排序后序号仍为运行项原始下标 + 1、勾选与导出 `position` 不变；
  - 默认与最小列宽下表头文案/排序图标/把手不重叠、单元格子元素不越界且截断值有 `title`；
  - 工具栏无可见字段标签与重复计数（保留唯一 `显示 x/y 项`），1440/390/320 弹窗不超视口、表格仅容器内横滚且表头吸顶，页面无横向溢出。
- DNS 记录表在 `1023px` 及以下默认切卡片；网站拨测站点清单无显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格，手动切换写入 `cf-site-probes-view-mode` 并跨断点/刷新保持且只挂载一种视图，卡片视图表尾不吸底遮挡内容、表格视图 `76px` 单 `⋯` 操作列不被裁切；`320/390/800/801/1024/1280/1440` 无页面横向溢出；显示选项气泡不越出视口；深色主题与 `prefers-reduced-motion` 下可用。
- 网站拨测站点清单卡片/工具栏/摘要：卡片默认简洁且仅展示身份/状态徽标/原因/最近拨测/头部 `⋯` 与“更多字段与操作”，详细模式按固定业务字段顺序展示全部字段与原始状态、忽略列显隐/顺序且无展开按钮，密度键 `cf-site-probes-card-display-mode` 独立持久化、非法值与读写异常回退简洁并保留会话内存态，宽屏多列、`≤800px` 单列；
  - 工具栏在 `320/390/800/801/1024/1280/1440` 保持单行并按容器宽度分档（站点阈值 `620/840`，`≤800` 强制紧凑），内联项不在更多操作重复，窄屏搜索图标打开底部搜索弹窗（自动聚焦/实时过滤/清除回焦/Enter/完成/Esc/遮罩回焦/激活态），
  - 更多操作承载排序、卡片显示（仅卡片视图）、视图切换（未内联时）、条件筛选/显示选项/选择范围（紧凑档）、仅看异常、重置排序、卡片本页选择/取消、刷新与导出；
  - 摘要抽屉宽屏非模态覆盖（无遮罩/不推挤/不抢焦点/点外关闭不抢焦点/切行不重挂载）与窄屏模态底部弹窗（`:modal`/焦点圈定/正文内滚），标题为主机名、状态徽标置顶、字段按可见列顺序且隐藏列不出现、实时更新，动作查看完整详情/立即拨测/打开网站外链/移出清单与行快捷操作、`⋯`、卡片入口同源；
  - 摘要到完整详情/移除确认先退出摘要再打开不叠层、焦点不掉 `body`，关闭/取消回原触发元素，移出后回退剩余站点或添加站点按钮，减少动效下顺序/终态一致。
- 网站拨测站点清单行快捷操作：操作列固定 `76px` 且粘右、表头“操作”、每行单个 `32px` `⋯` 按钮（`aria-label="操作 {host}"`、`aria-haspopup="menu"`、`aria-expanded`/`aria-controls`），无旧横排文字按钮；
  - `⋯` 悬停不展开、点击切换，主机名悬停 `150ms`/键盘聚焦打开侧边 `248px` 纵向气泡（提示行“点击主机名打开摘要”、动作顺序 `查看完整详情/立即拨测/打开网站/移出清单`、行高 `36px`、仅一条提示行分隔线、禁用项显示原因并跳过键盘循环），右侧→左侧→上下回退，`≤640px` 回退上下方；
  - 单击/`Enter`/`Space` 主机名仍打开摘要并关闭气泡，`dialog[open]`/`.modal-backdrop` 抑制气泡；
  - `↑/↓/Home/End`、`Esc`/`Tab` 回焦不重开、点外关闭不抢焦点、摘要/详情/移除弹窗关闭回焦不重开；行/卡片非交互区域右键与 `ContextMenu`/`Shift+F10` 打开同一动作集上下文菜单，交互目标/文本选区/空白保留原生菜单，不改勾选/摘要/活动态，真实滚动/缩放关闭；
  - 卡片头部单 `⋯`、无底部动作行、简洁卡保留“更多字段与操作”；
  - 气泡/右键/卡片/摘要共用 `buildSiteActions`，深色与减少动效可用，320/390/横滚后 portal 不被裁剪且无页面横向溢出；打开/关闭不改变行高、列宽、滚动位置与勾选/批量范围。
- 网站拨测的状态动画（`等待拨测中` 点状位移、`正在拨测` 旋转加载）在系统减弱动效偏好下停用动画但保留图标与文案；运行结束后状态回到站点最近结论。
- 域名管理列表：无显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格；手动切换写入 `cf-zones-view-mode` 并跨断点/刷新保持，只挂载一种视图；切换视图/密度不重置筛选、排序、分页、选择与列偏好且不发额外请求；卡片简洁遵循列偏好、详细固定顺序展示账号/状态/同步时间/Zone ID/Nameservers/原始状态并忽略列偏好且无展开按钮。
- 域名管理列表在 `320/390/801/800/1024/1280/1440/1594` 视口工具栏保持单行且无横向溢出，按容器宽度分档内联条件筛选/显示选项/视图切换且不在“更多操作”浮层重复；`≤800px` 搜索图标打开底部搜索弹窗（自动聚焦、实时过滤、清除回焦、Enter/完成/Esc/遮罩关闭回焦、激活态）；“更多操作”浮层不重复提供状态下拉，状态筛选由概览卡片与条件面板原生状态行承担并保持清选择/回第 1 页；计数在范围摘要与浮层摘要可见。
- “更多操作”响应式浮层：`>800px` 桌面使用锚定“更多”按钮的非模态气泡（`360px`、箭头指向、上下翻转/视口夹取/推开抽屉避让、固定标题/摘要/关闭与唯一滚动正文，不渲染桌面底部 `<dialog>`），点击/键盘打开后焦点进入面板容器、Tab 可达关闭与控件、`Esc`/关闭按钮回焦“更多”、点外或焦点移出关闭不抢焦点；
  - 精确鼠标悬停约 `120ms` 预览不抢焦点、移入保持、移出约 `200ms` 宽限收起，触屏/笔不触发，悬停预览时点击“更多”转为固定而非收起，固定态不因移出关闭且再次点击关闭；
  - `≤800px` 保持模态底部弹窗与退出后执行动作；跨 `800px` 断点（含悬停预览）直接关闭当前浮层、不瞬切换壳或双挂载；801 使用气泡、800 使用底部弹窗。
- 域名管理行快捷操作：操作列固定 `76px` 且粘右、表头“操作”、每行单个 `32px` `⋯` 按钮（`aria-label="操作 {域名}"`、`aria-haspopup="menu"`、`aria-expanded`/`aria-controls`）；`⋯` 悬停不展开、点击切换，主标识悬停 `150ms`/键盘聚焦打开侧边 `248px` 纵向气泡（行高 `36px`、仅一条提示行分隔线、禁用项显示原因并跳过键盘循环），右侧→左侧→上下回退，`≤640px` 回退上下方；
  - `↑/↓/Home/End`、`Esc`/`Tab` 回焦不重开、点外关闭不抢焦点、摘要抽屉与回焦不重新触发展开；
  - 气泡 portal 到 `body`，横滚表格与 320/390 视口内无裁剪与页面横滚；
  - 打开/关闭不改变行高、列宽、滚动位置与勾选/批量范围。
- 域名管理同步时间：表格“同步时间”列位于“状态”后且可排序，默认/最小列宽下表头文案、排序图标与列宽把手不重叠、`time` 内容不越界；
  - 条目级时间与账号级时间分离，旧快照回退与刷新所选更新正确；相对时间显示“刚刚/N 分钟前/N 小时前/N 天前”并在 30 秒刷新，悬停/焦点/可访问名称与摘要抽屉可取得精确时间；
  - 简洁卡片遵循列显隐与顺序，详细卡片与摘要抽屉均在状态后展示同步时间；旧偏好缺列按状态后插入，390 卡片与窄屏表格容器内横滚无页面横向溢出，深色与减少动效下可用。
- 域名管理右键菜单与动作同源：行/卡片非交互区域右键在指针位置打开 `248px` 上下文菜单并按视口翻转夹取，顶部显示域名标识、动作集与气泡及摘要抽屉完全一致；
  - 交互目标/文本选区/空白区域保留原生菜单；不改变勾选、批量范围、行活动态或打开摘要；
  - `ContextMenu`/`Shift+F10` 在行/卡片内聚焦时打开同一菜单并聚焦首项，`Esc`/`Tab` 回焦、点外不抢焦点、滚动/缩放关闭；气泡与右键菜单互斥；
  - 复制域名/NS/Zone ID 的剪贴板与 Toast、催激活请求与详情/邮箱路由沿用既有行为。
- 域名管理摘要抽屉：宽屏 `>800px` 为非模态右侧覆盖层（无遮罩/无 body 让位/不抢焦点，带适度阴影、`:focus-within` 强调与活动行/卡片层次但不得阻断抽屉外部点击，主内容与侧栏可点击），宽屏点击抽屉外部非触发区域默认关闭且不抢焦点（点击内部不关闭），点击另一行替换内容不重挂载，Esc/关闭回焦当前行/卡片触发元素；
  - `≤800px` 为模态底部弹窗（`:modal`、遮罩、焦点圈定、正文内滚、关闭回焦）；
  - 点击勾选框/链接/按钮/标签或存在文本选区不触发；被删除/换范围自动关闭，筛选临时隐藏保留；
  - 抽屉字段与详情/邮箱/复制 NS/复制 Zone ID/催激活动作与行快捷操作同源（含复制域名），缺失快照字段省略；
  - 字段下方“邮箱转发”与“DNS 记录”只读分区在有会话缓存时直接展示、无缓存/过期时只读 GET 并缓存，DNS 失败态可就地重试恢复，不发起写请求，390 底部弹窗随正文滚动且不撑宽页面。
- 选择作用域：表头与卡片本页动作只切换 P 且文案含“本页”与数量；
  - 工具栏常驻“选择范围”菜单（域名页与网站拨测站点清单同档：中/宽档行内，紧凑档经“更多操作”锚定“更多”；拨测记录页行内），
  - 未选中可打开，顺序提供全选/取消当前筛选结果（保留 Z）、反选本页、反选当前筛选结果、全部反选（M-Y，副文案扣除已选 Y 条并选中其余 M-Y 条，行为同反选当前筛选结果）与 Z > 0 时排在最后的仅选当前筛选结果；
  - 标签括号默认保持作用域总数并按当前已选数显示结果副文案，禁用项在副文案位置显示原因且只显示原因；
  - Esc/动作回焦触发按钮、点外/Tab 关闭不抢焦点、方向键可滚动到禁用项并读取原因；
  - 筛选/搜索不清空 S，批量条显示筛选内外计数与“反选当前页（N）”“清除选择”；
  - 自然路径只筛选→选择范围→执行批量动作的请求对象/确认弹窗/摘要一致；DNS >500 条调用只读选择快照且失败保留原 S 可重试；
  - 超限动作只禁用对应动作并通过唯一锚定原因气泡说明，无同内容原生 `title`，其他动作可用；卡片视图本页入口可达。
- 使用真实入口验证最新构建加载，区分隔离 Playwright 拦截验收与真实实例只读走查；触屏硬件、读屏软件与 Firefox/Safari 未实测时在交付中注明。
