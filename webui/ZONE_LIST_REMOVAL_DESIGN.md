## 按清单批量移除域名设计

本文定义域名管理页按清单批量移除 Cloudflare zone（域名）的功能设计。接口字段、响应与错误码以 [API_CONTRACT.md](API_CONTRACT.md) 为正本，模块职责以 [BACKEND.md](BACKEND.md) 为准；弹窗进度、并发槽位、编号表格、日志与验收沿用 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 的参考实现。

### 目标与非目标

- **目标**：在域名管理页提供“按清单移除”入口。用户上传或粘贴域名清单，选择账号范围，后台任务 fresh 读取账号 zone 列表并匹配清单中的域名；预览确认后逐项删除匹配到的 zone。清单支持可选 `account` 列；匹配结果以外的清单条目作为未匹配项说明，不参与删除。
- **语义边界**：清单内的域名是**删除目标**，与项目现有白名单“限定任务只处理清单中域名”的语义一致；不是保留名单，不执行“移除清单之外的域名”。
- **非目标**：不提供反向保留删除；不支持按清单批量删除 DNS 记录、批量激活或批改 zone；不修改注册商 NS；不提供删除前备份、跨项回滚、定时清理或跨重启任务持久化；不修改现有“移除域名”“移除待迁移”和高级页白名单附件的既有行为。
- **不可恢复**：删除会同时移除 Cloudflare zone 的 DNS 记录与配置，删除前必须经过扫描预览、显式勾选并点击移除按钮。

### 关键决策

- **入口与形态**：域名管理页页头“工具”菜单在“移除待迁移”旁提供“按清单移除”项（`data-list-removal-trigger`），打开独立弹窗 `ListRemovalDialog`；执行形态与“移除待迁移”相同，为后端异步任务（`pending → scanning → awaiting_confirm → deleting`），提供真实扫描进度、逐项状态、取消、可重试失败项重试与刷新恢复。替代方案是复用现有“移除域名”弹窗或域名详情页的记录级批量任务，两者都无法同时满足跨账号 fresh 匹配、任意状态删除、可选清单 `account` 列、统一审计与进度展示，因此不采用。
- **清单解析与提交拆两步**：`POST /api/v1/zones/list-removal-preview` 解析并返回统计与预览，供弹窗在扫描前展示有效数量、重复、无效行与样例；`POST /api/v1/zones/list-removal-tasks` 再接收原文创建任务。两份请求都按原文重新解析，服务端不信任前端提交的解析结果，也不落盘临时文件。文件由浏览器按 UTF-8 读取为文本（上限 2MB），与粘贴文本走同一 JSON/原文通道。
- **账号范围与可选 account 列**：创建任务时选择当前账号或全部账号（同“移除待迁移”：未选账号时当前账号禁用并默认全部账号）。清单每行可附带账号：`account` 为空表示对该次所选范围内的所有账号生效；非空表示只对该账号生效。账号名去除首尾空白后按配置账号名忽略大小写匹配并归一到配置显示名；未配置账号、范围外账号与无法确认的条目进入未匹配说明。
- **后端领域复用**：扩展 `webui/backend/zone_removals/` 为通用域名移除领域包：保留 `MovedRemovalTask`、`MovedRemovalManager` 与 `/api/v1/zones/moved-removal-tasks` 的既有模型和行为不变；抽取共享移除状态机/执行辅助（确认、删除队列、逐项状态、重试、取消、事件、计数、快照），新增 `ListRemovalTask`、清单解析器、`ListRemovalManager`（任务标识前缀 `zl-`）与 `/api/v1/zones/list-removal-tasks` 路由。二者共用 `gateway.py` 的 fresh 列表读取、删除、错误分类与限速客户端，扫描与删除并发参数沿用固定值。
- **双任务隔离**：按清单移除与待迁移移除各自最多执行 1 个活动任务、各保留最近 20 个任务；两个任务类型可以同时存在，但删除同一账号的域名前都会重新读取最新 zone 列表并按 `zone_id` 复核，已不存在的项记为跳过，不重复删除。
- **控制语义**：与“移除待迁移”一致，不提供暂停、强制停止或取消后续删；取消停止后续派发并收敛为 `cancelled`，已移除项不回滚，未执行项不提供一键续删，需要重新提交清单与范围创建新任务。可重试失败项通过 `retry` 只重试 `retryable=true` 项并在删除前重新复核。等待确认阶段可通过“更换清单/范围”取消当前任务并返回输入步骤，原清单需重新提供（不把清单原文写入浏览器存储）。
- **接口与交互文案**：界面统一使用“按清单移除”“域名清单”，在输入区与确认区说明“清单中的域名是删除目标”，避免把“白名单”误解为保留名单。

