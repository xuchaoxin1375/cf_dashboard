## site-probe-single-channel 单站手动拨测独立通道与主机级隔离

### 状态

- 状态：VERIFIED（自动化门禁、真实实例只读走查与用户界面验收均已通过）
- 日期：2026-12-28
- 风险/等级：T2 / L2；理由与影响面：改动后端 `SiteProbeManager` 并发状态归属、运行态总览接口契约、运行记录新增通道字段、设置新增字段及前端实时状态与按钮可用性；不修改站点/结果/历史的数据语义、不触碰 Cloudflare 配置与账号。
- 采用方式：轻量规格；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：把“同一时间只允许一个活动轮次”的全局互斥缩小为主机级互斥；单站手动拨测拥有独立可配置容量，任何未被占用/未拨测的域名都不应被其他域名或批量轮次的拨测阻塞。
- 用户/角色：在站点清单中随时对单个域名做立即复测的运维用户；同时可能正在运行批量、定时或其他单站拨测。
- 成功结果：
  - 批量轮次运行中，本轮未处于等待/正在拨测的站点仍可点击“立即拨测”，详情弹窗同步可用；只有该域名正在等待/拨测（批量或单站）时按钮禁用并提示“该站点正在拨测中”。
  - 不同域名的单站手动拨测受可配置的 `single_probe_concurrency`（默认 `4`、范围 `1–32`）限制并发；超过上限的请求进入 FIFO 队列，行内显示“等待拨测中”，有空位后转“正在拨测”。修改设置后，调大立即派发排队项，调小不打断在途项。
  - 单目标手动请求（`selected` 1 站点、`hosts` 1 主机及最终只有 1 个目标的重试）进入 `single` 通道，不占用批量轮次槽位；`all`、多目标批量与定时轮次保持 `batch` 通道。
  - 批量轮次仍保持单活动、原有运行面板、取消/重试与冻结参数语义；批量发起仅当目标主机与活动单站占用主机有交集时返回 `409` 并提示，不重叠时允许与单站并行；定时轮次遇主机重叠不推进到期时间，下个 1 秒 tick 自动重试。
  - `all` 批量轮次创建时把未拨测站点排在已拨测站点之前（各自保持原清单顺序），让未拨测站点优先占用批量并发槽位。
  - 单站轮次仍落库并写站点历史、拨测记录，支持取消 API 与重启中断恢复；页面不显示单站实质反馈的行内/运行面板与开始通知，错误短暂提示；不提供单站行内取消按钮。

### 范围

- 包含：后端 `lane=batch|single` 双通道执行与主机占用集合、单站并发可配置调度/排队、批量 `all` 未拨测优先排序、总览返回 `active_single_runs`、运行记录 `lane` 增量迁移与快照字段、设置 `single_probe_concurrency` 持久化/校验、调度器主机冲突重试、前端合并双通道行内状态与主机级按钮禁用、批量发起主机重叠检查、设置界面与摘要、契约/单元/浏览器测试与文档同步。
- 不包含：不引入多 worker、分布式队列或跨进程锁；不允许多个活动批量轮次并行；不提供单站暂停/继续/强制停止或行内取消按钮（保留现有取消 API）；不改变批量轮次内部并发 `probe_concurrency`、DoH/探测方式/出口/冻结参数语义；不改变 CSV 字段与导出文件名；不新增通用任务中心或历史清理策略。
- 后续阶段：若后续需要多批量并行、单站优先级/权重、单站独立间隔或队列上限策略，另行设计；单站设置上限若需调整以实际代理/网络承压数据为触发条件。
- 支持范围：沿用既有单机单进程 WebUI、SQLite 与浏览器支持范围；旧数据库启动自动迁移。

### 约束与正确结果依据（Oracle）

