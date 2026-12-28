## site-probe-single-run-ux 单站手动拨测不展示页面运行面板

### 状态

- 状态：VERIFIED（自动化门禁、真实实例只读走查与用户界面验收均已通过）
- 日期：2026-12-28
- 风险/等级：T0 / L1；理由与影响面：仅调整站点清单页单站手动拨测的前端反馈展示，不修改后端接口、轮次状态机、数据库、CSV 字段或并发/互斥语义。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[USAGE.md](../USAGE.md)、[FEATURES.md](../FEATURES.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：单站手动拨测不应复用批量轮次的页面运行面板与开始通知；反馈集中在被拨测站点的行内状态，减少页面顶部干扰。
- 用户/角色：在站点清单中对单个域名执行“立即拨测”的运维用户。
- 成功结果：
  - 仅含清单内 1 个站点的 `scope=selected` 手动轮次不显示页面顶部运行面板（`[data-site-probe-run]`）与开始 toast；站点行内“拨测状态”实时显示“等待拨测中/正在拨测”及完成后的结论，原因、耗时、最近拨测随完成结果更新。
  - 批量轮次（多站点、`all`/`hosts`、重试等）继续显示页面运行面板、取消/查看记录/重试入口与原通知。
  - 单站手动轮测的启动失败、进度查询失败或轮次失败仍通过短暂错误提示告知，不静默失败；单站轮次仍写入站点历史与“拨测记录”。
  - 单站轮次仍占用现有全局单活动轮次（本轮不改并发/互斥设计）。

### 范围

- 包含：`SiteProbesPage` 单站轮次判定、运行面板与开始通知条件显隐、单站失败短暂提示、浏览器 `probe` 组单站无面板场景与等待动画场景调整、相关设计/使用/功能/决策/前端 README 文档同步。
- 不包含：不修改后端单活动轮次/并发模型、接口契约或数据库；不改变批量轮次运行面板与取消/重试语义；不新增独立单站探测通道或队列；不改动顶部摘要计数口径。
- 后续阶段：单站拨测是否独立于批量轮次互斥/并发、是否支持排队或取消，属于并发操作设计变更，另行对齐方案后再评估（本轮不实施）。
- 支持范围：沿用既有单机单进程 WebUI、桌面与窄屏断点、浅色/深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 用户确认需求（2026-12-28 会话）：非批量拨测时页面内通知模块没有必要存在；手动触发单个测试应直接反馈；影响用户体验的并发/互斥设计应在设计阶段提前说明。
- 状态/权限/数据不变量：
  - 单站手动轮次判定：`scope=selected`、`total=1` 且运行项存在非空 `site_id`；非清单内主机（`site_id=null`）或无站点行可观察的轮次保留运行面板，避免无反馈。
  - 单站轮次进行中仍复用 `RunSnapshot` 实时状态与轮次轮询，完成后按既有逻辑失效总览/记录/历史查询并回写持久化结果，不伪造结果、不提前写站点历史。
  - 单站失败提示需去重（同一 run_id/error 只提示一次），不隐藏启动/轮询/轮次级错误；开始成功不再弹 toast。
  - 批量轮次（含重试产生的单项目 `scope=all` 轮次）保留运行面板、取消按钮与终态操作，原有冻结参数展示、重试与查看记录能力不变。
- 错误与恢复：单站点击失败（如代理缺失/409）仍弹出“启动拨测失败：…”；单站轮次失败弹“单站拨测失败：…”；单站轮次完成/取消后行内状态回到持久化结论或“未拨测”；刷新页面按总览 `active_run` 恢复且不补出运行面板。
- 质量目标：默认 1440 首屏不再出现单站运行面板；表格基线、列宽、行高、390 卡片与页面横滚断言保持通过。
- Oracle：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 运行进度与操作；[API_CONTRACT.md](../API_CONTRACT.md) `RunSnapshot`；[TABLE_DESIGN.md](../TABLE_DESIGN.md)；本记录“用户确认需求”。

### 验收条件

- AC-01 [MUST] Given 站点清单中存在站点且无活动轮次，When 用户点击该行“立即拨测”，Then 页面不渲染 `[data-site-probe-run]` 运行面板、不弹出包含“已开始拨测”的 toast；站点行内状态在轮次进行中显示“正在拨测”（含旋转图标）或“等待拨测中”，完成后显示对应结论且原因/耗时/最近拨测更新；运行项总数为 1。
- AC-02 [MUST] Given 批量轮次（“立即拨测全部启用”或重试轮次）正在运行/完成或取消，When 查看页面，Then 仍显示运行面板、进度与冻结参数；等待态点状动画、取消后回到最近结论、查看记录/重试等既有断言保持通过。
- AC-03 [MUST] Given 单站手动拨测在启动、轮询或轮次级失败，When 页面收到错误/终态快照，Then 分别弹出对应短暂错误提示且同错误不重复弹出；无错误时单站成功流程不出现额外通知。
- AC-04 [MUST] Given 实现完成，When 运行前端构建、`probe` 浏览器组与全量 `tools/verify.ps1`，Then 全部通过；同步更新 `SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md` 与本记录；常驻实例按原绑定与配置重启并完成只读走查（未执行项如实记录）。

### 设计说明（如适用）

- 设计文档/ADR：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 的“运行进度与操作”；本次为前端展示小改，裁剪机制图，仅记录关键决策与替代方案：
- 关键决策：
  - `isSingleSiteProbeRun(run)` 以 `scope=selected && total=1 && items.some(site_id != null)` 判定“可被站点行内状态观测的单站手动轮次”；页面运行面板与开始 toast 对该类轮次隐藏，失败仍保留错误提示。
  - 单站轮次继续复用现有轮次创建、轮询、终态落库与“拨测记录”，不新增直连接口或后台通道；单站完成后不需要“关闭面板”动作。
  - 批量轮次与无法被站点行观测的轮次（`hosts` 单机、已删除站点、`all` 重试）保留运行面板，避免用户失去进度与结果入口。
- 替代方案与取舍：
  - 直接删除所有单站轮次记录/改为同步接口：会丢失“拨测记录”审计与一键重试语义，且涉及接口/存储改动，未采用。
  - 仅按按钮来源标记隐藏面板：刷新后无法从快照恢复单站判定，且相同快照在不同入口表现不一致，未采用。
  - 本轮不放开单活动轮次互斥；单站仍会在运行期间短暂禁用其他拨测入口，并发取舍另行讨论。
- 失败与回滚：纯前端展示条件与 toast 通知，无数据/接口/持久化格式变化；回退 `SiteProbesPage.tsx`、测试与文档即可恢复原行为。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 规格与展示方案 | AC-01..AC-04 | 评审本记录并明确单站/批量判定与失败提示口径 | 文档 diff | PASS |
| T-02 单站隐藏运行面板与通知、失败提示 | AC-01, AC-03 | `npm --prefix webui/frontend run build`；`browser_accept.py --only probe` | 构建通过；`BROWSER PASS`（见验证记录） | PASS |
| T-03 浏览器回归与测试归属 | AC-01, AC-02 | `probe` 组单站 `single_delayed`/`fail` 场景与批量等待/取消场景 | `probe` 组 `BROWSER PASS` | PASS |
| T-04 文档同步、全量门禁与真实实例走查 | AC-04 | 同步正本、`tools/verify.ps1`、常驻 8600 只读走查 | `VERIFY PASS` 9/9；常驻实例只读走查无错误 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认“非批量拨测页面内通知模块没必要存在”；`RunSnapshot` 契约 | `SiteProbesPage.tsx`（`isSingleSiteProbeRun`、运行面板条件、`launchRun` 开始通知条件）、`fixtures.py`（`single_delayed`） | `probe`：单站 `file.example.com` 点击后行内 `running`、无运行面板与开始 toast，完成后 `ok` 且无面板 | 当前工作区（2026-12-28） | PASS |
| AC-02 | 既有批量轮次进度/取消/重试契约 | `SiteProbesPage.tsx` 保留批量 `RunProgressPanel` | `probe`：`waiting` 改为全部启用轮次后取消回退、`hold` 刷新恢复与取消重试、重试轮次面板断言保持通过 | 当前工作区（2026-12-28） | PASS |
| AC-03 | 错误不得静默；用户确认通知去除范围 | `SiteProbesPage.tsx`（单站 failed/轮询错误 toast 去重、启动 catch 保留）、`fixtures.py`（`fail`） | `probe`：单站 `fail` 场景断言 toast 包含“单站拨测失败：测试轮次执行异常”且无运行面板；启动失败路径沿用既有 `launchRun` catch 与既有启动校验/错误提示 | 当前工作区（2026-12-28） | PASS |
| AC-04 | 本记录 AC-04 与项目交付门禁 | 文档正本、`tools/verify.ps1`、常驻实例走查 | `tools/verify.ps1` `VERIFY PASS` 9/9；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过；真实 `/probes` 只读走查输出见验证记录 | 当前工作区（2026-12-28） | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-01, AC-03 | 新增 `single_delayed` 场景让单站轮次先返回 `running` 再收敛 `done`，用于稳定断言无页面运行面板时的行内实时状态；新增 `fail` 场景返回轮次级失败用于断言单站失败提示；既有 `waiting`/`hold`/`normal` 语义不变 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/断言更新 | AC-01, AC-02, AC-03 | 单站手动拨测改断言无运行面板/开始通知、失败 toast 与行内 `running→ok`；等待态与取消改用批量 `run-all` 触发以保留取消面板覆盖；删除单站完成后“关闭运行面板”的旧步骤；其余轮次、重试与响应式断言未删弱 |
| 文档正本（`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md`） | 文档同步 | AC-04 | 记录单站无面板/无开始通知口径与批量面板保留范围，不改接口契约 |

### 验证记录与变更

- 用户验收：2026-12-28 会话确认单站手动拨测界面改进验收通过；并发方向另行确认为“独立单站通道”，后续单独设计。
- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `342.20 kB`（gzip `104.44 kB`），`SiteProbesPage` chunk `113.49 kB`（gzip `29.17 kB`），预算 `450 kB / 140 kB`（在本次提交快照上单独复验）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` → `BROWSER PASS`（单站 `fail` 场景断言“单站拨测失败：测试轮次执行异常”toast、无运行面板；单站 `single_delayed` 场景断言行内 `running` 期间与完成后均无 `[data-site-probe-run]`、无“已开始拨测”toast，完成后 `data-site-verdict=ok`、`latest_run.total=1`；批量 `waiting`/`hold` 的等待动画、取消回退、刷新恢复与重试面板断言保持通过；提交快照上单独复验截图目录 `C:/Users/ADMINI~1/AppData/Local/Temp/cf_ui_accept_sqq3_0hk`，合并工作区复验目录 `cf_ui_accept_kaw4xgfr`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest 358、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service、visual-accept 全组 `BROWSER PASS`、whitespace-tracked 全部通过）。
  - 真实实例只读走查（`http://127.0.0.1:8600/probes`，`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过；脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_probe_live_status_check.py` 与截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_live_status_real_1440.png`）：50 行站点、表头/状态/相对时间/耗时/旧偏好迁移正常，无控制台或页面错误；服务保持运行且绑定 `127.0.0.1`、原配置与免口令模式未变。
- 未运行项与原因：
  - 未在常驻实例触发真实单站拨测写入（会写入站点结果/历史与拨测记录）；单站无运行面板/无开始通知/失败提示与行内状态由 Playwright 拦截验收覆盖，真实实例只读走查覆盖页面加载、站点表与无控制台错误。
  - Linux systemd、Firefox/Safari/读屏软件未实机验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建本记录；`probe` 组单站断言由“等待运行面板关闭”改为“无运行面板/开始通知 + 行内状态与失败 toast”，等待态取消改用批量轮次触发以保留取消面板覆盖；未删除或弱化批量轮次、重试、导出与响应式既有断言。无后端/API/数据库变更。
- 验证环境说明：全量门禁在当前工作区与并行进行的“拨测页签记忆”改动共同执行并通过；本次提交内容仅包含单站展示改动（页签记忆改动保留在工作区另案处理），并已在本次提交快照上单独复验前端构建与 `probe` 组通过。
- 反向检查：`webui/frontend/src/pages/SiteProbesPage.tsx`（单站判定/面板与通知显隐/失败提示）、`webui/frontend/tests/browser_accept_lib/fixtures.py`（`single_delayed`/`fail`）、`webui/frontend/tests/browser_accept_lib/suites/probe.py`（AC-01..AC-03 断言）与相关文档正本 → 分别对应 AC-01..AC-04。
