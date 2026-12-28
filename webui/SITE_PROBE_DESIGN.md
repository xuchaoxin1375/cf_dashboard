## 网站拨测与健康检查设计

本文定义网站拨测板块的设计正本：独立站点清单、DNS 与 HTTP 探测、健康判定、定时调度、独立出口配置、轮次记录与重试、数据存储及 Cloudflare 域名页联动。接口字段与错误模型以 [API_CONTRACT.md](API_CONTRACT.md) 为正本；需求基线见 [REQUIREMENTS.md](frontend/prototype/site-probes-v2/REQUIREMENTS.md)，方案 A 规格见 [site-probe-redesign.md](specs/site-probe-redesign.md)，后端模块职责见 [BACKEND.md](BACKEND.md)，产品取舍见 [DECISIONS.md](DECISIONS.md)。

**状态**：已实现。后端领域包 `webui/backend/site_probes/`、路由、SQLite 表与增量迁移、应用生命周期内的定时线程、启动中断恢复、前端 `/probes` 三页签工作区（站点清单 / 拨测记录 / 出口配置）与域名管理页“发送到拨测”联动均已落地；契约测试、后端单测与 Playwright 拦截验收覆盖本文规则。轻量默认与健康路径设计见 [specs/site-probe-fast-default.md](specs/site-probe-fast-default.md)，基础模式仅 HEAD 探测路径与阶段耗时展示见 [specs/site-probe-basic-mode-timing.md](specs/site-probe-basic-mode-timing.md)。Linux 启动与 systemd 守护示例见 [DEPLOY.md](DEPLOY.md)，未在 Linux 实机验证。

### 目标与边界

网站拨测板块围绕“长期监测清单优先”工作：维护一批独立站点，按时或手动发起批量拨测，同时允许对任意主机做一次性拨测并保留轮次记录。核心回答三个问题：

- 最基础确认：Web 服务是否可达，以快速探测路径作为主要探活入口：默认 `/robots.txt`，可按站点配置同主机健康检查路径；默认基础方式只发一次 HEAD 请求，收到任一 HTTP 响应即认为基本正常。
- 域名解析是否正常、是否出现疑似停止解析的特征：默认基础方式在探测路径有响应时不查询 DNS，仅无响应时补查 DoH 用于失败归因；`head`/`standard` 进阶方式先做 DNS 解析。
- 默认不请求首页、不读取响应正文；首页只在显式启用 `head`/`standard` 时作为参考，慢、超时、5xx 或反爬挑战不据此判失败；需要查看真实页面时使用“打开网站”在浏览器新标签页手动访问。

**设计选择**：

- **独立模块**：站点、策略、出口、轮次与历史由拨测模块自维护；Cloudflare 面板只是域名来源适配器，只发送主机名列表与可选来源标签，不传账号/zone 外键，不建立持续同步，便于以后独立部署。
- **长期清单与一次性拨测**：站点清单支持单个添加、批量粘贴与 CSV 导入；域名管理页“发送到拨测”提供加入清单、立即拨测与加入并拨测三种动作。立即拨测不把未入清单主机加入清单，但保留轮次记录；已在清单主机被立即拨测时更新其最新结果与站点历史。
- **运行控制**：同一时间最多一个活动轮次；只提供“取消 + 对失败/未完成项重试”，不提供暂停/继续、强制停止、执着模式或查询模式。取消保留已完成结果；重试新建关联轮次，不重开终态轮次。
- **检查项**：默认基础方式为单个快速探测路径的 HEAD 探测（默认 `/robots.txt`，可单站覆盖为健康检查路径），探测路径无 HTTP 响应时补查 DoH 查询 A/AAAA（Cloudflare/Google 主备切换）；进阶方式增加先DoH 解析、可选首页探测与停放/投诉特征检测。判定口径与结论优先级保持 `probe_error > suspected_suspended > dns_error > web_unreachable > ok`。结果与原因码结构预留后续可选检查阶段扩展位，本轮不实现注册局状态（RDAP/WHOIS）检查。
- **探测方式**：全局默认 + 单站覆盖，默认 `minimal`（快速基础方式：仅 HEAD 探测路径，成功时不查 DNS、跳过首页、不读取正文；仅无响应时补查 DoH 归因），可选 `head`（进阶方式：先 DoH 解析，额外 HEAD 首页参考，不下载正文）与 `standard`（进阶方式：先 DoH 解析，GET 并读取正文前 64KB 做停放/投诉关键词检测）；单次轮次冻结每项生效探测方式与探测路径。快速路径与 `head` 模式收到任意 HTTP 响应即视为可达，明确反爬/JavaScript 挑战信号只记录原因提示、不执行脚本、不自动重试；默认不引入浏览器自动化或挑战绕过。
- **并发与轻量**：每轮并发数可在拨测设置中配置（`probe_concurrency`，默认 32、范围 1 到 200），创建轮次时冻结到轮次快照/运行项并写入审计，重试沿用冻结值；旧历史轮次缺少并发按 4 兼容。默认基础方式成功路径只发一次探测路径 HEAD 请求，不查 DNS、不请求首页，WordPress 等慢站或反爬挑战站点不会拖慢默认轮次；失败项才承担补查 DoH 的开销。
- **浏览器查看**：站点清单/卡片与站点详情提供“打开网站”外链，在浏览器新标签页打开 `https://{host}/`；它只是人工查看入口（真实浏览器可处理 JavaScript 挑战），不发起后端请求、不创建轮次、不写结果/历史/审计，也不属于检测项。
- **出口配置**：拨测出口独立于 Cloudflare API 出口代理，由独立“出口配置”页签维护默认出口与代理列表；代理列表为带“可用性”列的紧凑表格，支持逐条检查、加载动画、勾选批量测试/启用/停用/删除与不锁其他操作的测试队列；解析层级为单次显式选择 > 单站覆盖 > 全局默认。解析后任一项使用拨测代理池时必须至少启用一个代理，否则拒绝保存或发起，不回退直连。
- **部署形态**：整个 WebUI 部署到能访问目标网站的服务器，拨测从该服务实例的网络出口发起；不提供多地域探针节点或独立任务队列。

**非目标**：

- 不做告警通知（邮件、Webhook、即时消息）、状态页、多地域探针、多租户、Excel 导出或自动同步 Cloudflare 域名变更。
- 不做页面内容篡改监控、SEO 或性能评分、趋势图表；不做单站独立间隔、分组策略模板或维护窗口；不引入无头浏览器执行 JavaScript 挑战、不破解验证码、不把“打开网站”包装成后台首页探测。
- 不修改 Cloudflare zone/DNS 记录，不修改 `cf_engine/` 与 Cloudflare API 调用链。
- 本轮不做注册局状态检查；后续可作为可选检查项扩展。

### 术语与对象模型

