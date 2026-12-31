## 网站拨测与健康检查设计

本文定义网站拨测板块的设计正本：独立站点清单、DNS 与 HTTP 探测、健康判定、定时调度、独立出口配置、轮次记录与重试、历史分析、数据存储及 Cloudflare 域名页联动。接口字段与错误模型以 [API_CONTRACT.md](API_CONTRACT.md) 为正本。

- 需求基线见 [REQUIREMENTS.md](frontend/prototype/site-probes-v2/REQUIREMENTS.md)。
- 方案 A 规格见 [site-probe-redesign.md](specs/site-probe-redesign.md)。
- 历史分析变更规格见 [site-probe-analytics.md](specs/site-probe-analytics.md)。
- 后端模块职责见 [BACKEND.md](BACKEND.md)。
- 产品取舍见 [DECISIONS.md](DECISIONS.md)。

**状态**：已实现。后端领域包 `webui/backend/site_probes/`、路由、SQLite 表与增量迁移、应用生命周期内的定时线程、启动中断恢复、前端 `/probes` 四页签工作区（站点清单 / 拨测记录 / 历史分析 / 出口配置）与域名管理页“发送到拨测”联动均已落地；契约测试、后端单测与 Playwright 拦截验收覆盖本文规则。

- 轻量默认与健康路径设计见 [specs/site-probe-fast-default.md](specs/site-probe-fast-default.md)。
- 基础模式仅 HEAD 探测路径与阶段耗时展示见 [specs/site-probe-basic-mode-timing.md](specs/site-probe-basic-mode-timing.md)。
- 历史分析口径、接口与图表设计见 [specs/site-probe-analytics.md](specs/site-probe-analytics.md)。
- 站点清单卡片视图、单行分档工具栏与摘要抽屉见 [specs/site-probe-card-view-summary-drawer.md](specs/site-probe-card-view-summary-drawer.md)。
- 站点清单行快捷操作气泡与右键菜单见 [specs/site-probe-row-quick-actions.md](specs/site-probe-row-quick-actions.md)。
- Linux 启动与 systemd 守护示例见 [DEPLOY.md](DEPLOY.md)，未在 Linux 实机验证。
- 单站独立通道与主机级隔离规格见 [specs/site-probe-single-channel.md](specs/site-probe-single-channel.md)。
- 正常判定标准（`any_http` / `http_200` 与 `http_status_error`）规格见 [specs/site-probe-ok-standard.md](specs/site-probe-ok-standard.md)。
- 无挑战 5xx 补查 DoH 与 `any_http` 5xx 收窄规格见 [specs/site-probe-5xx-recheck.md](specs/site-probe-5xx-recheck.md)。

### 目标与边界

网站拨测板块围绕“长期监测清单优先”工作：维护一批独立站点，按时或手动发起批量拨测，同时允许对任意主机做一次性拨测并保留轮次记录。核心回答三个问题：

- 最基础确认：Web 服务是否可达，以快速探测路径作为主要探活入口：默认 `/robots.txt`，可按站点配置同主机健康检查路径；默认基础方式只发一次 HEAD 请求，收到 HTTP 响应后按正常判定标准（`ok_standard`）判定：默认 `any_http` 对非 5xx HTTP 响应（或明确挑战响应）视为正常，无挑战标记的 5xx 补查 DoH 后按 DNS/状态判定，严格 `http_200` 仅状态码 200 正常。
- 域名解析是否正常、是否出现疑似停止解析的特征：默认基础方式在探测路径正常有响应时不查询 DNS，仅无响应或收到无挑战标记的 5xx 时补查 DoH 用于失败归因；`head`/`standard` 进阶方式先做 DNS 解析。
- 默认不请求首页、不读取响应正文；首页只在显式启用 `head`/`standard` 时作为参考，慢、超时、5xx 或反爬挑战不据此判失败；需要查看真实页面时使用“打开网站”在浏览器新标签页手动访问。

**设计选择**：

- **独立模块**：站点、策略、出口、轮次与历史由拨测模块自维护；Cloudflare 面板只是域名来源适配器，只发送主机名列表与可选来源标签，不传账号/zone 外键，不建立持续同步，便于以后独立部署。
- **长期清单与一次性拨测**：站点清单支持单个添加、批量粘贴与 CSV 导入；域名管理页“发送到拨测”提供加入清单、立即拨测与加入并拨测三种动作。立即拨测不把未入清单主机加入清单，但保留轮次记录；已在清单主机被立即拨测时更新其最新结果与站点历史。
- **运行控制**：运行分 `batch`（批量）与 `single`（单站）两条通道；批量同一时间最多一个活动轮次，单站手动拨测拥有独立可配置并发（`single_probe_concurrency`，默认 4、范围 1–32，超出按 FIFO 排队）。
  - 所有活动运行中 `pending`/`running` 运行项的主机构成占用集合，同一主机严格互斥，未被占用的域名不被其他批量/单站/定时拨测阻塞。
  - 单目标手动请求与单目标重试进入 `single` 通道；只提供“取消 + 对失败/未完成项重试”，不提供暂停/继续、强制停止、执着模式、单站行内取消按钮或查询模式。
  - 取消保留已完成结果；重试新建关联轮次，不重开终态轮次。
- **检查项**：默认基础方式为单个快速探测路径的 HEAD 探测（默认 `/robots.txt`，可单站覆盖为健康检查路径），探测路径无 HTTP 响应时补查 DoH 查询 A/AAAA（Cloudflare/Google 主备切换）。
  - 进阶方式增加先DoH 解析、可选首页探测与停放/投诉特征检测。
  - 正常判定标准与探测方式正交：结论优先级为 `probe_error > suspected_suspended > dns_error > web_unreachable > http_status_error > ok`。
  - 停放/投诉特征始终独立优先判 `suspected_suspended`。
  - 结果与原因码结构预留后续可选检查阶段扩展位，本轮不实现注册局状态（RDAP/WHOIS）检查。
- **探测方式**：全局默认 + 单站覆盖，默认 `minimal`（快速基础方式：仅 HEAD 探测路径，正常非 5xx 响应时跳过 DNS、首页与正文；无响应或收到无挑战标记 5xx 时补查 DoH 归因），可选 `head`（进阶方式：先 DoH 解析，额外 HEAD 首页参考，不下载正文）与 `standard`（进阶方式：先 DoH 解析，GET 并读取正文前 64KB 做停放/投诉关键词检测）；单次轮次冻结每项生效探测方式与探测路径。
- **正常判定标准**：独立于探测方式，按探测路径最终 HTTP 状态码（跟随重定向后）判定。
  - 全局默认 + 单站覆盖，默认 `any_http`（非 5xx HTTP 响应且未命中停放/投诉特征即 `ok`；无挑战标记的 5xx 判 `http_status_error`，明确反爬挑战响应仍按状态码/挑战规则例外），严格 `http_200`（仅状态码 200 为 `ok`，其余状态码判 `http_status_error` 并写 `probe_path_status_error`）。
  - 标准本身不增加网络请求；例外是 `minimal` 对无挑战标记的 5xx 会补查 DoH 以区分 DNS 故障与 HTTP 状态异常；首页仍只作参考，不影响结论。
  - 挑战响应按状态码走标准（`any_http` 可达即 `ok` 并写 `http_challenge` 提示；`http_200` 下非 200 判 `http_status_error` 并保留挑战提示），不执行脚本、不自动重试；默认不引入浏览器自动化或挑战绕过。
  - 创建轮次时逐项冻结生效标准，重试沿用；修改标准只影响之后的轮次，不重算历史统计。
- **并发与轻量**：每轮并发数可在拨测设置中配置（`probe_concurrency`，默认 32、范围 1 到 200），创建轮次时冻结到轮次快照/运行项并写入审计，重试沿用冻结值；旧历史轮次缺少并发按 4 兼容。
  - 单站手动拨测同时执行上限另由 `single_probe_concurrency` 控制（默认 4、范围 1 到 32），修改保存后立即生效：调大立即派发排队项，调小不打断在途项。
  - 默认基础方式成功路径只发一次探测路径 HEAD 请求，不查 DNS、不请求首页，WordPress 等慢站或反爬挑战站点不会拖慢默认轮次；失败项才承担补查 DoH 的开销。
- **浏览器查看**：站点清单/卡片与站点详情提供“打开网站”外链，在浏览器新标签页打开 `https://{host}/`；它只是人工查看入口（真实浏览器可处理 JavaScript 挑战），不发起后端请求、不创建轮次、不写结果/历史/审计，也不属于检测项。
- **出口配置**：拨测出口独立于 Cloudflare API 出口代理，由独立“出口配置”页签维护默认出口与代理列表；代理列表为带“可用性”列的紧凑表格，支持逐条检查、加载动画、勾选批量测试/启用/停用/删除与不锁其他操作的测试队列；解析层级为单次显式选择 > 单站覆盖 > 全局默认。解析后任一项使用拨测代理池时必须至少启用一个代理，否则拒绝保存或发起，不回退直连。
- **部署形态**：整个 WebUI 部署到能访问目标网站的服务器，拨测从该服务实例的网络出口发起；不提供多地域探针节点或独立任务队列。
- **历史分析**：在 `/probes` 的“历史分析”页签按最近 24 小时/7 天/30 天查看总体站点可用率趋势与结论构成，仅纳入 `status=done`、`lane=batch`、`scope=all`、`retry_of=''` 且开始时间位于窗口内的全量批量轮次，可按触发来源筛选。
  - 可用率 `ok / completed`（完成样本包含正常、四类站点异常（含 `http_status_error`）与探测失败，所有非正常结论均计入分母；探测失败仍单独计数），`completed` 为 0 时为 `null`（图上断开）。
  - 统计直接聚合各轮冻结标准下保存的结论，不随当前设置重算。
  - 窗口内轮次数不超过 240 时逐轮返回并可点选查看该轮站点明细，超过 240 时按 15 分钟/1 小时/6 小时/1 天标准档（满足窗口时长/240 的最小档）按浏览器时区对齐分桶并按站点观测汇总（Σok/Σcompleted）。
  - 分析接口只读 `site_probe_runs` 与 `site_probe_run_items`，新增 `idx_site_probe_runs_started_at` 索引，不新增表或列。
  - ECharts 按需引入、懒加载，提供折线趋势、堆叠结论构成与数据表替代，轮次明细支持搜索、结论筛选、分页、返回与打开既有轮次详情弹窗。

**非目标**：

- 不做告警通知（邮件、Webhook、即时消息）、状态页、多地域探针、多租户、Excel 导出或自动同步 Cloudflare 域名变更。
- 不做页面内容篡改监控、SEO 或性能评分；不做单站详情趋势图、站点×轮次热力图矩阵、跨轮次站点异常排行或超过 30 天的长期趋势；不做单站独立间隔、分组策略模板或维护窗口；不引入无头浏览器执行 JavaScript 挑战、不破解验证码、不把“打开网站”包装成后台首页探测。
- 不修改 Cloudflare zone/DNS 记录，不修改 `cf_engine/` 与 Cloudflare API 调用链。
- 本轮不做注册局状态检查；后续可作为可选检查项扩展。

### 术语与对象模型

- **站点**：拨测清单中的一项，以规范化主机名唯一（小写、去除末尾点、保留子域，`www.example.com` 与 `example.com` 视为两个站点）。字段包含备注、`enabled`（参与定时与“全部启用”轮测；暂停后仍可被选中或单独手动拨测）、`source`/`source_label`（来源标记，如 `cloudflare` + `Cloudflare · 账号名`）、`probe_mode_override`、`probe_path_override`（留空使用默认 `/robots.txt`，非空为同主机健康检查路径）、`ok_standard_override`（`inherit` 或 `any_http`/`http_200`，默认 `inherit`）、`egress_override`；站点视图返回生效 `probe_path`。来源仅作字符串存储，不建立 Cloudflare 外键或运行时查询。
- **拨测轮次**：一次手动、定时或重试拨测，拥有唯一 `run_id` 与通道 `lane=batch|single`；手动请求中 `selected` 有效去重仅 1 个站点、`hosts` 规范化去重仅 1 个主机，或重试仅 1 个可重试目标时进入 `single`，`all`（即使仅 1 个启用站点）、多目标、定时轮次与多目标重试进入 `batch`；旧记录默认 `batch`。
  - 范围 `scope` 为 `all`（全部启用站点）、`selected`（所选站点，包含暂停站点）或 `hosts`（显式主机列表，一次性）。
  - 轮次创建时冻结基准出口/探测方式、单次出口选择、DoH、已启用代理 URL 列表与每项生效参数。
