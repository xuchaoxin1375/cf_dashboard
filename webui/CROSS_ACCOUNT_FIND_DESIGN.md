## 跨账号查找与批量域名查找设计

本文定义域名管理页（`/zones`）“跨账号查找”的入口迁移与批量域名查找设计。接口字段与错误模型以 [API_CONTRACT.md](API_CONTRACT.md) 的“跨账号查找扫描接口”为正本；进度样式复用 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 的紧凑表格、并发槽位与结构化日志原语；领域边界见 [BACKEND.md](BACKEND.md)。

### 目标与非目标

- **目标**：把原高级页的单域名“跨账号查找”移入域名管理页，保留命中详情（Zone 信息、nameservers、DNS 记录）与进入域名详情页的能力，并支持一次指定多个域名，后台逐个域名扫描全部已配置账号，按域名汇总命中、未找到、读取失败与未检查账号。
- **入口**：域名管理页页头“工具”菜单收纳“跨账号查找”（`data-find-trigger`），打开独立弹窗 `FindDialog`；高级页移除“跨账号查找”分区，`/advanced` 默认进入“配置向导”，旧 `/advanced/find` 路由重定向到 `/zones`。单域名与多域名共用同一清单输入。
- **首期范围**：多行域名清单粘贴或 `.txt`/`.csv` 文件导入、清单解析与去重、无效行提示、批量扫描、按域名汇总、命中明细、命中详情、取消、继续查询剩余账号、正在进行的任务刷新恢复与 `404` 失效提示。扫描范围固定为全部已配置账号；默认“找到第一个就停止”，可切换“扫描全部账号”。
- **非目标**：不基于目录快照离线匹配、不限制/选择部分账号扫描、不提供批量删除/激活/修改 DNS、不持久化扫描任务或事件历史到 SQLite、不新增后台定时扫描、不修改原有单域名扫描接口行为。

### 关键决策

- **入口与形态**：域名管理页页头“工具”菜单项打开独立弹窗，复用现有 modal、`.remove-zones-*` / `.moved-removal-*` 进度与紧凑表格协议。替代方案是嵌入页内可折叠面板、保留高级页旧入口或把低频查找/清理动作直接平铺在页头；弹窗与“移除待迁移”“按清单移除”入口一致，不挤占域名表格空间，且移入“工具”菜单后不增加页头主操作数量，也不保留两处入口。
- **批量扫描由后端任务执行**：新增 `/api/v1/find/batch-scans` 后台扫描任务，域名清单原文由后端解析，避免前端并发创建多个单域名扫描后丢失统一进度与刷新恢复。原 `/api/v1/find/scans` 单域名接口保留，避免破坏既有调用方与回归测试。
- **全账号查询与账号级串行**：参与扫描的账号为任务创建时的全部配置账号顺序；任务使用全局并发工作池，最大并发不超过速度档位的 `account_workers`（且不超过账号数与待检查项数）。每个账号维护独立引擎客户端（updater）与限速器，同一账号的多次查询串行执行并复用限速器，从而保留账号内最小请求间隔与 429 自适应退避；不同账号并行受全局并发上限约束。替代方案是每个域名单独 `build_updater`，会丢失跨域名账号级限速与上下文。
- **命中即停按域名生效**：默认 `stop_on_first=true`；某域名命中一个账号后该域名立即收口为 `done`（`stopped_early=true`、`stop_reason=first_hit`），不再提交其剩余账号查询；已在途的并发查询允许返回但晚到结果不计入该域名。`stop_on_first=false` 时检查该域名的全部账号。命中即停的域名与取消遗留的未检查账号可通过“继续查询剩余”补查；继续后该任务 `stop_on_first` 置为 `false`，沿用同一任务标识与已得结果，只检查未检查账号。
- **控制语义**：不提供暂停、强制停止或取消后续删；`cancel` 只对 `pending`/`running` 生效，进入 `cancelling` 后停止派发新查询并让在途查询在可中断点返回，已完成域名的结果保留，未完成域名记为 `cancelled`。终态为 `done`、`partial`、`failed`、`cancelled`；`continue` 仅对终态且存在未检查账号的任务生效。服务重启后任务与事件驻内存丢失，查询返回 `404`。

### 清单解析规则

- 输入为 UTF-8 文本（可带 BOM），上限 2MB；空文本返回 `400 请提供域名清单`。至少需要 1 个有效域名，否则创建任务返回 `400 清单中没有有效域名`。
- 首个非空 CSV 记录包含 `domain` 或 `zone` 表头列（不区分大小写）时按 CSV 解析，取该列作为域名；否则按纯文本逐行解析。纯文本忽略空行与 `#` 开头注释；CSV 忽略空行，表头以外的其余列忽略。
- 每行域名沿用现有查找规范化：从域名、URL、Markdown 链接或通配符提取 hostname，小写、去除 `www.` 与 `*.`、去除首尾空白与尾点，并校验为合法域名格式；不自动把任意子域名截成根域名。
- 规范化后的域名按小写去重，保留首次出现顺序；重复条目计入 `duplicate_total`。无法解析的行计入 `invalid_total`，原因区分为“缺少域名”与“域名格式无效”，明细最多返回前 `200` 条（`line`、`raw`、`reason`）。
- 有效且去重后的域名最多 `200` 个；超出返回 `400 域名数量超出上限（最多 200 个）`。有效域名预览最多返回前 `200` 个。

