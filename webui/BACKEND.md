## 后端架构与扩展指南

本文是后端模块职责、依赖方向、状态归属与扩展步骤的正本。接口字段与状态机以 [API_CONTRACT.md](API_CONTRACT.md) 为准，关键取舍记录在 [DECISIONS.md](DECISIONS.md)。

### 运行形态

- 单个 FastAPI 应用进程（Uvicorn 单 worker）托管 `/api/v1` 与构建后的前端静态文件；单进程是当前任务管理器、扫描任务、代理配置和缓存的内存态前提。
- 引擎是根目录 `cf_engine/` 包，由 `engine_adapter` 直接导入公开 API 并提供受控函数；后端其他模块不直接导入 `cf_engine`。配置、文件解析与协议错误在适配层转为 `EngineError`，由应用层映射为 `502`。
- 持久化使用标准库 `sqlite3`(WAL，配置同目录 `cf_web.db`)，保存任务终态历史、审计、跨账号域名目录快照与自动拉取设置（`zone_directory_accounts`、`zone_directory_settings`）以及网站拨测站点/设置/出口代理/轮次/运行项/站点结果；其余运行状态驻内存，服务重启后失效并返回明确错误或在页面提示重新提交。目录快照、目录自动拉取设置、网站拨测持久化数据与配置指纹在重启后恢复并对账；网站拨测服务启动时把仍为 `running`/`cancelling` 的持久化轮次标为 `interrupted`、未完成项标 `cancelled` 并写明“服务重启中断，未执行”，保留已完成项供查看与重试。

### 模块职责