- 用户确认方向（2026-12-28 会话）：单站手动拨测与批量轮次解耦，批量进行中可发起其他域名单站测试；按主机级隔离，未被占用的域名不受其他拨测影响；单站并发做成可配置设置项；批量 `all` 未拨测优先；单站不提供行内取消；保留单站历史与拨测记录。
- 状态/权限/数据不变量：
  - **通道判定**：`POST /api/v1/site-probes/runs` 中 `trigger=manual` 且 `scope=selected` 有效去重 `site_ids` 仅 1 个，或 `scope=hosts` 规范化去重后仅 1 个主机，进入 `single`；`scope=all`（即使仅 1 个启用站点）、多目标与定时触发进入 `batch`；`POST /runs/{id}/retry` 按最终可重试目标数判定，1 个为 `single`，多个为 `batch`；旧记录默认 `batch`。通道写入 `site_probe_runs.lane` 并随 `RunSnapshot`/`RunSummary` 返回。
  - **主机级占用**：所有活动运行（batch 与 single，状态 `running`/`cancelling`）中运行项状态为 `pending`/`running` 的主机名（规范化为小写）构成占用集合；`done`/`cancelled` 项不占用。发起任何新运行或重试时，目标主机与占用集合有交集则返回 `409`，`detail` 为字符串并列出冲突主机（如“以下主机正在拨测中，请稍候：example.com”），不创建轮次/不写库。同一主机同一时刻最多一个探测请求。
  - **批量发起**：已有活动批量轮次时保持返回 `409`“已有拨测轮次正在运行，请等待完成或先取消”；无活动批量轮次时，若目标主机与活动单站占用主机有交集则返回 `409` 主机冲突，否则允许与不重叠的单站轮次并行。批量轮次内部并发 `probe_concurrency`、冻结、取消、重试语义不变。
  - **单站容量与调度**：`SiteProbeManager` 持有独立单站活动映射与 FIFO 队列；池容量上限取设置 `single_probe_concurrency`（默认 `4`，范围 `1–32`，持久化 SQLite `site_probe_settings.single_probe_concurrency`）。超过当前上限的单站轮次保持 `running` + 运行项 `pending` 暴露在总览，按创建顺序派发；设置调大后在保存请求内立即派发排队项，调小则不取消已在途任务、后续不再派发直到在途数低于新上限。单站项执行沿用当前轮次冻结的出口/探测方式/路径/并发字段（每轮仅 1 项，实际并发 1）。
  - **未拨测优先**：`scope=all` 的批量轮次（含手动与定时）创建运行项时，最近结果为空（未拨测）的启用站点排在一切已拨测站点之前，各组内保持站点清单原顺序；`selected`/`hosts`/重试不重排。
  - **总览与布局**：`GET /api/v1/site-probes/sites` 新增 `active_single_runs: RunSnapshot[]`；`active_run` 继续只承载活动批量轮次（唯一活动批量）。前端合并 `active_run` 与 `active_single_runs` 的运行项按站点/主机显示行内实时状态与主机占用；单站只含清单内站点且可被行内状态观察时不显示运行面板与开始通知，单站失败/进度错误仍弹短暂提示（同 run_id 不重复）；仅单目标且无站点行可观察（如已删除站点/非清单主机重试）保留面板兜底。
  - **持久化与重启**：`site_probe_runs` 增 `lane TEXT NOT NULL DEFAULT 'batch'`，`site_probe_settings` 增 `single_probe_concurrency INTEGER NOT NULL DEFAULT 4`；旧行/旧设置按默认迁移。单站轮次创建即持久化，逐项/终态落库与结果历史、30 天清理、审计（审计 detail 增加 `lane`）不变；服务重启把两种通道所有 `running`/`cancelling` 轮次标为 `interrupted` 并将未完成项标 `cancelled`。
  - **调度器**：定时到期时若存在活动批量轮次，维持跳过并顺延一个间隔；若仅因与活动单站主机重叠而无法启动，则不推进 `_next_due_at`，返回 `None`，由 1 秒调度 tick 在占用消失后重试。
  - **重试**：重试按最终目标数进入对应通道并沿用原冻结参数；重试发起同样受主机级占用与目标通道冲突规则约束；原轮次运行中/不存在/无重试项的错误码保持。
