## WebUI 后端 API 契约

本文件定义 WebUI 后端的通用接口约定，以及跨账号查找扫描、跨账号域名目录与同步、目录按清单匹配、批量建域(zone batch)、待迁移域名跨账号移除任务、按清单批量移除域名任务与网站拨测的完整契约。既有接口的字段以当前实现、领域 Pydantic 模型与契约测试为准；所有 JSON 响应均在 FastAPI 路由上声明 `response_model`，完整结构可从 OpenAPI 查看。

### 适用范围与原则

- **契约先行**：新增或修改接口先更新本文档与契约测试，再改实现；请求与响应使用靠近领域的 Pydantic 模型，FastAPI 路由声明 `response_model`，让 OpenAPI 与本文档一致。领域模型放在 `services/records.py`、`services/proxy.py`、`services/find.py`、`services/find_batch.py`、`services/email_routing.py`、`zone_directory/contracts.py`、`jobs/contracts.py`、`zone_batches/contracts.py`、`site_probes/contracts.py` 或对应路由模块中。
- **领域与适配边界**：引擎能力在 `cf_engine/` 包内按领域实现并导出；后端只经 `engine_adapter` 或领域网关访问，路由只做鉴权、校验与响应映射，不直接导入 `cf_engine`、拼装引擎对象或访问私有方法。
- **统一接口前缀**：所有接口统一挂在 `/api/v1`。破坏性变更直接更新契约、契约测试与前端调用。
- **变更同步**：行为变更先更新契约、契约测试与前端路径检查，再改实现。

### 通用约定

- **基础路径**：`/api/v1`。
- **数据格式**：请求与响应均为 UTF-8 JSON，字段名使用 `snake_case`。
- **鉴权**：启用访问口令时，所有 `/api/v1` 请求携带请求头 `X-Auth-Token`；缺失或错误返回 `401`。
- **成功状态码**：成功统一返回 `200`，沿用现有 WebUI 约定，不新增 `201` 或 `202`。
- **时间**：ISO 8601 UTC 字符串，带时区偏移，例如 `2026-12-20T09:30:00+00:00`；未发生的时间点为空字符串 `""`。
- **耗时与数量**：时间跨度用毫秒整数 `*_ms`，秒数用浮点或整数并带语义后缀，例如 `retry_delay` 的单位是秒；计数均为非负整数。
- **任务标识**：由服务端生成的不透明字符串，例如 `zb-0001`；客户端只存储与回传，不解析其结构。
- **错误响应**：统一为 `{"detail": "中文可读错误"}`。`400` 表示业务校验失败，`401` 表示未认证，`404` 表示资源不存在或已失效，`409` 表示当前状态不允许该操作，`422` 表示请求体格式或类型错误，`502` 表示账号配置或引擎初始化失败。
- **422 规范化**：FastAPI 请求体校验失败时，`detail` 也转成字符串，不向前端返回结构化错误数组。
- **不伪造结果**：任务或上游失败必须体现为错误状态、`error` 字段或逐项失败，不用 `200` 包裹失败语义。

### 条件筛选参数

记录列表/导出与域名列表/导出支持可选的动态条件筛选层，与既有的 `search`、`type`、`proxied`、`filter`、`status` 等快捷筛选参数同时生效时取 AND：

- 查询参数使用重复的 `condition=field:operator:value`（值去除首尾空白、保留内部冒号），可选 `match=all|any`；默认 `all`，有效条件不超过 1 条时归一为 `all`；`any` 仅在有效条件 ≥2 条时序列化输出。
- 文本字段操作符：`contains`、`equals`、`startsWith`、`endsWith`（不区分大小写）；枚举字段固定 `equals`。
- 记录条件字段：文本 `name`、`content`、`comment`；枚举 `type`（`RECORD_TYPES`）、`proxied`（`proxied` / `dnsonly`）。
- 域名条件字段：文本 `name`、`account`、`id`、`nameservers`；枚举 `status`（`active` / `pending` / `moved` / `initializing` / `deactivated` / `deleted`）。
- 最多 5 条条件、单值最多 500 字符、忽略空字符串查询项、重复条件去重；非法字段、操作符、枚举值、空值、`match` 或格式返回 `400`，`detail` 为中文可读字符串。
- 受影响接口：`GET /api/v1/records`、`GET /api/v1/records/selection`（查询参数 `condition`/`match`）、`POST /api/v1/records/export`（请求体 `conditions: string[]` 与 `match`）、`GET /api/v1/zones`、`GET /api/v1/zones.csv`、`GET /api/v1/zones/directory.csv`、`GET /api/v1/zones/directory/export-offline.csv`（查询参数 `condition`/`match`）。导出选中项时只按显式 `ids`/选择集合导出，不受条件筛选影响。

### 记录选择快照

`GET /api/v1/records/selection` 为服务端分页记录表的选择范围动作提供只读选择快照：

- 查询参数仅允许 `account`、`zone`（必填）、`type`（默认 `ALL`）、`search`（默认空）、`proxied`（默认 `all`）、`condition`（可重复）与 `match`（默认 `all`）。不接受 `page`、`per_page`、`sort`、`order` 或其他未知参数；出现即返回 `400`，`detail` 为中文可读字符串。
- 过滤口径与 `GET /api/v1/records` 一致：`type`、`search`、`proxied`、`condition`/`match` 同时生效时取 AND；条件参数校验同“条件筛选参数”。
- 响应 `200` 为 `RecordSelectionResponse`：`account: string`、`zone: string`、`total: integer`、`items: SlimRecord[]`。`total === len(items)`，不截断、不返回分页或排序字段；不传排序参数时按记录源顺序返回稳定集合。
- 只读：复用 30 秒记录内存缓存（`load_records`），不访问写入接口、不写数据库与审计；账号不存在等校验错误为 `400`、域名不在账号中为 `404`、账号配置或引擎读取失败为 `502`，`detail` 为字符串。

### 记录级任务范围参数（record_ids）

`POST /api/v1/jobs` 请求体新增可选字段 `record_ids: string[]`（默认空数组），用于把记录级任务精确限定到指定 DNS 记录 ID：

- 仅当 `mode` 为 `update`、`set_attrs`、`delete_wildcard` 或 `delete_ip` 时允许携带；其他模式携带返回 `400`，`detail` 为中文可读字符串。
- 携带非空 `record_ids` 时必须同时提供非空 `domains`；空字符串项忽略，重复项去重并保持首次出现顺序；去重后最多 500 条，超过返回 `400`。
- 语义：引擎在对应模式的记录匹配前先按记录 ID 过滤，只处理 ID 命中的记录；未命中的记录不产生变更。`update` 的普通更新、全量替换与 IPv4/IPv6 跨类型迁移路径均按同一规则过滤；`set_attrs`、`delete_wildcard`、`delete_ip` 同样只处理命中记录。未携带 `record_ids` 时保持既有按域名 + 类型/旧内容/IP 匹配的语义。
- 预览、执行与重跑保留 `record_ids`；任务快照 `scope.record_ids_count` 返回去重后的数量。
- 前端单域名详情页“批量工具”在“已选记录”作用域下提交 `record_ids`；切换到“当前域名全部记录”时不提交。跨域名/多账号作用域见下文 `zone_targets`。

### 跨域名任务范围参数（zone_targets）

`POST /api/v1/jobs` 请求体新增可选字段 `zone_targets: JobZoneTarget[]`（默认空数组），用于把记录级任务精确绑定到 `(account, zone)` 目标并支持按账号指定全部域名：

- `JobZoneTarget` 字段：`account: string` 必填，`zone: string` 默认空字符串。`account` 去除首尾空白后不能为空；`zone` 去除首尾空白并转小写；`zone` 为空字符串表示该账号下全部域名，非空表示该账号内指定域名。
- 仅当 `mode` 为 `update`、`set_attrs`、`delete_wildcard` 或 `delete_ip` 时允许携带 `zone_targets`；其他模式返回 `400`。字段缺失或类型错误按现有约定返回 `422`。
- 携带非空 `zone_targets` 时：`accounts` 必须非空且与 `zone_targets` 中出现的账号集合一致；`domains` 与 `record_ids` 必须为空；同一账号不能同时出现空 `zone` 与非空 `zone` 的目标；空 `account`、同一账号混用账号级与具体域名目标、非法组合及超过上限返回 `400`，`detail` 为中文可读字符串。
- 规范化：重复 `(account, zone)` 去重并保持首次出现顺序；去重后最多 `1000` 项，超过返回 `400`。空 `zone_targets` 等同于未携带。
- 执行语义：按账号分别绑定显式域名范围。具体域名目标只把该账号的目标域名传给该账号的 updater 与批量方法；账号级目标（`zone` 为空）不限制该账号域名，处理该账号全部域名；不同账号的目标不互相广播。`whitelist`/`resume_entries` 与 `zone_targets` 同时存在时取交集；四类动作仍按原有条件匹配记录，未命中域名/记录不产生变更。
- 删除类范围校验：`delete_wildcard`/`delete_ip` 携带非空 `zone_targets` 时视为已显式限定范围，不再要求 `domains` 或白名单；未携带 `zone_targets` 的旧请求仍须提供 `domains` 或白名单/重跑范围。
- 未携带 `zone_targets` 的请求保持既有语义与校验；`record_ids` 与 `zone_targets` 互斥，不能同时提交。
- 预览、执行与取消沿用现有任务接口；任务快照 `scope.zone_targets_count` 返回归一化后的目标项数量（旧任务为 `0`）。失败重跑只保留失败行涉及的具体 `(account, zone)` 目标；账号级失败行（`zone` 为空）保留该账号全部目标；收窄后无目标返回 `400`。
- 前端域名管理页“批量工具”使用 `zone_targets` 表达“已选域名 / 当前账号全部域名 / 全部账号所有域名”；跨域名入口不提交 `record_ids`。

### 批量建域任务状态模型

批量建域任务是异步后台任务：创建接口立即返回初始快照，前端按固定间隔轮询快照，直到进入终态。任务与其逐项结果保存在进程内存中，服务重启后失效并返回 `404`。

```mermaid
flowchart LR
    P["pending<br>排队待执行"] --> R["running<br>执行中"]
    R --> C["cancelling<br>取消中"]
    C --> X["cancelled<br>已取消"]
    R --> D["done<br>完成"]
    R --> A["partial<br>部分失败"]
    R --> F["failed<br>失败"]
    D -->|"continue / retry"| P
    A -->|"continue / retry"| P
    F -->|"continue / retry"| P
    X -->|"continue"| P
```

- **活跃状态**：`pending`、`running`、`cancelling`，此时前端继续轮询，`can_cancel` 仅在 `pending` 与 `running` 时为 `true`。
- **终态**：`done`、`partial`、`failed`、`cancelled`，此时前端停止自动轮询。
- **任务级 `error`**：仅用于任务级致命错误，例如读取账号已有域名失败、构建账号客户端失败；逐项创建失败只写入对应 `items[].message` 与 `error_kind`，不设置任务级 `error`。
- **终态判定**：
  - `cancelled`：用户请求取消且任务收敛；已创建、已跳过、失败项保留，尚未开始的排队项转为 `cancelled`。
  - `partial`：未取消，存在失败项，且至少有 `created` 或 `skipped` 项。
  - `failed`：未取消，存在失败项，且没有任何 `created` 或 `skipped` 项；或任务级致命错误且没有已创建、已跳过项。
  - `done`：未取消且没有失败项，包括全部跳过或全部创建成功。
- **继续与重试**：`continue` 处理 `queued` 与 `cancelled` 项；`retry` 只处理 `status=error` 且 `retryable=true` 的项。两者都复用同一 `batch_id`，`run_seq` 递增，已有 `created`、`skipped` 与不符合条件的失败项保持不变，并重新读取账号已有域名后再创建。

#### 第一阶段字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `batch_id` | string | 任务标识，例如 `zb-0001` |
| `account` | string | 目标账号名 |
| `status` | enum | `pending` / `running` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `phase` | enum | `queued` / `checking_existing` / `creating` / `cancelling` / `finished` |
| `params` | object | 本轮实际生效的 `workers`、`interval`、`max_retries` |
| `skip_existing` | boolean | 已存在域名是否跳过 |
| `total` | integer | 域名总数，等于 `items` 长度 |
| `processed` | integer | 已到终态的项数，等于 `created + skipped + failed + cancelled` |
| `created` | integer | 已创建数量 |
| `skipped` | integer | 已跳过数量 |
| `failed` | integer | 失败数量，包含可重试与不可重试失败 |
| `cancelled` | integer | 已取消数量 |
| `retryable_failed` | integer | 失败项中 `retryable=true` 的数量 |
| `queued` | integer | 仍在排队的数量，不含 `in_flight` 中的项 |
| `retrying` | integer | 正在限流或临时错误退避重试的数量，是 `in_flight` 的子集 |
| `in_flight` | string[] | 当前占用工作槽位的域名，包含 `in_flight` 与 `retrying` 项 |
| `can_cancel` | boolean | 是否可调用取消 |
| `can_continue` | boolean | 终态且存在 `queued` 或 `cancelled` 项时为 `true` |
| `can_retry` | boolean | 终态且存在 `status=error` 且 `retryable=true` 的项时为 `true` |
| `items` | object[] | 逐项状态，按输入顺序排列，见下文 |
| `events` | object[] | 结构化事件，按时间顺序排列，最多保留最近 400 条 |
| `error` | string | 任务级错误，无错误为空字符串 |
| `started_at` | string | 首次开始执行时间，未开始为空字符串 |
| `finished_at` | string | 最近一次进入终态的时间，活跃时为空字符串 |
| `elapsed_ms` | integer | 各轮执行累计活跃耗时，不含两轮之间的空闲时间 |
| `run_seq` | integer | 执行轮次；尚未开始时为 `0`，首次执行后为 `1`，`continue` 与 `retry` 递增 |
| `create_total` | integer | 本轮预检后实际提交创建的域名数 |
| `create_done` | integer | 本轮提交创建的域名中已到终态的数量 |
| `create_elapsed_ms` | integer | 本轮创建阶段的活跃耗时，用于估算剩余时间 |

快照满足以下不变量：

- `total == len(items)`
- `processed == created + skipped + failed + cancelled`
- `processed + queued + len(in_flight) == total`
- `retrying <= len(in_flight)`
- `retryable_failed <= failed`

#### 逐项状态

| 状态 | 含义 | 是否终态 |
| --- | --- | --- |
| `queued` | 等待执行；`continue` 重置的项先进入此状态 | 否 |
| `in_flight` | 已占用工作槽位，正在请求 Cloudflare | 否 |
| `retrying` | 请求遇到限流或临时错误，正在等待退避后重试；仍占用工作槽位 | 否 |
| `created` | 创建成功 | 是 |
| `skipped` | 列表内重复、账号内已存在或重试前核对已存在而跳过 | 是 |
| `error` | 创建失败，见 `message`、`error_kind`、`retryable` | 是 |
| `cancelled` | 任务取消导致未完成或未开始 | 是 |

逐项字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | integer | 输入顺序下标，从 `0` 开始 |
| `domain` | string | 规范化后的域名；格式无效时为原始文本 |
| `status` | enum | 见逐项状态 |
| `message` | string | 面向用户的说明或错误原文 |
| `zone_id` | string | 已存在或已创建时的 Zone ID，否则为空 |
| `zone_status` | string | Zone 状态，例如 `pending`、`active`，未知为空 |
| `nameservers` | string[] | Zone 的 nameservers，未知为空数组 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true`，表示限流、服务端临时错误或网络错误 |
| `error_kind` | string | 失败分类，见错误分类表；非失败项为空字符串 |
| `attempts` | integer | 本轮在该项上观测到的自动重试次数，重置后从 `0` 开始 |
| `retry_delay` | number | 当前退避等待秒数，`status=retrying` 时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，`status=retrying` 时有效，否则为空字符串 |
| `retry_kind` | string | 当前退避原因：`rate_limit` / `server_error` / `network_error`，非重试状态为空字符串 |
| `started_at` | string | 本轮开始处理时间，排队中为空字符串 |
| `finished_at` | string | 进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 本轮处理耗时；进行中或重试中为快照时刻的已用时间，排队中为 `0` |

错误分类表：

| `error_kind` | 含义 | `retryable` | 典型来源 |
| --- | --- | --- | --- |
| `invalid_domain` | 域名格式无效，例如只有一级标签或非法字符 | `false` | 输入预检，不请求 Cloudflare |
| `already_exists` | 域名已在该账号且 `skip_existing=false` | `false` | 预检或创建前核对 |
| `rate_limit` | Cloudflare 限流，例如 HTTP 429 或限流载荷 | `true` | 重试耗尽后的失败 |
| `server_error` | Cloudflare 5xx 或可重试的源站临时错误 | `true` | 重试耗尽后的失败 |
| `network_error` | 网络错误或请求超时 | `true` | 重试耗尽后的失败 |
| `cancelled` | 取消导致请求中断；对外该项记为 `status=cancelled` 且 `error_kind` 为空字符串 | `false` | 取消时正在执行的请求 |
| `manual` | 其余被 Cloudflare 拒绝的语义错误，例如权限不足、域名冲突 | `false` | 上游返回不可重试错误 |

#### 结构化事件

`events[]` 每项包含：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `ts` | string | 事件时间 |
| `level` | enum | `info` / `success` / `warning` / `error` |
| `domain` | string | 关联域名；任务级事件为空字符串 |
| `message` | string | 可读事件说明 |

典型事件包括：开始读取账号已有域名、开始并发创建及本轮参数、限流或临时错误退避(带域名、等待秒数与第几次重试)、单项创建成功或失败、取消请求、任务终态汇总。事件用于界面时间线展示，不替代计数与逐项状态。

### 批量建域接口

#### 创建批量建域任务

`POST /api/v1/zones/batch-tasks`

请求体：

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `account` | string | 是 | — | 目标账号名，去除首尾空白后不能为空，且必须存在于当前配置 |
| `domains` | string[] | 是 | — | 去除空白与空串后为 1 到 50 项；可传 URL 或带 `www.` 的写法，由后端规范化；格式无效的项保留为失败项 |
| `skip_existing` | boolean | 否 | `true` | `true` 时账号内已存在域名记为 `skipped`；`false` 时记为 `error` 且 `error_kind=already_exists` |
| `workers` | integer | 否 | `2` | 并发创建数，范围 `1` 到 `20` |
| `interval` | number | 否 | `0.5` | 请求最小间隔秒数，范围 `0` 到 `60`；`0` 表示不设固定间隔，但仍保留触发限流或临时错误后的自适应退避 |
| `max_retries` | integer | 否 | `5` | 单个 Cloudflare 请求的最大自动重试次数，范围 `0` 到 `10`；每次重试优先遵循 `Retry-After` 或 `Ratelimit` 重置头，否则指数退避 |

请求示例：

```json
{
  "account": "t1",
  "domains": ["example.org", "https://www.example.net/path", "bad domain"],
  "skip_existing": true,
  "workers": 2,
  "interval": 0.5,
  "max_retries": 5
}
```

响应：`200`，返回完整的 `ZoneBatchSnapshot`；任务已进入队列，后续通过查询接口轮询。`items` 中格式无效或列表内重复的项在创建响应中即可为终态，其余为 `queued`。

响应示例：

```json
{
  "batch_id": "zb-0001",
  "account": "t1",
  "status": "pending",
  "phase": "queued",
  "params": { "workers": 2, "interval": 0.5, "max_retries": 5 },
  "skip_existing": true,
  "total": 3,
  "processed": 2,
  "created": 0,
  "skipped": 1,
  "failed": 1,
  "cancelled": 0,
  "retryable_failed": 0,
  "queued": 1,
  "retrying": 0,
  "in_flight": [],
  "can_cancel": true,
  "can_continue": false,
  "can_retry": false,
  "items": [
    {
      "index": 0,
      "domain": "example.org",
      "status": "queued",
      "message": "",
      "zone_id": "",
      "zone_status": "",
      "nameservers": [],
      "retryable": false,
      "error_kind": "",
      "attempts": 0,
      "retry_delay": 0.0,
      "retry_until": "",
      "retry_kind": "",
      "started_at": "",
      "finished_at": "",
      "elapsed_ms": 0
    },
    {
      "index": 1,
      "domain": "example.net",
      "status": "skipped",
      "message": "列表内重复，已跳过",
      "zone_id": "",
      "zone_status": "",
      "nameservers": [],
      "retryable": false,
      "error_kind": "",
      "attempts": 0,
      "retry_delay": 0.0,
      "retry_until": "",
      "retry_kind": "",
      "started_at": "",
      "finished_at": "2026-12-20T09:30:00+00:00",
      "elapsed_ms": 0
    },
    {
      "index": 2,
      "domain": "bad domain",
      "status": "error",
      "message": "域名格式无效，请填写根域名，例如 example.com",
      "zone_id": "",
      "zone_status": "",
      "nameservers": [],
      "retryable": false,
      "error_kind": "invalid_domain",
      "attempts": 0,
      "retry_delay": 0.0,
      "retry_until": "",
      "retry_kind": "",
      "started_at": "",
      "finished_at": "2026-12-20T09:30:00+00:00",
      "elapsed_ms": 0
    }
  ],
  "events": [
    {
      "ts": "2026-12-20T09:30:00+00:00",
      "level": "info",
      "domain": "",
      "message": "任务已创建，共 3 个域名"
    }
  ],
  "error": "",
  "started_at": "",
  "finished_at": "",
  "elapsed_ms": 0,
  "run_seq": 0,
  "create_total": 0,
  "create_done": 0,
  "create_elapsed_ms": 0
}
```

说明：上例为字段形状示意；`run_seq` 在任务真正开始执行时递增为 `1`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `请选择目标账号` | `account` 去除空白后为空 |
| `400` | `至少填写一个域名` | 去除空白与空串后 `domains` 为空 |
| `400` | `单次最多添加 50 个域名，请分批提交` | 去除空白与空串后 `domains` 超过 50 项，重复项也计入上限 |
| `400` | `未知账号: <name>` | 目标账号不在当前配置中 |
| `400` | `并发数需为 1~20 的整数` | `workers` 超出范围 |
| `400` | `请求间隔需为 0~60 秒` | `interval` 超出范围或不是有限数 |
| `400` | `最大重试次数需为 0~10 的整数` | `max_retries` 超出范围 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | JSON 字段缺失、类型错误或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

#### 查询批量建域任务

`GET /api/v1/zones/batch-tasks/{batch_id}`

响应：`200`，返回 `ZoneBatchSnapshot`。任务活跃时客户端建议每 `1000ms` 轮询一次，进入终态后停止自动轮询；页面重新获得焦点时可立即刷新一次。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `批量建域任务不存在: {batch_id}` | 任务不存在、已被淘汰或服务已重启 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 取消批量建域任务

`POST /api/v1/zones/batch-tasks/{batch_id}/cancel`

无请求体。响应：`200`，返回取消请求生效后的 `ZoneBatchSnapshot`；通常 `status=cancelling`、`phase=cancelling`、`can_cancel=false`。worker 会在当前请求返回或可中断等待点退出后收敛为 `cancelled`。

取消语义：

- 不再启动任何新的域名创建；排队中的项在终态时转为 `cancelled`，`message` 为 `任务已取消，未执行`。
- 已在进行的请求尽力在引擎的可中断等待点退出；如果请求已经成功返回，该项仍记为 `created`；如果请求被中断，该项记为 `cancelled`。
- 已创建的 zone 不会回滚；已跳过与失败结果保留。
- 重复调用取消接口：任务仍为活跃或 `cancelling` 时幂等返回当前快照；任务已到终态时返回 `409`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `批量建域任务不存在: {batch_id}` | 任务不存在或已失效 |
| `409` | `任务已结束，不能取消` | 任务已进入终态 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 继续未处理项

`POST /api/v1/zones/batch-tasks/{batch_id}/continue`

无请求体。把 `queued` 与 `cancelled` 项重置为 `queued`，`status` 回到 `pending`，`phase` 回到 `queued`，`run_seq` 在 worker 启动时递增；重新读取账号已有域名后按相同 `params` 创建。已创建的项不会重复创建；已跳过的项保持跳过；失败项保持原状，需要重试时走 `retry`。

响应：`200`，返回任务快照，通常 `status=pending`；worker 可能已开始或完成本轮，响应会如实返回当前快照(`running` 或终态同样合法)。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `批量建域任务不存在: {batch_id}` | 任务不存在或已失效 |
| `409` | `任务仍在运行，不能继续` | 任务处于 `pending` / `running` / `cancelling` |
| `409` | `没有未处理的域名` | 终态但没有 `queued` 或 `cancelled` 项 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 重试可重试失败项

`POST /api/v1/zones/batch-tasks/{batch_id}/retry`

无请求体。只选中 `status=error` 且 `retryable=true` 的项重置为 `queued`；`status` 回到 `pending`，`phase` 回到 `queued`，`run_seq` 在 worker 启动时递增。执行前同样重新读取账号已有域名：如果某项在重试前已经存在于账号中，`skip_existing=true` 时记为新 `skipped` 并返回该 zone 的 ID、状态与 nameservers，`skip_existing=false` 时记为 `error` 且 `error_kind=already_exists`。不可重试失败项不会被选中，也不会被改写。

响应：`200`，返回任务快照，通常 `status=pending`；worker 可能已开始或完成本轮，响应会如实返回当前快照(`running` 或终态同样合法)。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `批量建域任务不存在: {batch_id}` | 任务不存在或已失效 |
| `409` | `任务仍在运行，不能重试` | 任务处于 `pending` / `running` / `cancelling` |
| `409` | `没有可重试的失败项` | 终态但没有 `status=error` 且 `retryable=true` 的项 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

### 域名移除接口

`POST /api/v1/zones/delete`

从指定 Cloudflare 账号永久删除单个 zone（域名管理页批量移除逐项调用）。操作会同时删除该 zone 的 DNS 记录与 Cloudflare 配置，不可恢复；

接口不写本地快照，需要备份请先在高级页或域名详情页导出。批量移除由前端冻结所选域名后以最多 4 个并发独立调用本接口，单项失败不影响其它项，并在每项成功后更新列表；前端在调用前通过二次确认弹窗说明范围、并发与后果，接口本身不要求确认词。

请求体：

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `account` | string | 是 | — | 目标账号名，去空白后不能为空且必须存在于当前配置 |
| `zone` | string | 是 | — | 要移除的域名（zone 名），必须在账号当前 zone 列表中 |
| `zone_id` | string | 否 | `""` | 目标 Zone ID；非空时必须与解析到的 zone ID 一致，不一致返回 `409`，用于界面防误删已重建或已变化的域名 |

响应：`200`，返回删除结果：

```json
{
  "account": "example-account",
  "zone": "example.com",
  "zone_id": "023e105f4ecef8ad9ca31a8372d0c353",
  "deleted": true
}
```

执行语义：

- 删除前通过账号目录快照解析目标 zone；不存在返回 `404`。目录快照新鲜时直接解析，缺失或过期时同步回源，同账号并发未命中合并为一次读取，避免并发删除重复读取整表。请求提供非空 `zone_id` 时必须与解析到的 zone ID 一致，否则返回 `409`。
- 调用 Cloudflare `DELETE /zones/{zone_id}`；上游异常转为 `502`，不把失败包装成成功。
- 成功后从目录快照中移除已删除项并写穿 SQLite（缓存未命中时保持未缓存），递增目录 `revision`，并写一条 `audit_log`：`kind=single_delete`、`account=目标账号`、`detail=zone {域名} {zone_id}`；审计失败不影响删除结果。
- 不支持批量原子删除：前端最多同时发起 4 个独立请求，已成功的项不会因后续失败回滚；调用方按逐项结果提示成功与失败项并支持重试失败项。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `请选择目标账号` | `account` 为空 / 仅空白 |
| `400` | `未知账号: [...]` | 账号不在当前配置 |
| `400` | `请选择要移除的域名` | `zone` 为空 / 仅空白 |
| `404` | `域名不在该账号中: {zone}` | 目标 zone 不存在于账号列表 |
| `409` | `域名信息已变化，请刷新列表后重试` | 请求携带的 `zone_id` 与解析到的 zone ID 不一致 |
| `502` | `移除域名失败: {原因}` | Cloudflare 删除失败或账号配置/引擎初始化失败 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

### 待迁移域名跨账号移除任务

扫描当前账号或全部已配置账号中状态为 `moved`（界面显示“待迁移”）的 zone，经用户确认后由后端异步任务逐账号复核并永久删除。删除不可恢复，会同时删除 zone 的 DNS 记录与 Cloudflare 配置；任务不写本地快照，需要备份请先导出。任务驻进程内存，重启或淘汰后返回 `404`。

任务流程分为选择范围、扫描、等待确认、删除四个阶段：创建任务时通过 `scope` 选择只扫描当前账号或全部已配置账号；扫描通过 fresh 读取绕过目录快照缓存，最多同时扫描 4 个账号，每个账号的扫描状态、Zone 总数与待迁移数量实时写入快照 `account_scans`，发现的目标实时进入快照 `items` 供界面列出；

扫描完成后进入 `awaiting_confirm`，客户端提交勾选目标后才开始删除。删除阶段按账号重新读取最新 zone 列表，只有 `zone_id` 仍存在且状态仍为 `moved` 才调用删除；状态已变化或已不存在的项记为 `skipped`。

```mermaid
flowchart LR
    P["pending<br>排队"] --> S["scanning<br>扫描账号"]
    S --> A["awaiting_confirm<br>等待确认"]
    S --> D["done / partial / failed"]
    A --> X["cancelled<br>取消"]
    A --> R["deleting<br>复核并删除"]
    R --> C["cancelling<br>取消中"]
    C --> X
    R --> T["done / partial / failed"]
    T -->|"retry 可重试失败项"| R
