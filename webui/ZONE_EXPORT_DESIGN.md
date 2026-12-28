# 域名详细导出设计

本文是域名管理页导出能力的设计正本，覆盖在线详细导出任务、离线缓存导出、split button 交互、CSV 字段与目录快照详情扩展。接口字段、状态机与错误模型以 [API_CONTRACT.md](API_CONTRACT.md) 为准；目录与同步基础见 [CROSS_ACCOUNT_DESIGN.md](CROSS_ACCOUNT_DESIGN.md)；批量任务进度展示规范见 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md)；所选刷新任务参考 [ZONE_DIRECTORY_REFRESH_DESIGN.md](ZONE_DIRECTORY_REFRESH_DESIGN.md)。

**状态**：已实现。后端导出任务、离线缓存导出、快照详细字段扩展与前端 split button / 导出弹窗已落地；契约测试见 [tests/test_zone_export.py](../tests/test_zone_export.py)，浏览器拦截验收已覆盖 split button、离线导出、在线任务进度、部分失败重试、下载、取消、刷新恢复与 404 失效。

## 目标与非目标

**目标**

- 域名管理页提供统一的导出 split button，区分实时详细导出与离线缓存导出，并在页头与勾选批量条两处一致落地。
- 在线导出读取全部已配置账号或所选域名的 Cloudflare zone 详情与 Email Routing 摘要，通过后台任务展示进度，支持取消与重试可重试失败项。
- 离线导出只读取目录快照与 SQLite 缓存，不访问 Cloudflare，立即下载 CSV；详细字段来自扩展后的目录快照。
- CSV 字段覆盖基础信息、Cloudflare 账号与套餐、zone 时间与状态、nameservers、邮箱转发摘要、数据来源、逐行同步/读取时间与文件导出时间，并对读取失败显式写入错误列。
- 同步扩展目录快照保存 zone 详细字段；旧快照保持可读，缺失字段留空并在重新同步后补齐。

**非目标**

- 不提供 Windows/Excel 专用 xlsx 导出，统一使用 UTF-8 BOM CSV。
- 不提供暂停、继续剩余、强制停止或跨重启任务持久化；取消、重试与失效语义沿用现有任务模式。
- 不把邮箱转发摘要写入目录快照或 SQLite 缓存；离线导出不读取 Cloudflare，也不包含邮箱转发摘要。
- 不修改 Cloudflare 任何资源；在线导出只读 zone 与 Email Routing 接口。
- 不改变既有 `GET /api/v1/zones.csv` 与 `GET /api/v1/zones/directory.csv` 默认响应列与行为，新增离线详细导出接口与其并存。

## 已确认决策

| 决策项 | 结论 |
| --- | --- |
| 页头入口 | 导出 split button：主按钮为在线导出全部；下拉为离线导出全部（缓存）与离线导出当前筛选（缓存） |
| 所选入口 | 批量条“导出所选”split button：主按钮为在线详细导出所选；下拉为离线导出所选（缓存） |
| 在线导出范围 | 全部已配置账号，实时读取 Cloudflare，不受目录缓存同步状态、当前搜索与状态筛选影响 |
| 所选导出范围 | 按勾选的 `(account, zone_id)` 实时读取详情与邮箱转发；单次最多 `1000` 项 |
| 邮箱字段 | Email Routing 是否启用、catch-all 是否启用、catch-all 转发目标邮箱与读取失败原因 |
| 在线执行形态 | 后台任务：最多 4 并发、逐项状态、可取消、终态可重试可重试失败项；不写目录缓存 |
| 离线导出 | 只读目录快照与 SQLite 缓存，不访问 Cloudflare；离线全部支持当前筛选与账号范围，离线所选按勾选行读取缓存 |
| 离线详细字段 | 目录同步额外规范化并保存 zone 详细字段；旧快照重新同步后新字段才有值 |
| 时间字段 | 每行包含 `synced_at`（在线为逐行读取完成时间；离线为条目自身同步时间，旧快照条目缺失时回退账号快照同步时间）与 `exported_at`（文件生成时间），并带 `source` 标识数据来源 |
| 部分失败 | 在线任务部分失败时任务进入 `partial`；CSV 包含失败账号/域名的显式错误行与 `error` 列，不静默漏项 |

## 总体架构与数据流

