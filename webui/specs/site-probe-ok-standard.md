> 注：2026-12-30 后续变更 [site-probe-5xx-recheck.md](site-probe-5xx-recheck.md) 调整了无挑战 5xx 补查 DoH 与 `any_http` 对 5xx 的判定；本记录保留当时历史。

## 网站拨测正常判定标准

### 状态

- 状态：VERIFIED
- 日期：2026-12-30
- 风险/等级：T2 / L2；理由与影响面：触及网站拨测设置、站点覆盖、轮次/运行项/结果持久化与旧库迁移、结论与统计口径、历史分析、导出和前端工作区；不改变鉴权、Cloudflare 调用链或部署形态
- 采用方式：轻量；复用设计文档/契约：`webui/SITE_PROBE_DESIGN.md`、`webui/API_CONTRACT.md`、`webui/FEATURES.md`、`webui/DECISIONS.md`

### 目标与用户结果

- 目标：把“怎么测”（`probe_mode`）与“什么算正常”（`ok_standard`）拆成两个正交维度；支持全局默认与单站覆盖的正常判定标准，并在创建轮次时冻结。
- 用户/角色：维护拨测清单的单机用户，在“拨测设置”选择全局默认标准，在“站点详情”为个别站点覆盖标准。
- 成功结果：
  - 宽泛标准 `any_http`（默认，沿用现状）：探测路径收到任意 HTTP 响应且未命中停放/投诉特征即 `ok`。
  - 严格标准 `http_200`：探测路径最终 HTTP 状态码必须为 `200` 才 `ok`，其余状态码判为 `http_status_error`（HTTP 状态异常），原因写明实际状态码与生效标准。
  - 新结论 `http_status_error` 进入站点 KPI、筛选、连续异常、轮次计数、历史分析与导出，统计随所选标准变化。
  - 历史结果和统计按探测时冻结的标准保留，不因后续修改标准而重算。

### 范围

- 包含：
  - 全局设置 `ok_standard`、单站覆盖 `ok_standard_override`（`inherit`/`any_http`/`http_200`）。
  - 轮次、运行项、站点结果冻结并暴露 `ok_standard`；重试沿用冻结值。
  - 检查器按标准判定探测路径最终状态码，新增结论 `http_status_error` 与原因码 `probe_path_status_error`。
  - 统计口径、历史分析、导出、站点清单/详情、轮次详情/记录、历史分析图表与筛选适配新标准与新结论。
  - 旧库增量迁移：新列默认 `any_http`/`inherit`，旧结果与旧统计不重算。
- 不包含：
  - 不做三档（2xx/3xx）或自定义状态码集合；后续有需求再扩展 `OkStandard` 枚举。
  - 不做单次拨测覆盖（`POST /runs` 不新增标准参数）。
  - 不做停放/投诉特征的按标准开关；停放始终独立优先判 `suspected_suspended`。
  - 不改动 `HTTP 方法/超时/重定向/出口` 等既有探测行为，不因标准增加网络请求。
  - 不做历史分析按判定标准筛选或重算。
- 后续阶段：历史分析按标准筛选与自定义状态码集合；触发条件为用户提出跨标准对比或更多状态码规则需求。
- 支持范围：同现有单机单用户 WebUI（Windows/Linux，现代浏览器），SQLite 旧库增量迁移。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 默认 `ok_standard=any_http`、`ok_standard_override=inherit`；旧库补列后旧数据解释为 `any_http` / `inherit`。
  - 生效标准解析优先级：单站覆盖（非 `inherit`） > 全局默认。
  - 创建轮次时冻结轮次基准标准与逐项生效标准；运行中修改设置或覆盖只影响后续轮次；重试沿用原轮次与原运行项冻结标准。
  - 结论优先级保持 `probe_error > suspected_suspended > dns_error > web_unreachable > http_status_error > ok`。
  - 标准只检查探测路径最终响应状态码（跟随重定向后的 `robots.status_code`）；首页仍只作参考，不参与判定。
  - `any_http` 下 `ok` 与原因提示保持现状（5xx 仍写 `probe_path_http_error` 提示）；`http_200` 下非 200 不写旧提示而是写 `probe_path_status_error`。
  - 挑战响应按状态码走标准：`any_http` 仍 `ok` 并保留 `http_challenge` 提示；`http_200` 下非 200 判 `http_status_error`，挑战提示仍记录在原因中；200 的挑战响应仍 `ok`。
  - 停放/投诉特征命中仍优先判 `suspected_suspended`，与标准无关。
  - `http_status_error` 属站点侧异常，不进入自动重试范围（仅 `probe_error` 与未完成项可重试）。
  - 旧轮次 `counts_json` 缺少 `http_status_error` 键时按 0 处理；所有轮次计数包含 6 种结论。
