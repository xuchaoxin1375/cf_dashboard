## site-probe-run-detail-table 拨测轮次详情逐项表接入共享基础规范

### 状态

- 状态：VERIFIED（自动化验证、全量门禁相称步骤、真实实例只读走查与用户界面验收均已完成）
- 日期：2026-12-30
- 风险/等级：T1 / L1；理由与影响面：轮次详情弹窗逐项表的表头、排序、列宽与视觉几何迁移到共享原语，`DataTableHead` 增加可选禁用操作列参数（默认行为不变），仅前端界面与浏览器验收，不涉及接口契约、后端探测逻辑、持久化数据或真实 Cloudflare 写入。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、`admin-console-design/references/table-baseline.md`、`admin-console-design/references/table-capability-layers.md`

### 目标与用户结果

- 目标：把 `SiteProbeRunDetailDialog` 的手写逐项表从旧 `zone-result-table` 紧凑表头/私有 `nth-child` 列宽迁移到项目共享表格基础规范，补齐表头排序与显式重置、基础列宽配置（拖动/键盘/双击自适应/持久化）和标准 `40/44/14px` 视觉几何；同时保持轮次详情弹窗的无分页、有限高滚动与筛选/勾选/导出/重试链路。
- 用户/角色：在 `/probes?tab=runs`（或历史分析）打开轮次详情，查看并核对一次拨测轮次各站点结果的操作者。
- 成功结果：弹窗逐项表与拨测记录主表使用同一套表头、排序按钮、列宽把手、行高/字号与省略协议；表头 6 个数据列可点击升/降序并可用“重置排序”恢复默认序号升序；列宽可拖动或键盘调整、双击自适应并按本机偏好保持；默认与最小列宽下表头文案、排序图标与把手不重叠，单元格内容不越界且完整值可经 `title` 取得；工具栏保持单行 32px/12px 且仅在无分页紧凑表保留唯一结果数 `显示 x/y 项`。

### 范围

