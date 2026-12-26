## zones-bulk-tools-scope 域名管理页跨域名与多账号批量工具作用域

### 状态

- 状态：VERIFIED
- 日期：2026-12-27
- 风险/等级：T3 / L3；理由与影响面：修改 `POST /api/v1/jobs` 共享契约与 JobScope 快照、runner 多账号目标映射与失败重跑、域名管理页新增跨账号记录级破坏性动作入口与浏览器验收；跨模块共享契约、多账号写入风险较高，按完整设计/AC/RTM 执行，已实现并验证。
- 采用方式：轻量；复用设计文档/契约：[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[TASK_PROGRESS_DESIGN.md](../TASK_PROGRESS_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)

### 目标与用户结果

- 目标：在域名管理页提供无需勾选即可打开的“批量工具”常驻菜单，把四类记录级动作扩展到三档域名作用域，并用精确目标契约支持跨账号执行。
- 用户/角色：单机单用户运维人员，在域名管理页对已选域名、当前账号全部域名或全部账号所有域名执行记录级批量更新/清理。
- 成功结果：用户不勾选也能打开菜单；有勾选时默认只处理已选域名，没勾选时可按页面账号范围默认处理当前账号或全部账号域名；切换作用域旧预览失效且必须重新预览；实际请求精确绑定 `(account, zone)`，不同账号不会互相串域；执行后可在任务抽屉查看进度、结果与失败重跑。

### 范围

- 包含：域名管理页页头常驻“批量工具”菜单（更新记录内容、设置代理 / TTL、删除通配符记录、删除指向指定 IP）；`ZoneBulkActionDialog` 弹窗与三档作用域（已选域名 / 当前账号全部域名 / 全部账号所有域名）；作用域默认、禁用原因、切换使旧预览失效、范围附件展示/移除；`POST /api/v1/jobs` 新增可选 `zone_targets` 目标项契约、校验、归一化、上限、快照 `scope.zone_targets_count`、runner 按账号映射与失败重跑；前端载荷、类型、预览账号/域名上下文、响应式与焦点；后端契约/runner/引擎测试、浏览器验收与文档同步。
- 不包含：跨域名“已选记录”与 `record_ids` 多域名映射；域名级批量动作（移除、导出、催激活、加入拨测等已有入口）；新任务类型、跨账号并行执行、任务持久化、暂停/继续或强制停止；真实 Cloudflare 账号写入验收。
- 后续阶段：跨域名记录级精确选择（如需，另行设计带 `(account, zone, record_id)` 归属的映射）；已选域名的 `zone_id` 防重建校验作为候选增强单独评估。
- 支持范围：现有桌面/移动浏览器验收视口（1440/1280/1024/768/390）；单机单用户模式；单次已选域名上限 1000 项（已确认）。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：`zone_targets` 仅允许 `update`、`set_attrs`、`delete_wildcard`、`delete_ip`；空 `zone` 表示该账号全部域名；同一账号不能混用账号级与具体域名目标；`accounts` 必须与目标中出现的账号集合一致且 `domains`/`record_ids` 为空；`record_ids` 与 `zone_targets` 互斥；去重后最多 1000 项；未携带 `zone_targets` 的旧请求保持既有语义；`scope.zone_targets_count` 为归一化目标数；runner 只能把某账号的目标域名传给该账号 updater/执行路径，不能广播到其他账号；删除类在合法 `zone_targets` 下满足范围校验。
- 错误与恢复：非法 `zone_targets` 返回 `400` 且 `detail` 为字符串；作用域切换清除旧预览并保留草稿；预览中/提交中/执行中禁用作用域切换；预览失败/0 命中禁用执行并说明；提交/执行失败保留弹窗与输入；执行成功关闭弹窗、Toast 提示任务编号并保留页面选择；关闭/Esc/遮罩回焦触发按钮；失败重跑按失败账号/域名收窄且不扩大到未失败目标；服务重启任务 `404` 沿用现有提示。
- 质量目标：入口 JS 不超现有预算（minified ≤450 kB / gzip ≤140 kB）；弹窗与菜单在 1440/768/390 无页面横向溢出；预览表格仅容器内横滚；零 `pageerror`；键盘可完成作用域切换、表单、预览与执行。
- Oracle：[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)。

### 验收条件

- AC-01 [MUST] Given 域名管理页有至少一个可用账号且未勾选任何域名，When 查看页头操作区，Then 常驻“批量工具”菜单可见可点并列出更新记录内容、设置代理 / TTL、删除通配符记录、删除指向指定 IP 四类动作（更新/清理分组）；点击动作打开 `ZoneBulkActionDialog` 无需先勾选；菜单支持方向键/Home/End/Esc/点击外部与回焦触发按钮；有勾选时菜单提示已选域名数量与跨账号数，无勾选时提示默认作用域；窄屏菜单不溢出视口。
- AC-02 [MUST] Given 用户打开动作弹窗，When 查看与切换作用域，Then 三档作用域按规则可用与默认：有勾选时默认“已选域名（N 个）”，仅当已选域名跨多个账号时显示“已选域名（N 个，跨 M 个账号）”，可切换“当前账号全部域名”（仅页面账号范围为单账号时可用，否则真禁用并显示原因）与“全部账号所有域名”；无勾选且页面范围为单账号时默认“当前账号全部域名”，“已选域名”禁用并显示原因；无勾选且页面范围为全部账号时默认且仅“全部账号所有域名”可用，其余两项禁用并显示原因；已选域名超过 1000 项时该选项禁用并显示原因；预览中/提交中/执行中作用域切换禁用，返回修改后可切换，切换清除旧预览与结果但保留表单草稿。
- AC-03 [MUST] Given 用户在三种作用域下提交预览，When 前端构造 `POST /api/v1/jobs` 请求体，Then 已选域名按每个所选域名提交精确 `{account, zone}` 目标且 `accounts` 为其去重账号集合，不提交 `domains`/`record_ids`；当前账号全部域名提交该账号一个 `{account, zone: ""}` 目标且 `accounts` 仅含该账号；全部账号所有域名按全部已配置账号各提交一个 `{account, zone: ""}` 目标且 `accounts` 为全部账号；请求保留动作参数、runtime 与范围附件，预览 `dry_run=true`。
- AC-04 [MUST] Given 后端收到携带 `zone_targets` 的 `POST /api/v1/jobs`，When 执行参数校验与构建，Then 仅允许四类记录级动作；规范化去除空白、`zone` 转小写、去重保序，空 `account` 项与非法模式返回 `400` 字符串 `detail`（`zone` 为空表示账号级目标，缺少必填字段或类型错误按现有约定返回 `422`）；同一账号不能同时出现空 `zone` 与非空 `zone`；`accounts` 必须与目标中账号集合一致且 `domains`/`record_ids` 为空；`record_ids` 与 `zone_targets` 同时出现返回 `400`；超过 1000 项返回 `400`；`delete_wildcard`/`delete_ip` 在合法 `zone_targets` 下通过范围校验；合法请求快照 `scope.zone_targets_count` 等于归一化目标数；未携带 `zone_targets` 的旧请求校验与语义不变。
- AC-05 [MUST] Given 合法跨域名任务提交预览或执行，When runner 处理多个账号，Then 每个账号只使用绑定到该账号的 `zone_targets` 作为显式域名范围：具体域名目标只把该账号的目标域名传入该账号 updater 与批量方法，账号级目标处理该账号全部域名；不同账号的目标互不广播，同名 zone 不会跨账号误命中；四类动作按既有引擎条件匹配记录，未命中域名/记录不产生变更；预览、执行、取消与失败重跑保持同一目标范围；失败重跑仅保留失败行涉及的具体 `(account, zone)`，账号级失败（`zone` 为空）保留该账号全部目标；修改类执行成功后记录缓存仍按现有 JobManager 失效。
- AC-06 [MUST] Given 用户操作弹窗与预览，When 浏览作用域区、表单、预览、错误与关闭状态，Then 作用域区显示动态范围说明、已选域名摘要/账号范围说明、范围附件并支持移除；表单与危险提示随作用域变化并声明当前搜索、状态与条件筛选不缩小全部域名范围；预览显示账号/域名上下文、真实 diff、任务编号与分页，失败项或 0 命中时禁用执行并说明；执行成功后关闭弹窗、Toast 提示执行任务编号并保留页面勾选，任务出现在全局任务抽屉；关闭/取消/Esc/遮罩回焦“批量工具”触发按钮，重新打开重置草稿与默认作用域；1440/768/390 无页面横滚、弹窗正文可滚、预览宽表仅容器内横滚、零 `pageerror`。
- AC-07 [MUST] Given 本次前后端改动，When 运行后端契约/runner/引擎测试、受影响浏览器验收与全量 `tools/verify.ps1`，Then 全部通过且入口体积不超预算；同步更新 API_CONTRACT、ZONES_BULK_TOOLS_DESIGN、DECISIONS、FEATURES、USAGE、README、前端 README 与规格记录；真实常驻实例完成只读走查确认新入口与作用域，且未向真实 Cloudflare 账号提交预览/执行/写入。

### 设计说明（如适用）

- 设计文档/ADR：[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 机制图/关键决策/替代方案/失败与回滚：见设计文档的流程图、时序图与“已确认与拟议决策”；关键决策为页头常驻菜单、页面级模态弹窗、三档域名作用域、统一 `zone_targets: [{account, zone}]`（空 zone 为账号级）契约、跨账号逐账号绑定范围、失败重跑按失败目标收窄、跨域名不使用 `record_ids`。替代方案（扁平 `accounts + domains` 广播、独立跨账号任务类型、前端拆多任务、复用详情页右侧面板）及取舍见设计文档；失败与回滚沿用现有任务失败项、取消、失败重跑与执行成功关闭弹窗的语义。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 设计、契约与规格确认 | AC-01..AC-07 | 人工审阅本规格与 `ZONES_BULK_TOOLS_DESIGN.md`，确认后更新 `API_CONTRACT.md` | 用户确认“按设计开始实现”；`API_CONTRACT.md` 已更新 `zone_targets` 契约 | PASS |
| T-02 后端 `zone_targets` 契约、归一化/快照、runner 账号绑定与失败重跑 | AC-04, AC-05 | `uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_jobs_runner tests.test_cf_engine` | 50 tests OK | PASS |
| T-03 前端菜单/弹窗/作用域/载荷与任务回调 | AC-01, AC-02, AC-03, AC-06 | `npm --prefix webui/frontend run build` + 浏览器验收受影响组 | 构建通过（入口 363.95 kB / gzip 111.96 kB，`ZonesPage` 224.07 kB）；`directory` 带截图 PASS | PASS |
| T-04 响应式、键盘、焦点与浏览器验收 | AC-01, AC-02, AC-06 | `tools/verify.ps1 -VisualSuites core,directory,responsive`（需要视觉证据时按脚本约定开启截图） | `directory`、`responsive` 带截图 PASS；`core,responsive --no-shots` PASS（详见验证记录） | PASS |
| T-05 文档同步、全量验证与真实实例只读走查 | AC-07 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` + `serve-webui.ps1 -Status -RequireFresh` + 只读走查 | `tools/verify.ps1 -Jobs 1` 9/9 PASS（293 tests OK）；端口 8600 最新；只读走查 25/25 PASS | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | ZONES_BULK_TOOLS_DESIGN.md / ZONE_DETAIL_DESIGN.md | `src/pages/ZonesPage.tsx`、`src/components/zone-detail/BulkToolsMenu.tsx`、`src/components/inspector/actionConfig.ts` | `directory` + `responsive` 浏览器验收（菜单常驻/上下文/键盘/390 无横滚） | 2026-12-27 工作区 | PASS |
| AC-02 | ZONES_BULK_TOOLS_DESIGN.md | `src/components/ZoneBulkActionDialog.tsx`、`src/pages/ZonesPage.tsx`、`src/shared/zoneBulkTools.ts` | `directory` + `responsive` 浏览器验收（作用域默认/禁用/标签/切换清除预览保留草稿） | 2026-12-27 工作区 | PASS |
| AC-03 | ZONES_BULK_TOOLS_DESIGN.md / API_CONTRACT.md | `src/shared/zoneBulkTools.ts`、`src/shared/actions.ts`、`src/components/ZoneBulkActionDialog.tsx`、`src/types/domain.ts`、`src/types/api.ts` | `directory` 载荷断言 + 前端构建 | 2026-12-27 工作区 | PASS |
| AC-04 | API_CONTRACT.md / ZONES_BULK_TOOLS_DESIGN.md | `webui/backend/jobs/contracts.py`、`webui/backend/services/jobs.py`、`webui/backend/jobs/models.py` | 后端契约测试（`tests/test_webui_extra.py`） | 2026-12-27 工作区 | PASS |
| AC-05 | ZONES_BULK_TOOLS_DESIGN.md / API_CONTRACT.md | `webui/backend/jobs/runner.py`、`webui/backend/services/jobs.py`（过滤沿用现有 `cf_engine/batch_update.py`、`cf_engine/batch_manage.py`） | 后端 runner/契约测试（`tests/test_jobs_runner.py`、`tests/test_webui_extra.py`） | 2026-12-27 工作区 | PASS |
| AC-06 | ZONES_BULK_TOOLS_DESIGN.md | `src/components/ZoneBulkActionDialog.tsx`、`src/components/inspector/ActionForm.tsx`、`src/components/inspector/PreviewPanel.tsx`、`src/styles/zones.css`、`src/styles/preview.css`、`src/App.tsx`、`src/app/AppRoutes.tsx` | `directory` + `responsive` 浏览器验收（预览/执行/附件/焦点/390 内滚） | 2026-12-27 工作区 | PASS |
| AC-07 | AGENTS.md / SPEC_WORKFLOW.md | 构建、测试、文档、运行实例 | `tools/verify.ps1 -Jobs 1` 9/9 PASS + 只读走查 25/25 PASS | 2026-12-27 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_webui_extra.py` | 契约 | AC-04, AC-05 | 新增 `zone_targets` 模式限制、账号一致、空账号、账号级与具体域名混用、`domains`/`record_ids` 互斥、上限、删除类范围、归一化/去重与快照计数断言，以及失败重跑收窄/账号级保留/空结果拒绝断言；保留既有 `record_ids` 与任务校验覆盖 |
| `tests/test_jobs_runner.py` | 行为 | AC-05 | 新增按账号绑定显式域名、账号级目标、跨账号同名 zone 隔离断言；保留既有 runner 约定 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-01, AC-02, AC-03, AC-06 | 新增域名管理页菜单/三档作用域默认与禁用原因/精确 `zone_targets` 载荷/预览锁定与返回修改/执行 Toast 与回焦/保留勾选/重开重置/附件展示移除与载荷断言；既有详情页与其他覆盖保留 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为 | AC-01, AC-06 | 新增 390 域名批量工具菜单/弹窗/预览正文内滚/无页面横滚/返回与 Esc 回焦断言；既有覆盖保留 |
| `tests/test_webui.py`、`tests/test_cf_engine.py`、`webui/frontend/tests/browser_accept_lib/fixtures.py` | 未修改 | — | 本次无需改动引擎过滤或夹具（复用既有 `job_posts` 载荷记录）；本次变更不涉及测试门禁/运行器配置 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_jobs_runner tests.test_cf_engine` → 50 tests OK（退出码 0）。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS 363.95 kB（gzip 111.96 kB），预算 450 kB / gzip 140 kB；`ZonesPage` 224.07 kB、`ZoneDetailPage` 51.84 kB、共享 `PreviewPanel` chunk 22.96 kB、`TaskDrawer` 12.18 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only directory`（带截图）→ PASS（42.64s），截图位于 `C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_loh_733l`（`zones_bulk_tools_menu_1440.png`、`zones_bulk_tools_form_1440.png`、`zones_bulk_tools_preview_1440.png`、`zones_bulk_tools_selected_1440.png`、`zones_bulk_tools_1440.png`）；`--only responsive`（带截图）→ PASS（14.33s），截图位于 `C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_dpvi4uiq`（`zones_bulk_tools_menu_390.png`、`zones_bulk_tools_preview_390.png`）；人工查看 1440/390 截图确认菜单/弹窗/预览/已选状态完整显示、无页面横滚。最终代码另跑 `--only directory --no-shots --jobs 1` → PASS（37.87s，新增移除附件后的焦点断言）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -Jobs 1` → 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest（22 个测试文件、293 tests OK）、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service（端口 8600 最新；运行实例路由一致 104 个 METHOD/path；SPA 首页正常）、visual-accept（core、removal、responsive、directory、settings、export、probe、link、auth 全部 PASS）、whitespace-tracked。
  - 真实实例：`serve-webui.ps1 -Restart` 保持 127.0.0.1:8600、原配置（`C:/Users/Administrator/Desktop/deploy_configs/cf_config.csv`）与免口令模式重启（PID 44408）；`serve-webui.ps1 -Status -RequireFresh` 通过；OpenAPI 检查 `JobSubmit.zone_targets=True`、`JobScope.zone_targets_count=True`、`JobZoneTarget=True`；Playwright 只读走查 25/25 PASS，零 console error / pageerror，零 POST/PUT/PATCH/DELETE 请求：未勾选默认全部账号所有域名、四类动作可见、已选/当前账号作用域禁用原因、Esc 关闭并回焦触发按钮、勾选后默认“已选域名（1 个）”且危险提示不限于勾选/筛选、切换全部账号作用域更新提示、清除选择无残留。截图位于 `C:\Users\Administrator\AppData\Local\Temp\opencode\real_walkthrough_zone_bulk_tools\`（`01_menu_all_accounts.png`、`02_form_all_scope.png`、`03_menu_selected.png`、`04_form_selected_scope.png`、`05_form_switched_all_scope.png`）。未点击任何预览/执行/保存/删除/代理写入按钮。
- 未运行项与原因：未向真实 Cloudflare 账号提交预览、执行或写入（按项目约束只读走查）；跨域名已选记录与 `zone_id` 防重建校验为后续候选，未实现；跨域名/多账号任务依赖实时读取全部账号，真实账号上的耗时/限流未实测。
- 验证说明：本变更附件移除后的焦点恢复由 `requestAnimationFrame` 改为同步聚焦当前作用域/关闭控件，并在 `directory` 中增加移除附件后的焦点断言；`directory` 在最终代码上以 `--no-shots` 与全量浏览器验收通过（带截图运行在焦点同步修复前完成，布局未变更）。默认并发 `tools/verify.ps1` 的一次运行曾出现跨文件时序竞争（`test_zone_directory` 同步等待、`core` 懒加载落地页检查）；未改动这些测试，改用 `-Jobs 1` 串行推进验证步骤并完整重跑全量步骤后通过。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本变更为单域名批量工具后的新阶段功能，不改变详情页 `record_ids` 语义；`webui/specs/zone-bulk-tools-scope.md` 与 `webui/ZONE_DETAIL_DESIGN.md` 的“下一阶段”入口已更新指向本规格与设计文档；测试文件修改仅 `tests/test_webui_extra.py`、`tests/test_jobs_runner.py`、`webui/frontend/tests/browser_accept_lib/suites/directory.py`、`responsive.py`（不改门禁配置）。全量 `tools/verify.ps1` 已重跑全部验证步骤与浏览器组。
- 反向检查：逐项核对变更文件——后端契约/实现（`webui/API_CONTRACT.md`、`webui/backend/jobs/contracts.py`、`webui/backend/jobs/models.py`、`webui/backend/jobs/runner.py`、`webui/backend/services/jobs.py`）→ AC-04/AC-05；前端源码（`src/types/domain.ts`、`src/types/api.ts`、`src/shared/zoneBulkTools.ts`、`src/shared/actions.ts`、`src/components/ZoneBulkActionDialog.tsx`、`src/components/inspector/ActionForm.tsx`、`src/components/inspector/PreviewPanel.tsx`、`src/components/inspector/actionConfig.ts`、`src/components/zone-detail/BulkToolsMenu.tsx`、`src/pages/ZonesPage.tsx`、`src/App.tsx`、`src/app/AppRoutes.tsx`、`src/api/hooks/shared.ts`、`src/styles/zones.css`、`src/styles/preview.css`）→ AC-01..AC-03、AC-06；测试（`tests/test_webui_extra.py`、`tests/test_jobs_runner.py`、`webui/frontend/tests/browser_accept_lib/suites/directory.py`、`responsive.py`）→ AC-04..AC-06；文档（`webui/ZONES_BULK_TOOLS_DESIGN.md`、`webui/API_CONTRACT.md`、`webui/DECISIONS.md`、`webui/FEATURES.md`、`webui/USAGE.md`、`README.md`、`webui/README.md`、`webui/frontend/README.md`、`webui/ZONE_DETAIL_DESIGN.md`、`webui/CROSS_ACCOUNT_DESIGN.md`、`webui/specs/zone-bulk-tools-scope.md`、`AGENTS.md`）→ AC-07；`webui/specs/zones-bulk-tools-scope.md` → 本变更记录；`webui/frontend/prototype/site-probes-redesign.html` 为既有未跟踪用户文件，未改动；工作区并行验证/测试效率改动（`tools/*`、`webui/BACKEND.md`、`webui/DEPLOY.md`、`webui/SPEC_WORKFLOW.md`、`webui/specs/test-efficiency.md`、`CONTRIBUTING.md` 等）未纳入本变更。
