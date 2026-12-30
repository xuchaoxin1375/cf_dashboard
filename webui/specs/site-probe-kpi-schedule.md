## site-probe-kpi-schedule 拨测概览定时控制与倒计时

### 状态

- 状态：VERIFIED（2026-12-30 用户界面验收通过）
- 日期：2026-12-30
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览区的排版与定时控制入口，复用既有 `PUT /api/v1/site-probes/settings`、`settings.next_run_at` 与 `overview.latest_run`；不改后端接口、数据库、调度状态机、KPI 实时派生、轮次与存储。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)、[specs/site-probe-kpi-filter-cards.md](site-probe-kpi-filter-cards.md)

### 范围与目标

- 目标：优化拨测页面 KPI 板块排版，修正第一行左右失衡（原左侧为空、右侧仅定时文本与主按钮），把自动拨测启用状态以开关直接暴露，并将“立即拨测全部启用”并入自动拨测卡片、与“每 X 分钟”紧邻同排（窄屏整组换行，按钮不单独占一行），按状态展示上一次拨测时间与距离下一次拨测的倒计时。
- 用户/角色：在 `/probes` 站点清单查看健康分布、切换自动拨测与等待下一次定时轮次的操作人员。
- 成功结果：
  - 概览顶行为整行自动拨测卡片：首行左侧为自动拨测标题、开关、状态胶囊与活动实时徽标（如有），右侧紧邻排列当前间隔“每 X 分钟”与“立即拨测全部启用”主按钮；次行左右分列上次拨测与下次倒计时；1280/1440 左右布局均衡，390/320 下间隔与按钮仍同排且不单独占行，页面无横向溢出。
  - 开关直接切换 `schedule_enabled`：保存中禁用并防重入，成功即时反映状态、间隔与下次时间，失败保留原状态并在卡片内就地提示与“重试”，同时给出短暂通知。
  - 拨测关闭时“上次拨测”仍显示最近终态轮次时间与触发来源，“下次拨测”显示未开启与“开启后立即到期”；开启时“下次拨测”显示服务端 `next_run_at` 与每秒刷新的 `HH:MM:SS` 倒计时，到期后显示“即将开始”并触发一次概览刷新以衔接活动轮次或顺延时间。
  - 10 张 KPI 卡片（≤480px 两列均衡展示）、实时同步徽标、结论筛选、底部配置摘要与最近轮次摘要保持既有语义与布局。
- 包含：
  - 新增 `SiteProbeScheduleCard` 子组件（开关、状态、间隔、立即拨测按钮插槽、实时徽标插槽、上次拨测、下次拨测与倒计时、保存错误与重试）及概览顶行布局调整。
  - 在 `shared/siteProbes.ts` 增加倒计时状态与 `HH:MM:SS` 格式化纯函数。
  - 概览切换开关复用完整设置载荷与 `useUpdateSiteProbeSettings`，成功后更新概览缓存并失效查询；失败就地提示与重试。
  - 到期客户端定时触发一次概览刷新（与既有活动轮次 1 秒轮询互补）；倒计时独立 1 秒计时，避免整页每秒重渲染。
  - 调整 `probe` 浏览器验收的概览断言，补充开关成功/关闭/失败重试、倒计时递减、到期状态、上次拨测与 1280/1440/390/320 “每 X 分钟 + 立即拨测”同排布局断言；更新 mock fixture 的 `next_run_at` 与失败注入。
  - 同步更新设计、功能、使用、决策、前端文档与变更记录。
