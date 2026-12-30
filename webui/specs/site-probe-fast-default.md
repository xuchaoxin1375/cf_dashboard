> 注：2026-12-30 后续变更 [site-probe-5xx-recheck.md](site-probe-5xx-recheck.md) 调整了 `minimal` 对无挑战 5xx 的补查与 `any_http` 对 5xx 的判定；本记录保留当时历史。

## site-probe-fast-default 拨测默认快速探测与可按站点配置健康路径

### 状态

- 状态：VERIFIED
- 日期：2026-12-27
- 风险/等级：T2 / L2；理由与影响面：网站拨测默认探测方式、探测路径、反爬处理、并发设置与站点/轮次接口字段变化，触及后端领域包、SQLite 增量迁移、API 契约、拨测设置/站点详情/轮次展示与测试；不改变 Cloudflare 引擎调用链与真实账号边界。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：把网站拨测的默认检测改为**轻量、省流量、可大规模并发**的快速探测；默认只检测 DNS 解析与单个快速 HTTP 路径，不请求首页；支持按站点配置后端健康检查路径；把首页查看来回真实浏览器与显式可选探测，不再作为默认检测项目。
- 用户/角色：需要长期监测大量站点、快速确认域名解析与 Web 服务是否可达的运维用户。
- 成功结果：
  - 默认轮次不请求首页、不下载响应正文，只做 DoH 与一次快速路径探测；WordPress 等慢站或带 JavaScript 挑战的站点不会拖慢默认轮次，也不会因首页挑战影响结论。
  - 快速探测路径默认 `/robots.txt`，单个站点可改为自己的健康检查路径（如 `/health`、`/healthz`），轮次按站点冻结并记录实际路径。
  - 需要查看真实页面时，站点清单与站点详情提供“打开网站”外链，在浏览器新标签页打开，仍由真实浏览器处理 JavaScript 挑战。
  - 轮次并发可在拨测设置中调整，默认 32、范围 1 到 200，创建轮次时冻结；大规模站点可以更快完成一轮探测。
  - 需要首页参考的用户仍可显式选择 `head` 或 `standard` 探测方式，但它们不再是默认值，并在界面明确提示开销与反爬挑战影响。

### 范围

- 包含：
  - 默认探测方式改为 `minimal`（界面名称改为“快速（仅 DNS + 探测路径）”，默认值）。
  - 默认快速探测路径 `/robots.txt`；站点增加可选 `probe_path_override`，留空跟随默认，支持单站健康检查路径覆盖与校验。
  - 快速路径与 `head` 模式只读取响应头，不读取正文；`HEAD` 收到 405/501 或无响应的非超时错误时同协议回退 `GET` 一次并只取响应头即关闭；`standard` 仅在显式启用时读取正文前 64KB。
  - 首页探测保持可选：仅当全局或单站显式选择 `head`/`standard` 时才请求首页，结果继续只作参考、不改变站点结论。
  - 反爬与 JavaScript 挑战只做识别和说明：不执行 JavaScript、不引入无头浏览器、不破解或绕过挑战；任何 HTTP 响应按可达处理，明确挑战信号写入结果原因。
  - 站点清单与站点详情新增“打开网站”外链（`target="_blank"`、`rel="noopener noreferrer"`），只做客户端跳转，不作为检测项。
  - 新增 `probe_concurrency` 拨测设置（默认 32、范围 1 到 200），写入设置、轮次快照与审计，执行器按轮次冻结值创建线程池；旧轮次按 4 展示或回退。
  - 更新接口契约、增量迁移、设计/使用/功能/决策文档与后端/前端/浏览器验收。
- 不包含：
  - 不引入 Playwright、Selenium、无头浏览器或 JavaScript 引擎执行首页挑战，不自动处理验证码；不把浏览器打开包装成后台“首页探测”。
  - 不改变结论优先级 `probe_error > suspected_suspended > dns_error > web_unreachable > ok`、DoH 主备切换、代理出口模型、单活动轮次、取消与重试语义。
  - 不提供全局健康检查路径模板、批量按路径导入、单站独立拨测间隔、多地域探针、告警通知或自动同步 Cloudflare 域名。
  - 不扩大站点支持范围：仍不支持非标准端口与路径站点，健康检查路径只能是同主机下的路径，不能填写完整 URL 或改 Host。
