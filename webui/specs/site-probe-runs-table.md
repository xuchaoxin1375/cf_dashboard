## site-probe-runs-table 拨测记录表共享基线对齐与表格接入指导补齐

### 状态

- 状态：VERIFIED（自动化验证、全量门禁相称步骤、真实实例只读走查与用户界面验收均已完成）
- 日期：2026-12-30
- 风险/等级：T2 / L2；理由与影响面：拨测记录页签查询契约新增排序参数、前端记录表改用共享主表原语并调整筛选与操作列、项目表格接入指南与文档正本同步；不涉及数据迁移、权限或真实 Cloudflare 写入。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、`admin-console-design/references/table-baseline.md`

### 目标与用户结果

- 目标：把 `/probes?tab=runs` 的拨测记录表从手写近似表格迁移到项目共享主表原语，并按“查找表 + 行操作列”档补齐表头交互（表头排序与基础列宽属所有带表头表的基础配置）、列偏好、筛选回显与粘性操作列；同时在开发指导与 skills 真源中补齐表头排序/基础列宽的基础规范、页内数据表盘点和复用门禁，纠正文档与实现脱节。
- 用户/角色：在网站拨测工作区查看最近 30 天拨测轮次、按状态/关键字查找、排序、查看列偏好并在需要时打开详情或重试的操作者。
- 成功结果：记录表复用 `DataTableHead`、`ResizableColgroup`、`TableDisplayControl`、`useTablePreferences`、`FilterConditionsTrigger/Panel`、`ActiveFilterBar`、`FilterConditionChips`、`TableFooter`/`TablePagination`、`ReasonTooltipButton`、`AnchoredPopover`；表头可排序/调列宽/拖动列序，显示选项三页签与持久化可用；筛选为唯一条件筛选入口并提供生效 chips、筛选后/全部计数、表尾筛选前总数与空态清除；行操作列固定宽度并粘右，重试禁用有共享原因气泡；记录字段按单字段拆分，表体保持共享 44px 单行省略基线；项目文档明确所有页内表格必须按档位选择参考实现与共享原语。

### 范围

