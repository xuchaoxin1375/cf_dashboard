## 主数据表表头与交互规范

本文定义 DNS 记录、域名管理、网站拨测三张主数据表的表头、列宽、列顺序、显示列、排序与验收标准。弹窗与任务进度内的紧凑表格仍按 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 执行；接口字段以 [API_CONTRACT.md](API_CONTRACT.md) 为正本。

视觉与交互基线参考 `admin-console-design` 的表格工作台基线与 `domain-dashboard` 的前端表格设计规范，共享原语位于 [webui/frontend/src/components/table/](frontend/src/components/table/)。

### 视觉几何

- 表卡保持现有面板边框与表面；表格使用原生 `<table>`、`table-layout: fixed` 与独立的 `<colgroup>`。
- 表头高 `40px`，`14px/500` 字重，正文色，不使用小号大写灰字；表体行高 `44px`，正文 `14px`，单元格左右内边距 `12px`，底边 `1px` 发丝线，表体不画竖向网格线。
- 表头文案通过 `.th-label` 单行省略并保留完整 `title`；表头右侧保留 `16px` 内边距，使文案、排序图标与列宽把手互不重叠。
- 数据列默认单行主值；长域名、Zone ID、URL、中文说明与徽标在内容盒内省略或换行，完整值经 `title`、展开或详情取得。
- 选择列固定 `44px` 并粘左；操作列粘右，两列背景不透明并跟随 hover 与选中态；数据列与操作列之间保留无宽度填充列吸收容器剩余宽度。
- 操作列宽度按本项目文字按钮保留：DNS 记录 `144px`、网站拨测 `176px`、域名管理 `248px`。这是相对 skill 默认 `76px` 图标操作列的明确差异，因为三张表均提供带文字的行操作；如果后续收敛为图标操作，再同步调整列宽与布局验收。
- `1023px` 及以下切卡片视图，卡片视图同步应用显示列偏好；桌面表格只在自身 `.table-wrap` 内滚动，页面不横向溢出。

### 表头与交互能力

| 能力 | 交互与边界 | 持久化与无障碍 |
| --- | --- | --- |
| 排序 | 可排序列的表头提供 `.th-sort` 按钮，两态切换（新列升序，同列升序/降序切换），回到默认顺序用工具栏“重置排序”；窄屏卡片视图使用工具栏排序下拉 | `aria-sort` 标在 `th`；按钮可访问名称为列名；排序状态不写入偏好存储 |
| 列宽调整 | 拖动仅修改目标列；每个可调列右缘为 `10px` 热区与常驻 `2×20px` 短分隔线，最后数据列常驻时隐藏短分隔线；键盘 `←/→` 每次 `8px`、`Shift` 每次 `32px`、`Home/End` 到最小/最大、`Enter` 或双击恢复默认、`Esc` 取消拖动；指针取消、丢失捕获、窗口失焦或页面隐藏恢复起始宽度 | 按列 `key` 保存到 localStorage；最小值由 `headerSafeMinWidth` 保证表头文案、排序图标与把手安全区；把手 `role="separator"` 并提供 `aria-valuemin/max/now` |
| 列顺序拖动 | 在数据列表头空白区域按下并横向移动 `≥5px` 进入拖动；排序按钮、列宽把手、表单控件与链接不参与拖动；拖动结束抑制一次误触 click；`Esc`、失焦或指针取消不提交；靠近滚动容器边缘自动横滚；触屏不启用表头拖动 | 更新 `columnOrder` 且不改变列宽；调整完成后 `aria-live` 播报移动结果；显示选项的列顺序页签提供上移/下移等价入口 |
| 显示选项 | 工具栏“显示选项”按钮打开锚定气泡 `DisplayPanel`，按“显示列 / 列顺序 / 列宽”三页签组织；默认“显示列”；固定列只读，可选列复选框即时生效；隐藏列保留在顺序列表并标注“（隐藏）”；底栏左侧恢复当前页签默认，右侧“恢复全部默认”和“完成” | 锚定触发按钮 `aria-haspopup="dialog"` 与 `aria-expanded`；面板 `role="dialog"`，渲染到 `body` 以避免表卡裁切；点外/Esc/完成/再次点击触发按钮关闭；Esc 与完成回焦触发按钮，点外关闭不抢焦点；页签支持方向键、`Home/End` 与 roving tabindex |
| 列显隐 | 隐藏列从桌面表头、表体与卡片视图同步移除，可随时恢复；固定列（`required`）不可隐藏；全部账号范围与当前账号范围分别保存偏好 | `columns` 记录按可选列 key 布尔值保存 |
| 吸顶表头与粘性列 | 表头在 `.table-wrap` 内 `position: sticky; top: 0`；宽度或横向滚动变化后仍保持表头与表体列对齐 | 粘性选择列与操作列背景不透明，hover/选中/表头状态均有对应背景 |

### 三张主表的列定义

列配置集中在各页面常量，默认值与最小/最大值以代码为准；新增列时须同时更新可选列集合、卡片视图字段与验收。

| 数据表 | 数据列（默认宽度） | 固定列 | 可排序 | 可选列 | 偏好存储键 |
| --- | --- | --- | --- | --- | --- |
| DNS 记录 | 名称 `220`、类型 `84`、内容 `280`、代理 `96`、TTL `64`、备注 `120` | 名称 | 名称、类型、内容 | 类型、内容、代理、TTL、备注 | `cf-records-cols` |
| 域名管理（当前账号范围） | 域名 `210`、状态 `96`、Zone ID `200`、Nameservers `220` | 域名 | 全部数据列 | 状态、Zone ID、Nameservers | `cf-zones-cols` |
| 域名管理（全部账号范围） | 域名 `210`、账号 `120`、状态 `96`、Zone ID `200`、Nameservers `220` | 域名 | 全部数据列 | 账号、状态、Zone ID、Nameservers | `cf-zones-directory-cols` |
| 网站拨测 | 站点 `170`、结论与原因 `185`、DNS 解析 `140`、robots.txt `130`、首页 `122`、异常 / 最近 `118` | 站点 | 站点、结论与原因、异常 / 最近 | 结论与原因、DNS 解析、robots.txt、首页、异常 / 最近 | `cf-site-probes-cols` |

