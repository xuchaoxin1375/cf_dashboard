## site-probe-kpi-schedule 拨测概览定时控制与倒计时

### 状态

- 状态：IN_PROGRESS
- 日期：2026-12-30
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/probes` 站点清单概览区的排版与定时控制入口，复用既有 `PUT /api/v1/site-probes/settings`、`settings.next_run_at` 与 `overview.latest_run`；不改后端接口、数据库、调度状态机、KPI 实时派生、筛选、导出、轮次与存储。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)、[specs/site-probe-kpi-filter-cards.md](site-probe-kpi-filter-cards.md)

### 目标与用户结果

- 目标：优化拨测页面 KPI 板块排版，修正第一行左右失衡（当前左侧为空、右侧仅定时文本与主按钮），把自动拨测启用状态以开关直接暴露，并按状态展示上一次拨测时间与距离下一次拨测的倒计时。
- 用户/角色：在 `/probes` 站点清单查看健康分布、切换自动拨测与等待下一次定时轮次的操作人员。
- 成功结果：
  - 概览第一行形成左右两栏：左侧为带开关、状态胶囊、间隔、上次拨测与下次倒计时的自动拨测卡片；右侧为实时状态徽标（活动轮次时）与“立即拨测全部启用”主按钮；桌面宽度左右协调同一行，窄屏自然换行不溢出。
  - 开关直接切换 `schedule_enabled`：保存中禁用并防重入，成功即时反映状态、间隔与下次时间，失败保留原状态并在卡片内就地提示与“重试”，同时给出短暂通知。
  - 拨测关闭时“上次拨测”仍显示最近终态轮次时间与触发来源，“下次拨测”显示未开启与“开启后立即到期”；开启时“下次拨测”显示服务端 `next_run_at` 与每秒刷新的 `HH:MM:SS` 倒计时，到期后显示“即将开始”并触发一次概览刷新以衔接活动轮次或顺延时间。
  - 10 张 KPI 卡片、实时同步徽标、结论筛选、底部配置摘要与最近轮次摘要保持既有语义与布局。

### 范围

- 包含：
  - 新增 `SiteProbeScheduleCard` 子组件（开关、状态、间隔、上次拨测、下次拨测与倒计时、保存错误与重试）及概览第一行布局调整。
  - 在 `shared/siteProbes.ts` 增加倒计时状态与 `HH:MM:SS` 格式化纯函数。
  - 概览切换开关复用完整设置载荷与 `useUpdateSiteProbeSettings`，成功后更新概览缓存并失效查询；失败就地提示与重试。
  - 到期客户端定时触发一次概览刷新（与既有活动轮次 1 秒轮询互补）；倒计时独立 1 秒计时，避免整页每秒重渲染。
  - 调整 `probe` 浏览器验收的概览断言（替换旧 `.site-probe-schedule-line` 断言），补充开关成功/关闭/失败重试、倒计时递减、到期状态、上次拨测与 1280/1440 第一行左右布局断言；更新 mock fixture 的 `next_run_at` 与失败注入。
  - 同步更新设计、功能、使用与前端文档及变更记录。
- 不包含：
  - 修改后端接口、数据库、调度器、定时语义或历史数据；不新增服务端时钟同步接口。
  - 在概览卡片内直接编辑定时间隔（仍由“拨测设置”弹窗维护，卡片显示当前间隔）。
  - 修改 10 张 KPI 卡片集合、实时派生、筛选、排序、导出、详情弹窗或 9 张可筛选卡片行为。
  - 改动未跟踪的原型文件 `webui/frontend/prototype/site-probes-redesign.html`。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/probes` 站点清单；1280/1440 桌面主对比，1024/768/390 与深色主题不溢出；现代浏览器。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 自动拨测开关唯一数据源仍为 `settings.schedule_enabled`，保存走既有 `PUT /api/v1/site-probes/settings` 完整载荷（保留 `schedule_interval_minutes`、`egress_mode`、`doh_provider`、`probe_mode`、`ok_standard`、`probe_concurrency`、`single_probe_concurrency`），不在前端伪造终态。
  - “上次拨测”取 `overview.latest_run.finished_at || started_at`；无终态轮次时显示“尚未拨测”，触发来源与轮次状态写在可见副文案或 `title`，不改变 `latest_run` 只含终态/中断/取消/失败轮次的口径。
  - “下次拨测”取 `settings.next_run_at`：仅在 `schedule_enabled=true` 时显示；`next_run_at <= 当前时间`（含服务端把到期时间钳到当前时间）显示“即将开始”，否则显示绝对本地时间与 `HH:MM:SS` 倒计时；关闭时显示“未开启”与“开启后立即到期”，不渲染倒计时。
  - 活动批量/单站实时徽标、KPI 派生与“本轮结果”语义不变；`overview.latest_run` 仍为最近终态轮次摘要。
  - 开关保存中禁用开关与重试；失败不改变已生效状态并在卡片内 `role="alert"` 展示错误与“重试”；成功后清除错误并 `onNotify` 短暂提示。
