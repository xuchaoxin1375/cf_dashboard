## zone-bulk-tools-scope 域名详情批量工具入口与作用域

### 状态

- 状态：VERIFIED
- 日期：2026-12-26
- 风险/等级：T2 / L2；理由与影响面：域名详情页操作栏与动作面板交互、`POST /api/v1/jobs` 新增 `record_ids` 范围参数、引擎记录过滤、浏览器验收与文档；不改变既有未携带 `record_ids` 的任务语义。
- 采用方式：轻量；复用设计文档/契约：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)

### 目标与用户结果

- 目标：修正“按当前域名匹配”的 4 个记录级动作被藏在勾选触发的批量模式里的渐进式披露误用；为单域名内的记录级动作提供常驻入口，并让作用域在“已选记录”与“当前域名全部记录”之间明确切换。
- 用户/角色：单机单用户运维人员，在域名详情页处理当前域名的 DNS 记录。
- 成功结果：不勾选记录也能从操作栏“批量工具”菜单直接打开 4 个动作；已勾选记录时默认只处理已选记录（精确按记录 ID），可切换为当前域名全部记录；勾选后的批量模式只保留真正作用于已选记录的快捷条；跨域名/多账号作用域明确留待下一阶段。

### 范围

- 包含：操作栏常驻“批量工具”菜单（更新记录内容、设置代理/TTL、删除通配符记录、删除指向指定 IP）；批量模式移除 4 张动作卡片，仅保留快捷条；动作面板作用域选择（已选记录 / 当前域名全部记录）与作用域提示；`POST /api/v1/jobs` 的 `record_ids` 参数、校验、快照计数与引擎过滤；附件在动作面板作用域区展示；Esc/关闭回焦“批量工具”触发按钮；浏览器验收、后端契约/引擎测试与文档同步。
- 不包含：跨域名/多账号作用域入口与执行（下一阶段）；不改变快捷条直接写入已选记录的语义；不改变单条新增/编辑/删除；不向真实 Cloudflare 账号写入验收。
- 后续阶段：跨域名/多账号作用域——入口位于域名管理页页头“批量工具”菜单，作用域为已选域名 / 当前账号全部域名 / 全部账号所有域名；已由 [zones-bulk-tools-scope.md](zones-bulk-tools-scope.md) 实现并验证。
- 支持范围：现有桌面/移动浏览器验收视口（1440/1280/1024/768/390）；单机单用户模式。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：`record_ids` 仅允许 `update`、`set_attrs`、`delete_wildcard`、`delete_ip` 模式；必须同时指定非空 `domains`；去重后最多 500 条；未携带 `record_ids` 时既有任务语义不变；携带时引擎只处理 ID 命中的记录，未命中记录不产生变更；预览、执行、重跑保留 `record_ids`；快照 `scope.record_ids_count` 为去重后数量。
- 错误与恢复：非法 `record_ids` 请求返回 `400` 且 `detail` 为字符串；动作面板预览前可切换作用域，预览中禁用切换，返回修改后可切换；关闭面板保留已选，重新打开重置草稿与默认作用域；执行失败保留面板与输入。
- 质量目标：入口 JS ≤450 kB / gzip ≤140 kB；1440/1280/1024/768/390 无页面横向溢出；菜单键盘可操作且不溢出视口；零 `pageerror`。
- Oracle：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)。

### 验收条件

