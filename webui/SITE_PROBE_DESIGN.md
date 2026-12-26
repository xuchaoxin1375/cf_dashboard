## 网站拨测与健康检查设计

本文定义网站拨测板块的设计正本：独立站点清单、DNS 与 HTTP 探测、健康判定、定时调度、出口代理与数据存储。接口字段与错误模型在实现时同步到 [API_CONTRACT.md](API_CONTRACT.md)；后端模块职责与依赖方向见 [BACKEND.md](BACKEND.md)；架构与产品取舍记录在 [DECISIONS.md](DECISIONS.md)。

**状态**：已实现。后端领域包 `webui/backend/site_probes/`、路由、SQLite 表、应用生命周期内的定时线程、前端 `/probes` 页面与域名管理页“加入拨测”联动均已落地；契约测试、后端单测与浏览器拦截验收覆盖本文规则。Linux 启动与 systemd 守护示例见 [DEPLOY.md](DEPLOY.md)，未在 Linux 实机验证。

### 目标与边界

网站拨测板块用于对一批独立维护的网站域名做手动或定时拨测，重点回答三个问题：

- 域名解析是否正常，是否出现疑似停止解析的特征；
- Web 服务是否可达，以响应更快的 `robots.txt` 作为主要探活入口；
- 首页的实际状态与耗时；WordPress 与 PHP 站首页可能较慢，首页只作参考，不因慢判失败。

**已确认的设计选择**：

- **拨测对象**：独立站点清单，与 Cloudflare 账号和域名目录解耦；支持单个添加、批量粘贴与 **CSV**(Comma-Separated Values, 逗号分隔值) 导入；域名管理页勾选域名后可一次性加入拨测清单，不建立持续同步。
- **检查项**：**DNS**(Domain Name System, 域名系统) 解析、`robots.txt` 与首页。DNS 解析是判断“解析正常/疑似停止解析”的主判据；`robots.txt` 有任何 **HTTP**(Hypertext Transfer Protocol, 超文本传输协议) 响应即视为 Web 可达；首页只记录状态码、耗时与错误，不参与失败判定。
- **探测方式**：可选 `standard`（标准 GET，读取正文前 64KB 做停放/投诉关键词检测）、`head`（轻量 HEAD，不下载正文，默认值）与 `minimal`（极简模式，仅 DNS 与 `robots.txt`，跳过首页）。轻量与极简模式在 HEAD 收不到 HTTP 响应时按条件回退 GET，避免把不支持 HEAD 的站点误判为不可达。
- **触发与存储**：手动批量拨测与定时自动拨测；站点清单、设置、拨测代理、轮次与结果历史保存到 SQLite；运行中的轮次快照驻内存。
- **部署形态**：整个 WebUI 部署到能正常访问目标网站的服务器，拨测从该服务实例的网络出口发起。
- **出口代理**：拨测使用独立于 Cloudflare **API**(Application Programming Interface, 应用程序接口) 出口代理的拨测代理配置，可在拨测设置弹窗内直接维护代理列表、单项开关与连通性测试；拨测代理保存到 SQLite 并在重启后保留，仅支持 HTTP/HTTPS 代理。选择 `proxy` 出口时只使用已启用的拨测代理，不影响 Cloudflare API 请求的出口。
- **DNS 查询视角**：通过 **DoH**(DNS over HTTPS, 基于 HTTPS 的 DNS 查询) JSON 接口查询 A/AAAA 记录，并跟随拨测出口（直连或拨测代理），不受本机系统 DNS 影响。
- **停止解析判定**：以 DNS 解析结果为主，结合基础停放或投诉特征给出疑似标记；命中特征只作为疑似原因，不作为确定结论。

**非目标**：

- 不提供独立远程拨测节点、多地域探针或节点管理；将整个 WebUI 部署到目标服务器即可。
- 不做邮件、Webhook 或即时消息告警通知；首期在页面查看结果与历史。
- 不做页面内容篡改监控、搜索引擎优化或性能评分、趋势图表。
- 不修改 Cloudflare zone 或 DNS 记录，不自动同步 Cloudflare 域名目录。
- 不新增运行时第三方依赖，不修改 `cf_engine/` 与 Cloudflare API 调用链。
- 不持久化运行中的轮次快照；服务重启后当前轮次失效，已收敛并落库的历史与设置保留。

### 术语与对象模型

- **站点**：拨测清单中的一项，以规范化的主机名为主标识（小写、去除末尾点、保留子域，`www.example.com` 与 `example.com` 视为两个站点）；从 **URL**(Uniform Resource Locator, 统一资源定位符) 粘贴时提取主机名，不支持非标准端口与路径。
- **拨测轮次**：一次手动或定时的批量拨测，有唯一 `run_id`；同一时间最多一个活动轮次。轮次创建时冻结范围、出口模式、代理列表与 DoH 解析器。
- **单站结果**：轮次内对一个站点的探测记录，包含探测方式、DNS 阶段、`robots.txt` 阶段、首页阶段、结论与原因。
- **结论**：`ok`（正常）、`suspected_suspended`（疑似停止解析）、`dns_error`（解析异常）、`web_unreachable`（无法访问）、`probe_error`（探测失败，探测端或出口问题）。
- **探测方式**：`standard`（GET，含正文特征检测）、`head`（HEAD 轻量模式，默认）或 `minimal`（仅 DNS 与 `robots.txt`，跳过首页）；轮次创建时冻结并写入结果，便于历史对照。
- **出口模式**：`direct` 直连或 `proxy` 走拨测代理；同一站点内的 DoH、`robots.txt` 与首页请求使用同一个出口与代理。
- **拨测代理**：独立于 Cloudflare API 出口代理的 HTTP/HTTPS 代理列表，含单项启用状态，保存到 SQLite；地址与凭据不回显到 API 响应、日志、审计或导出。
- **停放与投诉特征**：用于识别停放页或投诉页的最终 URL 与响应正文特征，统一维护在领域常量中；轻量 HEAD 不读取正文时只匹配最终 URL 停放域名。

