## site-probe-live-overview-kpi 拨测概览 KPI 与筛选全链路实时同步

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T1 / L1；理由与影响面：仅前端站点清单概览、筛选、排序、导出与站点详情展示口径；复用 `GET /api/v1/site-probes/sites` 的 `active_run` / `active_single_runs` 实时快照，不修改后端接口、数据库、轮次状态机、判定逻辑或 CSV 列定义。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[USAGE.md](../USAGE.md)、[FEATURES.md](../FEATURES.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：修复拨测进行中“顶部本轮进度已有结果、底部 KPI 与摘要仍是旧落库计数”的割裂，并把进行中/取消中/终态/失败的状态表达设计清楚。
- 用户/角色：在批量或单站拨测运行中观察站点健康分布并继续筛选、导出、查看详情的运维用户。
- 成功结果：
  - 进行中：每个站点采用“最新已知结论”作为有效结论——活动轮次中状态为 `done` 的运行项结果立即覆盖该站点旧结论；`pending` / `running` / `cancelled` 项暂保留上次落库结论（从未拨测则为“未拨测”）；站点全部/已启用/需要关注/未拨测/五种结论 KPI、顶部摘要与结论 chips 计数每 1 秒轮询同步变化。
  - 状态标识清晰：存在活动批量/单站轮次时摘要区显示“实时同步中 · 本轮已完成 x/y”（`cancelling` 显示“取消中 · 已完成 x/y 已计入”；仅单站显示“实时同步中 · 单站拨测 N 项”）及口径悬停说明；运行面板计数标注“本轮结果”，与底部“当前结论”区分；终态后实时标识消失，已完成结果落库，KPI 不跳变。
  - 全链路一致：结论 chips 与“正常/疑似停止解析/…/未拨测”筛选、仅看异常、条件筛选中的结论字段、拨测状态/最近拨测排序、CSV 导出、站点详情最新结论共用同一份“有效结论”；避免 KPI 显示正常 469 但点正常只筛出 50 个站点。连续异常次数与站点历史保持落库口径，详情在未落库的实时结果旁提示本轮结束后写入历史。
- 范围：
  - 包含：前端有效结论派生（活动批量、活动单站、终态桥接）、KPI/摘要/chips 计数联动、实时状态标识与运行面板计数标签、筛选/仅看异常/条件筛选/排序/导出/详情联动、浏览器 `probe` 组覆盖、文档正本同步。
  - 不包含：不修改后端接口、`counts` 响应字段语义、SQLite 写入时机、轮次判定/重试/取消逻辑、CSV 列结构、历史记录提前写入；不实现 WebSocket/SSE（沿用 1 秒轮询）。
  - 后续阶段：无。
  - 支持范围：沿用单机单进程 WebUI、桌面与 ≤1023px 卡片、浅色/深色主题与 `prefers-reduced-motion`。
- 约束与正确结果依据（Oracle）：
  - 有效结论：`display_result(site) =` 来自活动轮次（`active_run`、`active_single_runs`、本次会话观察到的活动运行）或终态桥接快照中该站点 `status=done` 且 `result.checked_at` 晚于落库 `latest_result.checked_at` 的最新结果；否则回退落库 `latest_result`。`pending`/`running`/`cancelled` 项不覆盖旧结论。写入历史失败（`failed` 且 `error` 以“写入轮次历史失败”开头）的终态快照不参与桥接，不伪造结果。
  - 计数不变量：`total == enabled + disabled`；`total == untested + ok + suspected_suspended + dns_error + web_unreachable + probe_error`；`需要关注 == 疑似停止解析 + 解析异常 + 无法访问 + 探测失败`；仅统计清单内站点（`site_id=null` 的一次性主机不计入站点 KPI）。
  - 状态与恢复：终态完成后落库结果与活动快照有效结论一致，桥接快照按 `checked_at` 去重，不重复叠加、不回退旧结果；取消/失败保留已完成项并让未完成项回退原结论；单站轮次同样实时计入 KPI 且不显示运行面板。
  - 全链路单一来源：KPI、摘要、chips、列表/卡片行、筛选、仅看异常、条件筛选、排序、导出与详情均从同一 `displaySites` 派生；表格行活动状态动画与主机占用规则保持不变。
  - Oracle：用户确认“最新已知结论（推荐）+ 全链路同步（推荐）”；[API_CONTRACT.md](../API_CONTRACT.md) `SiteView`/`RunSnapshot`/`RunItemView`/`SiteOverviewCounts` 既有字段；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 的逐项落库与终态落库语义；[TABLE_DESIGN.md](../TABLE_DESIGN.md) 筛选一致性与主表基线。

### 验收条件

- AC-01 [MUST] Given 活动批量轮次正在运行且包含已完成与等待/进行中项，When 概览轮询到新快照，Then KPI 卡片与顶部摘要/结论 chips 按“最新已知结论”实时更新：已完成项立即计入对应结论；等待/进行中项保留上次结论或“未拨测”；总数、需要关注与各结论满足计数不变量；摘要区显示 `data-site-probe-live="batch"` 的“实时同步中 · 本轮已完成 x/y”标识（`cancelling` 为取消中文案），运行面板计数带“本轮结果”标识。
- AC-02 [MUST] Given 活动单站轮次（可观察行内隐藏运行面板）及其排队项，When 运行项完成与终态落库先后发生，Then 完成后 KPI 立即计入结果并显示 `data-site-probe-live="single"` 单站实时标识；排队未派发项不改写旧结论；落库完成后实时标识消失且 KPI 数值保持连续、不跳变。
- AC-03 [MUST] Given 轮次取消、执行失败或终态写入历史失败，When 前端收到终态与总览刷新，Then 取消/执行失败的已完成项保持计入且未完成项回退原结论；写入历史失败的 `failed` 快照不把未落库完成项计入 KPI/行/筛选；终态后不再显示实时标识。
- AC-04 [MUST] Given 拨测进行中已产生实时有效结论，When 用户点击结论 chip、勾选仅看异常、使用条件筛选/结论排序、导出 CSV 或打开站点详情，Then 筛选结果数量与 chips 计数一致，实时结论站点可按新结论筛出/排序/导出，导出 verdict/reason/阶段字段与详情最新结论为该实时结果；历史记录与连续异常次数在落库前仍显示落库值并在详情给出实时结果未写历史提示。
- AC-05 [MUST] Given 上述实现，When 运行 `npm --prefix webui/frontend run build`、`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` 与 `tools/verify.ps1`，Then 构建、既有站点表/卡片/列宽/筛选/选择/响应式断言与新增实时 KPI/筛选/导出/详情断言全部通过，1440 与 390 无页面横向溢出，减少动效下实时标识不依赖动画传达状态。
- AC-06 [MUST] Given 实现与验证完成，When 同步文档并检查常驻实例，Then `SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本记录已更新；常驻实例按既有绑定/配置重启并只读走查 `/probes` 无控制台错误与过期代码。

### 设计说明

- 设计文档/ADR：复用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 的“网站拨测与健康检查设计”与 “前端页面与联动”；实现为前端展示派生，不改接口契约，故不新增 ADR，决策摘要写入 [DECISIONS.md](../DECISIONS.md)。
- 机制图：

```mermaid
flowchart LR
    S["GET /sites 轮询（1s）"] --> P["站点清单 + 落库最新结果"]
    S --> A["active_run / active_single_runs"]
    R["GET /runs/{id}（1s）与本次观察快照"] --> L["活动/终态桥接运行集合"]
    A --> D["collectLiveDoneResults<br/>仅 status=done 且 result 新鲜"]
    L --> D
    P --> E["applyLiveResultsToSites<br/>按 checked_at 取较新结果"]
    D --> E
    E --> V["displaySites（单一有效结论）"]
    V --> K["KPI / 摘要 / chips"]
    V --> F["筛选 / 仅看异常 / 条件筛选 / 排序"]
    V --> X["CSV 导出 / 站点详情最新结论"]
    P --> ROW["表格/卡片行状态：pending/running 仍显示活动动画"]
```

- 关键决策：
  - 前端用既有 `RunSnapshot.items` 派生有效结论，不提前写站点结果/历史；后端仍在终态统一落库，避免写库失败留下与轮次状态不一致的半成品。
  - 等待/进行中/未完成项保留上次落库结论：KPI 分区始终覆盖全部站点，不因重测把已正常站点暂时从“正常”桶里移走；口径提示明确说明，避免误读。
  - 活动轮次与终态桥接统一按结果 `checked_at` 取较新值：既能在弃用列表（dispose）前无缝承接最后一项结果，也能防止旧活动快照覆盖更新后的落库结果；写入历史失败的终态快照显式排除。
  - 详情弹窗复用有效站点对象显示最新结论，历史仍读取 `/sites/{id}/history` 落库结果，并显示“实时结果待落库”提示；连续异常次数不伪造，落库后更新。
- 替代方案与取舍：
  - 后端逐项写 `site_probe_results` 让 `/sites.counts` 直接变化：改变持久化/终态原子语义，增加写库次数，且与既有“终态统一落库”设计冲突，未采用。
  - 把等待/进行中单独作为“拨测中”桶：会让已正常站点重测时暂时从正常数消失、数字大幅波动，且与上次结果保留口径冲突，未采用（已向用户说明）。
  - 只更新 KPI 数字不改筛选/排序/导出/详情：会出现计数与点击筛选/导出内容不一致，违反筛选一致性并造成新的困惑，未采用。
- 失败与回滚：纯前端派生与展示，无接口或持久化变更；回退 `siteProbeLive.ts`、`SiteProbesPage.tsx`、详情提示与样式即可恢复原落库口径展示。读取总览失败时保留上次数据（含错误提示）与当前活动快照桥接；终态写入历史失败不伪造结果。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 规格与实时口径设计 | AC-01..AC-04 | 用户确认“最新已知结论 + 全链路同步”；评审本记录与设计文档口径 | 本记录 + 文档 diff | PASS |
| T-02 前端有效结论派生、KPI/摘要/chips、状态标识、筛选/排序/导出/详情联动 | AC-01..AC-04 | `npm --prefix webui/frontend run build`；`browser_accept.py --only probe` | 构建输出、浏览器 `probe` 组输出与截图 | PASS |
| T-03 浏览器验收新增实时 KPI 场景与回归 | AC-01..AC-04 | `probe` 组新增 `live_kpi`/`live_single_hold`/`fail_storage` 场景断言；既有表格/选择/响应式断言保持 | `browser_accept.py --only probe` | PASS |
| T-04 文档同步、全量门禁与常驻实例只读走查 | AC-05, AC-06 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；常驻实例 `/probes` 只读检查 | 验证记录见下 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认“最新已知结论（推荐）”；`RunSnapshot.items` 契约 | `src/shared/siteProbeLive.ts`、`src/pages/SiteProbesPage.tsx`、`src/styles/site-probes.css` | `probe`：`live_kpi` 场景断言活动批量 KPI delta、不变量、实时标识文案与 `本轮结果` 标签 | 当前工作区 | PASS |
| AC-02 | 用户确认“全链路同步（推荐）”；单站独立通道契约 | `SiteProbesPage.tsx`、`siteProbeLive.ts` | `probe`：`live_single_hold` 场景断言单站实时 KPI/标识、终态后不跳变；既有单站并发断言保留 | 当前工作区 | PASS |
| AC-03 | 取消/失败终态落库语义；写入历史失败不伪造结果 | `siteProbeLive.ts`（storage failure 排除）、`SiteProbesPage.tsx` | `probe`：`live_kpi` 取消后计数保持；`fail_storage` 场景断言语义失败快照不计入 KPI/行且无实时标识 | 当前工作区 | PASS |
| AC-04 | 用户确认全链路同步；`TABLE_DESIGN.md` 筛选一致性 | `SiteProbesPage.tsx`（`displaySites` 驱动 filtered/compare/export/detail）、`SiteProbeSiteDetailDialog.tsx` | `probe`：`live_kpi` 断言 chips 计数与筛选一致、仅看异常、CSV 导出与详情实时结论 | 当前工作区 | PASS |
| AC-05 | 本记录 AC-05；前端构建与浏览器门禁 | `probe.py`、`fixtures.py` | 构建 + `probe` 组 + `tools/verify.ps1` 全量通过 | 当前工作区 | PASS |
| AC-06 | 本记录 AC-06；项目交付门禁 | 文档正本、`serve-webui.ps1 -Status -RequireFresh`、真实 `/probes` 只读走查 | 验证记录见下 | 当前工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-01..AC-04 | 新增 `live_kpi`、`live_single_hold`、`fail_storage` 场景；既有场景语义不变 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 新增覆盖 | AC-01..AC-04 | 新增实时 KPI 批量/单站/取消/写入失败、chips/筛选/导出/详情断言；既有断言保留 |
| `src/shared/siteProbeLive.ts`、`src/pages/SiteProbesPage.tsx`、`src/components/site-probes/SiteProbeSiteDetailDialog.tsx`、`src/styles/site-probes.css` | 行为 | AC-01..AC-04 | 新增有效结论派生与实时状态展示，不改后端与 API 契约 |
| 文档正本与变更记录 | 文档同步 | AC-06 | 同步概览实时口径、状态说明与验证结果 |

### 验证记录与变更

- 用户验收：2026-12-29 会话确认“确认验收并提交（推荐）”，同意按仓库规范提交。
- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `340.18 kB`（gzip `103.85 kB`），`SiteProbesPage` chunk `123.90 kB`（gzip `32.51 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` → `BROWSER PASS`（多次复跑，含截图目录 `C:/Users/ADMINI~1/AppData/Local/Temp/cf_ui_accept_r6s8mhmb`；新增“实时概览 KPI：批量/单站实时计入、状态标识、取消/写入失败与全链路一致性”段约 8.4s：批量场景断言 KPI 差值与不变量、实时标识 `data-site-probe-live="batch"` 与 `本轮已完成 2/7`、运行面板“本轮结果”标签、摘要/chips 一致、390 卡片无横滚且标识不越界、chips/仅看异常筛选一致、CSV 导出实时结论、详情实时结论与落库提示、取消后数字保持且完成项落库；单站场景断言无运行面板、`data-site-probe-live="single"`、KPI 实时计入与终态落库后不跳变；`fail_storage` 场景断言写入历史失败快照不计入 KPI/行且持久化结果不变；既有表格/列宽/筛选/选择/响应式断言保持通过）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest 374、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service、visual-accept 全组含 `probe` 通过、whitespace-tracked 全部通过，总耗时 95.65s）。
  - 真实实例只读走查：`http://127.0.0.1:8600/probes`（`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过，脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_site_probe_overview_check.py`，截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_live_overview_real_1280.png`）：页面加载新概览结构 `[data-site-probe-metrics]`，KPI 显示全部 910 / 启用 910 / 需要关注 5 / 未拨测 1 / 正常 904 / 疑似停止解析 0（无活动轮次故无实时标识），50 行站点渲染正常，零 `pageerror`/`console-error`；服务保持运行且绑定/配置/免口令模式未变。
- 未运行项与原因：
  - 未在真实常驻实例上触发真实拨测轮次（会向真实目标站点发起网络请求并写入站点结果/历史）；批量/单站实时 KPI、取消、写入历史失败与 390 活动态布局由 Playwright 路由拦截验收覆盖；真实实例走查覆盖页面加载、新概览 DOM 与无控制台错误。
  - Linux systemd、真实代理凭据环境与 Firefox/Safari/读屏软件未实机验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：
  - 新建本记录；旧 `site-probe-live-status-table` 记录的摘要计数口径（仍来自落库结果）与旧 `probe` 截图/证据已不覆盖本轮实时 KPI，相关 `probe` 组按本记录重跑通过；后端接口、数据库、CSV 列与门禁配置未变。
  - 用户验收已确认（2026-12-29 会话选择“确认验收并提交”），本记录状态更新为 VERIFIED；实现与全量门禁均在当前工作区通过。
- 反向检查：`webui/frontend/src/shared/siteProbeLive.ts`、`webui/frontend/src/pages/SiteProbesPage.tsx`、`webui/frontend/src/components/site-probes/SiteProbeSiteDetailDialog.tsx`、`webui/frontend/src/styles/site-probes.css` → AC-01..AC-04；`webui/frontend/tests/browser_accept_lib/fixtures.py`、`webui/frontend/tests/browser_accept_lib/suites/probe.py` → AC-01..AC-05；文档正本（`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`webui/frontend/README.md`）与本记录 → AC-06。
- 后续变更：[specs/site-probe-kpi-dedupe.md](site-probe-kpi-dedupe.md) 将 9 张 KPI 卡片收敛为唯一计数来源、移除顶部纯文本计数行并让结论 chips 仅作纯标签筛选、主按钮不带数量；本记录中“顶部摘要/chips 带计数”的呈现描述由该记录取代，实时有效结论与全链路一致规则继续有效。[specs/site-probe-overview-run-merge.md](site-probe-overview-run-merge.md) 将运行进度合并进站点清单概览卡片、移除运行面板冻结参数标签与“本轮结果”计数行并简化实时徽标（不再重复 x/y）；本记录中运行面板计数标注“本轮结果”与徽标含 x/y 的呈现描述由该记录取代，实时有效结论与全链路一致规则继续有效。
