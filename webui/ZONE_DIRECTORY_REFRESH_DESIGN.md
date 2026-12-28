# 域名目录自动拉取设置与所选域名刷新设计

本文是域名目录自动拉取开关、严格手动模式与所选域名刷新任务的设计正本。缓存与同步基础见 [CROSS_ACCOUNT_DESIGN.md](CROSS_ACCOUNT_DESIGN.md)，接口字段以 [API_CONTRACT.md](API_CONTRACT.md) 为准，架构取舍记录在 [DECISIONS.md](DECISIONS.md)。

**状态**：已实现。目录自动拉取设置、严格手动模式与所选域名刷新任务已按本文落地；后端契约测试见 `tests/test_zone_directory_refresh.py`，浏览器拦截验收与文档已同步更新；设置页采用 VS Code 式设置工作台与单项即时保存（详见 [DECISIONS.md](DECISIONS.md) 与 `webui/frontend/README.md`）。

### 目标与非目标

**目标**

- 在独立“设置”页提供服务端持久化的域名目录自动拉取开关与间隔，默认关闭（严格手动）。
- 关闭自动拉取时，任何隐式读取都不再访问 Cloudflare：已缓存快照继续展示，缺失快照时明确提示先手动同步。
- 域名管理列表勾选域名后，仅刷新所选域名的目录信息（名称、状态、Zone ID、nameservers），提供后台任务进度、取消与失败项重试，不触发整账号全量读取。

**非目标**

- 不新增后台定时轮询线程；自动拉取仍为按访问触发的过期懒加载。
- 所选刷新不刷新 DNS 记录、邮箱转发或代理配置，不替代完整账号同步。
- 不改变目录快照按账号存储的结构与 SQLite 表；不新增跨重启任务持久化。
- 不提供暂停、强制停止、继续剩余或从零重新开始；取消与重试语义见下文。

### 已确认决策

| 决策项 | 结论 |
| --- | --- |
| 自动拉取语义 | 懒加载过期刷新：开启后快照年龄达到间隔时，进入域名管理页、打开域名选择器或读取账号域名才回源；无后台定时器 |
| 设置落点 | 新增独立设置页 `/settings`，SQLite 持久化；本次仅放域名目录同步设置，后续可扩展其他全局设置 |
| 默认值 | 自动拉取关闭；间隔默认 `60` 分钟，可调 `5–1440` 分钟 |
| 关闭自动拉取 | 严格手动：已缓存快照即使过期也直接返回；缺失或配置指纹不匹配的快照返回明确冲突提示，必须手动同步；`stale_only=true` 不再触发回源 |
| 所选刷新执行形态 | 后端异步任务：最多 4 并发、逐项状态、可取消、终态可重试可重试失败项；仅更新所选目录条目并把目标条目 `synced_at` 更新为刷新完成时间，不更新账号 `synced_at` 或其他条目时间 |
| 不存在/已删除/已迁移域名 | Cloudflare 明确返回该账号已无此域名（HTTP `404` 或错误码 `1001`/`7003`、`Invalid zone identifier`）时，单项记为 `removed` 并从目标账号快照精确移除失效条目、写穿 SQLite，不计失败；权限、限流、服务端与网络错误仍单项失败并保留旧行 |

### 自动拉取设置与严格手动边界

#### 设置模型与持久化

`cf_web.db` 新增单行表 `zone_directory_settings`（`id=1`），字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `auto_sync_enabled` | INTEGER 0/1 | 是否启用过期懒加载自动拉取，默认 `0` |
| `auto_sync_interval_minutes` | INTEGER | 自动拉取间隔 / 快照新鲜期，默认 `60`，范围 `5–1440` |
| `sync_account_workers` | INTEGER | 同步账号并发上限，默认 `8`，范围 `1–20` |
| `sync_request_interval` | REAL | 账号内请求最小间隔秒数，默认 `0.5`，范围 `0.1–5` |
| `updated_at` | TEXT | 最近保存时间，UTC ISO 字符串 |

读取设置时若无行则返回默认值且不写库；旧库缺列时增量补列并取新列默认值。保存时校验间隔范围、同步并发与请求间隔并写穿 SQLite，同时更新进程内快照存储的生效策略。目录快照存储的新鲜度判定由固定 `300` 秒改为读取当前设置的间隔秒数；`revision` 不因设置变化自动递增（目录内容未变），但目录视图快照中的 `ttl_seconds` 返回当前生效间隔秒数。同步速度设置只影响之后新建的同步运行（手动、自动懒加载与失败账号重试），进行中的运行保持创建时 `params`，`idle` 快照返回当前生效参数。