### 总体架构

下图展示拨测板块的模块关系与请求方向：

```mermaid
flowchart LR
    UI["网站拨测页<br>手动触发、设置与代理测试"] --> MGR["SiteProbeManager<br>单活动轮次"]
    SCHED["定时调度线程<br>到期触发"] --> MGR
    MGR --> RUNNER["拨测执行器<br>4 并发 + 按冻结方式检查"]
    RUNNER --> EGR["拨测出口网关<br>直连或拨测代理池"]
    EGR --> NET["DoH 服务与<br>目标站点"]
    MGR --> STORE["SiteProbeStore<br>站点 / 设置 / 代理 / 历史"]
    STORE --> DB[("SQLite cf_web.db<br>site_probe_* 表")]
```

页面的手动拨测经 FastAPI 路由进入 `SiteProbeManager`，定时调度由调度线程直接触发管理器；管理器保证同一时间只有一个活动轮次。`runner` 按并发逐个站点调用检查器，轮次收敛后由 `store` 统一写入 SQLite。域名管理页的“加入拨测清单”直接调用站点批量添加接口，不进入轮次执行链。拨测设置与拨测代理也由 `SiteProbeManager` 经 `store` 读写；代理连通性测试不落库，只通过当前探测出口查询一次 DoH。

下图展示三种探测方式下 HTTP 阶段的方法与回退关系：

```mermaid
flowchart TB
    M{"探测方式"} -->|standard| S["GET 探测 robots.txt 与首页<br>读取前 64KB 正文"]
    M -->|head| H["HEAD 探测 robots.txt 与首页<br>不下载正文"]
    M -->|minimal| N["HEAD 探测 robots.txt<br>跳过首页"]
    H --> R{"HEAD 无 HTTP 响应？"}
    N --> R
    R -->|已有 HTTP 响应| D["记录状态、耗时与最终 URL 特征"]
    R -->|超时| F["尝试下一协议，最终无响应则不可达"]
    R -->|连接 / TLS / 重定向 / 请求错误| G["同协议回退 GET 一次"]
    G --> D
    G -->|仍无响应| F
    S --> D
```

### 拨测流程与判定模型

单个站点的探测顺序与判定如下：

- 使用 DoH 主解析器查询 A 与 AAAA 记录；主解析器请求失败（网络错误、超时、非 200 响应或 JSON 无法解析）时切换备用解析器一次；两者均失败记为探测端错误，不再请求站点。
- DoH 拿到有效 DNS 响应后判断解析结果：`NOERROR` 且有 A 或 AAAA 为解析正常；`NXDOMAIN` 或 `NOERROR` 但无有效 A/AAAA 为疑似停止解析；`SERVFAIL`、`REFUSED` 与其他错误响应为解析异常。解析失败时跳过 `robots.txt` 与首页探测。
- 按冻结的探测方式请求 `robots.txt`：`standard` 使用 GET，`head` 与 `minimal` 使用 HEAD。先尝试 `https://<host>/robots.txt`，未收到任何 HTTP 响应时再尝试 `http://<host>/robots.txt`。任何 HTTP 响应（含 3xx、4xx、5xx、405、501）都视为 Web 可达，记录实际协议、方法、状态码、最终 URL 与耗时。
- `standard` 与 `head` 模式下，`robots.txt` 判定 Web 可达后请求首页 `https://<host>/`，未收到 HTTP 响应时回退 `http://<host>/` 一次；记录方法、状态码、最终 URL、耗时与错误。`minimal` 模式跳过首页，首页记为未探测并写入原因 `home_skipped`；`robots.txt` 不可达时任何模式都跳过首页。
- 对 `robots.txt` 与首页的最终 URL 主机做停放域名匹配；`standard` 模式以及轻量模式回退 GET 且拿到正文时，再对响应正文前 64KB 做关键词匹配。只保存命中特征代码与来源，不保存响应正文。
- 轻量 HEAD 的未响应回退规则：HEAD 返回 `proxy` 错误时直接记为 `probe_error`，不回退；HEAD 因连接、TLS、重定向或请求错误未收到 HTTP 响应时，在同一协议上回退 GET 一次；HEAD 超时时不立即回退 GET，直接尝试下一协议，避免不可达站点超时时间翻倍；两个协议都未收到 HTTP 响应则按不可达处理。
- 按判定表得出站点结论与原因列表；连续失败计数与首次异常时间由结果历史计算。结果记录实际使用的 `probe_mode` 与各阶段 `method`。