- 后续阶段：无；若后续出现统一健康路径或批量配置需求，再在现有单站覆盖字段上扩展全局默认模板，不改变本方案默认路径语义。
- 支持范围：沿用当前单机单进程 WebUI、SQLite 持久化与既有浏览器支持；桌面宽屏为主，窄屏行为沿用站点清单与详情弹窗现有约定。

### 约束与正确结果依据（Oracle）

- 用户确认的需求（2026-12-27 会话）：部分站点有反爬处理，必须通过 JavaScript 挑战才能打开首页，简单 HTTP 无法通过；WordPress 等站点首页较慢，首页探测开销过大；首页/浏览器打开不能作为默认检测项，可提供新标签页或浏览器打开站点的跳转功能；默认检测 `robots.txt` 或后续由后端提供的健康检查路径即可满足快速探测；目标是轻快、省流量并支持大规模并发快速探测。
- 状态/权限/数据不变量：
  - 默认配置、未保存设置与未覆盖站点必须解析为 `probe_mode=minimal`，默认轮次不得主动请求首页路径 `/`；探测路径跟随重定向产生的最终 URL 按现有规则记录。
  - 快速探测路径按“单站 `probe_path_override` > 默认 `/robots.txt`”解析；路径必须以 `/` 开头，只允许路径字符，禁止 scheme、host、`//` 开头、查询串、片段、userinfo 与控制字符，长度上限 200，非法返回 `400`；轮次创建时冻结每项生效路径。
  - 默认快速探测与 `head` 模式不读取响应正文，只读响应头；`standard` 读取前 64KB 仅限显式选择；DoH 响应体为解析必需的小报文，不受此限制。
  - 任何 HTTP 响应（含 3xx、4xx、5xx、405、501、挑战页）都视为 Web 可达；5xx 或检测到挑战信号只追加原因提示，不改变 `ok` 结论，也不触发重试。
  - 挑战识别采用明确信号（如响应头 `cf-mitigated: challenge`，或显式正文读取时的常见挑战页面标记）；无法仅凭响应头确认的页面不猜测，按普通 HTTP 响应记录；无论是否识别为挑战，都不执行脚本、不绕过。
  - “打开网站”是前端链接动作，不发起后端请求、不创建轮次、不写站点结果/历史/审计，也不改变选择与排序状态。
  - 并发数必须为 1 到 200 的整数；创建轮次时冻结并发值，重试沿用原轮次冻结值；执行器实际并发不超过目标数与冻结值；旧轮次缺少并发字段时按 4 兼容展示。
  - 结果与历史仍不保存响应正文、代理地址与凭据；旧历史记录的 `robots` 结果键继续可读。
- 错误与恢复：无效并发数、无效探测路径、无效探测方式返回 `400` 与字符串 `detail`；单站请求错误仍按现有错误分类与超时规则收敛；取消、重试、重启恢复、30 天清理与定时调度语义不变；代理需要校验规则不变。数据库采用增量补列，旧表数据与旧轮次快照保留；修改全局默认迁移只执行一次，之后用户手动选择 `head`/`standard` 不被重置。
- 质量目标：2000 个站点的一轮默认快速探测在常规网络下显著快于 4 并发方案，且不再产生任何首页请求与首页正文流量；具体耗时以实现后用模拟延迟基准与常规网络抽样测量为准，不把估算写成已验证结果。界面在 1280 宽度与窄屏下无页面级横向溢出；外链可键盘聚焦并有明确可访问名称。
- Oracle：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 既有判定矩阵、轮次状态机、出口与权限规则；[API_CONTRACT.md](../API_CONTRACT.md) 网站拨测接口与统一错误约定；[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md) 轻量规格交付规则；本记录“用户确认的需求”与验收条件。

### 验收条件