#### 触发与关闭行为

| 场景 | 自动拉取开启 | 自动拉取关闭（默认） |
| --- | --- | --- |
| 进入 `/zones`、切换账号范围 | 账号 `needs_sync` 时自动 `stale_only=true` 同步，间隔到期才回源 | 不自动同步；展示缓存并提示自动拉取已关闭/需手动同步 |
| 打开顶栏域名选择器 | 同上，按当前标签涉及账号判断 | 不自动同步；无缓存时提示到域名管理页手动同步，不显示“所有账号暂无域名” |
| `POST /zones/directory/sync {stale_only:true}` | 仅选择无快照、过期或指纹不匹配账号；无候选不建运行 | 后端直接返回当前快照，不创建运行、不访问 Cloudflare |
| `GET /api/v1/zones` 等经 `services.zones.get_zones` 的读取 | 保持现有行为：新鲜命中，缺失或过期单飞回源，TTL 取设置间隔 | 快照存在且指纹匹配时直接返回（即使过期）；无快照、无成功同步时间或指纹不匹配返回 `409`，提示先手动同步 |
| 手动“同步”/“同步全部” | 允许，强制回源 | 允许，强制回源 |
| 刷新所选域名 | 允许 | 允许 |
| 写操作失效快照（批量建域、待迁移/清单移除终态、后台任务收敛等） | 下一次访问按 `needs_sync` 自动回源 | 快照按原规则失效；下一次依赖读取返回 `409` 或页面显示未同步，需手动同步 |

`stale_only=true` 与 `get_zones` 的严格手动行为都在后端强制执行，不仅是前端隐藏按钮。设置保存后立即对后续请求生效；进行中的同步运行、刷新任务继续按创建时配置完成。

```mermaid
sequenceDiagram
    participant U as 域名管理页/选择器/其他读取
    participant API as 设置与目录 API
    participant S as ZoneSnapshotStore
    participant CF as Cloudflare

    U->>API: GET /api/v1/settings/zone-directory
    API-->>U: auto_sync_enabled / auto_sync_interval_minutes
    alt 自动拉取已开启且快照过期/缺失
        U->>API: POST /zones/directory/sync {stale_only:true}
        API->>CF: 单账号读取（最多 4 账号并发）
        CF-->>API: zone 列表
        API->>S: 提交账号快照并递增 revision
    end
    U->>API: GET /zones 或 GET /zones/directory
    alt 自动拉取关闭
        API->>S: 只读缓存（过期也返回）
        alt 无可用快照
            API-->>U: 409 / 空目录视图 + 需手动同步状态
        else 有快照
            API-->>U: 快照内容
        end
    else 自动拉取开启
        API->>S: 新鲜命中；否则单飞回源
        API-->>U: 快照内容
    end
```

#### 设置接口契约摘要

| 接口 | 用途 | 说明 |
| --- | --- | --- |
| `GET /api/v1/settings/zone-directory` | 读取设置 | 返回 `auto_sync_enabled`、`auto_sync_interval_minutes`、`updated_at`；无行时返回默认值 |
| `PUT /api/v1/settings/zone-directory` | 保存设置 | 请求含上述两个业务字段；间隔超出 `5–1440` 返回 `400` 中文原因；返回保存后的设置 |

#### 设置页

- 新增 `/settings` 路由与侧栏“设置”入口（独立分组或系统分组，不并入域名入口）；页面复用现有面板、表单、按钮与提示原语，样式沿用现有设计系统。
- 首屏仅显示“域名目录”分类下的“自动同步”分组，采用铺满宿主内容区的 VS Code 式设置工作台（通栏搜索、标题/计数行、仅已修改筛选、分类树、一次一节的右侧内容、窄屏分类选择器）；包含自动拉取复选框、间隔（分钟）输入、同步账号并发（1–20，默认 8）与账号内请求间隔（0.1–5 秒，默认 0.5）输入、纯文本当前生效与最近保存摘要、默认值/行为说明、保存失败回滚与原地重试等。设置项即时生效：开关变更立即保存，数字项在失焦或回车时校验并保存；非法输入内联报错且不发请求；保存中禁用控件，失败回滚并显示“重试保存”，重试按当前确认值合并目标项，不覆盖其他已保存项；“已修改”按确认值相对默认值判断，在行首显示恢复默认图标，支持“仅显示已修改”筛选；保存成功短暂文字提示，不设整页保存按钮、草稿恢复或离开拦截，保存后同步更新查询缓存。同步速度设置只影响之后新建的同步运行，进行中的运行保持创建时参数。
- 自动拉取关闭时仍可编辑并保存间隔，供后续开启使用；页面明确说明关闭后需在域名管理页手动同步或刷新所选域名。
- 设置查询失败时前端按“自动拉取关闭”处理，不触发任何隐式同步。