| 模块 | 职责 | 不应承担 |
| --- | --- | --- |
| `cf_engine/` | 仓库自有 Cloudflare 引擎包：`constants`/`config`/`domain`/`log_bus`/`models`/`failures`/`backup`/`rate_limit`/`proxy`/`client`/`zones`/`dns`/`email_routing`/`batch_core`/`batch_update`/`batch_manage`/`batch_add`/`provision`/`updater`；`CloudflareDNSUpdater` 由传输基类按领域操作逐层继承组合 | FastAPI/HTTP 类型、Web 会话状态、任务历史持久化 |
| `webui/backend/app.py` | 创建 FastAPI 应用、注册路由、422 字符串化、领域异常与 `EngineError` 到 HTTP 的统一映射、SPA 静态回退与防路径穿越 | 业务逻辑、账号或引擎调用 |
| `webui/backend/routers/` | HTTP 适配：鉴权依赖、查询参数与领域请求模型、状态码、`response_model`、模块特有异常到 HTTP 的映射；含 `settings.py`（`/api/v1/settings/zone-directory`） | 跨模块业务编排、直接构造引擎对象或导入 `cf_engine` |
| `webui/backend/errors.py` | 领域异常类型：`InvalidInputError`(400)、`NotFoundError`(404)、`StateConflictError`(409)，基类携带面向用户的中文 `detail` | FastAPI/HTTP 类型或具体 HTTP 响应 |
| `webui/backend/services/` | 可复用业务能力：账号、记录缓存/校验与模型、zone 目录门面与删除、任务提交编排、跨账号查找（单域名 `find.py`、批量清单解析/任务与 `FindBatchManager` `find_batch.py`）、邮箱转发、代理配置与只读可用性探活（`proxy.py`：最多 4 并发经代理 HTTPS 访问 Cloudflare 探活地址，固定错误摘要，不改配置/内存池）；错误以领域异常或 `EngineError` 表达 | 直接依赖 FastAPI 类型或 `HTTPException` |
| `webui/backend/jobs/` | 任务领域包：`contracts` 请求/响应模型与参数校验、`models` 任务状态与 CSV、`context` 线程日志上下文、`manager` 线程池与历史落盘、`runner` 模式分发与 provision 执行 | 让路由直接访问任务私有锁或引擎对象 |
| `webui/backend/zone_batches/` | 批量建域完整领域切片：`contracts` 请求/响应模型与校验、`gateway` 引擎网关、`task` 状态机、`runner` 执行器、`manager` 注册表与线程池 | 被前端状态或页面布局反向渗透 |
| `webui/backend/zone_removals/` | 跨账号域名移除完整领域切片：`contracts`/`list_contracts` 请求/快照模型与校验、`gateway` 引擎网关（fresh zone 列表、规范化、删除与错误分类）、`task`/`list_task` 状态机（待迁移移除复用 MovedRemovalTask；按清单移除新增 ListRemovalTask 与清单匹配/未匹配结算）、`runner`/`list_runner` 执行器、`manager`/`list_manager` 注册表与线程池、`list_parse` 清单解析与账号归一 | 被前端状态或页面布局反向渗透 |
| `webui/backend/zone_directory/` | 跨账号域名目录完整领域切片：`contracts` 目录/同步/设置/刷新任务/导出任务/按清单匹配模型、`store` 内存与 SQLite 写穿快照、自动拉取策略与动态 TTL、账号单飞锁、严格手动读取与所选条目刷新/失效、`gateway` fresh zone 列表/单 zone 读取/重试日志映射/域名与详细字段规范化/邮箱转发摘要网关、`selection` 按清单解析/账号归一/只读目录匹配、`task`/`runner`/`manager` 目录同步状态机与 4 账号并发执行、`refresh_task`/`refresh_runner`/`refresh_manager` 所选域名刷新任务（单活动、4 并发、取消/重试、最近 20 终态）、`export_task`/`export_runner`/`export_manager` 在线详细导出任务（`ze-*` 单活动、账号发现与逐项导出、取消/重试/下载、最近 20 终态）、`csv_export` 统一详细 CSV 列/行渲染与文件名；契约见 [CROSS_ACCOUNT_DESIGN.md](CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](ZONE_DIRECTORY_REFRESH_DESIGN.md)、[ZONE_LIST_SELECTION_DESIGN.md](ZONE_LIST_SELECTION_DESIGN.md) 与 [ZONE_EXPORT_DESIGN.md](ZONE_EXPORT_DESIGN.md) | 直接依赖 FastAPI 类型、让路由访问引擎对象或第二套 zone 缓存 |
| `webui/backend/site_probes/` | 网站拨测独立领域包：`contracts` 模型/枚举与特征常量、`normalize` 主机名/探测路径与文本/CSV 解析、`checker` 默认基础方式先 HEAD 探测路径/健康路径（正常非 5xx 响应跳过 DNS 与首页，无响应或无挑战 5xx 补查 DoH）与进阶方式 DoH + 探测路径 + 可选首页探测（只读响应头、HEAD/GET 条件回退、明确反爬挑战识别与代理测试）及判定、`discovery` 本机代理进程/配置/控制 API 只读发现与 DoH 候选验证、`egress` 出口/探测方式/路径优先级解析/代理校验冻结、`store` 站点/轮次/运行项/历史 SQLite 读写与启动中断恢复、`task`/`runner`/`manager` 批量单活动与单站 FIFO 队列双通道（`lane=batch|single`）/主机级占用/`single_probe_concurrency` 动态派发/`all` 未拨测优先（范围 `all`/`selected`/`hosts`）、创建即持久化与逐项落库、冻结并发/取消/重试/轮次列表详情/启动恢复、拨测代理保存/测试/发现、`scheduler` 定时线程（单站占用重叠时保留到期时间等下个 tick 重试）；契约与设计见 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md) | 依赖 FastAPI 类型、导入 `cf_engine`、在结果/日志/审计中保存代理凭据或响应正文 |
| `webui/backend/engine_adapter.py` | 导入 `cf_engine` 公开 API、`EngineError` 包装、账号读取与脱敏、元信息/速度档位/域名规范化/代理/CSV 字段等受控函数、updater 构造(含重试与显式域名)、任务结果/失败汇总/provision 辅助、记录与邮箱转发基础调用（含严格只读 Email Routing 摘要、设置读取容错、catch-all 归一化与启停、停用、子地址设置、命名规则读取/创建/更新/删除及 `editable/read_only_reason` 计算）、显式日志监听器与受控传输入口(`api_request`)；唯一导入 `cf_engine` 的后端模块 | 承载具体领域任务状态机；让路由、服务与任务执行器直接拿到引擎对象或模块 |
| `webui/backend/deps.py` | 进程级依赖单例：配置路径、口令/认证记录、代理池与配置、任务/扫描/批量/待迁移移除/按清单移除/目录/刷新任务/导出任务/拨测管理器与拨测定时调度器、账号读取入口；`configure` 可重复调用并在配置路径切换时重置目录/刷新/导出任务管理器与拨测管理器/定时线程 | 存储业务结果或跨请求缓存业务数据 |
| `webui/backend/db.py` | SQLite 初始化、增量补列与表结构迁移、任务历史、审计、目录快照与自动拉取设置（`zone_directory_settings`）读写、网站拨测站点/轮次/运行项/站点结果/设置/代理读写和 30 天清理 | 领域状态机或 HTTP 错误映射 |
| `webui/backend/auth.py`、`auth_store.py` | `X-Auth-Token` 校验依赖；PBKDF2 哈希口令文件读写与原子替换 | 多用户、角色或会话管理 |
| `webui/backend/pagination.py` | 服务端分页辅助与泛型 `Page[T]` 响应模型 | 领域专属字段或业务校验 |
| `webui/backend/log_events.py` | 把引擎日志解析为任务时间线事件 | 修改引擎输出格式 |
| `start_web_ui.py` | 进程启动参数、口令与代理初始化、日志落盘、Uvicorn 启动 | 请求期业务逻辑 |