- **站点**：拨测清单中的一项，以规范化主机名唯一（小写、去除末尾点、保留子域，`www.example.com` 与 `example.com` 视为两个站点）。字段包含备注、`enabled`（参与定时与“全部启用”轮测；暂停后仍可被选中或单独手动拨测）、`source`/`source_label`（来源标记，如 `cloudflare` + `Cloudflare · 账号名`）、`probe_mode_override`、`probe_path_override`（留空使用默认 `/robots.txt`，非空为同主机健康检查路径）、`egress_override`；站点视图返回生效 `probe_path`。来源仅作字符串存储，不建立 Cloudflare 外键或运行时查询。
- **拨测轮次**：一次手动、定时或重试批量拨测，拥有唯一 `run_id`。范围 `scope` 为 `all`（全部启用站点）、`selected`（所选站点，包含暂停站点）或 `hosts`（显式主机列表，一次性）。轮次创建时冻结基准出口/探测方式、单次出口选择、DoH、已启用代理 URL 列表与每项生效参数。
- **运行项**：轮次内一个主机项的持久化快照，含可空 `site_id`、主机名、状态、结论、结果 JSON、逐项生效出口/探测方式/探测路径、内部冻结代理地址、未完成原因与可重试标记。无外键级联，删除站点不影响轮次项。
- **单站结果**：已完成项写入 `site_probe_results`，供站点最新结果与站点历史查询；仅对仍存在的站点写入。字段含逐项生效 `egress_mode`/`probe_mode`/`probe_path`、DNS/探测路径（`robots` 键兼容承载，阶段内含 `path` 与 `challenge`）/首页阶段、结论与原因。
- **结论**：`ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`probe_error`（探测端/出口问题）。
- **轮次状态**：`running`、`cancelling`、`done`、`cancelled`、`failed`、`interrupted`（服务启动时恢复的运行中轮次）。
- **拨测代理**：独立于 Cloudflare API 出口代理的 HTTP/HTTPS 代理列表，含单项启用状态；保存在 SQLite `site_probe_proxies`，地址脱敏回显，凭据不进入结果、日志、审计、导出或错误信息。
- **停放与投诉特征**：识别停放页或投诉页的最终 URL 与正文前缀特征；轻量 HEAD 默认不读取正文，只匹配最终 URL。

### 总体架构

```mermaid
flowchart LR
    UI["拨测工作区<br>站点清单 / 拨测记录 / 出口配置"] --> MGR["SiteProbeManager<br>单活动轮次 / 重试 / 调度"]
    SCHED["定时调度线程<br>到期触发"] --> MGR
    MGR --> RUNNER["拨测执行器<br>冻结并发（默认 32）+ 逐项冻结参数"]
    RUNNER --> ITEM["单站检查器<br>DoH + 探测路径 + 可选首页"]
    ITEM --> NET["DoH 服务与目标站点"]
    MGR --> STORE["SiteProbeStore<br>站点 / 设置 / 代理 / 轮次 / 项 / 结果"]
    STORE --> DB[("SQLite cf_web.db<br>site_probe_* 表")]
    CF["Cloudflare 域名管理<br>发送到拨测"] -->|"主机名列表 + 来源标签"| API["FastAPI 路由 /api/v1/site-probes"]
    UI --> API --> MGR
```

管理器创建轮次时先把轮次与全部运行项写入 SQLite，再交给执行器；每项完成即更新该项快照，终态时更新轮次状态、写入站点结果、清理 30 天前历史并写审计。服务启动初始化管理器时，把仍为 `running`/`cancelling` 的持久化轮次标为 `interrupted`，保留已完成项并标记未完成项。域名管理页只调用通用批量添加或轮次接口，不向拨测模块传递 Cloudflare 账号/zone 结构。

```mermaid
stateDiagram-v2
    [*] --> running: 创建即持久化轮次与运行项
    running --> done: 全部运行项完成
    running --> cancelling: 取消本轮
    running --> failed: 轮次级异常或终态落库失败
    running --> interrupted: 服务重启恢复
    cancelling --> cancelled: 未完成项记为已取消
    done --> retry: 可重试 probe_error
    cancelled --> retry: 可重试未完成项
    interrupted --> retry: 可重试未完成项
    failed --> retry: 可重试未完成项
    retry --> running: 新建关联轮次 retry_of
```

```mermaid
flowchart TB
    M{"探测方式"} -->|"minimal 默认"| N["HEAD 探测生效路径<br>默认 robots.txt 或单站健康路径"]
    N --> NR{"收到 HTTP 响应？"}
    NR -->|"是"| OK1["判定正常并结束<br>不查 DNS、不请求首页、不读取正文"]
    NR -->|"否"| Q["HTTPS 与 HTTP 均无响应<br>补查 DoH 用于失败归因"]
    Q -->|"NXDOMAIN / 无记录"| SUSP["疑似停止解析"]
    Q -->|"SERVFAIL / REFUSED / 错误"| DNSERR["解析异常"]
    Q -->|"DoH 不可达或代理错误"| PERRS["探测失败"]
    Q -->|"DNS 正常且无响应"| F["无法访问"]
    M -->|"head / standard 进阶"| A["先 DoH 解析 A/AAAA"]
    A --> A1{"DNS 正常？"}
    A1 -->|"NXDOMAIN / 无记录"| SUSP
    A1 -->|"SERVFAIL / REFUSED / 错误"| DNSERR
    A1 -->|"DoH 不可达"| PERRS
    A1 -->|"是"| P["探测路径 HEAD/GET 与可选首页<br>head 仅响应头，standard 前 64KB"]
    P --> OK2["记录结论与各阶段耗时<br>首页只作参考"]
```

- 探测路径解析：单站 `probe_path_override` > 默认 `/robots.txt`；路径必须以单个 `/` 开头，只允许路径字符，禁止 `//` 开头、查询串、片段、空白、反斜杠、控制字符与 `..` 段，最多 200 字符；不改变请求 Host，非法路径保存返回 `400`，轮次创建时冻结每项生效路径。

### 拨测流程与判定模型

- **默认基础方式 (`minimal`)**：先按逐项冻结的探测方式使用 HEAD 请求生效探测路径（默认 `/robots.txt` 或单站健康路径），经该运行项冻结的出口与浏览器 UA；只读响应头、不读正文。收到任一 HTTP 响应（含 3xx、4xx、5xx、405/501 与反爬挑战响应）即视为 Web 可达并直接结束：**不查询 DNS、不请求首页**，DNS 结果记为 `dns.status=skipped`、`dns.elapsed_ms=0`，不写入 `home_skipped` 原因码（旧历史仍可读）。
- **基础方式失败归因**：仅当探测路径在 HTTPS 与 HTTP 尝试后均无 HTTP 响应（含代理错误）时，才使用轮次冻结的主 DoH 解析器查询 A 与 AAAA 记录；主解析器请求层失败（网络错误、超时、非 200 响应或 JSON 无法解析）时切换备用解析器一次，两者均失败记为 `probe_error`；DoH 拿到有效响应（含 `NXDOMAIN`、`SERVFAIL`）时不切换备用。`NXDOMAIN` 或 `NOERROR` 但无有效 A/AAAA 记为 `suspected_suspended`；`SERVFAIL`、`REFUSED` 与其他错误响应记为 `dns_error`；DNS 正常但探测路径为代理错误记为 `probe_error`，其余无响应记为 `web_unreachable`。
- **进阶方式 (`head` / `standard`)**：先使用主备 DoH 查询 A 与 AAAA；解析失败时按前项规则直接得出 `probe_error`/`suspected_suspended`/`dns_error` 并跳过探测路径与首页。DNS 正常后再请求生效探测路径（`standard` 使用 GET，`head` 使用 HEAD），显式启用首页探测：先 HTTPS，未收到任何 HTTP 响应时再尝试 HTTP；探测路径可达后才请求首页，记录参考状态，不影响站点结论；探测路径不可达时跳过首页。
- 对探测路径与首页最终 URL 主机做停放域名匹配；仅 `standard` 模式读取响应正文前 64KB 做关键词匹配，`minimal` 与 `head` 不读取正文（含回退 GET），只匹配最终 URL。只保存命中特征代码、标签与来源，不保存响应正文。停放/投诉特征命中时结论为 `suspected_suspended`（基础方式命中 URL 特征同样适用）。
- 反爬与 JavaScript 挑战：不执行 JavaScript、不引入无头浏览器、不破解或绕过挑战；仅识别明确信号（如响应头 `cf-mitigated: challenge`，或显式读取正文时的常见挑战页标记），写入 `http_challenge`（探测路径）或 `home_js_challenge`（可选首页）原因提示，按 HTTP 可达处理、不标记失败、不自动重试。无法仅凭响应头确认的页面不猜测，按普通 HTTP 响应记录；真实页面由用户通过“打开网站”在浏览器中查看。
- 轻量 HEAD 无响应回退：代理错误不触发同协议 GET 回退；连接、TLS、重定向或请求错误在同协议回退 GET 一次且只取响应头即关闭、不读取正文；超时直接尝试下一协议，避免超时时间翻倍。
- 判定规则自上而下匹配，先命中先定：