### 清单解析规则

- **输入上限**：文本 UTF-8 字节数不超过 2MB（含 BOM 容错），超出返回 `400 清单内容过大（上限 2MB）`；空文本返回 `400 请提供域名清单`。至少需要 1 条有效域名，否则创建任务返回 `400 清单中没有有效域名`。
- **纯文本格式**：每行一个域名、URL 或 Markdown 链接；空行与 `#` 开头注释忽略；沿用白名单解析规则提取 hostname，去除 `www.` 与 `*.`，规范化小写，按根/完整 hostname 匹配 zone 名；无法解析的行记为无效行。
- **CSV 格式**：首个非空行经 CSV 解析后包含 `zone` 列（不区分大小写）即按 CSV 处理；`zone` 必填，`account` 可选，其余列忽略。数据行中 `zone` 为空且整行为空时忽略，其余无效值记为无效行。
- **规范化与去重**：有效条目规范为 `{account, zone}`；`account` 去首尾空白，空字符串表示不限定账号；按 `(account.lower(), zone)` 去重，保留首次出现，重复条数计入 `duplicate_total`。
- **无效明细**：无法解析的行不进入条目集合，按 `{line, raw, reason}` 返回前 200 条，`line` 为从 1 开始的文本行号（CSV 中表头为第 1 行，数据记录依次递增），`raw` 为原始行文本截断，`reason` 为“域名格式无效”或“缺少域名”。`invalid_total` 为完整计数。

### 匹配与未匹配规则

- 扫描阶段按 `scope` 确定纳入账号；对每个账号 fresh 读取全部 zone（任何状态都可匹配），使用独立客户端与账号级限速器，最多 4 个账号并发。每个账号先按规范化域名建立索引，再遍历适用于该账号的有效条目：`account` 为空或等于该账号的条目都参与匹配。
- 同一账号内按 `zone.name` 忽略大小写匹配，匹配到多个同名 zone 时按各自 `zone_id` 分别成为条目；按 `(account, zone_id)` 去重，新增条目在任务锁内追加并分配连续 `index`，界面序号为 `index + 1`，发现顺序由并发完成时机决定且跨阶段稳定。
- 匹配到的 zone 不限制状态，条目记录扫描时的 `zone_status`；`account_scans[].matched_total` 记录该账号匹配数，`total` 为匹配到的 zone 总数。
- **未匹配原因**：扫描结束后统一结算未匹配条目，返回 `unmatched_entries`（前 200 条）与 `unmatched_entries_total`：

| `reason` | 含义 |
| --- | --- |
| `unknown_account` | 清单指定的账号不在当前配置中 |
| `out_of_scope` | 清单指定的账号已配置但不在本次所选账号范围内 |
| `not_found` | 所选范围内没有同名 zone，且相关账号读取成功 |
| `account_unverified` | 相关账号读取失败，无法确认该条目是否存在 |

- `account` 为空的条目只要在任一适用账号匹配成功即不算未匹配；若适用账号部分读取失败且未匹配成功，记为 `account_unverified`。账号读取失败同时进入 `account_errors` 与对应 `account_scans[].status=error`，不阻塞其它账号。
- 扫描结束无匹配项且无账号失败时任务终态为 `done`（界面给出空态与未匹配原因）；有账号失败且无匹配项为 `partial`；全部账号失败为 `failed`。