- AC-01 [MUST] Given 用户进入域名详情页且未勾选记录，When 查看操作栏，Then 常驻“批量工具”菜单可见，包含更新记录内容、设置代理/TTL、删除通配符记录、删除指向指定 IP 四个动作；点击任一动作打开右侧动作面板，无需先勾选记录；勾选触发的批量模式只保留快捷条（设为已代理/仅 DNS/改选中内容/删除所选/清除），不再包含 4 张动作卡片。
- AC-02 [MUST] Given 用户已勾选 N 条记录，When 从“批量工具”打开任一动作，Then 动作面板作用域默认“已选记录（N 条）”，提交预览任务时请求体携带 `record_ids`（仅这 N 条记录 ID，去重）；预览与执行只处理已选记录中符合动作条件的记录，不匹配的已选记录跳过；执行成功关闭面板、清空已选并 Toast 提示任务编号。
- AC-03 [MUST] Given 动作面板已打开且已勾选记录，When 切换作用域为“当前域名全部记录”，Then 作用域切换生效（预览前可切换；预览中禁用，返回修改后可切换），提交预览任务时不携带 `record_ids`，按当前域名全部记录匹配；未勾选记录时仅“当前域名全部记录”可用并明确提示。
- AC-04 [MUST] Given 后端收到 `POST /api/v1/jobs` 请求，When 携带 `record_ids`，Then 仅允许 `update`/`set_attrs`/`delete_wildcard`/`delete_ip` 模式、必须指定域名范围、去重后最多 500 条；非法请求返回 400 字符串 detail；合法请求在预览、执行、重跑中保留 `record_ids`，快照 `scope.record_ids_count` 反映数量；引擎在 update（普通/全量替换/IP 族迁移）、set_attrs、delete_wildcard、delete_ip 路径只处理 ID 命中的记录，未命中记录不产生变更。
- AC-05 [MUST] Given 用户从“批量工具”打开动作面板，When 关闭/取消/Esc/点击遮罩，Then 关闭面板并回焦“批量工具”触发按钮，已选记录保留；重新打开重置草稿与作用域为默认（有勾选则已选，否则当前域名全部）；打开任务抽屉收起动作面板，打开动作面板关闭任务抽屉；范围附件（白名单/重跑清单）在动作面板作用域区可见并可移除。
- AC-06 [MUST] Given 1440/1280/1024/768/390 视口与深浅色/减少动效，When 使用“批量工具”菜单与作用域选择器，Then 菜单不溢出视口、键盘可操作（方向键/Home/End/Esc/点击外部）、无页面横向溢出、零 `pageerror`；动作面板桌面推挤、≤1024px 覆盖带遮罩、≤768px 占满记录区行为保持。
- AC-07 [MUST] Given 本次前后端改动，When 运行构建、后端单测、契约测试、浏览器验收与全量 `tools/verify.ps1`，Then 全部通过、入口体积不超预算、文档与实现同步；真实实例只读走查确认新入口与作用域可用，不向真实 Cloudflare 账号写入。
- AC-08 [MUST] Given 跨域名/多账号作用域需求，When 本阶段交付，Then 文档明确记录为下一阶段（域名管理页“批量工具”菜单，作用域：已选域名 / 当前账号全部域名 / 全部账号所有域名），本次不实现跨域名/多账号入口与后端多域名记录 ID 语义。

### 设计说明（如适用）