### 所选域名刷新任务

#### 任务模型与状态机

新增单活动刷新任务管理器（领域仍归属 `zone_directory`），任务标识 `zf-0001` 递增，保留最近 20 个终态快照；同一时间最多一个活动刷新任务，已有活动任务时创建返回 `409` 并提示等待或取消。

```mermaid
flowchart LR
    P["pending<br>排队等待"] --> R["running<br>最多 4 并发刷新单项"]
    P --> X["cancelled<br>全部取消"]
    R --> C["cancelling<br>取消中"]
    C --> X
    R --> D["done<br>全部成功"]
    R --> A["partial<br>部分失败"]
    R --> F["failed<br>全部失败"]
    D -. "retry(可重试失败项)" .-> P
    A -. "retry(可重试失败项)" .-> P
    F -. "retry(可重试失败项)" .-> P
```

- 任务状态：`pending`、`running`、`cancelling`、`done`、`partial`、`failed`、`cancelled`；`pending`/`running`/`cancelling` 为活动状态，建议每 `1000ms` 轮询。
- 单项状态：`pending`、`refreshing`、`done`、`removed`、`error`、`cancelled`。单项字段包含序号（按创建请求顺序连续编号）、账号、`zone_id`、域名、状态、说明、错误分类、是否可重试、尝试次数、重试等待与耗时。
- `can_cancel` 仅在 `pending`/`running` 为真；`can_retry` 在终态且存在 `retryable=true` 的失败项时为真。
- 取消语义：置位停止事件；尚未开始的项转 `cancelled`；在途项在引擎可中断点返回后转 `cancelled` 且不提交该项快照；取消前已成功或已移除的条目保留并已写入快照与 SQLite。终态按已完成成功/移除/失败/取消计数收敛。
- 重试语义：仅终态且 `can_retry=true` 时允许；只把 `error` 且 `retryable=true` 的项重置为 `pending` 并递增 `run_seq` 重新执行，已成功/已移除/取消/不可重试失败项保持不变。重试沿用同一 `task_id`，前端无需更换存储标识。
- 不提供暂停、强制停止、继续剩余或重新开始；服务重启后任务快照丢失，查询返回 `404`，已提交的目录条目更新或移除保留在内存快照与 SQLite 中。
- 单项确认该账号已无此域名（HTTP `404` 或错误码 `1001`/`7003`、`Invalid zone identifier`）记为不可重试 `removed`，从目标账号快照精确移除并提示；权限/参数类 `400`、`401`/`403`、限流、服务端临时错误、网络错误按既有错误分类记为失败并保留旧行；目录快照不存在、该条目已不在快照中或移除时快照已失效记为不可重试失败并提示重新同步账号。

#### 单个 zone 读取与并发/限速

- 经 `engine_adapter` 暴露单 zone 读取原语（内部调用引擎 `get_zone(zone_id)` 并解包 `result`），目录网关补齐单 zone 规范化与客户端方法；路由、任务与快照存储不直接导入 `cf_engine`。
- 任务按账号分组：每个出现的目标账号复用同一引擎客户端与账号级限速器/重试配置，不按单个域名各建独立限速器；总并发上限 `4`（每账号内最多 4 个并行请求，跨账号合计不超过 4 个执行线程），沿用默认 `interval=0.5` 秒与 `max_retries=5` 及引擎自动退避日志。
- 快照更新只在目标账号存在已成功同步快照时进行：成功时按 `zone_id` 精确替换该条目（规范化为 `id`、`name`、`status`、`name_servers` 等字段），并把目标条目的 `synced_at` 更新为本次刷新完成时间，其他条目的 `synced_at` 保持不变；确认该账号已无此域名时按 `zone_id` 精确移除失效条目，`zone_count` 更新为剩余条目数；两种情况均保留账号级 `synced_at`、`last_attempt_at`、`last_error`，递增 `revision` 并写穿 SQLite；写库失败不推翻内存更新或移除，任务记录 warning 事件/说明。
- 刷新所选不改变账号级新鲜度：账号仍可能保持 `stale=true`/`needs_sync=true`，开启自动拉取时后续访问仍可能按间隔触发整账号同步；关闭时只能由用户继续手动触发。目标条目的刷新时间只表达该行数据的新鲜度，不等同于账号完整同步时间。

#### 接口契约摘要