三种探测方式的对比如下：

| 探测方式 | `robots.txt` | 首页 | 正文特征检测 | 说明 |
| --- | --- | --- | --- | --- |
| `standard` | GET | GET | 读取前 64KB 匹配关键词 | 保留完整停放或投诉特征 |
| `head`（默认） | HEAD，条件回退 GET | HEAD，条件回退 GET | 默认不读取正文，只匹配最终 URL；回退 GET 时可用正文 | 常规省流量方式 |
| `minimal` | HEAD，条件回退 GET | 跳过 | 只匹配 `robots.txt` 最终 URL 或回退 GET 正文 | 最省流量与时间 |

判定规则按下表自上而下匹配，先命中先定：

| 结论 | 命中条件 | 说明 |
| --- | --- | --- |
| `probe_error` | 主备 DoH 均不可达；或走代理时代理连接失败；或探测端网络错误 | 不计入网站异常，原因注明探测端或出口失败 |
| `suspected_suspended` | DNS 返回 `NXDOMAIN`，或 `NOERROR` 但无有效 A/AAAA；或 DNS 正常但 `robots.txt` 或首页命中停放或投诉特征 | 后一种情况单独在原因中注明特征来源 |
| `dns_error` | DNS 返回 `SERVFAIL`、`REFUSED` 或其他错误响应 | 解析异常，不直接等同于被投诉 |
| `web_unreachable` | DNS 正常且未命中停放特征，但 `robots.txt` 在 HTTPS 与 HTTP 回退后均无 HTTP 响应 | 连接失败、超时或 TLS 错误 |
| `ok` | 其余情况：DNS 正常、`robots.txt` 有 HTTP 响应、未命中停放或投诉特征 | 首页慢、超时、5xx 或 `robots.txt` 5xx 只作附加提示，不改变结论 |

探测端错误（`probe_error`）优先于站点结论：走代理时代理不可用不能被误读为网站失效；DoH 服务本身不可达也不能被误读为域名停止解析。

**停放与投诉特征**（基础清单，集中维护、可按需增补）：

- 最终 URL 主机命中常见停放或出售服务域名，例如 `sedoparking.com`、`parkingcrew.net`、`bodis.com`、`above.com`、`dan.com` 等。
- 响应正文前 64KB 命中不区分大小写的短语：`domain is parked`、`domain parking`、`domain is for sale`、`domain has expired`、`domain suspended`、`account suspended`、`clientHold`、`serverHold`、`域名已过期`、`域名已停用`、`域名已停止解析` 等。
- 关键词命中存在误报可能，因此只给出“疑似”提示并记录命中来源；DNS 解析结果仍是主判据。

**HTTP 请求约束**：

- 禁用系统环境变量代理（`trust_env = False`）；直连模式不经过任何代理，代理模式显式使用冻结的拨测代理列表。
- 开启 HTTPS 证书校验；证书或 TLS 错误记录为 TLS 错误，并允许 HTTP 回退继续判断 Web 是否可达。
- 跟随重定向最多 5 跳并记录最终 URL；固定使用非浏览器 **UA**(User-Agent, 用户代理)；单次请求不重试（DoH 主备切换与轻量模式 HEAD 未响应的 GET 回退除外）。
- `HEAD` 不读取响应正文，只记录响应头、最终 URL、状态码与耗时；正常收到任意 HTTP 响应（含 405、501）即视为该协议可达。
- 超时：`robots.txt` 连接 5 秒、读取 8 秒；首页连接 10 秒、读取 15 秒。每轮最多 4 个站点并发，单站内按 DNS、`robots.txt`、首页顺序执行。
- DoH 查询 A 与 AAAA 记录，记录实际使用的解析器、RCODE、地址列表与 CNAME 链；默认主解析器为 Cloudflare，备用为 Google，可通过设置切换主解析器。

**结果摘要字段**：

- 探测方式：结果记录 `probe_mode`（`standard`、`head`、`minimal`），各 HTTP 阶段记录实际使用的 `method`（`GET` 或 `HEAD`）。
- DNS 阶段：状态（正常、无记录、`NXDOMAIN`、`SERVFAIL`、`REFUSED`、不可用）、A/AAAA 地址、CNAME 链、**RCODE**(Response Code, DNS 响应码)、实际解析器、耗时。
- `robots.txt` 阶段：是否可达、方法、协议、状态码、最终 URL、耗时、错误分类、特征命中。
- 首页阶段：状态码、方法、协议、最终 URL、耗时、错误或超时标记、特征命中、是否跳过。
- 结论与原因：`verdict`、原因代码与中文说明、特征命中列表、连续失败次数与首次异常时间。

### 轮次、定时调度与取消失败边界

