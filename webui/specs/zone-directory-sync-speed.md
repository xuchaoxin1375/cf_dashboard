## zone-directory-sync-speed 域名目录同步耗时优化（并发、分页加载与速度设置）

### 状态

- 状态：VERIFIED
- 日期：2026-12-27
- 风险/等级：T2 / L2；理由与影响面：调整 `cf_engine` zone 分页读取（可选并发分页）、`zone_directory` 同步参数来源、SQLite 设置列、设置接口契约与设置页；不涉及写入 Cloudflare、删除、鉴权或目录快照 JSON 结构，可回退。
- 采用方式：轻量；复用设计文档/契约：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)。

### 目标与用户结果

- 目标：缩短跨账号域名目录同步的实际耗时，并让使用者能按本机网络与 Cloudflare 限流情况调节同步并发和账号内请求间隔。2026-12-27 在常驻实例 8600 的只读基线：61 个账号、910 个域名，固定 4 账号并发、0.5 秒账号内间隔、分页固定等待 0.2 秒，同步耗时 `29454ms`（逐账号耗时中位数约 `1213ms`，最大 `8357ms` 为 317 个域名的账号）。
- 用户/角色：单机运维使用者在域名管理页手动同步、自动拉取或重试失败账号时等待更短；需要更保守时可在设置页降低并发或增大间隔。
- 成功结果：默认设置下同步保持每账号保守请求节奏（间隔仍为 0.5 秒）但账号并发提高，实际耗时较基线明显下降；单账号多页读取并行重叠网络等待且仍受同一账号限速器约束；设置页可查看并修改同步并发与请求间隔，修改只影响之后新建的同步运行；同步快照仍按契约输出真实参数、并发槽位与耗时。

### 范围

- 包含：
  - `zone_directory_settings` 新增同步速度设置：`sync_account_workers`（同步账号并发，默认 `8`，范围 `1–20`）与 `sync_request_interval`（账号内请求间隔秒数，默认 `0.5`，范围 `0.1–5.0`）；SQLite 增量补列，旧设置行取默认值。
  - `GET/PUT /api/v1/settings/zone-directory` 契约与设置页新增两项设置，沿用现有单项即时保存、校验、失败回滚重试、恢复默认与仅已修改筛选交互。
  - 同步管理器在创建运行（包括手动同步、`stale_only=true` 自动懒加载与失败账号重试）时读取当前保存设置作为本次运行的 `account_workers` 与 `interval`；进行中的运行保持创建时参数不变；`idle` 快照的 `params` 反映当前生效设置。
  - `cf_engine` 的 `get_all_zones` 增加可选并发分页参数（默认保持串行，供目录网关显式启用，最多 4 个分页请求并发）；启用账号限速器时不再叠加固定的分页 `0.2s` 等待，仍复用同一账号的 `ApiRateLimiter`、`max_retries=5` 与自适应退避。
  - 文档、契约、后端单测与浏览器验收同步更新。
- 不包含：
  - 前端页面加载逻辑优化（同步期间目录查询的全量重取、目录视图服务端缓存、页面派生计算 memo 化等），列为后续阶段。
  - HTTP 会话/连接跨同步运行复用。
  - 所选域名刷新任务、在线/离线导出任务的并发与限速参数调整。
  - 自动拉取调度语义、单活动运行、取消、终态重试与严格手动边界变更。