- AC-01 [MUST] Given 新库或未保存过拨测设置，When 读取拨测默认设置并创建轮次，Then `probe_mode` 为 `minimal`（界面显示为默认快速方式），站点结果与轮次快照记录该生效方式，且轮次执行过程对未显式启用首页探测的站点不主动请求首页路径 `/`。
- AC-02 [MUST] Given 站点未配置或配置了健康检查路径，When 发起轮次，Then 生效探测路径按“单站覆盖 > `/robots.txt`”解析并冻结到运行项与结果；合法路径如 `/healthz` 被实际请求，非法路径（完整 URL、`//host`、查询串、片段、空白或控制字符、超过 200 字符）在保存站点覆盖时返回 `400` 且不落库。
- AC-03 [MUST] Given 默认快速探测或 `head` 模式请求探测路径/首页，When 服务器返回响应，Then 客户端只读取响应头并在需要回退 `GET` 时立即关闭响应不读取正文；`HEAD` 返回 405/501 或连接/TLS/重定向/请求错误时同协议回退 `GET` 一次且不下载正文；超时直接尝试下一协议；`standard` 仅在显式启用时读取正文前 64KB。
- AC-04 [MUST] Given 存在 `head` 与 `standard` 可选探测方式，When 用户显式设置全局默认或单站覆盖，Then 首页参考探测仍可按现有规则执行且只作参考、不影响站点结论；设置弹窗与站点详情明确标注它们不是默认、会增加耗时或流量，并提示 JavaScript 挑战页面只作参考。
- AC-05 [MUST] Given 探测响应带明确反爬/JavaScript 挑战信号（如 `cf-mitigated: challenge`）或可选首页正文命中常见挑战页标记，When 完成该项探测，Then 该项仍按 HTTP 可达处理并写入挑战说明原因，不标记为 `web_unreachable`/`probe_error`、不自动重试；探测客户端不引入浏览器自动化、JavaScript 执行或挑战绕过逻辑。
- AC-06 [MUST] Given 站点清单行、卡片与站点详情，When 用户点击“打开网站”，Then 在前端新标签页打开 `https://{host}/`（携带 `noopener noreferrer`），不调用后端接口、不创建轮次、不改站点结果/历史/审计；键盘可聚焦且不触发勾选行。
- AC-07 [MUST] Given 拨测设置中并发数为 1 到 200 的整数，When 保存并创建轮次，Then 设置持久化、轮次快照与审计记录冻结并发值，执行器按该并发执行且不超过目标数；非法值（非整数、小于 1、大于 200）返回 `400`；取消、重试与重启恢复沿用既有语义，重试沿用原轮次冻结并发。
- AC-08 [MUST] Given 旧版本数据库包含 `site_probe_*` 表与已落库的全局 `probe_mode='head'`，When 升级初始化，Then 增量补列成功、旧数据与轮次快照保留，旧全局默认 `head` 一次性迁移为 `minimal`，单站显式 `head`/`standard` 覆盖保留；迁移后用户再次手动选择 `head` 不会被后续启动重置；旧轮次详情正常展示（缺并发时按 4）。
- AC-09 [MUST] Given 方案实现完成，When 运行受影响后端测试、前端构建、浏览器拦截验收与文档检查，Then 默认快速探测/路径覆盖/只读响应头/挑战提示/外链/并发/迁移的契约与界面断言通过，既有站点清单、轮次、取消重试、代理与联动流程不回归，`SITE_PROBE_DESIGN.md`、`API_CONTRACT.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`README.md` 与 `webui/README.md` 同步更新且本记录状态与证据回写。

### 设计说明（如适用）

- 设计文档/ADR：以 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 与 [API_CONTRACT.md](../API_CONTRACT.md) 为正本；本记录补充本次变更的方案、字段与迁移取舍，实现并验收后再把长期行为回写正本。
- 探测方式与默认值：

| 方式 | 默认 | 行为 | 流量与适用场景 |
| --- | --- | --- | --- |
| `minimal` | 是（默认） | DoH 解析 + 单个快速路径（默认 `/robots.txt` 或单站健康路径）头探测，跳过首页 | 只读响应头、不请求首页；大规模长期拨测与快速可达性检查 |
| `head` | 否（显式覆盖） | 快速路径头探测 + 首页 `HEAD` 头探测，回退 `GET` 也不读正文 | 需要首页参考状态/耗时但不想下载正文时手动启用；仍可能被慢站与 JavaScript 挑战影响 |
| `standard` | 否（显式覆盖） | 快速路径与首页 `GET`，读取正文前 64KB 做停放/投诉关键词检测 | 需要正文停放特征时手动启用，流量与耗时最高 |

- 快速路径解析与请求约束：
  - 路径在站点视图与运行项中以 `probe_path_override`（配置）和 `probe_path`（生效值）表达，轮次创建时冻结到运行项，结果阶段记录实际 `path`。
  - 结果结构保留既有 `robots` 键承载快速路径阶段以兼容旧历史与导出，并新增阶段 `path` 字段；界面列与详情按生效路径展示“探测路径”，不再把自定义健康路径显示为 `robots.txt`。旧原因码 `robots_http_error` 保持可读，新结果可使用 `probe_path_http_error` 并在界面统一展示为探测路径 5xx 提示。
  - 请求方法、HTTPS 到 HTTP 回退、最多 5 跳重定向、证书校验、`trust_env=False`、UA 与 Accept 头沿用现有约束；路径不允许改变 Host。
- 反爬与 JavaScript 挑战：
  - 默认探测不依赖页面渲染；只要探测路径返回任一 HTTP 响应即确认 Web 可达，挑战拦截不会把站点判为不可达或探测失败。
  - 识别到明确挑战信号时在原因中标注“反爬/JavaScript 挑战响应，未执行脚本”；不保存正文，不重试，不增加浏览器依赖。真实页面效果由用户点击“打开网站”在浏览器中查看。
- 打开网站：
  - 站点清单行/卡片与站点详情提供“打开网站”外链，地址为规范化主机的 `https://{host}/`，新标签页打开；它只是人工查看入口，不参与自动拨测、不写结果，也不备用浏览器代理或服务端请求。