```mermaid
flowchart LR
    UI["域名管理页<br>页头导出 split button<br>批量条导出所选 split button"] --> ONLINE["在线详细导出<br>POST /zones/directory/export-tasks"]
    UI --> OFFLINE["离线缓存导出<br>GET /zones/directory/export-offline.csv<br>POST /zones/directory/export-offline-selected.csv"]
    ONLINE --> MGR["ZoneExportManager<br>单活动任务 ze-0001"]
    MGR --> RUN["ZoneExportRunner<br>4 并发 + 账号客户端复用"]
    RUN --> GW["目录网关 / engine_adapter<br>zone 列表或详情 + Email Routing 摘要"]
    GW --> CF["Cloudflare API（只读）"]
    MGR --> TASK["ZoneExportTask<br>逐项状态 / 事件 / 行数据"]
    TASK --> DL["GET .../export-tasks/{id}/download<br>生成详细 CSV"]
    OFFLINE --> STORE["ZoneSnapshotStore<br>内存快照 + SQLite"]
    STORE --> CSV["离线详细 CSV<br>synced_at = 条目同步时间（旧快照回退账号）"]
    DL --> CSV
    SYNC["目录同步 / 所选刷新"] -->|"规范化时保存扩展字段"| STORE
```

在线导出任务完全独立于目录快照，不提交快照、不递增 `revision`；离线导出只调用快照存储读取当前账号列表对账后的缓存视图。CSV 列定义由后端统一维护，在线下载与离线导出共用同一顺序。

## CSV 字段与统一格式

- 编码：UTF-8 带 BOM；逗号分隔；首行为字段名。
- 列表字段（`nameservers`、`original_name_servers`、`catch_all_forward_to`）用英文分号 `;` 连接。
- 布尔字段输出小写 `true` / `false`；未读取或旧快照缺失时输出空字符串。
- 时间字段：Cloudflare 返回的 `created_on`、`activated_on`、`modified_on` 保留原 ISO 字符串；`synced_at` 与 `exported_at` 使用带毫秒的 UTC ISO 字符串（与现有目录时间一致）。
- 固定列顺序如下：

| 列 | 说明 | 在线导出 | 离线导出 |
| --- | --- | --- | --- |
| `account` | 配置账号名 | 实时读取结果 | 目录快照 |
| `account_email` | 配置账号邮箱（不可用时为空） | 来自账号配置 | 来自账号配置 |
| `name` | 域名 | 实时读取 | 目录快照 |
| `status` | zone 状态 | 实时读取 | 目录快照 |
| `zone_id` | Zone ID | 实时读取 | 目录快照 |
| `nameservers` | 当前 nameservers | 实时读取 | 目录快照 |
| `cf_account_id` | Cloudflare 账号 ID | 来自 zone `account.id` | 快照扩展字段 |
| `cf_account_name` | Cloudflare 账号名称 | 来自 zone `account.name` | 快照扩展字段 |
| `plan_name` | 套餐名称 | 来自 zone `plan.name` | 快照扩展字段 |
| `zone_type` | zone 类型（如 `full`/`partial`） | 来自 zone `type` | 快照扩展字段 |
| `paused` | 是否暂停 | 来自 zone `paused` | 快照扩展字段 |
| `development_mode` | 开发模式 | 来自 zone `development_mode` | 快照扩展字段 |
| `created_on` | 创建时间 | 来自 zone | 快照扩展字段 |
| `activated_on` | 激活时间 | 来自 zone | 快照扩展字段 |
| `modified_on` | 最近修改时间 | 来自 zone | 快照扩展字段 |
| `original_name_servers` | 原始 nameservers | 来自 zone | 快照扩展字段 |
| `email_routing_enabled` | Email Routing 是否启用 | 实时读取设置 | 空 |
| `catch_all_enabled` | catch-all 规则是否启用 | 实时读取规则 | 空 |
| `catch_all_forward_to` | catch-all 转发目标邮箱列表 | 实时读取规则 | 空 |
| `email_routing_error` | 邮箱转发读取失败原因；离线固定说明未包含 | 失败时填写 | 固定提示“离线导出不包含邮箱转发信息” |
| `source` | 数据来源 | `online_live` | `offline_cache` |
| `synced_at` | 本行数据时间：在线为读取完成时间；离线为条目自身 `synced_at`（旧快照缺失时回退账号快照时间） | 逐行读取完成时间 | 条目同步时间（旧快照回退账号快照时间） |
| `exported_at` | 文件生成时间 | 任务终态生成时间 | 本次下载生成时间 |
| `error` | 核心读取失败原因；离线所选缓存缺失时填写 | 账号/zone 读取失败 | 所选行缓存缺失 |