- 错误与恢复：冲突 `409` 均为字符串 `detail`；设置越界返回 `400` 字符串 `detail`；前端禁用状态与后端拦截一致；单站池提交异常把该轮次收敛 `failed` 并释放占用；重启后占用集合清空，历史仍可查、可重试；SQLite 写失败沿用现有失败收敛，不伪造历史。
- 质量目标：批量与单站并行时站点表行内状态 1 秒级更新、390 卡片无横滚；4 个以上单站排队可见且自动继续；批量 `all` 未拨测优先顺序可验证；旧库迁移幂等且旧数据可读。
- Oracle：本记录“用户确认方向”；[API_CONTRACT.md](../API_CONTRACT.md) 既有错误语义与契约；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 取消/重试/重启/冻结参数契约。

### 验收条件

- AC-01 [MUST] Given 活动批量轮次包含站点 A（`pending`/`running`）与站点 B（非本轮或已 `done`），When 打开站点清单，Then A 行“立即拨测”禁用并提示“该站点正在拨测中”，B 行“立即拨测”可用；点击 B 创建 `lane=single` 轮次且不显示页面运行面板/开始通知，行内实时显示等待/正在/结论并写入历史与记录；批量面板与其余功能不受影响。
- AC-02 [MUST] Given `single_probe_concurrency=4` 且无活动批量轮次，When 连续发起 5 个不同站点的单站手动拨测，Then 最多 4 个运行项为 `running`、其余单站轮次项为 `pending`（行内“等待拨测中”），有空位后自动继续；重复对占用中站点发起返回 `409` 且目标站点按钮禁用；将设置改为 `1` 后保存不打断在途项且后续派发受新上限约束，改大时立即派发排队项。
- AC-03 [MUST] Given 存在活动单站轮次占用主机 H，When 发起批量轮次（`all`/`selected`/定时）或重试且目标含 H，Then 返回 `409` 且不创建新轮次；目标不含 H 时允许批量与该单站并行；定时遇 H 重叠不推进到期时间，H 释放后下一次 tick 自动启动；批量仍为单活动且原取消/面板/重试语义通过。
- AC-04 [MUST] Given `all` 批量轮次含未拨测与已拨测启用站点，When 创建轮次，Then 运行项顺序为未拨测站点在前、已拨测在后，各自组内保持清单原顺序；`selected`/`hosts`/重试顺序不变。
- AC-05 [MUST] Given 单站轮次完成、失败、取消或服务重启，When 查询总览/拨测记录/详情，Then `active_single_runs` 不含终态轮次，记录/历史保留 `lane=single` 与结果，重启中断语义一致；旧库迁移后旧轮次 `lane=batch`、旧设置 `single_probe_concurrency=4`；设置校验 1–32、非整数/bool 拒绝并持久化。
- AC-06 [MUST] Given 实现完成，When 运行后端单测、Ruff、Pyright、前端构建、`probe` 浏览器组与全量 `tools/verify.ps1`，Then 全部通过；同步 `SITE_PROBE_DESIGN.md`、`API_CONTRACT.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`webui/frontend/README.md` 与本记录；常驻实例在保留原绑定/配置/口令模式下重启并完成只读走查与隔离验证，未执行项如实记录。

### 设计说明（必填，跨边界改动）

- 设计正本同步：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)；本记录保留机制图、决策与验证。
- 机制图：

```mermaid
flowchart TD
    U["站点清单 / 批次详情 / 定时 tick"] --> R["POST /runs 或 retry"]
    R --> L{"通道判定<br/>manual 单目标（或重试单目标）?"}
    L -->|是| S["single 通道<br/>主机占用检查"]
    L -->|否| B["batch 通道<br/>单活动批量检查 + 目标主机占用检查"]
    S --> Q["单站 FIFO 队列<br/>上限 single_probe_concurrency"]
    Q --> SP["独立单站池<br/>按当前上限派发"]
    B --> BP["批量执行器<br/>原 probe_concurrency"]
    SP --> H["占用主机集合<br/>pending/running 运行项"]
    BP --> H
    H --> O["SiteProbeManager 锁内状态<br/>_active(batch) + _single_runs/queue"]
    O --> API["GET /sites<br/>active_run + active_single_runs"]
    API --> UI["站点行内状态与主机级按钮可用性"]
    SP --> DB["SQLite<br/>lane=batch|single + single_probe_concurrency"]
    BP --> DB
    S -. 冲突/失败 .-> E["409/短暂错误提示"]
    B -. 冲突/失败 .-> E