- 并发设置与冻结：
  - `site_probe_settings.probe_concurrency` 默认 32、范围 1 到 200；`site_probe_runs` 记录轮次冻结并发；`RunSnapshot` 返回并发；`POST /runs` 与重试使用冻结值，运行中修改只影响后续新轮次。
  - 单站仍按 DoH → 快速路径 →（可选）首页顺序执行；本轮不并行化单站内 A/AAAA 查询，避免增加单站请求复杂度；并发上限受运行环境网络与 DoH 服务限流影响，遇到限流/失败仍按现有 `probe_error` 分类与重试流程处理。
- 接口与数据变更摘要：
  - `GET/PUT /api/v1/site-probes/settings` 增加 `probe_concurrency`；`probe_mode` 默认值变为 `minimal`。
  - `SiteView`、站点详情更新 `PATCH /sites/{site_id}` 增加 `probe_path_override` 与生效 `probe_path`；轮次项/结果增加生效 `probe_path` 与阶段 `path`；`HttpStageView` 增加 `path`。
  - `POST /sites/bulk` 维持既有主机与来源字段，不新增路径列；路径在站点详情中单站维护。
  - `site_probe_sites` 增 `probe_path_override`；`site_probe_settings` 增 `probe_concurrency`；`site_probe_runs` 增 `concurrency`；`site_probe_run_items` 增 `probe_path`（或等价冻结字段）；所有旧库按增量补列迁移。
- 迁移与回滚：初始化补列时一次性把旧库全局 `probe_mode='head'` 迁移为 `minimal`，单站 `probe_mode_override` 不改；新列有默认值，旧版本可继续读取旧列/旧表而忽略新列，回滚只需回退应用代码，无需删列或改历史数据。
- 替代方案与取舍：
  - 用无头浏览器解决首页 JavaScript 挑战会增加依赖、内存与耗时，且违背轻量省流量目标；不采用，改为真实浏览器手动打开外链。
  - 固定 4 并发实现简单但无法满足大规模快速探测；采用可配置并发并冻结到轮次，兼顾默认速度与不同网络/DoH 限额。
  - 同时请求 `robots.txt` 与健康路径会翻倍请求；采用单一生效路径（单站覆盖优先），保持每站默认只需一次快速 HTTP 请求。
  - 仅靠首页状态判定可达会被慢站与反爬拖累；继续以 DNS 与快速路径作为判定依据，首页只作显式可选的参考信息。

```mermaid
flowchart TB
    START["创建轮次<br>冻结 DoH / 出口 / 方式 / 路径 / 并发"] --> DNS["DoH 解析 A/AAAA<br>主备切换"]
    DNS -->|"NXDOMAIN / 无记录"| SUSP["疑似停止解析"]
    DNS -->|"SERVFAIL / REFUSED"| DNSERR["解析异常"]
    DNS -->|"解析到记录"| PATH["头探测生效路径<br>默认 /robots.txt 或单站健康路径"]
    PATH -->|"任一 HTTP 响应"| REACH{"HTTP 5xx 或挑战信号？"}
    REACH -->|"是"| WARN["可达并记录原因提示"]
    REACH -->|"否"| OK["正常"]
    PATH -->|"HTTPS 与 HTTP 均无响应"| UNREACH["无法访问"]
    OK --> OPT{"显式启用首页探测？"}
    WARN --> OPT
    OPT -->|"否（默认）"| SAVE["写入结果与轮次快照"]
    OPT -->|"是（head / standard）"| HOME["首页参考探测<br>不改结论"]
    HOME --> SAVE
```

