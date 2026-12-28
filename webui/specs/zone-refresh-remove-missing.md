## zone-refresh-remove-missing 刷新所选移除已不在旧账号的失效条目

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L2；理由与影响面：涉及刷新任务接口契约（新增单项状态与 `removed` 计数）、目录快照内存与 SQLite 写穿、刷新弹窗展示与测试/文档；仅作用于本机目录缓存，不写 Cloudflare，完整同步可重新收敛。
- 采用方式：轻量；复用设计文档/契约：[API_CONTRACT.md](../API_CONTRACT.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)

### 目标与用户结果

- 目标：当域名在外部迁移到另一个已登记账号（或从旧账号删除）后，对旧账号所选条目执行“刷新所选”时，Cloudflare 明确返回该账号已无此域名（HTTP `404` 或 API 错误码 `1001`/`7003`、`Invalid zone identifier`），自动从该账号目录快照与 SQLite 移除失效条目，而不是保留旧行直到完整同步。
- 用户/角色：在 `/zones` 管理跨账号域名目录的运维使用者。
- 成功结果：以 `goodec.top` 从 `ndf001` 迁移到已登记账号 `cf10` 为例，勾选两条记录并“刷新所选”后：`cf10` 条目刷新成功，`ndf001` 失效条目记为“已移除”并从目录消失；关闭弹窗后目录与 SQLite 只剩 `cf10` 一条记录；任务汇总区分刷新成功与移除，不再把已收敛的旧条目计为失败。

### 范围

- 包含：后端失效错误判定（`404`、`1001`/`7003` 无效 zone 标识符）、目录快照精确移除与 SQLite 写穿、刷新任务单项状态 `removed` 与快照 `removed` 计数及终态/不变量调整、刷新弹窗明细/汇总/结果展示、类型定义、后端契约测试与浏览器拦截验收、API 契约与设计/功能/使用/决策/前端说明同步。
- 不包含：自动触发整账号同步、按同名域名跨账号去重或合并、删除 Cloudflare zone、修改其他任务状态机、为鉴权/权限/限流/网络/服务端错误自动移除条目。
- 后续阶段：无。
- 支持范围：单机单进程部署；既有 `/zones` 域名管理页与 `ZoneRefreshDialog`，桌面与 390 视口。

### 约束与正确结果依据（Oracle）

- 移除条件：仅当单 zone 读取错误明确表示该账号已无此 zone（HTTP `404`，或载荷含 API 错误码 `1001`/`7003` 或 `Invalid zone identifier`）时移除；权限类 `400`、`401`/`403`、`429`、`5xx`、网络错误、返回数据不可规范化均不满足移除条件，保持原失败分类与保留旧行语义。
- 快照与持久化：仅当目标账号存在已成功同步且指纹匹配的快照且条目仍在快照中时移除；保留账号 `synced_at`、`last_attempt_at`、`last_error` 与配置指纹，`zone_count` 更新为剩余条目数，递增 `revision`；写库失败只记录 `warning` 事件，不推翻内存移除。
- 任务语义：单项状态新增 `removed`，不可重试、不计入失败；快照新增 `removed` 计数，`finished == done + removed + failed + cancelled`；已移除项不参与重试；取消收敛与既有重试规则不变。
- 终态判定：未取消且无失败/取消项、全部为 `done` 或 `removed` 为 `done`；存在失败且至少 `done + removed > 0` 为 `partial`；全部失败或任务级错误为 `failed`；取消收敛为 `cancelled`。
- 展示与缓存：弹窗明细状态显示“已移除”，汇总与结果区分刷新成功与移除；任务 `revision` 变化或终态时前端失效目录与受影响账号 `["zones"]` 缓存，目录行与勾选状态随最新目录消失。
- Oracle：[API_CONTRACT.md](../API_CONTRACT.md) 所选域名刷新任务章节、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、用户确认的 2026-12-28 交互选择（“确认不存在即移除”与“新增‘已移除’状态”）。

### 验收条件