在线导出中的邮箱转发读取失败不阻断该行 zone 信息导出：失败原因写入 `email_routing_error`，任务事件记 `warning`，该行仍计为完成。账号列表读取失败或所选 zone 详情读取失败计为条目 `error`，错误写入 `error` 列并影响任务终态。离线导出中未同步账号不生成行，由响应头覆盖计数与界面提示说明。

## 目录快照详情扩展

`gateway.normalize_zone` 在保留现有 `id`、`name`、`status`、`name_servers` 的基础上，从 Cloudflare zone 对象中提取并保存以下可选字段：

- `cf_account_id`、`cf_account_name`：来自 `zone.account.id` 与 `zone.account.name`。
- `plan_name`：来自 `zone.plan.name`。
- `zone_type`：来自 `zone.type`。
- `paused`：布尔值或缺失。
- `development_mode`：字符串化后的原值。
- `created_on`、`activated_on`、`modified_on`：原 ISO 字符串。
- `original_name_servers`：字符串列表。

存储与接口兼容规则：

- 仍写入既有 `zones_json`，不新增 SQLite 表或迁移脚本；`_copy_zones` 与读取路径为缺失字段补默认空值/空列表，`paused` 缺失保持 `null`。
- `DirectoryZoneItem` 与目录匹配接口返回新增可选字段；旧快照读取时字段为空，重新同步或所选刷新成功后按最新 Cloudflare 结果补齐。
- 目录视图仍按域名排序；离线详细导出从同一视图生成，`synced_at` 取该条目自身 `synced_at`，旧快照条目缺失时回退所属账号快照的 `synced_at`；缓存缺失的所选错误行继续使用可用时的账号 `synced_at`。
- 整号同步把条目 `synced_at` 写为账号同步时间；所选域名刷新更新条目时一并规范化扩展字段并把目标条目 `synced_at` 更新为刷新完成时间，不改变其他条目与账号级 `synced_at`。

## 在线详细导出任务

### 任务模型与状态机

新增单活动导出任务管理器，任务标识 `ze-0001` 递增，保留最近 `20` 个终态快照；同一时间最多一个活动导出任务，已有活动任务时创建返回 `409`。任务与现有目录刷新、同步任务互不共享状态，但只读访问 Cloudflare。

```mermaid
flowchart LR
    P["pending<br>排队等待"] -->|"scope=all"| D["discovering<br>最多 4 账号并发读取 zone 列表"]
    P -->|"scope=selected"| R["running<br>最多 4 并发读取 zone 详情与邮箱摘要"]
    D --> R
    P --> X["cancelled"]
    D --> X
    R --> C["cancelling"]
    C --> X
    R --> OK["done<br>全部完成"]
    R --> PART["partial<br>存在失败项"]
    R --> FAIL["failed<br>全部失败或任务级错误"]
    OK -. "retry(可重试失败项)" .-> P
    PART -. "retry(可重试失败项)" .-> P
    FAIL -. "retry(可重试失败项)" .-> P
```