- **运行项**：轮次内一个主机项的持久化快照，含可空 `site_id`、主机名、状态、结论、结果 JSON、逐项生效出口/探测方式/探测路径、内部冻结代理地址、未完成原因与可重试标记。无外键级联，删除站点不影响轮次项。
- **单站结果**：已完成项写入 `site_probe_results`，供站点最新结果与站点历史查询；仅对仍存在的站点写入。字段含逐项生效 `egress_mode`/`probe_mode`/`probe_path`/`ok_standard`、DNS/探测路径（`robots` 键兼容承载，阶段内含 `path` 与 `challenge`）/首页阶段、结论与原因。
- **结论**：`ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`（探测路径收到 HTTP 响应但状态码不符合冻结的正常判定标准，站点侧异常且不自动重试）、`probe_error`（探测端/出口问题）。
- **轮次状态**：`running`、`cancelling`、`done`、`cancelled`、`failed`、`interrupted`（服务启动时恢复的运行中轮次）。
- **拨测代理**：独立于 Cloudflare API 出口代理的 HTTP/HTTPS 代理列表，含单项启用状态；保存在 SQLite `site_probe_proxies`，地址脱敏回显，凭据不进入结果、日志、审计、导出或错误信息。
- **停放与投诉特征**：识别停放页或投诉页的最终 URL 与正文前缀特征；轻量 HEAD 默认不读取正文，只匹配最终 URL。

### 总体架构

```mermaid
flowchart LR
    UI["拨测工作区<br>站点清单 / 拨测记录 / 历史分析 / 出口配置"] --> MGR["SiteProbeManager<br>批量单活动 + 单站 FIFO 池 / 主机占用 / 重试 / 调度"]
    SCHED["定时调度线程<br>到期触发"] --> MGR
    MGR --> RUNNER["批量执行器<br>冻结并发（默认 32）"]
    MGR --> SRUNNER["单站执行池<br>single_probe_concurrency（默认 4）"]
    RUNNER --> ITEM["单站检查器<br>DoH + 探测路径 + 可选首页"]
    SRUNNER --> ITEM
    ITEM --> NET["DoH 服务与目标站点"]
    MGR --> STORE["SiteProbeStore<br>站点 / 设置 / 代理 / 轮次 / 项 / 结果"]
    STORE --> DB[("SQLite cf_web.db<br>site_probe_* 表")]
    CF["Cloudflare 域名管理<br>发送到拨测"] -->|"主机名列表 + 来源标签"| API["FastAPI 路由 /api/v1/site-probes"]
    UI --> API --> MGR
```

管理器创建轮次时先把轮次与全部运行项写入 SQLite，再交给执行器；每项完成即更新该项快照，终态时更新轮次状态、写入站点结果、清理 30 天前历史并写审计。

历史分析经只读领域模块 `analytics.py` 读取 `site_probe_runs` 与 `site_probe_run_items`，不经过执行器或写入链路。服务启动初始化管理器时，把仍为 `running`/`cancelling` 的持久化轮次标为 `interrupted`，保留已完成项并标记未完成项。域名管理页只调用通用批量添加或轮次接口，不向拨测模块传递 Cloudflare 账号/zone 结构。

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
    NR -->|"是"| ST{"停放/投诉特征命中？"}
    ST -->|"是"| SUSP["疑似停止解析"]
    ST -->|"否"| C5{"无挑战标记的 5xx？"}
    C5 -->|"否"| STD{"按冻结 ok_standard 检查最终状态码"}
    C5 -->|"是"| Q5["补查 DoH A/AAAA 用于 5xx 复核"]
    Q5 -->|"NXDOMAIN / 无记录"| SUSP
    Q5 -->|"SERVFAIL / REFUSED / 错误"| DNSERR["解析异常"]
    Q5 -->|"DoH 不可达或失败"| PERRS["探测失败"]
    Q5 -->|"DNS 正常"| HSE["http_status_error<br>写 probe_path_status_error"]
    STD -->|"any_http 非 5xx / 挑战例外"| OK1["判定 ok 并结束<br>不查 DNS、不请求首页、不读取正文"]
    STD -->|"http_200 且状态码=200"| OK1
    STD -->|"http_200 且状态码!=200"| HSE
    NR -->|"否"| Q["HTTPS 与 HTTP 均无响应<br>补查 DoH 用于失败归因"]
    Q -->|"NXDOMAIN / 无记录"| SUSP
    Q -->|"SERVFAIL / REFUSED / 错误"| DNSERR
    Q -->|"DoH 不可达或代理错误"| PERRS
    Q -->|"DNS 正常且无响应"| F["无法访问"]
    M -->|"head / standard 进阶"| A["先 DoH 解析 A/AAAA"]
    A --> A1{"DNS 正常？"}
    A1 -->|"NXDOMAIN / 无记录"| SUSP
    A1 -->|"SERVFAIL / REFUSED / 错误"| DNSERR
    A1 -->|"DoH 不可达"| PERRS
    A1 -->|"是"| P["探测路径 HEAD/GET 与可选首页<br>head 仅响应头，standard 前 64KB"]
    P --> PK{"停放/投诉特征命中？"}
    PK -->|"是"| SUSP
    PK -->|"否"| STD2{"按冻结 ok_standard 检查探测路径状态码<br>首页仍只作参考"}
    STD2 -->|"满足"| OK2["记录结论 ok 与各阶段耗时"]
    STD2 -->|"不满足"| HSE
```

- 探测路径解析：单站 `probe_path_override` > 默认 `/robots.txt`；路径必须以单个 `/` 开头，只允许路径字符，禁止 `//` 开头、查询串、片段、空白、反斜杠、控制字符与 `..` 段，最多 200 字符；不改变请求 Host，非法路径保存返回 `400`，轮次创建时冻结每项生效路径。

### 拨测流程与判定模型

- **默认基础方式 (`minimal`)**：先按逐项冻结的探测方式使用 HEAD 请求生效探测路径（默认 `/robots.txt` 或单站健康路径），经该运行项冻结的出口与浏览器 UA；只读响应头、不读正文。
  - 收到 HTTP 响应后不请求首页、不写入 `home_skipped` 原因码（旧历史仍可读）；默认 DNS 结果记为 `dns.status=skipped`、`dns.elapsed_ms=0`，随后先检查停放/投诉特征。
  - 无挑战标记的 5xx 会补查 DoH A/AAAA，DNS 异常优先按 `suspected_suspended`/`dns_error`/`probe_error` 归因，DNS 正常时按冻结的 `ok_standard` 判 `http_status_error`。
  - 其余 HTTP 响应（含明确挑战 5xx）按冻结标准判定：`any_http` 仅非 5xx 或挑战响应为 `ok`，`http_200` 仅 200 为 `ok`，其余状态码判 `http_status_error` 并写 `probe_path_status_error`（含实际状态码与标准）；非 5xx 非 200 不补查 DNS。
- **基础方式失败归因**：探测路径在 HTTPS 与 HTTP 尝试后均无 HTTP 响应（含代理错误）时，或收到无挑战标记的 5xx 时，使用轮次冻结的主 DoH 解析器查询 A 与 AAAA 记录。
  - 主解析器请求层失败（网络错误、超时、非 200 响应或 JSON 无法解析）时切换备用解析器一次，两者均失败记为 `probe_error`；DoH 拿到有效响应（含 `NXDOMAIN`、`SERVFAIL`）时不切换备用。
  - `NXDOMAIN` 或 `NOERROR` 但无有效 A/AAAA 记为 `suspected_suspended`；`SERVFAIL`、`REFUSED` 与其他错误响应记为 `dns_error`。
  - DNS 正常但探测路径为代理错误记为 `probe_error`，其余无响应记为 `web_unreachable`；DNS 正常且探测路径为 5xx 时判 `http_status_error`。
- **进阶方式 (`head` / `standard`)**：先使用主备 DoH 查询 A 与 AAAA；解析失败时按前项规则直接得出 `probe_error`/`suspected_suspended`/`dns_error` 并跳过探测路径与首页。
  - DNS 正常后再请求生效探测路径（`standard` 使用 GET，`head` 使用 HEAD），显式启用首页探测：先 HTTPS，未收到任何 HTTP 响应时再尝试 HTTP；探测路径可达后才请求首页，记录参考状态，不影响站点结论；探测路径不可达时跳过首页。
  - 停放/投诉特征命中后，按冻结 `ok_standard` 检查探测路径最终状态码（首页状态不参与判定）；无挑战标记的 5xx 在 `any_http`/`http_200` 下均判 `http_status_error`。
- 对探测路径与首页最终 URL 主机做停放域名匹配；仅 `standard` 模式读取响应正文前 64KB 做关键词匹配，`minimal` 与 `head` 不读取正文（含回退 GET），只匹配最终 URL。只保存命中特征代码、标签与来源，不保存响应正文。停放/投诉特征命中时结论为 `suspected_suspended`（基础方式命中 URL 特征同样适用），且优先于状态码判定，与 `ok_standard` 无关。
- 反爬与 JavaScript 挑战：不执行 JavaScript、不引入无头浏览器、不破解或绕过挑战。
  - 仅识别明确信号（如响应头 `cf-mitigated: challenge`，或显式读取正文时的常见挑战页标记），写入 `http_challenge`（探测路径）或 `home_js_challenge`（可选首页）原因提示。
  - 挑战响应按状态码走标准：`any_http` 下仍判 `ok`，`http_200` 下非 200 判 `http_status_error` 并保留 `http_challenge` 提示，均不自动重试。
  - 无法仅凭响应头确认的页面不猜测，按普通 HTTP 响应记录；真实页面由用户通过“打开网站”在浏览器中查看。
- 轻量 HEAD 无响应回退：代理错误不触发同协议 GET 回退；连接、TLS、重定向或请求错误在同协议回退 GET 一次且只取响应头即关闭、不读取正文；超时直接尝试下一协议，避免超时时间翻倍。
- 判定规则自上而下匹配，先命中先定：

| 结论 | 命中条件 | 说明 |
| --- | --- | --- |
| `probe_error` | 主备 DoH 均不可达（基础方式仅失败或 5xx 补查或进阶方式）；代理连接失败；探测端网络/执行异常 | 探测端或出口问题，不归因网站异常 |
| `suspected_suspended` | DNS 返回 `NXDOMAIN` 或无有效 A/AAAA（基础方式在探测路径无响应或无挑战 5xx 后补查）；或命中停放/投诉特征（含基础方式 URL 特征） | 特征命中只标疑似并记录来源 |
| `dns_error` | `SERVFAIL`、`REFUSED` 或其他 DNS 错误响应 | 解析异常 |
| `web_unreachable` | 基础方式：探测路径无 HTTP 响应且补查 DNS 正常（非代理错误）；进阶方式：DNS 正常且未命中停放特征，但探测路径两协议均无 HTTP 响应 | 连接失败、超时或 TLS 错误 |
| `http_status_error` | 探测路径收到 HTTP 响应且未命中停放/投诉特征，但最终状态码不满足冻结的 `ok_standard`（`http_200` 下非 200，或 `any_http` 下无挑战标记的 5xx；挑战仍按挑战规则）；原因码 `probe_path_status_error` | 站点侧状态异常，不自动重试；首页状态不参与判定 |
| `ok` | 其余情况：探测路径收到 HTTP 响应且未命中停放/投诉特征，并满足冻结的 `ok_standard`（`any_http` 非 5xx 或挑战响应；`http_200` 仅 200；基础方式正常不要求先查 DNS，5xx 需补查且 DNS 正常；进阶方式 DNS 正常） | 首页慢/超时/5xx 仅作附加提示 |

- **代理出口与 5xx 复核边界**：经代理出口探测时，代理可能对 `NXDOMAIN` 或无法解析的主机返回 HTTP 502 响应；`minimal` 现在对无挑战标记的 5xx 补查 DoH，并把 DNS 停止解析/解析异常放在 HTTP 状态之前。
  - `any_http` 下无挑战标记的 5xx 不再判 `ok`，DNS 正常时判 `http_status_error`；明确反爬挑战 5xx 不触发补查并按挑战规则走状态标准；首页 5xx 仍只作参考。
  - DNS 主备仍只在请求层失败切换一次，异常 DNS 结果不与备用解析器二次确认，也暂不做 NS/RDAP 委派对比。

**停放与投诉特征**：常见停放/出售服务域名（如 `sedoparking.com`、`parkingcrew.net`、`bodis.com`、`above.com`、`dan.com`）与响应正文关键词（`domain is parked`、`domain is for sale`、`domain suspended`、`account suspended`、`clientHold`、`serverHold`、`域名已过期`、`域名已停用`、`域名已停止解析` 等），集中在领域常量中维护。