| 接口 | 用途 | 说明 |
| --- | --- | --- |
| `POST /api/v1/zones/directory/refresh-tasks` | 创建所选刷新任务 | 请求 `items: [{account, zone_id}]`；空列表、未知账号、重复项、超过上限（`1000` 项）在任务层返回 `400` 中文原因；已有活动刷新任务返回 `409`；返回快照 |
| `GET /api/v1/zones/directory/refresh-tasks/{task_id}` | 读取任务快照 | 不存在或服务重启失效返回 `404` `{"detail": "刷新任务不存在或已失效: ..."}` |
| `POST /api/v1/zones/directory/refresh-tasks/{task_id}/cancel` | 取消活动任务 | `cancelling` 重复调用幂等；终态返回 `409` |
| `POST /api/v1/zones/directory/refresh-tasks/{task_id}/retry` | 重试可重试失败项 | 非终态或无可重试失败项返回 `409`；返回同一任务快照，`run_seq` 递增 |

快照包含 `task_id`、`status`、`run_seq`、`params`（`workers=4`、`interval`、`max_retries`）、`total`、`finished`、`done`、`removed`、`failed`、`retryable_failed`、`cancelled`、`in_flight`、`items`、`events`、`revision`、`started_at`、`finished_at`、`elapsed_ms`、`can_cancel`、`can_retry`、`error`。`finished == done + removed + failed + cancelled`；未取消且无失败、全部为 `done`/`removed` 时终态为 `done`，存在失败且 `done + removed > 0` 为 `partial`。`events` 保留最近 400 条结构化事件（创建、开始/完成、重试等待、失效条目移除、失败、取消、写库警告、终态汇总）。

#### 域名管理页交互

- 勾选任意域名后，底部批量条新增“刷新所选”按钮；运行中或其他任务忙态时禁用并说明原因。点击后以当前勾选行的 `(account, zone_id)` 创建任务并打开刷新弹窗；失败返回错误提示且不打开弹窗。
- 刷新弹窗复用现有任务进度与紧凑表格样式协议：标题与汇总显示总数、已完成 x/y、成功/移除/失败/取消计数、并发上限与活动项/当前项、用时、进度条（含 `aria-valuetext` 真实计数）；明细表列为序号、账号、域名、状态、说明，`removed` 项显示“已移除”与移除说明，长文本截断保留完整值入口，容器限高滚动且窄屏不撑宽页面。
- 动作：活动时显示“取消刷新”；终态存在可重试失败项显示“重试失败项”；终态可“关闭”；创建/取消/重试请求期间禁用并显示忙态；活动期间不允许关闭弹窗（遮罩/Esc/关闭按钮禁用并提示）。终态后关闭清理 `sessionStorage` 标识，任务快照仍由后端保留。
- 任务标识写入 `sessionStorage`（`cf-zone-refresh-task`），刷新页面后自动恢复弹窗与轮询；服务重启后 `404` 时保留最后可见快照并提示任务已失效、已更新或已移除条目仍保留，清理标识，不重复提交。
- 轮询响应 `revision` 变化或任务终态时失效目录查询与受影响账号的 `["zones"]` 缓存，目录表格中的对应行即时反映新状态、nameservers 与条目同步时间，已移除条目从目录行与选择集中消失；单项成功或移除不重拉整表。弹窗明细逐项更新，失败项保留说明可重试。
- 设置页继续说明“自动拉取已关闭/手动同步”；页眉、同步面板摘要与已缓存选择器底部不常驻该说明，手动/自动模式说明收进页眉“通知”铃铛与无缓存空态。同步面板的“自动同步”标签仍只用于 `stale_only=true` 运行，手动同步标签保持手动；空闲有缓存时摘要显示“已加载缓存”，缓存覆盖率、日期感知更新时间与新鲜度由概览区“缓存与同步”卡片展示。选择器无缓存且自动关闭时提供跳转域名管理页的入口，不显示误导的“所有账号暂无域名”。

### 模块与文档落点