- 任务状态：`pending`、`discovering`、`running`、`cancelling`、`done`、`partial`、`failed`、`cancelled`；活动状态建议每 `1000ms` 轮询。
- 单项状态：`pending`、`running`、`done`、`error`、`cancelled`；单项字段包含序号、账号、`zone_id`、域名、状态、说明、错误分类、是否可重试、尝试次数、重试等待与耗时。
- `scope=all`：先进入 `discovering`，最多 4 个账号并发读取各自 zone 列表；账号读取失败生成账号级错误项并影响终态；全部账号读取完成后按配置账号顺序与账号内原顺序生成 zone 条目序号（从 `1` 连续），随后进入 `running` 并发读取每个域名的 Email Routing 摘要。zone 详细字段直接取自列表响应，不再逐域名请求详情。
- `scope=selected`：按请求顺序生成条目序号（从 `1` 连续），`running` 时逐项读取 zone 详情与 Email Routing 摘要。
- 并发与限速：全局最多 `4` 个工作线程；按账号复用同一引擎客户端、限速器与重试配置，沿用 `interval=0.5`、`max_retries=5` 与引擎退避日志；每账号内并发与跨账号合计都不超过 `4`。
- 取消语义：置位停止事件；未开始项转 `cancelled`；在途项在引擎可中断点返回后转 `cancelled`；取消前已完成项保留在任务快照中，但终态 `cancelled` 不提供下载，需重新发起导出。
- 重试语义：仅终态且存在 `retryable=true` 的失败项时允许；只重置可重试失败项并递增 `run_seq`，已完成与已取消项保持不变。账号级发现失败重试成功时，保留原账号错误项序号并标记为已恢复，并将新发现域名追加到明细末尾分配后续序号；CSV 不再输出已恢复的账号错误项。
- 不提供暂停、强制停止、继续剩余或跨重启持久化；服务重启后任务查询返回 `404`，前端保留最后快照并提示失效。
- 终态收敛：无失败且存在完成项为 `done`（零域名也为 `done` 但 `can_download=false`）；完成与失败并存为 `partial`；全部失败或任务级错误为 `failed`；取消优先收敛为 `cancelled`。
- 可下载条件：终态且状态为 `done`、`partial`、`failed`，且明细中存在可输出行；`cancelled` 不可下载。

### 邮箱转发摘要读取

- 通过目录客户端与 `engine_adapter` 新增只读辅助函数读取单 zone 的 Email Routing 设置与 catch-all 规则，不直接导入 `cf_engine`。
- 设置启用状态取 `result.enabled`；catch-all 取规则的 `enabled` 与 `actions[type=forward].value` 中的邮箱列表，兼容字符串或列表值；规则未配置或返回空结构时按未启用/空列表处理。
- 任一接口失败时保留已读到的部分字段并写入 `email_routing_error`（截断到 500 字符）；错误分类沿用既有网关规则用于任务事件与日志，但不影响该行导出。

### 接口契约摘要

| 接口 | 用途 | 说明 |
| --- | --- | --- |
| `POST /api/v1/zones/directory/export-tasks` | 创建导出任务 | 请求 `{scope: "all" | "selected", items: [{account, zone_id}]}`；`all` 忽略 `items` 并导出全部已配置账号；`selected` 要求非空、去重、无未知账号、无缺失字段且不超过 `1000` 项；已有活动导出任务返回 `409`；返回任务快照 |
| `GET /api/v1/zones/directory/export-tasks/{task_id}` | 读取任务快照 | 不存在或服务重启失效返回 `404` `{"detail": "导出任务不存在或已失效: ..."}` |
| `POST /api/v1/zones/directory/export-tasks/{task_id}/cancel` | 取消活动任务 | `cancelling` 重复调用幂等；终态返回 `409` `导出任务已结束，不能取消` |
| `POST /api/v1/zones/directory/export-tasks/{task_id}/retry` | 重试可重试失败项 | 非终态、无可重试失败项或已有其他活动导出任务返回 `409`；返回同一任务快照，`run_seq` 递增 |
| `GET /api/v1/zones/directory/export-tasks/{task_id}/download` | 下载详细 CSV | 未完成、已取消或无行返回 `409`；成功返回 UTF-8 BOM CSV，文件名 `zones_detail_all_<YYYYMMDD-HHMMSS>.csv` 或 `zones_detail_selected_<YYYYMMDD-HHMMSS>.csv` |

快照包含 `task_id`、`scope`、`status`、`run_seq`、`params`（`workers=4`、`interval=0.5`、`max_retries=5`）、`accounts_total`、`accounts_finished`、`accounts_failed`、`total`、`finished`、`done`、`failed`、`retryable_failed`、`cancelled`、`in_flight`、`accounts`（账号发现状态、`zones_total`、错误与重试字段）、`items`、`events`、`exported_at`、`filename`、`can_cancel`、`can_retry`、`can_download`、`error`、`started_at`、`finished_at`、`elapsed_ms`。`events` 保留最近 `400` 条结构化事件。下载响应头包含 `X-Zone-Export-Rows`、`X-Zone-Export-Errors`、`X-Zone-Export-Exported-At`。

错误：

| 状态码 | 触发条件 |
| --- | --- |
| `400` | 当前没有可用账号、未知账号、所选为空、缺少账号或 Zone ID、存在重复目标、超过 `1000` 项 |
| `401` | 启用口令且请求头缺失或错误 |
| `404` | 任务不存在或服务重启后失效 |
| `409` | 已有活动导出任务、无可取消任务、不可重试、任务未完成/已取消/无行不可下载 |
| `422` | 请求体字段类型或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 |

