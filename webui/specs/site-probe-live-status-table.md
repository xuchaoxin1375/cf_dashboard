## site-probe-live-status-table 站点清单实时拨测状态与单行独立字段

### 状态

- 状态：VERIFIED（自动化门禁、真实实例只读走查与用户界面验收均已通过）
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：仅前端站点清单/卡片与轮次详情的状态展示、字段拆列、相对时间与列偏好兼容；不修改后端接口、状态机、数据库、CSV 字段或 Cloudflare 调用链。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[USAGE.md](../USAGE.md)、[FEATURES.md](../FEATURES.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：让站点清单表格直接回答“现在是否正在拨测、结果正常还是异常、上次拨测是什么时候”，并把原先挤在同一单元格或多行显示的信息拆成独立单行字段，减少扫读负担。
- 用户/角色：维护大批量站点、在轮次运行中需要直观看每站进度与结论的运维用户。
- 成功结果：
  - 站点清单新增独立“拨测状态”列：活动轮次中按运行项实时显示带点状动画的“等待拨测中”、带旋转图标的“正在拨测”，该站完成后立即显示“正常/疑似停止解析/解析异常/无法访问/探测失败”及原因、阶段摘要与最近拨测时间；运行结束后回到最终结论；未在活动轮次或空闲站点显示最近结论或“未拨测”。
  - “结论与原因”拆为“拨测状态”和“原因”；站点列只保留主机名与“打开网站”外链；备注、来源、自动拨测、探测方式、生效出口、连续异常、最近拨测各自独立成列，表格所有单元格保持单行主值与 `title` 完整值。
  - “最近拨测”显示相对时间（刚刚 / N 分钟前 / N 小时前 / N 天前），每 30 秒自动刷新，悬停显示绝对时间与探测方式。
  - 卡片视图同步拆分字段并展示状态动画；轮次详情状态列复用同一套状态胶囊与动画（等待拨测中 / 正在拨测 / 未完成 / 结论），结论/原因未完成前显示 `—`。
  - 旧列偏好（含原合并列键 `verdict`/`failures`）保留原顺序与宽度，新增列按语义锚点插入；`最近拨测` 支持表头排序，旧偏好仍可继续使用。

### 范围

- 包含：站点清单表格新增/拆分列与单行渲染、活动轮次逐项实时状态与动画、相对时间与定时刷新、卡片视图字段拆分、轮次详情状态文案/动画、`SiteProbeStatusBadge` 共享组件、`useTablePreferences` 的 `insertMissingAfter` 迁移能力、浏览器 `probe` 组测试与文档同步。
- 不包含：不修改后端接口、轮次/运行项/结果数据结构或判定逻辑；不修改 CSV 导出字段与文件名；不改变顶部摘要计数与筛选 chip 的统计口径（仍来自持久化最新结果）；不新增前端依赖或新的表格组件；不实现 WebSocket/SSE 推送（继续复用现有 1–2 秒轮询）。
- 后续阶段：若后续希望顶部摘要与筛选计数也在运行中实时变化，可单独评估并统一统计口径；本轮不实施。
- 支持范围：沿用既有单机单进程 WebUI、桌面与窄屏断点（≤1023px 卡片）、浅色/深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 用户确认需求（2026-12-28 会话）：表格需要字段显示拨测状态，例如正在拨测、结束后正常或其他状态；最好有动画（如等待拨测中）；字段之间不要揉在一起，尽量不要多行字段；包含上一次拨测时间，体现多少分钟或多长时间之前。
- 状态/权限/数据不变量：
  - 活动轮次状态只从现有 `RunSnapshot.items`（`site_id`、`status`、`verdict`、`result`）与 `SiteView.latest_result` 派生：`pending` → “等待拨测中”（点状动画容器）、`running` → “正在拨测”（旋转图标）、`done` → 该运行项结论与结果（`result` 存在时用于原因/阶段/耗时/最近拨测实时展示）、`cancelled` → “未完成”；站点不在活动轮次/无活动轮次时回退最近结果或“未拨测”。不伪造运行结果，不提前写入站点历史；运行结束、轮次取消或站点不在本轮时仍显示最近持久化结果。
  - `最近拨测` 为相对时间，`checked_at` 无效或为空显示“尚未拨测”；活动轮次进行中优先展示本轮已完成结果时间，尚未完成时保留站点上一次已完成时间；悬停 `title` 含绝对时间与探测方式；停留页面每 30 秒刷新一次相对时间。
  - 表格每个数据列只描述一个字段：`拨测状态` 不包含原因，`原因` 不包含结论标签，站点列不包含备注/来源/自动拨测标签；每列内容单行省略且 `title` 可取得完整值；行高保持 44px、表头 40px 与共享表头/列宽协议不变。
  - 卡片视图拆分后的字段与列显隐偏好一致；轮次详情状态列复用同一状态胶囊；`prefers-reduced-motion: reduce` 时停用动画但保留图标与文案。
  - 列偏好兼容：读取到缺少新列的旧 `cf-site-probes-cols` 时保留 `columnOrder` 中的已有列相对顺序与 `widths`，将 `reason` 插到 `verdict` 后、`last_checked` 插到 `reason` 后、`mode` 插到 `egress` 后、`enabled` 插到 `failures` 后、`source` 插到 `enabled` 后、`note` 插到 `source` 后；其他表偏好行为不变。
- 错误与恢复：活动轮次查询失败时保留轮次面板与现有最新结果回退；无活动轮次时状态列不残留“正在拨测”；站点为暂停（`enabled=false`）但参与选中/单站轮次时照常显示实时状态与“已暂停”列。
- 质量目标：默认 1440 首屏可见站点、拨测状态、原因、最近拨测、耗时与 DNS 解析；默认与最小列宽下表头、排序图标与把手不重叠，单元格无越界；390 宽度卡片视图无页面横滚。
- Oracle：[TABLE_DESIGN.md](../TABLE_DESIGN.md) 主表基线与列偏好；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 拨测/轮次/前端约定；[API_CONTRACT.md](../API_CONTRACT.md) `SiteView`、`RunSnapshot`、`RunItemView` 既有字段；本记录“用户确认需求”。

### 验收条件

- AC-01 [MUST] Given 活动轮次正在运行且含 `pending`/`running`/`done` 运行项，When 打开站点清单，Then 对应站点行状态分别显示“等待拨测中”（存在点状动画容器且计算样式动画非空）、“正在拨测”（存在旋转加载图标）、完成项结论（如“正常”），完成项的原因/阶段摘要/耗时/最近拨测即时显示本轮结果；未参与该轮次的站点仍显示最近结论或“未拨测”；如站点被取消且未完成，轮次结束后该站回到其最近持久化结果。
- AC-02 [MUST] Given 轮次结束（完成/取消/中断），When 总览刷新，Then 站点行 `data-site-status` 与状态列显示最终结论或“未拨测”，不再残留“等待拨测中/正在拨测”，且最近保存的站点结果为正确结论（取消未完成项不覆盖旧结果）。
- AC-03 [MUST] Given 站点清单表格与卡片，When 查看任一站点行，Then 表头与单元格按单行独立字段展示：站点列仅含主机名与“打开网站”外链（不含备注/来源/暂停标签），`拨测状态` 与 `原因` 分列，`最近拨测`、`耗时`、`DNS 解析`、`探测路径`、`首页（可选）`、`生效出口`、`探测方式`、`连续异常`、`自动拨测`、`来源`、`备注` 各自成列；表格行高 44px、无多行内容与越界，完整值可通过 `title` 或详情取得；卡片同步拆分字段并显示状态胶囊与行操作；轮次详情状态列使用相同文案/动画且未完成前原因列显示 `—`。
- AC-04 [MUST] Given 站点有最近拨测时间或从未拨测，When 渲染最近拨测列，Then 分别显示“刚刚”/“N 分钟前”/“N 小时前”/“N 天前”或“尚未拨测”；悬停提示包含绝对时间与探测方式；停留页面时相对时间每 30 秒刷新；活动轮次已完成项即时显示“刚刚”或对应时间。
- AC-05 [MUST] Given 旧版 `cf-site-probes-cols` 偏好（仅含 `host/verdict/dns/robots/home/elapsed/egress/failures` 与自定义宽度），When 加载站点清单，Then 列顺序保留旧相对顺序并插入 `reason`、`last_checked`、`mode`、`enabled`、`source`、`note`；旧宽度保留；`最近拨测`/拨测状态/连续异常/站点表头支持两态排序；显示选项可隐藏/恢复各可选列并持久化；旧合并列键继续映射为“拨测状态”与“连续异常”。
- AC-06 [MUST] Given 实现完成，When 运行前端构建、`probe` 浏览器组与全量 `tools/verify.ps1`，Then 全部通过；浏览器用例覆盖等待/正在拨测动画、完成项实时回写、取消恢复、相对时间、单行字段拆分、卡片/轮次详情状态与旧偏好迁移；同步更新 `TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本记录；常驻实例按原绑定与配置重启并完成只读走查（未执行项如实记录）。

### 设计说明（如适用）

- 设计文档/ADR：主表规范见 [TABLE_DESIGN.md](../TABLE_DESIGN.md)，状态派生与运行项契约见 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)；本次为前端展示与列结构小改，裁剪独立机制图，仅记录状态派生流程：
- 状态派生与关键决策：
  - 活动轮次优先从 `displayRun`（当前轮询到的 `RunSnapshot`）建立 `site_id → RunItemView` 映射；仅当轮次处于 `running`/`cancelling` 时启用实时状态，避免终态后旧快照覆盖最新持久化结果。`done` 项直接使用其 `result` 渲染原因/阶段/耗时/最近拨测，无需等待终态落库。
  - 状态胶囊抽为 `SiteProbeStatusBadge`，统一站点表、卡片与轮次详情的视觉与动画；减少动效偏好下仅停用动画，不隐藏状态图标或文案。
  - 相对时间复用既有 `formatSiteProbeRelativeTime`，30 秒定时刷新 `nowMs`；绝对时间与探测方式放 `title`，避免单元格混排。
  - 拆列优先保留旧列键 `verdict`/`failures`（改标签与语义），新增列通过 `useTablePreferences` 的 `insertMissingAfter` 按语义锚点迁移，避免用户列宽/显隐偏好丢失或把所有新列甩到末尾。
- 替代方案与取舍：
  - 新增后端字段返回“实时状态”：需要轮次与站点结果跨表查询与契约变更，现有 `active_run.items` 已足够派生，未采用。
  - 仅在顶部运行面板显示进度：无法在站点表中定位具体站点，未采用。
  - 把等待/正在/结论/原因继续放在同一单元格：仍会混列与多行，未采用。
  - 拆列后保留原宽列导致首屏看不到最近拨测/耗时：调整默认列顺序为站点、拨测状态、原因、最近拨测、耗时、DNS 解析等，并允许横向滚动与显示选项。
- 失败与回滚：纯前端展示与偏好迁移逻辑，无数据迁移或持久化格式变化；回退前端代码即可恢复原列与展示；旧偏好键在迁移时仅内存展开并在下次偏好写入时补全，不删除未知/其他表键。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 规格、字段拆分与迁移方案 | AC-01..AC-05 | 评审本记录并同步 `TABLE_DESIGN.md`/`SITE_PROBE_DESIGN.md` 设计口径 | 文档 diff | PASS |
| T-02 实时状态、单行拆列、相对时间、卡片与轮次详情 | AC-01..AC-04 | `npm --prefix webui/frontend run build`；`browser_accept.py --only probe` | 浏览器 `probe` 组通过（见验证记录） | PASS |
| T-03 列偏好迁移与表格基线 | AC-03, AC-05 | `probe` 浏览器组旧偏好迁移断言、表头/单元格越界检查、`assert_table_baseline` | 浏览器 `probe` 组通过 | PASS |
| T-04 文档同步、全量门禁与真实实例走查 | AC-06 | 同步正本、`tools/verify.ps1`、常驻 8600 只读走查 | `VERIFY PASS` 9/9；常驻实例只读走查通过（表头/实时状态/迁移/无控制台错误） | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认“例如正在拨测”“最好有动画如等待拨测中”；`RunSnapshot`/`RunItemView` 契约 | `SiteProbesPage.tsx`（`resolveSiteRowStatus`、`siteRowView`、live item map）、`SiteProbeStatusBadge.tsx`、`site-probes.css`（`pending`/`running` 与 dots/spin） | `probe` 组：`waiting` 场景断言 `data-site-status=pending`、点状动画计算样式非空；`hold` 场景断言 `running`、旋转图标、完成项 `ok` 与最近拨测“刚刚” | 当前工作区 | PASS |
| AC-02 | 既有轮次终态/取消语义；用户确认结束后显示状态 | `SiteProbesPage.tsx`（仅活动状态启用 live map）、`SiteProbeRunDetailDialog.tsx` | `probe` 组：取消等待轮次后 `shop.example.net` 回到 `suspected_suspended`；既有正常轮次与取消/重试断言保持通过 | 当前工作区 | PASS |
| AC-03 | 用户确认“字段之间不要揉在一起，尽量不要多行”；`TABLE_DESIGN.md` 单行主值基线 | `SiteProbesPage.tsx`（14 列定义、表体/卡片字段、站点列与原因/最近拨测拆列）、`site-probes.css`、`SiteProbeRunDetailDialog.tsx` | `probe` 组：表头顺序断言、站点列仅含主机名、字段值断言、`assert_table_baseline` 与单元格越界检查、卡片字段断言、390 无页面横滚 | 当前工作区 | PASS |
| AC-04 | 用户确认“包含上一次拨测时间，体现多少分钟或多长时间之前” | `SiteProbesPage.tsx`（`nowMs` 30 秒刷新、`formatSiteProbeRelativeTime`、`lastCheckedTitle`） | `probe` 组：正常轮次后显示“刚刚”、改写 `checked_at` 为 6 分钟前并刷新后显示“N 分钟前”、`title` 含绝对时间与方式、活动轮次完成项“刚刚” | 当前工作区 | PASS |
| AC-05 | 用户要求改列后不破坏显示选项；`TABLE_DESIGN.md` 偏好兼容 | `table-preferences.ts`（`insertMissingAfter`）、`SiteProbesPage.tsx`（`PROBE_COLUMN_INSERT_AFTER`、列键与排序） | `probe` 组：写入旧 `cf-site-probes-cols` 后刷新断言迁移列顺序与保留宽度；列宽键盘调整、显示列隐藏/恢复、列序拖动与恢复默认、排序断言 | 当前工作区 | PASS |
| AC-06 | 本记录 AC-06 与项目交付门禁 | 文档正本、`tools/verify.ps1`、常驻实例 8600 走查 | `tools/verify.ps1` `VERIFY PASS` 9/9；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过；真实 `/probes` 只读走查输出见验证记录 | 当前工作区（2026-12-28） | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-01, AC-02 | 新增 `waiting` 运行场景保持运行项 `pending` 供稳定断言等待动画与取消回退；既有 `hold`/`normal` 场景语义不变 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/新增覆盖 | AC-01..AC-05 | 更新列宽默认值阈值与表头顺序断言；新增状态/动画、单行字段拆分、最近拨测相对时间、旧偏好迁移、卡片字段断言；原有判定、CSV、取消/重试、中断、响应式断言保留未删弱 |
| `webui/frontend/src/components/table/table-preferences.ts` | 能力扩展 | AC-05 | 新增可选 `insertMissingAfter`，默认行为（追加末尾）不变，仅站点清单启用锚点插入 |
| 文档正本（`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md`） | 文档同步 | AC-06 | 同步列定义、状态动画、相对时间、偏好迁移与验收覆盖，不改接口契约 |

### 验证记录与变更

- 用户验收：2026-12-28 会话确认真实实例预览与界面验收通过，同意按仓库规范提交。
- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `342.20 kB`（gzip `104.44 kB`），`SiteProbesPage` chunk `113.00 kB`（gzip `28.94 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` → `BROWSER PASS`（`waiting` 场景等待拨测中 `data-site-status=pending` 且点状动画计算样式非空、取消后回到 `suspected_suspended`；`hold` 场景“正在拨测”旋转图标与完成项 `example.com` 实时 `ok`/“刚刚”；表头顺序、站点列独立、原因/备注/来源/自动拨测字段值、最近拨测 `N 分钟前` 与 `title` 绝对时间/方式、旧偏好迁移顺序与宽度保留、卡片视图字段拆分、`assert_table_baseline` 与越界检查、390 无页面横滚均通过；截图输出目录 `C:/Users/ADMINI~1/AppData/Local/Temp/cf_ui_accept_0szgr4dc`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service、visual-accept 全组 `BROWSER PASS`、whitespace-tracked 全部通过）。
  - 真实实例只读走查（`http://127.0.0.1:8600/probes`，`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过，脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_probe_live_status_check.py` 与截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_live_status_real_1440.png`）：50 行站点，表头为 `站点/拨测状态/原因/最近拨测/耗时/DNS 解析/探测路径/首页（可选）/生效出口/探测方式/连续异常/自动拨测/来源/备注`；首行 `data-site-status=ok`、状态“正常”、最近拨测“15 分钟前”、耗时“4.2 秒”、DNS“未查询”、探测方式“快速（仅探测路径 HEAD）”、来源“手动”、无控制台或页面错误；同一实例上注入旧列偏好上下文验证迁移顺序为 `host,verdict,reason,last_checked,dns,robots,home,elapsed,egress,mode,failures,enabled,source,note`；服务保持运行且绑定/配置/免口令模式未变。
- 未运行项与原因：
  - 未在常驻实例上触发新的真实拨测轮次（会写入站点结果/历史），因此等待/正在拨测动画与逐项完成实时回写由 Playwright 拦截验收覆盖；真实实例走查覆盖静态结论状态、相对时间、列布局/迁移与无控制台错误。
  - Linux systemd、真实代理凭据环境与 Firefox/Safari/读屏软件未实机验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建本记录；`probe` 组旧表头顺序/列宽阈值/卡片字段预期与截图已失效并按新 AC 更新重跑，原有判定矩阵、CSV、取消/重试、中断与响应式断言保留未删弱；无后端/API/数据库/门禁配置变更。
- 反向检查：`webui/frontend/src/pages/SiteProbesPage.tsx`、`components/site-probes/SiteProbeStatusBadge.tsx`、`components/site-probes/SiteProbeRunDetailDialog.tsx`、`components/table/table-preferences.ts`、`styles/site-probes.css`、`tests/browser_accept_lib/fixtures.py`、`tests/browser_accept_lib/suites/probe.py` → 分别对应 AC-01..AC-05 与测试归属；文档正本（`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md`）与本记录 → AC-06。