### 依赖方向与接口规则

允许的依赖方向：

- `routers` → 鉴权/`deps`、领域请求与响应模型、`services` 或领域包。
- `services` / 领域包 → `engine_adapter` 或领域 `gateway` → `cf_engine`；持久化走 `db`/`auth_store`。网站拨测是独立探测板块，只经 `requests` 访问 DoH 与目标站点，不导入 `cf_engine`；使用独立持久化的拨测代理表并在轮次创建时冻结已启用代理快照，不复用 Cloudflare API 的全局代理配置。Cloudflare API 出口代理的只读可用性探活在 `services/proxy.py` 经 `requests` 访问固定探活地址（`trust_env=False`、证书校验、固定错误摘要），不导入 `cf_engine`，不修改配置与内存代理池。
- 领域模块内部保持单向依赖，例如任务由路由调用 `services/jobs` 与 `jobs` 包，批量建域由路由调用 `manager`，`runner` 驱动 `task` 状态机，只有 `gateway` 接触 `engine_adapter`；网站拨测由路由与 `scheduler` 调用 `SiteProbeManager`，`manager` 提交 `runner` 驱动 `ProbeRun` 与 `ProbeChecker`，并经 `store`/`db` 持久化轮次与逐项快照。

新增代码必须遵守：

- API 行为以契约为准：先更新 `API_CONTRACT.md` 与契约测试；路由声明 Pydantic 请求模型与 `response_model`；错误统一为 `{"detail": "中文原因"}`，业务校验失败用 `400`，资源不存在/失效用 `404`，状态冲突用 `409`，上游配置或引擎初始化失败用 `502`。
- 路由薄、领域厚：长任务、状态机、取消/继续/重试与计数放在领域模块；路由不直接导入 `cf_engine`，不直接读写任务私有锁或引擎全局变量。
- **FastAPI 继续作为唯一 Web 框架**；领域模块与服务层不依赖 FastAPI 类型，也不直接抛 `HTTPException`。通用业务失败使用 `errors.py` 的 `InvalidInputError`、`NotFoundError`、`StateConflictError`，`app.py` 统一映射为 `400/404/409` 与 `{"detail": ...}`；`engine_adapter.EngineError` 未在调用点转成输入错误时统一映射为 `502`。模块特有错误可在路由内映射(批量建域的路由映射是参考实现)。
- 新增强制约束前先验证能拦住真实错误，启发式检查只提示；测试与契约必须一起更新。