### 任务状态模型

```mermaid
flowchart LR
    P["pending<br>排队"] --> S["scanning<br>匹配清单"]
    S --> A["awaiting_confirm<br>等待勾选确认"]
    S --> D["done / partial / failed"]
    A --> R["deleting<br>复核并删除"]
    A --> X["cancelled<br>取消"]
    R --> C["cancelling<br>取消中"]
    C --> X
    R --> T["done / partial / failed"]
    T -->|"retry 可重试失败项"| R
```

- **活跃状态**：`pending`、`scanning`、`deleting`、`cancelling` 前进度弹窗每 `1000ms` 轮询；`awaiting_confirm` 停止自动轮询，确认后恢复；终态为 `done`、`partial`、`failed`、`cancelled`。
- **逐项状态**：`available`（扫描匹配、待确认）、`queued`、`in_flight`、`retrying`、`removed`、`skipped`、`error`、`cancelled`，含义与待迁移移除一致。
- **终态判定**：未取消且无失败项且无账号扫描失败为 `done`；存在删除失败或账号扫描失败且至少有 `removed` 或 `skipped` 项为 `partial`；其余失败场景为 `failed`；取消收敛为 `cancelled`。

```mermaid
sequenceDiagram
    participant U as 弹窗
    participant A as FastAPI
    participant M as ListRemovalManager
    participant E as 账号客户端
    U->>A: POST list-removal-preview（清单原文）
    A-->>U: 有效/重复/无效统计与预览
    U->>A: POST list-removal-tasks（scope/account/text）
    A->>M: 创建 zl 任务，解析并冻结条目
    M->>E: 4 账号并行 fresh 读取 zone
    E-->>M: 账号 zone 列表
    M-->>U: 快照：扫描中实时匹配项与未匹配统计
    U->>A: POST confirm（account + zone_id 目标）
    M->>E: 账号串行、账号内并发 4 复核并删除
    E-->>M: 删除结果 / 限流重试
    M-->>U: 快照：逐项状态、计数与事件
```

### 接口与快照

- `POST /api/v1/zones/list-removal-preview`：请求体为原始清单文本字节（UTF-8/UTF-8-SIG，上限 2MB，类似 `resume-preview`）；响应 `ListRemovalPreviewResponse`，含 `entries_total`、`account_entries_total`、`duplicate_total`、`invalid_total`、`invalid_items[≤200]`、`preview_items[≤200]`。解析失败错误为 `400`，鉴权错误为 `401`。
- `POST /api/v1/zones/list-removal-tasks`：JSON 请求模型 `ListRemovalTaskCreate`：`scope`（`account` / `all`，默认 `all`）、`account`（`scope=account` 时必填且需存在）、`text`（清单原文）。响应 `ListRemovalSnapshot`；空清单、无有效域名、缺账号、未知账号、无可用账号返回 `400`，配置或引擎初始化失败按应用约定返回 `502`。
- `GET /api/v1/zones/list-removal-tasks/{task_id}`：读取任务快照；不存在、已淘汰或服务重启返回 `404`，`detail` 为 `按清单移除任务不存在: {task_id}`。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/confirm`：请求体 `{targets: [{account, zone_id}]}`；只接受本任务 `available` 项，未选项转 `skipped`（`未选择，不删除`），重复目标去重，空目标或不在列表返回 `400`，非 `awaiting_confirm` 返回 `409`，任务不存在返回 `404`。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/cancel`：无请求体；语义与待迁移移除相同（`awaiting_confirm` 直接 `cancelled`；其它活跃状态进入 `cancelling` 后收敛），终态返回 `409`，重复取消幂等。
- `POST /api/v1/zones/list-removal-tasks/{task_id}/retry`：无请求体；只重试 `status=error` 且 `retryable=true` 的项，删除前重新复核；无可用重试项或状态不允许返回 `409`。