- 后续阶段：前端与目录加载逻辑优化（目录读取缓存、同步期间目录失效节流、表格派生计算优化）；启动条件为本变更验收确认后另立变更记录。
- 支持范围：现有单进程单机部署、FastAPI 后端与 React/Vite 前端；桌面与 390 窄屏设置页。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：同步仍同一时间最多一个活动运行；`params.account_workers` 与实际 `syncing` 账号数上限一致；`params.interval` 传给每个账号的引擎客户端限速器；账号快照、`revision`、`synced_at`、自动拉取 TTL 与严格手动语义不变；保存速度设置不递增目录 `revision`、不改变 `ttl_seconds`。
- 错误与恢复：并发数与间隔超出范围、类型错误或布尔值返回中文 `400` 校验原因；字段缺失或类型不合法返回 `422` 且 `detail` 为字符串；设置读取/保存失败仍按现有 `502` 语义处理。分页并发中任一页失败按账号失败处理并走既有重试/错误分类；取消时停止在途分页且不提交该账号快照。
- 质量目标：同机同网络条件下，61 个账号、910 个域名的默认设置只读同步实际耗时较基线 `29454ms` 明显下降（目标 ≤ 50%，并记录真实结果）；启用并发分页后多页账号不再被串行网络等待主导；分页结果顺序与串行一致（按页码顺序拼接，不丢页、不重复）。性能为实测证据而非固定耗时断言，网络波动需在证据中记录。
- Oracle：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的同步模型、并发与不变量；[API_CONTRACT.md](../API_CONTRACT.md) 的 `ZoneDirectorySettings`、`DirectorySyncSnapshot`；[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)；`webui/specs/zones-header-status-notices.md` 记录的后续阶段入口。

### 验收条件

- AC-01 [MUST] Given 新配置或旧数据库设置行，When 读取 `GET /api/v1/settings/zone-directory`，Then 返回 `auto_sync_enabled=false`、`auto_sync_interval_minutes=60`、`sync_account_workers=8`、`sync_request_interval=0.5`、`updated_at=""`（无行时不写库；旧行缺列迁移后取新列默认值）；When `PUT` 保存合法范围内的边界值，Then 返回并持久化新值，重启服务后恢复，目录 `revision` 与 `ttl_seconds` 不因保存速度设置变化；范围非法值（并发 `0`/`21`/`-1`、间隔 `0.05`/`5.1`/`-0.1`）返回 `400` 中文原因且不写库，字段类型错误/缺失（并发 `1.5`/布尔/字符串、间隔布尔/字符串、缺字段）返回 `422` 字符串 `detail` 且不写库。
- AC-02 [MUST] Given 设置已保存为某并发与间隔，When 触发手动同步、`stale_only=true` 自动同步或失败账号重试创建新运行，Then 新运行的 `params.account_workers`、`params.interval` 等于当前设置且传递给 `create_directory_client` 的 `workers`（目录读取）与 `interval` 一致，`in_flight` 不超过并发上限；When 运行进行中修改设置，Then 当前运行参数与行为保持不变，下一次新运行使用新设置；`GET /zones/directory/sync` 在 `idle` 时返回当前生效参数。
- AC-03 [MUST] Given 单账号返回多页 zone 列表且启用并发分页，When 读取该账号 zone 列表，Then 所有页请求共用账号限速器与停止事件，结果按页码顺序合并且无重复/缺失，最多同时 `4` 个分页请求；When 取消或某页失败，Then 已发出的请求在可中断点停止，账号按取消或既有错误分类收敛且不提交快照；启用限速器时不再额外执行固定 `0.2s` 分页等待；未启用并发分页的调用保持串行与既有行为。
- AC-04 [MUST] Given 常驻实例 8600 加载新代码并配置真实账号，When 以默认设置执行一次只读同步（仅 `GET /zones`），Then 同步成功、快照与目录条目数一致且不产生错误，实际耗时相对基线 `29454ms` 明显下降；再用更快的并发与间隔设置执行一次只读同步并记录耗时，均无写入 Cloudflare 或目录数据丢失。
- AC-05 [MUST] Given 设置页 `/settings`，When 渲染“域名目录 / 自动同步”分组，Then 显示“同步账号并发”与“账号内请求间隔”两项及当前生效说明，支持整数/小数校验、失焦或回车即时保存、保存失败回滚与原位重试、恢复默认、仅已修改筛选与搜索关键字匹配；保存一项不覆盖另一项未提交值；既有自动拉取开关与间隔；390/桌面布局无页面横向溢出与 `pageerror`。
- AC-06 [MUST] Given 既有功能与测试套件，When 运行后端契约测试、构建、浏览器验收与常驻实例只读检查，Then 目录快照读取、严格手动模式、自动拉取、取消/重试、所选域名刷新、在线/离线导出与跨账号操作均不回归；常驻实例加载新构建且设置读写、同步请求正常，服务保持运行。