- **单活动轮次**：手动触发遇到活动轮次返回 `409`；定时到期遇到活动轮次跳过本次并把下一次触发时间顺延一个间隔。
- **定时设置**：默认关闭，间隔默认 60 分钟（可设 5 至 1440 分钟）；开启后若从未有定时轮次或距上次定时轮次已超过间隔，立即触发一轮，之后按间隔执行；没有启用站点时不创建空轮次。
- **轮次状态**：`running` 执行中；`cancelling` 已请求取消；终态为 `done`（全部站点处理完成）、`cancelled`（已取消）或 `failed`（轮次级致命错误，例如写库失败）。站点级异常不会中断轮次，均写入该站点的 `probe_error` 结论。
- **轮次快照**：活动轮次驻内存并对外发布进度计数、当前处理站点与逐项状态；内存保留最近 20 个终态快照，服务重启后终态快照返回 `404`，页面改为读取 SQLite 中的最新结果与历史。
- **取消**：取消事件在执行阶段之间检查；已完成站点的结果保留，未完成站点不写结果；已开始的单次 HTTP 请求尽力中断，不强杀线程。
- **落库时机**：终态时把运行记录与逐站结果一次性写入 SQLite，同时清理过期历史并写入审计记录（触发方式、站点数、结论计数、出口模式、探测方式，不含响应内容与代理地址）；写库失败时轮次记为 `failed` 并保留错误，不伪造历史。轮次快照、轮次摘要与单站结果都包含 `probe_mode`。
- **运行参数冻结**：每轮创建时冻结出口模式、已启用拨测代理 URL 列表、DoH 主解析器与探测方式；拨测设置或代理配置在运行中变化只影响下一轮。
- **失败分类**：DoH 请求失败与域名解析失败分开；代理连接失败与目标站点不可达分开；存储失败只影响轮次历史落库，不影响 Web 服务与已有历史。

### 出口代理与 DoH

- 拨测设置 `egress_mode` 取 `direct` 或 `proxy`，DoH 请求与 HTTP 探测共用该出口。`proxy` 只使用拨测代理，与 Cloudflare API 出口代理（[services/proxy.py](backend/services/proxy.py)）完全独立，二者互不影响。
- 拨测代理保存在 SQLite 表 `site_probe_proxies`，由拨测设置弹窗直接维护：支持批量添加、单项启用开关、删除、常见本地 HTTP 代理端口快捷填入、本机代理发现，以及保存前连通性测试。代理列表与开关重启后保留。全局“出口代理”弹窗只维护 Cloudflare API 代理，仍为进程内存态。
- 拨测代理仅支持 `http://` 与 `https://` 地址，格式为 `http(s)://[user:pass@]host:port`；不引入 SOCKS 依赖，不解析 `socks5://`。本地 mihomo、Clash Verge 或 v2rayN 使用其 HTTP 混合端口即可，前端提供 `127.0.0.1:7890`、`127.0.0.1:7897` 与 `127.0.0.1:10809` 快捷填入项，并可点击“发现本机代理”获取当前主机实际监听的 HTTP 候选入口。
- 选择 `proxy` 时要求至少存在一个启用的拨测代理：保存设置时校验，保存代理列表时若当前为 `proxy` 模式也要求至少保留一个启用项，启动轮次时再次校验；不满足时返回业务错误并提示先在拨测设置中配置并启用拨测代理，不静默回退直连。
- 轮次开始时复制已启用拨测代理 URL 列表，按站点轮询分配；同一站点的 DoH 与 HTTP 请求共用同一代理。代理连接错误归为 `probe_error` 并记录“代理连接失败”，不归因站点。
- 拨测代理地址与凭据保存在配置同目录的 `cf_web.db` 中；API 只返回脱敏后的地址（去掉 userinfo），不进入拨测结果、导出、日志或审计。保存与测试操作只写数量类审计明细，不记录地址与凭据。
- **代理连通性测试**：`POST /api/v1/site-probes/proxy/test` 接收当前弹窗草稿条目（已有条目传 `id`，新条目传 `url`），经每个代理向 DoH 解析器查询一次 `example.com` 的 A 记录，返回逐条成功/失败、耗时与错误摘要，不保存测试结果，不回显地址或凭据；未保存的新条目也可测试。
- **本机代理发现**：`GET /api/v1/site-probes/proxy/discover` 只读枚举本机代理客户端进程（mihomo/clash/verge、v2ray/xray、sing-box 等）监听端口与 mihomo 进程 `-d`/`-f` 指向的运行时配置，并在回环控制口可访问时只读 `GET /configs` 核对运行时端口；仅保留 `mixed-port`、`port` 与 `type` 为 `http`/`mixed` 的 listeners，排除 SOCKS 专用端口、控制口与控制管道。候选取来源优先级（运行时 API > 配置 > 进程监听）去重后最多 16 个，以 4 并发经当前 DoH 解析器验证一次 `example.com` A 记录，只返回可用 HTTP 候选。发现不保存结果、不写审计、不改变拨测代理与设置；不返回控制口 secret、代理凭据、本机配置路径或响应正文。仅覆盖当前主机进程可见的代理；WSL/容器内或宿主看不到进程的端口转发入口需手动填写。