**HTTP 请求约束**：

- 禁用系统环境变量代理（`trust_env = False`）；直连不经过代理，代理模式显式使用该运行项冻结的代理地址。
- 开启 HTTPS 证书校验；TLS 错误记录为 TLS 错误，并允许 HTTP 回退继续判断 Web 可达性。
- 最多跟随 5 跳重定向并记录最终 URL；请求使用常见桌面 Chrome 浏览器 UA（`Mozilla/5.0 ... Chrome/136.0.0.0 Safari/537.36`，不暴露内部工具标识），首页使用浏览器导航 `Accept`，`robots.txt` 使用 `*/*`，并统一携带 `Accept-Language: zh-CN,zh;q=0.9,en;q=0.8`，避免站点按非浏览器 UA 拒绝请求或返回误导性 5xx；单次请求不重试（DoH 主备切换与 HEAD 条件回退 GET 除外）。
- 超时：探测路径连接 5 秒/读取 8 秒；首页连接 10 秒/读取 15 秒；DoH 5/8 秒。每轮并发数取拨测设置 `probe_concurrency`（默认 32、范围 1 到 200，轮次创建时冻结）。进阶方式单站内按 DNS → 探测路径 →（可选）首页顺序执行；基础方式先探测路径，无响应或返回无挑战标记 5xx 时补查 DNS。响应正文仅在显式 `standard` 模式读取前 64KB，`minimal`/`head` 只读响应头。

### 耗时采集与展示

- **阶段耗时**：`DnsView.elapsed_ms` 记录 DoH 解析及主备切换总耗时（跳过为 0）；`HttpStageView.elapsed_ms` 记录该阶段从开始到收到响应或失败的耗时（含 HTTPS→HTTP 与 HEAD→GET 回退）；首页阶段仅在进阶方式实际执行时记录。
- **单站合计**：`ProbeResultView.elapsed_ms` 为各已执行阶段 `elapsed_ms` 之和（跳过阶段不计）：基础方式正常非 5xx 仅探测路径；基础方式无响应或 5xx 补查为探测路径 + 补查 DoH；进阶方式为 DNS + 探测路径 +（可选）首页。旧历史结果没有顶层字段时，读取与序列化时按阶段求和补齐，不新增 SQLite 列。
- **界面标注**：站点清单表与卡片在 DNS 摘要中显示解析耗时（DNS 未查询显示“未查询”），探测路径与首页列显示“状态 · 耗时”；新增可隐藏的“耗时”列（卡片同步）显示合计耗时，悬停展示分项明细。
  - 站点详情元信息显示合计耗时，DNS/探测路径/首页阶段卡片显示各自耗时或跳过说明，最近历史表增加“耗时”列；轮次详情逐项表增加“耗时”列并在轮次元信息保留轮次总耗时。
  - 历史分析轮次站点明细工具栏搜索使用 `sr-only` 标签，不重复显示 `全部 N 个站点` 小字（计数由生效筛选条与表尾承担）；轮次列表头部不重复显示 `共 N 轮`，分页表尾保留 `第 a–b 条，共 N 条轮次`；轮次详情逐项表工具栏保留唯一 `显示 x/y 项` 结果数（无分页表尾），输入、类型筛选与结果数统一 `12px` 并垂直居中。
  - 时间文案沿用 `Nms` 与 `x.x 秒` / `N 毫秒` 格式。
- **CSV 导出**：站点最新结果与轮次详情（全部/所选）在既有字段后增加 `dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary`；跳过阶段数值为空字符串，合计非空，保留 BOM 与公式注入防护。

### 轮次、持久化、取消、重试与调度

- **创建与冻结**：运行分 `batch` 与 `single` 两条通道；`batch` 同一时间仅允许一个活动轮次（`running`/`cancelling`），已有活动批量轮次返回 `409`。
  - 所有活动运行（batch 与 single）中状态为 `pending`/`running` 的运行项主机名构成占用集合，发起请求或重试时目标主机与占用集合有交集返回 `409` 并列出冲突主机，不创建轮次、不写库。
  - `POST /runs` 支持 `scope=all|selected|hosts`、`site_ids`、`hosts`（规范化去重，1–2000 条）与 `egress_override=inherit|direct|proxy`；手动 `selected` 有效去重仅 1 个站点、`hosts` 去重仅 1 个主机进入 `single`，`all`、多目标与定时进入 `batch`。
  - 批量仅在无活动批量且目标主机未被活动单站占用时可创建，可与不重叠的单站轮次并行。
  - 单站轮次进入独立 FIFO 队列与执行池，同时在途上限取设置 `single_probe_concurrency`（默认 4、范围 1–32），超限轮次保持 `running` 且运行项 `pending` 并在总览 `active_single_runs` 可见；调大立即派发排队项，调小不打断在途项。
  - `all` 批量轮次创建时把未拨测站点（无最新结果）稳定排在已拨测站点之前，组内保持清单顺序；`selected`/`hosts`/重试不重排。
  - 创建时为每个目标解析并冻结生效出口、探测方式、判定标准（单站 `ok_standard_override` 非 `inherit` 取覆盖值，否则继承全局 `ok_standard`）、探测路径、所用代理地址，并冻结轮次并发数（取设置 `probe_concurrency`）与轮次基准判定标准，保存轮次与全部运行项到 SQLite；运行中配置变化只影响后续轮次。
  - `all` 只包含启用站点；`selected` 包含所选暂停站点；`hosts` 按主机名匹配清单站点（存在则关联 `site_id` 并继承其覆盖，否则 `site_id=null` 且不加入清单，路径为默认 `/robots.txt`、标准为 `inherit`）。
- **执行与逐项落库**：批量执行器按轮次冻结并发数为每个运行项构造独立出口快照调用检查器；单站执行池按当前 `single_probe_concurrency` 派发 FIFO 队列（单站轮次仅 1 项，实际并发 1），每项使用轮次冻结的出口/探测方式/路径/并发字段。
  - 每项完成后立即更新 `site_probe_run_items`（状态、结论、结果 JSON），运行中可通过快照轮询真实进度、当前处理站点与结论计数；站点概览 KPI 由前端按活动快照实时派生最新已知结论（见“前端页面与联动”），落库仍只在终态执行。
  - 结果不包含代理地址与响应正文；审计记录含 `probe_mode`、`concurrency`、`retry_of`、`lane`。
- **终态落库**：终态时更新 `site_probe_runs` 状态、计数、耗时与错误，同步逐项终态，已存在站点写入 `site_probe_results`，清理 30 天前轮次/运行项/站点结果，并写 `kind=site_probe_run` 审计（触发方式、范围、出口/方式、计数、`retry_of`，不含地址/凭据/响应正文）。终态落库失败时内存轮次记为 `failed` 并保留错误，不伪造终态历史。
- **取消**：`POST /runs/{run_id}/cancel` 将 `running` 转为 `cancelling` 并置停止事件，幂等；已完成项结果保留并写入对应站点；未完成项记为 `cancelled`、`incomplete_reason="已取消，未执行"`，不写站点结果、不覆盖站点最新结果。终态轮次取消返回 `409`。
- **重试**：`POST /runs/{run_id}/retry` 只选取终态轮次中的 `probe_error` 或未完成/取消项，不重试 `ok`、`suspected_suspended`、`dns_error`、`web_unreachable`、`http_status_error`。
  - 新轮次记录 `retry_of=原 run_id`、`trigger=manual`，按最终可重试目标数判定 `lane`（1 个为 `single`，多个为 `batch`），沿用原轮次冻结的 DoH、基准出口/探测方式/判定标准、并发数（旧轮次按 4，缺省标准按 `any_http`）、单次覆盖以及每个重试项的生效出口/探测方式/探测路径/判定标准/代理地址（即使当前配置已变化）。
  - 原轮次与运行项快照不变。
  - 重试同样受主机级占用与目标通道规则约束（批量重试需无活动批量；单目标重试可与其他通道并行，但主机被占用返回 `409`）。
  - 没有可重试项返回 `400`；原轮次仍在运行返回 `409`；原站点已删除时以 `site_id=null` 执行且不写站点历史。
- **重启恢复**：服务启动初始化管理器时调用恢复逻辑，把 SQLite 中 `running`/`cancelling` 轮次标为 `interrupted`，按已完成项重算计数与耗时，未完成项标 `cancelled`、`incomplete_reason="服务重启中断，未执行"`；已完成项结果保留在该轮次详情，轮次可在“拨测记录”查看与重试。内存保留最近 20 个终态快照，但 SQLite 中的终态/中断轮次始终可按 `run_id` 读取详情。
- **轮次记录接口**：`GET /runs` 分页列出终态/中断轮次（`status` 筛选、`q` 搜索 run_id/主机名、`limit≤100`、`offset`）；`GET /runs/{run_id}` 活动轮次返回内存快照，终态/中断从 SQLite 返回完整快照。
- **定时调度**：定时设置默认关闭，间隔默认 60 分钟（5–1440）；开启后若从未有定时轮次或已超过间隔则立即到期，之后按间隔执行；定时轮次只包含启用站点且 `lane=batch`；到期遇活动批量轮次跳过并顺延一个间隔，仅因与活动单站占用主机重叠而无法启动时不推进到期时间，由 1 秒调度 tick 在占用释放后自动重试；无启用站点不创建空轮次。单站仅提供启用/暂停自动拨测开关，不提供单站独立间隔。
- **站点结果清理**：站点结果与轮次/运行项默认保留 30 天；删除站点只删除站点与其站点结果，保留轮次与运行项快照。

### 出口配置与 DoH

- **优先级与校验**：生效出口按 单次显式选择 > 单站覆盖 > 全局默认 解析；生效探测方式按 单站覆盖 > 全局默认 解析；生效探测路径按 单站 `probe_path_override` > 默认 `/robots.txt` 解析。
  - 默认出口为 `proxy` 或任一站点覆盖为 `proxy` 时，保存设置、保存站点覆盖或保存代理列表都必须至少保留一个启用代理，否则返回 `400`；启动轮次时按解析后的每个运行项再次校验，任一项需要代理但无启用代理即返回 `400`，不回退直连。
  - 站点探测路径非法（完整 URL、`//` 开头、查询串、片段、空白、反斜杠、控制字符、`..` 段或超过 200 字符）返回 `400` 且不保存。
- **独立持久化**：拨测代理保存在 `site_probe_proxies`，与 Cloudflare API 出口代理（`services/proxy.py`）完全独立；列表以紧凑表格展示（选择、代理、启用、可用性、操作列），支持 HTTP/HTTPS、手动粘贴添加（用于远程、带凭据或无法自动发现的本机入口）、单项开关、删除、本机发现、逐条可用性检查与勾选后的批量测试/启用/停用/删除，重启后保留。仅支持 `http://`/`https://`，不引入 SOCKS 依赖。
- **前端入口**：默认出口模式与拨测代理统一在 `/probes` 的“出口配置”页签维护；“拨测设置”弹窗只维护定时开关、间隔、默认探测方式、默认正常判定标准（`any_http` / `http_200`）、每轮并发数（1–200，默认 32）与 DoH 主解析器，并提示出口配置已独立。保存出口配置时先校验代理是否满足默认/单站覆盖需要；涉及默认出口从 `proxy` 切回 `direct` 时先保存设置再保存代理，避免被旧设置拦截。
- **冻结快照与脱敏**：轮次创建时冻结已启用代理 URL 列表及每项所用代理；重试沿用旧轮次冻结值。代理地址与凭据保存在配置同目录 `cf_web.db`，API 只返回脱敏地址（去掉 userinfo）；不进入结果、导出、日志、审计或错误信息；保存与测试审计只记录数量类明细。
- **连通性测试**：`POST /proxy/test` 接收草稿条目（已有条目传 `id`，新条目传 `url`），经每个代理向所选 DoH 查询一次 `example.com` A 记录，返回逐条成功/失败、耗时与错误摘要，不保存结果、不回显地址/凭据。
  - 前端按“可用性”列逐条发起检查或勾选后批量检查，单条最多 4 路并发队列、按条目稳定 key 回填结果与上次测试时间。
  - 检查时仅当前条目显示旋转加载动画，不锁定其他条目的开关/检查/删除、勾选、添加、发现、保存与关闭等操作，已删除条目的迟到结果丢弃。