### 设计说明（如适用）

- 设计文档/ADR：同步模型与并发见 [CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)；设置持久化与设置页交互基础见 [ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)；本变更在 [DECISIONS.md](../DECISIONS.md) 记录同步速度设置与分页并发决策。
- 机制图/关键决策/替代方案/失败与回滚：

```mermaid
flowchart TB
    UI["设置页 PUT /settings/zone-directory"] --> STORE["ZoneSnapshotStore<br>SQLite zone_directory_settings"]
    STORE --> MGR["ZoneDirectoryManager.start"]
    MGR --> TASK["DirectorySyncTask<br>冻结 account_workers / interval / max_retries"]
    TASK --> RUNNER["run_directory_sync<br>线程池并发取账号"]
    RUNNER --> GW["create_directory_client<br>每个账号独立 ApiRateLimiter(interval)"]
    GW --> PAGES["get_all_zones(page_workers=4)<br>首页拿 total_pages，其余页并发且共用一个限速器"]
    PAGES --> SNAP["账号快照提交<br>revision 递增"]
```

  - **设置形态采用数字设置项**：在设置页直接配置“同步账号并发”（整数 `1–20`）与“账号内请求间隔”（秒 `0.1–5.0`），不新增独立档位表或复用引擎 `SPEED_PRESETS`（其 `account_workers`/`request_interval` 服务批量任务，与目录同步的账号级并发语义不同，直接复用会让默认 `eco` 从 4 降到 3 反而变慢）。数值字段使 `params`、设置页与 API 一致且可解释。
  - **默认值**：并发从固定 `4` 调整为 `8`，请求间隔保持 `0.5` 秒。不同 Cloudflare 账号使用独立凭据与限速器，提高账号并发不改变单账号请求节奏；因此该默认仍保持单账号保守限速，同时降低账号数较多时的排队轮次。创建目录客户端仍传 `workers=1`（每个账号一次只跑一个目录读取循环，分页并发由分页执行器单独控制）。
  - **同步参数来源**：`ZoneDirectoryManager.start` 从目录存储读取当前 `sync_account_workers` 与 `sync_request_interval` 并写入新建 `DirectorySyncTask`；显式构造参数（测试/独立调用）可覆盖。设置保存后只影响后续新运行，进行中的运行继续使用冻结参数；`idle` 快照用当前生效值填充 `params`。所选刷新与导出任务继续使用各自固定的 `4` 并发与 `0.5` 间隔，不在本次范围。
  - **分页并发加载**：`get_all_zones(page_workers=1)` 默认串行；目录网关传 `page_workers=4`。首页读取 `result_info.total_pages` 后，剩余页按页号提交到小型线程池并复用同一客户端实例与同一个 `ApiRateLimiter`（限速器本身线程安全，故请求开始间隔仍受 `interval` 控制，只是重叠网络往返等待）；按页码顺序收集结果，单页失败抛错由既有账号错误分类与重试处理；`stop_event` 在限速等待与请求开始处检查并中止，取消不提交快照。`cf_engine` 仅在存在启用限速器时省略固定 `0.2s` 分页等待，未启用限速器的调用保留原等待。
  - **替代方案**：仅调高并发而不做分页并发会在高并发下让 300+ 域名账号成为关键路径（7 页串行网络往返）；仅做分页并发不提高账号并发则 61 个单页账号仍受 4 并发排队主导。两者组合收益最高。连接/会话复用需要处理账号鉴权隔离与线程模型，风险高于本次收益，列为后续评估。
  - **失败与回滚**：设置列只增不改，旧库经 `_ensure_table` 自动补列并取默认值；回退可恢复旧代码（忽略新列）或将设置改回保守值（并发 4 / 间隔 0.5）。分页并发通过 `page_workers` 显式开启，网关可一键改回 `1`；同步状态机、快照结构与错误分类保持不变。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02 | 更新契约文档与模型；SQLite 列与存储读写、默认值/校验/重启；管理器解析设置并冻结运行参数 | `tests/test_db_migrate.py`、`tests/test_zone_directory_refresh.py`、`tests/test_zone_directory.py` | VERIFIED |