```mermaid
flowchart LR
  PROC["本机代理进程<br/>mihomo / v2rayN / xray 等"] -->|"命令行 -d / -f"| CFG["mihomo 运行时配置<br/>mixed-port / port / listeners"]
  PROC -->|"监听端口"| LSN["进程监听端口<br/>仅回环或通配地址"]
  CFG -->|"只读 GET /configs"| API["运行时端口<br/>mixed-port / port"]
  CFG --> FILTER["排除控制口、控制管道<br/>与 SOCKS 专用端口"]
  LSN --> FILTER
  API --> FILTER
  FILTER --> MERGE["按来源优先级去重<br/>最多 16 个候选"]
  MERGE --> PROBE["经 DoH example.com A 记录验证<br/>4 并发 · 单次超时 3s/5s"]
  PROBE --> OUT["返回可用 HTTP 候选<br/>不落库、不回显 secret/凭据/路径"]
```

- DoH 查询地址可配置主解析器：Cloudflare（`https://cloudflare-dns.com/dns-query`，`Accept: application/dns-json`）或 Google（`https://dns.google/resolve`）；另一个作为备用。DoH 返回有效 JSON（含 `NXDOMAIN`、`SERVFAIL`）时不切换备用；只有请求层失败才切换。

### 数据模型与保留策略

`cf_web.db` 新增以下表，由 `db.init_db` 以 `CREATE TABLE IF NOT EXISTS` 增量创建，不破坏现有表与数据：

| 表 | 列与用途 |
| --- | --- |
| `site_probe_sites` | `id` 自增主键、`host` 唯一规范化主机名、`note` 备注、`enabled` 启用标记、`created_at`、`updated_at` |
| `site_probe_runs` | `id` 不透明轮次标识、`trigger`（`manual` / `scheduled`）、`status`（终态）、`scope`、`egress_mode`、`doh_provider`、`probe_mode`、`total`、`counts_json`、`started_at`、`finished_at`、`elapsed_ms`、`error` |
| `site_probe_results` | `id` 自增主键、`run_id`、`site_id`、`host`（拨测时主机名）、`checked_at`、`verdict`、`reasons_json`、`dns_json`、`robots_json`、`home_json`；索引 `(site_id, checked_at DESC)` 与 `(run_id)`；结果视图通过关联轮次读取 `trigger`、`egress_mode` 与 `probe_mode` |
| `site_probe_settings` | 单行设置：`schedule_enabled`、`schedule_interval_minutes`、`egress_mode`、`doh_provider`、`probe_mode`、`updated_at` |
| `site_probe_proxies` | `id` 文本主键、`url` 唯一原始代理地址、`enabled` 启用标记、`position` 排序位置、`created_at`、`updated_at`；保存拨测代理列表与凭据 |

- **增量迁移**：旧库通过 `ALTER TABLE ADD COLUMN` 补充 `site_probe_settings.probe_mode`（默认 `head`）与 `site_probe_runs.probe_mode`（默认 `standard`，旧轮次按历史 GET 行为解释），并新建 `site_probe_proxies` 表；既有数据保留。
- **历史保留**：结果与运行记录保留最近 30 天，轮次收敛后清理过期行；时间取 UTC ISO 字符串。
- **站点删除**：删除站点时同时删除该站点的历史结果，界面二次确认；运行记录保留当时的结论计数快照。
- **最新结果**：站点列表从结果表按 `(site_id, checked_at DESC)` 取最近一条，并向前累计连续非 `ok` 次数与首次异常时间。
- **设置默认值**：`schedule_enabled=false`、`schedule_interval_minutes=60`、`egress_mode=direct`、`doh_provider=cloudflare`、`probe_mode=head`。升级后已有设置行按默认 `head` 生效，用户可在设置中切回 `standard`。
- **规模边界**：站点列表接口一次返回全部站点与最新结果，前端本地筛选、排序与分页（默认每页 50 条）；站点规模若超过 500 再评估切换后端分页。批量导入单次最多 2000 条、请求内容最多 2 MB；拨测代理最多 50 个。

### 接口契约

统一前缀 `/api/v1/site-probes`，沿用鉴权、统一错误结构与 `response_model` 约定；完整字段、枚举与错误码以 [API_CONTRACT.md](API_CONTRACT.md) 的“网站拨测接口”为准：