- 图说明：默认路径在 DNS 与一次头探测后就得出可达性结论；只有显式启用 `head`/`standard` 时才增加首页参考阶段，反爬挑战与 5xx 只记录原因不改变 `ok` 判定。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 契约与方案确认 | AC-01..AC-09 | 评审本文档并更新 `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md` 变更说明 | 文档 diff | PASS |
| T-02 后端快速默认、路径覆盖与头探测 | AC-01..AC-05 | 后端单测覆盖默认方式、路径校验/冻结、无正文读取、HEAD 回退、挑战原因与首页可选语义 | `tests.test_site_probes` 69 tests OK；`ruff`/`pyright` 通过 | PASS |
| T-03 并发设置、冻结与迁移 | AC-07, AC-08 | 后端契约/存储/迁移测试与模拟延迟并发执行测试 | `tests.test_site_probes`、`tests.test_db_migrate` 通过 | PASS |
| T-04 前端设置、站点详情、外链与轮次展示 | AC-01, AC-02, AC-04..AC-07 | 前端构建、浏览器拦截验收（默认快速、路径编辑校验、新标签外链、并发校验、既有流程回归） | `npm run build` 通过；`browser_accept.py --only probe` `BROWSER PASS` | PASS |
| T-05 文档同步与全量验证 | AC-09 | 实现后同步设计/契约/使用/功能/决策文档并运行 `tools/verify.ps1`、真实实例只读走查 | `tools/verify.ps1` `VERIFY PASS` 9/9（356 backend tests）；真实实例 8600 只读走查通过 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认默认不含首页；本文“探测方式与默认值” | `site_probes/contracts.py`、`checker.py`、`store.py`、设置与站点页 | `test_default_mode_is_minimal_and_skips_home`、`test_empty_overview_defaults`、`test_run_all_history_and_audit`；`probe` 浏览器默认设置与轮次断言 | 2026-12-27 工作区 | PASS |
| AC-02 | 用户确认可提供健康检查路径；本文路径校验规则 | `normalize.py`、`checker.py`、`manager.py`、`SiteProbeSiteDetailDialog.tsx` | `test_normalize_probe_path_validation`、`test_site_probe_path_override_validation_freeze_and_retry`、`test_custom_probe_path_is_recorded_and_headers_only`；浏览器路径校验与保存 | 2026-12-27 工作区 | PASS |
| AC-03 | 轻快省流量目标；现有轻量 HEAD 规则 | `checker.py`、`RequestsProbeClient` | `test_requests_probe_client_read_body_false_skips_content`、`test_head_mode_falls_back_to_get_on_connection_error_not_timeout`、`test_minimal_mode_skips_home_and_writes_reason` | 2026-12-27 工作区 | PASS |
| AC-04 | 首页只作可选参考；用户确认不作为默认检测 | `contracts.py`、`checker.py`、`SiteProbeDialogs.tsx` | `test_ok_site_records_dns_and_http`、`test_home_timeout_and_5xx_do_not_fail_site` 与设置界面对比提示断言 | 2026-12-27 工作区 | PASS |
| AC-05 | 反爬/JavaScript 挑战需求；不绕过边界 | `checker.py`、结果原因渲染 | `test_challenge_header_is_reachable_with_reason_and_no_retry`、`test_standard_mode_detects_challenge_body_marker`、`test_optional_home_challenge_is_reference_only_with_head_mode` | 2026-12-27 工作区 | PASS |
| AC-06 | 用户确认可提供新标签浏览器打开 | 站点清单/卡片与详情组件 | `probe` 浏览器组断言行/详情外链 `href`/`target`/`rel` 且不触发拨测 | 2026-12-27 工作区 | PASS |
| AC-07 | 大规模并发需求；本文并发范围 | `contracts.py`、`manager.py`、`runner.py`、`SiteProbeDialogs.tsx` | `test_concurrency_setting_limits_workers_and_freezes_run`、`test_settings_validation_and_persistence`、轮次冻结与重试路径测试；浏览器并发校验/摘要断言 | 2026-12-27 工作区 | PASS |
| AC-08 | 增量迁移与旧数据保留规则 | `db.py`、`store.py`、`test_db_migrate.py` | `test_existing_site_probe_tables_add_probe_mode_and_proxies`、`test_site_probe_tables_created_on_old_db` | 2026-12-27 工作区 | PASS |
| AC-09 | 项目文档同步与全量验证门禁 | 正本文档、测试与验收脚本 | `tools/verify.ps1` `VERIFY PASS` 9/9；`probe` 浏览器组 `BROWSER PASS`；真实实例 8600 走查 | 2026-12-27 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-01..AC-05, AC-07, AC-08 | 新增默认快速探测、路径校验、头探测、挑战原因、并发冻结与迁移用例；调整既有默认探测方式断言，不删弱判定矩阵覆盖 |
| `tests/test_webui_api_paths.py` | 行为 | AC-01, AC-02, AC-07 | 同步设置/站点/轮次字段与页面调用路径断言 |
| `tests/test_db_migrate.py` | 行为 | AC-08 | 旧库补列与旧全局 `head` 一次性迁移断言 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-01..AC-07 | 补充新字段、健康路径与并发设置 mock，保持既有拦截流程 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/新增覆盖 | AC-01, AC-02, AC-04..AC-07 | 覆盖默认快速设置、路径校验、外链新标签属性、并发校验与既有轮次流程回归 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_db_migrate tests.test_webui_api_paths -v` → 79 tests OK；`test_site_probes` 69 tests OK（含新增路径、挑战、并发、迁移、RequestsProbeClient 仅读响应头用例）。
  - `uv run --locked ruff check webui/backend tests` → All checks passed；`uv run --locked pyright` → 0 errors, 0 warnings。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `340.94 kB`（gzip `104.04 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe --no-shots` → `BROWSER PASS`（后全量组再次通过）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest 356 tests OK、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service 端口 8600 最新且 113 条路由一致、visual-accept 全组 `BROWSER PASS`、whitespace-tracked）；首次失败仅因常驻实例过期，按原绑定 `127.0.0.1:8600`、原配置与免口令模式 `serve-webui.ps1 -Restart -Port 8600` 重启后重跑通过。
  - 真实实例只读走查（`http://127.0.0.1:8600/probes`，客户端脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_probe_check.py`）：`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过；`/api/v1/site-probes/settings` 返回 `probe_mode=minimal`、`probe_concurrency=32`；页面渲染 50 个站点行，行内“打开网站”外链为 `https://accessorytrail.com/`、`target=_blank`、`rel=noopener noreferrer`；设置弹窗显示默认快速方式与并发 32，无控制台/页面错误；服务保持运行。