| 结论 | 命中条件 | 说明 |
| --- | --- | --- |
| `probe_error` | 主备 DoH 均不可达（基础方式仅失败补查或进阶方式）；代理连接失败；探测端网络/执行异常 | 探测端或出口问题，不归因网站异常 |
| `suspected_suspended` | DNS 返回 `NXDOMAIN` 或无有效 A/AAAA（基础方式在探测路径无响应后补查）；或命中停放/投诉特征（含基础方式 URL 特征） | 特征命中只标疑似并记录来源 |
| `dns_error` | `SERVFAIL`、`REFUSED` 或其他 DNS 错误响应 | 解析异常 |
| `web_unreachable` | 基础方式：探测路径无 HTTP 响应且补查 DNS 正常（非代理错误）；进阶方式：DNS 正常且未命中停放特征，但探测路径两协议均无 HTTP 响应 | 连接失败、超时或 TLS 错误 |
| `ok` | 其余情况：探测路径收到 HTTP 响应且未命中停放/投诉特征（基础方式不要求先查 DNS；进阶方式 DNS 正常） | 首页慢/超时/5xx 仅作附加提示 |

**停放与投诉特征**：常见停放/出售服务域名（如 `sedoparking.com`、`parkingcrew.net`、`bodis.com`、`above.com`、`dan.com`）与响应正文关键词（`domain is parked`、`domain is for sale`、`domain suspended`、`account suspended`、`clientHold`、`serverHold`、`域名已过期`、`域名已停用`、`域名已停止解析` 等），集中在领域常量中维护。

**HTTP 请求约束**：

- 禁用系统环境变量代理（`trust_env = False`）；直连不经过代理，代理模式显式使用该运行项冻结的代理地址。
- 开启 HTTPS 证书校验；TLS 错误记录为 TLS 错误，并允许 HTTP 回退继续判断 Web 可达性。
- 最多跟随 5 跳重定向并记录最终 URL；请求使用常见桌面 Chrome 浏览器 UA（`Mozilla/5.0 ... Chrome/136.0.0.0 Safari/537.36`，不暴露内部工具标识），首页使用浏览器导航 `Accept`，`robots.txt` 使用 `*/*`，并统一携带 `Accept-Language: zh-CN,zh;q=0.9,en;q=0.8`，避免站点按非浏览器 UA 拒绝请求或返回误导性 5xx；单次请求不重试（DoH 主备切换与 HEAD 条件回退 GET 除外）。
- 超时：探测路径连接 5 秒/读取 8 秒；首页连接 10 秒/读取 15 秒；DoH 5/8 秒。每轮并发数取拨测设置 `probe_concurrency`（默认 32、范围 1 到 200，轮次创建时冻结）。进阶方式单站内按 DNS → 探测路径 →（可选）首页顺序执行；基础方式先探测路径，仅无响应时补查 DNS。响应正文仅在显式 `standard` 模式读取前 64KB，`minimal`/`head` 只读响应头。

### 耗时采集与展示

- **阶段耗时**：`DnsView.elapsed_ms` 记录 DoH 解析及主备切换总耗时（跳过为 0）；`HttpStageView.elapsed_ms` 记录该阶段从开始到收到响应或失败的耗时（含 HTTPS→HTTP 与 HEAD→GET 回退）；首页阶段仅在进阶方式实际执行时记录。
- **单站合计**：`ProbeResultView.elapsed_ms` 为各已执行阶段 `elapsed_ms` 之和（跳过阶段不计）：基础方式成功仅探测路径；基础方式失败为探测路径 + 补查 DoH；进阶方式为 DNS + 探测路径 +（可选）首页。旧历史结果没有顶层字段时，读取与序列化时按阶段求和补齐，不新增 SQLite 列。
- **界面标注**：站点清单表与卡片在 DNS 摘要中显示解析耗时（DNS 未查询显示“未查询”），探测路径与首页列显示“状态 · 耗时”；新增可隐藏的“耗时”列（卡片同步）显示合计耗时，悬停展示分项明细。站点详情元信息显示合计耗时，DNS/探测路径/首页阶段卡片显示各自耗时或跳过说明，最近历史表增加“耗时”列；轮次详情逐项表增加“耗时”列并在轮次元信息保留轮次总耗时。时间文案沿用 `Nms` 与 `x.x 秒` / `N 毫秒` 格式。
- **CSV 导出**：站点最新结果与轮次详情（全部/所选）在既有字段后增加 `dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary`；跳过阶段数值为空字符串，合计非空，保留 BOM 与公式注入防护。

### 轮次、持久化、取消、重试与调度