- `GET /api/v1/site-probes/sites`：站点清单与最新结果摘要、结论汇总计数、连续失败信息、活动轮次快照（如有）、最近轮次摘要、设置与出口代理可用状态。
- `POST /api/v1/site-probes/sites`：添加单个站点（`host`、可选 `note`）；无效返回 `400`，重复返回 `409`。
- `POST /api/v1/site-probes/sites/bulk`：批量添加，请求体为文本或 CSV 内容；返回 `added`、`existing`、`invalid` 计数与无效条目明细，已存在条目不覆盖备注与启用状态。
- `PATCH /api/v1/site-probes/sites/{site_id}`：修改备注或启用状态。
- `POST /api/v1/site-probes/sites/bulk-status`：批量启用或暂停所选站点（`site_ids`、`enabled`）。
- `POST /api/v1/site-probes/sites/bulk-delete`：批量移除所选站点及其历史结果（`site_ids`）；单条移除走 `DELETE /api/v1/site-probes/sites/{site_id}`。
- `POST /api/v1/site-probes/runs`：手动启动轮次（`scope` 为 `all` 或 `selected`，`selected` 需带 `site_ids`）；全部与所选均只包含启用站点，没有可拨测站点返回 `400`，已有活动轮次返回 `409`；返回运行快照（含冻结的 `probe_mode`）。
- `GET /api/v1/site-probes/runs/{run_id}`：轮次快照（进度计数、当前站点、逐项状态与结果、探测方式）；活动轮次按固定间隔轮询，终态后停止。
- `POST /api/v1/site-probes/runs/{run_id}/cancel`：取消活动轮次；非活动轮次返回 `409`。
- `GET /api/v1/site-probes/sites/{site_id}/history`：站点历史结果（`limit` 默认 50、上限 200，最新在前），数据来自 SQLite，包含每条的 `probe_mode` 与 HTTP 阶段 `method`。
- `GET /api/v1/site-probes/settings`：读取定时开关、间隔、出口模式、DoH 主解析器、探测方式、拨测代理可用状态与下一次定时时间。
- `PUT /api/v1/site-probes/settings`：保存设置（含 `probe_mode`）；间隔范围、探测方式枚举与 `proxy` 模式拨测代理可用性校验；保存后重算下一次定时时间。
- `GET /api/v1/site-probes/proxy`：读取拨测代理列表（地址脱敏、单项启用状态、启用数与总数）、可用状态；不返回凭据。
- `PUT /api/v1/site-probes/proxy`：整体保存拨测代理列表（已有条目传 `id` 保留地址与凭据，新条目传 `url`）；校验地址格式、数量上限与当前 `proxy` 模式下至少一个启用项；返回脱敏后的代理配置。
- `POST /api/v1/site-probes/proxy/test`：测试弹窗草稿中的拨测代理条目（已有条目传 `id`，新条目传 `url`，可带 `doh_provider`）；经每个代理查询一次 DoH 的 `example.com` A 记录，返回逐条成功、耗时与错误摘要；不保存结果、不回显地址与凭据。
- `GET /api/v1/site-probes/proxy/discover`：只读发现当前主机进程、mihomo 运行时配置与控制 API 给出的 HTTP 代理候选，经 DoH 验证后返回可用地址、来源标签、候选总数/跳过数与耗时；不保存、不写审计、不返回 secret/凭据/路径，`doh_provider` 非法返回 `400`。

导出最新结果 CSV 由前端基于当前筛选后的站点列表生成，文件名包含来源与时间戳（`site_probe_results_<timestamp>.csv`），不新增导出接口。契约测试与前端路径检查已同步更新。

### 前端页面与联动

- **入口与路由**：独立页面路由 `/probes`，侧栏主导航在域名入口之后新增“网站拨测”；页面按路由懒加载，接口类型与 hooks 沿用 `webui/frontend/src/types/api.ts`、`webui/frontend/src/api/hooks/` 现有组织。
- **参考实现与复用**：动手实现前读取项目设计规范与 `admin-console-design`、`frontend-design` 对应 skill，以 [ZonesPage.tsx](frontend/src/pages/ZonesPage.tsx) 的工具栏、批量操作栏、表格协议与列宽持久化，以及 [MovedRemovalDialog.tsx](frontend/src/components/MovedRemovalDialog.tsx) 的进度与阶段展示作为参考模板；复用 `records-table` 视觉协议、共享主数据表原语（`DataTableHead`、`ResizableColgroup`、`useTablePreferences`、`TableDisplayControl` 与“[显示选项](TABLE_DESIGN.md)”）及共享按钮与弹窗焦点管理，不另写近似表格或一次性单元格样式。
- **摘要与设置区**：展示站点总数、启用数、未拨测数、各结论计数、最近轮次摘要、当前出口模式与拨测代理可用提示、探测方式、定时拨测状态与间隔；提供“立即拨测”与“拨测设置”弹窗。
- **运行中进度**：遵循 [TASK_PROGRESS_DESIGN.md](TASK_PROGRESS_DESIGN.md) 的真实进度与紧凑展示规则，展示已完成计数、各结论计数、当前处理站点与取消按钮；不显示虚构百分比；页面刷新后通过站点列表接口返回的活动轮次快照恢复；活动轮次失效（`404`）时保留最后快照并提示重新拨测。
- **站点表格**：列包含勾选、站点（主机名与备注）、结论与原因摘要、DNS 解析结果、`robots.txt` 状态与耗时、首页状态与耗时、连续异常与最近拨测时间、操作；支持搜索、结论筛选、仅看异常、排序、列宽拖动/键盘调整（Esc 取消）、表头整格拖动列顺序、工具栏“显示选项”三页签（显示列/列顺序/列宽，偏好保存 `cf-site-probes-cols`）与 1023px 以下卡片视图；勾选在本地分页间保留，批量操作提供立即拨测所选、启用或暂停、移出清单；悬停阶段详情展示实际请求方法，CSV 导出包含 `probe_mode`。详见 [TABLE_DESIGN.md](TABLE_DESIGN.md)。
- **拨测设置弹窗**：维护定时开关、间隔（5–1440）、探测方式（标准 GET / 轻量 HEAD / 极简仅 DNS 与 `robots.txt`）、出口模式、DoH 主解析器，并在弹窗内直接维护拨测代理列表：批量粘贴添加、单项启用、删除、常见本地 HTTP 代理端口快捷填入、“发现本机代理”展示可用候选并逐个加入草稿、保存前“测试连通性”并逐行显示成功/失败与耗时。保存时先保存拨测代理，再保存设置；代理不可用或当前为 `proxy` 模式但没有启用项时明确提示并拒绝保存。弹窗说明代理仅保存到本机 SQLite、地址脱敏显示、凭据不进入日志、审计、导出与 API 响应，以及发现功能只读、不保存结果。
- **站点管理弹窗**：添加单个站点；批量导入支持粘贴文本与 `.txt`/`.csv` 文件，展示新增、已存在与无效条目统计；编辑备注；移除站点二次确认并说明同时删除该站点历史。
- **历史弹窗**：按站点展示最近结果表格（检查时间、触发方式 / 出口 / 探测方式、DNS、`robots.txt`、首页、结论与原因），包含加载、空态与错误重试。
- **页面对比**：首页慢不显示为失败色或失败结论；首页超时或 5xx 作为附加提示；“疑似停止解析”与“解析异常”“探测失败”使用不同状态表达，避免把探测端问题显示为网站故障；轻量 HEAD 不显示正文关键词命中，极简模式首页显示为未探测并在原因中注明跳过首页。
- **域名管理页联动**：在现有域名批量操作栏增加“加入拨测”操作，点击后弹窗确认所选域名数量，确认后调用批量添加接口并反馈新增、已存在与无效统计，提供“打开网站拨测”入口；不改变现有域名表格的删除、催激活与导出行为。跨账号与当前账号范围均可用，取所选 zone 的域名作为主机名。窄屏下按既有工具栏收纳规则处理，不挤压主要操作。

