## site-probe-analytics 拨测历史分析与总体可用率可视化

### 状态

- 状态：VERIFIED（2026-12-30 用户验收通过：确认“所有非正常计入分母”口径与历史分析页签，反馈的筛选控件行横向对齐问题已修复并复核；全量验证与真实常驻实例只读走查通过）
- 日期：2026-12-30
- 风险/等级：T2 / L3；理由与影响面：新增 `/probes` 第 4 个页签、3 个只读分析接口、1 个 SQLite 索引与 ECharts 前端依赖；不改探测执行、调度、轮次状态机、写入链路与既有接口行为。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：补齐批量域名拨测的历史分析缺口。当前只有单站最近历史与轮次记录，没有总体站点可用率趋势、每次拨测的结论构成和站点正常/异常明细；用户明确关注“总体站点可用率，例如每个小时拨测的话，每次拨测哪些站正常/异常等信息”。
- 用户/角色：在 `/probes` 维护站点清单、开启定时批量拨测（或手动“立即拨测全部启用”）的单机运维使用者。
- 成功结果：
  - 在 `/probes` 新增“历史分析”页签，可按最近 24 小时 / 7 天 / 30 天查看每次全量批量拨测（或按时间桶聚合）的总体站点可用率趋势与结论构成，使用 ECharts 呈现。
  - 可查看每次拨测的轮次摘要（可用率、正常、各站点异常、探测失败计数），并选中某一轮查看该轮全部站点的正常/异常明细（结论、原因、耗时），支持搜索主机、按结论筛选与本地分页。
  - 图表点选逐轮数据点可直接查看该轮站点明细；可从轮次明细打开既有轮次详情弹窗。
  - 指标口径、单位、样本量、时间范围、粒度与数据截至时间可见；空、加载、错误、无完成样本状态明确，不画假趋势。
  - 顶部筛选控件行的时间范围与触发来源均带可见字段标签，控件同高、同顶且文字基线对齐，窄屏换行后仍保持成组对齐。

### 范围

- 包含：
  - 分析口径与后端聚合：`GET /api/v1/site-probes/analytics/availability`、`GET /api/v1/site-probes/analytics/runs`、`GET /api/v1/site-probes/analytics/runs/{run_id}/sites`（新路由、Pydantic 响应模型、契约测试）。
  - SQLite 只增索引 `site_probe_runs(started_at)`（`CREATE INDEX IF NOT EXISTS`）；不新增表或列，不迁移历史数据。
  - 前端 `/probes` 新增 `analytics` 页签（`?tab=analytics`、localStorage 记忆与 roving tabindex 复用现有页签机制）；分析子参数 `range`、`trigger`、`run` 与 URL 同步。
  - ECharts 按需引入与懒加载图表组件：可用率趋势折线（主视图）、结论构成堆叠柱与数据表替代；KPI(Key Performance Indicator, 关键绩效指标) 摘要、轮次列表与选中轮次站点明细；复用既有状态胶囊、轮次详情弹窗与表格页脚/分页原语。
  - 实现时同步文档正本：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md) 与本记录。
- 不包含：
  - 不做告警通知、状态页、多地域探针、多租户、Excel 导出或自动同步 Cloudflare 域名；不改探测判定、调度、代理、取消/重试语义与既有接口行为。
  - 不改 30 天历史保留策略；不做 30 天以前的长期趋势、归档或预聚合表。
  - 不把单站轮次（`lane=single`）、所选站点批量轮次（`scope=selected`）、一次性主机轮次（`scope=hosts`）、重试轮次（`retry_of` 非空）以及未完成轮次（`cancelled`、`interrupted`、`failed`）与活动轮次（`running`、`cancelling`）混入总体可用率统计分析；这些轮次继续在“拨测记录”页签查看。
  - 首期不做站点×轮次热力图矩阵、跨轮次站点异常排行、单站详情趋势图、图表图片导出与 CSV(Comma-Separated Values, 逗号分隔值) 导出；分析接口与页面均不提供写操作、导出或告警。
- 后续阶段：单站详情趋势图与区间站点异常排行（复用同一分析口径与接口；启动条件为总体分析验收后，确需按单站查看趋势或排行时）；超过 30 天的长期趋势或更大数据规模的分时段预聚合（启动条件为需要保留 30 天以前数据或分析查询超过目标耗时，需先评估存储与保留策略）；二者在实现后登记独立变更记录，不在本次交付中默认纳入。
- 支持范围：现有 React/Vite 前端与 FastAPI + SQLite 单进程单机形态；1280/1440 桌面主规格，1024/768/390 可用；深浅主题与 `prefers-reduced-motion`；分析时间桶以浏览器传入的时区偏移对齐（与服务端时区不一致时以浏览器时区为准）。

### 约束与正确结果依据（Oracle）