```

```mermaid
sequenceDiagram
    participant User as 用户
    participant UI as 站点清单
    participant API as SiteProbe API
    participant Mgr as SiteProbeManager
    participant Pool as 单站池
    participant DB as SQLite
    Note over Mgr: 锁内维护活动批量、单站活动/排队与占用主机集合
    User->>UI: 批量轮次运行中点击未占用站点 B 立即拨测
    UI->>API: POST /runs {scope:selected, site_ids:[B]}
    API->>Mgr: start_run
    Mgr->>Mgr: 校验 B 主机未被占用；判定 lane=single
    Mgr->>DB: create_run(lane=single) + item(pending)
    Mgr->>Mgr: 入单站 FIFO；按 single_probe_concurrency 派发
    Mgr-->>UI: RunSnapshot(lane=single, item=pending)
    UI->>UI: 不显示运行面板/开始通知；行内等待/拨测中
    Pool->>Mgr: item running/done -> 逐项落库
    Pool->>Mgr: 终态 finalize -> 站点结果/历史/审计(lane)
    Mgr->>DB: save_terminal_run；释放占用并派发下一个排队项
    UI->>API: 轮询 GET /sites (active_single_runs + latest_result)
    API-->>UI: 终态后 active_single_runs 移除，行内显示新结论
```

- **关键决策**：
  - **通道字段持久化**：`lane` 存入运行表并暴露在快照/摘要；单目标手动与单目标重试进入 `single`，`all`/多目标/定时保持 `batch`。不靠 `total==1` 临时推断，避免定时单站或旧历史判定漂移。
  - **主机级占用集合**：在 `SiteProbeManager` 锁内由所有活动运行项的 `pending`/`running` 主机生成；校验与创建/入队同一临界区，返回明确冲突主机 `409`。
  - **独立单站 FIFO 调度**：`_single_runs` 保存所有活动单站轮次，`_single_queue` 按创建顺序排队，`_single_inflight` 跟踪已提交池任务，池 `max_workers=MAX_SINGLE_PROBE_CONCURRENCY(32)`，实际同时在途数受当前 `single_probe_concurrency` 设置约束；队列项即 `pending` 运行项，完全复用行内“等待拨测中”状态。
  - **前台单站状态由总览驱动**：前端 `useSiteProbes` 在 `active_run` 或 `active_single_runs` 存在时轮询；合并两个来源构建行内状态与占用主机。另对本次会话发起的单站 run_id 轻量轮询/监听终态以保留失败 toast 与历史/记录缓存失效，避免失败被静默。
  - **批量按钮与行按钮分离**：行内“立即拨测”只受该主机占用/请求 pending 约束；批量按钮受活动批量轮次或与所选/全部启用站点的主机重叠约束，禁用时给出可理解 `title`。删除/移出仍要求无活动运行，避免正在执行的站点引用失效。
  - **未拨测优先**：仅 `scope=all` 批量对启用站点做稳定分区（未拨测在前），不改变范围、冻结参数与结果字段。
  - **服务重启**：既有恢复逻辑对两种 `lane` 一视同仁标记 `interrupted`；内存队列/占用清空。
- **替代方案与取舍**：
  - **全局放开多批量并行**：会打破运行面板、单活动定时、取消/重试与历史展示假设，改动面过大；不采用。
  - **单站并发固定 4**：用户要求可配置，改为持久化设置 `single_probe_concurrency`（1–32，默认 4），需新增设置项、迁移与测试。
  - **单站占用当前批量槽位/排入批量后执行**：会造成等待或无法穿插，不满足未占用站点不被影响；不采用。
  - **单站行内取消按钮**：用户明确不提供，保持界面精简，保留 API 取消。
  - **同一 Pydantic 字段省略**：`lane` 与 `single_probe_concurrency` 均设置默认值（`batch`/`4`）兼容旧数据和旧测试夹具。
- **失败与回滚**：
  - 迁移只新增带默认值的列与可选响应字段；旧版本可忽略新字段。回退应用代码时保留列数据即可，无破坏性迁移。
  - 单站池提交异常：轮次收敛 `failed`、保存终态并释放队列/占用；执行异常沿用 `ProbeRun.finish` + `_finalize`；写库失败沿用 `mark_storage_failed` 并释放占用，不伪造历史。
  - 回滚：恢复单 `_active` 管理/前后端旧字段判断（旧接口响应无 `active_single_runs` 时前端按空数组回退）；`lane` 列与设置列可保留。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 设计确认、契约先行与迁移 | AC-01..AC-06 | 更新本记录、`SITE_PROBE_DESIGN.md`、`API_CONTRACT.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`webui/frontend/README.md`、`BACKEND.md`、`webui/README.md`；迁移与契约测试 | 文档 diff、`test_db_migrate` | PASS |