```

- **活跃状态**：`pending`、`scanning`、`deleting`、`cancelling`；`awaiting_confirm` 不是终态，但前端无需持续轮询，确认后恢复轮询；终态为 `done`、`partial`、`failed`、`cancelled`。
- **终态判定**：
  - `cancelled`：用户取消；已移除的 zone 不回滚，未开始的项转为 `cancelled`。
  - `done`：未取消，没有删除失败且所有账号扫描成功，包括没有发现目标或全部目标为 `removed`/`skipped`。
  - `partial`：未取消，存在删除失败或账号扫描失败，且至少有 `removed` 或 `skipped` 项；或扫描完成但未发现目标且部分账号读取失败。
  - `failed`：未取消且存在失败项，但没有任何 `removed`/`skipped` 项；或全部账号扫描失败。
- **逐项状态**：

| 状态 | 含义 | 是否终态 |
| --- | --- | --- |
| `available` | 扫描发现，等待确认 | 否 |
| `queued` | 已确认或重试入队，等待删除 | 否 |
| `in_flight` | 已占用工作槽位，正在请求 Cloudflare | 否 |
| `retrying` | 请求遇到限流或临时错误，正在等待退避重试；仍占用工作槽位 | 否 |
| `removed` | 删除成功 | 是 |
| `skipped` | 未选择、状态已变化或 zone 已不存在而跳过 | 是 |
| `error` | 删除或删除前复核失败，见 `message`、`error_kind`、`retryable` | 是 |
| `cancelled` | 任务取消导致未完成或未开始 | 是 |

#### 快照字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | string | 任务标识，例如 `zr-0001` |
| `status` | enum | `pending` / `scanning` / `awaiting_confirm` / `deleting` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `scope` | enum | `account`（仅当前账号）或 `all`（全部已配置账号） |
| `account` | string | `scope=account` 时为目标账号名；`scope=all` 时为空字符串 |
| `params` | object | 本轮实际生效的 `scan_workers`(固定 4，账号间扫描并发)、`workers`(固定 4，账号内删除并发)、`interval`(固定 0.5)、`max_retries`(固定 5) |
| `accounts_total` | integer | 任务创建时纳入本次扫描的账号总数（`scope=account` 时为 1） |
| `accounts_scanned` | integer | 已完成扫描尝试的账号数，包含读取失败账号，等于 `account_scans` 中 `status=done` 或 `error` 的数量 |
| `current_account` | string | 最近开始扫描或当前正在删除的账号；并行扫描时以 `account_scans` 为准，空闲时为空字符串 |
| `total` | integer | 扫描发现的待迁移域名总数，等于 `items` 长度 |
| `processed` | integer | 已到终态的项数，等于 `removed + skipped + failed + cancelled` |
| `available` | integer | 已发现、等待确认的项数 |
| `queued` | integer | 已确认、等待开始的项数 |
| `in_flight` | string[] | 当前占用工作槽位的项，格式为 `account/zone`，包含 `retrying` 项 |
| `retrying` | integer | 正在限流或临时错误退避重试的数量，是 `in_flight` 的子集 |
| `removed` | integer | 已删除数量 |
| `skipped` | integer | 跳过数量 |
| `failed` | integer | 失败数量，包含可重试与不可重试失败 |
| `cancelled` | integer | 已取消数量 |
| `retryable_failed` | integer | 失败项中 `retryable=true` 的数量 |
| `can_confirm` | boolean | 仅 `awaiting_confirm` 且存在 `available` 项时为 `true` |
| `can_cancel` | boolean | 仅 `pending`、`scanning`、`awaiting_confirm`、`deleting` 时为 `true` |
| `can_retry` | boolean | 终态且存在 `status=error` 且 `retryable=true` 的项时为 `true` |
| `items` | object[] | 逐项状态，按扫描发现顺序排列，见下文 |
| `account_scans` | object[] | 各账号扫描状态与数量，按任务创建时纳入的账号顺序排列，见下文 |
| `account_errors` | object[] | 账号扫描失败列表，每项含 `account`、`error` |
| `events` | object[] | 结构化事件，按时间顺序排列，最多保留最近 400 条 |
| `error` | string | 任务级错误，无错误为空字符串 |
| `started_at` | string | 首次开始执行时间，未开始为空字符串 |
| `finished_at` | string | 最近一次进入终态的时间，活跃或等待确认时为空字符串 |
| `elapsed_ms` | integer | 各轮执行累计活跃耗时，不含等待确认时间 |
| `run_seq` | integer | 执行轮次；首次扫描为 `1`，确认删除与每次重试递增 |

快照满足以下不变量：

- `total == len(items)`
- `processed == removed + skipped + failed + cancelled`
- `processed + queued + len(in_flight) + available == total`
- `retrying <= len(in_flight)`
- `retryable_failed <= failed`
- `items` 的 `index` 从 `0` 连续递增，顺序不随并发完成变化
- `in_flight` 等于状态为 `in_flight` 或 `retrying` 的项按 `account/zone` 组成的列表
- `can_confirm == (status == "awaiting_confirm" and available > 0)`
- `len(account_scans) == accounts_total`，账号顺序与任务创建时一致
- `accounts_scanned == count(account_scans.status in {done, error})`
- `sum(account_scans.moved_total) == total`
- `account_scans` 中 `status=scanning` 的数量不超过 `params.scan_workers`

账号扫描字段（`account_scans[]`）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 账号名 |
| `status` | enum | `pending` 等待扫描 / `scanning` 扫描中 / `done` 扫描完成 / `error` 读取失败 / `cancelled` 已取消或任务级异常中断 |
| `zones_total` | integer | 账号 zone 列表中的 zone 总数；未读取完成或读取失败为 `0` |
| `moved_total` | integer | 该账号已发现的待迁移域名数量，扫描中随发现递增，完成后等于该账号发现总数 |
| `error` | string | 账号读取失败原因；仅 `status=error` 时非空 |
| `started_at` | string | 本轮扫描开始时间，未开始为空字符串 |
| `finished_at` | string | 扫描完成、失败或取消时间，未结束为空字符串 |
| `elapsed_ms` | integer | 账号扫描耗时；扫描中为快照时刻的已用时间，未开始为 `0` |

逐项字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | integer | 扫描发现顺序下标，从 `0` 开始 |
| `account` | string | 所属账号名 |
| `zone` | string | zone 名（域名） |
| `zone_id` | string | Cloudflare Zone ID；删除与复核都按它匹配 |
| `zone_status` | string | 最近一次观测到的 Zone 状态；扫描发现时为 `moved` |
| `status` | enum | 见逐项状态 |
| `message` | string | 面向用户的说明或错误原文 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true`，表示限流、服务端临时错误或网络错误 |
| `error_kind` | enum | `rate_limit` / `server_error` / `network_error` / `cancelled` / `manual`，非失败项为空字符串 |
| `attempts` | integer | 本轮观测到的自动重试次数，重试入队后从 `0` 开始 |
| `retry_delay` | number | 当前退避等待秒数，`status=retrying` 时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，`status=retrying` 时有效，否则为空字符串 |
| `retry_kind` | enum | `rate_limit` / `server_error` / `network_error`，非重试状态为空字符串 |
| `started_at` | string | 本轮开始处理时间，排队中为空字符串 |
| `finished_at` | string | 进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 本轮处理耗时；进行中或重试中为快照时刻的已用时间，未开始为 `0` |

事件字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `ts` | string | 事件时间 |
| `level` | enum | `info` / `success` / `warning` / `error` |
| `account` | string | 关联账号；任务级事件为空字符串 |
| `zone` | string | 关联域名；任务级或账号级事件为空字符串 |
| `message` | string | 可读事件说明 |

典型事件包括：创建任务、开始并行扫描、开始扫描账号、发现待迁移域名、账号发现目标或无目标、读取失败、扫描完成等待确认、确认目标、单项删除成功/跳过/失败、限流退避、取消请求与终态汇总。

#### 创建待迁移移除任务

`POST /api/v1/zones/moved-removal-tasks`

请求体可选；省略时等价于 `{"scope":"all","account":""}`。

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `scope` | enum | 否 | `all` | `account` 只扫描当前指定账号；`all` 扫描全部已配置账号 |
| `account` | string | 否 | `""` | `scope=account` 时必填，去除首尾空白后必须存在于当前配置；`scope=all` 时忽略 |

立即返回初始快照（通常 `status=pending` 或 `scanning`），后台扫描选中账号中状态为 `moved` 的 zone；扫描发现的目标实时写入快照 `items`。接口不执行删除。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `当前没有可用账号` | `scope=all` 且账号配置为空 |
| `400` | `请选择目标账号` | `scope=account` 且 `account` 去除空白后为空 |
| `400` | `未知账号: <name>` | `scope=account` 且账号不在当前配置中 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | `scope` 非法、字段类型错误或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

#### 查询待迁移移除任务

`GET /api/v1/zones/moved-removal-tasks/{task_id}`

响应：`200`，返回 `MovedRemovalSnapshot`。`pending`、`scanning`、`deleting`、`cancelling` 状态建议每 `1000ms` 轮询一次；进入 `awaiting_confirm` 后停止自动轮询，等待用户确认或取消；进入终态后停止自动轮询。页面重新获得焦点时可立即刷新一次。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `待迁移域名移除任务不存在: {task_id}` | 任务不存在、已被淘汰或服务已重启 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 确认要移除的目标

`POST /api/v1/zones/moved-removal-tasks/{task_id}/confirm`

请求体：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `targets` | object[] | 是 | 要移除的目标，不能为空；每项含 `account` 与 `zone_id` |
| `targets[].account` | string | 是 | 扫描结果中的账号名，去除首尾空白后匹配 |
| `targets[].zone_id` | string | 是 | 扫描结果中的 Zone ID，去除首尾空白后匹配 |

同一请求内重复的目标会被去重；只接受本任务扫描结果中 `status=available` 的项。确认后所有未选择的 `available` 项转为 `skipped`（`未选择，不删除`），选中项转为 `queued`，任务进入 `deleting` 并开始后台删除。

响应：`200`，返回任务快照；通常 `status=deleting`，worker 可能已开始或完成，响应会如实返回当前快照。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `待迁移域名移除任务不存在: {task_id}` | 任务不存在或已失效 |
| `400` | `请选择要移除的域名` | `targets` 为空或各项均为空白 |
| `400` | `目标不在本次移除列表中: {account}/{zone_id}` | 目标不属于本任务的 `available` 项 |
| `409` | `任务当前状态不能确认删除` | 任务不处于 `awaiting_confirm` |
| `422` | `请求参数格式错误：...` | 请求体结构或字段类型错误 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 取消待迁移移除任务

`POST /api/v1/zones/moved-removal-tasks/{task_id}/cancel`

无请求体。响应：`200`，返回取消生效后的任务快照。

取消语义：

- `awaiting_confirm` 状态直接转为 `cancelled`，所有 `available` 项转为 `cancelled`（`任务已取消，未执行`）。
- `pending`、`scanning`、`deleting` 状态转入 `cancelling` 并传递停止信号；等待可中断点后收敛为 `cancelled`，排队项转为 `cancelled`（`任务已取消，未执行`），进行中的请求尽力中断，已成功删除的项仍记为 `removed`。
- 已删除的 zone 不会回滚；取消后的未执行项不提供一键续删，需要重新扫描并确认。
- `cancelling` 状态重复调用保持幂等并返回当前快照；已到终态时返回 `409`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `待迁移域名移除任务不存在: {task_id}` | 任务不存在或已失效 |
| `409` | `任务已结束，不能取消` | 任务已进入终态 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 重试可重试失败项

`POST /api/v1/zones/moved-removal-tasks/{task_id}/retry`

无请求体。只选中 `status=error` 且 `retryable=true` 的项重置为 `queued`，任务回到 `deleting`，`run_seq` 递增；取消项、`skipped` 项与不可重试失败项保持不变。删除前按账号重新读取最新 zone 列表并再次复核 `zone_id` 与 `moved` 状态。

响应：`200`，返回任务快照；通常 `status=deleting`，worker 可能已开始或完成，响应会如实返回当前快照。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `404` | `待迁移域名移除任务不存在: {task_id}` | 任务不存在或已失效 |
| `409` | `任务当前状态不能重试` | 任务仍处于扫描、等待确认、删除、取消中状态 |
| `409` | `没有可重试的失败项` | 任务处于终态但没有 `status=error` 且 `retryable=true` 的项 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 执行语义

- **扫描**：按任务 `scope` 并行扫描纳入的账号，最多同时扫描 `scan_workers=4` 个账号，每个账号独立调用引擎 fresh `get_all_zones()` 并绕过目录快照缓存；各账号使用独立客户端与账号级限速器。
  - 只收集 `status == "moved"` 且 `id`、`name` 非空的 zone，发现一个就追加到 `items`（`available`）并递增对应 `account_scans[].moved_total`，供前端在扫描过程中实时展示；`items` 的 `index` 按并发发现完成的先后顺序连续分配。
  - 账号开始时更新 `account_scans[].status=scanning` 并写入事件，完成时更新 `done`、`zones_total` 与 `moved_total`，读取失败写入 `error`、`account_errors` 并继续其他账号；全部账号失败时终态为 `failed`。扫描阶段不使用确认目标。
- **并发与限速**：扫描阶段最多 4 个账号并发读取；删除阶段按账号串行，账号内最多 4 个并发删除；引擎客户端使用 `workers=4`、`interval=0.5`、`max_retries=5`、`always_rate_limit=True`，共享账号级限速器与退避重试；代理池在任务创建时使用当前进程配置，任务进行中修改代理只影响之后新建的任务。
- **删除前复核**：每个有选中目标的账号重新创建账号客户端并读取最新 zone 列表，按 `zone_id` 匹配。列表读取失败时该账号所有 `queued` 项记为 `error`（`读取账号域名失败: ...`，按原因分类可重试性），不执行删除。zone 已不存在时记为 `skipped`（`zone 已不在账号中，未执行删除`）；状态不是 `moved` 时记为 `skipped`（`状态已变为 {status}，未执行删除`）；只有仍为 `moved` 才调用 `delete_zone(zone_id)`。
- **失败分类**：引擎自动重试通过 `[RETRY]` 日志映射为逐项 `retrying` 状态、`attempts`、`retry_delay`、`retry_until`、`retry_kind` 与 `warning` 事件；最终失败按限流、服务端临时错误、网络错误标记 `retryable=true`，其余为 `manual` 且不可重试。
- **缓存失效**：账号内存在 `removed` 项时，在账号处理完成后失效该账号目录快照（内存与 SQLite）；前端在任务终态后刷新所有受影响账号的域名列表与目录缓存。
- **审计**：任务进入删除阶段后的终态时，对每个有选中或重试目标的账号写一条 `audit_log`：`kind=batch_delete`、`account=目标账号`、`detail` 含 `moved_removals`、`task={task_id}`、`run={run_seq}` 及 `removed/skipped/failed/cancelled` 计数；审计失败不影响任务结果。
- **内存与淘汰**：进程内同时最多执行 1 个待迁移移除任务，保留最近 20 个任务；超过上限时优先淘汰最早进入终态的任务，活跃与 `awaiting_confirm` 任务不淘汰。服务重启后任务返回 `404`。

### 按清单批量移除域名任务

按清单批量移除域名任务由域名管理页“按清单移除”入口创建：用户上传或粘贴域名清单并选择账号范围，任务 fresh 读取账号 zone 列表并按清单匹配域名（不限制 zone 状态），列出匹配结果与未匹配条目供用户勾选确认，确认后逐项复核并永久删除。

清单内的域名是**删除目标**，与白名单限定操作范围的语义一致；清单支持可选 `account` 列。完整设计见 [ZONE_LIST_REMOVAL_DESIGN.md](ZONE_LIST_REMOVAL_DESIGN.md)。任务驻进程内存，重启或淘汰后返回 `404`。

```mermaid
flowchart LR
    P["pending<br>排队"] --> S["scanning<br>按清单匹配"]
    S --> A["awaiting_confirm<br>等待勾选确认"]
    S --> D["done / partial / failed"]
    A --> R["deleting<br>复核并删除"]
    A --> X["cancelled<br>取消"]
    R --> C["cancelling<br>取消中"]
    C --> X
    R --> T["done / partial / failed"]
    T -->|"retry 可重试失败项"| R
```

- **活跃状态**：`pending`、`scanning`、`deleting`、`cancelling`；`awaiting_confirm` 停止自动轮询，确认后恢复；终态为 `done`、`partial`、`failed`、`cancelled`。
- **终态判定**：未取消且无删除失败且无账号扫描失败为 `done`；存在删除失败或账号扫描失败且至少有 `removed` 或 `skipped` 项为 `partial`；其余失败场景为 `failed`；取消收敛为 `cancelled`。扫描未匹配到任何域名时：账号均读取成功为 `done`，存在读取失败账号为 `partial`，全部账号读取失败为 `failed`。

#### 清单预览与解析

`POST /api/v1/zones/list-removal-preview`

请求体为原始清单文本字节（UTF-8 / UTF-8-SIG，上限 `2MB`），不使用 JSON 包装；解析规则与创建任务一致。响应 `200` 返回 `ListRemovalPreviewResponse`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `entries_total` | integer | 规范化去重后的有效条目数 |
| `account_entries_total` | integer | 其中带非空 `account` 限定的条目数 |
| `duplicate_total` | integer | 去重丢弃的重复条目数 |
| `invalid_total` | integer | 无法解析的无效行数 |
| `invalid_items` | object[] | 无效明细前 200 条：`{line, raw, reason}`；`line` 从 1 开始，`reason` 为 `域名格式无效` 或 `缺少域名` |
| `preview_items` | object[] | 有效条目预览前 200 条：`{account, zone}` |