### 状态归属与生命周期

| 状态 | 归属 | 生命周期 | 失效或恢复方式 |
| --- | --- | --- | --- |
| 账号配置、口令 | `deps.py` 与 `auth_store.py` | 进程启动加载，口令可在页面修改并写哈希文件 | 重启后按启动参数/口令文件恢复 |
| 代理列表、总开关与单项开关 | `deps.py` 内存配置与引擎 `ProxyPool` | 仅当前进程；进行中任务保留原代理池 | 重启恢复启动参数或直连 |
| 批量任务、批量建域任务、待迁移移除任务、按清单移除任务、查找扫描（单域名/批量） | `jobs.manager.JobManager`、`zone_batches.manager.ZoneBatchManager`、`zone_removals.manager.MovedRemovalManager`、`zone_removals.list_manager.ListRemovalManager`、`services.find.FindScanManager`、`services.find_batch.FindBatchManager` | 内存保存；批量建域、待迁移移除、按清单移除与查找保留最近若干终态任务 | 重启或淘汰后失效，前端提示重新提交/查找/重新扫描 |
| 网站拨测轮次、站点/设置/出口代理/运行项/历史与定时调度 | `site_probes/manager.py`、`site_probes/scheduler.py`、`site_probes/store.py`、`db.py` | 批量单活动、单站活动映射/FIFO 队列/执行池、主机占用集合与最近 20 个终态快照驻内存；站点、设置（含 `single_probe_concurrency`）、独立拨测代理、轮次（含 `lane`）、逐项运行项与站点结果持久化 SQLite（历史保留 30 天），轮次创建即写入轮次与全部运行项并逐项落库；定时线程随 FastAPI 应用生命周期启停 | 服务启动把两种通道运行中/取消中轮次标为 `interrupted`、未完成项记 `cancelled` 并写明“服务重启中断，未执行”，已完成项保留并可在“拨测记录”查看/重试（内存队列与占用清空）；删除站点仅删除站点与其站点结果，轮次与运行项快照保留 |
| zone 目录快照、同步运行、刷新任务与导出任务 | `zone_directory/store.py`、`zone_directory/manager.py`、`zone_directory/refresh_manager.py`、`zone_directory/export_manager.py`；单账号门面 `services/zones.py` | 目录快照（含 zone 详细扩展字段与逐条 `synced_at`）与自动拉取/同步速度设置写穿 SQLite（`zone_directory_accounts`、`zone_directory_settings`），快照按账号长期保留（新鲜期动态取设置间隔，默认 60 分钟，读取时按配置对账，写操作精确移除或失效）；同步运行快照驻内存并保存最近一次完成运行；刷新任务与导出任务均单活动、最多 4 并发、保留最近 20 个终态任务，服务重启后目录与设置从 SQLite 恢复、同步状态回到 `idle`、刷新/导出任务查询返回 `404`；离线详细导出只读快照存储不访问 Cloudflare | 设置保存即生效；显式同步与重试、开启后懒加载自动同步、严格手动只读缓存与 `409`、所选刷新按 `zone_id` 精确更新条目并把目标条目 `synced_at` 更新为刷新完成时间（其他条目与账号级时间不变）或在确认不存在时移除失效条目、单条删除精确移除、建域/待迁移移除/任务收敛失效、配置变化丢弃指纹不匹配快照、在线导出不写目录快照 |
| 记录列表缓存 | `services/records.py` | 内存 TTL 缓存 30 秒 | 写入、任务执行与邮箱转发完成/停用等写入后失效，显式刷新绕过 |
| 任务历史与审计 | `db.py` SQLite | 跨重启保留 | 增量迁移；已有数据库缺列自动补齐 |
| 导出、快照、日志、口令文件 | 配置文件同目录或用户配置目录 | 文件系统 | 不进入仓库；按部署/安全文档保护 |