- 统计范围不变量：分析仅纳入“已完成的全量批量轮次”，条件为 `lane='batch'`、`scope='all'`、`retry_of=''`、`status='done'`，且 `started_at` 位于所选时间窗口；`trigger` 为 `scheduled` 或 `manual`（可由 `trigger` 参数筛选）。排除 `lane='single'`、`scope='selected'`、`scope='hosts'`、`retry_of` 非空与所有非 `done` 状态。原因：所选站点与重试轮次是部分集合/重复观测，会扭曲总体可用率；未完成轮次样本不完整，会制造误导性比率。
- 计数口径：每轮 `total` 取 `site_probe_runs.total`，`counts` 取 `site_probe_runs.counts_json` 中五类计数并补齐缺失键为 0；`completed = ok + suspected_suspended + dns_error + web_unreachable + probe_error`；`site_abnormal = suspected_suspended + dns_error + web_unreachable`。
- 可用率口径（2026-12-30 用户确认）：单轮 `availability = ok / completed`（`completed = ok + suspected_suspended + dns_error + web_unreachable + probe_error`，所有非正常结论包括探测失败均计入分母）；`probe_error` 仍单独展示“探测失败”计数，三类站点异常汇总为 `site_abnormal`；`completed` 为 0 时 `availability = null`，不写成 0，图上留空断开、不跨缺失点连线。用户明确选择“所有非正常计入分母”，取代设计阶段的推荐口径。
- 聚合口径：窗口内符合范围的轮次数 `R ≤ 240` 时逐轮返回（`granularity="run"`，每个点对应一轮并带 `run_id`）；`R > 240` 时按时间桶聚合（`granularity="bucket"`），桶宽从标准档 `900 / 3600 / 21600 / 86400` 秒中取满足 `窗口时长 / 240` 的最小档，桶界按 `tz_offset_minutes` 对齐并转为 UTC(Coordinated Universal Time, 协调世界时) ISO(International Organization for Standardization, 国际标准化组织) 时间输出。桶内 `counts`、`total`、`completed` 为桶内轮次求和，`availability = Σok / Σcompleted`（按站点观测汇总，不是每轮比率的简单平均，探测失败计入分母）；`run_count` 为桶内轮次数；聚合模式会为窗口覆盖到的桶生成点（无轮次桶 `run_count=0`、`availability=null`），保持时间连续性。
- 数据来源与一致性：分析响应只读取 `site_probe_runs` 与 `site_probe_run_items`，不使用 `site_probe_results`（`results` 不保留已删除站点，且与轮次项可能因取消/写入失败不一致）；轮次计数与轮次详情共用同一 `counts` 口径；站点明细按 `site_probe_run_items.position` 顺序返回，`in_sites` 仅表示该站点当前是否仍在站点清单，不改变历史快照；无运行项快照的历史轮次返回空 `items` 并在页面显示“本轮没有站点明细”。
- 数据不变量：分析接口只读，不写数据库、不写审计、不发起探测、不改变任何轮次或站点状态；删除站点只影响当前站点清单，不影响已记录的轮次快照与分析统计；分析结果不包含代理地址、响应正文等敏感字段。
- 错误与恢复：`range`、`trigger`、`tz_offset_minutes` 非法或类型不符返回 `400`（字符串 `detail`）；`limit` 与 `offset` 沿用现有轮次列表惯例（`limit` 默认 20、范围 1–100 超出按边界收敛；`offset` 默认 0、负数按 0）；`/analytics/runs/{run_id}/sites` 对不存在或不在分析口径内的轮次返回 `404`。前端请求失败保留上次成功数据并显示错误与重试；空态不显示假图。
- 质量目标（已实测）：`availability` 与 `runs` 仅查询 `site_probe_runs`（按 5 分钟间隔、30 天计算约 8640 行上限），本地 SQLite 目标响应小于 300 ms。本机临时库写入 8641 个 30 天轮次与 1 个 2000 项轮次后实测：`availability(range=30d)` 101.74 ms（桶模式 `bucket_seconds=21600`、121 个点、`summary.run_count=8641`），`runs(limit=20)` 78.10 ms，`run_sites` 读取 2000 项 15.63 ms；该结果为本机开发环境一次性实测，不作为其他机器硬指标。
- 可访问性：Canvas 图表提供文字摘要与可切换的数据表替代，系列不只用颜色区分（堆叠柱启用纹理/图例标签，数据表列出数值）；图例开关使用真实按钮语义（`aria-pressed`）并可键盘操作；轮次行与筛选控件键盘可达；颜色沿用现有 `.site-probe-verdict` 语义色（`ok` 用 `--success`、`suspected_suspended` 用 `--danger`、`dns_error` 用 `--warning`、`web_unreachable` 用 `--accent`、`probe_error` 用 `--muted`）并在深色主题下保持对比度。
- 时区：接口输出 `started_at`、`finished_at`、`window_start`、`window_end`、桶 `start`/`end` 均为 UTC ISO 字符串（与现有时间格式一致）；桶边界按 `tz_offset_minutes` 对齐；前端传入 `-new Date().getTimezoneOffset()`（东八区为 `480`），缺省取服务端本地时区偏移；响应回显 `timezone_offset_minutes`，界面按浏览器本地时间格式化。
- Oracle：用户 2026-12-30 提出的关注点“主要关注总体站点可用率，例如每个小时拨测的话，每次拨测哪些站正常/异常等信息”及确认“先出设计说明”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 的结论定义、计数结构与 30 天保留规则；[API_CONTRACT.md](../API_CONTRACT.md) 网站拨测接口的响应模型与错误约定；`web-chart-design` 与 `admin-console-design` 的图表可信度、时间轴、可访问性与表格规范。

### 验收条件