`ListRemovalSnapshot` 字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `task_id` | string | 任务标识，例如 `zl-0001` |
| `status` | enum | 上述任务状态 |
| `scope` | enum | `account` / `all` |
| `account` | string | `scope=account` 时的目标账号名，否则空字符串 |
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
| `items` | object[] | 逐项状态，字段与待迁移移除项一致（`index`、`account`、`zone`、`zone_id`、`zone_status`、`status`、`message`、`retryable`、`error_kind`、`attempts`、`retry_delay`、`retry_until`、`retry_kind`、`started_at`、`finished_at`、`elapsed_ms`） |
| `account_scans` | object[] | 账号扫描：`{account, status, zones_total, matched_total, error, started_at, finished_at, elapsed_ms}` |
| `account_errors` | object[] | 扫描失败账号 `{account, error}` |
| `events` | object[] | 结构化事件 `{ts, level, account, zone, message}`，最多最近 400 条 |
| `error`、`started_at`、`finished_at`、`elapsed_ms`、`run_seq` | 同待迁移移除 | 任务级错误、时间与轮次 |

快照不变量：`total == len(items)`；`processed == removed + skipped + failed + cancelled`；`processed + queued + len(in_flight) + available == total`（`awaiting_confirm` 时 `available == total`）；`retryable_failed <= failed`；`retrying <= len(in_flight)`；`unmatched_entries_total == len(unmatched_entries)`（未超过 200 条时）。

### 执行语义

- **删除前复核**：删除阶段按账号串行，账号内最多 4 个并发；每个有选中目标的账号重新创建客户端并读取最新 zone 列表，按 `zone_id` 查找。列表读取失败时该账号所有 `queued` 项记为 `error`（`读取账号域名失败: ...`，可重试性按错误分类）；`zone_id` 不存在记为 `skipped`（`zone 已不在账号中，未执行删除`）；存在但规范化名称与条目不一致记为 `skipped`（`域名信息已变化，未执行删除`）；复核通过后调用 `delete_zone(zone_id)`，不限制 zone 状态。
- **限速与失败分类**：复用共享网关的固定并发、间隔、重试与 `[RETRY]` 日志到 `retrying` 字段映射；限流、服务端临时错误、网络错误标记 `retryable=true`，其余为 `manual` 不可重试。单项失败不中断整批。
- **缓存与审计**：账号内存在 `removed` 项时在账号处理完成后失效该账号目录快照（内存与 SQLite）；任务进入删除阶段后的终态，对每个有选中或重试目标的账号写 `audit_log`，`kind=batch_delete`，`detail` 含 `list_removals`、`task={task_id}`、`run={run_seq}` 与 `removed/skipped/failed/cancelled` 计数。审计失败不影响任务结果。
- **内存与淘汰**：进程内同时最多执行 1 个按清单移除任务，保留最近 20 个任务；超过上限时优先淘汰最早进入终态的任务，活跃与 `awaiting_confirm` 任务不淘汰；服务重启后任务返回 `404`。

### 前端交互