- 错误与恢复：
  - 设置或单站覆盖传入不支持的枚举返回 400（管理器直调）或 422 字符串 `detail`（接口模型校验），不落库。
  - `PUT /settings` 省略 `ok_standard` 时保留当前已保存标准（首次默认 `any_http`），兼容旧客户端不静默重置。
  - 迁移只补列与默认值，不修改既有行结论、计数或历史。
- 质量目标（如适用）：标准判定不增加探测请求次数与耗时；探测路径 200 严格判定与现有路径相同。
- Oracle：
  - 用户确认的六项决策（2026-12-30）：全局默认+单站覆盖；两档 `any_http`/`http_200`；挑战按状态码走标准；停放始终独立判疑似停止解析；冻结标准不重算历史；先落规格再实现。
  - 既有契约 `webui/API_CONTRACT.md` 网站拨测接口与 `webui/SITE_PROBE_DESIGN.md` 判定矩阵。
  - HTTP 状态码语义：最终响应状态码由跟随重定向后的响应决定（`requests` 行为与现有检查器一致）。

### 验收条件

- AC-01 [MUST] Given 全新数据库，When 读取 `GET /api/v1/site-probes/settings`，Then `ok_standard` 为 `any_http`；When 保存 `ok_standard=http_200`，Then 持久化并在重启/重读后保持；When 提交非法 `ok_standard`，Then 返回 422 且 `detail` 为字符串，保存值不变；When 保存请求省略 `ok_standard`，Then 保留此前已保存的标准。
- AC-02 [MUST] Given 已存在站点，When `PATCH /sites/{id}` 提交 `ok_standard_override=http_200`，Then `SiteView.ok_standard_override` 返回 `http_200`；提交 `inherit`/`any_http` 可恢复；非法值返回 422；批量新增站点与旧库站点默认 `inherit`。
- AC-03 [MUST] Given 探测路径返回不同状态码，When 使用 `http_200` 判定，Then 200 判 `ok`；301/403/404/500 判 `http_status_error`，原因码为 `probe_path_status_error` 且消息包含实际状态码与标准；`head`/`standard` 与 `minimal` 三种探测方式一致；`minimal` 收到非 200 响应仍不补查 DNS。
- AC-04 [MUST] Given 探测路径返回 404/500/403 挑战响应或停放特征，When 使用 `any_http` 判定，Then 未命中停放/投诉时判 `ok`（5xx 保留 `probe_path_http_error` 提示，挑战保留 `http_challenge` 提示）；When 命中停放/投诉特征，Then 判 `suspected_suspended`（两种标准一致）；When `http_200` 下挑战响应非 200，Then 判 `http_status_error` 且保留挑战提示；When 探测路径 200 但首页 500/超时，Then `http_200` 仍判 `ok`（首页只作参考）。
- AC-05 [MUST] Given 全局标准与单站覆盖不同，When 创建轮次，Then 轮次基准标准为全局默认、每个运行项按其站点覆盖解析并冻结；When 轮次运行中修改全局标准或站点覆盖，Then 当前轮次及其结果仍使用冻结标准；When 重试 `probe_error`/未完成项，Then 新轮次沿用原轮次与原运行项冻结标准。
- AC-06 [MUST] Given 轮次/运行项/站点结果已包含 `ok_standard`，When 通过 API 读取轮次快照、持久化轮次详情、轮次列表、站点最新结果、站点历史与分析轮次/站点明细，Then 返回各自冻结的 `ok_standard`；旧库升级后旧行默认 `any_http`，旧结果结论、连续异常与计数不变。
- AC-07 [MUST] Given `http_status_error` 结果，When 计算统计，Then 站点概览该结论计数增加、“需要关注”与“仅看异常”包含该站点、连续异常计数加一、历史分析 `counts.http_status_error` 与 `site_abnormal` 计入该结论、可用率为 `ok / completed` 并相应下降；旧轮次 `counts_json` 缺该键时按 0 返回；重试接口不把 `http_status_error` 视为可重试项。
- AC-08 [MUST] Given 浏览器界面，When 在拨测设置选择默认标准并保存、在站点详情选择单站覆盖并保存，Then 表单回显与总览状态行同步；站点详情与历史显示结果采用的判定标准；站点清单新增“HTTP 状态异常”可点击 KPI 卡片、结论筛选选项与可选“判定标准”列（表格与卡片、旧列偏好按语义锚点迁移）；轮次详情与拨测记录显示新结论计数与标准；导出 CSV 包含标准字段；历史分析筛选、数据表、图表图例与摘要包含新结论。
- AC-09 [MUST] Given 规格、契约、设计文档与测试，When 变更完成，Then `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`DECISIONS.md` 与变更记录同步；后端单测、契约测试、前端构建与浏览器 `probe` 组验收更新并通过；`tools/verify.ps1` 与真实实例门禁结果如实记录。

### 设计说明

- 设计文档：本文档“关键决策”与机制图，长期行为回写 `webui/SITE_PROBE_DESIGN.md`；产品取舍记录于 `webui/DECISIONS.md`。
- 关键决策：
  - 标准与探测方式正交，避免把“是否查 DNS/读正文”与“状态码是否算正常”绑成一个枚举。
  - 新增显式结论 `http_status_error`，不修改旧结论语义，也不把状态异常混入 `web_unreachable`。
  - 冻结标准到轮次/运行项/结果，统计直接使用已存结论；不按当前配置重算历史。
  - 停放/投诉特征仍独立优先判 `suspected_suspended`；挑战响应按状态码走标准。
- 替代方案：
  - 把严格标准并入 `probe_mode`：组合语义混乱、前端与审计字段耦合，不采用。
  - 只增加提示原因不改变 verdict：统计与筛选不变，不满足需求，不采用。
  - 读取时按当前标准重算历史：会改写既有统计与已导出结论，不采用。
  - 仅全局默认：无法按站点差异化，与现有探测方式/路径/出口覆盖模式不一致，不采用。
- 机制图：

```mermaid
flowchart TD
    G["全局设置 ok_standard<br>默认 any_http"] --> R{"站点 ok_standard_override"}
    O["单站覆盖 inherit / any_http / http_200"] --> R
    R -->|非 inherit| D["解析逐项生效标准"]
    R -->|inherit| D2["取全局默认"]
    D --> F["创建轮次时冻结<br>run.ok_standard / item.ok_standard"]
    D2 --> F
    F --> P["探测路径收到最终 HTTP 响应"]
    P --> PK{"命中停放/投诉特征?"}
    PK -->|是| SUS["suspected_suspended<br>与标准无关"]
    PK -->|否| STD{"按冻结标准检查状态码"}
    STD -->|any_http 任意响应| OK["ok"]
    STD -->|http_200 且状态码=200| OK
    STD -->|http_200 且状态码!=200| HSE["http_status_error<br>原因含状态码与标准"]
    HSE --> STORE["写入 item/result.ok_standard<br>counts.http_status_error +1"]
    OK --> STORE2["写入 item/result.ok_standard<br>counts.ok +1"]