- 错误与恢复：切换失败就地显示服务端错误文本，可点击“重试”按同一目标状态重新提交；查询刷新失败沿用既有顶部“刷新列表失败，显示上次结果”提示与重试，不清空概览与倒计时。
- 质量目标：1280/1440 下 10 张 KPI 卡片保持单行且第一行左右两栏同排、左卡片贴近概览左内边距、主按钮右对齐且不与卡片重叠；1024/768/390 无页面级横向滚动；倒计时每秒仅在独立组件更新且 `prefers-reduced-motion` 下无额外动画；深色主题颜色可读。
- Oracle：用户 2026-12-30 反馈“优化 KPI 板块排版、修正第一行左右协调性、暴露自动拨测开关、按状态提供上次拨测时间与下次倒计时”；[API_CONTRACT.md](../API_CONTRACT.md)“`next_run_at`：关闭时为空，开启后若从未有定时轮次或已超过间隔为当前时间，否则为上次定时开始时间加间隔”；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“定时调度”“站点清单页签”；本记录不新增接口字段。

### 验收条件

- AC-01 [MUST] Given `/probes` 站点清单加载完成，When 1440 或 1280 宽屏渲染概览区，Then 顶行左侧为自动拨测卡片、右侧为实时徽标（如有）与“立即拨测全部启用”按钮：左卡片起点贴近概览左内边距、主按钮贴近右内边距、左卡片右缘在右侧动作组左缘之前且垂直居中在同一行；10 张 KPI 卡片仍保持单行且为唯一计数来源；460/1024/768/390 等窄宽度不发生页面级横向溢出，第一行可自然换行。
- AC-02 [MUST] Given 自动拨测初始关闭或开启，When 用户点击概览自动拨测开关，Then 开关以当前全部设置字段提交 `PUT /api/v1/site-probes/settings` 仅修改 `schedule_enabled`；请求期间开关禁用并防重入；成功后状态胶囊、间隔、开关勾选、下次拨测与倒计时同步更新并提示成功；再次点击恢复关闭并移除倒计时；在“拨测设置”弹窗修改的间隔/开关同样回显于卡片。
- AC-03 [MUST] Given 切换请求失败，When 开关保存返回错误，Then 已生效勾选与状态不变，卡片内出现 `role="alert"` 错误文本与“重试”按钮；点击“重试”按同一目标状态重新提交，成功后清除错误并生效。
- AC-04 [MUST] Given 概览存在或不存在终态轮次与 `next_run_at`，When 自动拨测关闭/开启/到期，Then：关闭时“上次拨测”显示最近终态轮次本地时间与触发来源或“尚未拨测”且“下次拨测”显示未开启与“开启后立即到期”；开启且未到期时显示下次绝对时间与每秒递减的 `HH:MM:SS` 倒计时；`next_run_at <= 当前时间` 时显示“即将开始”并触发概览刷新；活动轮次实时徽标与 KPI 实时口径不回归。
- AC-05 [MUST] Given 实现、测试与文档更新，When 交付，Then 前端构建、`probe` 浏览器组与 `tools/verify.ps1` 全量通过；设计/功能/使用/前端 README 与变更规格同步；真实常驻实例加载新构建并完成 `/probes` 只读走查与截图。

### 设计说明（如适用）