- AC-01 [MUST] Given 数据库存在按小时执行的定时全量批量轮次，When 打开 `/probes?tab=analytics`，Then 默认展示最近 24 小时“总体可用率趋势”折线图与摘要（区间可用率、有效轮次、最新轮次可用率），显示口径、单位 `%`、样本量与数据截至时间；只纳入已完成的全量批量轮次（`lane=batch`、`scope=all`、`retry_of` 空、`status=done`），被排除的轮次仅可在“拨测记录”查看，不进入图表、摘要与轮次列表。
- AC-02 [MUST] Given 一轮计数包含正常、站点异常、探测失败，When 计算单轮指标，Then `availability = ok / completed`（完成样本包含正常、疑似停止解析、解析异常、无法访问与探测失败，所有非正常结论均计入分母；探测失败仍单独展示）；`completed=0` 时接口返回 `null`、页面显示 `—` 且图上该点断开，不显示 0 或补零连线；轮次表、tooltip 与摘要中的分子、分母、样本量互相一致，且与 `site_probe_runs` 的 `total`/`counts_json` 可对账。
- AC-03 [MUST] Given 窗口内符合条件的轮次数超过 240，When 请求 `availability`，Then 返回按标准桶宽（15 分钟/1 小时/6 小时/1 天中满足窗口时长除以 240 的最小档）聚合的桶点，桶界按传入 `tz_offset_minutes` 对齐，桶内可用率按 `Σok / Σcompleted` 计算并返回 `run_count` 与样本量；轮次数不超过 240 时返回逐轮点并带 `run_id` 与 `trigger`；图表与图注标明“逐轮”或“每 N 小时/分钟聚合”，点击逐轮点可选中该轮，聚合桶仅展示 tooltip，不触发无效联动。
- AC-04 [MUST] Given 用户切换时间范围（24 小时/7 天/30 天）或触发筛选（全部/仅定时/仅手动），When 查询更新，Then 图表、摘要、轮次列表与 URL 参数（`range`、`trigger`）同步更新（默认值省略，使用 `replace` 不堆历史），加载期间保留旧数据并显示刷新状态；切换后已选轮次不在当前范围内时清除 `run` 参数并回到轮次列表；轮次列表按开始时间倒序、最新在前。顶部筛选行的时间范围与触发来源均有可见字段标签，两组控件实际 `top`/`height`/文字基线一致；1440 桌面为同一水平行，窄屏换行时不裁切、不重叠。
- AC-05 [MUST] Given 用户点击轮次行或逐轮图点，When 进入该轮站点明细，Then 卡片切换为站点明细视图（提供返回轮次列表），显示轮次摘要（开始时间、触发、总站点数、可用率与五类计数）与全部站点项（站点、结论、原因、耗时；来自 `site_probe_run_items`），支持主机搜索、结论筛选（全部/正常/站点异常/探测失败）与本地分页，生效筛选有回显与清除；已移出当前站点清单的站点仍按快照显示并标注；可打开既有轮次详情弹窗；空筛选结果提供清除入口；无运行项快照的历史轮次显示明确空态。
- AC-06 [MUST] Given 分析图表处于加载完成状态，When 在“可用率趋势”与“结论构成”之间切换，Then 折线图（0–100% 固定纵轴、不截断、不跨缺失点连线、不平滑造峰）与堆叠柱图（正常/疑似停止解析/解析异常/无法访问/探测失败五类，固定语义色与可区分的纹理/标签）共享同一时间范围、触发筛选与数据点；图例开关真实改变系列显示且只有一个状态源；tooltip 显示时间、粒度、可用率或计数与样本量；图表提供文字摘要与“数据表”切换，Canvas 信息不只靠颜色或鼠标悬停。
- AC-07 [MUST] Given 无符合条件的轮次、范围内轮次均无完成样本（五类计数合计为 0）、加载中或接口失败，When 分析页渲染，Then 分别显示明确空态（说明排除的轮次类型与可执行的下一步，如切换 30 天、前往站点清单开启定时）、无完成样本提示（默认不绘制趋势图，轮次列表仍可见计数、可用率 `—`，仍可切换数据表查看计数）、加载骨架、错误提示与重试并保留旧数据；接口参数非法返回 `400`，不存在或不符合口径的 `sites` 请求返回 `404`；不画假趋势。
- AC-08 [MUST] Given 新增 ECharts 依赖与分析页签，When 执行前端构建与运行，Then ECharts 按需引入（仅注册折线 `LineChart`、柱状 `BarChart`、网格 `GridComponent`、tooltip `TooltipComponent`、无障碍 `AriaComponent` 与 Canvas 渲染器 `CanvasRenderer`；不注册全量包）且分析面板与图表组件位于懒加载异步 chunk，入口 JS 满足现有预算（≤450 kB min / ≤140 kB gzip）；图表响应 `ResizeObserver` 尺寸变化、主题切换与 `prefers-reduced-motion`，隐藏或卸载时释放实例与监听；1440/1280/1024/768/390 无页面横向溢出，卡片内宽表在自身容器内横向滚动，不裁切筛选控件与分页。
- AC-09 [MUST] Given `/probes` 现有页签机制，When 新增“历史分析”页签，Then 页签顺序为“站点清单 / 拨测记录 / 历史分析 / 出口配置”，沿用 roving tabindex 与方向键/Home/End 切换；`?tab=analytics` 可深链、刷新与独立部署可用，`localStorage` 键 `cf-site-probes-tab` 记住偏好，既有 `tab=runs`/`tab=egress` 与默认省略站点清单参数的行为不变；分析子参数只由分析面板读写并保留其他查询参数，非法值回退默认并规范化。
- AC-10 [MUST] Given 实现完成，When 交付，Then 新增后端单测/契约测试（口径过滤、计数与可用率、空分母、桶宽与时区、runs 排序分页与边界收敛、sites 字段与 `404`/`400`）、前端 `probe` 浏览器组新增分析页覆盖并通过、`tools/verify.ps1` 全量通过；真实常驻实例加载新构建完成只读走查（不触发真实拨测，不改绑定/口令模式）；同步 SITE_PROBE_DESIGN、API_CONTRACT、FEATURES、USAGE、DECISIONS、frontend/README 与本记录。

### 设计说明

- 设计文档/ADR：本记录作为本次变更的设计说明正本；长期有效的行为已同步回写 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md) 与 [frontend/README.md](../frontend/README.md)，不另建独立 ADR。
- 复用原语与参考实现：页签壳与键盘切换沿用 [SiteProbesPage.tsx](../frontend/src/pages/SiteProbesPage.tsx) 与 [siteProbeTabs.ts](../frontend/src/shared/siteProbeTabs.ts)；轮次列表参考 [SiteProbeRunsPanel.tsx](../frontend/src/components/site-probes/SiteProbeRunsPanel.tsx) 的紧凑表格、加载/空/错状态与 `TableFooter`/`TablePagination`；站点明细与逐项状态参考 [SiteProbeRunDetailDialog.tsx](../frontend/src/components/site-probes/SiteProbeRunDetailDialog.tsx) 的紧凑表格与筛选/搜索组织方式；结论胶囊复用 `SiteProbeStatusBadge`；轮次详情复用既有 `SiteProbeRunDetailDialog` 弹窗；不新造近似表格或一次性状态色。

#### 口径与统计范围

- 纳入轮次：`trigger` 为 `scheduled` 或 `manual`、`scope='all'`、`retry_of=''`、`lane='batch'`、`status='done'`，开始时间位于所选窗口。定时轮次天然是全量批量；“立即拨测全部启用”的手动全量轮次同样纳入，可用触发筛选只看定时或手动。
- 排除轮次：单站轮次、仅所选站点轮次、`hosts` 一次性主机轮次、重试轮次、取消/中断/失败轮次与活动轮次。页面说明“仅统计已完成的全量批量轮次；取消/中断/重试/所选站点/单站轮次请在拨测记录查看”，不静默过滤不留痕。
- 指标：正常为 `ok`；站点异常为 `suspected_suspended`、`dns_error`、`web_unreachable`；探测失败为 `probe_error`（单独计数，但与其他非正常结论一起计入可用率分母）；`completed` 为五类计数之和，`total` 为轮次目标数（正常应与 `completed` 一致，若历史数据不一致仍以计数之和为完成样本并在 tooltip 显示完成/总数）。
- 可用率：`availability = ok / completed`（完成样本包含五类计数，所有非正常结论均计入分母），为 0–1 小数（接口保留 4 位小数，前端显示为保留 1 位小数的百分比）；`completed` 为 0 返回 `null`。逐轮模式每轮一个点；桶模式与区间汇总按站点观测合计计算（Σok/Σcompleted），不按轮次比例平均。
- 数据取自 `site_probe_runs` 的 `total`、`counts_json`、`trigger`、`started_at`、`finished_at`、`elapsed_ms`，站点明细取自 `site_probe_run_items` 的 `host`、`site_id`、`status`、`verdict`、`result_json`（按运行项状态提取 `verdict`、`reasons` 与 `elapsed_ms`；顶层 `elapsed_ms` 缺失时按阶段耗时求和；不返回完整结果与代理等敏感字段）。