- 不包含：
  - 修改后端接口、数据库、调度器、定时语义或历史数据；不新增服务端时钟同步接口。
  - 在概览卡片内直接编辑定时间隔（仍由“拨测设置”弹窗维护，卡片显示当前间隔）。
  - 改写 10 张 KPI 卡片集合、实时派生、筛选、排序、导出、详情弹窗或 9 张可筛选卡片行为。
  - 改动并行中的 5xx 补查变更文件或未跟踪原型 `webui/frontend/prototype/site-probes-redesign.html`。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单；1024/768/390/320、深色主题不溢出；现代浏览器；1280/1440 桌面主对比。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 自动拨测开关唯一数据源仍为 `settings.schedule_enabled`，保存走既有 `PUT /api/v1/site-probes/settings` 完整载荷（保留 `schedule_interval_minutes`、`egress_mode`、`doh_provider`、`probe_mode`、`ok_standard`、`single_probe_concurrency`、`probe_concurrency`），不从客户端状态伪造终态。
  - “上次拨测”取 `overview.latest_run.finished_at || started_at`；无终态轮次时显示“尚未拨测”，活动轮次进行中且无终态时显示本轮开始时间与“本轮进行中”，触发来源与轮次状态写在可见副文案或 `title`；不改变 `latest_run` 只含终态/中断/取消/失败轮次的口径。
  - “下次拨测”取 `settings.next_run_at`：仅在 `schedule_enabled=true` 时显示；`next_run_at <= 当前时间`（含服务端把到期时间钳到当前时间）显示“即将开始”，否则显示绝对本地时间与 `HH:MM:SS` 倒计时；关闭时显示“未开启”与“开启后立即到期”，不渲染倒计时。
  - 活动批量/单站实时徽标仍位于概览卡片内、KPI 派生与“本轮结果”语义不变；`overview.latest_run` 仍为最近终态轮次摘要。
  - 开关保存中禁用开关与重试；失败不改变已生效状态并在卡片内 `role="alert"` 展示错误与“重试”；成功后清除错误并 `onNotify` 短暂提示。
- 错误与恢复：切换失败就地显示服务端错误文本，可点击“重试”按同一目标状态重新提交；查询失败沿用既有顶部“刷新列表失败，显示上次结果”提示与重试，不清空概览与倒计时。
- 质量目标：1280/1440 下 10 张 KPI 卡片保持单行，概览卡片左右留白均衡；“每 X 分钟”与“立即拨测”在主按钮组内恒同排且间距约 8px、窄屏整组换行不拆开；1024/768/390/320 无页面级横向滚动（390 下 KPI 卡片两列、5 行）；倒计时每秒仅重渲染独立子组件且 `prefers-reduced-motion` 无额外动画；深色主题颜色可读。
- Oracle：用户 2026-12-30 反馈“优化 KPI 板块排版、修正第一行左右协调性、暴露自动拨测开关、按状态提供上次拨测时间与下次倒计时”及补充“立即拨测按钮不要单独出来，放到‘每 x 分钟’旁边，窄屏不要让按钮单独占一行”；[API_CONTRACT.md](../API_CONTRACT.md)“`next_run_at`：关闭时为空，开启后若从未有定时轮次或已超过间隔为当前时间，否则为上次定时开始时间加间隔”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“定时调度”“站点清单页签”；本记录不新增接口字段。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单加载完成，When 1440/1280/1024/768/390/320 渲染概览区，Then 概览顶行自动拨测卡片铺满概览内宽（左右边距各约 13px），“立即拨测全部启用”按钮位于卡片内并紧邻“每 X 分钟”右侧同排（间距约 8px、垂直居中）；390/320 下按钮组整体换行时不拆开、按钮不单独占一行；10 张 KPI 卡片在 1280/1440 单行、≤480px 两列均衡，且各视口页面无横向溢出。
- AC-02 [MUST] Given 自动拨测初始关闭或开启，When 用户点击概览自动拨测开关，Then 开关以当前全部设置字段提交 `PUT /api/v1/site-probes/settings` 仅修改 `schedule_enabled`；处理期间开关禁用并防重入；成功后状态胶囊、间隔、开关勾选、下次拨测与倒计时同步更新并提示成功；再次点击恢复关闭并移除倒计时；在“拨测设置”弹窗修改的间隔/开关同样回显于卡片且不破坏“每 X 分钟 + 立即拨测”同排。
- AC-03 [MUST] Given 切换请求失败，When 开关保存返回错误，Then 已生效勾选与状态不变，卡片内出现 `role="alert"` 错误文本与“重试”按钮；点击“重试”按同一目标状态提交，成功后清除错误并生效。
- AC-04 [MUST] Given 概览存在或不存在终态轮次与 `next_run_at`，When 自动拨测关闭/开启/到期，Then：关闭时“上次拨测”显示最近终态轮次本地时间与触发来源或“尚未拨测”且“下次拨测”显示未开启与“开启后立即到期”；开启且未到期时显示下次绝对时间与每秒递减的 `HH:MM:SS` 倒计时；`next_run_at <= 当前时间` 时显示“即将开始”并触发概览刷新；活动轮次实时徽标与 KPI 实时口径不回归。
- AC-05 [MUST] Given 实现、测试与文档更新，When 交付，Then 前端构建与 `probe` 浏览器组通过，相称后端/冒烟/全量门禁结果与并行改动状态如实记录；设计/功能/使用/决策/前端 README 与变更规格同步；真实常驻实例加载新构建并完成 `/probes` 只读走查与截图。

