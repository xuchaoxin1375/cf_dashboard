## email-routing-management 域名邮箱设置与转发设置（详情页入口与规则管理）

### 状态

- 状态：VERIFIED（用户验收通过；自动化验证与常驻实例只读走查通过；真实 Cloudflare 账号写入与账号注册邮箱自动验证例外未实测）
- 日期：2026-12-27
- 风险/等级：T3 / L3；理由与影响面：扩展邮箱转发领域引擎、配置解析与 `/api/v1/email-routing` 契约，新增停用 DNS 路由与按前缀规则写入及破坏性确认，新增域名详情页与域名管理页入口，改动高级页与配置向导默认目标及浏览器验收夹具；按完整设计、AC、RTM 与全量验证执行。
- 采用方式：轻量；复用设计文档/契约：[EMAIL_ROUTING_DESIGN.md](../EMAIL_ROUTING_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：在域名详情页直接管理当前域名的邮箱设置与转发设置，并在域名管理页提供直达入口；账号注册邮箱作为默认转发目标且已由 Cloudflare 标记验证时免手动验证。
- 用户/角色：单机单用户运维人员，在域名管理列表点行“邮箱”进入详情，或在域名详情动作栏打开“邮箱设置”右侧面板。
- 成功结果：用户在一个面板内完成启用 / 停用 Email Routing、切换子地址、维护账号注册邮箱默认目标、管理 catch-all 与按前缀转发规则；待验证目标不会提前切换 MX 或启用配置；操作结果从云端状态刷新可见，失败可重试且不伪造成功。

### 范围

- 包含：可选配置 `cf_account_email` 与账号注册邮箱解析；`GET /email-routing/addresses` 返回 `account_email`；`GET /email-routing/status` 扩展设置、catch-all 动作与命名规则；`POST /email-routing/disable`；`PUT /email-routing/settings`；`PUT /email-routing/catch-all`；`POST/PUT/DELETE /email-routing/rules[/{rule_id}]`；引擎与适配新方法；详情页动作栏“邮箱设置”右侧内嵌面板（域名设置与转发设置）；域名管理行“邮箱”链接与详情自动展开；高级页邮箱转发与配置向导默认账号注册邮箱、新能力复用；浏览器 `email` 验收组与既有测试调整；文档与规格同步。
- 不包含：域名管理页批量邮箱任务；Drop / Worker 动作规则管理与 Wrangler 管理规则写入；目标地址删除、重发验证或 PATCH 验证状态；DNS 记录解锁 / 重锁；Email Sending、子域名接入与活动日志；本地持久化邮箱配置或审计新表；真实 Cloudflare 账号写入验收。
- 后续阶段：域名管理页批量启用邮箱任务（另行设计任务控制语义与失败重试）；Drop / Worker 规则管理与目标地址删除/重发按需求另评。
- 支持范围：现有桌面 / 移动验收视口（1440 / 1280 / 1024 / 768 / 390）；单机单用户模式；前端入口体积预算 minified ≤450 kB / gzip ≤140 kB；Cloudflare 返回的验证状态与 API 权限约束。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：目标地址按账号共享，验证状态只来自 Cloudflare 目标地址 API 的 `verified`；账号注册邮箱来自有效配置（`cf_account_email`，Global API Key 账号缺省回退 `cf_api_email`；Token 认证字段不变），未配置或无效时返回空串且不猜测；规则只管理当前域名为 literal `to` 匹配、动作为 forward 且 `source != "wrangler"` 的条目，其他规则只读并给出原因；规则收件地址为本地部分自动补 `@zone` 或属于当前域名/子域名的完整邮箱且 ≤90 字符，同地址不允许重复规则；规则转发目标、catch-all 启用目标与 Enable 目标必须经服务端重新校验为已存在且已验证；`support_subaddress` 通过设置接口更新，`enabled` 只经启用/停用接口变更。
- 错误与恢复：未验证目标只创建目标地址并保持待验证，不修改 DNS、MX、路由或规则；停用路由与删除规则、覆盖不同 catch-all 目标或非 forward 动作均需界面二次确认；停用幂等且失败保留启用状态；子地址切换失败回滚确认值并显示错误与重试；写入失败保留输入与上次云端状态，重新读取不伪造完成；未知账号/域名/规则按 `400` / `404` 字符串 `detail` 返回，非法字段 `422` 字符串 `detail`，上游失败 `502`。
- 质量目标：邮箱面板窄屏单列且不撑破面板 / 页面；所有视口与深色主题无页面级横滚、零 `pageerror`；键盘可完成入口、开关、规则表单、确认与关闭回焦；触控目标保持可点；入口体积不超预算；不向真实 Cloudflare 账号写入。
- Oracle：[EMAIL_ROUTING_DESIGN.md](../EMAIL_ROUTING_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)、Cloudflare Email Routing 官方文档（Destination addresses、Email routing rules、Domain configuration、Email Routing REST API）。

### 验收条件

- AC-01 [MUST] Given 账号配置为 JSON 或 CSV/Excel，When 解析 Token 或 Global API Key 账号，Then 可选 `cf_account_email` 被解析为账号 `account_email`（Global API Key 账号缺省回退 `cf_api_email`；Token 认证字段与 `email` 认证语义不变）；无效或缺失时账号邮箱为空且配置仍可用；`GET /api/v1/email-routing/addresses` 返回规范化 `account_email`（未配置为空串）并保留既有 `items/target/total` 语义。
- AC-02 [MUST] Given 读取某账号某域名的邮箱状态，When `GET /api/v1/email-routing/status` 返回，Then 响应保留既有字段并新增 `settings_status`、`support_subaddress`、`settings_error`、`catch_all.action_type`、`catch_all_error`、`rules` 与 `rules_error`；设置、catch-all、rules、所需记录分别读取失败时保留其余已读字段并写对应错误，不整体 502；规则项含 `id/name/enabled/matcher_type/address/action_type/forward_to/source/priority/editable/read_only_reason`，Wrangler 管理、非 literal 匹配、drop/worker 规则 `editable=false` 且有中文原因。
- AC-03 [MUST] Given 已启用或未启用 Email Routing 的 active 域名，When 用户启用、停用或切换子地址，Then 启用沿用 `POST /complete` 仅在目标已验证且 zone active 时补齐所需 DNS、启用并设置 catch-all，待验证或未激活返回 `400` 不修改 DNS/MX/路由；`POST /disable` 调用停用接口、失效记录缓存，已停用时幂等返回 `changed=false`；`PUT /settings` 只更新 `support_subaddress` 并返回归一化设置，不把 `enabled` 作为开关；引擎与适配请求路径、方法、负载符合 Cloudflare API。
- AC-04 [MUST] Given 目标地址、catch-all 与规则配置，When 通过 `PUT /catch-all`、`POST/PUT/DELETE /rules` 写入，Then 启用 catch-all 与创建/修改规则前服务端重新读取账号目标地址并确认目标已验证，否则 `400`；规则地址按本地部分补 `@zone`，完整邮箱须属于当前域名或子域名且 ≤90 字符，非法或重复地址 `400`；更新规则至少一项变更并合并当前 `name/priority/matcher` 提交完整 PUT；删除 / 更新不存在规则 `404`；Wrangler 管理或非 literal forward 规则写入返回 `400` 并说明只读原因；`PUT /catch-all` 停用保留当前动作；接口保留既有 `complete` 与目标地址添加行为，`422` 保持字符串 `detail`。
- AC-05 [MUST] Given 账号配置了注册邮箱且该邮箱不在目标地址列表或尚未验证，When 用户在启用、开启 catch-all 或保存规则时选择该邮箱作为目标，Then 前端在显式写入动作中先调用添加地址并回读；Cloudflare 返回已验证时继续原写入并展示成功，仍待验证时停止并提示等待验证，不调用 DNS/MX/路由/规则写入；页面加载不自动创建目标；未配置账号邮箱时回退到第一个已验证地址（无则待验证地址），不猜测；详情面板、高级页邮箱转发与配置向导默认预选账号注册邮箱（配置向导待验证时保持提交阻断并提供添加/刷新入口）。
- AC-06 [MUST] Given 用户在域名详情页任意选择状态，When 点击动作栏“邮箱设置”，Then 页面内右侧打开邮箱设置面板且与记录动作面板互斥；桌面推挤记录区、窄屏覆盖，记录表保持可见但锁定交互，批量条收起且关闭后恢复已选；打开邮箱面板关闭任务抽屉；面板包含域名邮箱设置区（状态、启用 / 停用确认、子地址即时保存与失败回滚重试、MX 警告与所需记录）与转发设置区（目标地址选择 / 添加 / 刷新、catch-all 启停与覆盖确认、规则列表创建 / 编辑 / 启停 / 删除与只读提示）；Esc / 遮罩 / 关闭按钮关闭并回焦“邮箱设置”按钮，窄屏焦点循环，桌面不困焦点；启用或停用成功后详情页 DNS 记录查询刷新。
- AC-07 [MUST] Given 域名管理页单账号或全部账号范围，When 查看行操作并点击“邮箱”（含卡片视图），Then 导航到 `/zones/:account/:zone` 并自动展开邮箱设置面板，route state 携带原 `zoneMeta`、`zonesView` 与 `openEmail`；面包屑返回 `/zones` 恢复原列表筛选、分页与选择；行操作复用现有表格操作列规格，无页面横滚。
- AC-08 [MUST] Given 高级页“邮箱转发”与配置向导，When 打开或切换账号 / 域名，Then 高级页保留账号级目标邮箱与域名级双列入口并展示新增域名设置与转发设置，默认目标优先账号注册邮箱，既有覆盖确认与风险提示仍生效；配置向导默认预选账号注册邮箱，未验证时阻断提交并说明，已验证时可直接用于预览；注意事项同步新边界，不保留“只配置 catch-all / 首个域名必须验证”等过时文案。
- AC-09 [MUST] Given 1440 / 1280 / 1024 / 768 / 390 视口与浅色 / 深色主题，When 使用详情邮箱面板、域名管理行入口、规则表单与确认，Then 面板 400/360px 推挤或覆盖 / 占满记录区行为符合断点，表单单列、长邮箱与规则行不撑宽，页面无横向滚动、容器仅自身滚动；键盘可达、焦点可见、错误与字段关联、触控目标可点、`prefers-reduced-motion` 下过渡关闭；零 `pageerror`。
- AC-10 [MUST] Given 本次改动，When 运行后端契约 / 引擎测试、前端构建、`email` / `core` / `directory` / `responsive` 浏览器验收与全量 `tools/verify.ps1`，Then 全部通过且入口体积不超预算；同步更新设计文档状态、API_CONTRACT、DECISIONS、FEATURES、USAGE、README、frontend README 与规格状态 / 证据；真实常驻实例完成只读走查确认入口与面板，不向真实 Cloudflare 账号提交写入，未执行的真实账号验证在交付中标注。

### 设计说明（如适用）

- 设计文档/ADR：[EMAIL_ROUTING_DESIGN.md](../EMAIL_ROUTING_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 关键决策与替代方案：域名邮箱设置含启用 / 停用与子地址开关；转发设置含 catch-all 与按前缀 forward 规则；详情页采用现有右侧内嵌面板而非新页签 / 弹窗；域名管理仅行入口不做批量任务；账号注册邮箱用可选配置字段识别并以 Cloudflare `verified` 为准，显式写入前确保地址存在且待验证即停止；Wrangler / Drop / Worker 规则只读；所有入口共用同一组组件与校验。失败与回滚见设计文档“后端职责与数据归属”与“响应式、可访问性与失败恢复”。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 设计、规格确认与契约更新 | AC-01..AC-10 | 人工审阅本规格与 `EMAIL_ROUTING_DESIGN.md`，确认后更新 `API_CONTRACT.md` 与契约测试设计 | 用户确认“按设计开始实现”；`API_CONTRACT.md` 邮箱转发与域名邮箱设置章节 | PASS |
| T-02 配置、引擎、适配、服务与路由实现及后端测试 | AC-01..AC-05 | `uv run --locked python -X utf8 -m unittest tests.test_webui_email_routing tests.test_cf_engine tests.test_webui_api_paths -v` | 61 tests OK（退出码 0） | PASS |
| T-03 共享邮箱组件、详情页右侧面板与域名管理行入口 | AC-04..AC-07 | `npm --prefix webui/frontend run build` + 浏览器 `email`、`core`、`directory`、`responsive` | 构建通过（入口 325.70 kB / gzip 99.05 kB，`EmailRoutingWorkspace` 57.15 kB）；`email`/`core`/`directory`/`responsive` PASS | PASS |
| T-04 高级页 / 配置向导同步与响应式、主题、键盘验收 | AC-05, AC-08, AC-09 | 浏览器 `email` 带截图 + 全量 `tools/verify.ps1` | `email` 带截图 PASS（9.97s）；截图见验证记录 | PASS |
| T-05 文档同步、全量验证与真实实例只读走查 | AC-10 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` + `serve-webui.ps1 -Status -RequireFresh` + 只读走查 | 全量 9/9 PASS（323 tests OK）；8600 实例最新；只读走查通过 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 设计文档 / API_CONTRACT | `cf_engine/config.py`、`webui/backend/services/email_routing.py`、`routers/email_routing.py`、`DEPLOY.md` | `test_json_account_email_parsing`、`test_csv_and_excel_account_email_column`、`test_addresses_returns_configured_account_email`、`test_addresses_and_target` | 2026-12-27 工作区 | PASS |
| AC-02 | 设计文档 / API_CONTRACT / Cloudflare API | `cf_engine/email_routing.py`、`engine_adapter.py`、`services/email_routing.py` | `test_status_reports_catch_all_and_mx`、`test_status_rules_include_read_only_reasons`、`test_status_partial_errors_preserve_remaining_fields` | 2026-12-27 工作区 | PASS |
| AC-03 | 设计文档 / API_CONTRACT / Cloudflare API | `cf_engine/email_routing.py`、`services/email_routing.py`、`routers/email_routing.py`、`tests/test_webui_email_routing.py`、`tests/test_cf_engine.py` | `test_update_settings_only_support_subaddress`、`test_disable_*`、`EmailRoutingEngineTest`、`email` 浏览器（启用/停用/子地址回滚与记录刷新） | 2026-12-27 工作区 | PASS |
| AC-04 | 设计文档 / API_CONTRACT / Cloudflare API | `cf_engine/email_routing.py`、`services/email_routing.py`、`routers/email_routing.py`、`tests/test_webui_email_routing.py`、`tests/test_cf_engine.py` | `test_catch_all_*`、`test_create_rule_*`、`test_update_rule_*`、`test_readonly_rules_*`、`test_rule_missing_returns_404`、`test_delete_rule_success`、`test_rule_crud_requests_and_pagination`、`email` 浏览器规则 CRUD/只读 | 2026-12-27 工作区 | PASS |
| AC-05 | 设计文档 / Cloudflare 社区与 API 行为 | `cf_engine/config.py`、`services/email_routing.py`、`src/api/hooks/emailRouting.ts`、`src/components/EmailRoutingPanel.tsx`、`src/components/email-routing/*`、`src/pages/advanced/ProvisionPanel.tsx` | 后端契约测试 + 浏览器 `email` / `core`（默认目标、页面加载不创建、显式确保已验证继续/仍待验证阻断且不改 catch-all 或规则、向导默认与添加/刷新阻断） | 2026-12-27 工作区 | PASS |
| AC-06 | 设计文档 / ZONE_DETAIL_DESIGN | `src/pages/ZoneDetailPage.tsx`、`src/components/zone-detail/EmailRoutingDrawer.tsx`、`src/components/email-routing/*`、`src/styles/zone-detail.css`、`src/styles/email-routing.css` | 浏览器 `email`（动作栏入口、与记录动作/任务抽屉互斥、推挤/覆盖/占满、Esc/遮罩/关闭回焦、窄屏焦点循环、停用确认/失败保留、子地址失败回滚重试、记录刷新、深色/减少动效） | 2026-12-27 工作区 | PASS |
| AC-07 | 设计文档 / TABLE_DESIGN / ZONE_DETAIL_DESIGN | `src/pages/ZonesPage.tsx`、`src/shared/zoneDetail.ts`、`src/pages/ZoneDetailPage.tsx` | 浏览器 `email`（行“邮箱”链接、route state 自动展开、面包屑返回恢复列表筛选；`responsive` 卡片视图沿用行操作） | 2026-12-27 工作区 | PASS |
| AC-08 | 设计文档 / 现有邮箱与配置向导 | `src/components/EmailRoutingPanel.tsx`、`src/components/EmailRoutingNotes.tsx`、`src/pages/advanced/ProvisionPanel.tsx`、`src/components/email-routing/*` | 浏览器 `email` / `core`（高级页复用区块、双列与注意事项同步、配置向导默认账号邮箱/未验证阻断/添加与刷新） | 2026-12-27 工作区 | PASS |
| AC-09 | 设计文档 / 响应式与可访问性基线 | `src/styles/email-routing.css`、`src/styles/zone-detail.css`、`src/styles/zones.css`、组件焦点与标签实现 | 浏览器 `email` 1440/1280/1024/768/390 量测（1280 推挤 400px、1024 覆盖 360px、768/390 占满）、深色/减少动效、键盘焦点、零 `pageerror`；`core`/`responsive` 既有布局与入口回归 | 2026-12-27 工作区 | PASS |
| AC-10 | SPEC_WORKFLOW / AGENTS.md | 全部变更、文档、测试与运行实例 | 全量 `tools/verify.ps1` 9/9 PASS；入口预算通过；8600 实例最新与只读走查；文档同步 | 2026-12-27 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_webui_email_routing.py` | 行为 | AC-01..AC-05 | 扩展为 34 个契约断言：账号邮箱响应、状态扩展与单项失败、规则只读判定、停用幂等/缓存失效/失败、子地址、catch-all 启停/目标校验、规则 CRUD/重复/域名/长度/只读/404/无变更/PUT 合并；保留既有目标添加 / 完成与未知账号 400 覆盖 |
| `tests/test_cf_engine.py` | 行为 | AC-01, AC-03, AC-04 | 新增 JSON/CSV/Excel 账号邮箱解析（Token/Key/回退/非法忽略）与引擎方法请求路径、方法、负载、分页断言；保留既有引擎覆盖 |
| `tests/test_webui_api_paths.py` | 行为（自动发现） | AC-04, AC-10 | 增加新邮件路由前端路径发现与后端 OpenAPI 发布断言；不放宽既有检查 |
| `webui/frontend/tests/browser_accept_lib/suites/email.py` | 新增覆盖 | AC-05..AC-09 | 新邮箱设置/转发/入口/互斥/回焦/规则 CRUD/只读/账号邮箱确保与阻断/高级页/配置向导/响应式/主题/减少动效验收；不访问真实 Cloudflare |
| `webui/frontend/tests/browser_accept_lib/cli.py`、`suites/__init__.py`、`webui/frontend/README.md` | 测试基础设施 | AC-09, AC-10 | 注册 `email` 验收组并纳入默认全量运行，仅新增分组，不改既有组选择语义 |
| `webui/frontend/tests/browser_accept_lib/fixtures_data.py`、`fixtures.py` | 行为（夹具扩展） | AC-05..AC-09 | 初始 status 改为未启用并补充 settings/catch_all action_type/rules；增加账号邮箱控制、自动验证、失败注入与 settings/catch-all/rules/disable mock；既有添加/完成消息与断言保持可用 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 | AC-06, AC-08 | 仅更新高级页启用按钮断言为“启用并转发到 owner@example.com”，其余原目标添加/待验证阻断/完成 catch-all/配置向导断言保留；`directory`、`responsive` 未改动且全量通过 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_webui_email_routing tests.test_cf_engine tests.test_webui_api_paths -v` → 61 tests OK（退出码 0）。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS 325.70 kB（gzip 99.05 kB），预算 450 kB / gzip 140 kB；`EmailRoutingWorkspace` 57.15 kB，`ZoneDetailPage` 54.20 kB，`ZonesPage` 224.38 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only email`（带截图）→ `BROWSER PASS`（10.24s，含 1280 桌面推挤量测）；截图复制到 `C:\Users\Administrator\AppData\Local\Temp\opencode\email-routing-acceptance\`（`email_drawer_1440.png`、`email_drawer_enabled_1440.png`、`email_drawer_1280.png`、`email_drawer_1024.png`、`email_drawer_768.png`、`email_drawer_390.png`、`email_drawer_390_form.png`、`email_drawer_dark_1440.png`、`email_advanced_1440.png`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest（22 个测试文件、323 tests OK）、backend-compile、backend-ruff、backend-pyright（0 errors）、frontend-build、api-smoke、live-service（端口 8600 最新；运行实例路由一致 110 个 METHOD/path；SPA 首页正常）、visual-accept（email、removal、responsive、core、directory、settings、export、probe、link、auth 全部 PASS）、whitespace-tracked。
  - 真实实例：`serve-webui.ps1 -Restart -Port 8600` 保持 127.0.0.1、原配置（`C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`）与免口令模式重启（PID 32252）；`serve-webui.ps1 -Status -RequireFresh -Port 8600` 通过；`/api/v1/meta` 200、`/openapi.json` 包含 8 个 `/api/v1/email-routing*` 路由、首页 200；Playwright 只读走查加载常驻实例真实前端资源（API 拦截只读夹具、零写入请求、零 pageerror）打开 `/zones/t1/example.com` 详情，确认邮箱面板自动展开与记录表锁定，截图 `C:\Users\Administrator\AppData\Local\Temp\opencode\email-routing-acceptance\live_instance_email_panel_1440.png`；未点击任何启用/停用/保存/删除/添加控制。
  - 验证说明：首次全量运行仅 `live-service` 因运行实例早于当前代码失败，重启 8600 后通过；随后一次全量运行出现既有未改动用例 `test_zone_directory.test_directory_sync_adopts_single_account_fresh_snapshot` 的偶发时序失败（单独连续运行 10 次均 OK），最终全量重跑 9/9 PASS。未修改该既有测试或门禁。
  - 用户验收：2026-12-27 验收通过，确认提交并推送；提交范围不含既有未跟踪原型文件。
- 未运行项与原因：未向真实 Cloudflare 账号提交任何写入（添加目标、邮箱验证、启用/停用、子地址、catch-all、规则 CRUD）；账号注册邮箱自动标记已验证在真实账号上的例外未实测，自动化仅模拟 API 返回已标记 verified 后的继续流程与仍待验证的阻断流程；页面只读走查使用真实实例静态资源与只读夹具，未调用真实 Cloudflare API 读取具体账号邮箱数据。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新规格；既有邮箱转发“只配置 catch-all”约束由设计确认变更为支持域名设置、子地址、catch-all 与 literal forward 规则；`EmailRoutingNotes`、USAGE、FEATURES、DECISIONS、frontend README 旧文案已同步；新增 `email` 浏览器组纳入默认全量运行；全量 `tools/verify.ps1` 已重跑全部验证步骤与浏览器组。
- 反向检查：逐项核对变更文件——配置/引擎（`cf_engine/config.py`、`cf_engine/email_routing.py`、`examples/cf_config.template.csv`）→ AC-01/AC-03/AC-04；后端（`webui/backend/engine_adapter.py`、`services/email_routing.py`、`routers/email_routing.py`）→ AC-01..AC-05；前端（`src/types/api.ts`、`src/api/hooks/emailRouting.ts`、`src/components/EmailRoutingPanel.tsx`、`src/components/EmailRoutingNotes.tsx`、`src/components/email-routing/{EmailRoutingWorkspace,AccountTargetsSection,DomainSettingsSection,CatchAllSection,RulesSection,ConfirmBox,types}.tsx`、`src/components/zone-detail/{EmailRoutingDrawer,RecordActionDrawer}.tsx`、`src/pages/{ZoneDetailPage,ZonesPage}.tsx`、`src/pages/advanced/ProvisionPanel.tsx`、`src/shared/zoneDetail.ts`、`src/styles/{email-routing,zone-detail}.css`，移除旧 `StatusCard.tsx`）→ AC-04..AC-09；测试（`tests/test_webui_email_routing.py`、`tests/test_cf_engine.py`、`tests/test_webui_api_paths.py`、`webui/frontend/tests/browser_accept_lib/{cli.py,suites/__init__.py,suites/email.py,suites/core.py,fixtures.py,fixtures_data.py}`）→ AC-01..AC-10；文档（`webui/EMAIL_ROUTING_DESIGN.md`、`webui/API_CONTRACT.md`、`webui/DECISIONS.md`、`webui/FEATURES.md`、`webui/USAGE.md`、`webui/DEPLOY.md`、`README.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/frontend/README.md`、`webui/specs/email-routing-management.md`）→ AC-10；`webui/frontend/prototype/site-probes-redesign.html` 为既有未跟踪用户文件，未改动；`directory.py`、`responsive.py` 未改动且通过回归。