异步任务约定：

- 使用显式线程池执行阻塞引擎调用，避免在 `async def` 中直接阻塞；共享状态更新必须持锁，对外只输出契约定义的快照。
- 取消通过 `Event` 传到引擎可中断等待点；取消不撤销已创建资源，已开始请求按实际结果记为成功或取消，排队项转取消。
- 任务收敛写审计失败不影响结果；每个执行轮次结束按需失效相关缓存。
- 如果扩展为跨重启持久化、多进程或多实例，先写设计说明与决策：把任务与队列状态落 SQLite/外部队列，再考虑 worker 进程；不要只在现有全局变量上加锁。

### 扩展步骤

1. **先定规格、契约与决策**：按 [SPEC_WORKFLOW.md](SPEC_WORKFLOW.md) 记录变更范围、AC、Oracle 与任务/验证追踪（已有设计文档与契约直接引用）；更新 `API_CONTRACT.md` 的请求/响应字段、状态、错误码、范围与不变量，必要时更新 `FEATURES.md` 和 `DECISIONS.md`；同步契约测试设计。
2. **后端实现**：新领域建独立包(模型与校验、网关、状态/执行、管理器)；已有领域扩展放入对应 `services/`、领域包与路由。需要新引擎能力时先在 `cf_engine/` 对应领域模块实现并导出，再在 `engine_adapter` 或领域 `gateway` 中补受控方法，不把逻辑写进路由或引擎调用方。
3. **错误、状态与恢复**：明确失败分类、可重试语义、取消/继续行为、缓存失效、审计和重启后的外部表现；后台任务对外提供可轮询快照，不伪造进度或结果。
4. **测试与前端接线**：补后端单测(假客户端/假 updater、错误与状态边界、契约不变量)；新增或修改前端调用时更新 `webui/frontend/src/types/api.ts` 与 `webui/frontend/src/api/hooks/` 对应模块，并让 `tests/test_webui_api_paths.py` 通过；需要界面状态时补 `webui/frontend/tests/browser_accept.py` 的路由拦截场景。
5. **验证与同步文档**：运行 `tools/verify.ps1`(或说明未运行浏览器验收的原因)；实现、契约、使用说明与决策保持同步。

### 测试与验证入口