### 设计说明

- 设计文档/ADR：沿用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“站点清单页签”摘要区与 admin-console-design 概览/动作层级原则；不新增 ADR。
- 关键决策与替代方案：
  - 采用“整行自动拨测卡片”而不是卡片 + 外部右侧按钮：卡片首行左侧为开关/状态/活动徽标，右侧以不拆分的动作组收拢“每 X 分钟 + 立即拨测全部启用”，次行左右分列上次/下次；解决首行左右失衡，也避免窄屏主按钮独占一行。此前替代方案“卡片左 + 外部按钮右”在 390 下主按钮独占一行，已按用户反馈替换。
  - 开关直接保存而不跳转弹窗：单布尔切换高频且与弹窗同一 PUT 契约；间隔仍由“拨测设置”维护，不堆叠表单。
  - 倒计时基于服务端 `next_run_at` 的本地时间差，每秒在独立子组件刷新；到期由页面 effect 安排一次 `refetch` 获取活动轮次或服务端顺延后的新时间，不改全局轮询。
  - 上次拨测复用 `latest_run`（最近终态轮次）而非新接口字段；活动中的本轮由实时徽标承担，不扩大 API 契约。
- 失败与回滚：前端纯 UI 与展示逻辑改动；开关失败不写本地状态、重试走同一接口。回滚只需恢复原概览顶行结构与 CSS，无数据迁移。
- 复用与新增：复用既有 `.switch` 视觉、`.site-probe-overview` 面板、`.site-probe-metric` 10 张 KPI 卡、`.site-probe-live-badge`、`.site-probe-status-lines`、`useUpdateSiteProbeSettings` 与 `formatSiteProbeTime`；新增 `SiteProbeScheduleCard` 与 `.site-probe-schedule-*` 样式，不新增视觉令牌或第三方依赖。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-04 | 新增共享倒计时纯函数、`SiteProbeScheduleCard`、概览卡片接线、开关/到期处理与动作组响应式 | `shared/siteProbes.ts`、`components/site-probes/SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`styles/site-probes.css` | PASS |
| T-02 | AC-01..AC-04 | 更新 `probe` 浏览器验收与 mock fixture：按钮与间隔同排全部视口、开关成功/关闭/失败重试、倒计时递减与到期、上次拨测与既有 KPI 断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py`、`fixtures.py` | PASS |
| T-03 | AC-05 | 同步正本文档与规格；构建、`probe` 组、相称后端/冒烟检查、真实实例只读走查 | 本文档、正本文档、验证记录 | PASS（全量门禁并行偶发见记录） |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户反馈（含按钮并排补充）+ admin-console 几何原则 | `SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`site-probes.css` | browser `probe` 全视口几何断言 + 真实实例 1440/390/320 走查 | 2026-12-30；`probe` PASS 59.65s；真实实例 1440 卡片 x305/w1079、每 60 分钟 x1174..1225 与按钮 x1233..1373 同排；390/320 间隔+按钮同排、KPI 2 列×5 行、overflow=-15 | PASS |
| AC-02 | API_CONTRACT 设置接口、SITE_PROBE_DESIGN 定时 | `SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`hooks/siteProbes.ts` | browser `probe` 开关成功/关闭/设置同步断言 | `probe` PASS：设置页开启后卡片回显每 15 分钟，概览关闭仅改 `schedule_enabled` 且保留其他字段，再开启恢复倒计时 | PASS |
| AC-03 | 错误与恢复约束 | `SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx` | browser `probe` 失败注入与重试断言 | `probe` PASS：502 注入后保留已开启状态、卡片内 alert 含服务端错误，点击重试按目标关闭并清除错误 | PASS |
| AC-04 | API_CONTRACT `next_run_at`、SITE_PROBE_DESIGN 实时口径 | `shared/siteProbes.ts`、`SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx` | browser `probe` 倒计时/到期/上次拨测与实时 KPI 断言 | `probe` PASS：1350ms 倒计时递减；到期态显示即将开始并自动刷新回倒计时；正常轮次后上次拨测显示手动/完成/5 项；实时 KPI 组通过 | PASS |
| AC-05 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、测试、记录 | 构建、`probe` 组、后端/冒烟检查、真实实例只读走查 | 构建 PASS 入口 342.39 kB（gzip 104.65 kB）；`probe` PASS；真实实例 fresh PID 18820 资产 `/assets/index--SWz2Lr0.js`；全量 verify 并行偶发见记录 | PASS（门禁并行偶发已记录） |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-04 | 将旧 `.site-probe-schedule-line` 与外部动作区断言替换为卡片内结构、按钮与“每 X 分钟”并排（全视口含 390/320）；新增开关成功/关闭/失败重试、倒计时递减、到期刷新与上次拨测断言；保留实时 KPI、筛选、设置、404 与响应式覆盖 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 新增覆盖/基础设施 | AC-02..AC-04 | `next_run_at` 改为基于当前时间且可覆盖的 fixture，支持倒计时/到期/切换失败注入；不影响其他套件既有行为 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 342.39 kB（gzip 104.65 kB，预算 450 kB / 140 kB），`SiteProbesPage` 134.81 kB / gzip 35.45 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`：`BROWSER PASS`（59.65s；覆盖卡片内立即拨测与“每 X 分钟”同排全视口、开关成功/关闭/失败重试、倒计时递减、到期刷新、上次拨测与既有 KPI/筛选/历史分析/响应式）。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1 --slowest 3`：`Ran 390 tests in 22.734s OK`（串行后端全量 390/390）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` 两次：非本变更改动区的后端并行用例存在偶发时序失败（`test_zone_list_removal_tasks…test_scan_confirm_revalidate_delete_retry_cache_audit` 一次、`test_zone_directory…test_cancel_running_preserves_committed_and_cancels_unfinished` 一次；两者单测与串行全量均通过），第二次并行高负载下 `api-smoke` 5 秒级检查超时一次但第一次 `api-smoke` PASS 5.94s；两次的 `frontend-build`、`backend-compile`、`backend-ruff`、`backend-pyright`、`live-service`（端口 8600 最新、117 个 METHOD/path 一致）、`visual-accept`（11 组全通过，含 probe 57.12s / 72.01s）、`whitespace-tracked` 均通过；全量门禁汇总因此为 VERIFY FAIL（1～2 项，不指向本次改动）。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Status -RequireFresh -Port 8600` 返回 fresh（PID 18820、端口 8600 正常、127.0.0.1、免口令模式未变）；页面加载新构建 `/assets/index--SWz2Lr0.js`，零 console/page error；1440：10 张 KPI 卡单行、卡片 x305..1384、`每 60 分钟` x1174..1225 紧邻按钮 x1233..1373 同排、上次拨测 12/30 14:27 定时、下次 15:25 与每秒倒计时；390/320：`scrollWidth - innerWidth = -15`、KPI 2 列 5 行、间隔与按钮同在第二行不拆开；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probe_schedule_final_1440.png`、`site_probe_schedule_final_390.png`。
- 未运行项与原因：真实实例未改写开关状态（只读走查，避免改变用户当前运行配置；切换/失败/到期写路径由 Playwright 路由拦截覆盖并同步 `PUT /settings` 请求语义）；未测 Firefox/Safari、触屏与读屏软件。
- 用户验收：2026-12-30 在验收提问中确认“验收通过”；概览顶行的自动拨测卡片、每 X 分钟 + 立即拨测并排、上次拨测与下次每秒倒计时符合预期。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：旧 `probe` 概览断言与截图已更新重跑；未修改后端接口、数据库、调度器或门禁配置；工作区并行存在 `site-probe-5xx-recheck` 变更文件与提交 `2b73095 feat: 拨测 5xx 补查 DNS 并新增概览定时控制卡片`（其中包含本次前后端代码），本记录未回退或覆盖其改动；本次文档/规格最终同步仍在工作区未提交，待用户验收确认后处理。
- 反向检查：前端实现（`shared/siteProbes.ts`、`SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`api/hooks/siteProbes.ts`、`styles/site-probes.css`）→ AC-01..AC-04；mock 与浏览器验收（`fixtures.py`、`suites/probe.py`）→ AC-01..AC-04；文档正本（`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md`）与本记录 → AC-05；未触碰并行 5xx 代码与未跟踪原型。