#### 机制图

```mermaid
flowchart LR
    UI["历史分析页签<br>范围与触发筛选"] -->|"availability / runs"| API["分析路由<br>/api/v1/site-probes/analytics"]
    UI -->|"选中轮次站点明细"| API
    API --> PURE["analytics 聚合<br>口径过滤 / 可用率 / 时间桶"]
    PURE --> RUNS[("site_probe_runs<br>total + counts_json")]
    PURE --> ITEMS[("site_probe_run_items<br>逐项状态与结果快照")]
    PURE --> RESP["聚合响应<br>points / summary / items"]
    RESP --> UI
```

说明：可用率与轮次列表请求只读 `site_probe_runs` 并在内存中完成口径过滤、时间桶与可用率计算；只有选中具体轮次时才读取 `site_probe_run_items` 生成站点明细。所有接口只读，不触发探测或写入。

#### 页面结构与主链路

- 入口：`/probes` 页签栏新增第 3 项“历史分析”，位于“拨测记录”与“出口配置”之间（四页签顺序：站点清单 / 拨测记录 / 历史分析 / 出口配置）；`?tab=analytics` 为深链；页面内部不再增加顶层导航。
- 顶部控制条：时间范围（字段标签“时间范围”，分段按钮：`24 小时` 默认 / `7 天` / `30 天`）与触发筛选（字段标签“触发来源”，`全部` 默认 / `仅定时` / `仅手动` 下拉）各自使用标准 `.field` 字段组，移除控件行字段组的底部外边距，分段控件/下拉/刷新按钮统一 `min-height: 34px`，行内 `align-items: flex-end` 使标签与控件同顶同高对齐，右侧显示数据截至时间与“刷新”按钮。历史数据不自动轮询、不提供暂停；切换页签返回或点击刷新重新请求；刷新时同时刷新已选轮次的站点明细。范围或触发变化时清除已选轮次（`run`），不保留失效选中。
- 摘要区：3 张小指标卡，复用现有 `.site-probe-metric` 风格与语义：`区间可用率`（`summary.availability`，副文案为完成样本数与 `正常/完成样本`）、`有效轮次`（`summary.valid_run_count / summary.run_count`，副文案说明无完成样本轮次不计入）、`最新轮次可用率`（`summary.latest_availability`，副文案为最新轮次本地时间）；无数据或完成样本为 0 显示 `—`，不显示 0%。
- 图表卡片：标题“总体站点可用率”，图注直接可见口径：“可用率 = 正常 ÷ 完成样本（含站点异常与探测失败）；仅统计已完成的全量批量轮次”。卡片头右侧为视图切换（`可用率趋势` 默认 / `结论构成` / `数据表`）。图注行显示当前粒度、触发、统计窗口、单位与保留天数；下方为 ECharts 图表区域（高度桌面 300 px、窄屏约 240 px）或数据表。图例/提示与空/错/加载状态在同一卡片内；无完成样本时默认不渲染图表，显示说明并可切到数据表看计数；若部分点 `availability` 为 `null`，折线在该点断开，不补零连线。
- 轮次明细卡片：“每次拨测”。默认视图为轮次列表（紧凑表格，列：开始时间、触发、状态、可用率、正常、站点异常、探测失败、操作“查看站点”），分页默认 20 条（10/20/50/100），最新在前；每行可点击或按“查看站点”进入该轮站点明细（写 `run`）。选中轮次后同一卡片切换为站点明细视图，顶部提供“返回轮次列表”、轮次时间与摘要（可用率、正常/完成样本、样本量（完成/目标）、耗时与五类计数）、“查看完整轮次详情”；明细表列为站点、结论、原因、耗时，支持主机搜索与结论筛选（全部结论/正常/站点异常/探测失败，锚定气泡单选菜单）与本地分页默认 50 条（50/100/200）；生效筛选显示共享 `ActiveFilterBar` chip 与“筛选后 x / 全部 y”，空筛选结果提供清除；已移出站点清单的站点点缀“已移出清单”标签；原因取 `reasons[].message` 摘要并保留完整值 `title`；未完成项（历史异常数据）显示状态与原因；历史轮次无运行项时显示“本轮没有站点明细”空态。
- URL 约定：`tab=analytics` 继续由页面页签框架管理；分析面板用 `replace` 读写 `range`（`24h|7d|30d`）、`trigger`（`all|scheduled|manual`）、`run`（选中轮次 id）。默认值（`24h`/`all`/无选中）不出现在 URL；非法 `range`/`trigger` 回退默认并规范化（保留 `run` 原值，返回 `404` 时由明细空态提示）；切换页签时保留其他参数不影响其它页签。若 URL 的 `run` 在当前范围/触发下已不在窗口内，明细加载后会回到轮次列表并清除 `run`。
- 主链路：进入页签 → 默认请求当前范围与触发的可用率点、摘要与轮次第一页 → 图表与摘要渲染，轮次表默认显示最新轮次列表 → 用户点击逐轮图点或轮次行 → 读取该轮站点明细并切换卡片（写 `run`）→ 在明细中筛选/搜索/分页 → 点击“查看完整轮次详情”打开既有弹窗，或返回列表/切换范围。数据为空时给出“查看 30 天”或“前往站点清单”的可达动作；请求失败保留旧数据并提供重试。
- 失败的兜底：图表组件懒加载失败或渲染异常时，在图表卡片内显示错误与“重试/刷新页面”提示，不影响轮次列表与站点明细；后端分析接口失败不会改变任何拨测状态。

#### 图表设计（ECharts）