- **本机代理发现**：`GET /proxy/discover` 只读枚举本机代理进程（mihomo/clash/verge、v2ray/xray、sing-box 等）监听端口、mihomo 内核进程 `-d`/`-f` 配置与回环控制 API `/configs`。
  - 参数与控制口：支持空格与 `--flag=value` 两种参数写法、相对 `-f` 以 `-d` 为基准、Windows 长路径前缀剥离，控制口地址 `0.0.0.0`/`[::]`/`:::` 通配绑定归一为回环，拒绝非回环、带 userinfo 或路径的地址。
  - `-ext-ctl`/`-secret` 优先于配置，仅命令行声明控制口的进程同样排除控制端口并只读查询运行时端口。
  - 平台枚举：Linux 监听端口读取 `/proc/net/tcp*`，Windows 优先使用原生 Win32 API（`Toolhelp32Snapshot` + `NtQueryInformationProcess` + `GetExtendedTcpTable`）枚举进程、命令行与监听端口，失败时回退 PowerShell/WMI，避免每次启动 PowerShell/WMI 的固定等待。
  - 入口筛选：仅保留 HTTP/混合入口（listener 名称作为入口短名），排除 SOCKS 专用端口、控制口与控制管道。
  - 客户端与内核标注：GUI 客户端进程（如 `clash-verge.exe`）单独标注为 `Clash Verge 客户端`，其监听端口默认作为候选列出（开启 DoH 验证时再淘汰）；`verge-mihomo.exe` 等内核按 `-d`/`-f` 是否位于 Clash Verge 目录区分 `Clash Verge` 与独立 `mihomo`。
  - 排序与去重：按来源优先级去重最多 16 个候选，按 PID 顺序稳定枚举。
  - 默认不逐个做 DoH 验证：直接返回本机候选并假设可用（`verified=false`、`skipped=0`、逐项 `elapsed_ms=0`），可能含 SOCKS 或客户端内部端口，前端标注“未验证（按可用处理）”。
  - 验证开关：传入 `verify_connectivity=true` 时才以最多 16 并发（全部候选一次并发）经所选 DoH 解析器查询一次 `example.com` 的 A 记录，只返回可用 HTTP 候选并报告 `verified=true`、候选/跳过计数与逐项耗时（超时 3s/5s）。
  - 候选项返回 `group`（代理实例分组，同名客户端多实例按 PID 顺序追加 `实例 1`/`实例 2`）、`name`（实例内端口/入口短名）、`source`、`label` 与耗时。
  - 缓存：发现不在后端保存结果、不写审计、不改变配置，但前端将最近一次结果缓存在当前浏览器 localStorage（键 `cf-site-probes-proxy-discovery`，含候选列表、`discovered`/`skipped`/`verified`、`checked_at` 与扫描时是否开启 DoH 验证）。
  - 缓存恢复：刷新或重开页面自动恢复并显示“更新时间：距今相对时间（本地时间）”，停留期间相对时间定时刷新。
  - 重新扫描：再次点击“发现本机代理”重新扫描并覆盖缓存，扫描失败保留上次缓存并提示，不返回 secret/凭据/本机路径/响应正文。
  - 范围：仅覆盖当前主机可见进程，WSL/容器入口需手动填写。
- **DoH 主解析器**：Cloudflare 或 Google，另一个作为备用；仅请求层失败切换一次。

### 数据模型与保留策略

`db.init_db` 以 `CREATE TABLE IF NOT EXISTS` 与 `ALTER TABLE ADD COLUMN` 增量创建/迁移以下表，不破坏旧库数据：

| 表 | 列与用途 |
| --- | --- |
| `site_probe_sites` | `id`、`host` 唯一、`note`、`enabled`、`source`（默认 `manual`）、`source_label`、`probe_mode_override`（默认 `inherit`）、`probe_path_override`（默认空字符串）、`ok_standard_override`（默认 `inherit`）、`egress_override`（默认 `inherit`）、`created_at`、`updated_at` |
| `site_probe_runs` | `id` 主键、`trigger`、`status`（含 `interrupted`）、`scope`（含 `hosts`）、`lane`（`batch`/`single`，默认 `batch`）、`egress_mode`、`egress_override`、`retry_of`、`doh_provider`、`probe_mode`（默认 `minimal`）、`ok_standard`（默认 `any_http`）、`concurrency`（新轮次默认 32；旧库补列默认 4）、`proxy_urls_json`（内部冻结代理列表，不对外返回）、`total`、`counts_json`、`started_at`、`finished_at`、`elapsed_ms`、`error`；索引 `idx_site_probe_runs_started_at(started_at)` 服务历史分析窗口查询 |
| `site_probe_run_items` | 自增主键、`run_id`、`position`、可空 `site_id`、`host`、`status`、`verdict`、`result_json`、`egress_mode`、`probe_mode`、`probe_path`（默认 `/robots.txt`）、`ok_standard`（默认 `any_http`）、`proxy_url`（内部冻结）、`incomplete_reason`；唯一 `(run_id, position)`，索引 `(run_id, position)` 与 `host`；无外键级联 |
| `site_probe_results` | 自增主键、`run_id`、`site_id`、`host`、`checked_at`、`verdict`、`ok_standard`（默认 `any_http`）、`reasons_json`、`dns_json`、`robots_json`（含阶段 `path`/`challenge`）、`home_json`；索引 `(site_id, checked_at DESC)` 与 `(run_id)`；仅保存仍存在站点的结果 |
| `site_probe_settings` | 单行设置：`schedule_enabled`、`schedule_interval_minutes`、`egress_mode`、`doh_provider`、`probe_mode`（默认 `minimal`）、`ok_standard`（默认 `any_http`）、`probe_concurrency`（默认 32）、`single_probe_concurrency`（默认 4、范围 1–32）、`updated_at` |
| `site_probe_proxies` | `id` 文本主键、`url` 唯一原始地址、`enabled`、`position`、`created_at`、`updated_at` |

- **增量迁移**：旧库补列并新建 `site_probe_run_items` 与索引。
  - `site_probe_sites`：来源/覆盖/路径/判定标准覆盖列（`ok_standard_override` 默认 `inherit`）。
  - `site_probe_runs`：`lane`（默认 `batch`）/`egress_override`/`retry_of`/`proxy_urls_json`/`concurrency`/`ok_standard`（默认 `any_http`）。
  - `site_probe_run_items`：`probe_path`/`ok_standard`（默认 `any_http`）。
  - `site_probe_results`：`ok_standard`（默认 `any_http`）。
  - `site_probe_settings`：`probe_mode`/`ok_standard`（默认 `any_http`）/`probe_concurrency`/`single_probe_concurrency`（默认 4）。
  - 既有数据保留（旧轮次默认 `lane=batch`、`probe_mode=standard` 解释，旧轮次 `concurrency` 按 4 展示，旧判定标准与旧结论不重算）。
  - 新增 `probe_concurrency` 列时一次性把旧库全局默认 `probe_mode='head'` 迁移为 `minimal`，单站覆盖保留，迁移后用户手动选择 `head` 不会被后续启动重置。
- **删除与清理**：删除站点删除 `site_probe_sites` 行与该站点 `site_probe_results`；轮次、运行项快照不删除。终态落库与启动恢复时清理 30 天前轮次/运行项/站点结果。
- **耗时与跳过状态**：`site_probe_results` 的阶段 JSON 中已含各阶段 `elapsed_ms` 与 `dns.status`（可为 `skipped`）；顶层 `elapsed_ms` 由各阶段求和派生，不新增列；旧库与旧历史无需迁移即可展示。
- **规模边界**：`GET /sites` 一次返回全部站点与最新结果（前端本地筛选/排序/分页，默认每页 50 条，可选 50/100/200）；批量导入单次最多 2000 条/2 MB；批量拨测主机最多 2000 个；拨测代理最多 50 个；轮次列表默认 20 条/页（接口上限 100）。

### 接口契约

统一前缀 `/api/v1/site-probes`，沿用鉴权、统一错误结构与 `response_model`；完整字段、枚举与错误码以 [API_CONTRACT.md](API_CONTRACT.md) 的“网站拨测接口”为准：

- `GET /sites`：站点清单与最新结果（含 `source`/`source_label`/覆盖字段、`elapsed_ms` 与 `dns.status=skipped`）、摘要计数、活动批量轮次快照 `active_run`、活动单站轮次快照列表 `active_single_runs`、最近终态轮次摘要与设置。
- `POST /sites`：添加单个站点（默认 `source=manual`）；无效 `400`、重复 `409`。
- `POST /sites/bulk`：批量添加，支持可选 `source`/`source_label`；返回 `added`/`existing`/`invalid`、`invalid_items`、`added_hosts`/`existing_hosts`；已存在站点不覆盖备注、启用状态、来源与覆盖设置。
- `PATCH /sites/{site_id}`：修改备注、启用状态、`probe_mode_override`、`probe_path_override`、`ok_standard_override` 与 `egress_override`；非法路径或单站代理覆盖无启用代理返回 `400`，非法标准枚举返回 `422`。
- `POST /sites/bulk-status`、`POST /sites/bulk-delete`、`DELETE /sites/{site_id}`：批量启用/暂停、批量或单条移出站点（保留轮次快照）。
- `POST /runs`：手动启动 `all`/`selected`/`hosts` 轮次并可选 `egress_override`；按通道规则进入 `single`/`batch`，受主机级占用与批量单活动约束；创建时冻结每个站点的生效探测路径、生效判定标准与轮次并发数，返回创建即持久化的快照（含 `lane` 与 `ok_standard`）。
- `GET /runs`：分页列出终态/中断轮次，支持 `status`、`q`、`limit`、`offset`，摘要含 `ok_standard` 与六类结论计数。
- `GET /runs/{run_id}`：活动轮次返回内存快照，终态/中断从 SQLite 返回完整详情（含逐项结果、冻结判定标准、未完成原因与可重试标记）。
- `POST /runs/{run_id}/cancel`：取消活动轮次；已结束返回 `409`。
- `POST /runs/{run_id}/retry`：创建仅含 `probe_error`/未完成项的重试轮次并按可重试目标数进入 `single`/`batch`、记录 `retry_of`，沿用冻结参数，受对应通道与主机占用规则约束。
- `GET /sites/{site_id}/history?limit=50`：站点历史结果（默认 50、最大 200，最新在前），来自 SQLite。
- `GET /analytics/availability`：历史分析可用率与摘要（`range` `24h`/`7d`/`30d`，`trigger` `all`/`scheduled`/`manual`，`tz_offset_minutes`；≤240 轮逐轮、>240 轮标准时间桶；`window_start`/`window_end`/`granularity`/`bucket_seconds`/`points`/`summary`；`completed` 为六类计数之和、`site_abnormal` 含 `http_status_error`、可用率 `ok / completed`）。
- `GET /analytics/runs`：分析口径内的轮次摘要分页（`range`/`trigger`/`limit≤100`/`offset`，按 `started_at` 倒序、同时间按 `run_id` 倒序；每项含 `ok_standard` 与六类计数）。
- `GET /analytics/runs/{run_id}/sites`：仅接受分析口径内的已完成全量批量轮次（否则 `404`），按 `site_probe_run_items.position` 顺序返回站点、`in_sites`、状态、结论、`ok_standard`、原因与耗时；不返回代理地址、响应正文或完整 DNS/HTTP 结果。分析接口全部只读，不写数据库/审计、不发起探测。
- `GET /settings`、`PUT /settings`：定时开关、间隔、默认出口、DoH 主解析器、默认探测方式、默认正常判定标准（`ok_standard`，默认 `any_http`；省略时保留已保存值）、每轮并发数（`probe_concurrency`，默认 32、范围 1–200）与单站手动并发数（`single_probe_concurrency`，默认 4、范围 1–32，保存后立即生效）；保存时校验并发范围/类型、判定标准枚举与默认/单站代理覆盖的启用代理要求。
- `GET/PUT /proxy`、`POST /proxy/test`、`GET /proxy/discover`：拨测代理读取、保存、连通性测试与本机只读发现；保存校验默认出口或单站代理覆盖至少一个启用代理。

CSV 导出由前端生成，统一使用 UTF-8 BOM 与公式注入防护（`= + - @ Tab CR` 起始单元格前置 `'`）：站点清单最新结果文件名 `site_probe_latest_<时间戳>.csv`，字段含 `ok_standard`（最近结果标准）、`ok_standard_override`、`effective_ok_standard`；轮次详情导出全部/所选文件名 `site_probe_run_<run_id>_all_<时间戳>.csv` / `site_probe_run_<run_id>_selected_<时间戳>.csv`，字段含逐项生效出口/探测方式/判定标准/探测路径、结论/原因、未完成原因、阶段摘要与阶段耗时（`dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary`）。

### 前端页面与联动