- 未运行项与原因：真实外网拨测、目标 Linux 服务器 systemd 与真实代理环境测试需在部署环境明确授权后验证；自动化未向真实站点发起拨测，也未向真实 Cloudflare 账号写入。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建规格记录并已同步 `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`README.md`、`webui/README.md`、`webui/BACKEND.md` 与 `webui/frontend/README.md`；既有默认 `head` 断言更新为 `minimal`，保留全部判定矩阵覆盖并新增路径/挑战/并发/迁移用例。
- 反向检查：后端（`contracts.py`、`normalize.py`、`egress.py`、`checker.py`、`task.py`、`db.py`、`store.py`、`manager.py`、`routers/site_probes.py`）→ AC-01..AC-08；测试（`tests/test_site_probes.py`、`tests/test_db_migrate.py`、浏览器 `fixtures.py` 与 `suites/probe.py`）→ AC-01..AC-09；前端（`types/api.ts`、`api/hooks/siteProbes.ts`、`shared/siteProbes.ts`、`SiteProbeDialogs.tsx`、`SiteProbeSiteDetailDialog.tsx`、`SiteProbesPage.tsx`、`SiteProbeRunDetailDialog.tsx`、`SiteProbeRunsPanel.tsx`、`SiteProbeEgressPanel.tsx`、`styles/site-probes.css`）→ AC-01、AC-02、AC-04..AC-07；文档 → AC-09。