- **创建与冻结**：同一时间仅允许一个活动轮次（`running`/`cancelling`），冲突返回 `409`。`POST /runs` 支持 `scope=all|selected|hosts`、`site_ids`、`hosts`（规范化去重，1–2000 条）与 `egress_override=inherit|direct|proxy`。创建时为每个目标解析并冻结生效出口、探测方式、探测路径、所用代理地址，并冻结轮次并发数（取设置 `probe_concurrency`），保存轮次与全部运行项到 SQLite；运行中配置变化只影响后续轮次。`all` 只包含启用站点；`selected` 包含所选暂停站点；`hosts` 按主机名匹配清单站点（存在则关联 `site_id` 并继承其覆盖，否则 `site_id=null` 且不加入清单，路径为默认 `/robots.txt`）。
- **执行与逐项落库**：执行器按轮次冻结并发数为每个运行项构造独立出口快照调用检查器；每项完成后立即更新 `site_probe_run_items`（状态、结论、结果 JSON），运行中可通过快照轮询真实进度、当前处理站点与结论计数。结果不包含代理地址与响应正文；审计记录含 `probe_mode`、`concurrency`、`retry_of`。
- **终态落库**：终态时更新 `site_probe_runs` 状态、计数、耗时与错误，同步逐项终态，已存在站点写入 `site_probe_results`，清理 30 天前轮次/运行项/站点结果，并写 `kind=site_probe_run` 审计（触发方式、范围、出口/方式、计数、`retry_of`，不含地址/凭据/响应正文）。终态落库失败时内存轮次记为 `failed` 并保留错误，不伪造终态历史。
- **取消**：`POST /runs/{run_id}/cancel` 将 `running` 转为 `cancelling` 并置停止事件，幂等；已完成项结果保留并写入对应站点；未完成项记为 `cancelled`、`incomplete_reason="已取消，未执行"`，不写站点结果、不覆盖站点最新结果。终态轮次取消返回 `409`。
- **重试**：`POST /runs/{run_id}/retry` 只选取终态轮次中的 `probe_error` 或未完成/取消项，不重试 `ok`、`suspected_suspended`、`dns_error`、`web_unreachable`。新轮次记录 `retry_of=原 run_id`、`trigger=manual`，沿用原轮次冻结的 DoH、基准出口/探测方式、并发数（旧轮次按 4）、单次覆盖以及每个重试项的生效出口/探测方式/探测路径/代理地址（即使当前配置已变化）；原轮次与运行项快照不变。没有可重试项返回 `400`；其他活动轮次返回 `409`；原站点已删除时以 `site_id=null` 执行且不写站点历史。
- **重启恢复**：服务启动初始化管理器时调用恢复逻辑，把 SQLite 中 `running`/`cancelling` 轮次标为 `interrupted`，按已完成项重算计数与耗时，未完成项标 `cancelled`、`incomplete_reason="服务重启中断，未执行"`；已完成项结果保留在该轮次详情，轮次可在“拨测记录”查看与重试。内存保留最近 20 个终态快照，但 SQLite 中的终态/中断轮次始终可按 `run_id` 读取详情。
- **轮次记录接口**：`GET /runs` 分页列出终态/中断轮次（`status` 筛选、`q` 搜索 run_id/主机名、`limit≤100`、`offset`）；`GET /runs/{run_id}` 活动轮次返回内存快照，终态/中断从 SQLite 返回完整快照。
- **定时调度**：定时设置默认关闭，间隔默认 60 分钟（5–1440）；开启后若从未有定时轮次或已超过间隔则立即到期，之后按间隔执行；定时轮次只包含启用站点；到期遇活动轮次跳过并顺延一个间隔；无启用站点不创建空轮次。单站仅提供启用/暂停自动拨测开关，不提供单站独立间隔。
- **站点结果清理**：站点结果与轮次/运行项默认保留 30 天；删除站点只删除站点与其站点结果，保留轮次与运行项快照。

### 出口配置与 DoH

- **优先级与校验**：生效出口按 单次显式选择 > 单站覆盖 > 全局默认 解析；生效探测方式按 单站覆盖 > 全局默认 解析；生效探测路径按 单站 `probe_path_override` > 默认 `/robots.txt` 解析。默认出口为 `proxy` 或任一站点覆盖为 `proxy` 时，保存设置、保存站点覆盖或保存代理列表都必须至少保留一个启用代理，否则返回 `400`；启动轮次时按解析后的每个运行项再次校验，任一项需要代理但无启用代理即返回 `400`，不回退直连。站点探测路径非法（完整 URL、`//` 开头、查询串、片段、空白、反斜杠、控制字符、`..` 段或超过 200 字符）返回 `400` 且不保存。
- **独立持久化**：拨测代理保存在 `site_probe_proxies`，与 Cloudflare API 出口代理（`services/proxy.py`）完全独立；列表以紧凑表格展示（选择、代理、启用、可用性、操作列），支持 HTTP/HTTPS、手动粘贴添加（用于远程、带凭据或无法自动发现的本机入口）、单项开关、删除、本机发现、逐条可用性检查与勾选后的批量测试/启用/停用/删除，重启后保留。仅支持 `http://`/`https://`，不引入 SOCKS 依赖。
- **前端入口**：默认出口模式与拨测代理统一在 `/probes` 的“出口配置”页签维护；“拨测设置”弹窗只维护定时开关、间隔、默认探测方式、每轮并发数（1–200，默认 32）与 DoH 主解析器，并提示出口配置已独立。保存出口配置时先校验代理是否满足默认/单站覆盖需要；涉及默认出口从 `proxy` 切回 `direct` 时先保存设置再保存代理，避免被旧设置拦截。
- **冻结快照与脱敏**：轮次创建时冻结已启用代理 URL 列表及每项所用代理；重试沿用旧轮次冻结值。代理地址与凭据保存在配置同目录 `cf_web.db`，API 只返回脱敏地址（去掉 userinfo）；不进入结果、导出、日志、审计或错误信息；保存与测试审计只记录数量类明细。
- **连通性测试**：`POST /proxy/test` 接收草稿条目（已有条目传 `id`，新条目传 `url`），经每个代理向所选 DoH 查询一次 `example.com` A 记录，返回逐条成功/失败、耗时与错误摘要，不保存结果、不回显地址/凭据。前端按“可用性”列逐条发起检查或勾选后批量检查，单条最多 4 路并发队列、按条目稳定 key 回填结果与上次测试时间；检查时仅当前条目显示旋转加载动画，不锁定其他条目的开关/检查/删除、勾选、添加、发现、保存与关闭等操作，已删除条目的迟到结果丢弃。
- **本机代理发现**：`GET /proxy/discover` 只读枚举本机代理进程（mihomo/clash/verge、v2ray/xray、sing-box 等）监听端口、mihomo 内核进程 `-d`/`-f` 配置与回环控制 API `/configs`；支持空格与 `--flag=value` 两种参数写法、相对 `-f` 以 `-d` 为基准、Windows 长路径前缀剥离，控制口地址 `0.0.0.0`/`[::]`/`:::` 通配绑定归一为回环，拒绝非回环、带 userinfo 或路径的地址；`-ext-ctl`/`-secret` 优先于配置，仅命令行声明控制口的进程同样排除控制端口并只读查询运行时端口；Linux 监听端口读取 `/proc/net/tcp*`，Windows 优先使用原生 Win32 API（`Toolhelp32Snapshot` + `NtQueryInformationProcess` + `GetExtendedTcpTable`）枚举进程、命令行与监听端口，失败时回退 PowerShell/WMI，避免每次启动 PowerShell/WMI 的固定等待。仅保留 HTTP/混合入口（listener 名称作为入口短名），排除 SOCKS 专用端口、控制口与控制管道；GUI 客户端进程（如 `clash-verge.exe`）单独标注为 `Clash Verge 客户端`，其监听端口默认作为候选列出（开启 DoH 验证时再淘汰）；`verge-mihomo.exe` 等内核按 `-d`/`-f` 是否位于 Clash Verge 目录区分 `Clash Verge` 与独立 `mihomo`。按来源优先级去重最多 16 个候选，按 PID 顺序稳定枚举。默认不逐个做 DoH 验证：直接返回本机候选并假设可用（`verified=false`、`skipped=0`、逐项 `elapsed_ms=0`），可能含 SOCKS 或客户端内部端口，前端标注“未验证（按可用处理）”；传入 `verify_connectivity=true` 时才以最多 16 并发（全部候选一次并发）经所选 DoH 解析器查询一次 `example.com` 的 A 记录，只返回可用 HTTP 候选并报告 `verified=true`、候选/跳过计数与逐项耗时（超时 3s/5s）。候选项返回 `group`（代理实例分组，同名客户端多实例按 PID 顺序追加 `实例 1`/`实例 2`）、`name`（实例内端口/入口短名）、`source`、`label` 与耗时。发现不在后端保存结果、不写审计、不改变配置，但前端将最近一次结果缓存在当前浏览器 localStorage（键 `cf-site-probes-proxy-discovery`，含候选列表、`discovered`/`skipped`/`verified`、`checked_at` 与扫描时是否开启 DoH 验证）；刷新或重开页面自动恢复并显示“更新时间：距今相对时间（本地时间）”，停留期间相对时间定时刷新；再次点击“发现本机代理”重新扫描并覆盖缓存，扫描失败保留上次缓存并提示，不返回 secret/凭据/本机路径/响应正文；仅覆盖当前主机可见进程，WSL/容器入口需手动填写。
- **DoH 主解析器**：Cloudflare 或 Google，另一个作为备用；仅请求层失败切换一次。