- AC-01 [MUST] Given 旧账号 A 快照含 `goodec.top`（`zone_id=zA`）、已登记账号 B 快照含同名 `goodec.top`（`zone_id=zB`），When 勾选两行执行“刷新所选”且 A 返回 `HTTP 400, API 请求失败: [{'code': 1001, 'message': 'Invalid zone identifier'}]`、B 刷新成功，Then A 的失效条目从内存快照与 SQLite 精确移除且账号级时间/错误保留、`zone_count`、`revision` 更新；B 条目更新；目录视图仅剩 B 的 `goodec.top`；任务 `status=done`、`done=1`、`removed=1`、`failed=0`，A 项状态 `removed` 且说明注明已从目录移除，B 项状态 `done`。
- AC-02 [MUST] Given 单 zone 读取返回 HTTP `404`（含 `zone ... not found`）或错误码 `1001`/`7003`/`Invalid zone identifier`，When 处理该刷新项，Then 条目按 AC-01 规则移除并标记 `removed`（不可重试、`error_kind` 为空）；若移除时快照已不存在或条目已不在快照中，Then 该项记为不可重试 `error` 且不伪造成功；已移除项在重试时保持不变。
- AC-03 [MUST] Given 单 zone 读取返回非标识符无效的 `400`（如 `permission denied`）、`401`/`403`、`429`、`5xx` 或网络错误，When 处理该刷新项，Then 目录旧行保留且不递增移除计数，错误分类/可重试标记与既有行为一致；目录快照内容不变（仅任务状态变化）。
- AC-04 [MUST] Given 刷新任务处于任意状态，Then 快照不变量满足 `total == len(items)`、`finished == done + removed + failed + cancelled`、`removed == count(status=removed)`、`retryable_failed == count(status=error && retryable)`、`can_retry == (terminal && retryable_failed > 0)`；终态按 Oracle 规则判定；仅 `error && retryable` 项被重试重置。
- AC-05 [MUST] Given 刷新弹窗与域名管理页，When 任务包含被移除项，Then 明细行显示“已移除”状态与说明、汇总/结果区分刷新与移除且不把移除计入失败；任务 `revision` 变化或终态后目录查询刷新并移除对应行，关闭弹窗后不再显示旧账号条目；390 视口下弹窗与表格容器无横向溢出且既有取消/重试/刷新恢复/404 失效行为不回归。
- AC-06 [MUST] Given 本次实现完成，When 交付验证，Then `API_CONTRACT.md`、`ZONE_DIRECTORY_REFRESH_DESIGN.md`、`CROSS_ACCOUNT_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与本规格同步；后端契约测试、前端构建、浏览器 `settings` 组与 `tools/verify.ps1` 通过；真实常驻实例加载新构建并只读走查确认 `/zones` 页面可访问且无 `pageerror`。

### 设计说明

- 设计文档/ADR：[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 机制与关键决策：
  - 失效判定集中在 `zone_directory/gateway.py`：`is_zone_missing_error(message)` 匹配 `HTTP 404`、`Invalid zone identifier` 或载荷中的 API 错误码 `1001`/`7003`；仅刷新执行器在单 zone 读取异常时使用，既有 `classify_error` 不变。
  - 存储层 `ZoneSnapshotStore.remove_zone_from_refresh_snapshot(account, zone_id)` 与 `refresh_zone_in_snapshot` 同构：校验快照存在、已成功同步且指纹匹配，按 `zone_id` 精确移除并写穿 SQLite，保留账号级字段，`zone_count = len(remaining)`，递增 `revision` 与版本。
  - 任务状态机新增 `mark_removed(index)` 与 `removed` 计数；`finish` 以 `done + removed` 作为成功收敛，终态判定与事件汇总更新；`prepare_retry` 只重置 `error && retryable` 项，`removed` 自然保持不变。
  - 前端 `ZoneRefreshDialog` 复用既有移除状态视觉（绿色“已移除”胶囊与行背景），类型新增 `removed` 状态与计数，汇总/结果/执行记录按是否含移除项分支展示；目录缓存失效沿用 `useZoneRefreshTask` 的 `revision`/终态失效逻辑，选中集由目录行派生自动裁剪。
  - 替代方案：仅在另一个已登记账号存在同名域名时移除（需要跨账号名称关联与并发耦合，且外部删除场景仍保留脏行，未采用）；按失败保留旧行（原设计，用户明确否定）；自动整账号重同步（访问更多接口且超出“刷新所选”语义，未采用）。
  - 回退：恢复旧匹配分支与移除逻辑；新增字段向后兼容（旧客户端忽略），目录快照结构不变，无需数据迁移。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-04 | 后端契约测试：迁移场景（1001）、404/7003 移除、非移除错误保留、快照不变量与重试 | `uv run --locked python -X utf8 -m unittest tests.test_zone_directory_refresh -v` | VERIFIED |
| T-02 | AC-05 | 前端实现与构建、浏览器 `settings` 组：移除展示、目录行消失、既有刷新流程 | `npm --prefix webui/frontend run build`、浏览器 `settings` 组 | VERIFIED |
| T-03 | AC-06 | 文档正本同步、全量验证与常驻实例只读走查 | `tools/verify.ps1` 与真实实例检查 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | API_CONTRACT.md 所选域名刷新任务、用户确认 | `webui/backend/zone_directory/gateway.py`、`store.py`、`refresh_runner.py`、`refresh_task.py` | `tests.test_zone_directory_refresh.ZoneDirectoryRefreshTest.test_refresh_1001_migration_removes_stale_entry_across_accounts` | 2026-12-28 verify.ps1 | PASS |
| AC-02 | 同上 | 同上 | `test_refresh_404_removes_stale_row_and_is_not_retryable`、`test_zone_missing_error_classification`、`test_refresh_remove_sqlite_write_failure_warns_without_reverting`、`test_refresh_missing_snapshot_or_item_is_non_retryable_without_fetch`、`test_refresh_partial_retry_only_retryable_failed_items` | 2026-12-28 verify.ps1 | PASS |
| AC-03 | 既有错误分类 | `refresh_runner.py`、`gateway.py` | `test_refresh_partial_retry_only_retryable_failed_items`（400 permission denied 保留 `three.example.com`）、`test_zone_missing_error_classification` | 2026-12-28 verify.ps1 | PASS |
| AC-04 | API_CONTRACT.md 快照不变量 | `refresh_task.py`、`contracts.py` | `assert_refresh_invariants` 与全部刷新任务用例 | 2026-12-28 verify.ps1 | PASS |
| AC-05 | ZONE_DIRECTORY_REFRESH_DESIGN.md、用户确认 | `ZoneRefreshDialog.tsx`、`types/api.ts`、浏览器 fixture | 浏览器 `settings` 组（`removed` 场景与既有刷新流程） | 2026-12-28 verify.ps1 | PASS |
| AC-06 | SPEC_WORKFLOW.md、AGENTS.md | 文档与变更记录 | `tools/verify.ps1`、常驻实例 `serve-webui.ps1 -Status -RequireFresh` 与只读走查 | 2026-12-28 verify.ps1 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_zone_directory_refresh.py` | 行为/断言调整 | AC-01..AC-04 | 404 期望由保留旧行改为移除；新增 1001 迁移与 7003 用例；保留权限 400/429 旧断言；不变量纳入 `removed` |
| `webui/frontend/tests/browser_accept_lib/suites/settings.py` | 行为/断言调整 | AC-05 | 刷新 mock 支持 `removed` 计数与状态；覆盖移除结果、目录行消失及既有重试/取消/恢复流程 |
| `webui/frontend/src/types/api.ts`、`webui/frontend/src/components/ZoneRefreshDialog.tsx` | 实现 | AC-05 | 新增 `removed` 单项状态与快照计数，弹窗汇总/结果区分刷新与移除 |
| `webui/backend/zone_directory/gateway.py`、`store.py`、`contracts.py`、`refresh_runner.py`、`refresh_task.py` | 实现 | AC-01..AC-04 | 失效错误判定、快照精确移除写穿、`removed` 状态机与不变量 |
| 文档正本与变更规格 | 文档 | AC-06 | 同步 API 契约、设计文档、功能/使用/决策/后端/前端说明 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_zone_directory_refresh -v`：21 用例通过（含 1001 跨账号迁移移除、404 移除、写库失败 warning、错误分类矩阵）。
  - `uv run --locked python -X utf8 -m unittest tests.test_zone_directory_refresh tests.test_webui_api_paths -v`：28 用例通过。
  - `npm --prefix webui/frontend run build`：通过；入口 340.16 kB（gzip 103.85 kB），构建预算内。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only settings`：`BROWSER PASS`（含 `removed` 场景：明细状态“已移除”、结果“已刷新 2 个，移除 1 个失效条目”、目录表格行消失、无重试按钮）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过：后端 370 用例全通过；编译/Ruff/Pyright/构建/API 冒烟/whitespace 通过；`live-service` 端口 8600 最新、113 条 METHOD/path 一致、SPA 首页正常；11 个浏览器视觉组全部通过，`elapsed_s=84.03`）。
  - 常驻实例只读走查：`serve-webui.ps1 -Restart -Port 8600` 以原配置/绑定（`127.0.0.1:8600`，未设口令）重启为 PID 14096；`serve-webui.ps1 -Status -RequireFresh -Port 8600` 通过；只读访问 `/api/v1/meta`（200）、`/api/v1/zones/directory`（200，61 个账号、910 条目录项）与 `/zones` 页面渲染正常（标题“Cloudflare DNS 控制台”，50 行首页数据，零 `pageerror`、零 console error）；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/zones-real-instance-1440.png`。未在真实实例触发刷新任务或任何 Cloudflare 写入。
- 未运行项与原因：未对真实 Cloudflare 账号执行刷新所选（验证覆盖走后端契约测试、假客户端与浏览器路由拦截）；未做人工读屏实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本记录替代旧设计“404/不存在保留旧行、不自动从快照删除”的决策；相关旧证据已按本次 `verify.ps1` 重跑。技能真源同步补充了状态/逻辑完整性检查规范（提交 `d05b584`，另仓 `skills-for-developer`）。
- 反向检查：全部变更文件均可追溯 AC-01..AC-06 或测试/文档基础设施理由；用户未跟踪的原型稿 `webui/frontend/prototype/site-probes-redesign.html` 未触碰。