| T-02 | AC-03 | 引擎并发分页与限速等待优化；网关启用分页并发；并发顺序/取消/失败/限速测试 | `tests/test_cf_engine.py`、`tests/test_zone_directory*.py` | VERIFIED |
| T-03 | AC-05 | 设置页新增两项数字设置与校验/即时保存/重试/默认值；更新浏览器夹具与 `settings` 验收组 | 构建 + 浏览器 `settings`/`directory` 组 + 全量 `visual-accept` | VERIFIED |
| T-04 | AC-04, AC-06 | 常驻实例 8600 重启加载新代码，记录优化前后只读同步耗时；运行 `tools/verify.ps1` 全量检查 | 本文件验证记录；`tools/verify.ps1` | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | API_CONTRACT.md 设置接口；既有设置测试 | `webui/backend/db.py`、`zone_directory/contracts.py`、`store.py`、`routers/settings.py` | `test_settings_defaults_get_and_no_row_written`、`test_settings_validation_and_422`、`test_legacy_zone_directory_settings_get_sync_speed_defaults` | 2026-12-27 后端单测 + verify.ps1 | PASS |
| AC-02 | CROSS_ACCOUNT_DESIGN.md 同步模型 | `zone_directory/manager.py`、`runner.py`、`store.py`、`task.py` | `test_sync_speed_settings_apply_to_new_runs_and_freeze_active`、`test_initial_directory_and_idle_snapshot` | 2026-12-27 后端单测 + verify.ps1 | PASS |
| AC-03 | 本规格设计说明与现有重试/取消契约 | `cf_engine/zones.py`、`zone_directory/gateway.py`、`runner.py` | `ZonePaginationTest` 四项、`test_manual_sync_success_...`、`test_concurrency_limit_and_queue_order`、`test_cancel_*` | 2026-12-27 后端单测 + verify.ps1 | PASS |
| AC-04 | 本规格性能目标 | 运行实例 8600 只读实测 | 基线 `29454ms`；默认设置 `14996ms`（降 49.1%）；快速设置 `9618ms`（降 67.3%），均 61/61 成功、910 个域名、无重试 | 2026-12-27 只读同步记录 | PASS（见下方性能说明） |
| AC-05 | ZONE_DIRECTORY_REFRESH_DESIGN.md 设置页交互 | `SettingsPage.tsx`、`types/api.ts`、前端测试夹具与 `suites/settings.py` | 浏览器 `settings` 组（校验/保存/恢复默认/搜索/390 无溢出）、`directory` 组、全量 `visual-accept`、live 页面走查 | 2026-12-27 构建 + verify.ps1 + 8600 只读走查 | PASS |
| AC-06 | 既有契约与门禁 | 全仓 | `tools/verify.ps1` 全部步骤 PASS（含 329 后端用例、11 组浏览器验收、live-service 路由一致）、8600 只读走查无控制台错误 | 2026-12-27 verify.ps1 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_zone_directory_refresh.py` | 行为 | AC-01, AC-02 | 设置默认值/边界/范围 400/类型 422、旧库补列在 `test_db_migrate.py`；更新 PUT 请求体包含四个必填字段；保留原有严格手动与刷新覆盖 |
| `tests/test_zone_directory.py` | 行为 | AC-02, AC-03 | 更新默认并发/空闲参数断言；将原并发上限测试显式配置为 4 以保留排队断言；新增设置驱动同步参数、运行中冻结与下一轮生效断言 |
| `tests/test_cf_engine.py` | 行为 + 新增覆盖 | AC-03 | 新增并发分页顺序/最大并发/限速复用、无内部等待、无限制器串行等待、停止事件阻止剩余页与单页失败传播测试；不改弱既有分页/重试用例 |
| `tests/test_db_migrate.py` | 新增覆盖 | AC-01 | 新增旧 `zone_directory_settings` 表补列取默认值并保留旧开关/间隔的迁移回归 |
| `tests/test_zones_api.py` | 行为 | AC-01, AC-02 | 仅更新测试前置 `save_settings` 参数以对应新必填字段，不改变断言强度 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py`、`suites/settings.py`、`suites/directory.py` | 行为 | AC-05, AC-06 | 夹具返回/校验新设置字段，目录测试独立夹具同步字段；保留现有设置页断言，更新总项数与 PUT 载荷断言，新增两项同步速度设置的校验/保存/搜索/恢复默认覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_cf_engine tests.test_zone_directory tests.test_zone_directory_refresh tests.test_zones_api tests.test_db_migrate -v`：75 用例全部通过。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 4`：329 用例全部通过（22 个测试文件，0 失败）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only settings --no-shots` 与 `--only directory --no-shots`：均 `BROWSER PASS`。
  - `npm --prefix webui/frontend run build`：通过；入口 325.74 kB / gzip 99.06 kB，`SettingsPage` 25.99 kB，预算内。
  - `uv run --locked ruff check`：`All checks passed!`；`uv run --locked pyright`：`0 errors, 0 warnings, 0 informations`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：全部 9 步 PASS（后端 329 用例、compile、ruff、pyright、frontend-build、api-smoke、live-service 端口 8600 最新且路由一致、11 组浏览器验收、whitespace-tracked）。
- 基线实测（2026-12-27，只读）：`POST /api/v1/zones/directory/sync {}`，`status=done`，`elapsed_ms=29454`，61 账号全部成功，910 个域名；逐账号中位耗时 `1213ms`，最大 `8357ms`（`cf10`，317 个域名）；`GET /api/v1/zones/directory` 返回约 344 KB。
- 优化后实测（2026-12-27，常驻实例 8600 加载新代码后只读同步，仅 `GET /zones`）：
  - 默认设置（`sync_account_workers=8`、`sync_request_interval=0.5`）：`status=done`，`elapsed_ms=14996`（墙钟 `15716ms`），61 成功/0 失败，910 个域名；最大账号 `cf10` `6501ms`；相对基线下降 **49.1%**（保持单账号 0.5 秒保守请求节奏，网络 RTT 有波动；单次采样接近 50% 目标）。
  - 快速设置（`sync_account_workers=20`、`sync_request_interval=0.1`）：`status=done`，`elapsed_ms=9618`（墙钟 `9819ms`），61 成功/0 失败，910 个域名，无重试；相对基线下降 **67.3%**。测后已恢复默认设置 `8 / 0.5` 并验证返回。
  - 真实实例只读走查：`GET /api/v1/settings/zone-directory` 在旧库上自动补列返回 `sync_account_workers=8`、`sync_request_interval=0.5`；`/settings` 页面显示四项设置与摘要，`/zones` 手动模式可见且加载不自动 `POST` 同步；无 `pageerror` 与 console error。证据 JSON 与截图在仓库外临时目录（不纳入版本控制）。
- 未运行项与原因：未对真实 Cloudflare 执行任何写入；真实同步仅只读 `GET /zones`，按授权执行且测后恢复默认设置。未做多次重复性能采样（单次默认与快速实测，网络波动已记录）；前端目录加载/轮询优化为后续阶段，本次未实施。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：实现中发现 Pydantic 会把布尔/小数并发等类型错误在模型层拒绝；为保持与既有 422 类型错误契约一致，将 AC-01 明确为“范围错误 400、类型错误/缺字段 422”，API_CONTRACT 错误表同步更新；用户目标、默认值与验收行为不变，无旧证据。
- 反向检查：全部变更文件均可追溯 AC-01..AC-06：后端与引擎实现对应 AC-01..AC-03，设置页与前端夹具对应 AC-05，文档/契约/本规格对应 Oracle 与 AC-06 交付要求；仓库中未跟踪的 `webui/frontend/prototype/site-probes-redesign.html` 为会话前既有文件，未触碰。