| 入口 | 覆盖 |
| --- | --- |
| `tools/verify.ps1` | 后端 unittest、compileall、Ruff、Pyright、前端构建与入口体积门禁、`web_smoke.ps1` API 冒烟、Playwright 浏览器验收、跟踪文件空白检查；按依赖并行（默认上限 4，`-Jobs` 可调）并按步骤前缀实时输出日志与每步耗时 |
| `tools/run_backend_tests.py` | 自动发现并运行 `tests/test_*.py`，默认按测试文件多 worker 并行（`--jobs` 可调/回退串行），输出逐用例耗时、最慢用例与最慢模块汇总 |
| `tests/test_cf_engine.py` | 引擎包领域规则、失败分类与最终结论、自适应限速器、代理池、配置读取错误与 429 重试/异常记录 |
| `tests/test_zone_batch_tasks.py` | 批量建域契约、生命周期、取消/继续/重试、边界值、限流重试日志映射、管理器淘汰 |
| `tests/test_zone_directory.py` | 跨账号域名目录：快照缓存与 SQLite 持久化、新鲜度与对账、同步并发/取消/重试/不变量、统一读取与失效、目录 CSV 响应头 |
| `tests/test_zone_directory_refresh.py` | 目录自动拉取与同步速度设置（默认值/校验/旧库补列/重启恢复/运行参数冻结）、严格手动模式、单 zone 适配原语、所选域名刷新任务校验/并发/取消/重试/持久化/404、失效条目移除（1001 跨账号迁移、404、写库失败、非移除错误保留旧行）与管理器保留 |
| `tests/test_zone_export.py` | 域名详细导出契约：在线导出任务创建校验/账号发现并发与账号恢复重试/所选详情与邮箱摘要/失败错误行/取消/下载/404、离线全部与所选导出过滤/覆盖响应头/旧快照缺字段/缺失行错误/无快照 409、快照详细字段扩展与刷新写穿、Email Routing 摘要适配 |
| `tests/test_zone_directory_match.py` | 目录按清单匹配契约：文本/CSV 解析与清理开关、重复/无效行与 2MB/500 上限、账号范围与未同步账号、四类未命中原因、目录顺序与只读不写缓存、路由错误码与 422 字符串 `detail` |
| `tests/test_zone_removal_tasks.py` | 待迁移域名跨账号移除契约：扫描、预览确认、删除前状态复核、跳过、取消/重试、审计/缓存与快照不变量 |
| `tests/test_zone_list_removal_tasks.py` | 按清单移除域名契约：清单解析预览、CSV account 列、账号/范围匹配、未匹配四类原因、确认复核删除、取消/重试、审计/缓存与任务淘汰 |
| `tests/test_site_probes.py` | 网站拨测契约：主机名/探测路径/CSV 规范化、DoH 主备与判定矩阵、默认基础方式正常跳过 DNS 与首页（`dns.status=skipped`）/无响应或无挑战 5xx 补查 DoH 归因/显式进阶方式与 HEAD 回退/仅响应头读取、单站合计 `elapsed_ms` 与旧结果补齐、明确反爬挑战原因提示、并发设置与冻结、单站/批量双通道与 `lane` 判定、主机级占用与 409 冲突、单站 `single_probe_concurrency` FIFO 排队与动态调大/调小、`all` 未拨测优先排序、单站取消与重启 `interrupted` 保留 `lane`、停放特征、来源与单站覆盖、批量导入返回、`all`/`selected`/`hosts` 范围与单次出口、独立拨测代理保存/测试/脱敏/本机发现与代理校验、轮次创建即持久化/逐项落库/取消部分结果/失败与未完成重试/冻结参数沿用/已删除站点重试/轮次列表筛选分页与详情/删除站点保留快照/启动中断恢复/30 天清理、存储失败、定时调度（单站主机占用下个 tick 重试）与 API 错误码 |
| `tests/test_zones_api.py` | zone 列表、nameservers、催激活与单账号域名移除接口 |
| `tests/test_records_api.py`、`tests/test_find_scan.py`、`tests/test_find_batch_scan.py`、`tests/test_webui_email_routing.py`、`tests/test_webui_proxy.py` | 记录 CRUD/缓存与模型校验、跨账号查找（单域名与批量清单解析/任务/取消/继续/限流并发）、邮箱转发账号注册邮箱/目标地址/状态扩展/启停/子地址/catch-all/规则契约、代理配置与只读可用性测试契约/探活错误分类 |
| `tests/test_webui_auth.py`、`tests/test_db_migrate.py`、`tests/test_log_events.py` | 访问口令与持久化、SQLite 迁移、任务日志事件解析 |
| `tests/test_webui_extra.py` | 增量端点回归、服务层领域异常类型、应用层 `400/404/409/502` 映射、日志监听 |
| `tests/test_jobs_runner.py` | 任务执行器经适配层的 updater 构造、重跑过滤、失败汇总、provision 结果映射与后端模块不得直接导入 `cf_engine` 的守卫 |
| `tests/test_webui_api_paths.py` | 前端源码中的 `/api/v1` 路径与后端 OpenAPI 路由表一致性、全 JSON 响应声明 schema |
| `webui/frontend/tests/browser_accept.py` | 浏览器验收入口与生命周期；固定样本/mock 在 `browser_accept_lib/fixtures*.py`，共享页面辅助在 `page_helpers.py`，按业务域用例在 `browser_accept_lib/suites/`；拦截 `/api/v1` 不访问 Cloudflare |