### 后端模块落点

新增独立领域包 `webui/backend/site_probes/`，不依赖 FastAPI 类型，也不导入 `cf_engine`：

- `contracts.py`：请求与响应 Pydantic 模型、结论/状态/探测方式枚举、设置边界与默认值、拨测代理模型、特征常量。
- `normalize.py`：主机名规范化、URL 提取主机名、文本与 CSV 批量解析、去重与无效条目分类。
- `checker.py`：单站探测流程（DoH 查询、`robots.txt`、首页、按探测方式选择 GET/HEAD 与回退、特征匹配与判定）与代理连通性测试函数；注入 HTTP 客户端、时钟与解析器配置，便于单元测试覆盖判定矩阵。
- `egress.py`：拨测代理地址校验与脱敏、代理可用状态、出口参数构造与轮次快照冻结（直连或读取已启用拨测代理 URL），不保存代理凭据到结果。
- `discovery.py`：本机代理只读发现：代理进程与监听端口枚举（Windows PowerShell/CIM 与 Linux `/proc`）、mihomo 进程命令行与运行时配置解析、回环控制口只读 `/configs`、候选优先级合并与 DoH 可用性验证；失败降级为空候选，不抛 5xx、不记录 secret/凭据/路径。
- `store.py`：调用 `db.py` 读写函数，组装站点列表、最新结果、连续失败、历史、设置、拨测代理与轮次落库清理。
- `task.py`、`runner.py`、`manager.py`：轮次状态（含冻结的 `probe_mode`）、并发执行与取消、单活动轮次互斥、拨测代理保存/测试、终态快照保留与调度协作；沿用现有任务领域包的分层方式。
- `scheduler.py`：后台定时线程，按间隔检查到期条件，可注入时钟并在测试中禁用真实线程。

配套改动：

- `routers/site_probes.py`：薄路由，鉴权、请求模型、`response_model` 与领域异常映射；新增拨测代理读取、保存、测试与本机发现路由。
- `db.py`：新增 `site_probe_proxies` 表与 `probe_mode` 列迁移、读写、清理函数。
- `deps.py`：增加拨测管理器与存储单例及重置入口，配置路径切换时重置。
- `app.py`：注册路由，并通过应用生命周期启停定时调度线程。
- 前端：新增 `SiteProbesPage`、拨测相关 hooks、类型、样式与弹窗；`AppRoutes.tsx`、`Sidebar.tsx` 接线；`ZonesPage.tsx` 增加联动操作；设置弹窗复用代理列表与开关样式并内嵌拨测代理配置与测试。
- 不新增 Python 或前端运行时依赖：HTTP 使用现有 `requests`，CSV 解析使用标准库，存储使用现有 `sqlite3`。

### 失败、回滚与部署边界