### 数据模型与保留策略

`db.init_db` 以 `CREATE TABLE IF NOT EXISTS` 与 `ALTER TABLE ADD COLUMN` 增量创建/迁移以下表，不破坏旧库数据：

| 表 | 列与用途 |
| --- | --- |
| `site_probe_sites` | `id`、`host` 唯一、`note`、`enabled`、`source`（默认 `manual`）、`source_label`、`probe_mode_override`（默认 `inherit`）、`probe_path_override`（默认空字符串）、`egress_override`（默认 `inherit`）、`created_at`、`updated_at` |
| `site_probe_runs` | `id` 主键、`trigger`、`status`（含 `interrupted`）、`scope`（含 `hosts`）、`egress_mode`、`egress_override`、`retry_of`、`doh_provider`、`probe_mode`（默认 `minimal`）、`concurrency`（新轮次默认 32；旧库补列默认 4）、`proxy_urls_json`（内部冻结代理列表，不对外返回）、`total`、`counts_json`、`started_at`、`finished_at`、`elapsed_ms`、`error` |
| `site_probe_run_items` | 自增主键、`run_id`、`position`、可空 `site_id`、`host`、`status`、`verdict`、`result_json`、`egress_mode`、`probe_mode`、`probe_path`（默认 `/robots.txt`）、`proxy_url`（内部冻结）、`incomplete_reason`；唯一 `(run_id, position)`，索引 `(run_id, position)` 与 `host`；无外键级联 |
| `site_probe_results` | 自增主键、`run_id`、`site_id`、`host`、`checked_at`、`verdict`、`reasons_json`、`dns_json`、`robots_json`（含阶段 `path`/`challenge`）、`home_json`；索引 `(site_id, checked_at DESC)` 与 `(run_id)`；仅保存仍存在站点的结果 |
| `site_probe_settings` | 单行设置：`schedule_enabled`、`schedule_interval_minutes`、`egress_mode`、`doh_provider`、`probe_mode`（默认 `minimal`）、`probe_concurrency`（默认 32）、`updated_at` |
| `site_probe_proxies` | `id` 文本主键、`url` 唯一原始地址、`enabled`、`position`、`created_at`、`updated_at` |

- **增量迁移**：旧库补 `site_probe_sites` 的来源/覆盖/路径列、`site_probe_runs` 的 `egress_override`/`retry_of`/`proxy_urls_json`/`concurrency`、`site_probe_run_items` 的 `probe_path`、`site_probe_settings` 的 `probe_mode`/`probe_concurrency` 并新建 `site_probe_run_items` 与索引；既有数据保留（旧轮次 `probe_mode=standard` 解释，旧轮次 `concurrency` 按 4 展示）。新增 `probe_concurrency` 列时一次性把旧库全局默认 `probe_mode='head'` 迁移为 `minimal`，单站覆盖保留，迁移后用户手动选择 `head` 不会被后续启动重置。
- **删除与清理**：删除站点删除 `site_probe_sites` 行与该站点 `site_probe_results`；轮次、运行项快照不删除。终态落库与启动恢复时清理 30 天前轮次/运行项/站点结果。
- **耗时与跳过状态**：`site_probe_results` 的阶段 JSON 中已含各阶段 `elapsed_ms` 与 `dns.status`（可为 `skipped`）；顶层 `elapsed_ms` 由各阶段求和派生，不新增列；旧库与旧历史无需迁移即可展示。
- **规模边界**：`GET /sites` 一次返回全部站点与最新结果（前端本地筛选/排序/分页，默认每页 50 条，可选 50/100/200）；批量导入单次最多 2000 条/2 MB；批量拨测主机最多 2000 个；拨测代理最多 50 个；轮次列表默认 20 条/页（接口上限 100）。

### 接口契约

统一前缀 `/api/v1/site-probes`，沿用鉴权、统一错误结构与 `response_model`；完整字段、枚举与错误码以 [API_CONTRACT.md](API_CONTRACT.md) 的“网站拨测接口”为准：

- `GET /sites`：站点清单与最新结果（含 `source`/`source_label`/覆盖字段、`elapsed_ms` 与 `dns.status=skipped`）、摘要计数、活动轮次快照、最近终态轮次摘要与设置。
- `POST /sites`：添加单个站点（默认 `source=manual`）；无效 `400`、重复 `409`。
- `POST /sites/bulk`：批量添加，支持可选 `source`/`source_label`；返回 `added`/`existing`/`invalid`、`invalid_items`、`added_hosts`/`existing_hosts`；已存在站点不覆盖备注、启用状态、来源与覆盖设置。
- `PATCH /sites/{site_id}`：修改备注、启用状态、`probe_mode_override`、`probe_path_override` 与 `egress_override`；非法路径或单站代理覆盖无启用代理返回 `400`。
- `POST /sites/bulk-status`、`POST /sites/bulk-delete`、`DELETE /sites/{site_id}`：批量启用/暂停、批量或单条移出站点（保留轮次快照）。
- `POST /runs`：手动启动 `all`/`selected`/`hosts` 轮次并可选 `egress_override`；创建时冻结每个站点的生效探测路径与轮次并发数，返回创建即持久化的快照。
- `GET /runs`：分页列出终态/中断轮次，支持 `status`、`q`、`limit`、`offset`。
- `GET /runs/{run_id}`：活动轮次返回内存快照，终态/中断从 SQLite 返回完整详情（含逐项结果、未完成原因与可重试标记）。
- `POST /runs/{run_id}/cancel`：取消活动轮次；已结束返回 `409`。
- `POST /runs/{run_id}/retry`：创建仅含 `probe_error`/未完成项的重试轮次并记录 `retry_of`，沿用冻结参数。
- `GET /sites/{site_id}/history?limit=50`：站点历史结果（默认 50、最大 200，最新在前），来自 SQLite。
- `GET /settings`、`PUT /settings`：定时开关、间隔、默认出口、DoH 主解析器、默认探测方式与每轮并发数（`probe_concurrency`，默认 32、范围 1–200）；保存时校验并发范围与默认/单站代理覆盖的启用代理要求。
- `GET/PUT /proxy`、`POST /proxy/test`、`GET /proxy/discover`：拨测代理读取、保存、连通性测试与本机只读发现；保存校验默认出口或单站代理覆盖至少一个启用代理。