- 设计文档/ADR：沿用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“站点清单页签”摘要区与 [admin-console-design](../../) 概览/动作层级原则；不新增 ADR。
- 关键决策与替代方案：
  - 采用“左定时控制卡 + 右活动状态/主按钮”的双栏顶行：卡片内首行放自动拨测标题、开关、状态胶囊与间隔，次行左右分列上次拨测与下次倒计时，填充原左侧空白并与右侧主操作平衡。
  - 开关直接保存而不跳转弹窗：单布尔切换高频且与弹窗同一 PUT 契约；间隔仍由“拨测设置”维护，避免在卡片内堆叠完整表单。替代方案“保留纯文本状态仅加倒计时”“点开关打开设置弹窗”均未采用。
  - 倒计时基于服务端 `next_run_at` 的本地时钟差，每秒在独立子组件刷新；到期由页面 effect 安排一次 `refetch` 刷出活动轮次或服务端顺延后的新 `next_run_at`，不改查询全局轮询间隔。
  - 上次拨测复用 `latest_run`（最近终态轮次）而非新接口字段；活动中的本轮由既有实时徽标承担，避免扩大 API 契约。
- 失败与回滚：前端纯 UI 与展示逻辑改动；开关失败不写本地状态、重试走同一接口。回滚只需恢复原概览顶行结构与 CSS，无数据迁移。
- 复用原语：既有 `.switch`/`.switch-row` 开关视觉、`.site-probe-overview` 面板、`.site-probe-metric` 10 张 KPI 卡、`.site-probe-live-badge`、`.site-probe-status-lines`、`useUpdateSiteProbeSettings` 与 `formatSiteProbeTime`；新增 `SiteProbeScheduleCard` 与少量 `.site-probe-schedule-*` 样式，不新增视觉令牌或第三方依赖。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-02, AC-04 | 共享倒计时纯函数；新增 `SiteProbeScheduleCard` 与概览顶行接线、开关处理与到期刷新 effect | `shared/siteProbes.ts`、`components/site-probes/SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`styles/site-probes.css` | PLANNED |
| T-02 | AC-01..AC-04 | 更新 `probe` 浏览器验收与 mock fixture：顶行左右几何、开关成功/关闭/失败重试、倒计时递减与到期状态、上次拨测、原设置与 KPI 断言 | `webui/frontend/tests/browser_accept_lib/suites/probe.py`、`fixtures.py` | PLANNED |
| T-03 | AC-05 | 同步正本文档与规格；运行构建、`probe` 组、`tools/verify.ps1` 与真实实例只读走查 | 本文档、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`frontend/README.md`、验证记录 | PLANNED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户反馈 + admin-console 概览/动作层级 | `SiteProbesPage.tsx` 概览顶行、`site-probes.css` | browser `probe` 几何断言、多视口无溢出、真实实例截图 | 待运行 | NOT_RUN |
| AC-02 | API_CONTRACT 设置接口、SITE_PROBE_DESIGN 定时 | `SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx`、`hooks/siteProbes.ts` | browser `probe` 开关切换与设置同步断言 | 待运行 | NOT_RUN |
| AC-03 | 错误与恢复约束 | `SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx` | browser `probe` 失败注入与重试断言 | 待运行 | NOT_RUN |
| AC-04 | API_CONTRACT `next_run_at`、SITE_PROBE_DESIGN 实时口径 | `shared/siteProbes.ts`、`SiteProbeScheduleCard.tsx`、`SiteProbesPage.tsx` | browser `probe` 关闭/开启/倒计时/到期/上次拨测与既有实时 KPI 断言 | 待运行 | NOT_RUN |
| AC-05 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、测试、规格 | 构建、`probe` 组、`tools/verify.ps1`、真实实例只读走查 | 待运行 | NOT_RUN |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-04 | 旧 `.site-probe-schedule-line` 断言改为 `data-site-probe-schedule` 结构与内容断言；新增几何、开关、失败重试、倒计时、到期与上次拨测断言；保留既有 10 卡、实时 KPI、筛选、设置与响应式覆盖 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 新增覆盖/基础设施 | AC-02..AC-04 | `next_run_at` 改为基于当前时间的可覆盖值并支持模拟切换失败，支持倒计时/到期/失败场景；不影响其他套件既有行为 |

### 验证记录与变更

- 实际运行命令/结果/退出码：待运行。
- 未运行项与原因：待运行。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本记录为新变更；旧 `probe` 概览 `.site-probe-schedule-line` 断言与旧概览布局证据失效并已更新重跑；不改后端接口、数据库或门禁配置。
- 反向检查：待实现后逐文件核对。