## 离线缓存导出

### 接口

| 接口 | 用途 | 说明 |
| --- | --- | --- |
| `GET /api/v1/zones/directory/export-offline.csv` | 离线导出全部或当前范围缓存 | 查询参数 `account`（空为全部账号）、`filter`、`status`（语义同目录查询）；读取目录快照，不访问 Cloudflare；返回统一详细列，`source=offline_cache`，`synced_at` 取条目自身同步时间（旧快照缺失回退账号快照时间），`email_routing_error` 填写离线未包含邮箱转发的说明；文件名 `zones_detail_offline_all_<timestamp>.csv` 或 `zones_detail_offline_<account>_<timestamp>.csv` |
| `POST /api/v1/zones/directory/export-offline-selected.csv` | 离线导出所选域名缓存 | 请求 `{items: [{account, zone_id}]}`；非空、去重、不超过 `5000` 项；按快照查找对应项并输出统一详细列；缓存中缺失的所选行输出仅含账号、`zone_id`、`source`、`synced_at`、`exported_at` 与错误说明的行；文件名 `zones_detail_offline_selected_<timestamp>.csv` |

- 离线全部响应保留 `X-Zone-Directory-Revision`、`X-Zone-Directory-Covered-Count`、`X-Zone-Directory-Missing-Count`、`X-Zone-Directory-Stale-Count`；指定 `account` 时覆盖计数按该账号计算；无任何可导出快照返回 `409` `暂无可离线导出的域名快照，请先同步账号`。
- 离线接口统一附加 `X-Zone-Export-Rows` 与 `X-Zone-Export-Errors` 响应头。
- 离线导出不触发同步、不修改快照与 `revision`；旧快照缺少的详细字段留空，界面在导出提示中说明数据使用缓存时间、旧快照可重新同步补齐。

## 界面交互

### Split button

- 新增可复用 split button 组件：左侧主按钮直接执行主操作，右侧带下拉箭头的独立按钮展开菜单；支持键盘操作、Esc 与点击外部关闭、`aria-haspopup` / `aria-expanded`、禁用态与窄屏换行；视觉沿用现有按钮与菜单原语。
- 页头导出 split button：
  - 主按钮“在线导出全部”：创建 `scope=all` 导出任务并打开导出进度弹窗；提示读取全部已配置账号、忽略当前筛选、会实时访问 Cloudflare。
  - 下拉菜单“离线导出全部（缓存）”：调用离线全部接口，不带筛选，忽略当前搜索与状态，提示覆盖/缺失/过期账号数与缓存时间。
  - 下拉菜单“离线导出当前筛选（缓存）”：带上当前 `account`（全部账号范围为空）、搜索词与状态筛选调用离线接口，界面提示导出的范围与缓存时间。
- 批量条导出所选 split button：
  - 主按钮“导出所选”：按勾选的 `(account, zone_id)` 创建 `scope=selected` 导出任务并打开弹窗；超过 `1000` 项时禁止提交并提示改用离线导出所选或分批选择；缺少 Zone ID 时提示刷新后重试。
  - 下拉菜单“离线导出所选（缓存）”：按勾选行调用离线所选接口下载详细 CSV；不访问 Cloudflare。
- 既有侧栏高级页导入/导出与单账号 `GET /api/v1/zones.csv` 保持不变；旧 `GET /api/v1/zones/directory.csv` 默认基础列接口保留用于兼容。

### 导出进度弹窗

- 新增 `ZoneExportDialog`，复用 `ZoneRefreshDialog` 的任务进度、紧凑表格与日志协议（标题、进度卡、并发槽位、逐项明细、事件日志、底部动作区、焦点与 Esc 行为）。
- 头部明确任务范围（全部账号 / 所选 N 个域名）与“实时读取 Cloudflare，CSV 包含逐行读取时间与文件导出时间”的说明。
- `discovering` 阶段展示账号并发槽位、账号列表状态与已发现域名数；`running` 阶段展示逐项进度、当前处理项与邮箱转发读取告警；明细列保持序号、账号、域名、状态、说明。
- 动作：活动时“取消导出”；终态可下载时“下载 CSV”；存在可重试失败项时“重试失败项”；终态“关闭”；活动期间禁止关闭弹窗。取消后展示取消汇总且不提供下载。
- 任务标识写入 `sessionStorage`（`cf-zone-export-task`），刷新页面后自动恢复弹窗与轮询；服务重启返回 `404` 时保留最后可见快照并提示任务失效、清理标识。
- 下载成功后浏览器保存 CSV 并提示行数与导出时间；存在失败行时提示错误行数量，避免用户误以为结果完整。