| T-02 后端双通道、主机互斥、容量配置、未拨测优先 | AC-01..AC-05 | `tests/test_site_probes.py`（80 用例）与 `tests/test_db_migrate.py`（5 用例）；`uv run --locked python -X utf8 tools/run_backend_tests.py` | 85 用例 OK；全量 `backend-unittest` 367 tests OK | PASS |
| T-03 前端行内双通道状态、主机级按钮、设置项 | AC-01, AC-02, AC-03, AC-05 | `npm --prefix webui/frontend run build`；`browser_accept.py --only probe`（含新增批量并行/未占用站点单站、单站并发排队与调大立即派发、设置校验与摘要断言） | 构建通过；`BROWSER PASS shots=...dujnf5qj`；全量 visual-accept `BROWSER PASS` | PASS |
| T-04 文档同步、全量门禁与真实实例走查 | AC-06 | 同步正本、`tools/verify.ps1`、`serve-webui.ps1 -Restart -Port 8600`、`-Status -RequireFresh`、真实 `/probes` 只读走查 | 全量 `tools/verify.ps1` `VERIFY PASS` 9/9；常驻 8600 最新且路由一致（113 个 METHOD/path）；只读走查无页面/控制台错误 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 本记录 AC-01 与用户确认的主机级隔离 | `webui/backend/site_probes/manager.py`（`run_lane` 判定、`_occupied_hosts_locked`、`_conflicting_hosts_locked`、`_launch_run_locked`）、`task.py`（`occupying_hosts`、`lane`）、`store.py`、`webui/frontend/src/pages/SiteProbesPage.tsx`（合并 `active_run`/`active_single_runs` 行内状态与主机占用、按钮/详情禁用提示、单站无面板与追踪 toast）、`SiteProbeSiteDetailDialog.tsx`、`api/hooks/siteProbes.ts` | `tests.test_site_probes`：`test_lane_determination_manual_hosts_and_all`、`test_single_lane_parallel_with_batch_and_host_occupancy`、`test_batch_lane_conflicts_with_active_single_and_runs_in_parallel`；`probe.py` 单站失败/延迟与批量并行未占用站点单站、占用主机按钮/详情提示、单目标重试无面板/行内断言 | 当前工作区 | PASS |
| AC-02 | 本记录 AC-02 与用户确认的可配置单站并发 | `manager.py`（`_single_runs`/`_single_queue`/`_single_inflight`/`_dispatch_single_locked`、`update_settings` 立即派发与 `_finalize` 释放续派）、`contracts.py`（常量/字段/布尔类型校验）、`db.py`/`store.py`（持久化）、`SiteProbeDialogs.tsx`（单站并发输入与校验）、`SiteProbesPage.tsx`（队列“等待拨测中”/占用禁用/摘要） | `tests.test_site_probes`：`test_settings_validation_and_persistence`、`test_single_concurrency_queue_and_dynamic_settings`、`test_cancel_queued_single_run_finalizes_immediately`；`probe.py` 单站并发设置默认/越界/摘要、上限 1 排队与调大 2 立即派发、占用中按钮禁用 | 当前工作区 | PASS |
| AC-03 | 本记录 AC-03 与用户确认的批量单活动/主机重叠规则 | `manager.py`（批量活动互斥在 `_launch_run_locked`、`tick_schedule` 单站占用不推进到期、单目标重试 `retry_lane`、取消排队单站）、`SiteProbesPage.tsx`（批量按钮活动批量/主机重叠禁用与提示）、`fixtures.py`（主机占用/冲突/队列模拟） | `tests.test_site_probes`：`test_schedule_waits_for_single_host_release_without_postponing`、`test_batch_lane_conflicts_with_active_single_and_runs_in_parallel`、`test_cancel_retry_unfinished_uses_frozen_proxy_and_active_conflict`、`test_retry_lane_batch_for_multiple_targets`；`probe.py` 批量中单站并行、活动单站主机重叠批量禁用与批量互斥文案断言 | 当前工作区 | PASS |
| AC-04 | 本记录 AC-04 与用户确认的未拨测优先 | `manager.py`（`scope=all` 用 `store.sites_with_latest_result()` 稳定分区）、`store.py`（`sites_with_latest_result`）、`fixtures.py` | `tests.test_site_probes`：`test_all_batch_orders_untested_sites_first`；fixture `all` 稳定分区与既有 `probe.py` 全量结果导出/顺序回归 | 当前工作区 | PASS |
| AC-05 | 本记录 AC-05 与 API_CONTRACT 契约 | `db.py`（`lane` 与 `single_probe_concurrency` 建表/迁移/读写）、`store.py`（settings/lane 透传）、`contracts.py`（响应字段、校验）、`SiteProbesPage.tsx`（单站完成/失败/取消后 active_single_runs 与历史刷新）、`SiteProbeDialogs.tsx` | `tests.test_site_probes`：`test_empty_overview_defaults`、`test_restart_recovery_keeps_single_lane`、`test_restart_recovery_marks_interrupted_and_retryable`、`test_settings_validation_and_persistence`；`tests.test_db_migrate` 旧库补 `lane=batch`/`single_probe_concurrency=4` 与持久化；`probe.py` 单站完成/失败与设置保存持久化 | 当前工作区 | PASS |
| AC-06 | 本记录 AC-06 与项目验证门禁 | 文档正本（`API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`webui/README.md`、`BACKEND.md`、`webui/frontend/README.md`）、`tools/verify.ps1`、常驻实例 8600 | `tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest 367 tests、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service 113 routes、visual-accept 全组 `BROWSER PASS`、whitespace-tracked）；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` exit 0；真实 `/probes` 只读走查（API 返回 `active_single_runs`/`single_probe_concurrency=4`，页面摘要“单站并发：4”，设置弹窗标签/提示/值正确，51 站点 50 行，无页面与控制台错误，390 无横向溢出，截图 `site_probes_single_channel_real_1440.png` / `_settings_real_1440.png` / `_real_390.png`） | 当前工作区（2026-12-28） | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为/fixture 扩展 | AC-01..AC-05 | 扩展 mock：设置 `single_probe_concurrency`、`lane` 字段、总览 `active_single_runs`、主机级占用/冲突与多单站并发/队列场景；既有场景语义保持 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/断言更新 | AC-01..AC-05 | 更新单目标重试无面板/行内状态断言；新增批量运行中未占用站点可单站拨测、同主机禁用、设置项与排队状态断言；保留既有取消/重试/中断/导出/响应式断言 |
| `webui/frontend/tests/browser_accept_lib/suites/link.py` | fixture 状态重置 | AC-05 | 同步清理 `active_single_run_ids`，避免跨组状态残留；断言未变 |
| `tests/test_site_probes.py`、`tests/test_db_migrate.py` | 契约与回归 | AC-01..AC-05 | 新增双通道/主机互斥/排队/并发设置/未拨测优先/调度重试/迁移用例，更新旧单活动假设用例；`tests/test_webui_api_paths.py` 无需新增路径，现有路径守卫通过 |

### 验证记录与变更

- 设计确认：2026-12-28 会话确认主机级隔离、`single_probe_concurrency` 可配置、单目标手动与单目标重试走 single、批量仅同主机重叠检查、批量 `all` 未拨测优先、单站不提供行内取消。
- 用户验收：2026-12-28 会话查看验收简报与真实实例只读走查证据后确认验收通过，同意提交并推送。
- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_db_migrate -v` → 85 tests OK（80 + 5）。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py` → 367 tests OK（22 files）；`tools/verify.ps1` 中 `backend-compile`、`backend-ruff`、`backend-pyright`（0 errors）通过。
  - `npm --prefix webui/frontend run build` → 通过（入口 JS `341.55 kB` / gzip `104.18 kB`，预算 `450 kB / 140 kB`）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe` → `BROWSER PASS shots=C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_dujnf5qj`；首次单独跑 `zones` 失败一次，隔离重跑 `BROWSER PASS`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 第二次全量 `VERIFY PASS` 9/9（`backend-unittest` 367 tests、Ruff/Pyright、`frontend-build`、`api-smoke`、`live-service` 端口 8600 最新且 113 个 METHOD/path 一致、`visual-accept` 全组 `BROWSER PASS`、`whitespace-tracked`）。首次全量失败为 1 个后端非本改动用例偶发失败与 `zones` 浏览器组偶发超时，隔离重跑与第二次全量均通过。
  - 常驻实例：按原绑定 `127.0.0.1:8600`、原配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`、免口令模式执行 `serve-webui.ps1 -Restart -Port 8600`（新 PID 23312），独立复核 `serve-webui.ps1 -Port 8600 -Status -RequireFresh` exit 0；只读请求 `GET /api/v1/site-probes/sites` 确认返回 `active_single_runs=[]`、`settings.single_probe_concurrency=4`、`latest_run.lane=batch`、站点 51 个。
  - 真实实例只读走查脚本 `C:\Users\Administrator\AppData\Local\Temp\opencode\live_probe_walkthrough.py` 与截图脚本 `live_probe_screenshots.py`：`http://127.0.0.1:8600/probes` 渲染 50 行，摘要显示“单站并发：4”，设置弹窗“单站手动并发数”值为 4 且含排队说明，无运行面板，无页面错误/控制台错误，390 宽度无横向溢出；截图 `C:\Users\Administrator\AppData\Local\Temp\opencode\site_probes_single_channel_real_1440.png`、`site_probes_single_channel_settings_real_1440.png`、`site_probes_single_channel_real_390.png`。
- 未运行项与原因：
  - 真实实例只做只读走查，未触发真实单站/批量拨测（避免向真实站点与站点历史写入测试结果）；真实并发队列与冲突由后端单测与浏览器拦截夹具验证。
  - 未在 Linux systemd、真实触屏设备或读屏软件上实测；沿用现有跨平台与可访问性覆盖范围。
- 反向检查：`contracts.py`、`task.py`、`db.py`、`store.py`、`manager.py`、`routers/site_probes.py`、`types/api.ts`、`api/hooks/siteProbes.ts`、`SiteProbeDialogs.tsx`、`SiteProbeEgressPanel.tsx`、`SiteProbeSiteDetailDialog.tsx`、`SiteProbesPage.tsx` → AC-01..AC-05；测试/fixture（`tests/test_site_probes.py`、`tests/test_db_migrate.py`、`fixtures.py`、`probe.py`、`link.py`）→ AC-01..AC-05；文档/契约/设计正本（`API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`webui/README.md`、`BACKEND.md`、`webui/frontend/README.md`、本记录）→ AC-06。未提交历史遗留未跟踪文件 `webui/frontend/prototype/site-probes-redesign.html`（非本次改动）。