- 包含：`SiteProbeRunDetailDialog` 逐项表迁移（`records-table`、`DataTableHead`、`ResizableColgroup` + 填充列、`useTablePreferences`、`useColumnWidthPreview`、`useColumnAutoFit`、`FillerBodyCell`）；`DataTableHead` 新增可选操作列开关（主表默认不变）；逐项表本地排序与重置排序工具栏按钮；列宽偏好键 `cf-site-probe-run-items-cols`；移除手写表头、`nth-child` 列宽、旧 `zone-result-table` 覆盖样式与 9px 检查时间小字（检查时间并入 `title`）；`probe` 浏览器验收新增基线/排序/列宽/边界/多视口断言；更新 `TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本规格。
- 不包含：接口契约与后端 `GET /runs/{id}` 返回结构、按后端排序、历史分析三张表与出口配置代理表的同批改造（仍在 `TABLE_DESIGN.md` 盘点清单为后续复核项）、显示选项/列显隐/列序拖动/列序持久化、卡片视图、分页表尾、粘性操作列、真实 Cloudflare 写入或真实目标站点拨测。
- 后续阶段：历史分析三表与出口配置 `ProxyTable` 按同一基础规范另行复核；启动条件为本次共享层扩展（`DataTableHead` 可选操作列）验收无回退。
- 支持范围：Chromium Playwright 1440 与既有 390/320 响应式检查；不覆盖 Firefox/Safari、触屏硬件与读屏软件。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：逐项表仅展示既有 `run.items`，过滤仍由搜索关键字与类型筛选决定；排序只改变当前筛选结果的显示顺序，不修改 `run.items`、不丢勾选集合、不改变导出全部/所选内容与 `position`（仍为运行项原始下标 + 1）；选择集合按原始下标保存，排序后表头全选/半选与逐项勾选一致；搜索、类型筛选、导出、重试、状态胶囊与耗时/判定标准字段语义不变。
- 错误与恢复：无匹配保留既有空态；既有加载/404/读取失败/刷新失败提示与重试入口不变；列宽偏好损坏或存储不可用时由 `useTablePreferences` 回退默认宽度并夹取到列 `min/max`，不阻断弹窗交互；弹窗关闭/重试流程与焦点规则不变。
- 质量目标（如适用）：表头高 `40px`、`14px/500`、正文色；表体行高 `44px`、字号 `14px`、左右内边距 `12px`；列宽把手热区 `10px`、短分隔线 `2×20px`；6 个数据列均渲染 `.th-sort`、`aria-sort` 与 `.col-resizer`；默认与最小列宽下表头文案（`.th-label`/`.th-sort`）右边界不越过把手左边界；所有单元格子元素位于单元格边界内、截断值有 `title`；1440/390/320 下弹窗宽度不超视口、表格仅在自身容器内横滚、页面无横向溢出；工具栏控件高 `32px`、字号 `12px`、垂直居中且无可见字段标签行，唯一结果数为 `显示 x/y 项`。
- Oracle：用户 2026-12-30 指出“拨测记录详情弹窗内的表格也是不规范的，按照基础规范改进”；[TABLE_DESIGN.md](../TABLE_DESIGN.md) 基础配置口径/盘点清单/视觉几何/验收清单；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 拨测记录与轮次详情；`admin-console-design/references/table-baseline.md`、`table-capability-layers.md`、`tables.md` 与 `frontend-qa` `D-22`。

### 验收条件

- AC-01 [MUST] Given `/probes?tab=runs` 已加载记录并打开任一轮次详情，When 查看逐项表结构，Then 表格使用原生 `records-table` 与 `<colgroup>`（`ResizableColgroup`：44px 选择列 + 6 个数据列 + 填充列），表头来自 `DataTableHead`（6 个数据列均有 `.th-label`、`.th-sort` 与 `aria-sort`，无排序状态为 `none`、默认序号列 `ascending`），不渲染手写 `thead`/假排序/假操作列，列宽把手 6 个来自共享 `ColumnResizer`，表格 `40px/14px/500` 表头与 `44px/14px` 表体、吸顶表头、容器限高滚动；不出现私有 `nth-child` 列宽规则与旧 `zone-result-table` 紧凑样式覆盖。
- AC-02 [MUST] Given 轮次详情逐项表已加载，When 点击站点/状态/结论与原因/耗时/生效出口等任一条数据列表头并按表头方向切换，Then 当前筛选结果按列语义本地排序（不新增后端请求），表头激活态与 `aria-sort` 同步为 `ascending`/`descending`，行序号仍显示该运行项原始下标 + 1；非默认排序时工具栏显示 32px/12px 的“重置排序”按钮，点击后恢复序号升序与 `ascending` 并隐藏按钮；勾选集合在排序前后保持一致，表头全选/半选与当前筛选行一致；导出全部/所选的 `position` 仍为原始运行项位置。
- AC-03 [MUST] Given 轮次详情逐项表已加载，When 拖动列宽把手、聚焦把手使用方向键/Home/End/Enter 或双击分隔线，Then 只改变目标列宽度并即时预览，松手/按键提交到 localStorage `cf-site-probe-run-items-cols` 的 `widths`，刷新或关闭重开保持，Enter 恢复该列默认宽度，双击按表头与当前可见行自适应并夹取到列 `min/max`；默认与最小列宽下表头文案、排序图标与把手不重叠，单元格子元素不越过单元格边界，截断值有 `title`（含原因检查时间/耗时明细/完整生效出口与判定标准）。
- AC-04 [MUST] Given 轮次详情弹窗在 1440 与 390/320 视口打开，When 查看元信息/工具栏/表格与滚动容器，Then 工具栏保持无可见字段标签、控件同高 `32px`/同字号 `12px`/垂直居中，仅在无分页表保留唯一`显示 x/y 项`结果数；弹窗宽度不超过视口，表格只在其 `.site-probe-run-items-wrap` 内横向滚动，页面横向溢出为 0；既有搜索、类型筛选、勾选导出全部/所选（CSV 字段含判定标准与阶段耗时/合计）、重试与取消/中断原因展示不回归。
- AC-05 [MUST] Given 共享 `DataTableHead` 被主数据表与轮次详情复用的场景，When 运行前端构建、`probe` 组与全量浏览器验收，Then 主表既有表头/操作列/排序/列宽/粘性列行为不回归，本轮新增断言覆盖共享原语挂载、几何、排序/重置、列宽键盘与持久化、最小宽度表头与边界及多视口无横滚；文档正本与变更规格同步，真实常驻实例按原模式重启并完成只读走查。

### 设计说明（如适用）

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md)（基础配置口径、盘点清单、视觉几何与验收清单）、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)（轮次详情弹窗）、[DECISIONS.md](../DECISIONS.md)（页内数据表分档与共享原语决策）。
- 机制图/关键决策/替代方案/失败与回滚：逐项表按“弹窗基础/结果表”档复用 `SiteProbeRunsPanel` 的共享主表接线（`DataTableHead`、`ResizableColgroup`、`useTablePreferences`、`useColumnWidthPreview`、`useColumnAutoFit`），不另写近似表头或私有列宽；`DataTableHead` 仅增加 `showActionColumn?: boolean`（默认 `true`，既有主表不变），无行操作的弹窗表可关闭粘性操作列并继续保留填充列。排序在前端对已过滤的 `run.items` 本地执行，保持原始序号与勾选下标；`序号` 列可排序并作为默认排序与重置目标。列宽偏好只使用 `useTablePreferences` 的 `widths`（`optionalColumns` 为空），不启用 `TableDisplayControl`/列序拖动/列显隐，避免把工作台能力带入弹窗；原 `.site-probe-run-item-detail small` 9px 检查时间改为 `title` 文本，避免小字号与双行挤压。替代方案“保持 `zone-result-table` 紧凑协议并仅登记为固定顺序过程表关闭排序/列宽”被放弃：该表具备搜索/筛选/勾选/导出且列均有排序语义，不属于固定只读过程表，且旧 10px 大写表头/私有列宽与基础规范冲突；“新建第二套紧凑表头组件”因共享层可低成本扩展而放弃。失败回滚为前端单提交回退；列宽存储键独立，清除该键即恢复默认。
- 测试与验收边界：`probe` 组新增逐项表基线/共享原语/排序/列宽/边界/工具栏/多视口断言，保留既有导出、重试、取消/中断流程覆盖；主表回归由 `probe`、`core`、`zones` 等全量浏览器验收覆盖；后端无契约变化，运行相关与全量门禁确认无回归。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-04 | 扩展 `DataTableHead` 可选操作列；迁移 `SiteProbeRunDetailDialog` 到共享表头/列宽/排序与本地偏好，清理私有样式；同步 `site-probes.css` | 代码 diff、`npm --prefix webui/frontend run build` 通过、`probe` 组通过 | PASS |
| T-02 | AC-02..AC-05 | 更新 `probe.py` 断言；浏览器实际量测默认/最小列宽、表头把手、单元格边界、1440/390/320 无页面横滚 | `browser_accept.py --only probe` 66.46s `BROWSER PASS`；全量 `visual-accept` 中 `probe` 70.24s 通过；真实实例只读走查与截图 | PASS |
| T-03 | AC-05 | 回写 `TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本规格 | 文档 diff 与反向检查 | PASS |
| T-04 | AC-05 | 运行 `tools/verify.ps1`、重启常驻实例只读走查，回填证据 | `verify.ps1` 8/9 PASS（仅既有并行单测偶发 1 项，单测隔离复核通过）；串行全量另见 1 项既有偶发并隔离复核通过；`live-service` PASS；真实实例只读走查完成 | PASS（既有并行偶发已记录） |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN 视觉几何/共享原语 | `SiteProbeRunDetailDialog.tsx`、`DataTableHead.tsx`、`site-probes.css` | `probe` 逐项表基线断言 + 真实实例只读走查 | `probe` PASS（66.46s）：`assert_table_baseline` 通过、6 `.th-sort`/6 `.col-resizer`/8 colgroup col（44px 选择列 + 6 数据列 + 填充列）、默认序号 `ascending` 其余 `none`、无 `.sticky-action`；真实实例 1440：table font 14px、header 40px/14px/500、row 44px、resizer 10px/2×20px、colgroup 宽 `seq82/host168/status132/reason212/elapsed92/config240`、`minWidth 994px`、wrap 1004px 无内部横滚、`overflowCells=[]` | PASS |
| AC-02 | TABLE_DESIGN 排序契约/本地表 | `SiteProbeRunDetailDialog.tsx` | `probe` 逐项表排序/重置/选择稳定断言 + 真实实例只读 | `probe` PASS：默认原始顺序、站点升/降序与重置、状态/结论与原因/生效出口与判定标准升序、序号切换降序、耗时升/降序（缺失值保持末尾）、排序后勾选保持、序号仍为原始下标+1、重置按钮隐藏；真实实例点击站点排序后首行 `accesmotofrplus.com`（首列序号 `488`、`aria-sort=ascending`、重置按钮出现）并恢复默认 | PASS |
| AC-03 | TABLE_DESIGN 列宽/偏好存储 | `SiteProbeRunDetailDialog.tsx`、`site-probes.css` | `probe` 列宽键盘/持久化/自适应/边界断言 + 真实实例 | `probe` PASS：6 列 Home 最小宽度下 `headerOverflow=[]`/`cellOverflow=[]`、Enter 恢复；host ArrowRight +8 且仅目标列变化并写入 `cf-site-probe-run-items-cols`；双击自适应结果在 120–420、写入存储、不误触排序；关闭重开（取消轮次详情）保持自适应宽度并 Enter 恢复默认；真实实例默认宽度下 6 列 label/sort 右边界均小于 resizer 左边界，`overflowCells=[]` | PASS |
| AC-04 | 工具栏规范/弹窗窄屏 | `SiteProbeRunDetailDialog.tsx`、`site-probes.css` | `probe` 工具栏/导出/重试/多视口断言 + 真实实例只读/截图 | `probe` PASS：排序中工具栏无可见标签、控件 32px/中心线一致/字号 12px、高度 ≤60；`显示 x/y 项` 唯一计数；390/320 弹窗宽度不超视口、表格仅容器内横滚且表头吸顶；既有导出/搜索/筛选/重试/取消/中断链路通过。真实实例 1440：toolbar height 32、`visibleLabels=[]`、`resultCount=显示 910/910 项`、4 个可见控件均 32px/12px/中心线 403.8、无 console/page error；390：modal left/right=10/365（355px）、wrap 327/994 内部横滚、`overflowCells=[]`（真实 `/probes?tab=runs` 打开弹窗前存在既有页面级横向溢出 228px，弹窗自身 modal/body 宽度 353=353 未引入溢出；mock 验收 1440→390/320 页面溢出 0） | PASS |
| AC-05 | SPEC_WORKFLOW 验证入口 | 共享层与全量检查、文档 | `verify.ps1`、`probe`/全量 `visual-accept`、真实实例 | 见下方验证记录；`frontend-build` PASS（343.17 kB / gzip 104.92 kB）、`probe` 66.46s PASS、`visual-accept` 12 组 116.3s PASS（含 `probe` 70.24s）、`live-service` PASS（8600 最新、117 路由一致）、文档已同步；后端并行单测 389/390（既有无关偶发 `test_zones_api...test_concurrent_deletes_share_fetch_and_update_cache` 隔离复核通过），串行 389/390（既有偶发 `test_zone_removal_tasks...test_account_scan_failure_partial_and_all_failed` 隔离复核通过） | PASS（既有并行偶发已记录） |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/新增覆盖 | AC-01..AC-04 | 新增逐项表共享原语/几何/排序/列宽/边界/多视口断言，保留既有导出、搜索筛选、重试、取消/中断断言 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b && vite build && node scripts/check-bundle.mjs`，入口 JS 343.17 kB / gzip 104.92 kB，预算 450/140 kB；既有 `SiteProbeAnalyticsChart` 527 kB 警告不影响入口预算）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`：`BROWSER PASS`（66.46s，逐项表新增断言全部通过；首次运行因旧 `.table-wrap` 在 ≤1023px 被隐藏导致 390 检测为零宽失败，已为 `.site-probe-run-items-wrap` 增加 `display:block` 后重跑通过）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`（修正 `.table-wrap` 后）与全量 `visual-accept`：`probe` 66.46s / 全量 12 组 116.30s `BROWSER PASS`（`probe` 70.24s）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`frontend-build`、`backend-compile`、`backend-ruff`、`backend-pyright`、`api-smoke`、`live-service`（端口 8600 最新，117 个 METHOD/path 一致）、`visual-accept`（116.30s）、`whitespace-tracked` 全部 PASS；`backend-unittest` 并行 4 jobs 389/390，失败 `tests.test_zones_api.ZonesApiTest.test_concurrent_deletes_share_fetch_and_update_cache`（`AssertionError: 5 != 4`，未改动后端），该用例单独运行 `Ran 1 test ... OK`；`uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1 --slowest 3` 串行 389/390，失败 `tests.test_zone_removal_tasks.MovedRemovalApiTest.test_account_scan_failure_partial_and_all_failed`（`AssertionError: 2 != 1`，未改动后端），该用例单独运行 `Ran 1 test ... OK`。两项均为既有并行/时序偶发，与本次前端表格改动无关，`VERIFY FAIL` 仅此项。
  - 真实常驻实例：`powershell -NoProfile -ExecutionPolicy Bypass -File serve-webui.ps1 -Restart -Port 8600` 保持 `127.0.0.1`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`、未设口令模式，PID 11104；`verify.ps1` 的 `live-service` 独立只读复核最新。只读 Playwright 走查 `http://localhost:8600/probes?tab=runs` 打开首轮详情：910 项、console/page error 0、桌面 1440 指标见 RTM，截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/run_detail_after_1440.png`；390 窄屏弹窗 355px 宽、表格容器内 `327/994px` 横滚、截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/run_detail_after_390.png`；真实页面打开弹窗前已有 228px 页面级横向溢出（非本次弹窗引入，弹窗自身 353=353 无溢出），mock 浏览器验收在 1440→390/320 下页面横向溢出 0。
  - 前端验证脚本临时文件：`C:/Users/Administrator/AppData/Local/Temp/opencode/inspect_run_detail.py`、`inspect_run_detail_overflow.py`（只读走查脚本，未入库）。