- **入口**：`ZonesPage` 页头“工具”菜单的“按清单移除”菜单项（`data-list-removal-trigger`）打开 `ListRemovalDialog`；弹窗宽度收敛为 `min(720px, 100%)`，复用 `.remove-zones-*` 与 `.moved-removal-*` 的标头、警示、范围单选、并发槽位、紧凑表格与日志样式，不新增近似表格或私有单元格样式。
- **输入步骤**：包含不可恢复警示、账号范围单选与清单输入区。清单输入区提供多行文本框“粘贴域名清单”与文件选择按钮（`.txt` / `.csv`，上限 2MB），选择文件后将其文本填入文本框并调用 `list-removal-preview`；显示解析结果“有效 N 条 / 重复 M / 无效 K”与无效行、样例折叠预览。解析无效或为空时禁用“扫描匹配域名”；范围缺少当前账号时按规则禁用当前账号并默认全部账号。
- **扫描阶段**：显示阶段标题“正在按清单匹配账号域名”、并发徽标“并发 4”、并发槽位、账号进度条“已扫描 x/y 个账号”、匹配总数、未匹配（结构原因或完成后的完整计数）、扫描中账号数与已用时间；账号扫描明细紧凑表列为序号、账号、状态、Zone 总数、匹配数、说明；实时匹配表沿用序号、域名、账号、Zone ID、状态列；显示结构化扫描进度日志；扫描完成后展示未匹配明细折叠表（账号、清单域名、原因）。无匹配时给出明确空态。
- **确认阶段**：默认全选 `available` 项，显示“已选 N / 总数”、按账号快速勾选（含半选态）、全选/清除选择，列出未匹配条目与账号失败提示；表格列为序号、选择、域名、账号、Zone ID、状态。提供“更换清单/范围”（取消等待确认任务并回到输入步骤，清空已解析内容）与底部“移除所选 N 个域名”，未选择时禁用。
- **删除与结果阶段**：显示并发槽位、进行中/等待/跳过/已移除/失败计数、当前账号与删除进度日志；表格列为序号、域名、账号、Zone ID、状态、说明，活跃行高亮，失败项显示原因；终态显示结果摘要与“重试失败项（N）”，并刷新受影响账号的域名列表缓存。取消中保持“正在取消，等待进行中的请求返回…”，不提前显示为已取消。
- **恢复与失效**：任务标识写入 `sessionStorage`（`cf-list-removal-task`），刷新或重开后自动恢复弹窗与轮询；任务 `404` 时清空标识，保留最后快照并提示重新选择清单与范围。任务活跃期间禁用关闭；等待确认时关闭弹窗会请求取消任务并清理标识；确认阶段切换输入清空任务标识，清理悬空任务。
- **可访问与动效**：复用弹窗焦点管理与 `prefers-reduced-motion` 规则；关键状态使用图标、文字与颜色；表格在容器内限高滚动，窄屏仅表格容器横向滚动、页面不横向滚动。

### 失败与恢复

- 清单解析失败、参数错误或账号校验失败在创建前返回 `400`，弹窗就地展示错误并保留输入；不会创建空任务。
- 账号读取失败记录到 `account_errors` 与事件，其它账号继续；结果页提示“结果可能不完整”，未匹配条目按 `account_unverified` 说明，不伪装为不存在。
- 删除前复核发现 zone 已不存在或信息变化记为 `skipped`；限流/网络/服务端错误按可重试项保留并支持重试，重试前重新复核。
- 取消后已移除项不回滚；任务失效（`404`）后保留最后状态供核对，重新提交会创建新任务并重新编号；不提供跨重启恢复或伪造完成状态。

### 验证与验收

- **后端单测**：新增 `tests/test_zone_list_removal_tasks.py`，覆盖纯文本/CSV 解析（URL、注释、去重、无效行号、2MB、空/无有效）、预览与创建错误码、跨账号匹配与 `account` 列限制、同名跨账号匹配、未匹配四类原因、账号扫描失败与全失败、确认/删除前 `zone_id` 与名称复核、任意状态删除、限流重试与取消、快照不变量、审计与缓存失效、管理器保留与淘汰；保留 `tests/test_zone_removal_tasks.py` 作为旧任务回归。
- **契约与路径**：更新 `tests/test_webui_api_paths.py` 路径检查与 `API_CONTRACT.md`；同步更新 `FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`BACKEND.md`、`webui/README.md`、`webui/frontend/README.md` 及文档地图。
- **浏览器验收**：在 `webui/frontend/tests/browser_accept.py` 通过 `/api/v1` 路由拦截走查：入口打开、解析预览与无效提示、范围选择、扫描并发槽位/账号明细/实时匹配/未匹配、默认全选与按账号勾选、确认删除与失败重试、取消等待确认、刷新恢复、服务重启 `404` 失效、窄屏容器内横滚且页面不横滚；不向真实 Cloudflare 账号提交写入。
- **完成门禁**：运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；涉及后端与前端构建后按项目约定重启常驻实例并只读复核健康接口、改动接口与页面；未在真实账号写入验证时在交付说明中明确标注。