- **入口与结构**：独立路由 `/probes`，侧栏“网站拨测”入口；工作区头部与页签 `站点清单 / 拨测记录 / 历史分析 / 出口配置`。页签为同一模块的并列视图。
  - 站点详情、轮次详情、添加、设置与移除确认使用页内模态弹窗，复用 `useDialogFocus` 的焦点圈定、Esc 关闭与触发按钮回焦。
  - 独立部署时隐藏域名管理入口即可，拨测页不依赖 Cloudflare 目录模块。
  - 页签状态与地址栏及浏览器偏好同步：`站点清单` 为默认页签并省略查询参数，`拨测记录`/`历史分析`/`出口配置` 分别使用 `?tab=runs`/`?tab=analytics`/`?tab=egress`（保留其他查询参数，使用 `replace` 更新，不新增历史记录）。
  - 合法 URL 参数优先，缺失时回退到 localStorage `cf-site-probes-tab` 记住的上次页签，再回退站点清单；非法参数被忽略并规范化，隐私模式下存储不可用不阻断（URL 仍保持刷新后的页签）。
  - 页签按钮采用 roving tabindex，支持 `←`/`→`/`Home`/`End` 切换并移动焦点；启动/重试轮次、添加/批量导入站点等自动切回站点清单时同样同步偏好与 URL。
  - 域名管理页“打开网站拨测”显式导航 `/probes?tab=sites`，确保进入站点清单而不受已记住页签影响。
- **参考实现与共享原语**：以 `ZonesPage.tsx` 的主数据表/批量操作浮条（停靠型 `.bulk-bar`）/工具栏/卡片视图与摘要抽屉为参考。
  - 站点清单复用 `DataTableHead`、`ResizableColgroup`、`TableDisplayControl`、`useTablePreferences`、`FilterConditionsPanel/Chips/Trigger`、`useViewMode`/`ViewModeToggle`、`useCardDisplayMode`/`CardListOptions`、`useToolbarTier`、`ToolbarMoreSheet`、`BottomSheetDialog`、`SideSummaryDrawer`、`TableFooter`、`TablePagination` 与共享按钮、开关、Toast。
  - 站点清单行操作复用 `RowActionMenu`/`focusRowActionEdge`/`table-row-actions.css`（参考 `ZonesPage` 已验收行快捷操作状态机）并由 `buildSiteActions` 统一构造动作。
  - 拨测记录表按“查找表 + 行操作列”档复用同一组共享主表原语（`records-table` 原生表、`DataTableHead`、`ResizableColgroup`、`TableDisplayControl`/`useTablePreferences`、条件筛选/`ActiveFilterBar`、`TableFooter`、加载骨架与原因气泡），不另写近似表头或显示选项。
- **站点清单页签**：
  - **摘要区与 KPI 卡片**：摘要区由 10 张 KPI 卡片（全部站点/已启用/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败）作为唯一计数来源，顶部不重复展示纯文本计数行；KPI 网格上方标注“站点最近结论”与“按最近一次已完成结果统计；本轮未完成站点沿用上次结论”。
    - 全部站点/需要关注/未拨测/正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败 9 张卡片为可点击筛选按钮（`aria-pressed` 与可见激活态），已启用保持只读统计。
    - 独立结论筛选按钮行已移除，主按钮为“立即拨测全部启用”（不重复启用数量）。
  - **状态行**：同时展示默认出口与代理可用状态、默认探测方式、默认判定标准、每轮并发、单站并发、DoH、最近轮次摘要；运行面板可见时该状态行改为展示本轮冻结参数（本轮出口/本轮探测方式/本轮判定标准/本轮并发/本轮 DoH、单站并发与最近轮次），不再同时展示默认参数。
  - **概览卡片与自动拨测**：概览顶行为整行自动拨测卡片：首行左侧为标题、启用开关（直接调用设置接口仅切换 `schedule_enabled`，保存中禁用防重入，失败保持原状态、就地提示并可重试）、已开启/已关闭状态胶囊与活动轮次实时徽标（如有）。
    - 首行右侧紧邻排列当前间隔（“每 X 分钟”）与“立即拨测全部启用”主按钮（窄屏整组换行仍保持间隔与按钮同排，按钮不单独占一行）。
    - 次行分列上次拨测（最近终态轮次时间与触发/状态，无则“尚未拨测”，活动轮次进行中且无终态时显示本轮开始时间）与下次倒计时（开启且未到期显示下次本地时间与每秒递减的 `HH:MM:SS`；`next_run_at` 已到点显示“即将开始”并触发一次概览刷新以衔接活动轮次或顺延；关闭显示“未开启”与“开启后立即到期”）。
    - 桌面 1280/1440 卡片左右留白均衡且不撑出页面，窄屏自然换行、小屏 KPI 卡片两列均衡展示。
    - 站点清单仅保留一张概览卡片，运行进度嵌入概览卡片顶部（状态、触发/范围、重试来源、已用时、进度条与唯一“已完成 x/y”、本轮实时区（等待拨测/正在拨测/未完成数量与“本轮已出结果”正常/异常摘要，展开可看六类明细）、当前处理站点、取消说明与操作按钮，不含冻结参数标签），其他页签不显示运行进度；活动单站轮次在概览卡片内显示“单站拨测实时（N 项）”汇总条（含等待/正在/已完成、本轮已出结果摘要与六类明细），无活动单站时隐藏。
  - 结论筛选与条件筛选“结论”字段共用条件状态中的单一 `verdict` 条件（`unique` 只允许一条），概览结论卡片、条件面板原生“结论”行与表内条件 chip 同步。
  - 需要关注卡片与“更多操作”中的“仅看异常”动作共用 `onlyIssues` 并同步 `aria-pressed` 激活态。
  - 任意筛选生效且站点非空时表格面板内显示共享 `ActiveFilterBar`（可移除搜索/仅看异常/条件 chips、`筛选后 x / 全部 y 个站点`、清除全部筛选），表尾显示 `（筛选前 y 条）`，筛选空态提供“清除全部筛选”。
  - **实时结论**：KPI 与结论筛选共用同一份“站点最新已知结论”实时派生：活动批量轮次（`active_run`）、活动单站轮次（`active_single_runs`）或本次观察快照中 `done` 项结果立即覆盖旧结论，`pending`/`running`/`cancelled` 项暂保留上次落库结论（从未拨测则仍为“未拨测”）。
    - 存在活动轮次时摘要区显示实时徽标（批量运行“实时同步中”、取消中“取消中”（存在并行单站时附 `· 单站 N`），仅单站显示“实时同步中 · 单站拨测 N 项”，不重复 x/y）及口径说明，KPI 卡片为唯一计数来源；本轮等待拨测、正在拨测、未完成数量与本轮已出结果汇总/六类明细只在运行面板与单站实时区展示，不混入 KPI 计数。
    - 终态桥接结果按 `checked_at` 与 `run_id` 去重，写入历史失败的 `failed` 快照不参与；结论筛选可与搜索、仅看异常、条件筛选叠加（AND）。
  - **主表列与实时状态**：主表列包含勾选、站点（仅主机名入口与打开网站新标签外链）、拨测状态（独立列；合并总览 `active_run` 与 `active_single_runs` 的运行项实时显示）。
    - `pending` 为带点状动画的“等待拨测中”，`running` 为带旋转图标的“正在拨测”，完成项即时显示其结论；单站排队项显示“等待拨测中”，无活动运行项或站点不在活动目标中时显示最近结论/未拨测；活动轮次中等待/正在拨测状态胶囊的悬浮说明补充“上次结论：X（仍计入‘站点最近结论’）”，无历史结论时说明“尚无历史结论（仍计入‘未拨测’）”。
    - 其余列包含原因、最近拨测（相对时间“刚刚/N 分钟前/N 小时前/N 天前”，每 30 秒刷新，悬停显示绝对时间与探测方式）、耗时（单站合计耗时，悬停显示分项，可经显示选项隐藏）、DNS 解析（摘要含耗时，未查询时显示“未查询”）。
    - 探测路径（默认 `/robots.txt` 或单站健康路径，摘要含耗时）、首页（可选，摘要含耗时）、生效出口（主值单行，覆盖来源、探测方式与路径在悬停提示和详情中）、探测方式。
    - 判定标准（可选列，默认显示；显示生效标准，悬停含覆盖来源与最近结果判定标准；旧列偏好缺失时插入在“探测方式”之后）、连续异常、自动拨测（启用/已暂停）、来源、备注。
    - 操作列（固定 `76px` 粘右、表头“操作”、每行仅一个 `32px` `⋯` 按钮，`aria-label="操作 {host}"`、`aria-haspopup="menu"`、`aria-expanded`/`aria-controls="site-probe-row-quick-menu"`；不再横排文字按钮）。
    - 主机名悬停/聚焦气泡、`⋯` 按钮、卡片头部 `⋯`、右键菜单与摘要抽屉共用 `buildSiteActions`，动作固定顺序 `查看完整详情/立即拨测/打开网站/移出清单`，禁用项显示原因并跳过键盘循环。
    - 每列只承载一个字段并保持单行省略与 `title` 完整值，活动轮次等待/正在拨测状态动画受 `prefers-reduced-motion` 约束。
  - **即时拨测与动作状态**：
    - “立即拨测”动作（快捷菜单与站点详情）按当前主机是否被任一活动运行项的 `pending`/`running` 项占用禁用并提示“该站点正在拨测中”，未被任何活动批量/单站占用的站点随时可发起；站点详情“立即拨测”同步按主机占用禁用。
    - “立即拨测全部启用”与多选批量拨测按活动批量轮次或目标主机重叠禁用并给出原因；所选仅 1 个站点时按单站请求处理，不受活动批量轮次阻断（仅受该主机占用约束）。
    - 移出/批量移出在存在活动批量或单站运行期间禁用。
  - **表格能力与视图**：
    - 支持搜索、排序（站点、拨测状态、最近拨测、连续异常；表头两态排序，卡片视图在“更多操作”排序分区选择）、表头列宽/列序拖动、显示选项三页签（偏好 `cf-site-probes-cols`；旧列偏好缺少新增列时按语义锚点插入且保留原顺序与宽度）、条件筛选与分页。
    - 视图未保存显式偏好时 `≤800px` 默认卡片、`>800px` 默认表格，手动切换写入 `cf-site-probes-view-mode` 并跨断点保持，只挂载一种视图。
    - 卡片视图默认简洁（仅保留身份、状态徽标、原因与最近拨测摘要、头部 `⋯` 入口与“更多字段与操作”入口，底部行内动作行已移除）。
    - 详细模式在“更多操作”的“卡片显示”分区切换，固定顺序展示全部业务字段与原始状态并忽略列显隐/列顺序且无展开入口。
    - 卡片密度偏好独立保存于 `cf-site-probes-card-display-mode`，默认简洁，非法值/读写异常回退简洁并保留会话内存态；卡片宽屏多列、`≤800px` 单列。
  - **工具栏与批量操作**：
    - 工具栏全宽度单行，按容器宽度三档（站点清单阈值 `<620px` 紧凑、`620–839px` 中档、`≥840px` 宽档；视口 `≤800px` 强制紧凑）。
    - 紧凑档仅搜索图标（`≤800px`）或内联搜索（`>800px`）+“更多操作”；中/宽档内联条件筛选、显示选项与选择范围，宽档再内联表格/卡片视图切换。
    - `≤800px` 搜索收为图标按钮 + 原生 `<dialog>` 底部搜索弹窗（自动聚焦、实时过滤、清除回焦、Enter/完成/Esc/遮罩关闭回焦、激活态与可访问名）。
    - “更多操作”桌面为锚定气泡、窄屏为模态底部弹窗，承载表格排序下拉或卡片排序分区、卡片显示分区（仅卡片视图）、列表视图切换（未内联时）、紧凑档条件筛选/显示选项/选择范围、仅看异常动作、重置排序（排序激活时）、卡片“选择本页全部/取消本页已选”、刷新与导出 CSV；行内项不在“更多操作”重复。
    - 选择跨分页与筛选保留（筛选/搜索/排序/每页条数/视图/密度切换不清空已选，只更新当前筛选内外计数），表头本页全选与卡片复选框只切换当前页 P，文案/可访问名含“本页”与数量。
    - “选择范围”菜单（受控锚定 `role="menu"`，与显示选项同档内联，紧凑档经“更多操作”退出后锚定“更多”按钮打开）按顺序提供全选/取消当前筛选结果（保留筛选外已选）、反选本页、反选当前筛选结果、全部反选（M-Y，副文案扣除已选 Y 条并选中其余 M-Y 条，行为同反选当前筛选结果）。
    - 仅存在筛选外已选时排在最后的“仅选当前筛选结果（M）”；副文案按当前已选数说明结果，禁用项在副文案位置显示可见原因。
    - 批量操作浮条（`.site-probe-bulk-bar`，材质与术语见 [BULK_DOCK_DESIGN.md](BULK_DOCK_DESIGN.md)）显示已选摘要（存在生效筛选或筛选外已选时附 `当前筛选内 Y · 筛选外 Z`）、反选当前页（N）、立即拨测所选（包含暂停站点，含目标主机占用/活动批量原因气泡）、启用/暂停自动拨测、移出清单与清除选择。
    - 工具栏控件同高 `32px`、同字号 `12px` 并垂直居中；工具栏不重复显示 `显示 x/y` 小字，结果与筛选计数由概览 KPI、`ActiveFilterBar` 与表尾 `TableFooter` 承担。
  - **站点摘要抽屉**：表格行/主机名、卡片非交互区域/主机名或简洁卡“更多字段与操作”打开右侧 `SideSummaryDrawer` 站点摘要。
    - `>800px` 为非模态分层覆盖层（无遮罩、无 body 让位、不抢/不困焦点，带适度阴影与聚焦层次，点击外部默认关闭且不抢焦点，点击内部不关闭，点击另一行/卡片切换内容且不重挂载，Esc/关闭回焦当前行/卡片触发元素）。
    - `≤800px` 为模态底部弹窗（遮罩、焦点圈定、正文内滚、关闭/遮罩/Esc 回焦）。
    - 标题为主机名，头部状态徽标（状态列可见时置顶），其余字段严格按当前显示选项可见列顺序展示且隐藏列不出现，打开期间随实时投影数据更新。
    - 动作“查看完整详情”“立即拨测”“打开网站（新标签外链）”“移出清单（危险）”与行快捷操作气泡、`⋯` 按钮、卡片入口共用同一动作构造器、顺序、禁用原因与处理函数。
    - 摘要“查看完整详情”/“移出清单”先进入 `closing` 并经动画结束/超时退出，`onExited` 后回焦原触发元素再打开完整详情弹窗或移除确认弹窗，不叠层、焦点不掉 `body`；关闭/取消目标弹窗回原触发元素，原行被移除时回退当前列表首个站点触发元素或“添加站点”回退按钮。
    - `prefers-reduced-motion` 保持顺序与终态；摘要内“立即拨测”保持摘要打开并复用占用/忙态禁用。
    - 行快捷操作气泡与右键菜单、卡片头部 `⋯` 均复用同一 `buildSiteActions`；主标识单击/`Enter`/`Space` 仍打开摘要并先关闭气泡。
  - **行快捷操作与右键菜单**：主机名悬停 `150ms`/键盘聚焦在侧边弹出 `248px` 纵向气泡（`role="menu"`、`aria-label="快捷操作 {host}"`、`aria-describedby` 指向提示行“点击主机名打开摘要”，动作顺序同摘要、行高 `36px`、仅提示行后一条分隔线、禁用项显示原因），移出 `180ms` 宽限供指针移入，失焦/点外/`Esc`/`Tab`/选择动作关闭。
    - `⋯` 按钮悬停不自动展开，点击/`Enter`/`Space`/`↑`/`↓` 或触屏点按展开同一气泡；`↑/↓/Home/End`、`Esc`/`Tab` 回焦不重开。
    - 程序化回焦（摘要/详情/移除弹窗关闭）不重开气泡；已有 `dialog[open]` 或 `.modal-backdrop` 时不弹出。
    - 行/卡片非交互区域右键与 `ContextMenu`/`Shift+F10` 打开同一动作集的上下文菜单并按指针/焦点定位，交互目标、文本选区与空白保留原生菜单，右键不改变勾选/批量范围/活动态且不打开摘要。
    - 气泡与右键菜单互斥，右键菜单真实滚动/缩放关闭并忽略无位移伪滚动事件；气泡 portal 到 body 不被表格横滚容器裁剪，右侧→左侧→上下回退并夹取视口，`≤640px` 回退上下方。
    - 打开/关闭不改变行高、列宽、滚动位置、勾选与批量范围，对应行/卡片以 `data-quick-open="true"` 高亮。
  - “打开网站”外链在站点清单行/卡片与站点详情提供，指向 `https://{host}/` 并带 `target="_blank"` 与 `rel="noopener noreferrer"`，只作浏览器人工查看，不调用后端接口、不创建轮次、不写结果/历史/审计。
  - 导出当前筛选后的最新结果 CSV，包含来源、覆盖设置、生效出口/探测方式/判定标准/探测路径、结论原因、阶段摘要与阶段耗时字段；活动轮次中按当前实时有效结论（含已完成项）导出，列结构不变。
