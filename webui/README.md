# WebUI

后端位于 `webui/backend/`，前端位于 `webui/frontend/`（Vite + React + TypeScript 单页应用）。

前端源码与构建产物在 `webui/frontend/`；依赖、首次部署、升级与回滚见 [DEPLOY.md](DEPLOY.md)。后端模块职责、依赖方向与扩展步骤见 [BACKEND.md](BACKEND.md)，后端接口契约见 [API_CONTRACT.md](API_CONTRACT.md)，功能清单见 [FEATURES.md](FEATURES.md)，前端结构与验收覆盖见 [frontend/README.md](frontend/README.md)。

## 启动（后台，不占 shell）

以下命令假定已按 [DEPLOY.md](DEPLOY.md) 执行 `uv sync --locked` 并构建 `webui/frontend/dist/`。

```powershell
.\serve-webui.ps1                        # 启动 8600（Hidden 后台，shell 立即返回；已在跑则复用）
.\serve-webui.ps1 -Status                # 快查 8600（进程 PID + 端口探活 + meta）
.\serve-webui.ps1 -Restart               # 重启 8600（配置/绑定/代理保持现状；优先复用口令文件，否则复用当前口令）
$env:CF_WEB_PASSWORD = '<pwd>'
.\serve-webui.ps1 -Restart -Lan          # 重启并绑定 0.0.0.0 对外分享（无口令拒绝）
.\serve-webui.ps1 -Restart -NoLan        # 重启并切回仅本机（保留口令文件或当前口令）
.\serve-webui.ps1 -Restart -NoLan -NoPassword  # 切回仅本机并停用口令（口令文件归档为 .disabled-<时间戳>）
.\serve-webui.ps1 -Port 8601 -Status     # 查别的端口（Status/Stop/Restart 均可组合 -Port）
.\serve-webui.ps1 -Port 8601             # 在 8601 启动另一个实例
.\serve-webui.ps1 -Ports                 # 列出本机所有 WebUI 服务（只读）
.\serve-webui.ps1 -RestartAll            # 重启本机所有 WebUI 服务（逐个模式保持）
.\serve-webui.ps1 -Logs -Lines 100       # 看 webui.log 末尾（Hidden 启动排障全靠它）
.\serve-webui.ps1 -Stop                  # 停掉 8600 上的服务（按端口精确匹配）
```