## 模块与文档落点

| 位置 | 变更 |
| --- | --- |
| `webui/backend/zone_directory/contracts.py` | 导出任务请求/快照/条目/账号/事件模型与导出列常量、上限常量；`DirectoryZoneItem` 扩展字段 |
| `webui/backend/zone_directory/gateway.py` | `normalize_zone` 扩展字段；导出 zone 行规范化与邮箱转发摘要读取辅助 |
| `webui/backend/engine_adapter.py` | 只读 Email Routing 设置与 catch-all 严格读取辅助；不直接暴露引擎对象 |
| `webui/backend/zone_directory/export_task.py`、`export_runner.py`、`export_manager.py` | 导出任务状态机、发现与处理执行器、取消/重试与最近终态保留 |
| `webui/backend/zone_directory/csv_export.py` | 统一详细 CSV 列定义、在线行与离线行生成、文件名与时间字段 |
| `webui/backend/zone_directory/store.py` | 快照扩展字段与条目 `synced_at` 复制、整号同步/所选刷新时间写入、旧快照回退、目录视图输出与覆盖信息 |
| `webui/backend/deps.py` | 导出任务管理器单例、随配置切换关闭与重置 |
| `webui/backend/routers/zone_directory.py` | 在线导出任务五个接口、离线全部/所选两个接口、错误映射与响应头 |
| `webui/frontend/src/components/SplitButton.tsx`、`ZoneExportDialog.tsx` | 可复用 split button 与导出进度弹窗 |
| `webui/frontend/src/api/hooks/zoneDirectory.ts`、`types/api.ts`、`shared/zoneExport.ts` | 导出任务查询/创建/取消/重试/下载、离线导出下载与元信息解析、会话恢复 |
| `webui/frontend/src/pages/ZonesPage.tsx` | 页头与批量条 split button、导出弹窗挂载、旧导出入口替换与提示 |
| `webui/API_CONTRACT.md`、`webui/DECISIONS.md`、`webui/FEATURES.md`、`webui/USAGE.md`、`webui/README.md`、`webui/frontend/README.md` | 同步接口契约、操作说明、架构决策与验证记录 |

## 失败、回退与验证

- **回退**：所有接口与任务为新增；目录快照仅追加可选 JSON 字段，旧快照与旧接口保持兼容；新导出入口可回退到既有基础 CSV 接口而无需数据迁移；SQLite 结构不变。
- **失败处理**：账号配置读取失败返回 `502`；参数校验返回 `400`；任务冲突/状态冲突返回 `409`；任务不存在返回 `404`；在线单项失败在快照逐项记录并保留其他行；离线读取缓存失败按现有目录错误映射；CSV 下载权限与鉴权沿用路由依赖。
- **后端单测**：覆盖导出任务创建校验（空/未知账号/重复/上限）、账号发现并发与失败、所选详情读取、邮箱转发摘要成功与失败告警、部分失败终态、取消与重复取消、重试仅重试可重试项及账号恢复、服务重启后 `404`、下载条件与文件名/响应头、CSV 列顺序与 `synced_at`/`exported_at`/`source`/错误列；离线全部/所选过滤、账号范围、覆盖统计、旧快照缺字段、缺失行错误、无快照 `409`、不访问 Cloudflare；快照扩展字段在同步与所选刷新后的保存与读取；路径检查与 OpenAPI 响应模型。
- **前端与浏览器验收**：页头 split button 主按钮创建在线任务与下拉离线全部/当前筛选；批量条导出所选在线与离线；选择超过 1000 提示；导出弹窗进度、账号发现阶段、邮箱告警、取消、重试失败项、下载、刷新恢复与 `404` 失效；CSV 字段与时间/来源/错误列核对；旧基础导出与所选刷新回归；1024/1280 下 split button 菜单与弹窗无溢出。
- **文档与收尾**：先更新契约与契约测试再实现；同步以上文档；运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`，并按常驻服务门禁复核真实运行实例已加载新代码与页面可访问。