- 设计文档/ADR：[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)。
- 机制图/关键决策/替代方案/失败与回滚：见设计文档“批量工具与作用域”与“机制与状态归属”；关键决策为 4 个按域名匹配的动作移出勾选触发的批量模式、操作栏常驻“批量工具”菜单、已选记录默认精确按 `record_ids` 执行、可切换当前域名全部、跨域名/多账号留待下一阶段。替代方案（只移出删除通配符、已选仅预填不精确限定、一次实现三层作用域）及否决理由见设计文档与决策记录。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 契约与后端 `record_ids` 校验/快照/引擎过滤 | AC-04 | `uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_jobs_runner tests.test_cf_engine -v` | 47 tests OK | PASS |
| T-02 “批量工具”菜单与批量模式精简 | AC-01, AC-05 | `browser_accept.py --only core --no-shots` | 浏览器验收 PASS | PASS |
| T-03 动作面板作用域选择与载荷 | AC-02, AC-03 | `browser_accept.py --only core,directory --no-shots` | 浏览器验收 PASS | PASS |
| T-04 响应式与键盘可访问性 | AC-06 | `browser_accept.py --only responsive --no-shots` | 浏览器验收 PASS | PASS |
| T-05 文档同步、全量验证与真实实例只读走查 | AC-07, AC-08 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` + `serve-webui.ps1 -Status -RequireFresh` + 只读走查 | 9/9 PASS（`VERIFY PASS`）；端口 8600 最新；只读走查 14/14 PASS、零 console/pageerror | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | ZONE_DETAIL_DESIGN.md / DECISIONS.md | `src/pages/ZoneDetailPage.tsx`、`src/components/zone-detail/BulkToolsMenu.tsx`、`src/components/zone-detail/BulkMode.tsx` | core 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-02 | ZONE_DETAIL_DESIGN.md / API_CONTRACT.md | `src/components/zone-detail/RecordActionDrawer.tsx`、`src/shared/actions.ts`、`webui/backend/jobs/contracts.py`、`cf_engine/batch_*.py` | core/directory 浏览器验收 + 后端测试 | 2026-12-26 工作区 | PASS |
| AC-03 | ZONE_DETAIL_DESIGN.md | `src/components/zone-detail/RecordActionDrawer.tsx`、`src/components/inspector/ActionForm.tsx` | core 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-04 | API_CONTRACT.md | `webui/backend/jobs/contracts.py`、`webui/backend/services/jobs.py`、`webui/backend/jobs/models.py`、`webui/backend/jobs/runner.py`、`cf_engine/batch_update.py`、`cf_engine/batch_manage.py` | 后端契约/引擎测试 | 2026-12-26 工作区 | PASS |
| AC-05 | ZONE_DETAIL_DESIGN.md | `src/pages/ZoneDetailPage.tsx`、`src/components/zone-detail/RecordActionDrawer.tsx` | core 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-06 | ZONE_DETAIL_DESIGN.md / TABLE_DESIGN.md | `src/styles/zone-detail.css`、`src/components/zone-detail/BulkToolsMenu.tsx` | responsive 浏览器验收 | 2026-12-26 工作区 | PASS |
| AC-07 | AGENTS.md / SPEC_WORKFLOW.md | 构建、测试、文档、运行实例 | `tools/verify.ps1` 9/9 PASS + 只读走查 14/14 PASS | 2026-12-26 工作区 | PASS |
| AC-08 | ZONE_DETAIL_DESIGN.md / DECISIONS.md | 设计文档与决策记录 | 文档复核（下一阶段入口与作用域已记录） | 2026-12-26 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_webui.py`、`tests/test_webui_extra.py` | 契约 | AC-04 | 新增 `record_ids` 校验、归一化与快照计数断言；保留既有任务校验覆盖 |
| `tests/test_jobs_runner.py` | 行为 | AC-04 | 断言 runner 将 `record_ids` 转为集合并传给 4 类引擎方法 |
| `tests/test_cf_engine.py` | 行为 | AC-04 | 断言 4 类引擎路径只处理 ID 命中的记录（含全量替换/迁移路径） |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为 | AC-01..AC-05 | 动作卡片断言迁移为“批量工具”菜单与作用域选择；新增未勾选直接入口、已选 `record_ids` 载荷、切换当前域名全部、回焦触发按钮、附件在动作面板展示与移除断言 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-02, AC-03 | 加载失败/混合类型场景的入口选择器迁移到“批量工具”菜单；保留原覆盖 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为 | AC-06 | 390 场景改为打开“批量工具”菜单与动作面板；移除批量模式折叠动作断言，新增菜单不溢出视口断言，保留无横滚/覆盖/卡片覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_jobs_runner tests.test_cf_engine -v` → 47 tests OK。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots` → 全组 PASS（core、removal、responsive、directory、settings、export、probe、link、auth）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only core,responsive`（带截图）→ PASS；人工查看 `bulk_tools_menu_1440.png`、`preview_1440.png`、`action_drawer_390.png`、`bulk_tools_menu_390.png`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest（290 tests OK）、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service（端口 8600 最新；运行实例路由一致 104 个 METHOD/path；SPA 首页正常）、visual-accept（全组浏览器验收）、whitespace-tracked。
  - `npm --prefix webui/frontend run build` → 入口 JS 362.90 kB（gzip 111.80 kB），预算 450 kB / gzip 140 kB；`ZoneDetailPage` 72.91 kB、`TaskDrawer` 12.18 kB、`ZonesPage` 213.10 kB。
  - 真实实例：`serve-webui.ps1 -Restart` 保持 127.0.0.1:8600、原配置与免口令模式重启（PID 9792）；`serve-webui.ps1 -Status -RequireFresh` 通过；OpenAPI 检查 `JobSubmit.record_ids=True`、`JobScope.record_ids_count=True`；Playwright 只读走查 14/14 PASS，零 console error / pageerror：未勾选时“批量工具”常驻可见、4 个动作、未勾选仅当前域名全部作用域、关闭回焦触发按钮；勾选后批量模式只显示快捷条、菜单提示默认只处理已选记录、动作面板默认“已选记录（1 条）”、可切换“当前域名全部记录”、Esc 关闭并回焦触发按钮、保留已选。未点击任何预览/执行/保存/删除/代理写入按钮。截图位于 `C:\Users\Administrator\AppData\Local\Temp\opencode\real_walkthrough_bulk_tools\`（`01_menu_no_selection.png`、`02_panel_no_selection.png`、`03_menu_selected.png`、`04_panel_selected.png`、`05_panel_zone_scope.png`）。
- 未运行项与原因：未对真实 Cloudflare 账号执行任何写入/预览/执行（按项目约束只读走查）；跨域名/多账号作用域在本阶段未实现，已由后续变更 [zones-bulk-tools-scope.md](zones-bulk-tools-scope.md) 实现并验收。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本次为 `zone-detail-page` 的后续行为变更，旧“批量模式 4 张动作卡片”验收证据失效；已重跑受影响浏览器组、后端测试与全量 `tools/verify.ps1` 通过。`webui/specs/zone-detail-page.md` 保留为历史记录并注明后续变更。
- 反向检查：逐项核对本次变更文件——后端契约/实现（`webui/API_CONTRACT.md`、`webui/backend/jobs/contracts.py`、`webui/backend/services/jobs.py`、`webui/backend/jobs/models.py`、`webui/backend/jobs/runner.py`、`cf_engine/batch_update.py`、`cf_engine/batch_manage.py`）→ AC-04；前端源码（`src/types/domain.ts`、`src/types/api.ts`、`src/shared/actions.ts`、`src/components/inspector/actionConfig.ts`、`src/components/inspector/ActionForm.tsx`、`src/components/zone-detail/BulkMode.tsx`、`src/components/zone-detail/BulkToolsMenu.tsx`、`src/components/zone-detail/RecordActionDrawer.tsx`、`src/pages/ZoneDetailPage.tsx`、`src/styles/zone-detail.css`）→ AC-01..AC-06；测试（`tests/test_webui_extra.py`、`tests/test_jobs_runner.py`、`tests/test_cf_engine.py`、`webui/frontend/tests/browser_accept_lib/suites/{core,directory,responsive}.py`）→ AC-01..AC-06；文档（`webui/ZONE_DETAIL_DESIGN.md`、`webui/DECISIONS.md`、`webui/FEATURES.md`、`webui/USAGE.md`、`webui/frontend/README.md`、`webui/README.md`、`README.md`、`AGENTS.md`、`webui/specs/zone-detail-page.md`）→ AC-07/AC-08 文档同步；`webui/specs/zone-bulk-tools-scope.md` → 本变更记录；`webui/frontend/prototype/site-probes-redesign.html` 为既有未跟踪用户文件，未改动。