- 端口空闲直接拉起并等待就绪；已是本服务则复用；被别的程序占用则询问新端口（回车自动顺延）。
- 局域网访问：启动后浏览器首次请求会收到 401，页面显示访问口令输入框；输入 `-Password` 或 `CF_WEB_PASSWORD` 的初始口令后写入 `localStorage`（`cf_token`），刷新免输。登录后顶栏钥匙图标可修改口令，新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外），重启后仍生效，其他设备旧口令立即失效。服务是 HTTP 明文，只应在可信局域网使用；防火墙、忘记口令与切换回本机见 [USAGE.md](USAGE.md#局域网访问)。
- 改了后端代码（`cf_engine/`、`webui/backend/`、`start_web_ui.py`）后必须 `-Restart`；`-Status` 或复用已有服务时会对比代码修改时间与进程启动时间，可能过期时给出提示。前端 `dist` 每次请求从磁盘读取，重新构建后刷新页面即可，不必重启。
- 日志 `webui.log`（`--log-file` 追加，超 512KB 转 `.1` 备份，无 ANSI 着色）；Hidden 进程不保证跨会话存活，每次先 `-Status` 确认。
- 直接前台启动仍可用（仅调试用）；日常用 `serve-webui.ps1`。网站拨测需要部署到可访问目标网站的服务器时，按 [DEPLOY.md](DEPLOY.md#linux-部署与-systemd-守护) 在 Linux 上用 `start_web_ui.py` 与 systemd 运行。

## 前台启动（仅调试）

```powershell
uv run --locked python start_web_ui.py --config <config-dir>/cf_config.json --port 8600
# 对外监听必须设口令
uv run --locked python start_web_ui.py --host 0.0.0.0 --port 8600 --password <pwd>
# 或使用已有口令文件（不存在时先加 --password 启动一次，页面修改后会写入）
uv run --locked python start_web_ui.py --host 0.0.0.0 --port 8600 --auth-file <path>/auth.json
```

- 默认仅监听 `127.0.0.1`；对外无口令拒绝启动。
- 口令走请求头 `X-Auth-Token`；前端在 401 时显示访问口令页，成功后写入 `localStorage`（`cf_token`）。页面修改口令后写入用户配置目录的 `cf_dashboard/auth.json`（PBKDF2 哈希）；直接启动可用 `--auth-file <path>` 指定该文件。
- 全局代理仅驻内存：启动参数 `-P URL` / `--proxy-file` 预设初始列表，或在页面顶栏“代理”/侧栏页脚打开设置后增删代理、切换总开关与单项开关；总开关关闭时只保存不启用。不写配置文件，重启恢复启动参数。审计只记数量、开关与模式。

## 架构

```mermaid
flowchart LR
    UI["前端单页应用<br>webui/frontend/dist"] --> API["FastAPI /api/v1"]
    API --> MGR["jobs 包：JobManager 线程池<br>log 分流/三级进度/verdict"]
    API --> ZB["ZoneBatchManager<br>后台建域任务/逐项快照"]
    API --> ZR["MovedRemovalManager<br>跨账号待迁移移除任务"]
    API --> ZLR["ListRemovalManager<br>按清单移除任务"]
    API --> ZD["ZoneDirectoryManager<br>目录快照与单活动同步"]
    API --> ZR2["ZoneRefreshManager<br>所选域名刷新任务 zf-*"]
    API --> ZX["ZoneExportManager<br>在线详细导出任务 ze-*"]
    ZR2 --> ZSTORE
    ZX --> ZDGW
    API --> SP["SiteProbeManager<br>单活动轮次 / 重试 / 启动恢复"]
    SCHED["SiteProbeScheduler<br>定时线程"] --> SP
    SP --> SPSTORE["SiteProbeStore<br>站点 / 设置 / 出口 / 轮次 / 项 / 结果"]
    SP --> SPRUN["ProbeRunner<br>冻结并发（默认 32）+ 逐项冻结参数"]
    SPRUN --> SPCHK["ProbeChecker<br>DoH + 探测路径 + 可选首页"]
    SPCHK --> NET["DoH 服务与目标站点"]
    MGR --> ENG["engine_adapter 受控适配<br>cf_engine 包"]
    ZB --> GW["zone_batches 领域网关<br>限速/重试/错误分类"]
    ZR --> ZGW["zone_removals 领域网关<br>复核/删除/限速"]
    ZD --> ZDGW["zone_directory 网关<br>4 账号并发/单飞/重试映射"]
    ZD --> ZSTORE["ZoneSnapshotStore<br>内存快照 + 账号单飞锁 + 动态 TTL"]
    ZSTORE --> DB
    SPSTORE --> DB
    GW --> ENG
    ZGW --> ENG
    ZDGW --> ENG
    ENG --> CF["Cloudflare REST API"]
    API --> DB[("sqlite cf_web.db<br>jobs_history/audit_log<br>zone_directory_accounts/settings<br>site_probe_* 表")]
    API --> SPA["SPA 回退防穿越"]
```

批量建域任务由 `ZoneBatchManager` 在进程内管理，`zone_batches` 领域网关把并发、请求间隔与重试参数传给引擎模块并映射逐项状态；待迁移域名移除任务由 `MovedRemovalManager` 在进程内管理，按清单移除任务由 `ListRemovalManager` 在进程内管理，二者复用 `zone_removals` 领域网关的 fresh zone 列表读取、复核删除与错误分类，并各自保留任务状态机与淘汰额度。跨账号查找由 `FindScanManager`（单域名兼容接口）与 `FindBatchManager`（域名清单批量任务）分别管理：批量任务按账号复用客户端与限速器、全局并发不超过速度档位 `account_workers`，按域名汇总命中/未找到/失败/未检查，支持命中即停、取消与继续未检查账号，任务快照驻内存并保留最近 20 个终态任务。这些任务与逐项结果都不落库，服务重启后失效并返回 `404`。跨账号域名目录由 `ZoneDirectoryManager` 与 `zone_directory` 领域包管理：按账号快照写穿 SQLite `zone_directory_accounts`，自动拉取开关、间隔与同步速度（账号并发默认 8、账号内请求间隔默认 0.5 秒）持久化于 `zone_directory_settings`（默认关闭为严格手动模式，开启后为按访问触发的过期懒加载，不新增后台定时器），单账号读取与目录同步共用账号单飞锁；同一时间最多一个同步运行、账号并发与请求间隔在创建时从设置冻结，单账号多页读取最多 4 个分页请求并发且共用账号限速器，运行快照驻内存并在重启后回到 `idle`。所选域名刷新由 `ZoneRefreshManager` 管理（单活动任务、最多 4 并发、按账号复用客户端与限速器，单 zone 读取经 `engine_adapter` 解包 `result`，仅精确更新目标目录条目并把目标条目 `synced_at` 更新为刷新完成时间或移除确认已不在该账号的失效条目，其他条目与账号同步时间保持不变；终态快照保留最近 20 个，重启后查询 `404`）。域名详细导出由 `ZoneExportManager` 管理在线导出任务（`ze-*` 单活动、最多 4 并发，读取全部已配置账号或所选域名的 zone 详细字段与 Email Routing 摘要，支持取消、重试、下载、刷新恢复与 404 失效，不写目录快照）；离线详细导出直接读取目录快照并携带条目 `synced_at`（旧快照缺失条目时间时回退账号 `synced_at`），不访问 Cloudflare。网站拨测由 `SiteProbeManager`、`SiteProbeScheduler`、`SiteProbeStore`、`ProbeRunner`、`ProbeChecker` 与 `egress`/`discovery` 模块组成独立 `site_probes` 领域包：站点（含来源与单站覆盖）、设置、独立拨测代理、轮次、逐项运行项与站点结果写入 SQLite `site_probe_*` 表，活动轮次与最近 20 个终态快照驻内存；轮次创建即持久化轮次与全部运行项并冻结 DoH、基准/单站/单次出口、并发与每项生效探测方式/路径参数，逐项完成落库，终态写入站点结果并清理 30 天前历史；服务启动把仍为 `running`/`cancelling` 的轮次标为 `interrupted` 并保留已完成项，可在“拨测记录”查看与重试。运行控制只做“取消 + 重试 `probe_error`/未完成项”，重试新建关联轮次并沿用原轮次冻结参数，不重开终态轮次。DoH/HTTP 探测不导入 `cf_engine`，默认基础方式只做一次探测路径 HEAD（非 5xx HTTP 响应或明确挑战响应即正常，正常响应跳过 DNS 与首页且不读正文，支持单站健康检查路径），无响应或无挑战 5xx 时补查 DoH 归因（5xx 不再默认判正常），显式启用 `head`/`standard` 进阶方式时才先做 DNS 并请求首页参考/正文；明确反爬挑战只写原因提示、不执行脚本、不绕过；站点清单/卡片与详情提供“打开网站”新标签外链，并展示各阶段与单站合计耗时；拨测出口独立于 Cloudflare API 代理，默认出口、单站覆盖与单次选择统一遵循“需要代理则至少一个启用代理，否则拒绝且不回退直连”；出口配置页可按需只读发现本机代理进程、mihomo 运行时配置与回环控制 API 的 HTTP 候选（默认按本机候选可用处理并标注未验证，开启 `verify_connectivity=true` 时全部并发经 DoH 验证），前端将最近一次结果缓存在当前浏览器 localStorage 并显示更新时间，不写后端数据库、审计或泄露凭据。模块职责、依赖规则、状态归属与扩展步骤见 [BACKEND.md](BACKEND.md)，缓存与同步设计见 [CROSS_ACCOUNT_DESIGN.md](CROSS_ACCOUNT_DESIGN.md)，批量域名查找设计见 [CROSS_ACCOUNT_FIND_DESIGN.md](CROSS_ACCOUNT_FIND_DESIGN.md)，自动拉取设置与所选刷新设计见 [ZONE_DIRECTORY_REFRESH_DESIGN.md](ZONE_DIRECTORY_REFRESH_DESIGN.md)，域名详细导出设计见 [ZONE_EXPORT_DESIGN.md](ZONE_EXPORT_DESIGN.md)，按清单移除设计见 [ZONE_LIST_REMOVAL_DESIGN.md](ZONE_LIST_REMOVAL_DESIGN.md)，按清单勾选设计见 [ZONE_LIST_SELECTION_DESIGN.md](ZONE_LIST_SELECTION_DESIGN.md)，跨域名批量工具设计见 [ZONES_BULK_TOOLS_DESIGN.md](ZONES_BULK_TOOLS_DESIGN.md)，拨测设计见 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md)，域名邮箱设置与转发设计见 [EMAIL_ROUTING_DESIGN.md](EMAIL_ROUTING_DESIGN.md)（`services/email_routing.py` 统一编排账号目标验证与校验、域名设置、catch-all 与命名规则读写，`engine_adapter` 归一化规则可编辑判定，启用/停用后失效记录缓存）。

```mermaid
sequenceDiagram
    participant U as 浏览/操作页
    participant A as FastAPI
    participant J as JobManager
    participant E as 引擎 batch_*
    U->>A: POST /api/v1/jobs（校验：范围/快照+DELETE/SSL）
    A->>J: submit（preview/execute）
    J->>E: 每账号 updater + progress_cb
    E-->>J: zone done/error/cancelled
    J->>J: verdict + 失败清单（上限2000）
    U->>A: GET jobs/{id}/logs?offset + failures.csv
```

## 接口

- 唯一接口前缀 `/api/v1`：`meta/auth/password(POST)/accounts/proxy(GET|PUT)|proxy/test(POST)/settings/zone-directory(GET|PUT)/site-probes(sites[GET|POST]|sites/bulk|sites/bulk-status|sites/bulk-delete|sites/{id}[PATCH|DELETE]|sites/{id}/history|runs[POST|GET]|runs/{id}|runs/{id}/cancel|runs/{id}/retry|settings[GET|PUT]|proxy[GET|PUT]|proxy/test|proxy/discover)/zones(status|csv|directory|directory/sync[GET|POST]|directory/sync/cancel|directory/refresh-tasks[POST]|directory/refresh-tasks/{id}[GET]|directory/refresh-tasks/{id}/cancel|directory/refresh-tasks/{id}/retry|directory.csv|batch-tasks[POST|GET]|batch-tasks/{id}[/cancel|continue|retry]|moved-removal-tasks[POST|GET]|moved-removal-tasks/{id}[/confirm|cancel|retry]|list-removal-preview|list-removal-tasks[POST|GET]|list-removal-tasks/{id}[/confirm|cancel|retry])/records(GET/POST/PATCH/DELETE/bulk-delete/bulk-update/bulk-restore/import/export/refresh)/email-routing(addresses|status|complete|disable|settings|catch-all|rules[|{rule_id}])/find(scans(POST|GET|cancel|continue)|domains-preview|batch-scans(POST|GET|{id}[/cancel|continue]))/zones/activation-check/jobs/jobs/{id}[/logs|results|failures|anomalies|failures.csv|anomalies.csv|cancel|zones|exports|exports/{n}|rerun|execute]/resume-preview/resume-upload/whitelist-upload/history/audit`。
- 网站拨测：`/api/v1/site-probes/sites` 提供站点清单与最新结果摘要（含来源与单站覆盖），`/sites/bulk`、`/sites/bulk-status`、`/sites/bulk-delete` 与 `/sites/{id}`、`/sites/{id}/history` 提供导入、批量操作、编辑、移除与站点历史；`/runs` 支持 `all`/`selected`/`hosts` 范围与单次出口选择，`/runs` 列表分页筛选、`/runs/{id}` 轮询或读取持久化详情、`/runs/{id}/cancel` 取消、`/runs/{id}/retry` 重试失败/未完成项；`/settings` 读写定时、默认出口、探测方式、每轮并发（`probe_concurrency`，默认 32、范围 1–200）、单站手动并发（`single_probe_concurrency`，默认 4、范围 1–32，超限 FIFO 排队）与 DoH 设置，`/proxy`、`/proxy/test`、`/proxy/discover` 维护独立拨测代理、测试连通性与只读本机发现。运行分 `batch`/`single` 双通道与主机级占用：批量单活动，单目标手动/重试进入单站独立池，`GET /sites` 返回 `active_run` 与 `active_single_runs`，`all` 批量未拨测优先。具体字段、枚举、判定模型与错误码见 [API_CONTRACT.md](API_CONTRACT.md) 与 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md)。
- 分页一律服务端，上限 200/页；日志增量 `offset/limit`，同时返回原始 `logs` 与结构化 `events`；失败清单 CSV 含 BOM。
- 域名管理：`/zones` 账号目录与后台批量建 zone。跨账号目录使用 `GET /api/v1/zones/directory`、`GET/POST /api/v1/zones/directory/sync`、`POST /api/v1/zones/directory/sync/cancel` 与 `GET /api/v1/zones/directory.csv`：目录读取只读缓存并按账号配置对账，同步运行按账号并发读取并支持取消、失败保留旧快照与按失败账号重试；单账号 `GET /api/v1/zones`、记录解析与删除共用同一快照存储，删除成功后精确移除快照项。自动拉取设置使用 `GET/PUT /api/v1/settings/zone-directory`（默认关闭、间隔 60 分钟、范围 5–1440，关闭时严格手动）；所选域名刷新使用 `POST /api/v1/zones/directory/refresh-tasks` 与 `GET /api/v1/zones/directory/refresh-tasks/{id}`、`POST .../cancel|retry`，仅更新所选目录条目或在确认该账号已无此域名时移除失效条目，支持取消与可重试失败项重试。域名详细导出使用 `POST/GET /api/v1/zones/directory/export-tasks` 与 `GET /api/v1/zones/directory/export-tasks/{id}`、`POST .../cancel|retry`、`GET .../download`（在线详细导出），以及 `GET /api/v1/zones/directory/export-offline.csv`、`POST /api/v1/zones/directory/export-offline-selected.csv`（离线缓存导出）；CSV 统一含 `source`、`synced_at`、`exported_at`、`error` 与邮箱转发摘要，字段与状态机见 [API_CONTRACT.md](API_CONTRACT.md) 与 [ZONE_EXPORT_DESIGN.md](ZONE_EXPORT_DESIGN.md)。批量建域使用 `POST/GET /api/v1/zones/batch-tasks` 与 `POST /api/v1/zones/batch-tasks/{id}/cancel|continue|retry`，快照包含实时进度、生效参数、逐项状态、限流退避字段与结构化事件，完整契约见 [API_CONTRACT.md](API_CONTRACT.md)；任务由进程内 `ZoneBatchManager` 管理，服务重启后失效并返回 `404`。批量建域只创建 zone、默认跳过已存在，返回 zone id/状态/nameservers，不写 DNS 记录。跨账号待迁移域名移除使用 `POST/GET /api/v1/zones/moved-removal-tasks` 与 `POST /api/v1/zones/moved-removal-tasks/{id}/confirm|cancel|retry`：创建任务时通过 `scope=account|all` 选择当前账号或全部账号，扫描过程中实时在快照 `items` 中追加发现的 `moved` zone，确认删除前复核最新状态；任务由进程内 `MovedRemovalManager` 管理，服务重启后返回 `404`。按清单移除域名使用 `POST /api/v1/zones/list-removal-preview` 解析清单，`POST/GET /api/v1/zones/list-removal-tasks` 与 `POST /api/v1/zones/list-removal-tasks/{id}/confirm|cancel|retry` 创建、轮询、确认、取消与重试任务；清单内域名为删除目标，支持 `scope=account|all` 与 CSV 可选 `account` 列，扫描匹配任意状态 zone 并展示未匹配原因，删除前复核 `zone_id` 与域名名称；任务由进程内 `ListRemovalManager` 管理，服务重启后返回 `404`。顶栏账号与域名是两个独立选择器，账号需显式选中；域名选择器支持“当前账号/全部账号”跨账号搜索与选择（只更新范围不自动打开详情）；侧栏“域名”为直达域名管理页的顶层入口（保留当前账号域名数徽标，不设二级菜单或独立添加入口），侧栏“系统”分组含“设置”入口；`/` 重定向 `/zones`，域名管理行“详情”、跨账号查找命中与高级页“打开域名详情”统一导航到二级域名详情页 `/zones/:account/:zone`，DNS 记录编辑、复选框快捷批量条与操作栏“批量工具”菜单（已选记录/当前域名全部作用域）在详情页内完成；域名管理页页头另有“批量工具”菜单（已选域名/当前账号全部域名/全部账号所有域名三档作用域，提交可选 `zone_targets` 精确 `(account, zone)` 或账号级目标并按账号执行，快照返回 `scope.zone_targets_count`，失败重跑按失败行收窄，未携带时旧请求语义不变，完整契约见 [API_CONTRACT.md](API_CONTRACT.md) 与 [ZONES_BULK_TOOLS_DESIGN.md](ZONES_BULK_TOOLS_DESIGN.md)），与详情页共用四类记录级动作、预览/执行/失败重跑与全局任务抽屉；任务与日志为全局右侧抽屉；目录与单账号域名列表按需加载，写操作按快照规则精确移除或失效缓存。
- 记录表按总量分档：首请求 50 条；`total <= 50` 直接本地，`51–500` 再用 `all=true` 取一次全量，`>500` 保持服务端分页。小 zone 的筛选/排序/翻页在前端本地完成，其他列表仍服务端分页。
- 记录读取在进程内缓存 30 秒，减少切换域名/刷新时的重复 Cloudflare 请求；单条/批量/导入/任务执行、邮箱转发完成/停用与其他邮箱转发写入后自动失效，`POST /api/v1/records/refresh` 供前端“刷新”显式绕过。
- 持久化 `sqlite3`（WAL），库文件在配置同目录 `cf_web.db`，保存任务终态历史、审计、跨账号目录快照 `zone_directory_accounts` 与自动拉取/同步速度设置 `zone_directory_settings`、网站拨测站点/设置/出口代理/轮次/运行项/站点结果 `site_probe_*` 表；已有数据库缺列或旧表时自动补齐迁移。
- `meta` 下发 `SPEED_PRESETS`、默认值、快照/导出目录与代理解析状态（启用数/总数/总开关），前端只读展示；代理列表与开关走 `GET/PUT /api/v1/proxy`（URL 脱敏、仅内存）；`POST /api/v1/proxy/test` 只读测试代理可用性（不保存、不写审计、不改配置与内存池），两处代理列表共用带可用性列与批量勾选操作的紧凑表格，见 [API_CONTRACT.md](API_CONTRACT.md) 与 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md)。