- **站点详情弹窗**：展示最新结论与原因、结果采用的判定标准、测量条件（生效出口/探测方式/判定标准/探测路径及覆盖来源、DoH、最近拨测、合计耗时与分项明细、连续异常）、“打开网站”外链。
  - DNS（含耗时或未查询说明）/探测路径/首页阶段明细与最近 5 条历史（读取站点历史接口，含加载/空/错重试、“耗时”列与结果判定标准）。
  - 活动轮次中最新结论使用与列表/筛选相同的有效结论并提示历史与连续异常待轮次结束后落库。
  - 单站表单可修改备注、参与自动拨测开关、探测方式覆盖（`minimal` 为默认基础方式，`head`/`standard` 标为进阶）、探测路径覆盖（健康检查路径，前端校验格式）、正常判定标准覆盖（`inherit`/`any_http`/`http_200`）与出口覆盖，保存前提示无代理校验。
  - 已暂停站点仍可点击“立即拨测”以 `selected` 范围手动拨测，仅当该主机正在等待/拨测时按钮禁用并提示“该站点正在拨测中”。
- **运行进度与操作**：运行进度嵌入站点清单概览卡片顶部（不再作为独立卡片，其他页签不显示），展示状态、触发/范围、重试来源（如有）、真实已完成/总数（进度条与唯一“已完成 x/y”）、本轮实时区（等待拨测、正在拨测、未完成数量与“本轮已出结果”正常/异常摘要及可展开六类明细）、当前处理站点、已用时与取消/查看记录/重试失败/未完成（N）/关闭。
  - 冻结的出口/探测方式/判定标准/并发/DoH 在运行面板可见期间由概览状态行展示，不重复显示参数标签；本轮已出结果摘要与六类明细属于独立实时区，进度条仍只保留唯一“已完成 x/y”；活动批量轮次显示“取消本轮”，终态显示“查看记录”“重试失败/未完成（N）”“关闭”。
  - 单目标轮次（`lane=single`，含单目标手动与单目标重试）在站点行可观察（`site_id` 对应站点仍在清单中）时不显示页面运行面板与开始通知，反馈集中在站点行内状态（“等待拨测中/正在拨测/结论”）及原因/耗时/最近拨测的实时更新，同时其已完成项实时计入概览 KPI 与单站实时标识；概览卡片内显示单站实时汇总条（等待拨测/正在拨测/已完成、本轮已出结果摘要与六类明细）。
  - 前端跟踪本次会话发起的单站轮次以保留失败/进度错误短暂提示（同一 run 不重复）并在终态刷新总览、记录与历史；单站轮次不提供行内取消按钮（保留取消 API），仍写入“拨测记录”与站点历史。
  - 仅单目标且无站点行可观察（如已删除站点/非清单主机重试）时保留运行面板兜底；批量轮次（`lane=batch`）保留运行面板。页面刷新后单站行内状态从总览 `active_single_runs` 恢复，批量进度从 `active_run` 恢复。
  - 取消保留已完成结果与状态说明。
- **历史分析页签**：范围控制（时间范围 24 小时/7 天/30 天 + 触发来源全部/仅定时/仅手动 + 刷新 + 数据截至时间；两项筛选均带字段标签并同基线对齐）。
  - 指标与视图：3 张指标卡（区间可用率/有效轮次/最新轮次可用率）、ECharts 视图切换（可用率趋势/结论构成/数据表）、口径与粒度注记、文字摘要。
  - 轮次列表：开始时间、触发及轮次判定标准、状态、可用率、正常、站点异常、探测失败、操作；默认 20 条分页 10/20/50/100，最新在前。
  - 选中轮次站点明细（同卡片切换）：开始时间/触发/判定标准/耗时/可用率/正常/完成样本/样本量与六类计数摘要；站点表含判定标准列。
  - 站点表交互：主机搜索、结论单选菜单全部结论/正常/站点异常/HTTP 状态异常/探测失败、激活筛选 chips 与清除、本地分页 50/100/200、“已移出清单”标签、“查看完整轮次详情”、返回列表。
  - 结论构成、数据表、筛选与图例含 `http_status_error`。
  - 无完成样本（六类计数合计为 0）时默认不绘制图表并显示提示，轮次列表仍可见计数与 `—`（可切数据表查看计数）。
  - 无符合口径轮次显示空态与“查看 30 天/前往站点清单”动作。
  - 图表懒加载失败/渲染异常仅在图表卡片内显示重试/刷新，不影响列表与明细。
  - 分析子参数 `range`、`trigger`、`run` 由面板 `replace` 读写并保留其他参数，默认值省略、非法 `range`/`trigger` 回退规范化；范围/触发切换清除已选 `run`，不在当前窗口的 `run` 加载后回到列表。
  - 详细口径、图表选型与验收见 [specs/site-probe-analytics.md](specs/site-probe-analytics.md)。
- **拨测记录页签**：调用 `GET /runs` 分页展示终态/中断轮次，按“查找表 + 行操作列”档复用共享主表原语（表头排序与基础列宽属所有带表头数据表的基础配置）：
  - 表头与列宽：`DataTableHead`/`ResizableColgroup` + 填充列 + `196px` 粘性操作列、`useTablePreferences`（`cf-site-probe-runs-cols`）/`TableDisplayControl`（显示列/列顺序/列宽、每列最适合与全部自适应）。
  - 排序：全部 21 个数据列表头两态排序（开始/结束时间、触发、重试来源、状态、范围、目标数、六项结论计数、出口、出口覆盖、探测方式、判定标准、并发、DoH、耗时、可重试；请求 `sort`/`order` 白名单，默认 `started_at` 倒序，非默认排序显示“重置排序”）。
  - 筛选与搜索：单一条件筛选入口（唯一 `status` 条件）与搜索、共享 `ActiveFilterBar` chips/`筛选后 x / 全部 y 条记录`、表尾筛选前总数与无匹配空态“清除全部筛选”；无平铺状态下拉。
  - 字段拆分与对齐：字段按单字段独立列拆分（开始时间、结束时间、触发、重试来源、状态、范围、目标数、正常/疑似停止解析/解析异常/无法访问/HTTP 状态异常/探测失败、出口、出口覆盖、探测方式、判定标准、并发、DoH、耗时、可重试、操作），数值列右对齐，表体 `44px` 单行省略并保留 `title` 完整值，表头 `40px/14px/500`。
  - 操作列：操作列为“详情”与可重试时的“重试”，存在活动轮次或重试进行中禁用并通过共享 `ReasonTooltipButton` 显示原因气泡；详情打开轮次详情弹窗，重试沿用既有通道/主机占用规则与错误提示。
  - 状态与空态：首次加载使用与真实表同表头同列宽的结构化骨架；读取失败显示错误空态与重试，刷新失败保留旧结果并就地提示重试；列宽/列序/显示选项操作不发起列表请求；有活动轮次时提示并可回到站点清单查看进度。
  - 接口与相关表：`GET /runs` 的 `sort`/`order` 白名单与错误约定见 [API_CONTRACT.md](API_CONTRACT.md)；历史分析三表与出口配置代理表在 [TABLE_DESIGN.md](TABLE_DESIGN.md) 盘点清单登记为后续复核项；轮次详情逐项表已按弹窗基础表接入共享原语（见下方“轮次详情弹窗”）。
  - 工具栏：表头工具栏搜索使用 `sr-only` 标签，不重复显示 `共 N 条记录`/`筛选后 x / 全部 y 条` 小字；计数由 `ActiveFilterBar` 与表尾承担；工具栏控件同高 `32px`、同字号 `12px` 并垂直居中。
