## proxy-availability-table 代理列表可用性检查与批量操作

### 状态

- 状态：VERIFIED（含浏览器 localStorage 发现结果缓存，全量验证通过，用户界面验收通过）
- 日期：2026-12-27
- 风险/等级：T2 / L2；理由与影响面：两处代理列表前端交互与表格化、共享测试队列、发现结果浏览器本地缓存；新增 Cloudflare API 出口代理测试接口 `/api/v1/proxy/test`（只读测试，不改代理配置与内存池），触及接口契约与测试。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[TASK_PROGRESS_DESIGN.md](../TASK_PROGRESS_DESIGN.md)

### 目标与用户结果

- 目标：在“网站拨测 → 出口配置 → 拨测出口代理”和“设置 → 出口代理（Cloudflare API）”两处代理列表中，以表格展示代理并显示“可用性”字段；每个代理可单独检查可用性，检查时只锁定当前条目并显示加载动画；支持复选框勾选后批量测试、启用、停用与删除。
- 用户/角色：在本机 WebUI 维护拨测出口代理或 Cloudflare API 出口代理的运维用户。
- 成功结果：用户能在一张表里看清每个代理地址、启用状态与可用性，逐条或勾选批量发起检查，检查进行中仍可操作其他条目与保存/发现等控件，不出现整块表单被禁用或多余遮罩。

### 范围