- 技术选型：项目此前无图表库，按需求采用 ECharts 6（`echarts@^6.1.0`）；使用 `echarts/core` 按需注册 `LineChart`、`BarChart`、`GridComponent`、`TooltipComponent`、`AriaComponent`、`CanvasRenderer`，不引入全量包，也不注册 `LegendComponent`（堆叠柱图例由面板中的真实按钮实现）。分析面板（`SiteProbeAnalyticsPanel`）与图表组件（`SiteProbeAnalyticsChart`）通过动态 `import()`/`React.lazy` 进入独立异步 chunk，首屏入口不加载 ECharts，现有入口体积门禁（≤450 kB min / ≤140 kB gzip）保持通过；构建实测见“验证记录”。
- 主题与颜色：从 `document.documentElement` 的 CSS 变量读取语义色（文字 `--ink`/`--muted`、网格 `--line`、背景 `--surface`、强调 `--accent`/`--accent-strong`；正常 `--success`、疑似停止解析 `--danger`、解析异常 `--warning`、无法访问 `--accent`、探测失败 `--muted`），监听 `data-theme`/`class`/`style` 变化后重建 option；`prefers-reduced-motion` 时关闭动画；堆叠柱同时启用纹理（decal）与图例文字编码，避免只靠颜色区分。
- 可用率趋势（默认视图）：`xAxis.type='time'`（本地时区标签，按范围缩放格式：24 小时用 `HH:mm`，7 天用 `MM-DD HH:mm`，30 天用 `MM-DD`，最后一个标签留出右侧空间）；`yAxis` 固定 `0–100`、刻度 `0/25/50/75/100`，轴标签带 `%`；单一系列折线（不平滑、`connectNulls:false`、缺失点为 `null` 不画点），逐轮模式点可点击（`cursor: pointer`，事件读取 `run_id` 选中轮次）；桶模式不显示点、不响应选中。tooltip 显示本地时间、逐轮时的触发/轮次 ID 或桶内 `run_count`、可用率与 `正常/完成样本`、五类计数（站点异常细分与探测失败）、样本量与粒度说明。单点仍显示点；无有效点显示空态/无样本说明而非空坐标轴。
- 结论构成（切换视图）：与趋势共用时间轴与数据点，`xAxis.type='time'`，五段堆叠柱（正常/疑似停止解析/解析异常/无法访问/探测失败），纵轴为整数站点数（单位“站点数”，基线 0 不截断）；面板图例为真实按钮（`aria-pressed`、`data-analytics-legend`、支持键盘操作），状态由面板单一 `hiddenSeries` 维护并传给图表，隐藏全部系列时显示说明；tooltip 显示该轮或桶的各结论计数与合计/目标；柱宽设最大宽度（逐轮 18px、桶 12px）。聚合模式下标题/图注注明“每 N 分钟/小时聚合”。
- 数据表替代：图表卡片提供“数据表”切换，渲染可滚动紧凑表格（开始时间及结束时刻、粒度/轮次、可用率、正常、疑似停止解析、解析异常、无法访问、探测失败、样本量（完成/目标）），同一数据源、同一口径；图表容器 `role="img"` 配 `aria-label` 摘要，ECharts `aria.enabled=true`；图表下方始终提供文字摘要句。
- 交互与状态：图表组件用 `ResizeObserver` 跟随卡片宽度变化并显式 `resize`；宽度/高度为 0 或元素已断开不测量；卸载时 `dispose` 并断开观察器、主题监听与 reduced-motion 监听；`setOption` 使用 `{ notMerge: true }` 清理切换视图后的残留坐标轴/系列；空数据、单点、加载、失败分别有明确表现，不把缺失点画成 0。

#### 接口契约（已实现，正本见 API_CONTRACT.md）

新增路由统一前缀 `/api/v1/site-probes`，沿用鉴权与响应模型；[API_CONTRACT.md](../API_CONTRACT.md) 与本记录保持一致。

- `GET /api/v1/site-probes/analytics/availability`
  - 查询参数：`range`（`24h` 默认 / `7d` / `30d`，非法 `400`）；`trigger`（`all` 默认 / `scheduled` / `manual`，非法 `400`）；`tz_offset_minutes`（整数，范围 `-720` 到 `840`，默认取服务本地时区偏移，非整数字符串或越界 `400`，空白视为省略）。
  - 响应 `SiteProbeAnalyticsResponse`：`range`、`trigger`、`window_start`、`window_end`、`generated_at`、`timezone_offset_minutes`、`granularity`（`run` 或 `bucket`）、`bucket_seconds`（逐轮为 `0`）、`retention_days`（`30`）、`points: SiteProbeAnalyticsPoint[]`、`summary: SiteProbeAnalyticsSummary`。
  - `SiteProbeAnalyticsPoint`：`start`、`end`（UTC ISO；逐轮为轮次开始/结束时间，桶模式为桶起止）、`run_id`（仅逐轮非空）、`trigger`（仅逐轮为 `manual` 或 `scheduled`，桶模式为空串）、`run_count`（逐轮为 1）、`total`、`completed`、`counts: VerdictCounts`、`site_abnormal`、`availability: float | null`（0–1，4 位小数）。
  - `SiteProbeAnalyticsSummary`：`run_count`、`valid_run_count`（`completed > 0` 的轮次数）、`total`、`completed`、`counts`、`site_abnormal`、`availability`、`latest_run_id`、`latest_run_at`、`latest_availability`（无轮次或 `completed=0` 时 `latest_run_id`/`latest_run_at` 为空串、可用率为 `null`）。
- `GET /api/v1/site-probes/analytics/runs`
  - 查询参数：`range`、`trigger` 同前；`limit` 默认 20、范围 1–100（越界收敛）；`offset` 默认 0、负数按 0。
  - 响应 `SiteProbeAnalyticsRunListResponse`：`items: SiteProbeAnalyticsRunItem[]`（按 `started_at` 倒序，同时间按 `run_id` 倒序）、`total`、`limit`、`offset`、`window_start`、`window_end`。
  - `SiteProbeAnalyticsRunItem`：`run_id`、`trigger`、`started_at`、`finished_at`、`elapsed_ms`、`total`、`completed`、`counts`、`site_abnormal`、`availability`。
- `GET /api/v1/site-probes/analytics/runs/{run_id}/sites`
  - 路径参数 `run_id`；仅接受符合分析口径的轮次，否则 `404`（不存在或不符合口径统一返回 404，错误信息说明轮次不存在或不在分析口径内）。
  - 响应 `SiteProbeAnalyticsRunSitesResponse`：`run: SiteProbeAnalyticsRunItem`、`items: SiteProbeAnalyticsSiteItem[]`（按 `position` 升序，数量上限沿用单轮 2000 项）。
  - `SiteProbeAnalyticsSiteItem`：`site_id: integer | null`、`host`、`in_sites: boolean`（当前站点清单是否存在）、`status`（`RunItemStatus`）、`verdict`（未完成时为空串）、`reasons: ReasonView[]`、`elapsed_ms`（无结果时为 0）。