- **回滚**：新增字段与表均为增量迁移，不破坏既有表与数据。出现问题时移除新增代理路由、拨测代理配置与探测方式切换入口即可恢复旧行为；`site_probe_proxies` 表与新增列保留不影响旧版本。旧轮次按 `standard` 解释，新轮次记录实际 `probe_mode`。
- **并发与状态一致性**：轮次执行与 DB 写入只经管理器；共享快照更新持锁；设置保存、代理保存与调度器读取通过管理器同步下一次触发时间。拨测代理保存为单事务整体替换，失败回滚不留下半套列表。
- **定时线程异常**：捕获单次 tick 异常并记录日志，线程继续存活，不影响 Web 服务；进程关闭时正常停止线程。
- **安全与隐私**：站点清单、结果、设置与拨测代理保存在配置同目录的 `cf_web.db`，不进入仓库。拨测代理凭据会落盘，这是相对全局代理“凭据不落盘”的有意变更；API 响应只返回脱敏地址，凭据不进入结果、日志、审计、导出或错误信息。响应正文不落库。部署时应限制 `cf_web.db` 文件与配置目录的访问权限。
- **部署**：WebUI 整体部署到可访问目标网站的服务器；目标服务器为 Linux，`start_web_ui.py` 可直接运行，实现时在部署文档补充 Linux 启动与守护说明；Windows 继续使用既有服务脚本。对外监听必须口令的既有约束不变，建议配合内网访问、SSH 隧道或反向代理，不在本设计扩展公网暴露。
- **已知边界**：不判断具体注册商投诉状态，也不做 WHOIS 或 ASN/IP 归属分析；停放关键词命中仅为疑似提示；非标准端口与路径站点不支持；定时拨测依赖进程持续运行；不支持 SOCKS 代理；轻量 HEAD 模式不检测正文关键词，极简模式不请求首页；代理连通性测试依赖 DoH 解析器本身可经代理访问，不额外探测任意目标网站；本机代理发现仅覆盖当前主机可见的代理进程与 mihomo 配置/控制口，不盲扫端口段、不解析 v2rayN/sing-box 专有配置、不支持命名管道或 Unix socket 控制口的运行时查询，WSL/容器内或宿主看不到进程的入口需手动填写。

### 验证计划

- 后端单元测试：主机名与 URL 规范化、批量导入解析与去重、DoH 响应解析与主备切换、完整判定矩阵（含停放特征、首页超时不判失败、`robots.txt` 5xx 仍可达、DNS 失败跳过 HTTP、HTTPS 回退 HTTP）、三种探测方式（标准 GET、HEAD 不读正文且 405/501 仍可达、HEAD 连接/TLS 错误同协议回退 GET、HEAD 超时不立即回退、极简模式跳过首页并写原因）、`probe_mode` 与 `method` 贯穿结果/轮次/历史、直连与拨测代理出口（独立代理列表、保存/读取/重启恢复、无可用代理拒绝保存设置与启动、当前 `proxy` 模式拒绝清空全部启用项、代理错误归探测失败、冻结代理快照、响应/历史/审计/日志不泄露代理地址与凭据、代理测试接口成功/失败/超时与逐条结果、本机代理发现的配置解析、控制 API 端口、来源去重/排序、跳过控制口与 SOCKS 端口、候选验证过滤与并发上限、响应不泄露 secret/凭据/路径）、轮次互斥、取消、终态落库与过期清理、重启后设置/代理/历史恢复、旧库迁移、定时调度到期与跳过规则、API 契约错误码与响应模型。
- 契约与路径检查：更新前端源码路径与后端 OpenAPI 路由一致性检查；既有数据库迁移回归。
- 前端浏览器验收：Playwright 拦截 `/api/v1` 提供固定响应，覆盖空态、添加与批量导入、筛选排序、运行中进度与取消、历史弹窗（含探测方式）、设置弹窗（探测方式切换、拨测代理添加/快捷填入/本机发现候选与添加/启用/删除/测试连通性/保存顺序/代理不可用提示）、窄屏卡片、域名管理页“加入拨测”联动、刷新恢复与轮次失效提示。
- 真实实例验证：运行 `tools/verify.ps1`；后端或前端改动后重启本机常驻 WebUI 并只读检查新页面、接口与健康状态；自动化测试不访问真实站点与真实 Cloudflare 写入，外网拨测仅在明确授权后用少量测试站点验证。

### 已确认的补充决策

- 域名管理页“加入拨测”联动首期只做“加入清单”，不提供“加入并立即拨测”选项。
- 目标部署服务器为 Linux，部署文档补充对应的启动与守护说明。
- 首期不做邮件或 Webhook 告警通知。
- 默认值保持：定时拨测默认关闭、间隔 60 分钟、历史保留 30 天、每轮 4 个站点并发。
- 拨测使用独立于 Cloudflare API 的出口代理配置，在拨测设置弹窗内直接维护并持久化到 SQLite；代理凭据允许落盘到本机 `cf_web.db`，但脱敏回显且不进入日志、审计、导出与错误信息。
- 拨测代理仅支持 HTTP/HTTPS，不新增 SOCKS 依赖；前端提供本地 mihomo、Clash Verge 与 v2rayN 常见 HTTP 端口快捷填入，并提供只读“发现本机代理”：从代理进程、mihomo 运行时配置与回环控制 API `/configs` 收集候选，排除控制口与 SOCKS 端口，经 DoH 验证后返回可用 HTTP 候选且不保存结果。
- 拨测代理支持保存前连通性测试，经代理查询一次 DoH `example.com` A 记录，不保存测试结果。
- 新增 `standard`、`head`、`minimal` 三种探测方式，默认 `head`（轻量 HEAD）；`minimal` 只做 DNS 与 `robots.txt`（HEAD，条件回退 GET），跳过首页。
- 轻量 HEAD 在收到任意 HTTP 响应（含 405、501）时即视为该协议可达；无响应时连接/TLS/重定向/请求错误同协议回退 GET 一次，超时直接尝试下一协议；代理错误直接归探测失败，不回退直连。