### 任务与快照模型

```mermaid
flowchart LR
    P["pending<br>排队/待开始"] --> R["running<br>按域名检查账号"]
    R --> C["cancelling<br>取消中"]
    C --> X["cancelled<br>已取消"]
    R --> D["done / partial / failed<br>终态"]
    X -->|"continue 未检查账号"| P
    D -->|"continue 未检查账号"| P
```

```mermaid
sequenceDiagram
    participant U as FindDialog
    participant A as FastAPI /api/v1/find
    participant M as FindBatchManager
    participant E as 账号客户端（按账号复用限速器）
    U->>A: POST /find/domains-preview（清单原文）
    A-->>U: 有效/重复/无效统计与预览
    U->>A: POST /find/batch-scans（清单原文、speed、max_retries、stop_on_first）
    A->>M: 解析清单并创建 fb-* 任务
    M->>E: 全账号查询；单账号串行、全局并发不超过 account_workers
    U->>A: 每 1s GET /find/batch-scans/{id}
    M-->>U: 快照：域名维度状态/命中/失败/未检查、进度与事件
    U->>A: POST cancel（活跃时）或 continue（终态有未检查账号）
```

- **任务状态**：`pending` → `running` → 终态；取消时 `running` → `cancelling` → `cancelled`。`idle` 不适用于扫描任务，不存在时返回 `404`。活动状态由前端每 `1000ms` 轮询，终态停止轮询。
- **域名维度状态**：`pending`（未开始）、`running`（检查中）、`done`（完成或命中即停提前完成）、`partial`（至少一个账号读取失败且不是全部失败）、`failed`（该域名账号全部读取失败）、`cancelled`（取消时未完成或未开始）。域名快照字段：`index`（输入顺序，从 0 起）、`domain`、`status`、`stopped_early`、`stop_reason`、`total`（账号数）、`checked`、`unchecked`、`hits`、`misses`、`failed`、`results`、`errors`、`missed_accounts`、`unchecked_accounts`、`in_flight`（账号名）、`started_at`、`finished_at`、`elapsed_ms`、`complete`。
- **任务快照字段**：`scan_id`（`fb-0001` 递增）、`status`、`stop_on_first`、`stopped_early`（任意域名提前停止）、`stop_reason`（`cancelled`/`first_hit`/空）、`domains_total`、`domains_completed`、`accounts_total`、`total`（域名数 × 账号数）、`checked`、`unchecked`、`hits`、`misses`、`failed`、`domains`、`events`（最多最近 400 条，含 `domain`、`account`、`level`、`message`、`ts`）、`in_flight`（`domain` 与 `account` 对象列表）、`duplicate_total`、`invalid_total`、`params`（`speed`、`account_workers`、`request_interval`、`max_retries`）、`can_cancel`、`can_continue`、`started_at`、`finished_at`、`elapsed_ms`、`complete`。
- **状态与计数判定**：任务终态 `failed` 当且仅当全部 `(域名, 账号)` 检查均为读取失败（`failed >= total`）；存在至少一个读取失败且未达到全部失败为 `partial`；其余非取消终态为 `done`。`domains_completed` 为处于 `done`/`partial`/`failed`/`cancelled` 的域名数；`stopped_early` 任意域名为真即真。`can_cancel = status in {pending, running}`，`can_continue = status 为终态且 unchecked > 0`。
- **不变量**：域名维度 `checked == hits + misses + failed`、`hits == len(results)`、`misses == len(missed_accounts)`、`failed == len(errors)`、`unchecked == total - checked`、`unchecked_accounts` 与未检查账号集合一致、`in_flight` 为未检查账号子集；任务级 `total == domains_total * accounts_total`、`checked == sum(domain.checked)`、`hits/misses/failed` 为各域名之和、`unchecked == total - checked`、`len(in_flight) <= params.account_workers`、`complete` 仅在全部检查完成且无提前停止的 `done/partial/failed` 状态为真。`domains` 始终按输入顺序返回，`error` 文本截断至 `500` 字符。

### 界面设计

#### 入口与弹窗结构