- **轮次详情弹窗**：展示元信息（状态、触发、范围、基准出口/方式、单次出口选择、DoH、重试来源、耗时、错误）、结论计数与可重试提示。
  - 逐项表按弹窗基础表复用 `records-table` 基线（表头 `40px/14px/500`、行高 `44px/14px`、数值列右对齐）、`DataTableHead`（`showActionColumn=false`，保留无宽度填充列）、`ResizableColgroup`（44px 选择列 + 6 个数据列 + 填充列）、`useTablePreferences`（偏好键 `cf-site-probe-run-items-cols`，仅读取/保存 `widths`）、`useColumnWidthPreview` 与 `useColumnAutoFit`。
  - 序号/站点/状态/结论与原因/耗时/生效出口·方式·判定标准 6 个数据列表头全部支持本地两态排序与显式“重置排序”，默认序号升序，排序只作用于当前筛选结果且序号保持运行项原始下标 + 1（与导出 `position` 对照），不请求后端排序。
  - 列宽支持拖动、方向键/Home/End、Enter 恢复默认、双击自适应并持久化，刷新/关闭重开保持。
  - 表头吸顶、容器限高滚动、窄屏仅表内横滚，不启用显示选项、列序拖动、卡片视图、分页表尾与粘性操作列。
  - 逐项按原始序号展示站点（含 `site_id=null` 的一次性主机提示）、状态（`等待拨测中` 带点状动画 / `正在拨测` 带旋转图标 / 完成结论 / `未完成`，与站点清单复用同一状态胶囊）、原因/未完成原因（未完成前为 `—`，不与状态混列；完成项检查时间并入原因 `title`）、耗时（单站合计，悬停显示分项）、逐项生效出口/方式/判定标准/探测路径。
  - 支持主机/原因搜索与类型筛选（全部/可重试/探测失败/未完成/站点异常/正常），勾选后导出所选 CSV 或导出全部 CSV（含阶段耗时与合计字段）；终态且存在可重试项时提供“重试失败/未完成（N）”。
- **出口配置页签**：独立维护默认出口模式与代理列表。
  - 代理列表为紧凑表格（选择、代理、启用、可用性、操作列），支持发现本机代理候选并逐个加入、手动粘贴带凭据地址（脱敏展示，用于远程或无法自动发现的本机入口）、逐条可用性检查、勾选后批量测试所选/启用/停用/删除/清除选择与保存。
  - 可用性列默认“未测试”，逐条点击“检查/重测”仅当前行显示加载动画与“检查中…”，完成显示“可用 · Nms”或“不可用：原因”，并保留其他行结果与最新上次测试时间；测试期间其他条目与添加、发现、保存、关闭等操作保持可用。
  - 发现结果不再平铺候选列表，而是用“代理实例”和“监听端口”两个下拉框分组展示：先按实例（支持同名多实例 `实例 N`）选择，再选择该实例的混合端口、监听器名称（如 `crawler-us`）或进程端口，下方显示所选地址/标签/耗时与“添加所选”按钮，已添加项在端口选项中标记并禁用重复添加；单端口实例禁用端口下拉。
  - 发现结果按需触发：点击“发现本机代理”后扫描并显示本次结果，结果缓存在当前浏览器 localStorage（候选列表、计数、验证状态与扫描时间）。
  - 刷新或重开页面自动恢复上次缓存并显示“更新时间：相对时间（本地时间）”，停留期间相对时间定时更新；再次点击重新扫描并覆盖缓存，扫描失败保留上次缓存并提示，不写后端配置与审计。
  - 已移除与发现两级下拉重复的 3 个本地端口快捷按钮。
  - 默认出口为直连且无单站代理覆盖时，代理池区域折叠为摘要（显示已保存代理数与启用数）并提供“展开配置代理池”入口，切换为代理模式或存在单站覆盖时自动展开，手动展开后允许收起。
  - 发现区提供“发现时用 DoH 验证可用性（较慢）”开关，默认关闭（按本机候选可用处理并标注未验证），开启后经每个候选查询一次 DoH 并只显示可用候选与耗时。
  - 发现本机代理、测试全部、候选添加与保存等按钮均带语义图标。
  - 批量条常驻显示已选数量与测试所选/启用/停用/删除/清除选择，勾选不推动表格行。
  - 保存前提示默认/单站覆盖的代理要求与不回退直连约束。
  - 读取失败、测试失败与保存失败均保留输入并就地提示。
- **拨测设置弹窗**：维护定时开关、间隔（5–1440）、默认探测方式。
  - 默认探测方式：默认基础方式只发一次 HEAD 请求探测路径，正常非 5xx 响应时不查 DNS、不请求首页、不读取正文；无响应或无挑战 5xx 时补查 DoH 归因；`head`/`standard` 标为进阶并说明首页开销与反爬影响。
  - 每轮并发数（1–200，默认 32）、单站手动并发数（1–32，默认 4；说明超出按发起顺序排队、调大立即派发、调小不打断在途项）与 DoH 主解析器（说明基础方式在失败或 5xx 补查、进阶方式先解析与主备切换）。
  - 默认正常判定标准（`any_http` 非 5xx HTTP 响应 / `http_200` 仅 200）。
  - 不包含代理/出口配置，提示已移至“出口配置”页签，并说明除单站并发立即生效外的修改只影响之后发起的轮次。
- **添加/导入与移除**：添加弹窗支持单个添加与批量导入（粘贴文本、`.txt`/`.csv` 文件，展示新增/已存在/无效统计与无效明细）；移除确认说明删除站点及其站点历史，轮次与运行项快照保留。
- **Cloudflare 域名管理页联动**：批量条按钮更名为“发送到拨测”，弹窗接收主机名列表与可选来源标签（如 `Cloudflare · 账号名`，跨账号为账号数标签），不读取 Cloudflare 目录结构。
  - 弹窗提供三种动作并预览将新增/已在清单数量：加入清单（只批量添加并标来源，不拨测）、立即拨测（`scope=hosts`，不新增清单，选择单次出口）、加入并拨测（先批量添加再对所选全部主机发起一次性拨测）；完成后提供“打开网站拨测”入口。
  - 跨账号同名域名合并为一条；不建立持续同步。
- **状态与可访问性**：加载/空/错状态可恢复；弹窗关闭/点外/Esc 焦点规则沿用项目约定。
  - 选择范围菜单打开聚焦首个可用项（全禁用聚焦首项）、方向键/Home/End 含禁用项、Enter/Space 仅执行可用项、Esc/动作回焦触发按钮、点外/Tab 关闭不抢焦点。
  - 页签支持 `←`/`→`/`Home`/`End` 键盘切换与 roving tabindex；按钮与状态标签有文字/图标非仅颜色。
  - 390/768/1024/1280/1440 无页面级横向溢出，宽表仅容器内横滚；标题、标签与表格完整值可经 `title`/详情取得。

### 后端模块落点

新增独立领域包 `webui/backend/site_probes/`，不依赖 FastAPI 类型，也不导入 `cf_engine`：

- `contracts.py`：请求/响应 Pydantic 模型、结论/状态/范围/覆盖枚举、常量与限制（含默认探测路径/并发、来源长度、重试原因、列表上限，以及历史分析范围/触发/桶宽/时区与 240 点上限常量）。
- `normalize.py`：主机名/URL 规范化、探测路径校验与规范化、文本与 CSV 批量解析、无效条目分类。
- `checker.py`：单站探测流程（基础方式先 HEAD 探测路径、失败补查 DoH；进阶方式先 DoH 再探测路径与可选首页；GET/HEAD 条件回退、仅响应头读取、明确挑战信号识别、特征匹配与判定）与代理连通性测试；可注入 HTTP 客户端、时钟。
- `egress.py`：代理地址校验/脱敏/可用状态、出口/探测方式/探测路径优先级解析、轮次快照构造；不把凭据写入结果。
- `discovery.py`：本机代理只读发现（进程/监听端口、mihomo 配置与控制 API `/configs`、候选合并与 DoH 验证）；失败降级为空候选。
- `task.py`：`ProbeRun` 内存状态机，保存逐项生效出口/探测方式/探测路径/内部代理快照与轮次冻结并发，产出契约快照、未完成原因、可重试计数与摘要快照。
- `runner.py`：按轮次冻结并发数为每个运行项创建冻结出口快照调用 `checker_factory`，逐项完成回调落库，单项异常收敛为 `probe_error`。
- `analytics.py`：历史分析只读领域模块，负责范围/触发/时区参数解析、口径过滤后的可用率与汇总、≤240 轮逐轮/超限标准时间桶（按浏览器时区对齐并按站点观测加权）与选中轮次站点明细字段提取；不写数据库、不写审计、不发起探测。
- `manager.py`：站点/来源/覆盖 CRUD、代理与设置校验、批量单活动与单站 FIFO 队列双通道、主机级占用集合、`single_probe_concurrency` 动态派发、`all` 未拨测优先、`hosts`/`selected`/`all` 决策、创建即持久化、取消、重试、历史列表/详情、历史分析只读转发（`analytics_availability`/`analytics_runs`/`analytics_run_sites`）、定时调度（单站占用时下个 tick 重试）与启动恢复协作。
- `store.py`：站点视图组装、轮次创建/逐项更新/终态落库、SQLite 历史查询、冻结原始参数读取（内部重试）与启动中断恢复。
- `scheduler.py`：后台定时线程，按间隔检查到期条件，捕获单次 tick 异常，可注入时钟与停止。

配套改动：

- `routers/site_probes.py`：薄路由，鉴权、请求模型、`response_model` 与领域异常映射；新增轮次列表、重试与站点覆盖/来源字段入口。
- `db.py`：`site_probe_*` 表增量建表/补列、`site_probe_run_items`、轮次/项/结果事务写入、列表筛选、启动恢复、30 天清理、历史分析窗口查询与 `idx_site_probe_runs_started_at` 索引。
- `deps.py`、`app.py`：拨测管理器/调度器单例与生命周期接线，管理器初始化触发启动恢复。
- 前端：拆分为 `SiteProbesPage`、`components/site-probes/`（站点详情、轮次详情、轮次列表、出口配置、懒加载 `SiteProbeAnalyticsPanel` 与 `SiteProbeAnalyticsChart` 及共享 `SiteProbeStatusBadge`）、`shared/siteProbeAnalytics.ts`（URL 状态与格式化）、`SiteProbeDialogs`（添加/设置/移除）、`AddToProbesDialog` 与 `ZonesPage` 联动；类型、hooks、共享标签/CSV 防护与样式同步。
- 依赖：后端不新增 Python 运行时依赖（HTTP 使用 `requests`，CSV 使用标准库，存储使用 `sqlite3`）；前端新增 `echarts`（`^6.1.0`），从 `echarts/core` 按需注册折线/柱状/网格/tooltip/Aria/Canvas 渲染器并由历史分析面板懒加载图表组件，不进入首屏入口。

### 失败、回滚与部署边界

- **回滚**：新增列与表均为增量迁移，旧版本可继续读取原有表/列；前端旧版可继续使用既有接口，只不展示新覆盖/重试能力。
  - 本次基础流程与耗时展示不新增数据库列（`elapsed_ms` 由阶段派生，`dns.status=skipped` 仅新增枚举值），回退应用代码即可恢复原流程，旧结果仍可读。
  - 历史分析只新增只读接口、一个可重建索引与懒加载前端 chunk，不改变持久化结构；回滚只需移除前端入口/依赖与路由（索引可保留或删除），不影响既有轮次与探测。删除站点不删除轮次快照，保留审计可追溯性。
- **并发与一致性**：批量单活动、单站 FIFO/在途上限、批量/单站活动映射与主机占用集合由管理器锁统一保护；主机冲突校验与轮次创建/入队在锁内完成；轮次创建先持久化再提交执行；逐项完成落库失败在终态重试并统一收敛；代理列表保存为单事务替换；重试在锁内检查活动轮次/主机占用与冻结数据。
- **定时线程异常**：单次 tick 异常记录日志后线程继续存活；进程关闭时停止线程。
- **安全与隐私**：站点、结果、设置、轮次与拨测代理保存在配置同目录 `cf_web.db`，不进入仓库；代理凭据允许落盘但脱敏回显且不进入结果/日志/审计/导出/错误；响应正文不落库；部署时限制 `cf_web.db` 与配置目录访问权限。自动化验证不向真实 Cloudflare 账号提交写入、不访问真实站点拨测（除非明确授权）。
- **部署**：WebUI 整体部署到可访问目标网站的服务器；Linux 启动与 systemd 示例见 [DEPLOY.md](DEPLOY.md)；Windows 继续使用既有服务脚本。对外监听必须口令的既有约束不变，建议配合内网访问、SSH 隧道或反向代理。
- **已知边界**：
  - 不做注册局状态/WHOIS/ASN 分析；停放关键词命中仅作疑似。
  - 不支持非标准端口与路径站点，单站探测路径仅支持同主机路径；定时依赖进程持续运行；不支持 SOCKS 代理。
  - 默认基础方式成功时不查询 DNS、不请求首页、不读取正文，仅探测路径无 HTTP 响应时才补查 DoH；`head`/`standard` 为进阶方式且 `head`/`minimal` 不检测正文。
  - 不执行 JavaScript、不引入无头浏览器、不绕过反爬/验证码，真实页面由“打开网站”人工查看；挑战识别仅基于明确信号（如 `cf-mitigated: challenge` 或显式正文读取时的常见挑战标记），无法从响应头确认的挑战页按普通 HTTP 响应记录。
  - 并发上限受本机网络与 DoH 服务限流影响，默认 32、最大 200；DoH 按 A/AAAA 串行查询，基础方式成功路径不承担该耗时，失败补查与进阶方式仍按既有规则执行。
  - 代理测试依赖 DoH 可经代理访问，测试结果为瞬时状态、不保存也不代表后续仍可用；本机代理发现默认不验证可用性，候选可能包含 SOCKS 或客户端内部端口，开启发现验证或添加后手动测试可筛除。
  - 发现结果只缓存在当前浏览器 localStorage，清除浏览器存储、更换浏览器或隐私模式不可写时仅在当前页面内存保留；本机代理发现仅覆盖当前主机可见进程与 mihomo 配置/控制口，不盲扫端口段、不解析 v2rayN/sing-box 专有配置、不支持命名管道或 Unix socket 控制口查询。
  - 服务运行中强制崩溃后，未持久化到项的“正在执行”结果无法恢复（恢复时按中断未完成处理）。