- 包含：`GET /api/v1/site-probes/runs` 增加白名单 `sort`/`order` 查询参数（默认 `started_at`/`desc`，支持全部 21 个展示列 `started_at`、`finished_at`、`trigger`、`retry_of`、`status`、`scope`、`total`、`ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`、`probe_error`、`egress_mode`、`egress_override`、`probe_mode`、`ok_standard`、`concurrency`、`doh_provider`、`elapsed_ms`、`retryable_count` 与 `asc`/`desc`，计数按数值、枚举按业务顺序、缺失计数按 0，非法值返回 `400` 字符串 `detail`）；拨测记录表共享原语迁移、单字段拆列、全部表头可排序、筛选与显示选项交互、粘性操作列、加载骨架与错误/空态；更新 `probe` 浏览器验收和后端契约测试；更新项目 `AGENTS.md`、`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`API_CONTRACT.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本文档。
- 不包含：历史分析三张表、轮次详情逐项紧凑表、出口配置代理表的同批改造（已在 `TABLE_DESIGN.md` 页内表格盘点清单登记为后续项）；批量勾选/批量导出、表格/卡片视图切换与卡片密度（拨测记录表按查找表 + 行操作列档不使用这些能力）；不改变真实拨测执行、重试冻结逻辑与数据库结构。
- 后续阶段：历史分析/轮次详情同类手写表格按本规则盘点后另行提起；启动条件为拨测记录表试点验收并确认共享层无回退。
- 支持范围：现有桌面与 320/390 窄屏布局；Chromium Playwright 验收与后端单测；不覆盖触屏读屏与 Firefox/Safari。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：运行列表仍只读取终态/中断轮次（`done`/`cancelled`/`failed`/`interrupted`），响应字段与分页 `limit/offset` 不变；排序只允许白名单字段与方向，非法查询返回 `400` 且 `detail` 为字符串；前端发送的 `status/q/limit/offset/sort/order` 与后端/fixture 语义一致；筛选状态只保存在条件状态的唯一 `status` 条件中，与搜索、chips、空态、分页和表尾计数一致；列偏好存储键 `cf-site-probe-runs-cols` 按列 key 保存显隐/顺序/宽度，隐藏列保留顺序并仍可恢复；显示选项和列宽拖动不触发数据请求；点击排序会回到第 1 页。
- 错误与恢复：列表加载失败保留上次数据并提示重试；首次加载失败显示错误空态与重试；详情/重试沿用既有接口与错误提示，存在活动轮次时重试禁用并显示原因气泡；隐藏/恢复列、清空筛选、单 chip 移除、重置排序均可恢复默认可见状态。
- 质量目标（如适用）：表头 40px/14px/500、表体行高 44px/14px 单行省略且完整值可经 `title` 取得；默认与最小列宽下表头文案、排序图标、列宽把手互不重叠；宽表仅在 `.table-wrap` 内横向滚动，页面 1440/1280/1024/768/390/320 无横向溢出；粘性操作列在横向滚动时保持可见且背景不透明。
- Oracle：用户确认的“拨测记录表 + 指导补齐 / 查找表 + 行操作列”与“表头排序也是基础、先补齐 skills 规范与指导缺口”；`admin-console-design` 真源的 `SKILL.md`、`references/table-baseline.md`、`references/table-capability-layers.md`、`references/tables.md`、`references/table-standards-map.md`（表头排序/基础列宽为所有带表头表基础配置）及 `frontend-qa` 真源缺陷门禁；[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[TASK_PROGRESS_DESIGN.md](../TASK_PROGRESS_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)。

### 验收条件

- AC-01 [MUST] Given `/probes?tab=runs` 已加载终态轮次，When 查看记录表与表头，Then 表格使用 `records-table` 原生表、`<colgroup>` 来自 `ResizableColgroup` 并带填充列与 196px 粘性操作列，表头来自 `DataTableHead`（全部 21 个数据列表头都有 `.th-sort` 与 `aria-sort`，默认开始时间 `descending`、其余 `none`，每列有共享列宽把手），表头 40px/14px/500、表体行 44px/14px 且单字段单行省略，`title` 可取得完整值；不存在私有 `nth-child` 列宽规则或手写近似 `thead`。
- AC-02 [MUST] Given 列表已有终态轮次，When 点击任意数据列表头切换排序（含开始/结束时间、枚举、数值与结论计数字段）或点击重置排序，Then 前端以白名单 `sort`/`order` 请求 `GET /api/v1/site-probes/runs` 并按服务端返回顺序更新表体，表头 `aria-sort` 与激活态同步，查询变化回第 1 页；重置排序回到 `started_at` 倒序；非法 `sort`/`order` 参数后端返回 `400` 字符串 `detail`。
- AC-03 [MUST] Given 列表已加载，When 拖动列宽把手或键盘调整、双击分隔线自适应、拖动表头列顺序、打开显示选项切换显示列/顺序/列宽及点击恢复动作，Then 只有共享偏好控制器生效（存储键 `cf-site-probe-runs-cols`），拖动期只预览不改存储、松手提交，刷新/重开保持；隐藏列保留顺序并可恢复，全默认时恢复动作禁用，加载中自适应入口禁用并显示原因；交互不发起列表请求。
- AC-04 [MUST] Given 工具栏与筛选状态，When 输入搜索关键字或打开单一条件筛选入口选择“状态”条件并应用、移除单个 chip、清除全部或清空搜索，Then 工具栏不常驻平铺状态下拉，条件筛选通过共享 `FilterConditionsTrigger`/`FilterConditionsPanel` 打开并带生效数量徽标；`FilterConditionChips` 与 `ActiveFilterBar` 显示搜索/状态 chips、`筛选后 x / 全部 y 条记录` 与“清除全部筛选”；表尾显示 `第 a–b 条，共 x 条记录（筛选前 y 条）`；筛选无结果空态显示“没有匹配的拨测记录”与“清除全部筛选”并能恢复全量；查询与状态由唯一 status 条件驱动，筛选/搜索/排序变化回第 1 页。
- AC-05 [MUST] Given 列表行包含完整字段与操作，When 查看行内容、滚动表格或触发详情/重试，Then 开始时间、结束时间、触发、重试来源、状态、范围、目标数、六项结论计数、出口、出口覆盖、探测方式、判定标准、并发、DoH、耗时、可重试数量各自占独立列并保持单行省略与完整值入口；操作列为 196px 粘性列，含“详情”和可重试时的“重试”图标文字按钮；存在活动轮次或重试进行中时“重试”不可执行并通过共享 `ReasonTooltipButton` 显示原因气泡；“详情”打开既有轮次详情弹窗，“重试”沿用既有重试接口与错误反馈，`data-run-row`/`data-run-open`/`data-run-list-retry` 测试锚点保持可用。
- AC-06 [MUST] Given 首次加载/读取失败/无记录/筛选无匹配状态，When 打开拨测记录页签，Then 首次加载显示与真实表格同表头同列宽的结构化骨架行且不渲染可操作把手/假计数；加载失败显示错误文案与重试；无记录与筛选无匹配文案区分，筛选无匹配提供清除全部筛选；已有数据刷新失败保留旧结果并提示重试；表尾仅在分页列表存在时渲染并继续作为表卡最后直接子元素吸底。
- AC-07 [MUST] Given 开发者按项目与 skills 指导新增/改造页内数据表，When 阅读 `AGENTS.md`、`TABLE_DESIGN.md`、`TASK_PROGRESS_DESIGN.md` 与 skills 真源的 `admin-console-design`/`frontend-qa` 规范，Then 明确表头排序与表头字段分隔线/列宽配置属于所有带表头数据表的基础配置，默认复用共享表头/排序/列宽原语并说明固定只读摘要/固定顺序过程表等关闭理由，无排序语义列不渲染假排序按钮；项目指导要求先按“页内数据表盘点清单”声明档位、参考实现、复用原语与显式差异，禁止手写近似表头/排序按钮/私有单元格样式；`TABLE_DESIGN.md` 准确登记本表为“查找表 + 行操作列”共享主表原语接入，并对历史分析、轮次详情、出口配置等未按新基础口径接入的表如实标为待复核；文档与实现、测试修改均可反向追溯到本文档 AC。

### 设计说明（如适用）

- 设计文档/ADR：主表基线与档位见 [TABLE_DESIGN.md](../TABLE_DESIGN.md)；拨测记录页签行为回写 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)；排序查询契约回写 [API_CONTRACT.md](../API_CONTRACT.md)。
- 机制图/关键决策/替代方案/失败与回滚：记录页签从“手写 `records-table` + 私有 nth-child 宽度”直接接入宿主现有共享主表原语（不另建第二套表头/显示选项/筛选组件）；筛选采用宿主已有条件筛选栈承载唯一“状态”字段，与项目其他主表一致，不引入常驻下拉；排序必须经后端白名单参数，不用当前页本地排序冒充全量排序；字段拆分列并保留全部原字段，默认列宽合计超出容器时表内横向滚动、操作列粘右；失败回滚通过共享偏好 `reset`/接口重试与既有列表刷新机制完成，不新增持久化或数据库变更。替代方案“继续使用基础表紧凑协议”因记录表需要搜索/条件筛选、列偏好与行操作列而放弃（表头排序与基础列宽本身属基础配置，不作为升级档位理由）；“完整工作台表（批量选择/导出）”无真实任务排除。试点通过后再把相同规则推广到历史分析三表与轮次详情的盘点项。
- 测试与验收边界：后端契约测试新增排序/方向与非法参数断言；Playwright `probe` 组更新记录页筛选交互并新增表头/列宽/列序/显示选项/筛选回显/粘性操作列/骨架/多视口几何断言；真实实例只读走查不改写运行数据。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-02 | 更新 `API_CONTRACT.md` 与后端契约测试，再实现 router/manager/store/db 排序参数（全部 21 个展示列白名单与计数/枚举排序）；运行 `tests.test_site_probes` 相关用例与 fixture | `tests.test_site_probes` 89 用例通过；单测 `test_run_list_filters_pagination_and_deleted_site_snapshot` 校验全部 21 个字段双向排序、`ok`/`probe_error` 计数排序与非法参数 | PASS |
| T-02 | AC-01..AC-06 | 迁移 `SiteProbeRunsPanel` 到共享主表原语、拆分单字段列、全部 21 个表头可排序（默认宽度容纳排序图标与完整文案）、筛选条、粘性操作列、显示选项与骨架；移除私有 nth-child 列宽 CSS；更新 `probe` 套件与 fixture | 前端构建通过；`probe` 直接运行 72.84s 通过；全量 `visual-accept` 中 `probe` 71.91s 通过 | PASS |
| T-03 | AC-07 | 补充项目表格接入门禁与页内数据表盘点清单，纠正 `TABLE_DESIGN.md` 声称，同步 `TASK_PROGRESS_DESIGN.md`/`SITE_PROBE_DESIGN.md`/`API_CONTRACT.md`/`FEATURES.md`/`USAGE.md`/`DECISIONS.md`/`frontend/README.md`；按用户要求补齐 skills 真源表格基础规范（表头排序/基础列宽/共享表头复用/例外与验收，含 frontend-qa 缺陷门禁与 table-workbench 基础档排序+重置） | 文档 diff 与反向检查；`check-skills.py --no-harness --strict`、`check-links.py`、`link-skills.ps1 -Harness all -VerifyOnly`（OpenCode 全 OK；其余按方向提示既有 `domain-dns-troubleshooting` 链接缺失）、table-workbench `pnpm test` 14 文件 55 项与 `pnpm build` 通过 | PASS |
| T-04 | AC-01..AC-07 | 运行相称后端测试、前端构建、`probe` 组、真实实例只读走查与相称全量门禁，回填证据 | 见下方验证记录；全量并行 2 项既有无关用例偶发失败，串行 390/390 通过 | PASS（门禁并行偶发已记录） |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | admin-console-design table-baseline；用户确认查找表档；全部表头可排序 | `SiteProbeRunsPanel.tsx`、`site-probes.css` | `probe` 共享原语/几何/列宽/全部排序表头断言 | 21 数据列+填充+操作共 23 个 col，21 个数据列表头均有 `.th-sort` 与 `aria-sort`（默认开始时间 descending、其余 none），表头文案全部不截断、表头 40/14/500、行高 44、操作列 196px sticky，无私有 nth-child 宽度；真实实例 1440/390/320 与 390/320 表内横滚后操作列位置不变 | PASS |
| AC-02 | API_CONTRACT `GET /runs`；用户确认查找表 + 行操作列；表头排序属基础配置 | `db.py`/`store.py`/`manager.py`/`routers/site_probes.py`、`api/hooks/siteProbes.ts`、记录面板 | 后端契约测试 + `probe` 排序切换断言 | `tests.test_site_probes` 89 用例 OK（21 字段 asc/desc、计数 `ok`/`probe_error` 与非法参数）；`probe`：21 个 `.th-sort` 与 aria-sort 完整、开始时间/耗时/`ok` 结论计数升序降序切换、重置排序、请求含 `sort`/`order` 与 `aria-sort` 一致；非法参数 400 字符串 detail、390/320 等 | PASS |
| AC-03 | TABLE_DESIGN 列偏好/显示选项协议 | `SiteProbeRunsPanel.tsx`、共享 table 原语 | `probe` 列宽/列序/显示选项持久化断言 | `probe` PASS：键盘右移写入 `widths.started_at=140`、Enter 恢复 132；隐藏结束时间写入 `columns.finished_at=false` 且刷新保持；三页签、最适合/恢复默认列宽（探测方式 176 默认）、下移列序/恢复、完成回焦通过 | PASS |
| AC-04 | TABLE_DESIGN 筛选一致性 | `siteProbeRunFilterSpec.ts`、记录面板、`ActiveFilterBar` | `probe` 筛选/chips/计数/空态断言 | `probe` PASS：工具栏无平铺 select；搜索 chip、状态条件（唯一 status/equals）、筛选后/全部与表尾筛选前总数、移除 chip、空态清除全部、条件计数徽标同步；已中断轮次筛选与记录保持 | PASS |
| AC-05 | TABLE_DESIGN 操作列/单字段基线 | 记录面板列定义与行模板 | `probe` 行字段/粘性操作列/重试原因断言 | `probe` PASS：21 单字段表头（含六项结论计数/出口覆盖/判定标准等）、正文 nowrap ellipsis+title、详情+重试按钮、操作列 sticky 196px、重试禁用原因气泡/详情弹窗/重试冻结参数与导出链路通过；真实实例 390/320 横滚后粘性列可见 | PASS |
| AC-06 | table-baseline 状态与加载协议 | 记录面板加载/错误/空态、`TableFooter`、`useSiteProbeRuns` 保留上次结果 | `probe` 加载骨架/错误重试/空态断言 | `probe` PASS：新页面挂起请求显示同表头同列宽骨架（无排序/把手/假按钮）+ 释放恢复；刷新失败保留旧结果并就地重试；独立新页面首次加载失败空态+重试恢复；无匹配空态清除全部；表尾吸底与分页通过 | PASS |
| AC-07 | 用户确认指导补齐；表头排序属基础配置；TABLE_DESIGN 与 skills 真源同步 | `AGENTS.md`、`TABLE_DESIGN.md`、`TASK_PROGRESS_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md`、`API_CONTRACT.md`；skills 真源 `admin-console-design/SKILL.md`、`references/{tables,table-baseline,table-capability-layers,table-standards-map}.md`、`assets/examples/table-workbench`（四档含排序与重置）、仓库 README；`frontend-qa/SKILL.md`、`references/catalog.md` | 文档 diff 审阅与反向检查 | 已同步：项目新增“表格接入门禁”与页内数据表盘点清单（基础排序/列宽口径、关闭理由与待复核登记）；skills 真源把表头排序与基础列宽写入所有带表头数据表基础配置，补充共享表头/排序/列宽原语复用、例外与验收门禁，综合案例基础表启用排序+重置；`check-skills --strict`、`check-links`、table-workbench 55 项测试与构建通过 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-02 | 新增全部 21 个排序字段双向、计数排序与非法参数断言，保留原筛选与分页断言 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-02 | mock `GET /runs` 支持全部 21 个字段、计数与枚举业务顺序及 400 校验，保持其它接口不变 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-06 | 旧状态下拉筛选断言迁移为共享条件筛选/ActiveFilterBar，并新增 21 个可排序表头与 `aria-sort`、`ok` 计数排序、列偏好/骨架/操作列/多视口断言；不删弱原记录内容/重试/导出覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 342.39 kB（gzip 104.65 kB，预算 450/140 kB），`SiteProbesPage` 139.86 kB / gzip 37.53 kB，`SiteProbeAnalyticsChart` 仍见既有 527 kB 警告。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`：`BROWSER PASS`（72.84s）。覆盖 21 个可排序表头与 `aria-sort`、开始时间/耗时/`ok` 结论计数排序与重置、骨架/列宽/显示选项/显隐刷新/筛选回显/粘性操作列/刷新与首次错误重试/390 与 320 粘性列横滚等。
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes -v`：89 用例通过（`tools/verify.ps1` 记录 56.65s；定向单测 2.659s）。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1 --slowest 3`：`Ran 390 tests in 40.200s OK`（串行全量 390/390）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`frontend-build` PASS 1.71s、`backend-compile` PASS 0.17s、`backend-ruff` PASS 0.14s、`backend-pyright` PASS 57.22s、`api-smoke` PASS 31.07s、`live-service` PASS 10.44s（端口 8600 最新，117 个 METHOD/path 一致）、`visual-accept` PASS 148.29s（11 组全部通过，含 probe 71.91s；含 responsive 390/320 粘性操作列断言）、`whitespace-tracked` PASS 0.28s；`backend-unittest` 并行 4-jobs 2 项与本变更无关的既有偶发时序失败（`tests.test_zone_directory.ZoneDirectoryApiTest.test_cancel_running_preserves_committed_and_cancels_unfinished`、`tests.test_zone_removal_tasks.MovedRemovalApiTest.test_account_scan_failure_partial_and_all_failed`，388/390；串行全量 390/390 通过），全量结果 `VERIFY FAIL` 仅此项。
  - skills 真源校验与案例：`python -X utf8 scripts/check-skills.py --no-harness --strict` 通过（59 个 skill）；`python -X utf8 scripts/check-links.py` 通过（1939 个内部链接，0 问题）；`scripts/link-skills.ps1 -Harness all -VerifyOnly` 中 OpenCode 全部 OK，其他 harness 对本机既有的 `domain-dns-troubleshooting` 链接缺失给出 5 处警告（非本次改动）；table-workbench 案例 `pnpm test` 14 个测试文件 55 项通过、`pnpm build`（`tsc --noEmit` + Vite）通过，基础表档已启用表头排序与显式“重置排序”。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Restart -Port 8600`（保持 127.0.0.1、配置 csv、免口令模式；PID 21404）与 `live-service -RequireFresh` 通过；页面加载新构建 `/assets/index-kDmwEbdj.js`，零 console/page error；1440/390/320 均渲染 21 个数据列表头 `.th-sort` 与 21 个 `.col-resizer`、每个表头 `aria-sort` 完整（默认开始时间 descending、其余 none），21 个表头文案均未截断；23 个 colgroup col（21 数据列+填充+196px 操作列）、表头 40px/14px/500、行高 44px、操作列 sticky 且宽 196；表内 `scrollWidth 2824`，`clientWidth` 分别为 1103/353/283；页面 `scrollWidth - innerWidth = -15`（无横向溢出）；只读点击“正常”表头验证真实请求 `sort=ok` 与 `aria-sort=ascending`、显示“重置排序”并可恢复默认；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probe_runs_all_sort_1440.png`、`site_probe_runs_all_sort_390.png`、`site_probe_runs_all_sort_320.png`。未改动真实数据与列偏好。
- 用户验收：2026-12-30 用户回复“验收通过，可提交项目改动”，确认 21 个数据列表头均已支持排序且表头文案完整显示；验收截图 `site_probe_runs_all_sort_1440.png`、`site_probe_runs_all_sort_390.png`、`site_probe_runs_all_sort_320.png`。
- 未运行项与原因：真实实例未执行筛选/列偏好写操作（避免改动用户本机偏好与无关状态，写路径与失败注入由 Playwright 路由拦截覆盖；排序点击仅为只读查询验证）；未覆盖 Firefox/Safari、触屏硬件与读屏软件；历史分析三表、轮次详情逐项表与出口配置代理表按新基础口径为后续复核项，未在本批改写。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：旧 `probe` 记录页 `.site-probe-runs-table` 手写结构与平铺状态下拉断言/截图失效并已随本规格更新重跑；新增 `sort/order` 契约属行为变更，已先改 `API_CONTRACT.md` 与契约测试；用户反馈仅 3 个表头可排序不完整后，排序白名单扩展为全部 21 个展示列（计数经 `counts_json` 取值、缺失为 0，枚举按业务顺序），前端 `runColumn` 默认全部可排序并按排序图标/把手安全最小宽度提高默认宽度，相关旧断言/截图失效并已重跑；`DataTableHead`/`table-geometry` 增加可选列 `align` 与 `records.css` 对齐类属共享层扩展，既有表未传 align 不受影响（全量 visual-accept 11 组通过）；`useSiteProbeRuns` 增加 `placeholderData: keepPreviousData` 防筛选/排序闪烁，原失败/加载语义测试覆盖。工作区未跟踪原型文件 `webui/frontend/prototype/bulk-dock-compare.html`、`webui/frontend/prototype/site-probes-redesign.html` 未触碰。
- 反向检查：后端（`webui/backend/{db.py,site_probes/store.py,site_probes/manager.py,routers/site_probes.py}`）与 `API_CONTRACT.md` 及 `tests/test_site_probes.py` → AC-02；前端共享原语（`components/table/{table-geometry.ts,DataTableHead.tsx}`、`styles/records.css`）与记录面板/筛选/样式（`components/site-probes/SiteProbeRunsPanel.tsx`、`shared/siteProbeRunFilterSpec.ts`、`styles/site-probes.css`、`api/hooks/siteProbes.ts`）→ AC-01..AC-06；mock 与浏览器验收（`fixtures.py`、`suites/probe.py`）→ AC-01..AC-06；指导与正本（`AGENTS.md`、`webui/{TABLE_DESIGN,TASK_PROGRESS_DESIGN,SITE_PROBE_DESIGN,FEATURES,USAGE,DECISIONS}.md`、`webui/frontend/README.md`、本规格）与 skills 真源（`admin-console-design`、`frontend-qa`、仓库 README 与 table-workbench 参考案例）→ AC-07。