- `ZonesPage` 页头“工具”菜单（`ZonesToolsMenu`，触发器 `data-zones-tools-trigger`）提供“跨账号查找”菜单项（`data-find-trigger`）以打开 `FindDialog`；`FindDialog` 记录任务标识到 `sessionStorage` 的 `cf-find-batch-scan`，页面刷新后自动恢复弹窗与活动轮询；活跃任务保留标识，终态打开域名详情或关闭弹窗后清理标识；`404` 时保留最后可见快照、清理标识并提示重新查找。
- 弹窗使用现有 modal 三段式：固定头部标题/说明与关闭按钮，正文独立滚动，固定底栏操作。进行中禁止关闭（Esc、遮罩、关闭按钮给出提示），终态自动聚焦关闭/继续按钮。
- 设置阶段：域名清单 `textarea`（自动聚焦）、`.txt`/`.csv` 文件选择、`解析清单` 按钮与解析结果摘要（有效、重复、无效数量及无效行折叠明细）、命中即停复选框（默认勾选，持久化到 `cf-find-stop-on-first`）、运行参数与全部账号数量说明。点击底栏“开始查找”时若当前清单尚未解析，先调用预览解析；无有效域名则只展示错误与解析结果，不创建任务。存在有效域名时提交 `text` 原文，扫描参数取当前运行参数的 `speed` 与 `maxRetries`。
- 任务阶段：摘要区展示状态标题、真实域名完成进度（`domains_completed / domains_total`）、进度条、并发槽位（`params.account_workers`，活跃槽位取 `in_flight` 的 `domain/account`）、已检查项数、命中/未找到/失败计数与已用时；下方展示域名汇总紧凑表与命中明细紧凑表。
- 域名汇总表列：序号、域名、状态、已检查 x/y、命中/未找到/失败计数、说明（提前停止/未检查/读取失败概览）。命中明细表列：序号、域名、账号、Zone 状态、Zone ID、耗时、操作；命中行可单击、点击域名按钮、键盘 Enter 或操作列“管理 DNS”关闭查找弹窗并导航到统一可编辑域名详情页（`ZoneDetailPage`，路由 `/zones/:account/:zone`，展示 Zone 信息与 DNS 记录，复用记录分档加载与缓存）。移除只读 `FindDetailDialog`，不再保留“打开工作台”入口；进入详情页时同步顶栏账号与域名。
- 结果区下方展示结构化查找日志（复用 `ProgressLog`/`EventRows`，扩展显示域名标签）、失败账号摘要（展开查看各域名失败账号与原因）及未检查账号/域名摘要。终态底栏根据状态提供“继续查询剩余”（`can_continue`）、“重新查找”与关闭；活跃状态提供“取消查找”，取消中禁用重复取消。
- 空态与失败恢复：无可用账号时禁用开始并提示检查账号配置；解析无有效域名时展示无效原因；读取失败账号不等同于未找到，域名状态与汇总文案明确区分；任务记录 `404` 时提示服务可能已重启并保留最后进度供核对；网络错误保留表单与重试入口。

#### 响应式与可访问性

- 弹窗宽度 `min(920px, 100%)`，正文使用 `minmax(0, 1fr)` 约束；表格在自身容器内限高滚动与横向滚动，390px 下弹窗与正文不出现页面级横滚，底栏按钮可换行。
- 交互控件具备可见焦点与键盘操作；复选框、文件选择、取消/继续/重试均带忙态与禁用原因；错误与状态使用文字与颜色共同表达；动效沿用全局 `prefers-reduced-motion` 关闭规则。

### 后端模块与验证

- `webui/backend/services/find_batch.py`：清单解析与预览模型、批量任务模型与状态机、`AccountZoneSession`（按账号复用 updater/限速器）、逐账号执行器与 `FindBatchManager`（最多同时 2 个活动批任务、保留最近 20 个终态任务、`shutdown` 取消并释放线程池）。
- `webui/backend/routers/find.py`：保留既有单域名扫描路由，新增 `POST /api/v1/find/domains-preview`、`POST /api/v1/find/batch-scans`、`GET /api/v1/find/batch-scans/{scan_id}`、`POST .../cancel`、`POST .../continue`。
- `webui/backend/deps.py`：`get_find_batch_manager` 单例与测试重置入口；`reset_find_manager` 同时释放批量任务管理器。
- `tests/test_find_batch_scan.py`：覆盖清单解析（纯文本、URL、通配符、注释、CSV `domain`/`zone` 表头、重复、无效行、200 上限、2MB、空清单）、任务进度与不变量（混合命中/未找到/失败、全部失败、按域名命中即停、取消、继续仅补查未检查账号、账号限速器复用与并发上限、事件与日志截断、终态与淘汰）、路由契约（预览与创建错误码、404、409、422 字符串 `detail`、单域名旧接口回归）。
- 前端：`src/components/FindDialog.tsx`、`src/components/FindResultTables.tsx`、`src/shared/findScan.ts`、`src/api/hooks/find.ts`、`src/pages/ZonesPage.tsx`、`src/pages/ZoneDetailPage.tsx`、`src/app/AppRoutes.tsx`；移除只读 `FindDetailDialog`、`FindPanel` 与高级页 `find` 分区，`/advanced/find` 重定向 `/zones`；更新前端路径检查与 `browser_accept.py` 验证入口迁移、批量清单与解析、扫描进度/槽位/汇总表/命中明细、命中导航到统一详情页与标识清理、继续查询、取消、刷新恢复、`404`/离线错误与 390 响应式。