CSV 导出由前端生成，统一使用 UTF-8 BOM 与公式注入防护（`= + - @ Tab CR` 起始单元格前置 `'`）：站点清单最新结果文件名 `site_probe_latest_<时间戳>.csv`；轮次详情导出全部/所选文件名 `site_probe_run_<run_id>_all_<时间戳>.csv` / `site_probe_run_<run_id>_selected_<时间戳>.csv`，字段含逐项生效出口/探测方式/探测路径、结论/原因、未完成原因、阶段摘要与阶段耗时（`dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary`）。

### 前端页面与联动

- **入口与结构**：独立路由 `/probes`，侧栏“网站拨测”入口；工作区头部与页签 `站点清单 / 拨测记录 / 出口配置`。页签为同一模块的并列视图；站点详情、轮次详情、添加、设置与移除确认使用页内模态弹窗，复用 `useDialogFocus` 的焦点圈定、Esc 关闭与触发按钮回焦。独立部署时隐藏域名管理入口即可，拨测页不依赖 Cloudflare 目录模块。
- **参考实现与共享原语**：以 `ZonesPage.tsx` 的主数据表/批量条/工具栏与既有弹窗为参考，复用 `DataTableHead`、`ResizableColgroup`、`TableDisplayControl`、`useTablePreferences`、`FilterConditionsPanel/Chips/Trigger`、`useViewMode`/`ViewModeToggle`、`TableFooter`、`TablePagination` 与共享按钮、开关、Toast；不另写近似表头或显示选项。
- **站点清单页签**：
  - 摘要区展示全部/启用/需要关注/正常/未拨测与各结论计数、定时状态、默认出口与代理可用状态、默认探测方式、DoH、最近轮次摘要；结论快捷 chips 带计数并可与搜索、仅看异常、条件筛选叠加（AND）。
  - 主表列包含勾选、站点（仅主机名入口与打开网站新标签外链）、拨测状态（独立列；活动轮次按运行项实时显示：`pending` 为带点状动画的“等待拨测中”，`running` 为带旋转图标的“正在拨测”，完成项即时显示其结论；无活动轮次或站点不在本轮时显示最近结论/未拨测）、原因、最近拨测（相对时间“刚刚/N 分钟前/N 小时前/N 天前”，每 30 秒刷新，悬停显示绝对时间与探测方式）、耗时（单站合计耗时，悬停显示分项，可经显示选项隐藏）、DNS 解析（摘要含耗时，未查询时显示“未查询”）、探测路径（默认 `/robots.txt` 或单站健康路径，摘要含耗时）、首页（可选，摘要含耗时）、生效出口（主值单行，覆盖来源、探测方式与路径在悬停提示和详情中）、探测方式、连续异常、自动拨测（启用/已暂停）、来源、备注与操作（立即拨测、详情、移出）；每列只承载一个字段并保持单行省略与 `title` 完整值，活动轮次等待/正在拨测状态动画受 `prefers-reduced-motion` 约束。支持搜索、排序（站点、拨测状态、最近拨测、连续异常）、表头列宽/列序拖动、显示选项三页签（偏好 `cf-site-probes-cols`；旧列偏好缺少新增列时按语义锚点插入且保留原顺序与宽度）、条件筛选与分页；视图默认在 ≤1023px 为卡片、宽屏为表格，并提供手动表格/卡片切换（偏好 `cf-site-probes-view-mode`，显式选择优先于断点）；卡片视图同步拆分显示列偏好字段与状态动画及行操作。批量条支持立即拨测所选（包含暂停站点）、启用/暂停自动拨测、移出清单与清除选择，选择跨分页保留。
  - “打开网站”外链在站点清单行/卡片与站点详情提供，指向 `https://{host}/` 并带 `target="_blank"` 与 `rel="noopener noreferrer"`，只作浏览器人工查看，不调用后端接口、不创建轮次、不写结果/历史/审计。
  - 导出当前筛选后的最新结果 CSV，包含来源、覆盖设置、生效出口/探测方式/探测路径、结论原因、阶段摘要与阶段耗时字段。
- **站点详情弹窗**：展示最新结论与原因、测量条件（生效出口/探测方式/探测路径及覆盖来源、DoH、最近拨测、合计耗时与分项明细、连续异常）、“打开网站”外链、DNS（含耗时或未查询说明）/探测路径/首页阶段明细与最近 5 条历史（读取站点历史接口，含加载/空/错重试与“耗时”列）；单站表单可修改备注、参与自动拨测开关、探测方式覆盖（`minimal` 为默认基础方式，`head`/`standard` 标为进阶）、探测路径覆盖（健康检查路径，前端校验格式）与出口覆盖，保存前提示无代理校验；已暂停站点仍可点击“立即拨测”以 `selected` 范围手动拨测。
- **运行进度与操作**：运行面板展示真实已完成/总数、当前处理站点、已用时、结论计数、未完成计数、冻结的出口/探测方式/并发/DoH 与范围；活动轮次显示“取消本轮”，终态显示“查看记录”“重试失败/未完成（N）”“关闭”。同一时间只允许一个活动轮次；页面刷新从总览 `active_run` 恢复轮询。取消保留已完成结果与状态说明。
- **拨测记录页签**：调用 `GET /runs` 分页展示终态/中断轮次（开始/结束时间、触发与范围、重试来源、状态、结论计数、出口/方式/DoH、耗时、可重试数量与操作），支持状态筛选、搜索 run_id/主机名、刷新与分页；有活动轮次时提示并可回到站点清单查看进度。行操作提供详情与直接重试（无活动轮次时）。
- **轮次详情弹窗**：展示元信息（状态、触发、范围、基准出口/方式、单次出口选择、DoH、重试来源、耗时、错误）、结论计数与可重试提示；逐项紧凑表格按连续序号展示站点（含 `site_id=null` 的一次性主机提示）、状态（`等待拨测中` 带点状动画 / `正在拨测` 带旋转图标 / 完成结论 / `未完成`，与站点清单复用同一状态胶囊）、原因/未完成原因（未完成前为 `—`，不与状态混列）、耗时（单站合计，悬停显示分项）、逐项生效出口/方式；支持主机/原因搜索与类型筛选（全部/可重试/探测失败/未完成/站点异常/正常），勾选后导出所选 CSV 或导出全部 CSV（含阶段耗时与合计字段）；终态且存在可重试项时提供“重试失败/未完成（N）”。
- **出口配置页签**：独立维护默认出口模式与代理列表；代理列表为紧凑表格（选择、代理、启用、可用性、操作列），支持发现本机代理候选并逐个加入、手动粘贴带凭据地址（脱敏展示，用于远程或无法自动发现的本机入口）、逐条可用性检查、勾选后批量测试所选/启用/停用/删除/清除选择与保存；可用性列默认“未测试”，逐条点击“检查/重测”仅当前行显示加载动画与“检查中…”，完成显示“可用 · Nms”或“不可用：原因”，并保留其他行结果与最新上次测试时间；测试期间其他条目与添加、发现、保存、关闭等操作保持可用；发现结果不再平铺候选列表，而是用“代理实例”和“监听端口”两个下拉框分组展示：先按实例（支持同名多实例 `实例 N`）选择，再选择该实例的混合端口、监听器名称（如 `crawler-us`）或进程端口，下方显示所选地址/标签/耗时与“添加所选”按钮，已添加项在端口选项中标记并禁用重复添加；单端口实例禁用端口下拉。发现结果按需触发：点击“发现本机代理”后扫描并显示本次结果，结果缓存在当前浏览器 localStorage（候选列表、计数、验证状态与扫描时间），刷新或重开页面自动恢复上次缓存并显示“更新时间：相对时间（本地时间）”，停留期间相对时间定时更新；再次点击重新扫描并覆盖缓存，扫描失败保留上次缓存并提示，不写后端配置与审计；已移除与发现两级下拉重复的 3 个本地端口快捷按钮；默认出口为直连且无单站代理覆盖时，代理池区域折叠为摘要（显示已保存代理数与启用数）并提供“展开配置代理池”入口，切换为代理模式或存在单站覆盖时自动展开，手动展开后允许收起；发现区提供“发现时用 DoH 验证可用性（较慢）”开关，默认关闭（按本机候选可用处理并标注未验证），开启后经每个候选查询一次 DoH 并只显示可用候选与耗时。发现本机代理、测试全部、候选添加与保存等按钮均带语义图标；批量条常驻显示已选数量与测试所选/启用/停用/删除/清除选择，勾选不推动表格行；保存前提示默认/单站覆盖的代理要求与不回退直连约束；读取失败、测试失败与保存失败均保留输入并就地提示。
- **拨测设置弹窗**：维护定时开关、间隔（5–1440）、默认探测方式（默认基础方式只发一次 HEAD 请求探测路径，成功时不查 DNS、不请求首页、不读取正文，失败时才补查 DoH 归因；`head`/`standard` 标为进阶并说明首页开销与反爬影响）、每轮并发数（1–200，默认 32）与 DoH 主解析器（说明基础方式仅失败补查、进阶方式先解析与主备切换）；不包含代理/出口配置，提示已移至“出口配置”页签，并说明修改只影响后续轮次。
- **添加/导入与移除**：添加弹窗支持单个添加与批量导入（粘贴文本、`.txt`/`.csv` 文件，展示新增/已存在/无效统计与无效明细）；移除确认说明删除站点及其站点历史，轮次与运行项快照保留。
- **Cloudflare 域名管理页联动**：批量条按钮更名为“发送到拨测”，弹窗接收主机名列表与可选来源标签（如 `Cloudflare · 账号名`，跨账号为账号数标签），不读取 Cloudflare 目录结构。弹窗提供三种动作并预览将新增/已在清单数量：加入清单（只批量添加并标来源，不拨测）、立即拨测（`scope=hosts`，不新增清单，选择单次出口）、加入并拨测（先批量添加再对所选全部主机发起一次性拨测）；完成后提供“打开网站拨测”入口。跨账号同名域名合并为一条；不建立持续同步。
- **状态与可访问性**：加载/空/错状态可恢复；弹窗关闭/点外/Esc 焦点规则沿用项目约定；按钮与状态标签有文字/图标非仅颜色；390/768/1024/1280/1440 无页面级横向溢出，宽表仅容器内横滚；标题、标签与表格完整值可经 `title`/详情取得。