解析规则：纯文本每行一个域名、URL 或 Markdown 链接，空行与 `#` 开头注释忽略，沿用白名单规则提取 hostname 并去除 `www.`/`*.` 后转小写；首个非空 CSV 记录包含 `zone` 列（不区分大小写）时按 CSV 解析，`zone` 必填、`account` 可选、其余列忽略；按 `(account.lower(), zone)` 去重。`account` 为空表示对所选范围内所有账号生效。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `请提供域名清单` | 文本为空或仅空白 |
| `400` | `清单内容过大（上限 2MB）` | UTF-8 字节数超过上限 |
| `400` | `清单解码失败: ...` | 请求体不是有效 UTF-8 |
| `400` | `清单 CSV 格式无效: ...` | CSV 解析失败 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 创建任务

`POST /api/v1/zones/list-removal-tasks`

请求体为 JSON `ListRemovalTaskCreate`：

| 字段 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `scope` | enum | 否 | `all` | `account`（仅当前账号）或 `all`（全部已配置账号） |
| `account` | string | `scope=account` 时是 | `""` | 目标账号名，去空白后匹配配置账号 |
| `text` | string | 是 | — | 清单原文，服务端重新解析，不信任客户端解析结果 |

服务端解析文本并把清单账号名按配置账号名忽略大小写归一为显示名；至少需要 1 条有效条目。响应 `200` 返回初始 `ListRemovalSnapshot`，任务标识形如 `zl-0001`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `请提供域名清单` | `text` 为空或仅空白 |
| `400` | `清单内容过大（上限 2MB）` | `text` 的 UTF-8 字节数超过上限 |
| `400` | `清单中没有有效域名` | 解析后没有任何有效条目 |
| `400` | `请选择目标账号` | `scope=account` 且 `account` 去空白后为空 |
| `400` | `未知账号: {account}` | `scope=account` 的账号不在当前配置 |
| `400` | `当前没有可用账号` | `scope=all` 且当前无可用账号 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |
| `422` | `请求参数格式错误：...` | 请求体结构或字段类型错误 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 查询、确认、取消与重试

- `GET /api/v1/zones/list-removal-tasks/{task_id}`：读取快照；不存在、已淘汰或服务重启返回 `404`，`detail` 为 `按清单移除任务不存在: {task_id}`。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/confirm`：请求体 `{targets: [{account, zone_id}]}`；重复目标去重，只接受本任务 `status=available` 的项；确认后未选 `available` 项转 `skipped`（`未选择，不删除`），选中项转 `queued`，任务进入 `deleting`。缺少目标或目标不在列表返回 `400`，非 `awaiting_confirm` 返回 `409`，任务不存在返回 `404`。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/cancel`：无请求体；`awaiting_confirm` 直接转 `cancelled` 且所有 `available` 项转 `cancelled`（`任务已取消，未执行`）；`pending`/`scanning`/`deleting` 转 `cancelling` 并传递停止信号，排队项转 `cancelled`；已成功删除项仍为 `removed` 且不回滚；`cancelling` 重复调用幂等，终态返回 `409`（`任务已结束，不能取消`）。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/retry`：无请求体；只把 `status=error` 且 `retryable=true` 的项重置为 `queued`，任务回到 `deleting`，`run_seq` 递增；重试前重新读取账号最新 zone 列表并再次复核；任务活跃或等待确认返回 `409`（`任务当前状态不能重试`），无可用失败项返回 `409`（`没有可重试的失败项`）。

#### 快照字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | string | 任务标识，例如 `zl-0001` |
| `status` | enum | `pending` / `scanning` / `awaiting_confirm` / `deleting` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `scope` | enum | `account` / `all` |
| `account` | string | `scope=account` 时目标账号名，否则空字符串 |
| `params` | object | 固定 `scan_workers=4`、`workers=4`、`interval=0.5`、`max_retries=5` |
| `accounts_total` | integer | 纳入任务的账号数（单账号范围为 1） |
| `accounts_scanned` | integer | 已到扫描终态的账号数 |
| `current_account` | string | 删除阶段当前账号 |
| `entries_total` | integer | 规范化去重后的有效清单条数 |
| `duplicate_total` | integer | 去重丢弃的重复条数 |
| `invalid_total` | integer | 无效行数 |
| `unmatched_entries_total` | integer | 未匹配条目总数 |
| `unmatched_entries` | object[] | 未匹配明细前 200 条：`{account, zone, reason}` |
| `total` | integer | 匹配到的 zone 总数，等于 `len(items)` |
| `processed` | integer | 已到终态的逐项数，等于 `removed + skipped + failed + cancelled` |
| `available`、`queued`、`retrying`、`removed`、`skipped`、`failed`、`cancelled`、`retryable_failed` | integer | 与逐项状态一致的计数 |
| `in_flight` | string[] | 正在请求或退避等待的 `account/zone` |
| `can_confirm`、`can_cancel`、`can_retry` | boolean | 是否可确认、取消、重试 |
| `items` | object[] | 逐项状态，字段与待迁移域名移除项一致（`index`、`account`、`zone`、`zone_id`、`zone_status`、`status`、`message`、`retryable`、`error_kind`、`attempts`、`retry_delay`、`retry_until`、`retry_kind`、`started_at`、`finished_at`、`elapsed_ms`） |
| `account_scans` | object[] | 账号扫描：`{account, status, zones_total, matched_total, error, started_at, finished_at, elapsed_ms}` |
| `account_errors` | object[] | 扫描失败账号 `{account, error}` |
| `events` | object[] | 结构化事件 `{ts, level, account, zone, message}`，最多保留最近 400 条 |
| `error`、`started_at`、`finished_at`、`elapsed_ms`、`run_seq` | 同待迁移域名移除 | 任务级错误、时间与轮次 |

快照不变量：`total == len(items)`；`processed == removed + skipped + failed + cancelled`；`processed + queued + len(in_flight) + available == total`；`retryable_failed <= failed`；`retrying <= len(in_flight)`；`unmatched_entries_total >= len(unmatched_entries)` 且 `len(unmatched_entries) <= 200`；`accounts_scanned` 等于 `account_scans` 中 `status=done|error` 的数量；`total` 等于各账号 `matched_total` 之和（扫描完成且未取消时）。

#### 执行语义

- **扫描匹配**：按 `scope` 最多同时扫描 `4` 个账号，每个账号独立客户端与限速器，fresh 读取 `get_all_zones()` 绕过目录快照；遍历清单中 `account` 为空或等于该账号的有效条目，按规范化 `zone.name` 忽略大小写匹配（同一账号匹配多个同名 zone 时按各自 `zone_id` 分别成为条目）；每发现新 `(account, zone_id)` 追加到 `items` 并分配连续 `index`（界面序号为 `index + 1`），递增该账号 `matched_total`。所有状态均可匹配，条目记录扫描时的 `zone_status`。
- **未匹配结算**：扫描结束后结算未匹配条目，`reason` 取值：`unknown_account`（清单账号不在当前配置）、`out_of_scope`（清单账号已配置但不在所选范围）、`not_found`（所选范围内未找到同名 zone 且相关账号读取成功）、`account_unverified`（相关账号读取失败无法确认）。`account` 为空条目只要任一适用账号匹配成功即不算未匹配；适用账号部分读取失败且未匹配成功记为 `account_unverified`。账号读取失败写入 `account_errors` 与 `account_scans[].status=error`，不阻塞其他账号。
- **删除前复核**：删除阶段按账号串行、账号内最多 `4` 个并发；每个有选中目标的账号重新读取最新 zone 列表，按 `zone_id` 查找。读取失败时该账号所有 `queued` 项记为 `error`（`读取账号域名失败: ...`，按错误分类可重试性）；`zone_id` 不存在记为 `skipped`（`zone 已不在账号中，未执行删除`）；存在但规范化名称与条目不一致记为 `skipped`（`域名信息已变化，未执行删除`）；复核通过后调用 `delete_zone(zone_id)`，不限制 zone 状态。
- **限速、失败分类与重试**：沿用固定并发、间隔、重试与 `[RETRY]` 日志到 `retrying` 字段映射；限流、服务端临时错误、网络错误标记 `retryable=true`，其余为 `manual` 不可重试；单项失败不中断整批，`retry` 只重试可重试失败项并在删除前再次复核。
- **缓存与审计**：账号内存在 `removed` 项时在账号处理完成后失效该账号目录快照（内存与 SQLite）；任务进入删除阶段后的终态，对每个有选中或重试目标的账号写 `audit_log`，`kind=batch_delete`，`detail` 含 `list_removals`、`task={task_id}`、`run={run_seq}` 与 `removed/skipped/failed/cancelled` 计数；审计失败不影响任务结果。
- **内存与淘汰**：进程内同时最多执行 1 个按清单移除任务，保留最近 20 个任务；超过上限时优先淘汰最早进入终态的任务，活跃与 `awaiting_confirm` 任务不淘汰；任务失效（`404`）后保留最后快照供核对，重新提交创建新任务并重新编号。

### 执行语义

- **域名规范化**：每轮创建前，后端先对输入去空白、提取根域名并转小写；同一批内规范化后重复的项记为 `skipped`，格式无效项记为 `error` 且 `error_kind=invalid_domain`。`domains` 的 1 到 50 上限按调用方传入的非空原始项计算。
- **预检**：每轮开始时调用一次账号 zone 列表读取，得到账号内已有域名集合；预检也走同一限速器。读取失败属于任务级错误：`status=failed`、`phase=finished`、`error` 写入 `读取账号域名失败: <原因>`，未开始的项保持 `queued`，之后可用 `continue` 重试。
- **并发与限速**：`workers` 是并发创建的工作槽位数；`interval` 是 Cloudflare API 请求之间的最小间隔，所有请求共用同一限速器，因此实际请求速率受二者共同约束。触发 429 或可重试临时错误后，限速器临时放大间隔，重试按 `Retry-After`、`Ratelimit` 重置头或指数退避等待。
- **重试状态回传**：引擎每次自动重试都会在日志中输出 `[RETRY]`；适配层按执行线程绑定到当前域名，把该项更新为 `retrying`，写入 `attempts`、`retry_delay`、`retry_until`、`retry_kind` 与一条 `warning` 事件。重试成功或最终失败后清除退避字段；最终失败按错误分类表写入 `retryable` 与 `error_kind`。
- **代理**：任务创建时使用当前进程已启用的全局代理池；任务进行中修改代理配置只影响之后新建的任务。
- **缓存失效**：每轮结束且本轮存在 `created` 项时，失效目标账号的目录快照（内存与 SQLite）；前端在任务进入终态时刷新域名与账号数据。
- **审计**：每轮进入终态写一条 `audit_log`，`kind=execute`，`account=目标账号`，`detail` 含 `create_zones` 与 `created/skipped/failed/cancelled` 计数及 `batch_id`、`run_seq`；审计失败不影响任务结果。
- **内存与淘汰**：进程内最多同时执行 2 个批量任务，保留最近 20 个任务；超过上限时优先淘汰最早进入终态的任务，活跃任务不淘汰。
- **结果顺序**：`items` 始终按初始输入顺序返回；并发完成顺序不影响 `index` 与排序。
- **取消延迟**：正在等待 `Retry-After` 或限速器放行的请求会在可中断等待点尽快退出；正在进行的 HTTP 请求最多等待其请求超时。界面在 `cancelling` 阶段显示仍在进行的域名，不提前显示已取消。

### 跨账号查找扫描接口

跨账号查找由服务端后台扫描任务执行：按配置账号查询单个 zone 名（`get_zone_by_name`，不限制 `status=active`），只读，不修改目录快照，不读取 DNS 记录。扫描结果与事件驻进程内存，任务不存在、被淘汰或服务重启后返回 `404`（`detail` 为字符串）。原 `/api/v1/find/scans` 单域名扫描接口保持兼容；域名管理页 `/zones` 的“跨账号查找”弹窗使用批量扫描接口，设计见 [CROSS_ACCOUNT_FIND_DESIGN.md](CROSS_ACCOUNT_FIND_DESIGN.md)。

#### 域名清单预览

`POST /api/v1/find/domains-preview`

- 请求体为原始清单文本（`Content-Type` 任意，UTF-8/UTF-8-SIG，按原始字节读取，上限 `2MB`）；不是 JSON。
- 解析规则：首个非空 CSV 记录包含 `domain` 或 `zone` 表头列（忽略大小写）时按 CSV 取该列，否则逐行解析；空行与 `#` 开头行忽略。每项按现有查找规则提取 hostname（支持 URL、Markdown 链接、`www.` 与 `*.` 前缀去除），小写化并校验格式；按域名去重保留首次顺序（重复计入 `duplicate_total`）。无法解析的行计入 `invalid_total`，原因 `缺少域名` 或 `域名格式无效`，明细最多 `200` 条。有效且去重后的域名最多 `200` 个。
- 响应 `200` 为 `FindDomainsPreviewResponse`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `domains_total` | integer | 有效且去重后的域名数 |
| `duplicate_total` | integer | 重复域名条数 |
| `invalid_total` | integer | 无效行数 |
| `invalid_items` | object[] | 最多前 `200` 条：`{line, raw, reason}`，`line` 从 `1` 起，`raw` 最多 `200` 字符加省略号 |
| `preview_domains` | string[] | 有效域名预览，最多前 `200` 个 |

- 错误：空清单 `400 请提供域名清单`；超过 `2MB` `400 清单内容过大（上限 2MB）`；超过 `200` 个有效域名 `400 域名数量超出上限（最多 200 个）`；编码或 CSV 错误 `400`。请求体不是合法 JSON 的接口错误沿用 `422` 字符串 `detail`。

#### 批量扫描任务

`POST /api/v1/find/batch-scans`

请求模型 `FindBatchScanRequest`：

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `text` | string | 必填 | 原始域名清单文本（规则同上，`2MB` / 有效域名最多 `200` 个） |
| `speed` | string | `"eco"` | 速度档位名，决定每批 `account_workers`、`request_interval` 与默认重试上限 |
| `max_retries` | integer | `5` | 引擎每次请求最大重试次数，范围 `0–20` |
| `stop_on_first` | boolean | `true` | 按域名命中一个账号后是否停止该域名剩余账号检查 |

- 账号范围为创建时全部已配置账号；按账号串行查询并复用该账号的引擎客户端与限速器，全局并发不超过 `min(account_workers, 账号数)`。
- 成功返回 `200` 与 `FindBatchSnapshot`，任务标识 `fb-0001` 递增（最多同时执行 2 个批任务，保留最近 20 个任务，超限时优先淘汰最早终态任务，活跃任务不淘汰）。
- 错误：清单为空、无有效域名、超过上限、参数边界或未知速度档位返回 `400`；无可用账号返回 `400 当前没有可用账号`；账号配置加载或引擎初始化返回 `502`。

`GET /api/v1/find/batch-scans/{scan_id}` 返回 `FindBatchSnapshot`；不存在、已淘汰或服务重启后 `404 扫描不存在: {scan_id}`。

`POST /api/v1/find/batch-scans/{scan_id}/cancel` 无请求体：仅 `pending`/`running` 可取消，进入 `cancelling` 后停止派发新查询并在途查询可中断点返回，已完成域名结果保留、未完成域名记 `cancelled`；终态 `409 扫描已结束，不能取消`；`cancelling` 重复取消幂等返回快照。

`POST /api/v1/find/batch-scans/{scan_id}/continue` 无请求体：仅终态且存在未检查账号时可用，重新打开有未检查账号的域名，仅补查未检查账号并复用已有结果；`stop_on_first` 置为 `false`。无未检查账号 `409 没有未检查的账号`；仍在运行等状态不允许 `409`；未找到可继续的账号配置 `409 未找到可继续的账号配置`；未知任务 `404`。

#### 批量扫描快照

`FindBatchSnapshot` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `scan_id` | string | 任务标识，例如 `fb-0001` |
| `status` | enum | `pending` / `running` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `stop_on_first` | boolean | 当前任务的命中即停设置；执行 `continue` 后为 `false` |
| `stopped_early` | boolean | 是否至少一个域名因命中即停提前完成 |
| `stop_reason` | string | `cancelled` / `first_hit` / 空字符串 |
| `domains_total`、`domains_completed` | integer | 有效域名总数与已进入终态域名数 |
| `accounts_total` | integer | 参与扫描的账号数 |
| `total` | integer | 潜在检查项总数 `domains_total * accounts_total` |
| `checked`、`unchecked` | integer | 已返回结果（命中/未找到/错误）的检查项数与未检查数 |
| `hits`、`misses`、`failed` | integer | 命中账号数、未找到账号数与读取失败账号数 |
| `duplicate_total`、`invalid_total` | integer | 创建时清单重复与无效行计数 |
| `params` | object | `{speed, account_workers, request_interval, max_retries}` |
| `domains` | object[] | 域名维度快照，始终按输入顺序，`index` 从 `0` 起 |
| `events` | object[] | 最近最多 `400` 条结构化事件：`{ts, level, domain, account, message}` |
| `in_flight` | object[] | 进行中的查询：`[{domain, account}]`，数量不超过 `params.account_workers` |
| `can_cancel`、`can_continue` | boolean | 是否可取消、是否可继续查询剩余账号 |
| `started_at`、`finished_at` | string | UTC ISO 时间或空字符串 |
| `elapsed_ms` | integer | 任务用时毫秒 |
| `complete` | boolean | `checked >= total`、无提前停止且终态为 `done`/`partial`/`failed` |

`domains[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | integer | 输入顺序索引（从 `0` 起） |
| `domain` | string | 规范化后的域名 |
| `status` | enum | `pending` / `running` / `done` / `partial` / `failed` / `cancelled` |
| `stopped_early`、`stop_reason` | boolean / string | 该域名是否命中即停及原因 |
| `total`、`checked`、`unchecked` | integer | 该域名账号总数、已检查数、未检查数 |
| `hits`、`misses`、`failed` | integer | 命中、未找到与读取失败账号数 |
| `results` | object[] | 命中行：`{account, zone, zone_id, status, elapsed_ms, nameservers}` |
| `errors` | object[] | 失败行：`{account, error, elapsed_ms}` |
| `missed_accounts`、`unchecked_accounts` | string[] | 未找到账号与未检查账号 |
| `in_flight` | string[] | 当前进行中的账号名 |
| `started_at`、`finished_at`、`elapsed_ms` | string / integer | 该域名当前轮时间信息 |
| `complete` | boolean | 该域名检查完整、无提前停止且状态为 `done`/`partial`/`failed` |

- 终态判定：全部检查项均为读取失败时任务为 `failed`；存在至少一个失败且未达到全部失败为 `partial`；其余非取消终态为 `done`。取消时未完成或未开始的域名记 `cancelled`，已完成域名保留状态与结果。
- 不变量：域名级 `checked == hits + misses + failed`、`hits == len(results)`、`misses == len(missed_accounts)`、`failed == len(errors)`、`unchecked == total - checked`、`unchecked_accounts` 与未检查账号集合一致、`in_flight` 为未检查账号子集；任务级 `total == domains_total * accounts_total`、`checked`/`hits`/`misses`/`failed` 为各域名之和、`unchecked == total - checked`、`len(in_flight) <= params.account_workers`、`can_cancel == (status in {pending, running})`、`can_continue == (status in {done, partial, failed, cancelled} and unchecked > 0)`；`domains[].index` 连续从 `0` 开始。
- `results[].nameservers` 仅来自命中 zone 的 `name_servers`，不访问 DNS 记录接口。

#### 单域名扫描兼容接口

以下既有接口继续保留且行为不变：

- `POST /api/v1/find/scans`：请求 `{domain, speed, max_retries, stop_on_first}`，响应 `FindScanSnapshot`（单域名 `scan-0001` 递增）。
- `GET /api/v1/find/scans/{scan_id}`、`POST .../cancel`、`POST .../continue`：查询、取消与继续单域名扫描。

### 跨账号域名目录与同步

跨账号域名目录把全部已配置账号的 zone 汇总成统一视图，按账号把读取结果保存为目录快照，缓存于进程内存与 SQLite 表 `zone_directory_accounts`。自动拉取默认关闭（严格手动模式）：关闭时任何隐式读取都不访问 Cloudflare，已缓存快照即使过期也直接返回，缺失或配置指纹不匹配时返回 `409` 提示手动同步；

开启后在进入域名管理页、打开域名选择器或读取账号域名且快照达到设置间隔时，才通过后台同步运行向 Cloudflare 读取。目录快照的新鲜度间隔由 `zone_directory_settings` 表保存的分钟数决定（默认 `60` 分钟，范围 `5–1440`）。同一时间最多一个活动同步运行，账号级并发上限为 `4`。

缓存设计、并发策略与界面进度标准见 [CROSS_ACCOUNT_DESIGN.md](CROSS_ACCOUNT_DESIGN.md)，自动拉取设置与所选刷新设计见 [ZONE_DIRECTORY_REFRESH_DESIGN.md](ZONE_DIRECTORY_REFRESH_DESIGN.md)。

#### 同步状态模型

```mermaid
flowchart LR
    P["pending<br>排队"] --> R["running<br>账号级并发读取"]
    P --> X["cancelled<br>已取消"]
    R --> C["cancelling<br>取消中"]
    C --> X
    R --> D["done<br>全部成功"]
    R --> A["partial<br>部分失败"]
    R --> F["failed<br>全部失败或任务级错误"]