- 错误：沿用统一错误结构与字符串 `detail`，中文提示与现有拨测接口风格一致；分析接口不写审计、不写数据库。

#### 数据读取、索引与性能

- 索引：在 `webui/backend/db.py` 初始化处新增 `CREATE INDEX IF NOT EXISTS idx_site_probe_runs_started_at ON site_probe_runs(started_at)`；既有 `site_probe_run_items` 的 `UNIQUE(run_id, position)` 索引已覆盖按轮次读取站点明细。仅新增索引，无表结构变更与数据迁移，旧库启动即可用。
- 查询实现：新增领域模块 `webui/backend/site_probes/analytics.py`（参数解析、口径过滤、计数汇总、可用率、时间桶与站点明细组装）；`db.list_site_probe_analytics_run_rows` 只读查询窗口内口径轮次；`manager.py` 暴露 `analytics_availability`/`analytics_runs`/`analytics_run_sites`；路由只做参数解析与响应映射，遵守模块边界。查询步骤：按窗口与口径过滤 `site_probe_runs`；解析 `counts_json`；判定 `R` 是否超过 240；逐轮直接输出，桶模式在 Python 中按 `tz_offset_minutes` 对齐桶界累加；`runs` 在聚合结果上按排序分页（不重复按不同排序查库）；`sites` 先校验轮次符合口径，再按 `run_id` 查询 `site_probe_run_items` 并读取当前站点主机集合计算 `in_sites`。
- 性能与规模：5 分钟定时间隔、30 天约 8640 个轮次，`site_probe_runs` 聚合查询轻量；`availability` 与 `runs` 不扫描 `site_probe_run_items`；`sites` 只在选中单个轮次时读取最多 2000 项并解析结果 JSON。实现后本机临时库 8641 轮次/2000 项的实测见 Oracle 质量目标；若未来延长保留期或查询耗时超过目标，再评估按轮次/按日预聚合表（列为后续阶段）。

#### 前端组件与状态归属

- 新增 `webui/frontend/src/components/site-probes/SiteProbeAnalyticsPanel.tsx`（页签内容、状态、查询与 URL 同步、轮次列表与站点明细子组件）、`SiteProbeAnalyticsChart.tsx`（ECharts 封装，默认导出供动态 `import()` 懒加载）；新增 `webui/frontend/src/shared/siteProbeAnalytics.ts`（URL 状态、标签与格式化工具）；`api/hooks/siteProbes.ts` 新增 `useSiteProbeAnalytics`、`useSiteProbeAnalyticsRuns`、`useSiteProbeAnalyticsRunSites`；`types/api.ts` 补充分析类型；`SiteProbesPage.tsx` 接入第 4 个页签、懒加载面板与选中轮次详情弹窗；`siteProbeTabs.ts` 扩展页签类型与顺序；`styles/site-probes.css` 补充分析样式与 760/480 响应式规则并复用既有卡片/表格/状态胶囊/分页样式，不新增近似表格行为。
- 状态单一来源：时间范围、触发筛选与选中轮次由分析面板从 URL 读取并同步回 URL；图表、摘要、列表与明细共用同一份查询结果与选中状态，不各自保存副本；React Query 缓存键包含 `range`、`trigger`、`run_id`，切换筛选/分页使用 `placeholderData`（`keepPreviousData`）保留旧数据；请求失败显示错误与重试；选中轮次后只在需要时请求 `/sites`。图表图例显隐只保存在面板 `hiddenSeries` 并由按钮与图表共用。
- 无自动轮询，不提供无效的暂停控件；手动刷新按钮触发当前查询重新请求，数据截至时间来自响应 `generated_at`；图表与表格共用格式化工具（本地时间、百分比 `0.0%`、`—` 表示空值），避免各处显示口径不一致。

#### 关键决策与替代方案

| 决策 | 采用方案 | 替代方案与未采用理由 |
| --- | --- | --- |
| 统计范围 | 已完成的全量批量轮次（`lane=batch`、`scope=all`、`retry_of` 空、`status=done`），可切换触发来源 | 纳入所有轮次：部分选中/重试重复计数、未完成轮次低样本，会扭曲总体可用率；单站/所选/重试轮次保留在拨测记录 |
| 可用率分母 | `ok / completed`，完成样本包含正常、三类站点异常与探测失败，所有非正常结论均计入分母；探测失败仍单列 | 仅把站点侧异常计入分母：会让探测端/出口故障不拉低可用率；用户在 2026-12-30 验收时明确选择“所有非正常计入分母”，因此调整契约、测试与文案 |
| 聚合方式 | 不超过 240 轮逐轮返回；超过时按标准时间桶聚合，按站点观测汇总 | 每轮比率简单平均会忽略样本量；全量逐轮返回在 30 天/5 分钟间隔下点数与渲染不可控；桶内按站点观测汇总更贴近总体可用率 |
| 图表选型 | ECharts 按需注册 + 懒加载；折线为主视图，堆叠柱为切换视图 | Chart.js/Recharts 对多系列、时间轴与后续扩展（如多轴、缩放）支持较弱；用户已偏好 ECharts；全量引入会超出首屏预算 |
| 站点明细形态 | 轮次列表与选中轮的站点表格（筛选、搜索、分页），复用项目表格原语 | 站点×轮次热力图矩阵在 2000 站×数百轮下渲染重、可读性差且难以搜索；首期用轮次选择 + 明细表，矩阵列为后续 |
| 页面落点 | `/probes` 新增“历史分析”页签；单站详情趋势图列为后续 | 单独侧栏入口会分散拨测模块的并列视图；在站点清单/记录页内嵌图表会让主任务更复杂 |
| 数据源 | 轮次计数用 `site_probe_runs`，站点明细用 `site_probe_run_items` | 使用 `site_probe_results`：不保留已删除站点且与轮次项口径可能不一致；直接扫描 `run_items` 做趋势：行数巨大且无必要 |

#### 口径说明与验收关注点