### 验证计划

- **后端契约与回归**：`tests/test_site_probes.py`、`tests/test_site_probe_analytics.py`、`tests/test_webui_api_paths.py`、`tests/test_db_migrate.py` 覆盖：
  - 默认基础方式与判定：规范化、判定矩阵、默认基础方式正常非 5xx 响应不查 DNS/不请求首页/不读正文（`dns.status=skipped`、无 `home_skipped`）、无响应或无挑战 5xx 才补查 DoH 的归因与调用顺序（含 DNS 异常优先与 5xx 判 `http_status_error`）。
  - 耗时与探测路径：单站合计 `elapsed_ms` 求和与旧结果补齐、单站探测路径校验/冻结/重试、仅响应头读取与 HEAD 回退、明确挑战原因提示。
  - 设置与出口：并发设置校验/冻结/持久化、代理发现/测试/脱敏、来源与覆盖字段、批量导入返回、单次出口优先级、代理校验扩展。
  - 轮次与生命周期：`all/selected/hosts` 范围与冻结参数、创建即持久化、取消部分结果、失败/未完成重试、已删除站点重试、轮次列表筛选/分页/搜索/白名单排序（`sort`/`order` 与非法值 400 字符串 `detail`）、删除站点后快照保留、启动中断恢复、30 天清理、定时跳过、旧库迁移与一次性默认迁移、OpenAPI 响应模型与前端路径一致性。
  - 历史分析：口径过滤、可用率/空分母、240 边界/桶宽/时区加权聚合、runs 排序分页与 limit/offset 收敛、sites 顺序/字段/脱敏/404 与参数 400。
- 浏览器 `probe` 组覆盖：
  - 站点清单与状态：单行字段拆分、实时等待/正在拨测状态与动画、运行结束后结论状态、最近拨测相对时间、旧列偏好迁移、卡片与轮次详情状态展示。
  - 轮次详情逐项表：共享原语与 `40/44/14px` 基线/6 列本地排序与重置/列宽键盘与双击自适应及持久化/最小列宽表头与单元格边界/工具栏 32px·12px/390·320 弹窗内横滚。
  - 概览与自动拨测：概览第一行左右布局、自动拨测开关成功/关闭/失败重试、上次拨测与每秒倒计时/到期刷新、立即拨测按钮与“每 X 分钟”同排（含 390/320 不单独占行）。
  - 本轮实时指标：KPI 上方“站点最近结论”标题与统计口径、运行面板等待拨测/正在拨测/未完成计数与六类明细展开/title、单站实时汇总条、活动行状态胶囊上次结论提示、取消/写入失败口径与 390 无横向溢出。
  - 历史分析：历史分析口径/图表点选/tooltip/图例/数据表/范围与触发 URL/轮次与站点明细/筛选搜索分页/空无样本与失败重试/241 轮分桶与多视口无横滚。
- **前端构建与浏览器验收**：`npm --prefix webui/frontend run build`（预算入口 ≤450 kB min / ≤140 kB gzip）；Playwright 拦截 `/api/v1` 覆盖：
  - 站点清单与概览：站点清单空态/添加与 CSV 导入、概览 KPI 卡片即筛选（10 张 KPI 卡唯一计数、9 张可点击筛选卡与已启用只读、无独立结论按钮行、单一结论条件与生效筛选条/清除/表尾/空态、主按钮无数量）。
  - 筛选、表格与卡片：筛选/排序/列宽/列序/显示选项/表格卡片切换、断点默认（`≤800px` 卡片、`>800px` 表格）与显式偏好持久化、卡片简洁/详细密度（`cf-site-probes-card-display-mode`、独立持久化、列显隐与非法/读写异常回退）。
  - 工具栏：单行分档工具栏（320/390/800/801/1024/1280/1440 无溢出、内联与更多互斥、窄屏搜索底部弹窗与更多操作浮层）。
  - 站点摘要抽屉：站点摘要抽屉（宽屏非模态覆盖与窄屏模态底部弹窗、字段按可见列顺序/隐藏列、动作同源、点外不抢焦点、切行不重挂载、两级交接与回焦、移出后焦点回退、减少动效）。
  - 行快捷操作：站点清单行快捷操作（`76px` 单 `⋯` 操作列与卡片头部入口、主机名悬停 `150ms`/聚焦气泡与 `180ms` 宽限、摘要/详情/移除交接回焦不重开、`dialog[open]`/`.modal-backdrop` 抑制、右键菜单与 `ContextMenu`/`Shift+F10`、交互目标/选区/空白保留原生菜单、气泡/右键互斥与真实滚动关闭、禁用原因、深色/减少动效与 320/390/横滚 portal 回退）。
  - 列与站点详情：站点清单 DNS 摘要耗时与新增“耗时”列/“判定标准”列及旧列偏好迁移、站点详情覆盖（含判定标准覆盖）/健康路径校验/合计耗时与历史耗时列/结果判定标准/打开网站外链。
  - 出口与设置：出口配置发现/添加/脱敏/测试/校验/保存、设置弹窗默认基础方式与进阶标签/默认判定标准/并发校验/出口独立。
  - 轮次与状态：正常轮次与单站覆盖/暂停站点手动拨测、严格标准下 `http_status_error` KPI/筛选/详情/历史标准标识与单站 `any_http` 覆盖恢复、取消与刷新恢复。
  - 拨测记录主表：拨测记录共享主表基线（加载骨架、`DataTableHead` 表头/排序/列宽键盘调整/显示选项三页签/列序与显隐刷新持久化/单字段拆列/粘性操作列/单一状态条件筛选+`ActiveFilterBar`+表尾筛选前总数/刷新失败与首次加载错误空态/无匹配筛选空态）。
  - 详情、导出与重试：筛选/搜索/详情（含状态胶囊、逐项耗时列与逐项表共享基础规范：40/44/14px 几何、6 列排序/重置、列宽键盘/双击自适应/持久化、最小列宽表头与单元格边界、窄屏弹窗内横滚）/导出全部与所选（含判定标准、阶段耗时与合计字段）/重试（`probe_error`、取消、中断）。
  - 历史分析：历史分析页签（默认趋势与摘要口径、逐轮点选与轮次站点明细、搜索/结论筛选/chips/分页/已移出标签/完整轮次详情弹窗/404、结论构成与图例按钮/数据表、范围与触发 URL 同步与清选/深链与非法参数规范化、30 天/空态/无完成样本、失败注入与重试、241 轮聚合粒度与分页、多视口无溢出）。
  - 其他验收：CSV BOM 与公式注入防护、删除站点后快照、1440/1280/1024/801/800/768/390/320 无页面横滚（390/320 粘性操作列在表内横滚后仍可见，窄屏显式表格仅容器内横滚）、设置/详情弹窗窄屏无横滚。
  - `link` 组覆盖域名管理页发送到拨测三种动作/来源标签/单次出口/不建立持续同步。
- **真实实例验证**：运行 `tools/verify.ps1`（全量后端、Ruff、Pyright、前端构建、API 冒烟、常驻实例门禁与浏览器验收）；涉及构建或后端改动后确认本机常驻 WebUI 已加载最新代码，并只读走查 `/probes` 与域名管理联动入口，不改变监听/认证模式。
- **未自动化/部署环境验证**：真实外网拨测与 DoH 可用性、Linux 实机 systemd 守护、触屏硬件与读屏软件需在目标环境明确授权后验证。

### 已确认的补充决策

- 已选定方案 A 经典清单台作为实现基底：站点清单主页签 + 拨测记录与出口配置页签 + 弹窗详情；B/C 原型仅保留作对比，不实现多套布局。
- 运行控制只做“取消 + 重试失败/未完成”，不做暂停/继续/强制停止；重试不重开终态轮次，不自动重试站点异常结论。
- 轮次创建即持久化并新增逐项快照表（含 `lane`）与设置 `single_probe_concurrency`；启动时两种通道的 `running`/`cancelling` 轮次标 `interrupted`，未完成项原因“服务重启中断，未执行”，可查看与重试；历史默认保留 30 天。
- 出口配置独立入口；默认出口、单站覆盖、单次选择统一遵循“需要代理则至少一个启用代理，否则拒绝且不回退直连”；配置/结果/导出/错误均不泄露代理凭据。
- 注册局状态（RDAP/WHOIS）检查后置为可选检查项；本轮仅预留结构与原因码扩展位，不改变现有判定。
- 域名管理页“发送到拨测”支持加入清单、立即拨测、加入并拨测三种动作；拨测模块只接收主机名列表与可选来源标签，来源标记为 `Cloudflare · 账号`。
- 目标部署服务器为 Linux，部署文档保留启动与守护说明；不做告警通知、远程节点、单站趋势图、站点×轮次热力图矩阵、跨轮次排行与多租户；总体历史分析见 [specs/site-probe-analytics.md](specs/site-probe-analytics.md)。
- 默认检测以轻快省流量为目标：默认基础方式 `minimal` 只发一次 HEAD 请求探测路径（默认 `/robots.txt`，支持单站健康检查路径覆盖），收到 HTTP 响应后按冻结的正常判定标准（默认 `any_http` 非 5xx HTTP 响应或挑战响应即正常，可选严格 `http_200` 仅状态码 200 正常）判定。
  - 正常响应时不查 DNS、不请求首页、不读取正文，仅探测路径无 HTTP 响应或收到无挑战标记的 5xx 时才补查 DoH 归因。
  - `head`/`standard` 保留为进阶方式，首页只作参考，反爬/JavaScript 挑战不执行脚本、不绕过；站点清单与详情提供“打开网站”新标签外链作为人工浏览器查看入口。
  - 每轮并发可配置（默认 32、范围 1–200，旧历史按 4 兼容），定时关闭、间隔 60 分钟、历史保留 30 天。
  - 新增代理入口提供手动粘贴、按需只读本机发现（点击触发、结果缓存在当前浏览器 localStorage 并显示更新时间与相对时间、默认不逐个 DoH 验证并可开启验证）与保存前连通性测试。
- 阶段耗时与单站合计耗时作为结果的一等展示字段：结果顶层 `elapsed_ms` 按已执行阶段求和，界面在站点清单/卡片、站点详情与历史、轮次详情逐项表与最新/轮次 CSV 导出中标注 DNS、探测路径、首页（如执行）与合计耗时；耗时采集仅基于已有阶段计时，不改变探测流程与并发。
- 历史分析只读且仅看全量批量轮次：新增“历史分析”页签并复用页签机制，统计范围限定为已完成全量批量轮次。
  - 可用率按用户 2026-12-30 验收反馈采用 `ok / completed`，所有非正常结论（含探测失败）均计入分母，探测失败仍单列计数，`completed=0` 时为 `null`。
  - ≤240 轮逐轮返回，超过时按浏览器时区对齐的标准桶按站点观测加权聚合（Σok/Σcompleted）。
  - 图表采用 ECharts 按需引入与懒加载（`AriaComponent` 与 Canvas 渲染器，自定义真实按钮图例），提供趋势折线、结论构成堆叠柱与数据表替代；筛选控件行统一为带可见字段标签、同高同基线的字段组。
  - 不新增表/列、不扫描 `site_probe_results`、不改变 30 天保留与探测写入链路。变更规格见 [specs/site-probe-analytics.md](specs/site-probe-analytics.md)。