- 包含：两处代理列表统一改为紧凑表格（选择、代理、启用、可用性、操作列）；逐条检查与加载动画；非阻塞测试队列（最多 4 并发，逐条回填结果）；表头全选与半选、批量测试所选、批量启用/停用、批量删除、清除选择；“发现本机代理”结果以 localStorage 缓存当前面板结果（候选列表、计数、验证状态、扫描时间与验证开关），刷新/重开页面自动恢复并显示更新时间与距今相对时间，重新扫描覆盖、失败保留旧缓存；云端 API 代理测试接口与后端探活；拨测代理复用既有 `POST /api/v1/site-probes/proxy/test`；配套契约、设计/使用文档、后端与浏览器验收更新。
- 不包含：代理地址在线编辑、SOCKS 支持、测试结果持久化、测试历史列表、批量修改模式、代理排序拖动、主数据表的显示选项/列宽拖动/列序拖动（本表为弹窗/页内紧凑表格）；不改变 Cloudflare 真实账号配置，不新增运行时依赖。
- 后续阶段：无。
- 支持范围：桌面宽屏为主，弹窗/面板窄屏时表格在自身容器内横向滚动，页面不横向溢出；沿用现有 HTTP/HTTPS 代理与浏览器支持。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：测试是只读动作，不保存测试结果、不写审计、不改变代理配置/内存代理池；代理地址与凭据不进入测试错误、日志、响应；逐条结果按当前前端条目稳定 key 关联，条目删除后结果丢弃；拨测代理测试继续按当前 DoH 主解析器经代理查询一次 `example.com` 的 A 记录；Cloudflare API 出口代理测试经代理 HTTPS GET `https://www.cloudflare.com/cdn-cgi/trace`（`trust_env=False`、开启证书校验、连接 3s/读取 5s、后端并发最多 4），返回 HTTP 200 视为可用。
- 错误与恢复：空条目或超过 50 条返回 `400`；单条地址非法、未知 `id` 或代理失败只在该条结果返回 `ok=false` 与摘要错误，不阻塞其他条目；`422` 结构错误保持字符串 `detail`；`401` 鉴权错误；前端测试请求失败保留输入与已有结果并就地提示；组件卸载后忽略迟到结果；测试中允许关闭弹窗/继续操作其他控件。发现结果缓存写在当前浏览器 localStorage（键 `cf-site-probes-proxy-discovery`），损坏/不合法缓存忽略并回退未缓存状态；缓存写入失败不阻断当前页面展示；扫描失败保留旧缓存并就地提示，不写后端配置/数据库/审计。
- 质量目标：单条检查只锁当前条目的检查按钮并显示旋转加载动画；其他条目的开关/检查/删除、勾选与批量操作、添加、发现、保存、关闭等不被测试状态禁用；表格在默认与最小宽度下表头、状态、按钮与截断文本不越界，完整地址/错误可经 `title`/可访问名称取得；`prefers-reduced-motion` 下不旋转但保留状态文本。
- Oracle：用户确认的范围与交互（两处都改、只锁当前条目不锁其他操作、批量测试+启用/停用+删除、表格化+可用性字段+加载动画）；[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 出口配置与连通性测试规则；[API_CONTRACT.md](../API_CONTRACT.md) 拨测代理连通性测试与通用错误约定；[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[TASK_PROGRESS_DESIGN.md](../TASK_PROGRESS_DESIGN.md) 紧凑表格协议；既有 `services/proxy.py` 脱敏与校验边界。

### 验收条件

- AC-01 [MUST] Given 用户在任一出口配置/出口代理列表中有若干代理，When 页面渲染，Then 列表以 `<table>` 表格展示且包含选择、代理、启用、可用性、操作列；无代理时显示空态文案；容器窄时表格在自身滚动容器内横滚，页面不横向溢出。
- AC-02 [MUST] Given 某代理尚未测试或已有结果，When 用户点击该行“检查”/“重测”，Then 仅该行可用性单元格显示旋转加载动画与“检查中…”，其他行已有结果保留；完成时该行显示“可用 · Nms”或“不可用：原因”，可再次重测，并更新“上次测试”时间。
- AC-03 [MUST] Given 某个代理正在测试，When 用户查看并操作界面其他控件，Then 仅正在测试条目的检查操作被转成加载状态；其他条目的开关/检查/删除、复选框、批量可用操作、添加、发现、保存、默认出口选择和弹窗关闭均保持可用；不出现全面板禁用、遮罩或额外弹窗。
- AC-04 [MUST] Given 代理列表有若干条目，When 用户勾选行复选框或表头全选，Then 表头复选框正确呈现全选/半选/未选；批量条显示“已选 N 项”且不因勾选推动表格行；批量条提供“测试所选 / 启用 / 停用 / 删除 / 清除选择”，且只作用于已选条目；批量测试跳过进行中条目并按最多 4 并发逐条回填结果。
- AC-05 [MUST] Given 拨测出口配置有草稿或已保存代理，When 用户逐条或批量测试，Then 前端对每个条目调用 `POST /api/v1/site-probes/proxy/test`（携带条目 `id` 或新增 `url` 与当前 `doh_provider`），结果按条目展示且不保存；地址脱敏，凭据不出现在界面、响应或错误中。
- AC-06 [MUST] Given Cloudflare API 出口代理列表有已保存条目或新增草稿地址，When 用户逐条或批量测试，Then 前端对每个条目调用 `POST /api/v1/proxy/test`；可用时返回 `results[{index,id,ok,elapsed_ms,error}]` 与 `checked_at`；未知 `id`、非法地址或探活失败仅该条 `ok=false`；不保存、不写审计、不改变代理配置或内存代理池，不返回地址与凭据；空列表或超过 50 条返回 `400`；未认证返回 `401`；结构非法返回字符串 `detail` 的 `422`。
- AC-07 [MUST] Given 正在测试的条目被删除、被保存替换 key 或弹窗关闭/组件卸载，When 迟到响应返回，Then 不写回已删除条目，不产生控制台/页面错误，进行中的其他测试不受影响。
- AC-08 [MUST] Given 两处界面完成改造，When 运行后端单测、前端构建与浏览器拦截验收，Then 代理表格列/半选/逐条测试加载动画/非阻塞/批量操作/校验/保存/脱敏路径通过；既有设置与拨测流程不回归。
- AC-09 [MUST] Given 实现完成，When 检查文档与契约，Then `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`TABLE_DESIGN.md`、`README.md` 与 `frontend/README.md` 同步描述新表格、逐条/批量测试、`/api/v1/proxy/test` 与发现结果缓存。
- AC-10 [MUST] Given 用户在出口配置页完成一次“发现本机代理”扫描，When 结果返回或刷新/重开页面，Then 浏览器 localStorage 记录候选列表、`discovered`/`skipped`/`verified`、扫描时间与验证开关；刷新/重开后自动恢复发现面板（不自动重扫），显示“更新时间：相对时间（本地时间）”且相对时间停留期间定时更新；再次点击“发现本机代理”重新扫描并覆盖缓存；扫描失败保留上次缓存并显示错误；损坏或不合法缓存被忽略；后端不保存发现结果、不写审计、不改变配置。

### 设计说明（如适用）

- 设计文档/ADR：沿用 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 与 [API_CONTRACT.md](../API_CONTRACT.md)；本变更记录补充实现取舍。
- 共享前端模块：`src/shared/useProxyTable.ts` 提供勾选状态与最多 4 并发的逐条测试队列（按稳定 key 关联加载、结果与 checked_at，删除/卸载时丢弃迟到结果）；`src/components/ProxyTable.tsx` 复用 `zone-result-table` 紧凑表格协议与 `checkbox-hit`、`switch`、Lucide 图标，渲染逐条测试与常驻批量条；两处父组件只保留各自的持久化/草稿/发现/保存逻辑。
- 后端：`services/proxy.py` 新增 Pydantic 测试请求/响应与只读探活函数，使用线程池最多 4 并发，复用既有 URL 校验与脱敏边界；`routers/proxy.py` 仅做鉴权、模型校验与错误映射。选择探活 `cdn-cgi/trace` 而不是验证 Cloudflare API token 权限，以区分“代理不可达”和“账号凭据问题”。
- 替代方案：前端调用批量接口一次性返回全部结果实现更简单，但长批次只能在结束时显示结果、超时风险高且一个请求影响所有选中条目；采用逐条请求队列可让每个条目独立完成与回填，同时通过前端并发上限控制对后端的压力。测试不加入主数据表显示选项/列宽拖动，因为弹窗与页内代理池属于紧凑表格场景。

```mermaid
sequenceDiagram
    participant U as 用户
    participant T as ProxyTable
    participant Q as 测试队列(≤4)
    participant A as 后端测试接口
    participant R as 状态/DOM
    U->>T: 点击某行“检查”或“测试所选”
    T->>Q: 入队目标条目(key)；仅目标行标记 testing
    Q->>A: 逐条请求(id 或草稿 url)
    Note over T,R: 其他条目与开关/添加/发现/保存保持可操作
    A-->>Q: ok/elapsed_ms/error/checked_at
    Q->>R: 按 key 回填结果，移除 loading
    R-->>U: 可用/不可用 + 上次测试时间；可继续重测
```

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 契约与规格 | AC-06, AC-09 | 更新 `API_CONTRACT.md` 运行时出口代理测试章节与本文 AC | 文档 diff | PASS |
| T-02 后端 `/api/v1/proxy/test` | AC-06 | `uv run --locked python -X utf8 -m unittest tests.test_webui_proxy tests.test_webui_api_paths -v` | 20 tests OK；全量 `test_webui_proxy` 13 tests | PASS |
| T-03 共享测试队列与代理表格 | AC-01..AC-04, AC-07 | 前端构建与核心浏览器流程 | `npm --prefix webui/frontend run build` 通过；`core`/`probe` 浏览器组通过 | PASS |
| T-04 两处界面接线 | AC-01..AC-05, AC-07 | `probe`、`core`、`responsive` 浏览器组；1440/390 表格边界量测 | `MEASURE PASS`；截图见证据路径 | PASS |
| T-05 文档同步与全量验证 | AC-08, AC-09 | `tools/verify.ps1`；真实实例只读走查 | `VERIFY PASS` 9/9；真实实例 `REAL PASS` | PASS |
| T-06 发现结果 localStorage 缓存 | AC-10 | `probe` 浏览器组刷新恢复/不自动重扫/失败保留缓存；损坏缓存真实实例走查；全量 `tools/verify.ps1` | `probe` 通过；`VERIFY PASS` 9/9；真实实例 `REAL PASS` | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认表格化；TABLE_DESIGN 紧凑表格协议 | `ProxyTable.tsx`、共享样式 | `core`/`probe` 表头断言；1440/390 量测 `MEASURE PASS` | 2026-12-27 工作区 | PASS |
| AC-02 | 用户确认可用性字段与加载动画 | `ProxyTable.tsx`、`useProxyTable.ts` | `core`/`probe` 挂起请求下 spinner、结果回填与上次测试时间 | 2026-12-27 工作区 | PASS |
| AC-03 | 用户确认只锁当前条目不锁其他操作 | `useProxyTable.ts`、父组件状态拆分 | `core`/`probe` 测试中其他控件 `is_disabled()==False` 断言 | 2026-12-27 工作区 | PASS |
| AC-04 | 用户确认批量复选框操作 | `ProxyTable.tsx`、`useProxyTable.ts` | `core`/`probe` 全选、半选、批量测试/启停/删除/清除选择 | 2026-12-27 工作区 | PASS |
| AC-05 | SITE_PROBE_DESIGN 连通性测试；API_CONTRACT 拨测代理测试 | `SiteProbeEgressPanel.tsx` | `probe` 单条请求载荷、结果/脱敏与批量测试请求计数 | 2026-12-27 工作区 | PASS |
| AC-06 | 本文 Oracle 与 API_CONTRACT 新章节 | `services/proxy.py`、`routers/proxy.py` | `test_webui_proxy` 13 tests（含探活分类、只读不写审计、鉴权与 422 字符串） | 2026-12-27 工作区 | PASS |
| AC-07 | 异步迟到结果与卸载边界 | `useProxyTable.ts`、组件卸载保护 | `core` 测试中删除条目后迟到结果不恢复、无页面错误 | 2026-12-27 工作区 | PASS |
| AC-08 | 轻量 SDD 验证要求 | 测试与构建 | `tools/verify.ps1` `VERIFY PASS` 9/9；348 backend tests | 2026-12-27 工作区 | PASS |
| AC-09 | 文档同步约束 | 各正本文档 | 文档 diff 检查与 `whitespace-tracked` PASS | 2026-12-27 工作区 | PASS |
| AC-10 | 用户确认浏览器 localStorage 缓存当前面板结果；SITE_PROBE_DESIGN 发现缓存说明 | `shared/proxyDiscovery.ts`、`SiteProbeEgressPanel.tsx` | `probe` 刷新恢复、不重扫、失败保留缓存与更新时间断言；真实实例损坏缓存忽略走查 | 2026-12-27 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_webui_proxy.py` | 行为 | AC-06 | 新增测试接口契约、逐条错误、脱敏、鉴权与探活分类；保留原代理保存用例 |
| `tests/test_webui_api_paths.py` | 行为 | AC-05, AC-06 | 增加前端 `/api/v1/proxy/test` 路由一致性断言 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-05, AC-06, AC-08 | 新增 `/api/v1/proxy/test` mock，保持既有 fixture 行为 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为/重构 | AC-01..AC-04, AC-06 | 适配表格选择器并新增逐条加载/非阻塞/批量操作覆盖 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/重构 | AC-01..AC-05, AC-10 | 适配表格选择器并新增拨测代理逐条/批量检查、加载态、发现缓存刷新恢复与失败保留覆盖 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_webui_proxy tests.test_webui_api_paths -v` → 20 tests OK。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `340.06 kB`（gzip `103.61 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only core,probe,responsive`（带截图）→ `BROWSER PASS`；截图目录 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_3hdbrhwo`。
  - 追加发现缓存后：`npm --prefix webui/frontend run build` 通过（入口 JS `340.06 kB` / gzip `103.60 kB`）；`browser_accept.py --only probe --no-shots` 通过；`tools/verify.ps1` → `VERIFY PASS`，9/9 步骤通过（backend-unittest 348 tests OK、backend-ruff、backend-pyright 0 errors、frontend-build、api-smoke、live-service 端口 8600 最新且路由一致、visual-accept 全组通过、whitespace-tracked）；日志 `C:/Users/Administrator/AppData/Local/Temp/opencode/verify_proxy_availability_v2.log`。
  - 表格边界量测（复用浏览器验收夹具拦截 `/api/v1`，脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/measure_proxy_table.py`，输出 `MEASURE PASS`）：
    - 出口代理弹窗 1440：表格宽 `584px`，列宽 `36/228/58/220/42px`，行高 `36.5–37px`；表头无重叠/溢出，单元格子元素无越界，长地址截断且保留 `title`，页面横向溢出 `-15`（无溢出）。
    - 出口代理弹窗 390：表格容器 `clientWidth=327`、`scrollWidth=540`，仅容器内横滚；表头/子元素无越界；页面无横向溢出。
    - 拨测出口配置 1440：表格宽 `1021px`，列宽 `36/665/58/220/42px`，行高 `36.5–37px`；表头与单元格无越界。
    - 拨测出口配置 390：表格容器 `clientWidth=271`、`scrollWidth=540`，仅容器内横滚；页面无横向溢出。
    - 列宽把手、列序拖动、显示选项：紧凑表格不提供（按 TABLE_DESIGN / TASK_PROGRESS_DESIGN 紧凑表格协议），标为不适用。
    - 证据截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/proxy_table_evidence/{proxy_table_1440.png,proxy_table_390.png,egress_table_1440.png,egress_table_390.png}`。
  - 发现缓存夹具走查（脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/discovery_cache_check.py`）：`DISCOVERY CACHE PASS calls_before=1 calls_after=1`，刷新后恢复“发现 4 个本机候选（未验证可用性，按可用处理） · 更新时间：刚刚（12/27 22:23）”且未重复调用发现接口；截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/proxy_table_evidence/discovery_cache_restored_1440.png`。
  - 真实常驻实例只读走查（脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_instance_check.py`）：`serve-webui.ps1 -Restart -Port 8600` 后 PID `14644`，保持 `127.0.0.1:8600`、配置文件 `C:/Users/Administrator/Desktop/deploy_configs/cf_config.csv` 与免口令模式；`-Status -RequireFresh` 通过；真实 `/probes` 出口配置表格渲染已保存拨测代理（走查时 1 条）、表头 `代理/启用/可用性/操作`、批量条默认未选择，顶栏出口代理弹窗空态渲染正常；最新资产 `index-iDLbJmzt.js`；页面包含“结果缓存在当前浏览器 / 更新时间”说明；写入损坏的 localStorage 缓存并刷新后忽略缓存、不恢复验证开关、不显示陈旧发现结果；无控制台错误；截图 `real_egress_table_1440.png`、`real_proxy_dialog_1440.png`；服务保持运行。
- 未运行项与原因：真实外网逐条可用性测试与真实 Cloudflare API 出口代理测试需经用户实际代理环境验证，未在自动化中发起真实外网请求（避免依赖网络与上游波动）；用户界面验收待确认。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建规格；既有拨测设计记录中的代理测试 UI 描述由本次实现替换；旧测试选择器（`.proxy-edit-item` / `.site-probe-proxy-item` / `.site-probe-proxy-test` 与“测试连通性”文案）随表格化更新为 `data-proxy-*` / `.proxy-table` / `.proxy-availability`，断言强度提升（新增加载态、非阻塞、批量操作、迟到结果与契约探活分类）。
- 反向检查：后端（`services/proxy.py`、`routers/proxy.py`）→ AC-06；测试（`tests/test_webui_proxy.py`、`tests/test_webui_api_paths.py`、`webui/frontend/tests/browser_accept_lib/{fixtures.py,suites/core.py,suites/probe.py}`）→ AC-01..AC-08、AC-10；前端（`shared/useProxyTable.ts`、`shared/proxyDiscovery.ts`、`components/ProxyTable.tsx`、`components/ProxySettingsDialog.tsx`、`components/site-probes/SiteProbeEgressPanel.tsx`、`api/hooks/meta.ts`、`types/api.ts`、`styles/{dialogs-tables.css,site-probes.css}`）→ AC-01..AC-07、AC-10；文档（`webui/API_CONTRACT.md`、`webui/SITE_PROBE_DESIGN.md`、`webui/USAGE.md`、`webui/FEATURES.md`、`webui/DECISIONS.md`、`webui/TABLE_DESIGN.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/frontend/README.md`、本文）→ AC-09、AC-10；既有未跟踪原型文件 `webui/frontend/prototype/site-probes-redesign.html` 与任务期间新出现的未跟踪文件 `webui/specs/site-probe-fast-default.md` 均未改动。