### 后端模块落点

新增独立领域包 `webui/backend/site_probes/`，不依赖 FastAPI 类型，也不导入 `cf_engine`：

- `contracts.py`：请求/响应 Pydantic 模型、结论/状态/范围/覆盖枚举、常量与限制（含默认探测路径/并发、来源长度、重试原因、列表上限）。
- `normalize.py`：主机名/URL 规范化、探测路径校验与规范化、文本与 CSV 批量解析、无效条目分类。
- `checker.py`：单站探测流程（基础方式先 HEAD 探测路径、失败补查 DoH；进阶方式先 DoH 再探测路径与可选首页；GET/HEAD 条件回退、仅响应头读取、明确挑战信号识别、特征匹配与判定）与代理连通性测试；可注入 HTTP 客户端、时钟。
- `egress.py`：代理地址校验/脱敏/可用状态、出口/探测方式/探测路径优先级解析、轮次快照构造；不把凭据写入结果。
- `discovery.py`：本机代理只读发现（进程/监听端口、mihomo 配置与控制 API `/configs`、候选合并与 DoH 验证）；失败降级为空候选。
- `task.py`：`ProbeRun` 内存状态机，保存逐项生效出口/探测方式/探测路径/内部代理快照与轮次冻结并发，产出契约快照、未完成原因、可重试计数与摘要快照。
- `runner.py`：按轮次冻结并发数为每个运行项创建冻结出口快照调用 `checker_factory`，逐项完成回调落库，单项异常收敛为 `probe_error`。
- `manager.py`：站点/来源/覆盖 CRUD、代理与设置校验、单活动轮次、`hosts`/`selected`/`all` 决策、创建即持久化、取消、重试、历史列表/详情、定时调度与启动恢复协作。
- `store.py`：站点视图组装、轮次创建/逐项更新/终态落库、SQLite 历史查询、冻结原始参数读取（内部重试）与启动中断恢复。
- `scheduler.py`：后台定时线程，按间隔检查到期条件，捕获单次 tick 异常，可注入时钟与停止。

配套改动：

- `routers/site_probes.py`：薄路由，鉴权、请求模型、`response_model` 与领域异常映射；新增轮次列表、重试与站点覆盖/来源字段入口。
- `db.py`：`site_probe_*` 表增量建表/补列、`site_probe_run_items`、轮次/项/结果事务写入、列表筛选、启动恢复与 30 天清理。
- `deps.py`、`app.py`：拨测管理器/调度器单例与生命周期接线，管理器初始化触发启动恢复。
- 前端：拆分为 `SiteProbesPage`、`components/site-probes/`（站点详情、轮次详情、轮次列表、出口配置与共享 `SiteProbeStatusBadge`）、`SiteProbeDialogs`（添加/设置/移除）、`AddToProbesDialog` 与 `ZonesPage` 联动；类型、hooks、共享标签/CSV 防护与样式同步。
- 不新增 Python 或前端运行时依赖：HTTP 使用 `requests`，CSV 使用标准库，存储使用 `sqlite3`。

### 失败、回滚与部署边界