```

- 失败与回滚：设置/覆盖非法枚举在写入前拒绝；迁移仅加列带默认值，可回退代码后继续读取旧列且新增列被忽略；不修改既有结果行。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 规格与文档正本更新（设计、契约、FEATURES、DECISIONS） | AC-01~AC-09 | 内容复核与链接/空白检查 | `webui/specs/site-probe-ok-standard.md` 等 | DONE |
| T-02 契约模型、迁移与存储（contracts/db/store） | AC-01,AC-02,AC-05,AC-06 | `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_site_probe_analytics -q` | 93 tests OK | DONE |
| T-03 检查器判定、原因与冻结重试（checker/egress/manager/task/runner） | AC-03,AC-04,AC-05 | 同上（判定矩阵、冻结/重试用例） | 判定矩阵与冻结/重试断言全部通过 | DONE |
| T-04 统计与历史分析适配（store/analytics/api） | AC-06,AC-07 | 同上（统计与分析用例） | 统计/分析/旧库迁移断言全部通过 | DONE |
| T-05 前端设置/站点/列表/轮次/分析/导出适配 | AC-08 | `npm --prefix webui/frontend run build`；`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe --jobs 1` | 构建通过；`BROWSER PASS shots=...cf_ui_accept_x6t0lq9a` | DONE |
| T-06 全量门禁与真实实例验证 | AC-09 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` | `VERIFY PASS`（9 steps）；`live-service` 端口 8600 最新且路由一致 | DONE |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户决策 + 本文 AC-01 | `site_probes/contracts.py`、`manager.py`、`db.py`、`store.py`、路由 | `test_settings_validation_and_persistence`、`test_empty_overview_defaults` | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-02 | 用户决策 + 本文 AC-02 | `contracts.py`、`manager.py`、`db.py`、`store.py`、`SiteProbeSiteDetailDialog.tsx` | `test_ok_standard_override_freeze_retry_and_statistics`；`probe` 组详情覆盖场景 | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-03 | HTTP 状态语义 + 本文 AC-03 | `checker.py`、`egress.py` | `test_ok_standard_http_200_minimal_marks_non_200_without_dns`、`test_ok_standard_http_200_advanced_modes_and_home_reference` | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-04 | 用户决策 + 既有判定矩阵 | `checker.py`、`task.py`、`runner.py` | `test_ok_standard_any_http_keeps_other_status_codes_ok`、`test_ok_standard_challenge_follows_status_and_parking_wins` | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-05 | 冻结语义 + 本文 AC-05 | `manager.py`、`task.py`、`store.py` | `test_ok_standard_override_freeze_retry_and_statistics` | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-06 | 迁移兼容 + 本文 AC-06 | `db.py`、`store.py`、`analytics.py`、`contracts.py` | `test_old_schema_adds_ok_standard_columns_without_rewriting_history`、`test_restart_clears_memory_run_but_keeps_history_and_settings` | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-07 | 统计口径 + 本文 AC-07 | `store.py`、`analytics.py`、`siteProbeLive.ts`、`SiteProbesPage.tsx` | 上述 API 统计断言；`probe` 组严格标准 KPI/筛选/覆盖场景 | `verify.ps1` PASS 2026-12-30 | VERIFIED |
| AC-08 | 本文 AC-08 + `TABLE_DESIGN.md` | 前端拨测组件与共享模块 | `npm run build` + `browser_accept.py --only probe` | `BROWSER PASS` 2026-12-30 | VERIFIED |
| AC-09 | `SPEC_WORKFLOW.md` | 文档、测试、门禁 | 全量 `verify.ps1` 输出 | `VERIFY PASS` 9/9 steps 2026-12-30 | VERIFIED |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-01~AC-07 | 补标准设置/覆盖/判定矩阵/冻结重试/旧库迁移/API 断言，保留既有行为用例 |
| `tests/test_site_probe_analytics.py` | 行为 | AC-06,AC-07 | 补新结论计数、`site_abnormal`、可用率与旧 counts 兼容断言 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py`、`fixtures.py` | 行为/新增覆盖 | AC-08 | 补标准设置/覆盖/KPI/筛选/列/轮次/导出/分析浏览器验收，既有用例按新增字段调整 |
| `webui/specs/site-probe-ok-standard.md` | 规格 | AC-01~AC-09 | 本变更记录 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_site_probe_analytics -q`：Ran 93 tests，OK，exit 0。
  - `npm --prefix webui/frontend run build`：tsc + vite 构建与入口预算检查通过，exit 0。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe --jobs 1`：`BROWSER PASS`，截图目录 `C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_x6t0lq9a`；已检查站点清单 10 张 KPI/列、实时 KPI、轮次完成、站点详情标准覆盖与历史、历史分析数据表/结论构成/轮次站点明细、390 视口截图。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过（后端单测 387 个 OK，Ruff/Pyright/compile 通过，前端构建、api-smoke、live-service、全部浏览器组、whitespace-tracked 通过），总耗时 100.99s。
  - 常驻服务：`serve-webui.ps1 -Restart -Port 8600` 后 `serve-webui.ps1 -Status -RequireFresh -Port 8600` exit 0；保持 127.0.0.1:8600、原配置路径与无口令仅本机模式；`verify.ps1` 的 `live-service` 确认运行实例最新且 117 个 METHOD/path 与 OpenAPI 一致，SPA 首页正常。
  - 浏览器验收探针测试额外覆盖：严格 `http_200` 下状态码异常 `http_status_error` 的 KPI 计数/卡片筛选/详情原因/历史标准标识；单站覆盖 `any_http` 后恢复 `ok` 且历史保留两种标准；设置弹窗默认标准选择与保存、站点详情标准覆盖保存与回显、最新 CSV 与轮次 CSV 判定标准字段。
- 未运行项与原因：未对真实 Cloudflare 账号或真实外部站点发起写入/外网拨测（浏览器组均为 Playwright 拦截 API，符合真实账号边界）；真实外网拨测行为由本地假客户端判定矩阵单测覆盖。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本次为新增行为与契约扩展，旧证据不覆盖新 AC；`tests/test_site_probes.py` 新增判定矩阵、冻结/重试、统计与旧库迁移用例，更新既有默认计数字段断言；`tests/test_site_probe_analytics.py` 更新分析响应新增字段断言；`browser_accept_lib/fixtures.py` 与 `suites/probe.py` 扩展 mock 服务与验收场景，未删弱既有断言。
- 反向检查：全部变更文件可追溯到 AC-01~AC-09 或测试基础设施/文档同步（规格、契约、设计、功能基线、决策与表格/前端说明）；未修改 Cloudflare 引擎、鉴权、部署单元与他模块行为；用户未跟踪的原型 HTML 文件未改动。