- 用户验收：2026-12-30 用户查看真实实例与截图后选择“验收通过，提交并推送（推荐）”，确认本次界面与规范修改通过；验收截图 `run_detail_after_1440.png`、`run_detail_after_390.png`。
- 未运行项与原因：未对真实 Cloudflare 账号写入、未触发真实目标站点拨测（本次仅前端表格与本地偏好）；真实实例只读打开与点击排序/重置，未在用户真实浏览器中持久化修改列宽（写路径与重开保持由 Playwright 隔离上下文覆盖）；未覆盖 Firefox/Safari、触屏硬件与读屏软件；真实 390 页面级既有横向溢出属入口底噪，未在本表改造中处理。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本次无接口/契约/后端/数据库变更；`probe.py` 新增逐项表断言并保留原有详情/导出/重试/取消/历史分析断言，旧逐项表手写结构相关断言不存在历史失效项。新增 `DataTableHead` `showActionColumn` 默认 true，既有主表调用不变，需以全量 `visual-accept` 12 组验证无回归。
- 反向检查：`SiteProbeRunDetailDialog.tsx`、`DataTableHead.tsx`、`site-probes.css`、`probe.py` → AC-01..AC-05；`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md`、本规格 → AC-05。工作区未跟踪原型文件 `webui/frontend/prototype/bulk-dock-compare.html`、`webui/frontend/prototype/site-probes-redesign.html` 未触碰。