## 约束

- 接口与模块边界：新增或修改接口先更新 [API_CONTRACT.md](API_CONTRACT.md) 与契约测试，再实现；跨账号目录放在独立的 `webui/backend/zone_directory/` 领域包，批量建域放在 `webui/backend/zone_batches/` 领域包，待迁移域名移除与按清单移除放在 `webui/backend/zone_removals/` 领域包，网站拨测放在 `webui/backend/site_probes/` 领域包，任务状态与执行放在 `webui/backend/jobs/` 领域包，路由只做鉴权、校验与响应映射，经网关封装引擎调用。详细边界与扩展步骤见 [BACKEND.md](BACKEND.md)；后端其他模块不直接导入 `cf_engine`，统一经 `engine_adapter` 访问（网站拨测使用 `requests` 独立探测，不经 `cf_engine`），服务层使用领域异常而非 `HTTPException`。目录自动拉取设置与所选域名刷新设计见 [ZONE_DIRECTORY_REFRESH_DESIGN.md](ZONE_DIRECTORY_REFRESH_DESIGN.md)，域名详细导出设计见 [ZONE_EXPORT_DESIGN.md](ZONE_EXPORT_DESIGN.md)。
- `engine_adapter` 直接导入 `cf_engine` 公开 API，配置/文件错误转 `EngineError`，密钥脱敏；请求与 JSON 响应由领域 Pydantic 模型和 `response_model` 声明。
- 提交校验：删除类限定范围，删域名需快照目录 + `DELETE` 确认，`add_records` 预检，清单 2MB 上限；记录级任务可选 `zone_targets` 仅允许四类记录级动作，目标账号与 `accounts` 一致、`domains`/`record_ids` 为空且与 `record_ids` 互斥、同账号不得混用账号级与具体域名目标、去重保序最多 1000 项；删除类在合法 `zone_targets` 下视为已限定范围。
- 单条校验与网页版对齐：仅 A/AAAA/CNAME 可开代理，代理开时 TTL 锁定 1，TTL 仅 1 或 60~86400。
- 任务三级进度：任务 → 账号卡 → 域名明细（`progress_cb`），结论复用 `build_final_verdict`。