| 位置 | 变更 |
| --- | --- |
| `webui/backend/db.py` | `zone_directory_settings` 表初始化、读取与写入函数 |
| `webui/backend/zone_directory/contracts.py` | 设置模型（含同步账号并发与请求间隔）、刷新任务请求/快照/单项/事件模型与校验常量 |
| `webui/backend/zone_directory/store.py` | 生效设置策略（自动拉取、TTL 与同步速度）与动态 TTL；严格手动读取；按 `zone_id` 局部更新/移除与写穿快照 |
| `webui/backend/zone_directory/gateway.py`、`engine_adapter.py` | 单 zone 读取原语、解包与规范化；复用错误分类与重试日志 |
| `webui/backend/zone_directory/refresh_task.py`、`refresh_runner.py`、`refresh_manager.py` | 刷新任务状态机、4 并发执行器、取消/重试与最近任务保留 |
| `webui/backend/deps.py` | 刷新任务管理器单例、重置与随配置切换清理；目录存储初始化时加载设置 |
| `webui/backend/routers/zone_directory.py`、`settings.py`（或等价路由模块） | 设置 GET/PUT、刷新任务接口、严格手动 `stale_only` 处理与错误映射 |
| `webui/backend/services/zones.py` | 严格手动读取冲突映射与失效逻辑复用 |
| `webui/frontend/src/pages/SettingsPage.tsx`、`src/components/settings/`、路由与侧栏 | 独立设置页、可复用设置工作台/分类树/设置项行组件与“设置”入口，懒加载并控制入口包体 |
| `webui/frontend/src/api/hooks/settings.ts`、`zoneDirectory.ts` | 设置查询/保存、刷新任务查询/创建/取消/重试与缓存失效 |
| `webui/frontend/src/pages/ZonesPage.tsx`、`ResourceSwitcher.tsx`、`ZoneDirectorySyncPanel.tsx`、`ZoneNoticesBell.tsx` | 自动同步按设置门控；页眉 KPI 与通知模式说明/同步动作；同步面板与选择器去除常驻手动提示；选择器无缓存提示 |
| `webui/frontend/src/components/ZoneRefreshDialog.tsx` | 所选刷新进度弹窗与 `sessionStorage` 恢复 |
| `webui/API_CONTRACT.md`、`CROSS_ACCOUNT_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`README.md`、`frontend/README.md` | 同步接口、设计、操作与验证说明 |

### 失败、回退与验证

- **回退**：设置默认关闭且可随时关闭自动拉取；接口与表为新增，目录快照 JSON 结构不变；刷新任务只更新或移除所选条目、不写 Cloudflare。关闭自动拉取后如不希望保留新增策略，可恢复读取缓存行为而无需迁移数据。
- **失败处理**：配置读取失败返回 `502`；设置校验失败 `400`；自动拉取关闭下的缺失快照读取 `409`；刷新任务不存在 `404`、状态冲突 `409`、后台单项失败在快照逐项标记并保留父任务终态；SQLite 写失败只记录 warning 不推翻内存结果。
- **后端单测**：设置默认值/持久化/范围校验/重启恢复/旧库补列取默认与配置切换重置；同步速度设置驱动新建运行参数、进行中运行冻结与 `idle` 参数；动态 TTL；严格手动下缓存过期仍可读、缺失或指纹不匹配 `409`、`stale_only=true` 不建运行、手动同步仍可用；`get_zones` 在开启/关闭下的回源差异；所选刷新建模校验/未知账号/重复项/上限/活动任务冲突；并发上限与账号限速复用；成功仅更新目标条目并把其 `synced_at` 更新为刷新时间、其他条目与账号级 `synced_at` 保持不变、写穿 SQLite、重启后保持、递增 `revision`；跨账号迁移同名场景（`1001`）与 `404`/`7003` 失效条目从目标账号快照与 SQLite 精确移除、保留账号级字段、单项记 `removed` 不计失败且不参与重试；权限 `400`/限流仍按失败保留旧行；移除写库失败 warning；取消保留已完成项；服务重启任务 `404`；路径一致性与 OpenAPI 全 JSON 响应模型。
- **浏览器拦截验收**：设置工作台默认关闭与加载失败重试、分类树选中与计数、搜索匹配/无结果/清除回焦（含同步速度关键字）、仅已修改筛选空态与清除、开关保存失败回滚与重试、失败项重试不覆盖另一项已保存值、自动拉取间隔/同步账号并发/账号内请求间隔校验与即时保存、恢复默认、离开重进无草稿并读取已保存值、390 分类选择器与无页面横滚/不拉长；默认手动下进入域名管理页、切换范围、打开选择器均不自动 `POST /zones/directory/sync`；手动同步仍正常；选择器空缓存提示；勾选域名打开刷新弹窗、并发槽位与真实计数、逐项成功更新表格、失效条目记为已移除并从目录表格消失、部分失败保留旧行提示、重试失败项、取消、刷新恢复、`404` 失效快照与清理；`390` 弹窗/表格容器内横滚且页面不横滚、键盘与焦点、`prefers-reduced-motion` 与零 pageerror；既有同步面板与跨账号操作回归（需要自动同步的既有验收用例改为显式提供开启设置或改为手动触发，不依赖默认自动拉取）。
- **文档与收尾**：先补契约与契约测试再实现；同步更新以上文档；运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`，并按常驻服务门禁复核真实运行实例已加载新代码与设置页可访问。