```

- **活跃状态**：`pending`、`running`、`cancelling`，此时前端按 `1000ms` 轮询同步快照；`can_cancel` 仅在 `pending` 与 `running` 时为 `true`。
- **终态**：`done`、`partial`、`failed`、`cancelled`，前端停止自动轮询。
- **空闲状态**：`idle` 只出现在还没有任何同步运行的进程或服务重启后，由 `GET /api/v1/zones/directory/sync` 返回；`idle` 不是运行状态，不能取消。
- **终态判定**：
  - `cancelled`：用户请求取消且运行收敛；取消前已成功读取并提交快照的账号保持 `done`，尚未开始与未提交的在途账号记为 `cancelled`。
  - `done`：未取消、没有运行级错误，且全部目标账号为 `done`。
  - `partial`：未取消、没有运行级错误，至少一个账号为 `done` 且至少一个账号为 `error`。
  - `failed`：未取消且全部目标账号为 `error`，或存在运行级致命错误；运行级错误写入 `error`，未完成账号记为 `cancelled`。
- **账号状态**：`pending` 等待并发槽位、`syncing` 正在读取（含等待限流退避重试）、`done` 读取成功并提交快照、`error` 读取失败、`cancelled` 因取消或任务级错误未完成。
- **单活动运行**：存在 `pending`、`running`、`cancelling` 运行时，再次调用创建接口不新建运行、不修改目标账号集合，直接返回当前快照。

#### 目录读取接口

`GET /api/v1/zones/directory`

读取聚合后的目录视图，不访问 Cloudflare，只读取内存快照并按当前账号配置对账；配置读取或引擎初始化失败返回 `502`。响应 `200` 返回 `ZoneDirectorySnapshot`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `revision` | integer | 目录视图版本号，进程内单调递增；任一账号快照提交、项移除、所选条目刷新、失效、错误时间更新或配置对账变化后递增；保存设置不改变 `revision` |
| `generated_at` | string | 响应生成时间 |
| `ttl_seconds` | integer | 快照软过期秒数，取当前生效的自动拉取间隔（`auto_sync_interval_minutes × 60`），默认 `3600` |
| `syncing` | boolean | 是否存在活动同步运行 |
| `accounts` | object[] | 当前配置账号摘要，按配置账号顺序排列，见下表 |
| `total` | integer | 目录条目总数，等于 `len(items)` |
| `items` | object[] | 全部已缓存域名条目，按配置账号顺序分组、组内按域名升序，见下表 |

`accounts[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 账号名 |
| `zone_count` | integer | 该账号快照中的域名总数；无快照时为 `0` |
| `active_count` | integer | 状态为 `active` 的域名数量 |
| `pending_count` | integer | 状态为 `pending` 的域名数量 |
| `moved_count` | integer | 状态为 `moved` 的域名数量 |
| `synced_at` | string | 最近一次成功同步时间，UTC ISO 字符串；从未成功为空字符串 |
| `last_attempt_at` | string | 最近一次同步尝试时间，失败也更新；从未尝试为空字符串 |
| `last_error` | string | 最近一次同步尝试的错误原因；成功后清空 |
| `stale` | boolean | 无快照或 `synced_at` 距今达到 `ttl_seconds` |
| `needs_sync` | boolean | 无快照、过期或账号配置指纹变化后需要同步；配置变化导致的旧快照已在对账时丢弃；关闭自动拉取时该字段仍表达快照是否过期，但不会自动回源 |
| `syncing` | boolean | 当前活动同步运行中该账号是否处于 `syncing` 状态 |

`items[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 所属账号名 |
| `name` | string | 域名（zone 名） |
| `status` | string | Zone 状态，例如 `active`、`pending`、`moved` |
| `id` | string | Cloudflare Zone ID |
| `name_servers` | array[string] | nameservers，未提供为空数组 |
| `cf_account_id` | string | Cloudflare 账号 ID；旧快照或未提供为空字符串 |
| `cf_account_name` | string | Cloudflare 账号名称；旧快照或未提供为空字符串 |
| `plan_name` | string | 套餐名称；旧快照或未提供为空字符串 |
| `zone_type` | string | zone 类型，例如 `full`、`partial`；旧快照或未提供为空字符串 |
| `paused` | boolean \| null | 是否暂停；旧快照或未提供为 `null` |
| `development_mode` | string | 开发模式原值字符串化；旧快照或未提供为空字符串 |
| `created_on` | string | zone 创建时间原值；旧快照或未提供为空字符串 |
| `activated_on` | string | zone 激活时间原值；旧快照或未提供为空字符串 |
| `modified_on` | string | zone 最近修改时间原值；旧快照或未提供为空字符串 |
| `original_name_servers` | array[string] | 原始 nameservers；未提供为空数组 |
| `synced_at` | string | 该条目数据最近一次成功读取时间（UTC ISO 字符串）：整号同步成功时等于账号 `synced_at`；所选刷新成功时该条目更新为刷新完成时间；旧快照条目缺失时回退为所属账号 `synced_at` |

计算规则：快照只保留 `id` 与 `name` 非空的 zone；`name_servers`、`original_name_servers` 过滤空项并转为字符串；详细字段由同步与所选刷新从 Cloudflare zone 对象规范化并保存在同一 `zones_json`；旧快照缺少详细字段时读取补默认值，重新同步或所选刷新成功后补齐；

每个条目在 `zones_json` 中独立保存 `synced_at`，整号同步覆盖该账号全部条目的值，所选刷新只更新目标条目并保留其他条目与账号级 `synced_at`；旧快照条目缺少 `synced_at` 时读取回退为所属账号 `synced_at`；

`items` 排序为配置账号顺序优先，账号内 `name` 不区分大小写升序、`name` 相同时按 `id` 升序；配置指纹只保存不可逆摘要，不保存密钥原文。

响应示例：

```json
{
  "revision": 12,
  "generated_at": "2026-12-24T09:30:00+00:00",
  "ttl_seconds": 3600,
  "syncing": false,
  "accounts": [
    {
      "account": "t1",
      "zone_count": 2,
      "active_count": 1,
      "pending_count": 1,
      "moved_count": 0,
      "synced_at": "2026-12-24T09:25:00+00:00",
      "last_attempt_at": "2026-12-24T09:25:00+00:00",
      "last_error": "",
      "stale": false,
      "needs_sync": false,
      "syncing": false
    }
  ],
  "total": 2,
  "items": [
    {
      "account": "t1",
      "name": "example.com",
      "status": "active",
      "id": "zone-1",
      "name_servers": ["ns1.example.com", "ns2.example.com"],
      "synced_at": "2026-12-24T09:25:00+00:00"
    }
  ]
}
```

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

单账号等读取入口经 `services.zones.get_zones` 复用目录快照：开启自动拉取时，新鲜命中快照；缺失、过期或配置指纹变化时单飞回源并提交快照。关闭自动拉取时只读内存或 SQLite 缓存，快照存在且指纹匹配（即使过期）直接返回；无快照、无成功同步时间或指纹不匹配返回 `409`，`detail` 提示先在域名管理页手动同步；此时必须通过“同步全部/当前账号”或所选刷新显式触发写入。

#### 目录按清单匹配

`POST /api/v1/zones/directory/match`

用于域名管理页“按清单勾选”：在请求账号范围的目录缓存中匹配粘贴或导入的域名清单，返回命中 zone、未命中条目与原因、无效行与未同步账号。只读本地目录快照与当前账号配置，不访问 Cloudflare，不修改目录缓存、账号配置或任何 zone，也不保存服务端选择状态；详细交互见 [ZONE_LIST_SELECTION_DESIGN.md](ZONE_LIST_SELECTION_DESIGN.md)。

请求体 `ZoneDirectoryMatchRequest`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `scope` | `all\|account` | 默认 `all`；按全部已配置账号或单个账号目录匹配 |
| `account` | string | `scope=account` 时必填，必须是已配置账号名（忽略大小写并归一为配置显示名）；`scope=all` 时忽略，可为空 |
| `text` | string | 清单原文；UTF-8 字节上限 2MB，去重后最多 500 条有效条目 |
| `normalize` | boolean | 默认 `true`；`true` 按规范化域名匹配，`false` 保留原始写法精确匹配 |

清单解析规则：

- 文本按 UTF-8 解析，可带 BOM，换行归一；空文本返回 `400 请提供域名清单`，超过 2MB 返回 `400 清单内容过大（上限 2MB）`。
- 首个非空 CSV 记录包含 `zone` 或 `domain` 列（不区分大小写，优先 `zone`）时按 CSV 解析，可选 `account` 列，其余列忽略；否则按纯文本逐行解析，每行一个条目，忽略空行与 `#` 开头注释，不按逗号或空白拆列。
- `normalize=true` 时沿用域名提取规则：从域名、URL、Markdown 链接或通配符提取 hostname，统一小写并忽略开头 `www.`、协议、路径、端口与末尾点，不把子域名截成根域名；`normalize=false` 时仅去除首尾空白，保留大小写、协议、`www.`、路径、端口等原始写法，长度超过 300 字符记为无效。
- `account` 去首尾空白后按已配置账号名忽略大小写归一到配置显示名；未知账号保留原文用于未命中原因。按 `(account.lower(), zone)` 去重并保留首次出现，重复条数计入 `duplicate_total`；`normalize=true` 的 `zone` 为规范化域名，`false` 时为原始文本。
- 每行缺少域名时无效原因为 `缺少域名`，域名格式无效或超长时为 `域名格式无效`；无效行明细最多返回前 200 条，`invalid_total` 保留完整计数。有效去重条目超过 500 条返回 `400 清单条目超出上限（最多 500 条）`。

匹配规则：

- 使用当前账号配置生成目录视图（与 `GET /api/v1/zones/directory` 相同只读快照，`revision` 取快照版本），再按 `scope` 筛选账号与条目；`accounts_total`、`accounts_cached_total` 为范围内账号数与其中有成功同步缓存（`synced_at` 非空）的账号数，`unsynced_accounts` 为范围内未同步账号名（按配置顺序）。
- 指定账号的条目仅在该账号内查找；未指定账号的条目在范围内所有已缓存账号内查找，命中多个账号时全部进入 `items`，`matched_entries_total` 只计该清单条目一次。
- `normalize=true` 时目录侧按规范化小写 zone 名建立索引；`false` 时按快照存储的原始 `name` 做精确匹配。`items` 按目录视图顺序（配置账号顺序，账号内域名升序、同域名按 Zone ID 升序）返回，按 `(account, id, name)` 去重。
- 未命中原因：`unknown_account`（清单指定账号不在当前配置中）、`out_of_scope`（清单指定账号已配置但不在本次范围）、`account_unsynced`（相关账号在范围内但没有目录缓存；未指定账号时只要范围内存在未同步账号即用此原因）、`not_found`（相关账号均有缓存但未找到匹配 zone）。`missing` 按输入顺序返回，字段为 `{account, zone, reason}`。

响应 `200` 为 `ZoneDirectoryMatchResponse`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `revision` | integer | 匹配时目录快照 `revision` |
| `scope`、`account` | enum / string | 归一后的范围；`scope=all` 时 `account` 为空字符串 |
| `normalize` | boolean | 本次匹配模式 |
| `accounts_total`、`accounts_cached_total` | integer | 范围内账号数与已有目录缓存的账号数 |
| `unsynced_accounts` | array[string] | 范围内未同步账号名；全部有缓存时为空数组 |
| `entries_total`、`account_entries_total` | integer | 去重后的有效清单条目数与其中限定账号的条目数 |
| `duplicate_total`、`invalid_total` | integer | 重复丢弃条数与无效行数 |
| `invalid_items` | object[] | 无效行前 200 条：`{line, raw, reason}`，`line` 从 1 起，`raw` 截断至 200 字符 |
| `matched_entries_total` | integer | 至少命中一个 zone 的清单条目数 |
| `matched_total` | integer | 命中 zone 总数，等于 `len(items)` |
| `items` | object[] | 命中条目，字段为 `DirectoryZoneItem`，包含目录条目基础字段、`synced_at` 与详细扩展字段（见目录读取接口的 `items[]` 字段表） |
| `missing` | object[] | 未命中条目，按输入顺序：`{account, zone, reason}` |

不变量：`matched_total == len(items)`；`matched_entries_total <= entries_total`；`entries_total = matched_entries_total + len(missing)`；`unsynced_accounts` 与范围内 `synced_at` 为空的账号集合一致。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `请提供域名清单` | 清单文本为空或仅空白 |
| `400` | `清单内容过大（上限 2MB）` | UTF-8 字节超过 2MB |
| `400` | `清单中没有有效域名` | 去重后没有有效条目 |
| `400` | `清单条目超出上限（最多 500 条）` | 有效去重条目超过 500 条 |
| `400` | `请选择账号` | `scope=account` 但 `account` 为空 |
| `400` | `未知账号: ...` | `scope=account` 指定的账号不在当前配置中 |
| `400` | `当前没有可用账号` | 当前配置没有任何可用账号 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | 字段类型错误或缺少必填字段 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

#### 域名目录自动拉取与同步速度设置

设置持久化在 SQLite 单行表 `zone_directory_settings`（`id=1`），无行时读取返回默认值且不写库。默认关闭（严格手动）；默认间隔 `60` 分钟，可保存范围 `5–1440` 分钟。默认同步账号并发 `8`（范围 `1–20`），默认账号内请求间隔 `0.5` 秒（范围 `0.1–5` 秒）；旧库缺列时增量补列并取新列默认值。

保存后自动拉取策略立即对后续隐式读取和 `stale_only=true` 请求生效；同步速度设置只影响之后新建的同步运行（包括手动同步、自动懒加载与失败账号重试），进行中的运行继续使用创建时冻结的参数。不新增后台定时器，自动拉取只在访问触发时按间隔检查。

`ZoneDirectorySettings` 响应字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `auto_sync_enabled` | boolean | 是否启用按访问触发的过期懒加载自动拉取，默认 `false` |
| `auto_sync_interval_minutes` | integer | 快照新鲜期与自动拉取间隔（分钟），默认 `60`，范围 `5–1440` |
| `sync_account_workers` | integer | 域名目录同步的账号级并发上限，默认 `8`，范围 `1–20` |
| `sync_request_interval` | number | 域名目录同步的账号内请求最小间隔（秒），默认 `0.5`，范围 `0.1–5` |
| `updated_at` | string | 最近保存时间，UTC ISO 字符串；未保存过为空字符串 |

`GET /api/v1/settings/zone-directory`

返回 `ZoneDirectorySettings`。无持久化行时返回默认值且不写库；设置接口读取异常返回 `502`，前端按自动拉取关闭处理。

`PUT /api/v1/settings/zone-directory`

请求体包含 `auto_sync_enabled`（boolean）、`auto_sync_interval_minutes`（integer）、`sync_account_workers`（integer）与 `sync_request_interval`（number），四个字段均必填。校验通过后写穿 SQLite、更新进程内生效策略并返回保存后的 `ZoneDirectorySettings`；`revision` 不递增，目录视图的 `ttl_seconds` 与过期判定立即使用新间隔。关闭自动拉取时仍可保存间隔与同步速度设置供后续开启或后续同步运行使用。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `自动拉取间隔需为 5~1440 分钟` | 间隔超出范围或不是整数 |
| `400` | `同步账号并发需为 1~20 的整数` | 同步账号并发超出范围 |
| `400` | `账号内请求间隔需为 0.1~5 秒` | 账号内请求间隔超出范围 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | 字段类型错误（含布尔、非整数并发、非数字间隔）或缺少必填字段 |
| `502` | 保存或读取设置失败说明 | 本地设置表读取、写入失败 |

#### 所选域名刷新任务

`ZoneRefreshSnapshot` 用于创建、读取、取消与重试所选刷新任务的响应。刷新任务只读取单个 zone 详情并更新目标账号目录快照中匹配 `zone_id` 的条目；成功时目标条目的 `synced_at` 更新为刷新完成时间，其他条目不变；

当 Cloudflare 明确返回该账号已无此域名（HTTP `404` 或 API 错误码 `1001`/`7003`、`Invalid zone identifier` 等标识符无效载荷）时，从目标账号快照精确移除该失效条目并写穿 SQLite。不刷新账号内其他域名，不改变账号 `synced_at`、`last_attempt_at` 与 `last_error`（`zone_count` 随条目移除同步更新为剩余条目数），不更新 DNS 记录、邮箱转发或代理配置等其他缓存。

同一时间最多一个活动刷新任务；服务重启后任务快照丢失，查询返回 `404`，已写入的目录条目更新或移除保留在内存快照与 SQLite 中。

任务状态：`pending`、`running`、`cancelling`、`done`、`partial`、`failed`、`cancelled`。`pending`、`running`、`cancelling` 为活动状态，建议每 `1000ms` 轮询；`done`、`partial`、`failed`、`cancelled` 为终态。任务标识格式 `zf-0001` 递增；内存保留最近 `20` 个终态任务，超过后淘汰最早进入终态的任务。

`ZoneRefreshSnapshot` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | string | 刷新任务标识，例如 `zf-0001` |
| `status` | enum | `pending` / `running` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `run_seq` | integer | 运行序号，创建时为 `1`；每次成功发起重试递增 `1` |
| `params` | object | 生效参数：`workers`（固定 `4`）、`interval`（固定 `0.5` 秒）、`max_retries`（固定 `5`） |
| `total` | integer | 任务条目总数，等于 `len(items)` |
| `finished` | integer | 已到终态条目数，等于 `done + removed + failed + cancelled` |
| `done` | integer | 刷新成功并更新目录条目的条目数 |
| `removed` | integer | 刷新时确认该账号已无此域名并从目录快照移除的失效条目数 |
| `failed` | integer | 刷新失败条目数 |
| `retryable_failed` | integer | `failed` 中 `retryable=true` 的数量 |
| `cancelled` | integer | 因取消未完成的条目数 |
| `in_flight` | array[string] | 当前状态为 `refreshing` 的条目键列表，键格式 `account/zone_id`，顺序按 `items` |
| `items` | object[] | 条目明细，按创建请求顺序排列，字段见下表 |
| `events` | object[] | 结构化事件，按时间顺序排列，最多保留最近 `400` 条 |
| `revision` | integer | 快照生成时的目录 `revision`，用于判断是否失效目录与 `zones` 查询缓存 |
| `started_at` | string | 本轮开始时间；未开始为空字符串；重试开始新一轮时重置 |
| `finished_at` | string | 本轮进入终态时间；活动状态为空字符串 |
| `elapsed_ms` | integer | 本轮耗时毫秒；未开始为 `0` |
| `can_cancel` | boolean | 仅 `status` 为 `pending` 或 `running` 时为 `true` |
| `can_retry` | boolean | 终态且 `retryable_failed > 0` 时为 `true` |
| `error` | string | 任务级错误；无错误为空字符串 |

`items[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | integer | 创建请求顺序下标，从 `0` 开始；界面显示 `index + 1` |
| `account` | string | 目标账号名 |
| `zone_id` | string | 目标 zone 标识 |
| `zone` | string | 域名展示名；创建时可取自目录快照，刷新成功后更新为最新 zone 名称，未知为空字符串 |
| `status` | enum | `pending` / `refreshing` / `done` / `removed` / `error` / `cancelled` |
| `message` | string | 说明；失败时为错误原因，重试等待时含重试信息，成功为更新说明，移除为失效条目移除说明 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true`，表示限流、服务端临时错误或网络错误 |
| `error_kind` | enum | `rate_limit` / `server_error` / `network_error` / `cancelled` / `manual`，非失败（含 `done`/`removed`）为空字符串 |
| `attempts` | integer | 本轮观测到的引擎自动重试次数 |
| `retry_delay` | number | 当前退避等待秒数，等待重试时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，等待重试时有效，否则为空字符串 |
| `retry_kind` | enum | `rate_limit` / `server_error` / `network_error`，非等待重试为空字符串 |
| `started_at` | string | 本轮开始处理该条目的时间，未开始为空字符串 |
| `finished_at` | string | 该条目进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 该条目本轮处理耗时；进行中为快照时刻已用时间 |

事件字段：`ts`（string）、`level`（`info` / `success` / `warning` / `error`）、`account`（string，可为空）、`zone_id`（string，可为空）、`message`（string）。事件覆盖任务创建、开始、逐项完成、失效条目移除与失败、自动重试等待、写库 warning、取消与终态汇总。

快照不变量：

- `total == len(items)`，`items[].index` 为 `0..total-1` 连续递增且不随完成顺序变化。
- `finished == done + removed + failed + cancelled`。
- `removed` 等于 `status=removed` 的条目数；`done` 等于 `status=done` 的条目数；`failed` 等于 `status=error` 的条目数；`cancelled` 等于 `status=cancelled` 的条目数。
- `in_flight` 等于 `status=refreshing` 的条目按 `items` 顺序组成的 `account/zone_id` 列表。
- `retryable_failed` 等于 `status=error` 且 `retryable=true` 的条目数。
- `len(in_flight) + 状态为 pending 的条目数 + finished == total`，且活动时 `len(in_flight) <= params.workers`。
- `can_cancel == (status in {pending, running})`；`can_retry == (status in {done, partial, failed, cancelled} and retryable_failed > 0)`。
- 终态判定：取消收敛为 `cancelled`（保留取消前已成功、已移除与已失败条目）；未取消且无失败/取消项、全部条目为 `done` 或 `removed` 为 `done`；存在失败项且 `done + removed > 0` 为 `partial`；全部失败或任务级错误为 `failed`。

`POST /api/v1/zones/directory/refresh-tasks`

请求体 `items: [{account, zone_id}]`，按数组顺序编号；两个字段去空白后均不能为空。校验空列表、超过 `1000` 项、缺少字段、未知账号与重复 `(account, zone_id)` 均返回 `400` 中文原因。账号配置读取失败返回 `502`。已有活动刷新任务时返回 `409`。

执行语义：

- 目标账号复用同一引擎客户端与账号级限速器/重试参数（`interval=0.5`、`max_retries=5`）；跨账号总并发上限 `4`，每账号内最多 `4` 个并行请求，不按域名重复构造限速器。
- 只读取单个 zone 详情（解包 Cloudflare `result` 并规范化为 `id`、`name`、`status`、`name_servers` 与目录详细扩展字段）；成功时仅更新目标账号已成功同步快照（存在 `synced_at` 且配置指纹匹配）中 `id == zone_id` 的条目，把该条目 `synced_at` 更新为本次刷新完成时间并保留其他条目与账号 `synced_at`、`last_attempt_at`、`last_error`，写 `zone_count` 并递增目录 `revision` 与写穿 SQLite；写库失败只记录 `warning` 事件，不推翻内存与条目成功状态。
- 失效条目移除：Cloudflare 明确返回该账号已无此域名（HTTP `404` 或错误码 `1001`/`7003`、`Invalid zone identifier` 等标识符无效载荷）时，从目标账号已成功同步快照按 `zone_id` 精确移除该项并写穿 SQLite（`zone_count` 更新为剩余条目数，保留账号 `synced_at`、`last_attempt_at`、`last_error`，递增 `revision`），单项状态记为 `removed`（不可重试、不计失败）；写库失败记录 `warning` 事件，不推翻内存移除。
- 目标账号无快照、条目已不在快照中、返回的 zone 不可规范化或移除时快照已不存在记为不可重试失败并保留旧行；权限/鉴权/请求参数类 4xx（不属于上述失效标识符）、限流、服务端临时错误、网络错误按错误分类记为可重试或 `manual` 失败并保留旧行；不删除 Cloudflare zone，不自动触发整账号同步。
- 取消：置位停止事件，尚未开始项与在途项在可中断点返回后转为 `cancelled`，未提交的条目不再写快照；取消前已成功或已移除的条目保留并已写入快照与 SQLite。取消后再次取消返回 `409`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `至少选择一个要刷新的域名` | `items` 为空 |
| `400` | `单次最多刷新 1000 个域名，请分批提交` | 条目超过上限 |
| `400` | `第 N 项缺少账号或 Zone ID` | 条目账号或 `zone_id` 去空白后为空 |
| `400` | `未知账号: [...]` | 条目账号不在当前配置中 |
| `400` | `存在重复的刷新目标: account/zone_id` | 同一 `(account, zone_id)` 重复出现 |
| `409` | `已有域名刷新任务进行中，请等待完成或取消` | 创建或重试时已有活动刷新任务 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | 字段类型错误或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

`GET /api/v1/zones/directory/refresh-tasks/{task_id}`

返回指定任务的 `ZoneRefreshSnapshot`。任务不存在或服务重启后已失效返回 `404`，`detail` 为 `刷新任务不存在或已失效: {task_id}`。

`POST /api/v1/zones/directory/refresh-tasks/{task_id}/cancel`

请求取消指定任务。`pending`/`running` 转为 `cancelling` 并返回当前快照；`cancelling` 重复调用幂等返回当前快照。任务不存在返回 `404`；任务已进入终态返回 `409`。

`POST /api/v1/zones/directory/refresh-tasks/{task_id}/retry`

重试终态任务中 `status=error` 且 `retryable=true` 的条目：仅把这些条目重置为 `pending` 并清空错误/重试字段，已成功、已移除、已取消与不可重试失败项保持不变；`run_seq` 递增 `1`，沿用同一 `task_id` 重新提交执行，返回新的 `ZoneRefreshSnapshot`。任务不存在返回 `404`；非终态或没有可重试失败项返回 `409`；已有其他活动刷新任务返回 `409`。重试使用当前账号配置与代理池，新一轮开始时间与耗时重新计算。

#### 同步快照与字段

`DirectorySyncSnapshot` 用于 `GET /api/v1/zones/directory/sync`、创建与取消接口的响应：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `sync_id` | string | 同步运行标识，例如 `zs-0001`；`idle` 时为空字符串 |
| `status` | enum | `idle` / `pending` / `running` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `stale_only` | boolean | 本次运行是否由 `stale_only=true` 自动懒加载触发 |
| `params` | object | 本次运行生效的并发参数，创建时从当前设置冻结，见下表 |
| `accounts_total` | integer | 本次运行纳入的账号总数 |
| `accounts_finished` | integer | 已到终态的账号数，等于 `accounts_done + accounts_failed + accounts_cancelled` |
| `accounts_done` | integer | 读取成功并提交快照的账号数 |
| `accounts_failed` | integer | 读取失败的账号数 |
| `accounts_cancelled` | integer | 取消或任务级错误导致未完成的账号数 |
| `zones_total` | integer | 本次运行成功账号读取到的域名总数之和 |
| `retryable_failed` | integer | 失败账号中 `retryable=true` 的数量 |
| `in_flight` | array[string] | 当前状态为 `syncing` 的账号列表，即占用并发槽位的账号 |
| `can_cancel` | boolean | 仅 `pending`、`running` 时为 `true` |
| `can_retry` | boolean | 终态且 `accounts_failed > 0` 时为 `true` |
| `accounts` | object[] | 账号同步明细，按本次运行创建时的配置账号顺序排列，见下表 |
| `events` | object[] | 结构化事件，按时间顺序排列，最多保留最近 `400` 条 |
| `error` | string | 运行级致命错误，无错误为空字符串 |
| `started_at` | string | 运行开始时间；未开始为空字符串 |
| `finished_at` | string | 进入终态的时间；活跃或 `idle` 为空字符串 |
| `elapsed_ms` | integer | 运行开始后的累计耗时；`idle` 为 `0` |
| `revision` | integer | 快照生成时目录视图的 `revision`，用于前端判断是否重读目录视图 |

`params` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account_workers` | integer | 账号级并发上限；创建运行时取当前设置 `sync_account_workers`（默认 `8`，范围 `1–20`），进行中不随设置变化 |
| `interval` | number | 账号内请求最小间隔秒数；创建运行时取当前设置 `sync_request_interval`（默认 `0.5`，范围 `0.1–5`；`idle` 快照返回当前生效设置） |
| `max_retries` | integer | 单个 Cloudflare 请求的最大自动重试次数，固定为 `5` |

账号同步明细 `accounts[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 账号名 |
| `status` | enum | `pending` / `syncing` / `done` / `error` / `cancelled` |
| `zones_total` | integer | 该账号本次读取到的 zone 总数；未完成或失败为 `0` |
| `error` | string | 读取失败原因；仅 `status=error` 时非空 |
| `error_kind` | enum | `rate_limit` / `server_error` / `network_error` / `cancelled` / `manual`，非失败项为空字符串 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true`，表示限流、服务端临时错误或网络错误 |
| `attempts` | integer | 本次运行在该账号上观测到的自动重试次数 |
| `retry_delay` | number | 当前退避等待秒数，等待重试时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，等待重试时有效，否则为空字符串 |
| `retry_kind` | enum | `rate_limit` / `server_error` / `network_error`，非等待重试状态为空字符串 |
| `started_at` | string | 本轮开始同步该账号的时间，未开始为空字符串 |
| `finished_at` | string | 进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 该账号本轮处理耗时；进行中为快照时刻已用时间，未开始为 `0` |

事件字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `ts` | string | 事件时间 |
| `level` | enum | `info` / `success` / `warning` / `error` |
| `account` | string | 关联账号；运行级事件为空字符串 |
| `message` | string | 可读事件说明 |

快照不变量：

- `accounts_finished == accounts_done + accounts_failed + accounts_cancelled`
- `in_flight` 等于状态为 `syncing` 的账号按 `accounts` 顺序组成的列表，`len(in_flight) <= params.account_workers`
- `accounts_done + accounts_failed + accounts_cancelled + len(in_flight) + 状态为 pending 的账号数 == accounts_total`
- `zones_total == sum(account.zones_total for account in accounts if account.status == "done")`
- `retryable_failed` 等于状态为 `error` 且 `retryable=true` 的账号数
- `can_cancel == (status in {"pending", "running"})`
- `can_retry == (status in {"done", "partial", "failed", "cancelled"} and accounts_failed > 0)`
- `len(accounts) == accounts_total`，顺序与运行创建时的配置账号顺序一致

`idle` 快照字段取默认值：`sync_id=""`、`status="idle"`、`stale_only=false`、`params` 为当前生效同步参数（读取当前设置 `sync_account_workers` / `sync_request_interval` 与固定 `max_retries=5`）、计数为 `0`、`in_flight=[]`、`accounts=[]`、`events=[]`、`error=""`、`started_at=""`、`finished_at=""`、`elapsed_ms=0`、`can_cancel=false`、`can_retry=false`；`revision` 为当前目录视图的 `revision`。

#### 读取同步快照

`GET /api/v1/zones/directory/sync`

返回当前或最近一次同步运行快照；本进程尚无运行时返回 `idle` 快照。响应 `200`，结构为 `DirectorySyncSnapshot`。`pending`、`running`、`cancelling` 状态建议每 `1000ms` 轮询一次，终态与 `idle` 停止自动轮询；页面重新获得焦点时可立即刷新一次。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 触发同步

`POST /api/v1/zones/directory/sync`

请求体可选；省略时等价于 `{"accounts": [], "stale_only": false}`，即强制同步全部已配置账号。

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `accounts` | array[string] | 否 | `[]` | 目标账号名列表；省略或为空表示全部已配置账号；去空白后必须存在于当前配置，重复项去重；目标账号最终按当前配置账号顺序排列 |
| `stale_only` | boolean | 否 | `false` | `true` 时只选择需要同步的账号（无快照、过期或配置指纹变化导致无快照）；没有候选账号时不创建运行、不发起 Cloudflare 请求；自动拉取关闭时直接返回当前快照，不创建运行、不访问 Cloudflare |

执行语义：

- 先校验账号配置与目标账号，再判断是否已有活动运行；存在 `pending`、`running`、`cancelling` 运行时直接返回当前运行快照，不新建运行也不修改目标集合。
- 自动拉取关闭时，`stale_only=true` 直接返回当前同步快照（可能是 `idle` 或最近一次终态快照），不创建新运行、不访问 Cloudflare；手动同步（`stale_only=false`）始终可用。
- `stale_only=true` 且过滤后没有候选账号时，直接返回当前同步快照（可能是 `idle` 或最近一次终态快照），不创建新运行。
- 目标账号非空且没有活动运行时创建新运行并提交后台执行；返回 `200` 与 `DirectorySyncSnapshot`，通常为 `pending` 或 `running`，worker 可能已开始或完成部分账号，响应如实返回当前快照。
- 运行内最多同时读取 `params.account_workers` 个账号（创建运行时取当前设置，默认 `8`），每个账号使用独立 updater 与限速器（`interval` 取创建时设置，默认 `0.5` 秒）；单账号多页 zone 列表最多 `4` 个分页请求并发，仍共用该账号限速器、重试与停止事件，结果按页码顺序合并；代理池使用运行创建时的当前进程配置，运行中修改代理只影响之后的运行；运行中修改设置只影响之后新建的运行。
- 单账号读取成功后提交该账号目录快照并递增 `revision`，失败时保留旧快照并更新 `last_attempt_at` 与 `last_error`；引擎重试日志映射为账号的 `attempts`、`retry_delay`、`retry_until`、`retry_kind` 与 `warning` 事件。
- 失败后不自动无限重试；调用方可用失败账号列表再次调用本接口，或用 `stale_only=false` 重新同步全部。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `当前没有可用账号` | 未配置任何账号（`accounts` 为空或请求全部账号） |
| `400` | `未知账号: [...]` | `accounts` 中存在不在当前配置中的账号 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | 字段类型错误或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

#### 取消同步

`POST /api/v1/zones/directory/sync/cancel`

无请求体。响应 `200` 返回取消生效后的 `DirectorySyncSnapshot`：`pending`/`running` 转为 `cancelling`，`can_cancel=false`；`cancelling` 重复调用保持幂等并返回当前快照。取消将停止分发未开始的账号并尽力中断在途读取；取消前已提交的账号快照保留，未开始与未提交的在途账号收敛为 `cancelled`，运行终态为 `cancelled`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `409` | `当前没有可取消的同步任务` | 无同步运行（`idle`）或运行已进入终态 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 导出目录 CSV

`GET /api/v1/zones/directory.csv`

导出全部已缓存账号的域名目录，不访问 Cloudflare；只读取目录快照。查询参数与单账号 `GET /api/v1/zones.csv` 保持同名语义：

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `filter` | string | 否 | `""` | 域名子串过滤，不区分大小写 |
| `status` | string | 否 | `all` | `all` 不做状态过滤；其余值按 zone 状态精确匹配 |

响应语义：

- 成功返回 `200`，UTF-8 带 BOM 的 CSV，列为 `account,name,status,zone_id,nameservers`，与单账号 zone CSV 共用字段顺序；行顺序与目录视图 `items` 一致。
- 响应头 `X-Zone-Directory-Revision` 为导出使用的目录 `revision`；`X-Zone-Directory-Covered-Count` 为有快照且纳入导出的账号数；`X-Zone-Directory-Missing-Count` 为当前配置中没有快照的账号数；`X-Zone-Directory-Stale-Count` 为纳入账号中快照已过期的账号数。计数按账号快照覆盖情况计算，不受 `filter`、`status` 行过滤影响。
- 存在未同步账号时仍返回已覆盖账号的行，不静默伪装为全部账号；调用方根据响应头提示覆盖与缺失数量。没有任何账号快照时返回 `409`。
- `Content-Disposition` 文件名使用 `zones_all_<YYYYMMDD-HHMMSS>.csv`。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `409` | `暂无可导出的域名快照，请先同步账号` | 当前配置账号都没有目录快照 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |

#### 域名详细导出

设计背景、split button 与字段取舍见 [ZONE_EXPORT_DESIGN.md](ZONE_EXPORT_DESIGN.md)。详细导出统一使用以下 UTF-8 带 BOM CSV 列顺序：

`account,account_email,name,status,zone_id,nameservers,cf_account_id,cf_account_name,plan_name,zone_type,paused,development_mode,created_on,activated_on,modified_on,original_name_servers,email_routing_enabled,catch_all_enabled,catch_all_forward_to,email_routing_error,source,synced_at,exported_at,error`

- 列表字段（`nameservers`、`original_name_servers`、`catch_all_forward_to`）用 `;` 连接；布尔字段输出小写 `true`/`false`，未读取或旧快照缺失为空字符串；`paused` 缺失为空字符串。
- `source` 为 `online_live` 或 `offline_cache`。
- 在线导出 `synced_at` 为该行读取完成时间；离线导出 `synced_at` 取该条目自身 `synced_at`（旧快照缺失时回退为账号快照 `synced_at`）；`exported_at` 为文件生成时间，均为带毫秒的 UTC ISO 字符串。
- `email_routing_error` 记录邮箱转发读取失败原因；离线导出固定填写 `离线导出不包含邮箱转发信息`，对应邮箱列留空。
- `error` 记录核心读取失败原因；在线任务中失败账号与失败域名输出显式错误行，不静默漏项。

##### 在线详细导出任务

`ZoneExportSnapshot` 用于创建、读取、取消、重试与下载在线详细导出任务的响应。任务只读访问 Cloudflare，不写目录快照、不递增目录 `revision`，不修改任何 Cloudflare 资源。同一时间最多一个活动导出任务；服务重启后任务快照丢失，查询返回 `404`。任务标识格式 `ze-0001` 递增；内存保留最近 `20` 个终态任务，超过后淘汰最早进入终态的任务。

任务状态：`pending`、`discovering`、`running`、`cancelling`、`done`、`partial`、`failed`、`cancelled`。`pending`、`discovering`、`running`、`cancelling` 为活动状态，建议每 `1000ms` 轮询；其余为终态。`scope=all` 先进入 `discovering` 并发读取全部已配置账号的 zone 列表，随后进入 `running` 读取每个域名的 Email Routing 摘要；`scope=selected` 直接进入 `running`，逐项读取 zone 详情与 Email Routing 摘要。

`ZoneExportSnapshot` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | string | 导出任务标识，例如 `ze-0001` |
| `scope` | enum | `all` 或 `selected` |
| `status` | enum | `pending` / `discovering` / `running` / `cancelling` / `done` / `partial` / `failed` / `cancelled` |
| `run_seq` | integer | 运行序号，创建时为 `1`；每次成功发起重试递增 `1` |
| `params` | object | 生效参数：`workers`（固定 `4`）、`interval`（固定 `0.5` 秒）、`max_retries`（固定 `5`） |
| `accounts_total` | integer | 纳入发现的账号数；`scope=selected` 为 `0` |
| `accounts_finished` | integer | 账号发现已到终态且未被取消的数量；`scope=selected` 为 `0` |
| `accounts_failed` | integer | 账号发现失败数量；`scope=selected` 为 `0` |
| `total` | integer | 任务条目总数，等于 `len(items)`；包含 zone 条目与账号发现失败条目 |
| `finished` | integer | 已到终态条目数，等于 `done + failed + cancelled` |
| `done` | integer | 完成条目数 |
| `failed` | integer | 失败条目数 |
| `retryable_failed` | integer | `failed` 中 `retryable=true` 的数量 |
| `cancelled` | integer | 因取消未完成的条目数 |
| `in_flight` | array[string] | 当前活跃标识：存在 `discovering` 账号时为这些账号名；否则为状态 `running` 的 zone 条目键 `account/zone_id`，按 `items` 顺序 |
| `accounts` | object[] | 账号发现明细，按配置账号顺序排列，字段见下表；`scope=selected` 为空数组 |
| `items` | object[] | 条目明细，按序号排列，字段见下表 |
| `events` | object[] | 结构化事件，按时间顺序排列，最多保留最近 `400` 条，字段同刷新任务事件 |
| `exported_at` | string | 文件生成时间；仅终态 `done`/`partial`/`failed` 非空，其余为空字符串 |
| `filename` | string | 下载文件名；仅终态 `done`/`partial`/`failed` 非空，例如 `zones_detail_all_20261226-120000.csv` |
| `can_cancel` | boolean | 仅 `status` 为 `pending`、`discovering` 或 `running` 时为 `true` |
| `can_retry` | boolean | 终态且 `retryable_failed > 0` 时为 `true` |
| `can_download` | boolean | `status` 为 `done`/`partial`/`failed` 且存在可输出行时为 `true`；`cancelled` 恒为 `false` |
| `error` | string | 任务级错误；无错误为空字符串 |
| `started_at` | string | 本轮开始时间；未开始为空字符串；重试开始新一轮时重置 |
| `finished_at` | string | 本轮进入终态时间；活动状态为空字符串 |
| `elapsed_ms` | integer | 本轮耗时毫秒；未开始为 `0` |

`accounts[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 账号名 |
| `status` | enum | `pending` / `discovering` / `done` / `error` / `cancelled` |
| `zones_total` | integer | 成功读取到的 zone 总数；未完成或失败为 `0` |
| `error` | string | 读取失败原因；仅 `status=error` 时非空 |
| `error_kind` | enum | `rate_limit` / `server_error` / `network_error` / `cancelled` / `manual`，非失败为空字符串 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true` |
| `attempts` | integer | 本轮观测到的引擎自动重试次数 |
| `retry_delay` | number | 当前退避等待秒数，等待重试时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，等待重试时有效，否则为空字符串 |
| `retry_kind` | enum | `rate_limit` / `server_error` / `network_error`，非等待重试为空字符串 |
| `started_at` | string | 本轮开始发现该账号的时间，未开始为空字符串 |
| `finished_at` | string | 进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 该账号本轮处理耗时；进行中为快照时刻已用时间，未开始为 `0` |

`items[]` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | integer | 条目序号下标，从 `0` 开始；界面显示 `index + 1` |
| `account` | string | 账号名 |
| `zone_id` | string | Zone ID；账号发现失败条目为空字符串 |
| `zone` | string | 域名展示名；账号发现失败条目为空字符串 |
| `kind` | enum | `zone` 或 `account`（账号发现失败条目的显式错误行） |
| `status` | enum | `pending` / `running` / `done` / `error` / `cancelled` |
| `message` | string | 说明；失败时为错误原因，邮箱转发读取失败时包含告警说明 |
| `retryable` | boolean | 仅 `status=error` 时可能为 `true`，表示限流、服务端临时错误或网络错误 |
| `error_kind` | enum | `rate_limit` / `server_error` / `network_error` / `cancelled` / `manual`，非失败为空字符串 |
| `attempts` | integer | 本轮观测到的引擎自动重试次数 |
| `retry_delay` | number | 当前退避等待秒数，等待重试时有效，否则为 `0` |
| `retry_until` | string | 当前退避预计结束时间，等待重试时有效，否则为空字符串 |
| `retry_kind` | enum | `rate_limit` / `server_error` / `network_error`，非等待重试为空字符串 |
| `started_at` | string | 本轮开始处理该条目的时间，未开始为空字符串 |
| `finished_at` | string | 该条目进入终态的时间，未终态为空字符串 |
| `elapsed_ms` | integer | 该条目本轮处理耗时；进行中为快照时刻已用时间 |
| `synced_at` | string | 该行数据读取完成或失败尝试时间；未完成或取消为空字符串 |

快照不变量与终态：

- `total == len(items)`，`finished == done + failed + cancelled`，`retryable_failed` 等于 `status=error` 且 `retryable=true` 的条目数；`accounts_finished` 等于账号 `status` 为 `done`、`error` 或 `cancelled` 的账号数。
- 取消收敛为 `cancelled`，取消前已完成条目保留在快照中但 `exported_at`/`filename` 为空且不可下载。
- 未取消且未发生任务级错误时：全部条目完成为 `done`（零域名也为 `done` 且 `can_download=false`）；完成与失败并存为 `partial`；全部失败为 `failed`。
- 账号级发现失败生成 `kind=account` 的失败条目并计入 `failed`；重试成功时该条目转为 `done` 并保留原序号，新发现 zone 追加到 `items` 末尾继续编号，CSV 跳过已恢复账号条目；重试仍失败时更新原条目。
- 邮箱转发读取失败不使条目失败：该行仍为 `done`，失败原因写入 CSV 的 `email_routing_error`，事件记 `warning` 并在条目 `message` 说明。

`POST /api/v1/zones/directory/export-tasks`

请求体 `ZoneExportTaskCreate`：

| 字段 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `scope` | enum | 否 | `all` | `all` 导出全部已配置账号；`selected` 导出 `items` 指定的域名 |
| `items` | object[] | 否 | `[]` | `scope=selected` 时必填，元素为 `{account, zone_id}`；`scope=all` 时忽略 |

校验与执行：

- `scope=all`：读取全部已配置账号；`scope=selected`：按数组顺序编号，账号或 Zone ID 去空白后不能为空，未知账号、重复 `(account, zone_id)` 与超过 `1000` 项返回 `400`。账号配置读取失败返回 `502`；当前没有可用账号返回 `400`。
- 账号发现阶段最多 `4` 个账号并发读取 zone 列表；处理阶段全局最多 `4` 个工作线程，按账号复用同一引擎客户端、账号级限速器与重试参数（`interval=0.5`、`max_retries=5`）。
- `scope=all` 直接从账号 zone 列表结果规范化详细字段，不逐域名读取详情；`scope=selected` 逐项读取单 zone 详情并规范化。两类范围都读取 Email Routing 设置与 catch-all 规则摘要。
- 已有活动导出任务时返回 `409`；取消、重试与下载语义见下。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `当前没有可用账号` | 当前配置没有可用账号 |
| `400` | `至少选择一个要导出的域名` | `scope=selected` 且 `items` 为空 |
| `400` | `单次最多在线导出 1000 个域名，请分批提交` | 选中条目超过上限 |
| `400` | `第 N 项缺少账号或 Zone ID` | 条目账号或 `zone_id` 去空白后为空 |
| `400` | `未知账号: [...]` | 条目账号不在当前配置中 |
| `400` | `存在重复的导出目标: account/zone_id` | 同一 `(account, zone_id)` 重复出现 |
| `409` | `已有域名导出任务进行中，请等待完成或取消` | 创建或重试时已有活动导出任务 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `422` | `请求参数格式错误：...` | 字段类型错误或结构非法 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

`GET /api/v1/zones/directory/export-tasks/{task_id}`

返回 `ZoneExportSnapshot`。任务不存在或服务重启后失效返回 `404`，`detail` 为 `导出任务不存在或已失效: {task_id}`。

`POST /api/v1/zones/directory/export-tasks/{task_id}/cancel`

请求取消活动任务。`pending`/`discovering`/`running` 转为 `cancelling` 并返回当前快照；`cancelling` 重复调用幂等返回当前快照。取消后未开始条目转 `cancelled`，在途条目在可中断点返回后转 `cancelled`，取消前已完成条目保留，终态 `cancelled` 不可下载。任务不存在返回 `404`；终态返回 `409` `导出任务已结束，不能取消`。

`POST /api/v1/zones/directory/export-tasks/{task_id}/retry`

仅重试终态任务中 `status=error` 且 `retryable=true` 的条目：重置为 `pending` 并清空错误/重试字段，已成功、已取消与不可重试失败项保持不变；`run_seq` 递增 `1`，沿用同一 `task_id` 重新提交执行并返回快照。任务不存在返回 `404`；非终态或没有可重试失败项返回 `409`；已有其他活动导出任务返回 `409`。

`GET /api/v1/zones/directory/export-tasks/{task_id}/download`

- 任务不存在或失效返回 `404`；未进入终态返回 `409` `导出任务尚未完成，暂不能下载`；状态为 `cancelled` 返回 `409` `导出任务已取消，不能下载`；没有可输出行返回 `409` `没有可导出的域名`。
- 成功返回 `200`，UTF-8 带 BOM CSV，列顺序为统一详细导出列；`source=online_live`，`synced_at`/`exported_at` 等字段按上文填写。`Content-Disposition` 文件名使用 `zones_detail_all_<YYYYMMDD-HHMMSS>.csv` 或 `zones_detail_selected_<YYYYMMDD-HHMMSS>.csv`。
- 响应头：`X-Zone-Export-Rows` 为 CSV 数据行数；`X-Zone-Export-Errors` 为 `error` 非空的行数；`X-Zone-Export-Exported-At` 为任务 `exported_at`。

##### 离线缓存导出

离线导出只读取目录快照与当前账号配置，不访问 Cloudflare，不修改快照、`revision` 或任何缓存，输出统一详细导出列，`source=offline_cache`，邮箱转发列留空且 `email_routing_error` 固定为 `离线导出不包含邮箱转发信息`，`synced_at` 取条目自身 `synced_at`（旧快照缺失时回退为所属账号快照的 `synced_at`），`exported_at` 为本次响应生成时间。

`GET /api/v1/zones/directory/export-offline.csv`

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `account` | string | 否 | `""` | 为空导出全部已缓存账号；指定时只导出该账号缓存，未知账号返回 `400` |
| `filter` | string | 否 | `""` | 域名子串过滤，不区分大小写 |
| `status` | string | 否 | `all` | `all` 不做状态过滤；其余按 zone 状态精确匹配 |

- 成功返回 `200`，文件名 `zones_detail_offline_all_<YYYYMMDD-HHMMSS>.csv`；指定 `account` 时为 `zones_detail_offline_<account>_<YYYYMMDD-HHMMSS>.csv`（账号名中的非安全字符替换为 `_`）。行顺序与目录视图 `items` 一致。
- 响应头包含 `X-Zone-Directory-Revision`、`X-Zone-Directory-Covered-Count`、`X-Zone-Directory-Missing-Count`、`X-Zone-Directory-Stale-Count`（指定 `account` 时只统计该账号；其余情况下覆盖计数不受 `filter`、`status` 影响）、`X-Zone-Export-Rows` 与 `X-Zone-Export-Errors`（固定 `0`）。
- 旧快照缺少的详细字段输出空字符串；需要完整详细字段时先重新同步或刷新所选域名。

错误：

| 状态码 | `detail` | 触发条件 |
| --- | --- | --- |
| `400` | `未知账号: [...]` | `account` 不在当前配置中 |
| `400` | `当前没有可用账号` | 当前配置没有可用账号 |
| `409` | `暂无可离线导出的域名快照，请先同步账号` | 范围内没有任何账号快照 |
| `401` | 鉴权错误 | 启用口令且请求头缺失或错误 |
| `502` | 账号配置或引擎初始化错误说明 | 读取账号配置失败或引擎无法加载 |

`POST /api/v1/zones/directory/export-offline-selected.csv`

请求体 `items: [{account, zone_id}]`，非空、去空白后字段不能为空、去重、未知账号返回 `400`、超过 `5000` 项返回 `400` `单次最多离线导出 5000 个域名，请分批提交`，其余校验错误文案与在线导出 `selected` 一致。响应按请求顺序输出对应缓存行；缓存行 `synced_at` 取条目自身 `synced_at`（缺失时回退账号 `synced_at`）；缓存中不存在的所选行仍返回一行，仅含账号、`zone_id`、`source=offline_cache`、可用时的账号 `synced_at`、`exported_at`、邮箱离线说明与 `error`（`目录缓存中不存在该域名，请先同步或刷新`）。文件名 `zones_detail_offline_selected_<YYYYMMDD-HHMMSS>.csv`；响应头包含 `X-Zone-Directory-Revision`、`X-Zone-Export-Rows` 与 `X-Zone-Export-Errors`（缓存缺失行数）。

### 运行时出口代理接口

用于 Cloudflare API 出口代理的运行时配置与可用性测试，代理只保存在当前进程内存中，不落盘；网站拨测有独立的代理配置与测试接口，见下文“网站拨测接口”。

`GET /api/v1/proxy`

响应 `200` 为 `ProxyConfigResponse`：`enabled: boolean`、`mode: string`、`proxies: ProxyEntryView[]`（`id`、脱敏 `url`、`enabled`）、`count: integer`、`total: integer`、`enabled_count: integer`、`active: boolean`、`persisted: boolean`。地址脱敏后返回，不包含 userinfo 凭据。

`PUT /api/v1/proxy`

请求体 `ProxySettings`：`enabled: boolean`、`mode: "round-robin" | "sticky" | "failover"`、`proxies: ProxyEntryInput[]`（`id?: string`、`url?: string`、`enabled?: boolean`）。整体替换代理列表；已有条目传 `id` 保留原地址与凭据，新增条目必须带 `url`，仅支持 `http://` 或 `https://`；重复地址合并为一条，最多 50 个。保存后按总开关与单项开关重建内存代理池；错误返回 `400` 字符串 `detail`：`400` 业务校验失败，`401` 鉴权错误，`422` 结构非法。保存成功写 `kind=proxy_config` 审计，仅记录总数、启用数、模式与总开关，不记录地址或凭据。

`POST /api/v1/proxy/test`

请求体 `{"entries": ProxyEntryInput[]}`；`entries` 非空且最多 50 个。条目可为已有代理 `id`（服务端从当前内存配置解析原始地址与凭据）或新增草稿 `url`（校验并测试该地址，不保存；同时提供 `id` 与 `url` 时按 `url` 替换测试）。

服务端经每个代理以 HTTPS GET `https://www.cloudflare.com/cdn-cgi/trace` 探测一次：忽略系统环境变量代理（`trust_env=False`）、开启 TLS 证书校验、连接超时 3 秒/读取超时 5 秒、最多 4 个并发。返回 HTTP 200 记为可用，其他状态码、超时、代理连接失败、TLS 失败或请求错误记为不可用；

错误摘要使用固定分类文案（格式要求提示仅含占位符），不回显代理地址、凭据或上游异常原文。测试不保存结果、不写审计、不修改代理列表、总开关、调度模式或内存代理池，单条无效或未知 `id` 只在该条结果中返回失败，不阻塞其他条目。

响应 `200` 为 `ProxyTestResponse`：`results: ProxyTestResult[]`（`index: integer` 为请求条目从 0 起的序号、`id: string` 为请求提供的 `id` 或空字符串、`ok: boolean`、`elapsed_ms: integer`、`error: string` 为固定摘要错误）、`checked_at: string` 为本次测试完成时间（UTC ISO 字符串，毫秒精度）。空条目列表或超过 50 个条目返回 `400` 字符串 `detail`；`401` 鉴权错误；结构非法返回 `422` 字符串 `detail`。

### 网站拨测接口

统一前缀 `/api/v1/site-probes`，设计背景与判定模型见 [SITE_PROBE_DESIGN.md](SITE_PROBE_DESIGN.md)。除特殊说明外，成功统一返回 `200`；时间字段为 UTC ISO 字符串（毫秒精度带 `+00:00` 偏移）；未发生的时间点为空字符串 `""`。所有响应不包含代理地址、代理凭据与目标站点响应正文。

#### 枚举与公共结构

- `verdict`：`ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`、`probe_error`。判定优先级为 `probe_error > suspected_suspended > dns_error > web_unreachable > http_status_error > ok`；`http_status_error` 表示探测路径收到 HTTP 响应但状态码不符合冻结的正常判定标准（`http_200` 下非 200，或 `any_http` 下无挑战标记的 5xx），属站点侧异常且不可自动重试。
- `trigger`：`manual`、`scheduled`。
- `run status`：`running`、`cancelling`、`done`、`cancelled`、`failed`、`interrupted`。
- `scope`：`all`、`selected`、`hosts`。
- `egress_mode`：`direct`、`proxy`。
- `egress_override`：`inherit`、`direct`、`proxy`。
- `doh_provider`：`cloudflare`、`google`。
- `probe_mode`：`standard`、`head`、`minimal`；默认值 `minimal`（快速基础方式：仅 HEAD 探测路径，收到 HTTP 响应后按 `ok_standard` 判定；正常非 5xx 响应时不查 DNS、不请求首页、不读取正文；仅无响应或收到无挑战标记的 5xx 时补查 DoH 归因；`head` 与 `standard` 为进阶方式，先 DoH 解析并在显式选择时请求首页参考）。
- `probe_mode_override`：`inherit`、`standard`、`head`、`minimal`。
- `ok_standard`：`any_http`、`http_200`；默认 `any_http`（非 5xx HTTP 响应且未命中停放/投诉特征即 `ok`；无挑战标记的 5xx 判 `http_status_error`，明确反爬挑战响应按挑战规则例外；`http_200` 要求探测路径最终状态码为 `200`，其余状态码判为 `http_status_error`）。只作用于探测路径最终响应状态码（跟随重定向后），首页仍只作参考；`minimal` 对无挑战标记的 5xx 补查 DoH 属状态判定前的 DNS 归因，其余正常路径标准判定不增加网络请求。
- `ok_standard_override`：`inherit`、`any_http`、`http_200`；默认 `inherit`（跟随全局默认）。
- `probe_path`：快速探测路径，默认 `/robots.txt`；单站可由 `probe_path_override` 覆盖为同主机健康检查路径。
- `dns.status`：`ok`、`no_records`、`nxdomain`、`servfail`、`refused`、`error`、`unavailable`、`skipped`（仅默认快速方式探测路径正常非 5xx HTTP 响应、未查询 DNS 时返回）。
- `http.error_kind`：`""`、`timeout`、`tls`、`connection`、`proxy`、`redirect`、`request`。
- `http.method`：`""`、`GET`、`HEAD`。

`ReasonView`：`code: string`、`message: string`，用于中文原因与提示，`code` 稳定供前端判断。

`SignatureHit`：`code`（`parking_host` 或 `parking_keyword`）、`label`（命中的停放域名或关键词）、`source`（`url` 或 `body`）。

`DnsView`：`status`、`rcode`、`a: string[]`、`aaaa: string[]`、`cname: string[]`、`provider`（实际使用的 DoH 主/备解析器；`status=skipped` 时为当前配置的主解析器且未发起 DoH 请求）、`fallback_used: boolean`、`elapsed_ms: integer`（跳过时为 `0`）、`error: string`。

`HttpStageView`：`skipped: boolean`、`reachable: boolean`、`protocol: "" | "http" | "https"`、`method: "" | "GET" | "HEAD"`、`status_code: integer | null`、`final_url: string`、`path: string`（本阶段请求路径）、`elapsed_ms: integer`、`error_kind`、`error: string`、`challenge: boolean`（是否识别到明确的反爬/JavaScript 挑战信号）、`signatures: SignatureHit[]`。

`ProbeResultView`：`site_id: integer | null`（一次性拨测中未入清单的主机为空）、`host`、`run_id`、`trigger`、`egress_mode`（逐项生效值）、`probe_mode`（逐项生效值）、`probe_path`（逐项生效快速探测路径）、`ok_standard`（逐项冻结的生效正常判定标准；旧历史默认 `any_http`）、`checked_at`、`verdict`、`reasons: ReasonView[]`、`dns: DnsView`、`robots: HttpStageView`（快速探测路径阶段，兼容旧键名，实际路径见 `path`/`probe_path`）、`home: HttpStageView`、`signatures: SignatureHit[]`（各阶段特征去重汇总）、

`elapsed_ms: integer`（单站总耗时，为已执行阶段的 `elapsed_ms` 之和：`minimal` 正常非 5xx 响应仅含探测路径，无响应或 5xx 补查含探测路径与补查的 DoH，`head`/`standard` 含 DNS、探测路径与可选首页；旧历史结果缺少顶层字段时按阶段求和补齐）。原因码除既有项外：非 5xx 且符合标准时无路径错误原因；

无挑战标记的 5xx 在 `any_http`/`http_200` 下均写 `probe_path_status_error`（消息含实际状态码与生效标准）；明确挑战信号使用 `http_challenge`（探测路径）或 `home_js_challenge`（可选首页），挑战响应按状态码走标准（`any_http` 可达即 `ok`，`http_200` 非 200 判 `http_status_error` 且仍附 `http_challenge`）；

停放/投诉特征命中始终优先判 `suspected_suspended`；旧历史中的 `probe_path_http_error`、`robots_http_error` 与 `home_skipped` 仍可读，新快速成功结果不再写入 `home_skipped`。

`SiteView`：`id: integer`、`host: string`、`note: string`、`enabled: boolean`（参与定时与“全部”拨测；暂停站点仍可被选中或单独手动拨测）、`source: string`（来源标记，手动添加为 `manual`，Cloudflare 发送为 `cloudflare`，仅作字符串存储）、`source_label: string`（来源展示说明，如 `Cloudflare · 账号名`）、`probe_mode_override`、`probe_path_override: string`（留空使用默认 `/robots.txt`）、`probe_path: string`（生效路径）、`ok_standard_override`（单站判定标准覆盖，默认 `inherit`）、`egress_override`、`created_at`、`updated_at`、`latest_result: ProbeResultView | null`、

`consecutive_failures: integer`（最近一次结果向前连续非 `ok` 次数，`http_status_error` 计入）、`first_failure_at: string`（连续非 `ok` 的起点时间，无异常为空字符串）。站点生效出口、探测方式、判定标准与探测路径：探测方式、判定标准与出口按单站覆盖非 `inherit` 时取覆盖值，否则继承全局设置；探测路径取单站覆盖或默认 `/robots.txt`。

`VerdictCounts`：`ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`、`probe_error` 六个非负整数；旧轮次 `counts_json` 缺少 `http_status_error` 键时按 `0` 读取。

`SiteOverviewCounts`：`total`、`enabled`、`disabled`、`untested`（无结果站点数）、`verdicts: VerdictCounts`（按各站点最新结果计数）。

`RunItemView`：`site_id: integer | null`、`host`、`status`（`pending`、`running`、`done`、`cancelled`）、`verdict`（无结果为 `""`）、`result: ProbeResultView | null`、`egress_mode`（逐项冻结生效出口）、`probe_mode`（逐项冻结生效探测方式）、`probe_path`（逐项冻结生效探测路径）、`ok_standard`（逐项冻结生效判定标准）、`incomplete_reason: string`（未完成原因，如 `服务重启中断，未执行`、`已取消，未执行`）、`retryable: boolean`（终态轮次中 `probe_error` 或未完成项为 `true`；`http_status_error` 不可重试）。

`RunSnapshot`：`run_id`、`trigger`、`status`、`scope`、`lane`（`batch` 或 `single`，旧记录默认 `batch`）、`egress_mode`（轮次基准生效出口）、`egress_override`（单次显式选择）、`retry_of: string`（由重试创建时为原 `run_id`，否则空字符串）、`doh_provider`、`probe_mode`（轮次基准探测方式）、`ok_standard`（轮次基准判定标准，默认 `any_http`）、`concurrency`（轮次冻结并发，默认 `32`；旧历史轮次按 `4` 展示）、`total`、`processed`（`done` 项数量）、`counts: VerdictCounts`、`retryable_count: integer`、`current_hosts: string[]`（当前 `running` 项主机名）、`items: RunItemView[]`、`started_at`、`finished_at`、`elapsed_ms`、`error`、`can_cancel: boolean`。

`RunSummary`：与 `RunSnapshot` 同名字段（含 `lane`、`ok_standard`）但不含 `items`、`current_hosts`、`processed`、`can_cancel`，增加 `retryable_count`。

`RunListResponse`：`items: RunSummary[]`、`total: integer`、`limit: integer`、`offset: integer`。

`SiteProbeAnalyticsPoint`：`start: string`（UTC ISO；逐轮模式为轮次开始时间，桶模式为桶起点）、`end: string`（桶终点；逐轮模式为轮次结束时间）、`run_id: string`（仅 `granularity=run` 时为轮次 ID，桶模式为空）、`trigger: string`（仅逐轮模式为 `manual` 或 `scheduled`，桶模式为空）、`run_count: integer`（逐轮为 `1`，桶内为轮次数）、`total`、`completed`（六项计数之和）、`counts: VerdictCounts`、`site_abnormal: integer`（`suspected_suspended + dns_error + web_unreachable + http_status_error`）、`availability: number | null`（`ok / completed`，0–1 保留 4 位小数；`completed` 为 `0` 时为 `null`；所有非正常结论包括 `http_status_error` 与 `probe_error` 均计入分母）。

`SiteProbeAnalyticsSummary`：`run_count: integer`（窗口内符合口径的轮次数）、`valid_run_count: integer`（`completed > 0`、存在有效可用率分母的轮次数）、`total`、`completed`、`counts: VerdictCounts`、`site_abnormal`、`availability: number | null`（按窗口内站点观测汇总）、`latest_run_id: string`、`latest_run_at: string`（窗口内最近一轮开始时间）、`latest_availability: number | null`（最近一轮的可用率，无轮次或 `completed=0` 时为 `null`）。

`SiteProbeAnalyticsResponse`：`range`（`24h`、`7d` 或 `30d`）、`trigger`（`all`、`scheduled` 或 `manual`）、`window_start`、`window_end`、`generated_at`（均为 UTC ISO 字符串）、`timezone_offset_minutes: integer`（分桶使用的浏览器时区偏移分钟数，东八区为 `480`）、`granularity`（`run` 或 `bucket`）、`bucket_seconds: integer`（逐轮为 `0`；桶模式为标准桶宽秒数）、`retention_days: integer`（固定 `30`）、`points: SiteProbeAnalyticsPoint[]`（按时间升序）、`summary: SiteProbeAnalyticsSummary`。

`SiteProbeAnalyticsRunItem`：`run_id`、`trigger`、`started_at`、`finished_at`、`ok_standard`（轮次冻结基准判定标准，旧轮次默认 `any_http`）、`elapsed_ms`、`total`、`completed`、`counts: VerdictCounts`、`site_abnormal: integer`、`availability: number | null`。

`SiteProbeAnalyticsRunListResponse`：`items: SiteProbeAnalyticsRunItem[]`（按 `started_at` 倒序，最新在前）、`total: integer`、`limit: integer`、`offset: integer`、`window_start`、`window_end`。

`SiteProbeAnalyticsSiteItem`：`site_id: integer | null`、`host: string`、`in_sites: boolean`（该站点当前是否仍在站点清单）、`status`（`pending`、`running`、`done`、`cancelled`）、`verdict: string`（非完成项或旧数据为空字符串）、`ok_standard`（该运行项冻结的判定标准，旧数据默认 `any_http`）、`reasons: ReasonView[]`、`elapsed_ms: integer`（从逐项结果提取的单站合计耗时，缺失按阶段求和，无结果为 `0`）。

`SiteProbeAnalyticsRunSitesResponse`：`run: SiteProbeAnalyticsRunItem`、`items: SiteProbeAnalyticsSiteItem[]`（按运行项 `position` 升序）。

`ProbeProxyAvailability`：`active: boolean`（至少存在一个启用的拨测代理）、`enabled_count: integer`、`total: integer`；不包含代理地址与凭据。

`ProbeProxyEntryView`：`id: string`、`url: string`（脱敏地址，去掉 userinfo）、`enabled: boolean`。

`ProbeProxyConfigResponse`：`entries: ProbeProxyEntryView[]`、`enabled_count: integer`、`total: integer`、`active: boolean`。

`ProbeProxyEntryInput`：`id?: string`（已有条目传 id 保留地址与凭据）、`url?: string`（新增条目或替换地址传原始地址）、`enabled: boolean`（默认 `true`）。

`ProbeProxyTestResult`：`index: integer`（请求条目序号，从 0 起）、`id: string`（请求提供的 id，新增条目为空字符串）、`ok: boolean`、`elapsed_ms: integer`、`error: string`（失败摘要，不含地址与凭据）。

`ProbeProxyTestResponse`：`results: ProbeProxyTestResult[]`、`checked_at: string`（本次测试完成时间，UTC ISO 字符串）。

`ProbeProxyDiscoverCandidate`：`url: string`（HTTP 代理地址，不含凭据）、`source`（`mihomo_api`、`mihomo_config`、`process`）、`label: string`（来源说明，如 `Clash Verge 运行时 API · mixed-port`，不含本机路径与凭据）、`elapsed_ms: integer`（DoH 连通性测试耗时）。

`ProbeProxyDiscoverResponse`：`candidates: ProbeProxyDiscoverCandidate[]`（仅经 DoH 验证可用的 HTTP 代理，按来源优先级去重，最多 16 个）、`discovered: integer`（合并去重后的候选总数）、`skipped: integer`（未通过 DoH 验证的候选数）、`elapsed_ms: integer`、`checked_at: string`（本次扫描完成时间，UTC ISO 字符串）。

`SiteProbeSettingsView`：`schedule_enabled: boolean`、`schedule_interval_minutes: integer`、`egress_mode`、`doh_provider`、`probe_mode`、`ok_standard`（默认 `any_http`）、`probe_concurrency: integer`、`single_probe_concurrency: integer`（单站手动拨测同时执行上限，默认 `4`，范围 `1–32`）、`updated_at`、`next_run_at`（关闭时为空字符串）、`proxy: ProbeProxyAvailability`。`proxy` 只反映拨测代理列表，不包含 Cloudflare API 全局出口代理。

#### 站点清单与最新结果

`GET /api/v1/site-probes/sites`

响应 `200` 为 `SiteListResponse`：`items: SiteView[]`（按站点 `id` 升序）、`counts: SiteOverviewCounts`、`active_run: RunSnapshot | null`（有活动批量轮次时返回实时快照，最多一个）、`active_single_runs: RunSnapshot[]`（活动单站轮次实时快照，按创建顺序，含排队中的 `pending` 项；旧响应缺失时前端按空数组处理）、`latest_run: RunSummary | null`（SQLite 中最近一次终态轮次，含 `interrupted`）、`settings: SiteProbeSettingsView`。站点清单一次返回全部站点，前端本地筛选、排序与分页。

错误：`401` 鉴权错误；读取存储失败返回 `502`。

#### 添加单个站点

`POST /api/v1/site-probes/sites`

请求体 `SiteCreateRequest`：

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `host` | string | 是 | — | 域名、主机名或 `http(s)://` URL；提取主机名并规范化为小写、去末尾点、IDN 转 punycode，拒绝路径以外无法表示的显式非 80/443 端口、凭据与非 HTTP(S) 协议 |
| `note` | string | 否 | `""` | 备注，去首尾空白后最多 200 字符 |

响应 `200` 为新增的 `SiteView`（`latest_result=null`、`consecutive_failures=0`、`source=manual`、`source_label=""`、覆盖字段均为 `inherit`）。已存在主机名返回 `409`；规范化失败返回 `400`。

#### 批量导入站点

`POST /api/v1/site-probes/sites/bulk`

请求体 `SiteBulkRequest`：`content: string`，支持每行一个主机的纯文本、粘贴内容或带可选表头的逗号分隔 CSV（表头可含 `host`/`domain`/`site`/`url`/`域名`/`主机名`）；可选 `source?: string`（来源标记，空白按 `manual`，去首尾空白后最多 60 字符）与 `source_label?: string`（来源说明，最多 120 字符）。

`content` 的 UTF-8 字节数不得超过 2 MB，非空条目最多 2000 条；空内容返回 `400`。同批次重复主机与清单中已存在主机都计入 `existing`，不覆盖已有备注、启用状态、来源与覆盖设置；新增站点写入本次 `source`/`source_label`，覆盖字段为 `inherit`；无效条目计入 `invalid` 并在 `invalid_items` 返回 `index`（1 起数据序号）、`raw`（截断展示）与 `reason`。

响应 `200` 为 `SiteBulkResponse`：`added: integer`、`existing: integer`、`invalid: integer`、`invalid_items: InvalidSiteItem[]`、`added_hosts: string[]`（实际新增主机，按输入顺序）、`existing_hosts: string[]`（已存在或同批重复主机，去重后按输入顺序）。

错误：`400` 内容为空、超过 2 MB 或超过 2000 条；`401`；`422` 请求体结构非法；`502` 存储失败。

#### 修改站点

`PATCH /api/v1/site-probes/sites/{site_id}`

请求体 `SiteUpdateRequest`：`note?: string`（最多 200 字符）、`enabled?: boolean`（参与定时与“全部”拨测的启用状态；暂停站点仍可被选中或单独手动拨测）、`probe_mode_override?: "inherit" | "standard" | "head" | "minimal"`、`probe_path_override?: string`（空字符串清除覆盖并回到默认 `/robots.txt`；非空必须以单个 `/` 开头，仅允许路径字符，禁止 `//` 开头、查询串、片段、空白、反斜杠、控制字符与 `..` 段，最多 200 字符）、`ok_standard_override?: "inherit" | "any_http" | "http_200"`、`egress_override?: "inherit" | "direct" | "proxy"`；

至少提供一个字段，否则 `400`；非法枚举返回 `422` 且不保存。非法探测路径返回 `400` 与字符串 `detail` 且不保存；保存后若该站点 `egress_override=proxy` 且当前没有启用的拨测代理，返回 `400` 且不保存；站点单站出口优先级高于全局默认，低于单次拨测显式选择。响应 `200` 为更新后的 `SiteView`。站点不存在返回 `404`。

#### 批量启用或暂停

`POST /api/v1/site-probes/sites/bulk-status`

请求体：`site_ids: integer[]`、`enabled: boolean`。`site_ids` 去重后须为 1 至 2000 个正整数；不存在的 id 忽略。响应 `200` 为 `{"updated": integer, "enabled": boolean}`。

#### 移除站点

`DELETE /api/v1/site-probes/sites/{site_id}`

删除站点及其全部站点历史结果（`site_probe_results`）；历史轮次与 `site_probe_run_items` 快照完整保留且不随之删除。响应 `200` 为 `{"deleted": true}`；站点不存在返回 `404`。

`POST /api/v1/site-probes/sites/bulk-delete`

请求体：`site_ids: integer[]`，约束同批量状态；删除所选站点及其全部历史结果。响应 `200` 为 `{"deleted": integer}`。

#### 启动拨测轮次

`POST /api/v1/site-probes/runs`

请求体 `RunCreateRequest`：

| 字段 | 类型 | 必填 | 默认 | 约束与说明 |
| --- | --- | --- | --- | --- |
| `scope` | string | 否 | `all` | `all` 拨测全部启用站点；`selected` 拨测 `site_ids` 中所有存在的站点（包含已暂停站点）；`hosts` 拨测显式主机列表（一次性，不加入清单） |
| `site_ids` | integer[] | 否 | `[]` | `scope=selected` 时必填；包含不存在 id 返回 `400` |
| `hosts` | string[] | 否 | `[]` | `scope=hosts` 时必填；逐项按现有规则规范化、去重，1 至 2000 条，任意非法主机名返回 `400` |
| `egress_override` | string | 否 | `inherit` | 单次出口选择：`inherit` 继承站点/全局，`direct` 强制直连，`proxy` 强制走拨测代理池；优先级：单次显式选择 > 单站覆盖 > 全局默认 |

语义：运行分为 `batch`（批量）与 `single`（单站）两条通道。手动请求中 `scope=selected` 且有效去重 `site_ids` 仅 1 个、或 `scope=hosts` 规范化去重后仅 1 个主机时进入 `single` 通道；`scope=all`（即使仅 1 个启用站点）、多目标手动请求与所有定时请求进入 `batch` 通道。批量通道同一时间仅允许一个活动轮次（`running`/`cancelling`），已有活动批量轮次返回 `409`。

所有活动运行（batch 与 single）中状态为 `pending`/`running` 的运行项主机名构成占用主机集合（`done`/`cancelled` 不占用）；发起请求时目标主机与占用集合有交集返回 `409`（`detail` 为字符串并列出冲突主机，如“以下主机正在拨测中，请稍候：example.com”）。

批量请求仅在无活动批量轮次且目标主机未被活动单站占用时可创建，可与不重叠的单站轮次并行。单站通道拥有独立 FIFO 队列与执行池，同时在途数上限取设置 `single_probe_concurrency`（默认 `4`、范围 `1–32`）；超过上限的单站轮次保持 `running` 且运行项为 `pending`（总览 `active_single_runs` 可见），按创建顺序派发。

`scope=all` 的批量轮次创建运行项时，未拨测站点（无最新结果）稳定排在已拨测站点之前，各组内保持站点清单顺序；`selected`/`hosts` 不重排。

创建时冻结 DoH 主解析器、轮次基准出口/探测方式/判定标准（`ok_standard` 取全局默认）、并发数（取设置 `probe_concurrency`，默认 `32`）、已启用拨测代理 URL 列表，并为每个站点解析并冻结生效出口（`direct`/`proxy`）、生效探测方式、生效判定标准（单站 `ok_standard_override` 非 `inherit` 时取覆盖值，否则取全局默认）、生效探测路径（单站 `probe_path_override` 或默认 `/robots.txt`）与所用代理地址；

运行中修改设置、单站覆盖或代理只影响后续轮次。解析后任一项使用拨测代理池时必须存在至少一个启用拨测代理，否则返回 `400` 且不回退直连。没有可拨测项返回 `400`。

对于 `scope=hosts`：主机未在清单中时 `site_id` 为空且不加入站点清单，探测路径为默认 `/robots.txt`；主机已在清单中时沿用该站点覆盖设置并更新其最新结果与站点历史。

响应 `200` 为 `RunSnapshot`（含 `lane`），通常为 `running`；轮次与全部运行项在创建时即写入 SQLite，逐项完成时写入项快照与对应站点结果（若站点仍存在）。

批量轮次执行期间最多同时处理轮次冻结并发数的站点；默认快速方式先发一次 HEAD 请求探测路径（默认 `/robots.txt` 或单站健康路径），不读取正文；

收到 HTTP 响应后默认不查询 DNS、不请求首页（`dns.status=skipped`），再按逐项冻结的 `ok_standard` 判定：`any_http` 对非 5xx HTTP 响应或明确挑战响应判 `ok`，无挑战标记的 5xx 判 `http_status_error` 并写 `probe_path_status_error`；`http_200` 仅最终状态码 200 为 `ok`，其余状态码判 `http_status_error` 并写 `probe_path_status_error`；

探测路径在 HTTPS 与 HTTP 尝试后均无 HTTP 响应（含代理错误）或收到无挑战标记的 5xx 时补查 DoH 用于失败归因（NXDOMAIN/无记录为 `suspected_suspended`，SERVFAIL/REFUSED/错误为 `dns_error`，DoH 主备不可达为 `probe_error`，

DoH 正常但代理错误为 `probe_error`，无响应且 DNS 正常为 `web_unreachable`，5xx 且 DNS 正常为 `http_status_error`）。

`head`/`standard` 为进阶方式，先 DoH 解析再探测路径与可选首页（`head` 不读取正文，`standard` 读取首页正文前 64KB），首页只作参考。停放/投诉特征命中始终优先判 `suspected_suspended`（与标准无关）；

挑战响应按状态码走标准（明确反爬/JavaScript 挑战信号写原因提示、不触发重试）；`http_200` 下状态码非 200 判 `http_status_error`，`any_http` 下无挑战标记的 5xx 同样判 `http_status_error`。

终态时更新轮次状态与计数、把未完成项记为 `cancelled` 并写明原因、清理 30 天前轮次/运行项/站点结果并写 `kind=site_probe_run` 审计（含 `probe_mode`、`ok_standard`、`concurrency`、`retry_of`、`lane` 与各结论计数）；内存保留最近 20 个终态快照。终态落库失败时轮次在内存记为 `failed` 并保留错误，不对外伪造终态历史。

错误：`400` 没有可拨测项、所选站点或主机非法、解析后需要代理但无可用代理；`401`；`409` 已有活动批量轮次（仅批量请求）或目标主机正在拨测中（冲突主机见 `detail`）；`422` 结构非法。

#### 查询轮次记录、取消与重试

`GET /api/v1/site-probes/runs?status=<status>&q=<query>&limit=20&offset=0&sort=started_at&order=desc`

分页列出 SQLite 中的历史轮次（终态与中断），响应 `200` 为 `RunListResponse`。`status` 可选，取值 `done`、`cancelled`、`failed`、`interrupted`，其他值返回 `400`；`q` 可选，按 `run_id` 或运行项主机名包含匹配（忽略大小写）；`limit` 默认 20、范围 1 至 100（超出按边界收敛）；`offset` 默认 0、负数按 0；

`sort` 可选，默认 `started_at`，支持全部 21 个展示列：`started_at`（开始时间）、`finished_at`（结束时间）、`trigger`（触发）、`retry_of`（重试来源）、`status`（状态）、`scope`（范围）、`total`（目标数）、`ok`（正常）、`suspected_suspended`（疑似停止解析）、`dns_error`（解析异常）、`web_unreachable`（无法访问）、`http_status_error`（HTTP 状态异常）、`probe_error`（探测失败）、

`egress_mode`（出口）、`egress_override`（出口覆盖）、`probe_mode`（探测方式）、`ok_standard`（判定标准）、`concurrency`（并发）、`doh_provider`（DoH）、`elapsed_ms`（耗时）与 `retryable_count`（可重试数量），其他值返回 `400` 且 `detail` 为中文可读字符串；

`order` 可选，默认 `desc`，仅允许 `asc`、`desc`，其他值返回 `400` 且 `detail` 为中文可读字符串。默认按 `started_at` 倒序、最新在前，`started_at` 同值按写入顺序倒序；

时间按 ISO 文本排序，数量与六项结论计数按数值排序，枚举按业务顺序（触发：定时→手动；状态：完成→已取消→已中断→失败；范围：全部→所选→指定主机；出口：直连→代理；出口覆盖：跟随→直连→代理；

探测方式：快速→首页 HEAD→首页正文；判定标准：宽泛→严格；DoH：Cloudflare→Google），缺失结论计数按 0；

其他字段同值稳定回退到 `started_at` 倒序与写入顺序倒序。

`GET /api/v1/site-probes/runs/{run_id}`

活动轮次返回内存中的 `RunSnapshot`（可轮询，建议间隔 `1000ms`，终态停止）；终态或重启恢复后的轮次从 SQLite 返回完整 `RunSnapshot`（`can_cancel=false`、`current_hosts=[]`，含逐项结果、生效参数与未完成原因）；不存在返回 `404`。

`POST /api/v1/site-probes/runs/{run_id}/cancel`

请求取消活动轮次。`running` 转为 `cancelling` 并返回快照；`cancelling` 重复调用保持幂等并返回当前快照；已完成、已取消、失败、中断或仅存在于 SQLite 的终态轮次返回 `409`；不存在的 `run_id` 返回 `404`。已完成站点结果保留；未完成站点记为 `cancelled`、`incomplete_reason="已取消，未执行"` 且不写站点结果；终态为 `cancelled` 时同样更新轮次与审计。

`POST /api/v1/site-probes/runs/{run_id}/retry`

重试终态轮次中的可重试项（`verdict=probe_error` 或未完成/取消项；不重试 `ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`）。请求体可省略。原轮次仍在运行返回 `409`“拨测轮次尚未结束，不能重试”，`run_id` 不存在返回 `404`，没有可重试项返回 `400`。

新轮次按最终可重试目标数判定 `lane`：仅 1 个目标为 `single`（不占用批量槽位，目标主机需未被占用，否则 `409` 主机冲突），多个目标为 `batch`（需无活动批量轮次，否则 `409`“已有拨测轮次正在运行，请等待完成或先取消”；目标主机与活动单站占用冲突同样 `409`）。

响应 `200` 为新 `RunSnapshot`（通常为 `running`，含 `lane`），新轮次记录 `retry_of=原 run_id`、`trigger=manual`，沿用原轮次冻结的 DoH、基准出口/探测方式/判定标准、并发数（旧轮次按 `4`，判定标准缺省按 `any_http`）、单次覆盖与每个重试项的生效出口/探测方式/探测路径/判定标准/代理地址（即使当前设置、站点覆盖或代理配置已变化）；

旧轮次与旧运行项快照保持不变。重试仅包含可重试项，若原站点已删除则该项以 `site_id=null` 执行且不写站点历史；旧轮次缺少 `concurrency` 时按 `4` 冻结。新轮次同样创建即持久化。

服务启动恢复：服务初始化时将 SQLite 中仍为 `running`/`cancelling` 的轮次标记为 `interrupted`，已完成项与站点结果保留，未完成项标记 `cancelled`、`incomplete_reason="服务重启中断，未执行"` 并重算计数；该轮次可在列表/详情查看并重试。超过 30 天的轮次及其运行项与站点结果在终态落库或启动恢复时清理。

#### 站点历史

`GET /api/v1/site-probes/sites/{site_id}/history?limit=50`

`limit` 默认 50、最大 200（超出范围按边界收敛）。响应 `200` 为 `SiteHistoryResponse`：`site_id`、`host`、`limit`、`items: ProbeResultView[]`（按 `checked_at` 倒序，最新在前），数据来自 SQLite，含关联轮次的 `trigger` 与 `egress_mode`。站点不存在返回 `404`。

#### 拨测历史分析

统一口径：仅统计已完成的全量批量轮次，条件为 `status='done'`、`lane='batch'`、`scope='all'`、`retry_of=''`，且 `started_at` 位于所选窗口；`trigger` 为 `scheduled` 或 `manual`。单站轮次、`scope=selected`、`scope=hosts`、重试轮次、活动轮次与 `cancelled`/`failed`/`interrupted` 轮次不进入分析，继续在 `GET /runs` 与站点清单查看。

每轮计数取 `site_probe_runs.total` 与 `counts_json`（缺失键按 `0`，旧轮次缺 `http_status_error` 按 `0`），`completed` 为六项计数之和；`site_abnormal = suspected_suspended + dns_error + web_unreachable + http_status_error`；`availability = ok / completed`（完成样本包含正常、四类站点异常与 `probe_error`，所有非正常结论均计入分母；`probe_error` 仍单独以计数展示）；`completed` 为 `0` 时 `availability=null`。

历史统计按各轮冻结标准保存的结论直接聚合，不按当前设置重算。分析接口只读，不写数据库与审计，不发起探测。

`GET /api/v1/site-probes/analytics/availability?range=24h&trigger=all&tz_offset_minutes=480`

查询参数：`range` 默认 `24h`，取值 `24h`、`7d`、`30d`；`trigger` 默认 `all`，取值 `all`、`scheduled`、`manual`；`tz_offset_minutes` 可省略（省略时取服务端本地时区偏移），取值整数 `-720` 到 `840`（东八区 `480`），非整数或越界返回 `400`。

窗口为 `generated_at - range` 到 `generated_at`。窗口内符合口径的轮次数不超过 `240` 时逐轮返回（`granularity=run`、`bucket_seconds=0`，每点带 `run_id` 与 `trigger`）；超过 `240` 时按时间桶聚合（`granularity=bucket`），`bucket_seconds` 取 `900`、`3600`、`21600`、`86400` 中满足 `range 秒数 / 240` 的最小标准档，桶边界按 `tz_offset_minutes` 对齐后以 UTC ISO 输出。

桶内 `counts`、`total`、`completed` 为轮次累加，`availability = Σok / Σcompleted`（按站点观测汇总，所有非正常结论包括探测失败均计入分母，不是每轮比率的简单平均）；`run_id` 与 `trigger` 桶模式为空字符串；`run_count` 为桶内轮次数。响应 `200` 为 `SiteProbeAnalyticsResponse`。`range` 或 `trigger` 非法返回 `400` 与字符串 `detail`；`401` 鉴权错误。

`GET /api/v1/site-probes/analytics/runs?range=24h&trigger=all&limit=20&offset=0`

查询参数：`range`、`trigger` 同 `availability`；`limit` 默认 20、范围 1 至 100（超出按边界收敛）；`offset` 默认 0、负数按 0。响应 `200` 为 `SiteProbeAnalyticsRunListResponse`，列出窗口内符合口径的轮次摘要（按 `started_at` 倒序，最新在前），用于分析页轮次列表与选择；`limit`/`offset` 非法语义与既有 `GET /runs` 一致（`limit` 越界收敛、`offset` 负数归零）。`range` 或 `trigger` 非法返回 `400`。

`GET /api/v1/site-probes/analytics/runs/{run_id}/sites`

返回指定分析轮次的站点明细。仅接受符合分析口径的轮次（`status=done`、`lane=batch`、`scope=all`、`retry_of` 为空）；轮次不存在或不符合口径统一返回 `404`（字符串 `detail` 说明轮次不存在或不在分析口径内）。响应 `200` 为 `SiteProbeAnalyticsRunSitesResponse`：`run` 为该轮 `SiteProbeAnalyticsRunItem`，`items` 按 `site_probe_run_items.position` 升序，逐项返回 `host`、`site_id`、`in_sites`、`status`、`verdict`、`ok_standard`、`reasons` 与 `elapsed_ms`；不返回结果中的 DNS/HTTP 阶段明细、代理地址、响应正文等完整字段。单轮站点数上限沿用 2000；`401` 鉴权错误。

#### 读取与保存设置

`GET /api/v1/site-probes/settings`

响应 `200` 为 `SiteProbeSettingsView`。默认值：`schedule_enabled=false`、`schedule_interval_minutes=60`、`egress_mode=direct`、`doh_provider=cloudflare`、`probe_mode=minimal`、`ok_standard=any_http`、`probe_concurrency=32`、`single_probe_concurrency=4`。`next_run_at`：定时关闭为空字符串；开启后若从未有定时轮次或已超过间隔，为当前时间（立即到期）；否则为上次定时轮次开始时间加间隔。`proxy` 返回拨测代理可用状态，不含地址与凭据。旧库升级时一次性把已保存的全局默认 `probe_mode=head` 迁移为 `minimal`，单站覆盖保留，迁移后用户手动选择 `head` 不会被重置；新增 `single_probe_concurrency` 缺省为 `4`。

`PUT /api/v1/site-probes/settings`

请求体 `SiteProbeSettingsUpdate`：

| 字段 | 类型 | 约束与说明 |
| --- | --- | --- |
| `schedule_enabled` | boolean | 定时拨测开关，默认关闭 |
| `schedule_interval_minutes` | integer | 范围 5 至 1440 分钟，默认 60 |
| `egress_mode` | string | `direct` 或 `proxy`；`proxy` 需要当前至少一个启用拨测代理，否则返回 `400` |
| `doh_provider` | string | DoH 主解析器 `cloudflare` 或 `google`；另一个作为备用 |
| `probe_mode` | string | `standard`、`head` 或 `minimal`；默认 `minimal`（仅 HEAD 探测路径，正常非 5xx 响应跳过 DNS 与首页；无响应或无挑战 5xx 时补查 DoH）；`head`/`standard` 为进阶方式，显式启用 DNS 解析与首页探测 |
| `ok_standard` | string | 可选；`any_http`（默认，非 5xx HTTP 响应且未命中停放/投诉特征为正常；无挑战 5xx 判 `http_status_error`）或 `http_200`（仅最终状态码 200 正常，其余判 `http_status_error`）；两者均保留明确挑战响应的按状态码规则；省略时保留当前已保存的标准（首次保存默认 `any_http`），不重置既有选择；只影响之后创建的轮次 |
| `probe_concurrency` | integer | 每轮并发站点数，默认 `32`，范围 `1–200`；可省略并使用默认值 `32`，创建轮次时冻结 |
| `single_probe_concurrency` | integer | 单站手动拨测同时执行上限，默认 `4`，范围 `1–32`；可省略并使用默认值 `4`；保存后立即生效：调大时派发排队项，调小时不打断在途项、后续暂不派发直到在途数低于新上限 |

响应 `200` 为保存后的 `SiteProbeSettingsView`，并重算下一次定时时间。间隔或并发越界返回 `400` 与字符串 `detail`；保存后默认出口为 `proxy` 或存在 `egress_override=proxy` 的单站而没有任何启用拨测代理时返回 `400`；枚举或结构非法返回 `422`；`401` 鉴权错误。

#### 拨测代理配置与连通性测试

`GET /api/v1/site-probes/proxy`

响应 `200` 为 `ProbeProxyConfigResponse`。列表按保存顺序返回，地址已脱敏，不包含代理凭据。

`PUT /api/v1/site-probes/proxy`

请求体 `{"entries": ProbeProxyEntryInput[]}`，整体替换拨测代理列表；最多 50 个条目。已有条目只传 `id` 与 `enabled` 时保留原地址与凭据；传 `url` 时校验并替换地址；新增条目必须带 `url`。地址仅支持 `http://` 或 `https://`，重复地址合并为一条（任一条启用即启用）。当全局设置 `egress_mode=proxy` 或任一站点 `egress_override=proxy` 时，保存结果必须至少保留一个启用条目，否则返回 `400`（不回退直连）。地址脱敏后由响应返回，不写日志、审计与结果。

响应 `200` 为 `ProbeProxyConfigResponse`。条目不存在或重复、缺少新地址、地址格式非法、超过 50 个条目，或当前默认/单站覆盖需要代理却没有启用条目返回 `400`；结构非法返回 `422`；`401` 鉴权错误。保存成功写 `kind=site_probe_proxy_config` 审计，仅记录总数与启用数。

`POST /api/v1/site-probes/proxy/test`

请求体 `{"entries": ProbeProxyEntryInput[], "doh_provider": "cloudflare" | "google"}`；`doh_provider` 可省略，默认 `cloudflare`。最多测试 50 个条目，条目可为未保存的新增地址或已有 `id`。服务端经每个代理向所选 DoH 解析器查询一次 `example.com` 的 A 记录，返回逐条结果；不保存测试结果，不返回代理地址与凭据，单条无效或未知 `id` 只在该条结果中返回失败，不阻塞其他条目。

响应 `200` 为 `ProbeProxyTestResponse`，其中 `checked_at` 为本次测试完成时间；前端显示相对时间与本地时间，测试结果不保存、不代表后续仍可用。空条目列表或超过 50 个条目返回 `400`；结构非法返回 `422`；`401` 鉴权错误。

`GET /api/v1/site-probes/proxy/discover?doh_provider=cloudflare|google&verify_connectivity=false|true`

两个查询参数均可省略，默认 `doh_provider=cloudflare`、`verify_connectivity=false`。

只读发现本机代理候选，服务端不保存结果、不写审计；前端将最近一次发现结果缓存在当前浏览器 localStorage，刷新或重开页面自动恢复。

服务端枚举本机代理客户端进程（mihomo/clash/verge、v2ray/xray、sing-box 等）监听端口与 mihomo 内核进程 `-d`/`-f` 指向的运行时配置（支持 `--flag=value` 与相对 `-f` 以 `-d` 为基准），并在回环控制口可访问时只读 `GET /configs` 核对运行时端口；

控制口 `0.0.0.0`/`[::]`/`:::` 等通配绑定按回环归一，非回环或带路径/凭据的地址不查询，仅命令行声明的控制口同样从候选中排除；只取 HTTP/混合入口（`mixed-port`、`port`、type 为 `http`/`mixed` 的 listeners，保留 listener 名称作为入口短名），忽略 SOCKS 专用端口、控制口与控制管道；

Linux 监听端口读取 `/proc/net/tcp*`，Windows 优先使用原生 Win32 API（`Toolhelp32Snapshot` + `NtQueryInformationProcess` + `GetExtendedTcpTable`）枚举进程、命令行与监听端口，失败时回退 PowerShell/WMI。按来源优先级去重最多 16 个候选，按 PID 顺序稳定枚举。

默认 `verify_connectivity=false` 时不发起 DoH 探测，直接返回本机候选并假设可用（`verified=false`、`skipped=0`、逐项 `elapsed_ms=0`；结果可能包含 SOCKS 监听或客户端内部端口，前端标注“未验证（按可用处理）”）；

`verify_connectivity=true` 时以最多 16 并发（全部候选一次并发）经所选 DoH 解析器查询一次 `example.com` 的 A 记录验证 HTTP 可用性，仅返回可用候选并报告 `verified=true`、`skipped` 与逐项耗时，单次测试超时 3s/5s。

每个候选包含 `url`、`source`、`label`、`group`、`name` 与 `elapsed_ms`：`group` 为代理实例分组名（同名客户端多实例按 PID 升序追加 `实例 1`/`实例 2`；`verge-mihomo.exe` 等内核按配置路径区分 `Clash Verge` 与独立 `mihomo`，GUI 客户端进程标注为 `Clash Verge 客户端`），`name` 为实例内入口短名（如 `crawler-us`、`运行时 API · mixed-port`、`本机监听端口`），`label` 为完整描述；前端按 `group` 与端口分两级下拉展示。

不返回控制口 secret、代理凭据、本机路径或响应正文；不修改拨测代理与设置。仅覆盖当前主机可见进程的代理入口；WSL/容器内的代理或宿主看不到进程的端口转发入口需手动填写。

响应 `200` 为 `ProbeProxyDiscoverResponse`，包含 `candidates`、`discovered`（合并去重后的候选总数）、`skipped`（开启验证时未通过的候选数，否则为 0）、`verified`（本次是否执行 DoH 验证）、`elapsed_ms` 与 `checked_at`（本次扫描完成时间，UTC ISO 字符串）；

结果仅为该时刻快照、后端不保存；前端将最近一次结果缓存在当前浏览器 localStorage（候选、计数、验证状态、扫描时间与是否开启发现验证），刷新或重开页面自动恢复并显示更新时间的相对时间与本地时间，停留期间定时更新相对时间；

再次点击“发现本机代理”重新扫描并覆盖缓存，请求失败保留上次缓存并就地提示；默认按可用返回的候选在前端标注“未验证（按可用处理）”，可添加后手动检查可用性，或开启“发现时用 DoH 验证可用性”重新扫描。`doh_provider` 非法返回 `400`；`401` 鉴权错误。枚举失败或未发现候选时返回空 `candidates` 与零计数，不返回 `502`。

### 邮箱转发与域名邮箱设置

统一前缀 `/api/v1/email-routing`，用于账号级目标邮箱与域名级 Email Routing 设置、catch-all 与按前缀转发规则。设计背景、交互与失败恢复见 [EMAIL_ROUTING_DESIGN.md](EMAIL_ROUTING_DESIGN.md)。除特殊说明外成功返回 `200`；业务校验失败返回 `400` 字符串 `detail`；未知账号 `400`；未知域名或规则 `404`；请求结构错误 `422` 字符串 `detail`；Cloudflare 上游或权限错误 `502` 字符串 `detail`。

#### 公共模型与语义

- `account_email`：账号注册邮箱（小写规范化）。来自配置可选字段 `cf_account_email`；Global API Key 账号缺省回退 `cf_api_email`；Token 账号仅使用显式 `cf_account_email`，不改变 Token 认证与 `email` 认证语义；缺失、格式非法或不是邮箱时为空字符串 `""`，不猜测。JSON、CSV 与 Excel 配置均支持可选 `cf_account_email`（表格列名同名字段，空值忽略）。
- 目标地址验证状态只以 Cloudflare 账号目标地址 API 返回的 `verified` 为准；服务端所有写入（启用、catch-all 启用、创建或修改规则）都会重新读取目标地址并确认已验证，不信任前端传入状态。
- 规则可编辑判定由服务端统一计算：仅 `source` 不是 `wrangler`、匹配器为单个 `literal` 且字段为 `to`、动作为单个 `forward` 的规则 `editable=true`；其余为只读，`read_only_reason` 返回中文原因（Wrangler 管理、非 literal 匹配、Drop/Worker 等非转发或多动作）。规则列表包含只读规则，便于看清实际生效配置。
- 规则收件地址规范化：去除首尾空白并转小写；不含 `@` 时视为本地部分并自动补 `@当前域名`；完整邮箱必须等于当前域名或为其子域名（`@zone` 或 `@*.zone`），且规范化后长度不超过 90 字符；同域名下同一收件地址不允许重复规则（更新时排除自身）。
- 启用或停用 Email Routing 成功后服务端失效该 `(account, zone_id)` 的 DNS 记录缓存；失败不伪造成功，也不跨 API 回滚已写入的部分。

`EmailRoutingAddressItem`：`id: string`、`email: string`、`verified: boolean`、`created: string`、`modified: string`。

`EmailRoutingCatchAll`：`enabled: boolean`、`forward_to: string[]`、`name: string`、`action_type: string`（规则首个动作类型，如 `forward`、`drop`、`worker`；未读取到为空字符串）。

`EmailRoutingRule`：`id: string`、`name: string`、`enabled: boolean`、`matcher_type: string`（首个匹配器类型，如 `literal`、`all`）、`address: string`（literal `to` 收件地址；非 literal 为空字符串）、`action_type: string`（首个动作类型）、`forward_to: string[]`、`source: string`（Cloudflare 返回的来源，如 `wrangler`）、`priority: integer | null`、`editable: boolean`、`read_only_reason: string`。

#### 目标地址

`GET /api/v1/email-routing/addresses?account=<name>&email=<target>`

响应 `EmailRoutingAddressesResponse`：`account: string`、`account_email: string`、`total: integer`、`items: EmailRoutingAddressItem[]`、`target?: EmailRoutingAddressItem | null`。`email` 可选，提供时在 `items` 中精确匹配（忽略大小写）返回 `target`，未匹配为 `null`。账号不存在返回 `400`；读取上游失败返回 `502`。

`POST /api/v1/email-routing/addresses`

请求体 `EmailRoutingAddressBody`：`account: string`、`email: string`。邮箱格式或空值非法返回 `400`。已存在时返回 `found=true`、`created=false`；不存在时创建并触发 Cloudflare 验证邮件，创建后立即回读目标列表：若 Cloudflare 已返回已验证则 `found=true`、`verified=true`、`created=true` 并返回可直接使用的文案；否则 `verified=false` 并提示等待验证。响应 `EmailRoutingAddAddressResponse`：`account`、`email`、`found: boolean`、`verified: boolean`、`created: boolean`、`message`。

#### 域名邮箱状态

`GET /api/v1/email-routing/status?account=<name>&zone=<zone>`

响应 `EmailRoutingStatusResponse`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `account` | string | 账号名 |
| `zone` | string | 规范化域名 |
| `zone_id` | string | Zone ID |
| `zone_status` | string | Cloudflare zone 状态，例如 `active`、`pending` |
| `routing_enabled` | boolean | 邮箱路由是否启用；设置读取失败时为 `false`，以 `settings_error` 区分 |
| `settings_status` | string | Cloudflare 设置对象 `status` 字段归一化文本，缺失为空串 |
| `support_subaddress` | boolean | 是否支持子地址（`support_subaddress`），设置读取失败时为 `false` |
| `settings_error` | string | 读取设置失败原因；成功为空串 |
| `catch_all` | `EmailRoutingCatchAll` | catch-all 规则；读取失败时为空状态 |
| `catch_all_error` | string | 读取 catch-all 失败原因；成功为空串 |
| `required_records` | object[] | 启用所需 MX/SPF/DKIM 记录：`type`、`name`、`content`、`priority` |
| `mx_records` | object[] | 当前 MX 记录：`name`、`content`、`priority` |
| `non_cloudflare_mx` | string[] | 非 Cloudflare MX 内容列表 |
| `records_error` | string | 读取所需记录或 MX 失败原因；成功为空串 |
| `rules` | `EmailRoutingRule[]` | 命名规则列表（不含 catch-all），按 Cloudflare 返回顺序 |
| `rules_error` | string | 读取规则失败原因；成功为空串 |

- 设置、catch-all、规则、所需记录与 MX 分别读取并容错：单项失败只写入对应错误字段并保留其余已读字段，不整体返回 `502`；读取 zone 本身失败仍返回 `502`，未知账号 `400`，未知域名 `404`。

#### 启用与停用

`POST /api/v1/email-routing/complete`

请求体 `EmailRoutingCompleteBody`：`account: string`、`zone: string`、`email: string`。仅当目标邮箱已存在且已验证、zone 状态为 `active` 时才补齐所需 DNS、启用路由并设置 catch-all（沿用既有语义）；目标未添加、未验证或 zone 未激活返回 `400` 且不修改 DNS、MX、路由或规则。响应 `EmailRoutingCompleteResponse`：`account`、`zone`、`email`、`status`、`message`、`records: string[]`。成功后失效记录缓存。

`POST /api/v1/email-routing/disable`

请求体 `EmailRoutingDisableBody`：`account: string`、`zone: string`。读取当前设置：未启用时幂等返回 `changed=false` 且不调用停用接口；已启用时调用停用接口（`DELETE /zones/{zone_id}/email/routing/dns`），成功后失效记录缓存并返回 `changed=true`。响应 `EmailRoutingDisableResponse`：`account`、`zone`、`changed: boolean`、`message`。设置读取失败或停用上游失败返回 `502`；未知账号 `400`，未知域名 `404`。

#### 域名设置与转发

`PUT /api/v1/email-routing/settings`

请求体 `EmailRoutingSettingsBody`：`account: string`、`zone: string`、`support_subaddress: boolean`。仅更新 `support_subaddress`（引擎调用 `PATCH /zones/{zone_id}/email/routing`）；`enabled` 等其他字段忽略，不作为开关，启停只走 `complete` 与 `disable`。响应 `EmailRoutingSettingsResponse`：`account`、`zone`、`enabled: boolean`、`support_subaddress: boolean`、`settings_status: string`。上游失败返回 `502`。

`PUT /api/v1/email-routing/catch-all`

请求体 `EmailRoutingCatchAllBody`：`account: string`、`zone: string`、`enabled: boolean`、`email: string`。`enabled=true` 时必须提供并已验证目标邮箱（服务端重新读取账号目标地址校验，未添加或未验证返回 `400`），调用 `PUT /zones/{zone_id}/email/routing/rules/catch_all` 写入 `forward` 动作与目标；`enabled=false` 时保留云端当前动作（读取现有 catch-all 的 actions 与 name，缺失时回落 `drop`），仅将 `enabled` 置为 `false`。响应 `EmailRoutingCatchAllUpdateResponse`：`account`、`zone`、`catch_all: EmailRoutingCatchAll`、`message: string`。上游失败返回 `502`。

`POST /api/v1/email-routing/rules`

请求体 `EmailRoutingRuleCreateBody`：`account: string`、`zone: string`、`address: string`、`forward_to: string`、`enabled: boolean`（默认 `true`）、`name: string`（默认 `""`，为空时使用 `forward <address> to <forward_to>`）。收件地址按公共规则规范化并校验域名与 90 字符上限；转发目标必须已添加且已验证；同域名下重复收件地址返回 `400`。调用 `POST /zones/{zone_id}/email/routing/rules` 创建 literal `to` + `forward` 单动作规则。响应 `EmailRoutingRuleMutationResponse`：`account`、`zone`、`rule: EmailRoutingRule`、`message: string`。

`PUT /api/v1/email-routing/rules/{rule_id}`

请求体 `EmailRoutingRuleUpdateBody`：`account: string`、`zone: string`、`address?: string | null`、`forward_to?: string | null`、`enabled?: boolean | null`。至少提供一个字段，且规范化后至少一项与当前规则不同，否则返回 `400`。规则不存在返回 `404`；当前规则不可编辑返回 `400` 并在 `detail` 中包含只读原因。收件地址与转发目标按创建规则同样的规则校验（保留原字段不重新校验未修改项以外可校验性；传入字段均校验），重复地址排除自身。引擎先读取当前规则，合并当前 `name`、`priority`、匹配器与动作，再提交完整 `PUT /zones/{zone_id}/email/routing/rules/{rule_id}`。响应 `EmailRoutingRuleMutationResponse`。

`DELETE /api/v1/email-routing/rules/{rule_id}?account=<name>&zone=<zone>`

`account` 与 `zone` 为必填查询参数。按 `zone + rule_id` 在当前规则列表中定位，缺失返回 `404`，不可编辑返回 `400` 并在 `detail` 中包含只读原因；成功后调用 `DELETE /zones/{zone_id}/email/routing/rules/{rule_id}`。响应 `EmailRoutingRuleDeleteResponse`：`account`、`zone`、`id: string`、`deleted: boolean`、`message: string`。

#### 错误与契约约束

| 状态码 | 触发条件 |
| --- | --- |
| `400` | 未知账号、非法邮箱或规则地址、地址不属于当前域名/子域名、超过 90 字符、重复规则地址、转发目标未添加或未验证、无实际变更、规则只读、未知账号、目标未验证或 zone 未激活时启用 |
| `404` | 未知域名、规则不存在或规则已不在列表中 |
| `422` | 请求体结构、类型缺失或非法（`detail` 保持字符串） |
| `502` | Cloudflare 上游、权限或配置读取失败；单项状态读取失败不返回 `502`，写入对应 `*_error` 字段 |

### 契约测试要求

- 邮箱转发与域名邮箱设置覆盖：`cf_account_email` 在 JSON/CSV/Excel 解析（Token 与 Key、Key 回退 `cf_api_email`、非法值忽略、Token 认证字段不变）；
  - `GET addresses` 返回规范化 `account_email`；添加目标创建后回读、Cloudflare 已标记已验证时返回 `verified=true`；`GET status` 新增字段与设置/catch-all/rules/记录单项失败保留其余字段、规则只读判定与原因；
  - `complete` 待验证或未激活返回 `400` 且不写 DNS/MX/路由；`disable` 幂等 `changed=false`、成功失效记录缓存、设置读取失败不误判；`PUT settings` 只传 `support_subaddress` 且忽略 `enabled`；`PUT catch-all` 启用校验已验证目标、停用保留现有动作；
  - 规则创建/更新/删除的地址规范化、域名/90 字符校验、重复拒绝、目标未验证拒绝、只读拒绝、至少一项变更、完整 PUT 合并 `name/priority/matcher`、缺失规则 `404`、`422` 字符串 `detail`；引擎方法与适配层请求路径、方法、负载与分页断言；前端路径检查与浏览器 `email` 验收组覆盖入口、面板、交互、响应式与失败恢复。
- 请求校验覆盖空账号、空域名、超过 50 个、未知账号、参数边界(含 `workers=1/20`、`interval=0/60`、`max_retries=0/10`)与越界值、类型错误 `422` 字符串 `detail`。
- 任务生命周期覆盖：创建后轮询到终态、并发数上限、已有域名跳过与严格模式、重复与无效域名、取消(排队项与进行中项)、取消后继续、重试可重试失败、不可重试失败不被重试、重试前核对已存在域名、任务级预检失败与继续、取消/继续/重试的 `404` 与 `409`。
- 快照不变量覆盖：`total == len(items)`、`processed == created + skipped + failed + cancelled`、`processed + queued + len(in_flight) == total`、`retrying <= len(in_flight)`、`retryable_failed <= failed`。
- 限流回传覆盖：模拟引擎 `[RETRY]` 日志时，对应线程的域名进入 `retrying`，事件含等待秒数与重试序号，最终成功或失败后字段清理正确。
- 前端 API 路径检查覆盖新增接口；浏览器验收用路由拦截覆盖执行中、限流退避、失败重试、取消继续与结果态，不访问真实 Cloudflare。
- 域名删除接口覆盖：空账号/空域名返回 `400`、zone 不存在返回 `404`、删除成功调用引擎并写审计且只从目录快照移除已删除项、并发删除共享一次账号 zone 列表读取、上游异常返回 `502`、请求携带 `zone_id` 与解析结果不一致返回 `409`；前端覆盖二次确认弹窗、最多 4 并发请求与并发槽位/进行中/等待/已移除/失败展示（不显示百分比数值）、部分失败重试、成功行移除与一项完成后并发槽位减少。
- 待迁移域名移除任务覆盖：无账号返回 `400`、账号配置读取失败返回 `502`、`scope=account` 只扫描指定账号及空账号/未知账号/非法范围校验、扫描只收集 `moved` 且绕过目录快照缓存、扫描中 `items` 实时追加与 `account_scans` 账号状态/`zones_total`/`moved_total` 实时更新、账号间扫描并发上限与并行完成顺序、
  - 扫描中事件日志包含开始/发现/完成/失败、账号扫描失败不阻塞其他账号、全部账号失败为 `failed`；
  - 确认目标空/非法/重复/状态冲突校验；删除前复核状态变化与 zone 不存在记 `skipped`、账号最新列表读取失败不删除；失败分类、可重试失败仅重试一次并再次复核、不可重试失败不被重试；扫描/等待确认/删除中取消与重复取消；缓存失效与 `batch_delete` 审计；任务保留淘汰与重启 `404`；快照不变量；
  - 前端路径检查与浏览器验收拦截接口覆盖范围选择（当前账号/全部账号）、扫描中并行槽位/账号扫描明细表/进度日志与实时发现列表、按账号勾选确认、删除进行中、跳过/部分失败重试、刷新恢复、更换范围与 390 无横滚。
- 跨账号域名目录覆盖：无快照与 `needs_sync`、新鲜/过期判定、账号与条目排序、计数与 `revision`、逐条 `synced_at`（整号同步写入、所选刷新只更新目标条目、旧快照回退账号时间、离线导出按条目取值与重启持久化）、配置对账与指纹变化丢弃快照、SQLite 持久化与重启恢复、写库失败不推翻内存成功；
  - 同步触发 `stale_only` 跳过新鲜账号且无候选不创建运行、手动强制刷新、未知账号与空账号 `400`、配置失败 `502`、活动运行幂等单飞、`idle` 快照形状；
  - 设置驱动的账号并发（默认 8）与账号内请求间隔（默认 0.5 秒）、新建运行冻结与 `idle` 生效参数、稳定排队顺序、单账号分页最多 4 并发且共用限速器/按页序/取消停止/失败传播、引擎重试日志映射、取消与重复取消、终态 `done`/`partial`/`failed`/`cancelled` 与全部快照不变量；
  - 失败保留旧快照、写入 `last_error`/`last_attempt_at`、按失败账号列表重试；单账号读取与目录同步共享单飞锁、删除精确移除、批量建域/待迁移移除/任务收敛失效、记录写入不影响目录；
  - 目录 CSV 列与 BOM、过滤、覆盖/缺失/过期响应头、无快照 `409`、文件名时间戳与单账号 CSV `zone_id` 列正确；目录自动拉取设置默认值/持久化/范围校验/动态 TTL/重启恢复、关闭自动拉取时严格手动（`stale_only=true` 不创建运行、缓存过期仍可读、无快照与指纹不匹配 `409`）；
  - 所选域名刷新任务请求校验、单活动任务与保留 20 终态、只更新目标条目并保留账号字段、`revision` 递增与 SQLite 写穿、写库失败 warning、`404`/`1001`/`7003` 失效条目精确移除并记 `removed`（跨账号迁移后仅剩新账号条目，保留账号级 `synced_at`/`last_attempt_at`/`last_error` 并更新 `zone_count`）、
  - 权限 `400`/限流等失败保留旧行、`removed` 快照字段与终态/计数不变量、限流/服务端错误可重试且重试仅重置可重试失败项、取消保留已完成项、共享账号客户端与 4 并发上限、重启 `404`；
  - 前端路径检查与浏览器拦截验收覆盖设置工作台加载失败重试/分类树选中与计数/搜索匹配与无结果清除回焦/仅已修改筛选空态与清除/开关失败回滚与重试/失败项重试不覆盖另一项已保存值/数字校验与即时保存/恢复默认/离开重进无草稿/390 分类选择器且无页面横滚或拉长、严格手动不自动同步与选择器空态提示、
  - 所选刷新弹窗进度/已移除状态与目录行消失/取消/重试/刷新恢复/404 失效与 390 容器横滚、同步面板、缓存展示、增量刷新、分页选择、CSV 导出、跨账号选择器与跨账号删除并发槽位与失败重试。
- 网站拨测覆盖：主机名/URL 规范化与拒绝非法输入、文本与 CSV 批量解析及 2000 条/2MB 上限、来源与单站覆盖、单站健康检查路径覆盖校验/清空/冻结与重试沿用、批量导入返回 `added_hosts`/`existing_hosts`、DoH 主备切换与 RCODE/A/AAAA/CNAME 解析、
  - 正常判定标准（默认 `any_http` 非 5xx HTTP 响应或挑战响应可达，无挑战 5xx 在 `minimal` 补查 DNS 并判 `http_status_error`；严格 `http_200` 仅最终状态码 200 为 `ok`，其余状态码判 `http_status_error` 并写 `probe_path_status_error`；挑战响应按状态码走标准；
  - 停放/投诉特征始终优先 `suspected_suspended`；全局默认 + 单站覆盖解析并冻结到轮次/运行项/结果，重试沿用冻结值；旧库补列默认 `any_http`/`inherit` 且不重算旧历史；旧轮次 `counts_json` 缺键按 0；`http_status_error` 计入连续异常、需要关注、站点 KPI/筛选/导出、历史分析 `site_abnormal` 与可用率分母且不自动重试）、
  - 完整判定矩阵（NXDOMAIN/无记录/解析错误、快速探测路径非 5xx 响应可达、无挑战 5xx 补查 DNS 与 HTTPS→HTTP 回退、首页超时与 5xx 不判失败、停放域名/关键词仅标疑似且不存正文）、
  - 三种探测方式（默认 `minimal` 快速方式仅探测路径头探测，正常非 5xx 响应不请求首页且不读取正文、`dns.status=skipped`，无响应或无挑战 5xx 才补查 DoH；`head` 显式启用首页参考并使用 HEAD/回退 GET 不读正文且 405/501 仍可达；
  - `standard` 显式启用并读取正文前 64KB；HEAD 连接/TLS 错误同协议回退 GET、HEAD 超时不立即回退；`probe_mode`/`probe_path`/`method` 贯穿结果与历史）、
  - 明确反爬/JavaScript 挑战响应（如 `cf-mitigated: challenge` 或正文挑战标记）按可达处理并写原因提示、不执行脚本、不自动重试、不引入浏览器自动化、
  - 并发设置 `probe_concurrency` 默认 32 范围 1–200 校验/持久化/创建轮次冻结/重试沿用与旧轮次按 4 兼容、全局并发上限与取消、全局旧默认 `head` 一次性迁移为 `minimal` 且单站覆盖保留、
  - 出口优先级（单次显式选择 > 单站覆盖 > 全局默认）与代理校验（独立代理表保存与重启恢复、默认/单站覆盖/单次选择需要代理但无启用代理时拒绝保存与发起、当前 `proxy` 模式拒绝清空全部启用项、
  - 代理错误归探测失败、冻结代理快照、响应/历史/审计不泄露代理地址与凭据、代理测试接口逐条成功/失败/超时/无效条目处理、
  - 本机代理发现默认按可用返回候选（`verified=false`、`skipped=0`）与开启 `verify_connectivity=true` 时全部并发经 DoH 筛选（`verified=true`）且不泄露控制口 secret/凭据/路径）、
  - 出口配置直连折叠摘要/展开收起/代理模式或单站覆盖自动展开与发现验证开关、单活动轮次互斥与 `all`/`selected`（含暂停站点）/`hosts` 范围、轮次创建即持久化与逐项落库、
  - 终态写入站点结果与 30 天清理、写库失败转 failed 不伪造历史、取消保留已完成结果与未完成原因、
  - 重试仅 `probe_error`/未完成项并记录 `retry_of`/沿用冻结参数/已删除站点可重试、轮次列表筛选搜索分页与持久化详情、删除站点保留轮次/运行项快照、服务启动将运行中/取消中轮次标 `interrupted` 并标记未完成项、连续非 ok 计数与首次异常时间、
  - 定时调度（默认关闭、间隔 5–1440、无历史立即到期、活动轮次跳过顺延、无启用站点不创建空轮次、代理不可用时跳过而非直连）、探测请求使用常见桌面 Chrome 浏览器 UA 与浏览器风格 Accept/Accept-Language 头、设置/代理/历史持久化与旧库迁移、
  - 前端路径检查与浏览器拦截验收（`probe` 组：三页签/空态/添加与批量导入/筛选排序/列宽与表格卡片切换/站点详情覆盖与健康路径校验及打开网站外链/出口配置发现测试校验保存/默认快速设置与并发校验/运行中取消与刷新恢复/轮次记录筛选搜索详情导出与重试/已中断轮次/CSV 公式防护/响应式；
  - `link` 组：域名页“发送到拨测”三种动作、预览、单次出口与来源标签）。
- 跨账号批量查找覆盖：清单解析（纯文本、URL、通配符、注释、CSV `domain`/`zone` 表头、重复与无效行原因、2MB 与 200 个有效域名上限、空清单）；
  - 预览与创建路由错误码（无有效域名、未知速度、字符串 `422`、无可用账号、404/409）；任务状态机与不变量（按域名汇总命中/未找到/失败/未检查、全部失败判定、命中即停、取消保留已完成域名、继续仅补查未检查账号、账号会话/限速器复用与全局并发上限、事件截断、最近 20 个任务淘汰）；
  - 前端路径检查与浏览器拦截验收（域名管理页入口与旧 `/advanced/find` 重定向、清单解析/预览/无效行、运行中并发槽位与汇总表、命中明细、命中关闭查找弹窗并导航到统一域名详情页、终态清理与活跃保留会话标识、继续查询、取消与进行中禁止关闭、刷新恢复、404 失效与离线提示、390 弹窗与容器内横滚且页面不横滚）。