- 可用率分母已由用户 2026-12-30 明确确认：采用“所有非正常计入分母”，即 `ok / completed`，完成样本包含正常、疑似停止解析、解析异常、无法访问与探测失败；探测失败仍单独计数，`completed=0` 才返回 `null`。仅探测失败的历史轮次可用率为 `0.0%` 并属于有效轮次（`valid_run_count` 计入），不再显示“无有效样本”。
- 用户 2026-12-30 同时指出顶部筛选行横向不对齐：时间范围分段按钮缺少字段标签，且 `.field` 的底部外边距使触发下拉高于分段控件 10px。修复为两个字段组均带可见字段标签（时间范围/触发来源）、清除控件行底部外边距、统一控件最小高度为 34px 并以行底对齐；验收需量测两组标签与控件的 `top`/`height` 并截图复核。
- 时间范围预设与 30 天保留一致（24 小时/7 天/30 天，默认 24 小时）；不延长历史保留期。首期只做“历史分析”页签，单站趋势图与热力图矩阵列为后续阶段。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 后端分析与接口 | AC-01, AC-02, AC-03, AC-05, AC-07 | 契约先行更新 API_CONTRACT；新增 analytics 领域模块、响应模型、路由与索引；单测覆盖口径过滤、可用率/空分母、桶聚合与时区、分页边界、sites 字段与 400/404 | `tests/test_site_probe_analytics.py`、`webui/backend/**` | DONE |
| T-02 前端分析页签与列表明细 | AC-01, AC-04, AC-05, AC-07, AC-09 | 接入页签与 URL 同步、hooks/types、控制条、摘要、轮次列表与站点明细、复用状态胶囊与轮次详情弹窗；补充 `probe` 浏览器验收 | `webui/frontend/src/**`、`webui/frontend/tests/**` | DONE |
| T-03 ECharts 图表与包体 | AC-03, AC-06, AC-08 | 按需引入 ECharts 与懒加载封装；折线/堆叠柱/数据表/主题/响应式/空错状态；构建并记录入口与异步 chunk 体积，验证入口预算与 390/768/1440 | `webui/frontend/src/components/site-probes/SiteProbeAnalyticsChart.tsx`、构建输出 | DONE |
| T-04 文档与整体验证 | AC-10 | 同步设计/契约/功能/使用/决策/前端文档；运行 `tools/verify.ps1` 与 `probe` 浏览器组；真实常驻实例只读走查（不触发拨测）并截图 | 验证记录、常驻实例走查证据 | DONE |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户关注点；SITE_PROBE_DESIGN 结论口径 | `backend/site_probes/analytics.py`、`routers/site_probes.py`、`SiteProbeAnalyticsPanel.tsx` | `tests/test_site_probe_analytics.py`；browser `probe` 分析页默认视图 | 2026-12-30 | PASS |
| AC-02 | SITE_PROBE_DESIGN 判定口径与计数；用户确认“所有非正常计入分母” | `analytics.py` 可用率计算、`SiteProbeAnalyticsPanel`/图表 tooltip | 单测口径（含仅探测失败=0.0%、桶内探测失败计分母）/空分母；browser 完成样本文案、0.0% 轮次与无完成样本（五类均为 0） | 2026-12-30 | PASS |
| AC-03 | 本记录聚合口径；`web-chart-design` 时间轴规则 | `analytics.py` 桶聚合、`SiteProbeAnalyticsChart.tsx` | 单测 240 边界/桶界/时区；browser 粒度标注与点选、241 轮分桶 | 2026-12-30 | PASS |
| AC-04 | 本记录 URL 约定；现有页签 URL 机制；用户筛选行对齐反馈 | `SiteProbeAnalyticsPanel.tsx`、hooks、`siteProbeAnalytics.ts` | browser 范围/触发切换、URL 深化与回退、加载保留旧数据；1440/390 筛选标签与控件 `top/height` 几何对齐断言 | 2026-12-30 | PASS |
| AC-05 | 本记录页面结构；SITE_PROBE_DESIGN 轮次项 | `/analytics/runs/{run_id}/sites`、站点明细组件 | 单测 sites 顺序/字段/404；browser 选中轮次、筛选、搜索、分页、返回与详情弹窗；真实实例 910 项轮次与站点异常筛选 5 条、历史无运行项轮次空态 | 2026-12-30 | PASS |
| AC-06 | `web-chart-design` 图表可信度与可访问性 | `SiteProbeAnalyticsChart.tsx`、`SiteProbeAnalyticsPanel.tsx` | browser 折线/堆叠柱切换、图例开关、数据表、无假连线 | 2026-12-30 | PASS |
| AC-07 | 本记录错误与空态；现有空/错状态模式 | 路由参数校验、分析面板状态分支 | 单测 400/404；browser 空态、无完成样本、失败注入与重试 | 2026-12-30 | PASS |
| AC-08 | 现有 `check-bundle.mjs` 预算；前端 README 验收 | 懒加载面板/图表组件、`package.json` | 构建体积检查；browser 1440/1280/1024/768/390 无溢出与控制台零错误 | 2026-12-30 | PASS |
| AC-09 | SITE_PROBE_DESIGN 页签机制；frontend/README | `siteProbeTabs.ts`、`SiteProbesPage.tsx` | browser 页签键盘（sites→runs→analytics→egress）、URL、localStorage 与既有页签回归 | 2026-12-30 | PASS |
| AC-10 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、测试与验证记录 | `tools/verify.ps1` 全量、真实实例只读走查、用户 2026-12-30 验收确认 | 2026-12-30 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probe_analytics.py`（新增，uv 单测自动发现） | 行为/新增覆盖 | AC-01、AC-02、AC-03、AC-05、AC-07 | 7 个用例覆盖口径过滤、可用率与空分母、参数校验与 limit/offset 收敛、240 边界与桶宽选择、按站点观测权重的桶聚合与时区、runs 排序分页与筛选、sites 顺序/字段/脱敏/404；未修改既有拨测断言 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py`（扩展） | 测试夹具（新增 mock） | AC-01 至 AC-09 | `site_probe_state` 增加 `analytics_runs`/`analytics_failures`，新增 `site_probe_analytics_*` 夹具与 `/analytics` 路由拦截，支持 availability/runs/sites、逐轮/分桶、400/404 与失败注入；不访问真实 Cloudflare 或真实目标站点 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py`（扩展） | 行为/新增覆盖 | AC-01 至 AC-09 | 在既有 `probe` 组新增“历史分析”场景并扩展页签键盘断言，覆盖口径/图表/图例/数据表/轮次与站点明细/URL/空错/分页/视口及 1440/390 筛选标签与控件 `top/height` 对齐几何断言；既有直连出口提示断言增加等待接口返回后再校验，未放宽校验条件 |
| `webui/API_CONTRACT.md` 与契约测试 | 契约 | AC-10 / 契约先行 | 新增 3 个只读接口与模型/字段/错误码/口径说明，测试与契约一致 |

### 验证记录与变更

- 实际运行命令/结果/退出码（2026-12-30，本机 Windows；第二轮修改后）：
  - 后端单测：`uv run --locked python -X utf8 -m unittest tests.test_site_probe_analytics tests.test_site_probes -q` → 87 用例通过（analytics 7 + site_probes 80）；`uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1` → 381 用例全部通过（`ok=381 fail=0 error=0 skip=0`），退出码 0。analytics 7 个用例覆盖新口径：仅探测失败轮次 `availability=0.0` 且计入 `valid_run_count`、单轮与区间 `ok/completed`、桶内 21 轮 `probe_error` 计入分母的加权聚合、`completed=0` 空样本、参数 400 与 sites 404/脱敏。
  - 前端构建：`npm --prefix webui/frontend run build` → 通过，退出码 0；入口 JS 340.99 kB（gzip 104.14 kB，预算 450/140 kB 通过）；懒加载 `SiteProbeAnalyticsPanel-*.js` 33.67 kB（gzip 9.34 kB）、`SiteProbeAnalyticsChart-*.js` 526.77 kB（gzip 178.92 kB，Vite 对异步图表 chunk 提示超过 500 kB，入口与首屏不受影响）、`SiteProbesPage-*.js` 125.93 kB（gzip 33.24 kB）。
  - 浏览器验收：`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` → `BROWSER PASS`（50.11s，历史分析场景 7.81s；含 1440/390 筛选标签与控件 top/height 对齐断言、新口径数值、无完成样本、241 轮分桶、失败重试与多视口无横滚）；截图含 `site_probes_analytics_1440.png`、`site_probes_analytics_composition_1440.png`、`site_probes_analytics_run_detail_1440.png` 与 `site_probes_analytics_390.png`，退出码 0。
  - 全量门禁：最终版运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -Jobs 1` → `VERIFY PASS`（122.31s，9/9 步骤通过：backend-unittest 10.72s、backend-compile/ruff/pyright 通过、frontend-build、api-smoke、live-service 端口 8600 最新且 117 个 METHOD/path 一致、visual-accept 94.36s 全部组通过、whitespace-tracked），退出码 0。并行执行的高负载轮次中既有 `tests.test_zone_list_removal_tasks`/`tests.test_zone_directory`/`tests.test_zones_api` 时序断言偶发 1–2 个失败（均与本变更无关，单独或串行重跑通过）；该并行不稳定为既有测试问题，本次未修改这些测试或放宽门禁。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Restart -Port 8600` 保持 `127.0.0.1`、原配置与无口令模式（PID 17184），`serve-webui.ps1 -Status -RequireFresh -Port 8600` 退出码 0。只读走查时真实库存在 1 个 24 小时内的定时批量轮次 `sp-08120561e68ccb17`（12/30 11:25，`total=910`，905 正常、5 无法访问、0 探测失败）与 2 个 12/24 的历史轮次（各 `probe_error=50`）：`/probes?tab=analytics` 区间可用率 99.5%、正常 905 / 完成样本 910、有效轮次 1/1、最新 99.5%，趋势图渲染该单点；点击“查看站点”后明细加载 910 项，按结论筛选“站点异常”得到 5 个主机（`instrumentoutletpro.com`、`instrumentsupplyco.com`、`recordloversusa.com`、`luxurylubeandtoys.com`、`velvetpleasureco.com`），筛选条显示“筛选后 5 / 全部 910”；`range=30d` 显示 3 轮、区间可用率 89.6%（正常 905 / 完成样本 1010）、有效轮次 3/3、最新 99.5%，两条历史仅探测失败轮次显示 `0.0%` 并进入趋势图；1440 下标签 `top=296.8`、分段/下拉/刷新 `top=317.8` 且高度均 34px，390 下标签 `top=390.3`、分段/下拉 `top=411.4` 且高度 34px，无页面横向溢出（`scrollWidth - innerWidth = -15`），控制台零错误；仅发起 GET/页面静态资源请求，未触发拨测、未修改服务绑定或认证模式。证据截图：`live-24h-trend-1440.png`、`live-24h-run-detail-abnormal-1440.png`、`live-30d-1440.png`、`live-24h-390.png`（真实实例）及 `site_probes_analytics_1440.png`、`site_probes_analytics_composition_1440.png`、`site_probes_analytics_run_detail_1440.png`、`site_probes_analytics_390.png`（夹具），均由本次走查/`browser_accept.py --only probe` 采集到临时证据目录。
  - 性能基准（新口径）：临时 SQLite 写入 8641 个 30 天轮次与 1 个 2000 项轮次；`analytics.availability(30d)` 107.38 ms（`bucket_seconds=21600`、121 点、`summary.availability=0.9389`），`analytics.runs(limit=20)` 81.62 ms，`analytics.run_sites` 15.02 ms。
- 未运行项与原因：本次走查未发起真实 Cloudflare 账号写入、真实目标站点拨测或真实账户操作（只读分析接口，边界禁止未经授权写入）；Linux systemd 守护与移动触屏/读屏实机未验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本轮按 2026-12-30 用户验收反馈完成两项修改：其一，可用率口径由设计阶段推荐的“排除 `probe_error`”改为用户选择的“所有非正常计入分母”，即 `ok / completed`，`completed` 为 0 才为 `null`；`probe_error` 仍单列，仅探测失败轮次由无样本改为 `0.0%` 有效轮次；同步更新 API_CONTRACT、SITE_PROBE_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README、后端/夹具/浏览器测试与模板文案。其二，修复筛选控件行横向不对齐：时间范围补可见字段标签“时间范围”、两个字段组去掉全局 `.field` 底部外边距、分段/下拉/刷新统一 34px 最小高度并底部对齐，并新增 1440/390 top/height 几何断言；旧首版截图与旧口径“无有效样本”证据已失效并被本轮证据替代。补充无运行项历史轮次的空态、无完成样本不绘图可切数据表、`runs` 响应含 `limit`/`offset`/`window_*`、以及性能实测；既有功能文档与历史规格不追溯改写。
- 反向检查：除本次 `webui/specs/site-probe-analytics.md`、`webui/API_CONTRACT.md`、设计/功能/使用/决策/前端文档与上述实现/测试文件外，未改动探测执行、调度、判定、既有接口行为或无关模块；`webui/frontend/prototype/` 下既有未跟踪原型文件保持未触碰。