- DNS 记录的名称/类型/内容在表头排序；代理、TTL、备注仅展示，可通过显示选项隐藏。
- 域名管理当前账号范围与全部账号范围使用不同列集合与偏好存储键，切换范围时加载各自偏好；全部账号范围的“账号”列只在全部账号范围出现并可排序。
- 网站拨测的工具栏排序下拉仍保留“最近拨测最早/最新”选项，该排序不绑定可视表头列；表头可排序列按上表执行。

### 偏好存储与兼容

- 三种主表统一保存结构：`{ "columns": { "<可选列 key>": boolean }, "columnOrder": ["<全部数据列 key>"], "widths": { "<列 key>": number } }`。
- 读取到旧版平铺列宽结构（例如 `{ "name": 230 }`）时自动迁移为上述结构，保留旧列宽并补齐默认列顺序、显示列与其余宽度；损坏 JSON、未知列 key 或非法宽度回退默认并夹取到最小/最大范围。
- 旧版只保存 `optionalOrder` 的结构继续迁移为完整 `columnOrder`；隐藏列保留相对顺序。
- 偏好写入失败（隐私模式或存储不可用）时仅在内存生效，不阻断交互。

### 共享原语与扩展规则

| 文件 | 职责 |
| --- | --- |
| [table-geometry.ts](frontend/src/components/table/table-geometry.ts) | `TableColumnSpec`、`clampColumnWidth`、`defaultColumnWidths`、`tableMinWidth`、`headerFitWidth` 与 `headerSafeMinWidth` |
| [table-preferences.ts](frontend/src/components/table/table-preferences.ts) | `useTablePreferences` 控制器：显隐、列顺序、列宽、重置、存储键切换与旧结构迁移 |
| [ColumnResizer.tsx](frontend/src/components/table/ColumnResizer.tsx) | 列宽把手拖动、键盘、双击恢复、Esc/失焦/取消恢复与可访问属性 |
| [useColumnOrderDrag.ts](frontend/src/components/table/useColumnOrderDrag.ts) | 表头整格拖动列顺序、阈值、排除控件、边缘滚动、取消与播报 |
| [TableParts.tsx](frontend/src/components/table/TableParts.tsx) | `ResizableColgroup`、`FillerHeaderCell`、`FillerBodyCell` |
| [DataTableHead.tsx](frontend/src/components/table/DataTableHead.tsx) | 三表共用的表头：选择列、排序、列宽把手、列序拖动与操作列 |
| [AnchoredPopover.tsx](frontend/src/components/table/AnchoredPopover.tsx)、[useAnchoredPopover.ts](frontend/src/components/table/useAnchoredPopover.ts)、[popover-position.ts](frontend/src/components/table/popover-position.ts) | 非模态锚定气泡外壳、定位、翻转、避免抽屉遮挡与关闭/回焦 |
| [DisplayPanel.tsx](frontend/src/components/table/DisplayPanel.tsx)、[TableDisplayControl.tsx](frontend/src/components/table/TableDisplayControl.tsx) | 三页签显示选项面板与工具栏触发按钮 |
| [records.css](frontend/src/styles/records.css)、[table-tools.css](frontend/src/styles/table-tools.css) | 主数据表视觉基线、把手/列序拖动状态与显示选项气泡样式 |

- 新增或修改主数据表时必须复用 `DataTableHead`、`ResizableColgroup`、`TableDisplayControl` 与 `useTablePreferences`，不手写近似表头、列宽把手或显示选项面板。
- 需要扩展共享能力时先修改 `components/table/` 原语并同步更新本文与浏览器验收，不在单页复制私有实现。
- 新增表格前按 `admin-console-design` 表格门禁选定最接近的参考实现并列出复用原语与差异；弹窗紧凑表格不使用本文的显示选项与列序拖动。

### 验收清单

- 表头高度 `40px`、字号 `14px`、字重 `500`；表体行高 `44px`、表格字号 `14px`；把手热区 `10px`、短分隔线 `2×20px`。
- 默认与最小列宽下表头文案、排序图标、列宽把手矩形互不重叠；表体所有子元素不越过单元格边界，长值可通过 `title` 取得。
- 排序两态切换与 `aria-sort` 正确，排序状态不触发数据请求（本地表）；表头列序拖动不误触排序。
- 列宽拖动只改目标列，其他数据列宽度不变；键盘步进、边界、恢复、Esc 取消、刷新持久化与旧平铺列宽迁移通过。
- 表头整格拖动只改变 `columnOrder` 且刷新后保持；显示选项三页签默认值、隐藏/恢复列、隐藏列保留顺序、恢复范围、关闭与回焦矩阵、点外不抢焦点全部通过。
- 卡片视图与隐藏列偏好一致；`1023px` 切卡片；`1280/1024/768/390` 无页面横向溢出；显示选项气泡不越出视口；深色主题与 `prefers-reduced-motion` 下可用。
- 使用真实入口验证最新构建加载，区分隔离 Playwright 拦截验收与真实实例只读走查；触屏硬件、读屏软件与 Firefox/Safari 未实测时在交付中注明。