- **回滚**：新增列与表均为增量迁移，旧版本可继续读取原有表/列；前端旧版可继续使用既有接口，只不展示新覆盖/重试能力。本次基础流程与耗时展示不新增数据库列（`elapsed_ms` 由阶段派生，`dns.status=skipped` 仅新增枚举值），回退应用代码即可恢复原流程，旧结果仍可读。删除站点不删除轮次快照，保留审计可追溯性。
- **并发与一致性**：同一时间仅一个活动轮次由管理器锁保证；轮次创建先持久化再提交执行；逐项完成落库失败在终态重试并统一收敛；代理列表保存为单事务替换；重试在锁内检查活动轮次与冻结数据。
- **定时线程异常**：单次 tick 异常记录日志后线程继续存活；进程关闭时停止线程。
- **安全与隐私**：站点、结果、设置、轮次与拨测代理保存在配置同目录 `cf_web.db`，不进入仓库；代理凭据允许落盘但脱敏回显且不进入结果/日志/审计/导出/错误；响应正文不落库；部署时限制 `cf_web.db` 与配置目录访问权限。自动化验证不向真实 Cloudflare 账号提交写入、不访问真实站点拨测（除非明确授权）。
- **部署**：WebUI 整体部署到可访问目标网站的服务器；Linux 启动与 systemd 示例见 [DEPLOY.md](DEPLOY.md)；Windows 继续使用既有服务脚本。对外监听必须口令的既有约束不变，建议配合内网访问、SSH 隧道或反向代理。
- **已知边界**：不做注册局状态/WHOIS/ASN 分析；停放关键词命中仅作疑似；不支持非标准端口与路径站点，单站探测路径仅支持同主机路径；定时依赖进程持续运行；不支持 SOCKS 代理；默认基础方式成功时不查询 DNS、不请求首页、不读取正文，仅探测路径无 HTTP 响应时才补查 DoH；`head`/`standard` 为进阶方式且 `head`/`minimal` 不检测正文；不执行 JavaScript、不引入无头浏览器、不绕过反爬/验证码，真实页面由“打开网站”人工查看；挑战识别仅基于明确信号（如 `cf-mitigated: challenge` 或显式正文读取时的常见挑战标记），无法从响应头确认的挑战页按普通 HTTP 响应记录；并发上限受本机网络与 DoH 服务限流影响，默认 32、最大 200；DoH 按 A/AAAA 串行查询，基础方式成功路径不承担该耗时，失败补查与进阶方式仍按既有规则执行；代理测试依赖 DoH 可经代理访问，测试结果为瞬时状态、不保存也不代表后续仍可用；本机代理发现默认不验证可用性，候选可能包含 SOCKS 或客户端内部端口，开启发现验证或添加后手动测试可筛除；发现结果只缓存在当前浏览器 localStorage，清除浏览器存储、更换浏览器或隐私模式不可写时仅在当前页面内存保留；本机代理发现仅覆盖当前主机可见进程与 mihomo 配置/控制口，不盲扫端口段、不解析 v2rayN/sing-box 专有配置、不支持命名管道或 Unix socket 控制口查询；服务运行中强制崩溃后，未持久化到项的“正在执行”结果无法恢复（恢复时按中断未完成处理）。

### 验证计划

- **后端契约与回归**：`tests/test_site_probes.py`、`tests/test_webui_api_paths.py`、`tests/test_db_migrate.py` 覆盖规范化、判定矩阵、默认基础方式成功不查 DNS/不请求首页/不读正文（`dns.status=skipped`、无 `home_skipped`）、基础方式失败后才补查 DoH 的归因与调用顺序、单站合计 `elapsed_ms` 求和与旧结果补齐、单站探测路径校验/冻结/重试、仅响应头读取与 HEAD 回退、明确挑战原因提示、并发设置校验/冻结/持久化、代理发现/测试/脱敏、来源与覆盖字段、批量导入返回、单次出口优先级、代理校验扩展、`all/selected/hosts` 范围与冻结参数、创建即持久化、取消部分结果、失败/未完成重试、已删除站点重试、轮次列表筛选/分页/搜索、删除站点后快照保留、启动中断恢复、30 天清理、定时跳过、旧库迁移与一次性默认迁移、OpenAPI 响应模型与前端路径一致性；浏览器 `probe` 组覆盖单行字段拆分、实时等待/正在拨测状态与动画、运行结束后结论状态、最近拨测相对时间、旧列偏好迁移、卡片与轮次详情状态展示。
- **前端构建与浏览器验收**：`npm --prefix webui/frontend run build`（预算入口 ≤450 kB min / ≤140 kB gzip）；Playwright 拦截 `/api/v1` 覆盖站点清单空态/添加与 CSV 导入、筛选/排序/列宽/列序/显示选项/表格卡片切换、站点清单 DNS 摘要耗时与新增“耗时”列、站点详情覆盖/健康路径校验/合计耗时与历史耗时列/打开网站外链、出口配置发现/添加/脱敏/测试/校验/保存、设置弹窗默认基础方式与进阶标签/并发校验/出口独立、正常轮次与单站覆盖/暂停站点手动拨测、取消与刷新恢复、拨测记录筛选/搜索/详情（逐项耗时列）/导出全部与所选（含阶段耗时与合计字段）/重试（`probe_error`、取消、中断）、CSV BOM 与公式注入防护、删除站点后快照、1440/1280/1024/768/390 无页面横滚、设置/详情弹窗窄屏无横滚；`link` 组覆盖域名管理页发送到拨测三种动作/来源标签/单次出口/不建立持续同步。
- **真实实例验证**：运行 `tools/verify.ps1`（全量后端、Ruff、Pyright、前端构建、API 冒烟、常驻实例门禁与浏览器验收）；涉及构建或后端改动后确认本机常驻 WebUI 已加载最新代码，并只读走查 `/probes` 与域名管理联动入口，不改变监听/认证模式。
- **未自动化/部署环境验证**：真实外网拨测与 DoH 可用性、Linux 实机 systemd 守护、触屏硬件与读屏软件需在目标环境明确授权后验证。

### 已确认的补充决策

- 已选定方案 A 经典清单台作为实现基底：站点清单主页签 + 拨测记录与出口配置页签 + 弹窗详情；B/C 原型仅保留作对比，不实现多套布局。
- 运行控制只做“取消 + 重试失败/未完成”，不做暂停/继续/强制停止；重试不重开终态轮次，不自动重试站点异常结论。
- 轮次创建即持久化并新增逐项快照表；启动时活动轮次标 `interrupted`，未完成项原因“服务重启中断，未执行”，可查看与重试；历史默认保留 30 天。
- 出口配置独立入口；默认出口、单站覆盖、单次选择统一遵循“需要代理则至少一个启用代理，否则拒绝且不回退直连”；配置/结果/导出/错误均不泄露代理凭据。
- 注册局状态（RDAP/WHOIS）检查后置为可选检查项；本轮仅预留结构与原因码扩展位，不改变现有判定。
- 域名管理页“发送到拨测”支持加入清单、立即拨测、加入并拨测三种动作；拨测模块只接收主机名列表与可选来源标签，来源标记为 `Cloudflare · 账号`。
- 目标部署服务器为 Linux，部署文档保留启动与守护说明；首期不做告警通知、远程节点、趋势图表与多租户。
- 默认检测以轻快省流量为目标：默认基础方式 `minimal` 只发一次 HEAD 请求探测路径（默认 `/robots.txt`，支持单站健康检查路径覆盖），任一 HTTP 响应即视为正常并直接结束，成功时不查 DNS、不请求首页、不读取正文，仅探测路径无 HTTP 响应时才补查 DoH 归因；`head`/`standard` 保留为进阶方式，首页只作参考，反爬/JavaScript 挑战不执行脚本、不绕过；站点清单与详情提供“打开网站”新标签外链作为人工浏览器查看入口；每轮并发可配置（默认 32、范围 1–200，旧历史按 4 兼容），定时关闭、间隔 60 分钟、历史保留 30 天；新增代理入口提供手动粘贴、按需只读本机发现（点击触发、结果缓存在当前浏览器 localStorage 并显示更新时间与相对时间、默认不逐个 DoH 验证并可开启验证）与保存前连通性测试。
- 阶段耗时与单站合计耗时作为结果的一等展示字段：结果顶层 `elapsed_ms` 按已执行阶段求和，界面在站点清单/卡片、站点详情与历史、轮次详情逐项表与最新/轮次 CSV 导出中标注 DNS、探测路径、首页（如执行）与合计耗时；耗时采集仅基于已有阶段计时，不改变探测流程与并发。
