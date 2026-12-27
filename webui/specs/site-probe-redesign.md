## site-probe-redesign 网站拨测模块重设计（方案 A 经典清单台）

### 状态

- 状态：IMPLEMENTED（2026-12-27 新增出口配置直连折叠、Windows 原生扫描与可开关 DoH 验证；全量验证与真实实例走查已通过，待用户验收确认后更新为 VERIFIED 并提交）
- 日期：2026-12-27
- 风险/等级：T3 / L3；理由与影响面：拨测站点模型、轮次持久化与重试接口、启动中断恢复、前端拨测页整体信息架构、域名管理页联动、API 契约、SQLite 迁移、定时调度与浏览器验收；不修改 `cf_engine` 与 Cloudflare API 出口代理。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[REQUIREMENTS.md](../frontend/prototype/site-probes-v2/REQUIREMENTS.md)、方案原型 [a-console.html](../frontend/prototype/site-probes-v2/a-console.html)。

### 目标与用户结果

- 目标：按已确认的需求基线重做网站拨测模块：以长期监测清单为首要对象，采用方案 A 经典清单台；补齐轮次历史持久化与浏览、一次性拨测、取消后重试失败/未完成、单站覆盖、独立出口配置入口与 Cloudflare 域名页三种联动动作。
- 用户/角色：单机单用户运维人员，在拨测工作区维护监测站点、触发批量/定时/一次性拨测、查看轮次记录并配置拨测出口；在域名管理页勾选或选择全部域名后发起拨测或加入清单。
- 成功结果：打开 `/probes` 看到站点清单与关注摘要，站点详情可查看阶段明细与单站覆盖；Cloudflare 域名页可预览并选择“立即拨测 / 加入清单 / 加入并拨测”；运行中可取消，取消后与探测失败项可一键重试并生成关联新轮次；轮次记录跨重启可查看/筛选/导出；拨测出口独立于 Cloudflare API 出口代理。

### 范围

- 包含：
  - 站点清单首页改造：模块独立工作区头部与页签（站点清单 / 拨测记录 / 出口配置）、摘要与结论筛选、表格与列偏好/分页/卡片视图、生效出口与来源展示、批量条、运行进度条、表格/卡片手动切换（`cf-site-probes-view-mode`）。
  - 站点详情与单站设置：结论原因、DNS/`robots.txt`/首页阶段明细、测量条件、最近 5 条历史；备注、参与定时拨测开关、探测方式覆盖、出口覆盖；手动拨测暂停站点。
  - 站点导入：单条/批量粘贴与 CSV 既有能力保留；增加来源字段与批量导入返回结果；Cloudflare 域名页弹窗提供三种动作、预览、单次出口选择；拨测模块接口只接受通用主机名列表。
  - 轮次与重试：扩展轮次范围为全部启用 / 已选站点（包含暂停站点）/ 显式主机列表（一次性，不加入清单）；单次出口覆盖；轮次创建即持久化、逐项结果与运行项快照落库；服务启动把运行中轮次标 `interrupted`；取消保留已完成结果；`POST /runs/{run_id}/retry` 仅重试探测失败（`probe_error`）与未完成项，新建关联轮次并沿用原轮次冻结参数。
  - 轮次历史：持久化列表与详情接口（筛选、搜索、分页）、前端轮次列表与详情弹窗（项筛选/搜索、导出全部/所选 CSV 模拟或真实前端导出）、删除站点不影响轮次快照、30 天清理。
  - 出口配置：独立“出口配置”页签维护默认出口与代理列表（沿用现有测试、本机发现、添加/删除/启用）；与“拨测设置”弹窗分开；出口优先级与代理可用性校验覆盖单站覆盖与单次选择。
  - 验收反馈优化一：站点探测请求使用常见桌面 Chrome 浏览器 UA 与浏览器风格 Accept/Accept-Language 请求头；出口配置发现候选添加、重试与拨测行操作、批量、重试按钮补齐语义图标，操作列宽调整为 196px。
  - 验收反馈优化二：本机代理发现结果不再平铺候选列表，改为“代理实例”与“监听端口”两级下拉；支持同一客户端多实例按 PID 顺序区分、同一配置多端口（listener 名称作为短名）与已添加标记，切换实例自动选中该实例首个未添加端口。
  - 参考仓库与本地 skill 缺口修补：参考 `ai-ecom-crawler`（代理发现、命令解析、控制口归一与 UI 状态）与本地 `network-access` skill（代理登记、mihomo 体检脚本与说明），补齐 `--flag=value`、相对 `-f` 以 `-d` 为基准、Windows 长路径前缀、`0.0.0.0`/`[::]`/`:::` 通配控制口归一、仅命令行声明控制口进程排除控制端口、Linux IPv6 回环过滤、Clash Verge 与独立 mihomo 标签区分及 GUI 客户端标注；并修补 skill 的 `inspect_mihomo.py` 通配控制口归一与 `probe_local_proxies.py` Windows TCPv6 枚举。
  - 验收反馈优化三：移除与发现两级下拉重复的 3 个本地端口快捷按钮（mihomo 7890、mihomo / Clash Verge 7897、v2rayN HTTP 10809），保留手动粘贴添加（仅用于远程、带凭据或无法自动发现的本机入口）与按需发现；说明区明确“发现结果仅点击后显示、不保存、刷新页面后需重新点击扫描”。
  - 验收反馈优化四：本机代理发现与连通性测试均返回并展示 `checked_at` 上次扫描/测试时间，界面同时显示相对时长（刚刚/分钟前/小时前/天前，停留期间定时更新）与本地时间，避免把按需快照误解为自动实时数据。
  - 验收反馈优化五：出口配置渐进式披露与发现速度优化：默认出口为直连且无单站代理覆盖时代理池折叠为摘要（显示已保存/启用数量）并保留展开/收起；Windows 本机枚举改用原生 Win32 API（`Toolhelp32Snapshot`/`NtQueryInformationProcess`/`GetExtendedTcpTable`）并按失败回退 PowerShell/WMI，Linux 保持 `/proc`；候选验证并发上限提升为 16（全部候选并发）；发现默认不逐个执行 DoH 验证而按本机候选可用处理（`verified=false`），提供“发现时用 DoH 验证可用性（较慢）”开关，开启后以当前 DoH 解析器并发验证并只返回可用候选。
  - 文档与契约同步：`API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`README.md`、`BACKEND.md`、`TABLE_DESIGN.md`、`DEPLOY.md`、`frontend/README.md` 等；本地 `network-access` skill 的 references/scripts/tests 同步修补。
- 不包含：
  - 注册局状态（RDAP/WHOIS）检查实现；仅预留结果/原因码扩展位。
  - 暂停/继续/强制停止、执着模式、查询模式切换、单站独立间隔、分组策略、维护窗口、命名出口配置档。
  - 告警通知、状态页、多地域探针节点、多租户、Excel 导出、并发数配置界面、自动同步 Cloudflare 域名变更。
  - 修改 `cf_engine`、Cloudflare API 出口代理或对真实 Cloudflare 账号写入。
- 后续阶段：可选注册局状态检查阶段、分组与策略模板、告警通知（待用户后续确认启动条件，不在本次实现）。
- 支持范围：现有桌面与移动验收视口（1440/1280/1024/768/390）；单机单用户模式；SQLite 旧库增量迁移。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 同一时间最多一个活动轮次；新发起在活动轮次存在时返回 `409`，不静默排队；活动轮次进度来自真实内存快照，不显示虚构百分比。
  - 定时轮次只包含启用站点；手动 `all` 只包含启用站点，`selected` 包含所选站点（包括暂停站点），`hosts` 为显式主机列表；没有可拨测项返回 `400`。
  - 轮次创建时冻结 DoH、全局/单站/单次出口解析结果、代理快照、每项生效探测方式与出口；运行中配置变化只影响下一轮；终态轮次不可修改。
  - 取消：已完成项结果保留并写入站点最新结果/历史；未完成项不写入站点结果，在轮次中记为 `cancelled`/未完成。
  - 重试：仅 `probe_error` 与未完成/取消项可重试；生成新 `run_id` 并记录 `retry_of`，不重开终态轮次；不自动重试站点异常结论（`suspected_suspended`、`dns_error`、`web_unreachable`、`ok`）；沿用原轮次冻结参数；服务重启后可对持久化 `interrupted`/`cancelled` 轮次重试。
  - 一次性拨测（`hosts`）不加入站点清单；结果保留在轮次记录；若主机已在清单中，结果仍更新该站点最新结果与站点历史；未入清单主机仅写入轮次项。
  - 服务重启：启动时将持久化中 `running`/`cancelling` 的轮次标记为 `interrupted`，未完成项标记未完成并写明“服务重启中断，未执行”；内存活动快照丢失，持久化详情仍可查询与重试。
  - 删除站点只删除站点及站点历史结果，不删除任何轮次记录或轮次项快照；历史默认保留 30 天自动清理。
  - `source` 仅作为来源标记字符串存储，不建立 Cloudflare 外键或运行时查询；拨测 API 不依赖 Cloudflare 账号/zone 数据。
  - 出口优先级：单次显式选择 > 单站覆盖 > 全局默认；解析后若任一项使用拨测代理池则必须至少有一个启用代理，否则拒绝保存/发起且不回退直连；代理错误归类 `probe_error`；代理地址脱敏、凭据不进入结果/日志/导出/错误信息。
  - 判定口径与现有优先级不变：`probe_error` > `suspected_suspended` > `dns_error` > `web_unreachable` > `ok`；首页慢/5xx 仅参考；停放特征仅疑似；不保存响应正文；`trust_env=False`、证书校验、重定向与超时约束保持。
- 错误与恢复：设置/代理/站点覆盖校验失败返回 `400` 字符串 `detail`；不存在资源 `404`；活动轮次冲突/不可取消/不可重试冲突 `409`；请求体结构错误 `422` 字符串；存储失败不伪造历史；轮次落库失败记为 `failed` 并保留错误；前端加载失败保留旧数据并可就地重试。
- 质量目标：前端入口 minified ≤450 kB / gzip ≤140 kB；1440/1280/1024/768/390 无页面级横向溢出；零 `pageerror`；复用共享表格原语与弹窗焦点/关闭规则；减少动效模式过渡收敛；无真实 Cloudflare 写入。
- Oracle：[REQUIREMENTS.md](../frontend/prototype/site-probes-v2/REQUIREMENTS.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、方案 A 原型及本规格验收条件。

### 验收条件

- AC-01 [MUST] Given 用户打开 `/probes`，When 页面加载，Then 显示独立工作区头部与“站点清单 / 拨测记录 / 出口配置”页签，站点清单展示摘要计数、结论筛选、搜索、表格列（站点/来源、结论与原因、DNS、`robots.txt`、首页、生效出口与覆盖标记、最近拨测与连续异常、操作）、列偏好与分页/卡片视图；空态与加载失败可恢复。
- AC-02 [MUST] Given 站点在清单中，When 用户打开站点详情并修改参与定时拨测、探测方式覆盖或出口覆盖，Then 详情显示结论原因、三阶段明细、测量条件（生效出口/探测方式/DoH/拨测时间）与最近 5 条历史；修改经 `PATCH` 持久化并在刷新后保持；暂停站点仍可手动立即拨测；单站出口设为代理但无启用代理时返回 `400` 并提示。
- AC-03 [MUST] Given 用户通过单个/批量粘贴或 CSV 添加站点，When 提交，Then 自动规范化、去重、跳过已存在站点且不覆盖备注/启用状态/覆盖设置，返回新增/已存在/无效统计；新增站点来源为手动；URL 解析与非法输入规则沿用现有契约。
- AC-04 [MUST] Given 用户在域名管理页选中部分或全部域名并打开“发送到拨测”，When 切换“加入清单 / 立即拨测 / 加入并拨测”并确认，Then 弹窗预览新增与已在清单数量，可单次选择出口；加入清单只新增未存在站点并标记 `source=cloudflare` 与来源标签且不拨测；立即拨测不新增清单，生成一次性轮次并可查看记录，已在清单的主机会更新最新结果/历史；加入并拨测按顺序完成；不建立持续同步；拨测模块不感知 Cloudflare 账号或 zone。
- AC-05 [MUST] Given 清单中有启用/暂停站点且无活动轮次，When 发起 `all`、`selected` 或 `hosts` 轮次并指定或不指定单次出口，Then 创建快照并冻结每项生效参数；`all` 仅启用站点，`selected` 包含所选暂停站点，`hosts` 为显式主机列表；解析后需代理但无启用代理返回 `400`；活动轮次存在返回 `409`；无有效可拨测项返回 `400`；单站/单次出口优先级正确生效。
- AC-06 [MUST] Given 轮次运行中，When 用户查看进度或取消，Then 进度区显示真实已完成计数、当前站点、已用时与结论计数；取消后已完成项结果保留并更新对应站点，未完成项不覆盖站点结果且记为未完成；运行中刷新页面可从站点列表的活动快照恢复；终态落库失败记为 `failed` 不伪造历史。
- AC-07 [MUST] Given 存在历史轮次（手动/定时/一次性/重试、完成/取消/失败/中断），When 用户打开“拨测记录”并筛选/搜索或打开详情，Then 列表显示时间、触发/范围、状态、结论计数、出口/探测方式、耗时与可重试数量；详情显示元信息、逐项结果（含未完成原因）、搜索与类型筛选，支持导出全部/所选 CSV（UTF-8 BOM、公式注入防护、文件名含来源与时间）；删除站点后轮次详情仍完整；超过 30 天的轮次与项被清理。
- AC-08 [MUST] Given 终态轮次中存在 `probe_error` 或未完成项，When 用户点击“重试失败/未完成”或调用重试接口，Then 新建轮次并记录 `retry_of`，仅包含可重试项，沿用原轮次冻结的探测方式/出口/DoH/代理参数（含每项生效值）；无活动轮次冲突时返回新快照；存在活动轮次返回 `409`；无可重试项返回 `400`；不重试站点异常结论；旧轮次快照不变。
- AC-09 [MUST] Given 服务在轮次运行中重启，When 服务重新启动并读取轮次，Then 原运行中轮次状态为 `interrupted`，已完成项保留结果，未完成项标记未完成且原因写明“服务重启中断，未执行”；该轮次可在历史列表查看详情并重试。
- AC-10 [MUST] Given 全局定时设置开启/关闭与间隔修改，When 调度到期、活动轮次占用或无启用站点，Then 定时轮次只包含启用站点；到期且无活动轮次立即触发，活动轮次时跳过并顺延；无启用站点不创建空轮次；默认关闭、间隔 5–1440 分钟；定时设置与出口配置分属独立入口。
- AC-11 [MUST] Given 用户打开“出口配置”，When 查看/添加/测试/启用/删除代理或执行本机发现、修改默认出口并保存，Then 配置独立于 Cloudflare API 出口代理且界面与数据不回退到后者；地址脱敏、凭据不回显；默认出口为代理池或存在单站代理覆盖且无启用代理时拒绝保存并提示；保存成功持久化并在重启后保持；本机发现只读且不保存结果。
- AC-12 [MUST] Given 各类站点与探测结果，When 查看列表/详情/轮次/导出，Then 结论标签、原因、探测端失败与站点异常区分、测量条件与出口/方式展示保持一致；不新增 WHOIS/RDAP 阶段；结果结构预留可选阶段扩展位但不改变现有判定。
- AC-13 [MUST] Given 前端改动，When 在 1440/1280/1024/768/390 视口与减少动效下走查站点清单、详情弹窗、Cloudflare 导入弹窗、出口配置、轮次详情与重试，Then 复用共享表格/弹窗/焦点规则，无页面级横向溢出、无键盘陷阱、零 console error 与 `pageerror`，构建体积不超预算。
- AC-14 [MUST] Given 本次实现，When 运行验证与文档同步，Then `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md` 与实现一致；`test_site_probes.py`、`test_webui_api_paths.py` 及新增契约/回归测试通过；`tools/verify.ps1` 全量通过（含前端构建与浏览器组 `probe`/`link`/`zones`/`responsive`）；本机常驻 WebUI 加载最新代码并只读验证 `/probes` 与联动入口，不向真实 Cloudflare 写入。
- AC-15 [MUST] Given 发起站点 DNS/HTTP 探测、DoH 查询或拨测代理连通性测试，When 发出 HTTP 请求，Then 使用常见桌面 Chrome 浏览器 UA（`Mozilla/5.0 ... Chrome/136.0.0.0 Safari/537.36`，不暴露内部工具标识），站点首页使用浏览器导航 `Accept`，`robots.txt` 使用 `*/*`，并携带 `Accept-Language`；既有判定、超时、代理与脱敏约束不变。
- AC-16 [MUST] Given 用户查看出口配置与站点/记录操作区，When 浏览或操作按钮，Then 发现本机代理、测试连通性、发现候选添加/已添加、保存出口配置、重试、立即拨测、详情、启用/暂停自动拨测等按钮均带语义图标且具备可辨外观（边框/底色/图标至少其一），操作列宽 196px 且按钮不被截断；1440/1280/1024/768/390 无页面级横向溢出。
- AC-17 [MUST] Given 本机存在同名多实例或多个 listener 端口的代理，When 用户点击“发现本机代理”，Then 出口配置用“代理实例”与“监听端口”两个下拉框展示候选：实例项显示分组名与端口数，端口项显示入口短名/地址并标记已添加，切换实例正常切换该实例端口且单端口实例禁用端口下拉，已添加项禁用重复添加；1440 与 390 视口无页面或面板级横向溢出，发现请求只读且不产生写请求。
- AC-18 [MUST] Given 本机 mihomo 进程命令行使用 `--flag=value`、相对 `-f`、引号/长路径前缀或 `0.0.0.0`/`[::]`/`:::` 通配控制口，或仅命令行声明控制口、Linux `/proc/net/tcp6` 含非回环监听时，When 执行本机代理发现，Then 正确解析配置与控制口、只向回环控制 API 查询运行时端口、排除所有已知控制端口与非回环 IPv6 监听、不返回 secret/本机路径/凭据；`verge-mihomo.exe` 等内核按配置路径区分 `Clash Verge` 与独立 `mihomo`，GUI 客户端进程标注为 `Clash Verge 客户端`；发现只读且不修改配置。
- AC-19 [MUST] Given 用户打开“出口配置”，When 查看默认刷新后的页面或操作发现区，Then 不再出现与发现两级下拉重复的 3 个本地端口快捷按钮，保留手动粘贴添加（用于远程或带凭据代理）、发现入口、两个下拉与“添加所选”、测试连通性与保存；说明区明确发现结果按需点击“发现本机代理”后显示、不保存且刷新页面后需重新点击扫描。
- AC-20 [MUST] Given 用户查看本机代理发现结果或代理连通性测试结果，When 展示数据，Then 显示上次扫描/测试的相对时长（刚刚/分钟前/小时前/天前，停留期间随时间更新）与本地时间，并清楚表明结果不保存/非自动刷新，不能把可能过期的环境快照显示成实时状态。
- AC-21 [MUST] Given 默认出口为直连且没有站点覆盖为拨测代理池，When 用户打开“出口配置”，Then 默认出口模式与一行摘要（已保存代理数/启用数）可见，代理池详细控件默认折叠并提供“展开配置代理池”；手动展开后可收起；切换默认出口为代理池或存在单站代理覆盖时自动展开；保存为直连且无单站覆盖后自动收起；摘要与提示不得误称直连时会启用代理池，折叠不删除/丢失已保存代理。
- AC-22 [MUST] Given 用户点击“发现本机代理”，When “发现时用 DoH 验证可用性”开关关闭（默认），Then 服务端不逐个发起 DoH 探测，直接返回本机候选（`verified=false`、`skipped=0`、逐项 `elapsed_ms=0`；前端标注“未验证（按可用处理）”并显示“发现 N 个本机候选”与上次扫描时间/刷新需重触提示）；When 开启该开关重新扫描，Then 最多 16 个候选全部并发经当前 DoH 解析器验证，只返回可用候选，`verified=true` 并显示已检查/跳过数量与可用耗时；两种模式均只读、不保存、不泄露凭据/路径，且不改变站点拨测本身的 DoH 设置。
- AC-23 [MUST] Given 在 Windows 上执行本机代理发现，When 枚举代理进程、命令行与监听端口，Then 默认使用原生 Win32 API（Toolhelp32 过滤代理进程、NtQueryInformationProcess 读取命令行、GetExtendedTcpTable 读取 IPv4/IPv6 监听表），原生失败时回退既有 PowerShell/WMI 实现；本机枚举从秒级降至数十毫秒内；新增监听表解析/回退/默认不验证/验证并发的自动化测试，Linux `/proc` 支持与既有发现解析断言保持通过。

### 设计说明（如适用）

- 设计文档/ADR：[REQUIREMENTS.md](../frontend/prototype/site-probes-v2/REQUIREMENTS.md)（模块边界、轮次状态图）、方案 A 原型、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)（判定模型与既有执行约束）、[DECISIONS.md](../DECISIONS.md)。
- 机制图/关键决策/替代方案/失败与回滚：
  - 选定方案 A 经典清单台（表格 + 顶部页签 + 弹窗详情）；B（总览+常驻详情）与 C（健康看板）仅作对比，不实现三套布局；可在后续把“需要关注”作为摘要快捷筛选。
  - 轮次持久化采用创建时写入 `site_probe_runs` 与新增 `site_probe_run_items`（逐项快照、每项冻结生效出口与探测方式、无外键级联），既支持运行中重启标 `interrupted` 与跨重启详情/重试，又支持未入清单的一次性主机；`site_probe_results` 继续承担站点历史/最新结果，仅为已存在站点写入。
  - API 变更（先更新 `API_CONTRACT.md` 与契约测试再实现）：
    - `SiteView` 增加 `source`、`source_label`、`probe_mode_override`、`egress_override`；`PATCH /sites/{id}` 增加 `probe_mode_override` / `egress_override`；`POST /sites/bulk` 增加可选 `source` / `source_label` 并返回 `added_hosts` / `existing_hosts`。
    - `POST /runs` 增加 `scope=hosts`、`hosts[]`（规范去重、上限 2000、非法 400）、`egress_override`（`inherit`/`direct`/`proxy`）；`selected` 语义调整为包含所选暂停站点；`RunSnapshot` / `RunSummary` 增加 `egress_override`、`retry_of`、`scope` 扩展；`RunItemView.site_id` 允许为空；`RunItemView` 增加逐项生效 `egress_mode` / `probe_mode`。
    - 新增 `GET /site-probes/runs`（分页列表，支持 `status` 筛选与 `q` 搜索 run_id/主机）；`GET /runs/{run_id}` 终态/中断轮次从 SQLite 返回详情；新增 `POST /site-probes/runs/{run_id}/retry`。
    - `RunStatus` 增加 `interrupted`；启动恢复逻辑标记运行中轮次与未完成项；`GET /sites` 的 `latest_run` 保持最近终态摘要。
    - 现有 `/settings` 与 `/proxy*` 端点字段与路径保持；前端把默认出口与代理列表统一放到“出口配置”页签，通过保存代理列表与设置实现出口配置；代理保存校验扩展到“默认出口为代理池或存在单站代理覆盖”。
  - 前端结构：`SiteProbesPage` 拆分为站点清单、拨测记录、出口配置三区与站点详情弹窗、轮次详情弹窗、Cloudflare 导入弹窗；复用 `components/table` 共享原语、`DataTableHead`/`ResizableColgroup`/`useTablePreferences`/`TableDisplayControl`、共享 Dialog 与 Toast；`ZonesPage` 批量条提供“发送到拨测”并复用导入弹窗（宿主侧负责域名来源，拨测模块组件接收主机名列表与可选来源标签，不直接读取 Cloudflare 目录模块）。出口配置发现区使用 `.site-probe-discovered-picker` 两级 `select`：第一级按 `group` 聚合实例，第二级按端口展示 `name · host:port · 已添加`，下方显示所选地址/标签/耗时与“添加所选”按钮，≤720px 转单列。
  - 本机发现解析加固：`site_probes/discovery.py` 支持空格与 `--flag=value` 参数、相对 `-f` 以 `-d` 为基准、剥离 Windows `\\?\` 长路径前缀；控制口仅接受回环地址并归一 `0.0.0.0`/`[::]`/`:::`、拒绝非回环/userinfo/路径/Unix socket，secret 仅用于 Bearer 且不进入候选；所有进程命令行声明的控制口都从监听候选排除，仅命令行控制口进程也查询运行时端口；Windows CIM 先按进程名过滤再匹配正则，Linux `/proc/net/tcp6` 解析真实 IPv6 地址仅保留 `::1`/`::` 与 IPv4 映射回环；`_is_mihomo_core` 排除 GUI 外壳，`verge-mihomo.exe` 按配置路径是否位于 Clash Verge 目录标注 `Clash Verge` 或独立 `mihomo`。
  - 出口配置渐进式披露与发现加载策略：`SiteProbeEgressPanel` 在默认出口为直连且无单站代理覆盖时默认折叠代理池为摘要与“展开配置代理池”，手动展开可收起，切换默认出口为代理池/存在单站覆盖自动展开，保存回直连且无单站覆盖后收起；默认出口提示区分“当前直连（已保存 N 个代理）”与“当前将启用 M/N 个代理”。`GET /proxy/discover` 新增查询参数 `verify_connectivity`（默认 `false`）与响应字段 `verified`；关闭时直接返回本机候选并假设可用（逐项 `elapsed_ms=0`，前端标注未验证），开启时以最多 16 并发经 DoH 验证并返回可用候选/跳过数/耗时；DoH 仅用于开启发现验证、手动“测试连通性”与站点拨测，不再阻塞默认本机枚举。Windows `_collect_windows_processes` 先用原生 Win32 API 枚举进程/命令行/IPv4+IPv6 监听表并按 PID 过滤，原生失败回退 PowerShell/WMI；实测本机枚举从约 1.15s 降至 8.5–16ms，默认发现接口约 18–39ms（含 API），开启 DoH 验证约 3–4s。
  - 失败与回滚：数据库变更为增量 `ALTER TABLE ADD COLUMN` 与新建表，旧版本数据可保留；接口行为变更先更新契约与契约测试再改实现；旧轮次在详情仍可读取（无逐项快照的旧轮次不可重试）。
  - 已确定细项：轮次列表默认 20 条/页、接口上限 100；导出文件名为 `site_probe_latest_<时间戳>.csv`、`site_probe_run_<run_id>_all_<时间戳>.csv`、`site_probe_run_<run_id>_selected_<时间戳>.csv`（统一 UTF-8 BOM 与公式注入防护）；站点详情展示最近 5 条历史；删除站点允许在活动轮次期间进行，运行项保留快照且之后不再写站点历史。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 契约更新、站点/轮次模型与 DB 增量迁移 | AC-02, AC-04, AC-05, AC-07, AC-08, AC-09, AC-14 | `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_webui_api_paths tests.test_db_migrate`；旧库迁移单测 | 65 tests OK（退出码 0）；`API_CONTRACT.md`、`tests/test_db_migrate.py` 回归 | PASS |
| T-02 站点覆盖、来源标记与导入 API | AC-02, AC-03, AC-04 | `tests.test_site_probes` 新增/更新用例 | `test_site_source_overrides_bulk_and_update`、`test_override_egress_priority_and_proxy_validation`、`test_hosts_scope_one_off_existing_site_and_validation` 等 65 tests OK | PASS |
| T-03 轮次执行：hosts/selected 语义、单次出口、创建即持久化、取消/中断/重试与历史 API | AC-05, AC-06, AC-07, AC-08, AC-09 | `tests.test_site_probes` + 契约测试；mock 时钟/重启恢复场景 | `test_run_conflict_and_cancel_with_partial_results`、`test_run_persistence_retry_probe_error_and_frozen_params`、`test_cancel_retry_unfinished_uses_frozen_proxy_and_active_conflict`、`test_restart_recovery_marks_interrupted_and_retryable`、`test_run_list_filters_pagination_and_deleted_site_snapshot`、`test_history_cleanup_on_terminal` 等 65 tests OK | PASS |
| T-04 前端站点清单首页、站点详情、拨测设置与出口配置页 | AC-01, AC-02, AC-10, AC-11, AC-12, AC-13 | `npm --prefix webui/frontend run build`；Playwright 组 `probe` | 构建通过（入口 325.75 kB / gzip 99.07 kB，`SiteProbesPage` 99.66 kB / gzip 25.02 kB，`ZonesPage` 269.26 kB）；全量 `probe` 17.96s PASS，带截图走查 PASS（17.99s） | PASS |
| T-05 拨测记录页、轮次详情、导出与重试交互 | AC-06, AC-07, AC-08, AC-09 | Playwright 组 `probe` | `probe` 覆盖记录筛选/搜索/详情/导出全部与所选/重试（`probe_error`、取消、中断）、已中断轮次与取消刷新恢复；截图 `site_probes_run_done_1440.png`、`site_probes_cancelled_1440.png`、`site_probes_history_1440.png` | PASS |
| T-06 Cloudflare 域名页联动与导入弹窗 | AC-04, AC-13 | Playwright 组 `link`、`zones` | `link` 带截图 `BROWSER PASS`（6.53s，三种动作/预览/单次出口/来源标签）；`zones` 回归 PASS；截图 `zones_add_to_probes_1440.png` | PASS |
| T-07 响应式/可访问性/视觉走查、文档同步、全量验证与常驻实例只读检查 | AC-13, AC-14 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` + Playwright 只读走查 | 全量 `VERIFY PASS`（9/9，340 tests OK，11 个浏览器组全 PASS，退出码 0，日志 `verify_full16.log`）；8600 最新（PID 20868）；真实 Edge 只读走查简化界面与上次扫描/测试时间 | PASS |
| T-08 验收反馈优化：浏览器 UA/请求头伪装与按钮图标补齐 | AC-15, AC-16 | `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_webui_api_paths tests.test_db_migrate`；`npm --prefix webui/frontend run build`；Playwright 组 `probe`；全量 `tools/verify.ps1` | 65 tests OK；构建通过（入口 325.75 kB / gzip 99.07 kB，`SiteProbesPage` 99.66 kB）；`probe` 带截图 PASS；全量 9/9 PASS；真实实例只读截图确认按钮图标与零写入 | PASS |
| T-09 验收反馈优化：本机代理发现两级下拉 | AC-11, AC-17 | 后端 contracts/UI `SiteProbeEgressPanel.tsx`；Playwright 组 `probe`；真实实例 8600 只读走查 | `probe` 覆盖分组/切换/已添加标记/单端口禁用/390 无横滚；真实发现显示 `Clash Verge（8 个端口）` 与 `xray.exe（1 个端口）`，切换 xray 后 `本机监听端口 · 127.0.0.1:10808`；零写请求 | PASS |
| T-10 参考仓库与 skill 缺口修补：本地代理扫描解析与校验加固 | AC-18, AC-11 | `tests.test_site_probes` 新增发现/控制口/IPv6 用例；`tests.test_zone_directory` 测试竞态修复；真实实例发现接口 + `network-access` skill 脚本测试与仓库检查 | 69 tests OK（聚焦）、340 tests OK（全量）；真实实例发现 12 候选、正常返回 9 可用（8+1）且不泄露路径/secret；skill `test_inspect_mihomo.py` 31/31、`test_probe_local_proxies.py` 8/8、`check-skills.py` 与 `check-links.py` 通过 | PASS |
| T-11 验收反馈优化三/四：移除重复快捷按钮、说明按需触发并显示扫描/测试时间 | AC-19, AC-20, AC-16, AC-17 | `tests.test_site_probes`、`tests.test_webui_api_paths`、`probe` 浏览器组、构建与全量验证；真实用户浏览器只读走查 | 聚焦 69 tests OK；全量 `verify_full16.log` 9/9 PASS（340 tests OK，`probe` 17.96s）；`probe` 断言 3 个快捷按钮不存在、说明区提示刷新后需重新点击、发现/测试显示“上次扫描/测试”相对时间与本地时间；真实 Edge 8600 只读走查显示“上次扫描：1 分钟前（12/27 20:46）”且无快捷按钮 | PASS |
| T-12 验收反馈优化五：出口配置直连折叠、Windows 原生扫描与可开关 DoH 验证 | AC-21, AC-22, AC-23, AC-14 | `tests.test_site_probes`、`tests.test_webui_api_paths`、`probe` 浏览器组、构建与全量验证；真实实例接口与真实 Edge 走查 | 聚焦 68 tests OK；全量 `verify_full17.log` 9/9 PASS（344 tests OK，`probe` 17.68s）；`probe` 断言直连折叠/展开收起/代理模式自动展开/保存直连收起、默认未验证摘要与开启 DoH 验证摘要；真实实例默认发现 18ms/12 候选、验证约 4.1s 且随上游波动；真实 Edge 走查折叠/未验证/验证界面并恢复原代理模式与代理列表 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | REQUIREMENTS.md / 方案 A 原型 / TABLE_DESIGN.md | `webui/frontend/src/pages/SiteProbesPage.tsx`、`components/site-probes/*`、`AddToProbesDialog.tsx`、`shared/siteProbes.ts` | `probe` 浏览器组（三页签/摘要/筛选/列偏好/表格卡片切换/空态/390）、构建；真实实例 `/probes` 只读走查 | 2026-12-27 工作区 | PASS |
| AC-02 | REQUIREMENTS.md / SITE_PROBE_DESIGN.md | 后端 `site_probes/contracts.py`、`manager.py`、`store.py`、`routers/site_probes.py`；前端 `SiteProbeSiteDetailDialog.tsx` | `test_site_source_overrides_bulk_and_update`、`test_override_egress_priority_and_proxy_validation` + `probe` 站点详情覆盖/历史/暂停站点拨测 | 2026-12-27 工作区 | PASS |
| AC-03 | API_CONTRACT.md / REQUIREMENTS.md | `site_probes/normalize.py`、`manager.py`、前端 `SiteProbeDialogs.tsx` | `test_normalize_*`、`test_parse_bulk_*`、`test_site_crud_and_errors`、`test_bulk_add_status_delete_and_validation` + `probe` 添加/批量导入 | 2026-12-27 工作区 | PASS |
| AC-04 | REQUIREMENTS.md / 方案 A 原型 | `ZonesPage.tsx`、`AddToProbesDialog.tsx`、`site_probes` 导入/轮次 API（`scope=hosts`） | `test_hosts_scope_one_off_existing_site_and_validation`、`test_site_source_overrides_bulk_and_update` + `link` 三种动作/预览/单次出口/来源标签 | 2026-12-27 工作区 | PASS |
| AC-05 | REQUIREMENTS.md / SITE_PROBE_DESIGN.md | `site_probes/contracts.py`、`manager.py`、`runner.py`、`egress.py` | `test_run_selected_validation_and_conflicts`、`test_hosts_scope_one_off_existing_site_and_validation`、`test_override_egress_priority_and_proxy_validation`、`test_run_freezes_proxy_snapshot_during_execution` + `probe` | 2026-12-27 工作区 | PASS |
| AC-06 | REQUIREMENTS.md / TASK_PROGRESS_DESIGN.md | `site_probes/manager.py`、`runner.py`、`store.py`；前端 `SiteProbesPage.tsx` 运行面板 | `test_run_conflict_and_cancel_with_partial_results`、`test_storage_failure_marks_run_failed_without_history` + `probe` 取消/刷新恢复/取消页 | 2026-12-27 工作区 | PASS |
| AC-07 | REQUIREMENTS.md / 方案 A 原型 | `site_probes/store.py`、`manager.py`、`routers/site_probes.py`；前端 `SiteProbeRunsPanel.tsx`、`SiteProbeRunDetailDialog.tsx`、`shared/csv.ts` | `test_run_list_filters_pagination_and_deleted_site_snapshot`、`test_history_cleanup_on_terminal` + `probe` 记录筛选/搜索/详情/导出全部与所选/CSV 公式防护/删除站点保留快照 | 2026-12-27 工作区 | PASS |
| AC-08 | REQUIREMENTS.md | `site_probes/manager.py`、`runner.py`、`store.py`、路由；前端 `SiteProbeRunDetailDialog.tsx` | `test_run_persistence_retry_probe_error_and_frozen_params`、`test_cancel_retry_unfinished_uses_frozen_proxy_and_active_conflict` + `probe` 暂停站点覆盖/重试 | 2026-12-27 工作区 | PASS |
| AC-09 | REQUIREMENTS.md | `db.py`/`store.py` 启动恢复、`app.py`/`deps.py` 生命周期、`manager.py` | `test_restart_recovery_marks_interrupted_and_retryable`、`test_restart_clears_memory_run_but_keeps_history_and_settings` + `probe` 已中断轮次列表/详情/原因 | 2026-12-27 工作区 | PASS |
| AC-10 | SITE_PROBE_DESIGN.md / REQUIREMENTS.md | `site_probes/scheduler.py`、`manager.py`、`store.py`；前端 `SiteProbeDialogs.tsx`（设置弹窗） | `test_schedule_immediate_due_interval_and_empty_sites`、`test_schedule_skips_when_active_and_postpones`、`test_schedule_proxy_unavailable_skips_instead_of_direct`、`test_scheduler_thread_start_stop` + `probe` 设置默认值/保存 | 2026-12-27 工作区 | PASS |
| AC-11 | REQUIREMENTS.md / DECISIONS.md 出口代理 | `site_probes/manager.py`、`egress.py`、`discovery.py`、`contracts.py`；前端 `SiteProbeEgressPanel.tsx` | `test_proxy_settings_validation_and_run_uses_probe_proxy`、`test_probe_proxy_crud_validation_test_and_persistence`、`test_discover_proxy_endpoint_contract`、`test_discover_*` + `probe` 出口配置发现/两级下拉/添加/脱敏/测试/校验/保存与设置独立 + 真实实例发现只读走查 | 2026-12-27 工作区 | PASS |
| AC-12 | SITE_PROBE_DESIGN.md | `site_probes/checker.py`、`contracts.py`、`normalizer`、`shared/siteProbes.ts` | 既有判定矩阵/模式单测（`test_ok_site_records_dns_and_http`、`test_dns_*`、`test_head_mode_*`、`test_minimal_mode_skips_home_and_writes_reason`、`test_override_egress_priority_and_proxy_validation`）+ `probe` 展示一致性 | 2026-12-27 工作区 | PASS |
| AC-13 | frontend-design / TABLE_DESIGN.md / AGENTS.md | 前端样式与组件、`site-probes.css`、浏览器验收 | `probe`/`link`/`responsive` 浏览器组（含 390/768/1024/1280/1440、深色、减少动效、弹窗焦点与表格卡片切换）、构建预算检查；真实实例 390 量测无页面横滚 | 2026-12-27 工作区 | PASS |
| AC-14 | AGENTS.md / SPEC_WORKFLOW.md | 契约/设计/决策/功能/使用/开发文档与测试门禁 | `tools/verify.ps1` 全量 PASS（9/9：backend-unittest 340 tests、ruff、pyright、frontend-build、api-smoke、live-service、visual-accept 11 组、whitespace-tracked）、`test_webui_api_paths.py`、常驻实例只读走查 | 2026-12-27 工作区 | PASS |
| AC-15 | SITE_PROBE_DESIGN.md / 验收反馈 | `webui/backend/site_probes/checker.py`（Chrome 浏览器 UA、`Accept`/`Accept-Language`） | `test_ok_site_records_dns_and_http` 断言 Chrome UA、首页/robots Accept 与 Accept-Language；聚焦 69 tests OK | 2026-12-27 工作区 | PASS |
| AC-16 | frontend-design / TABLE_DESIGN.md / 验收反馈 | `SiteProbeEgressPanel.tsx`、`SiteProbesPage.tsx`、`SiteProbeRunsPanel.tsx`、`SiteProbeSiteDetailDialog.tsx`、`SiteProbeRunDetailDialog.tsx`、`site-probes.css` | `probe` 浏览器组断言行操作/候选添加/保存按钮含图标、操作按钮不截断、390 无横滚；全量 `PROBE`/真实实例只读走查与截图 | 2026-12-27 工作区 | PASS |
| AC-17 | SITE_PROBE_DESIGN.md / API_CONTRACT.md / 验收反馈 | `SiteProbeEgressPanel.tsx`、`site-probes.css`、`shared/siteProbes.ts`、`types/api.ts`、`discovery.py`、`contracts.py` | `probe` 浏览器组断言两级下拉分组/切换/已添加标记/单端口禁用/390 面板无横滚；真实实例 8600 只读走查（Clash Verge 8 端口 + xray.exe 1 端口）与截图 | 2026-12-27 工作区 | PASS |
| AC-18 | SITE_PROBE_DESIGN.md / API_CONTRACT.md / 参考仓库与 skill 复核 | `discovery.py`（参数解析、控制口归一、控制端口排除、IPv6 过滤、标签区分）、`tests/test_site_probes.py`；skill `inspect_mihomo.py`/`probe_local_proxies.py` 与 references | `ProxyDiscoveryTest` 7 用例（含相对 `-f`、通配控制口、仅命令行控制口、IPv6 回环过滤）、聚焦 69 tests OK、全量 340 tests OK；真实实例发现接口 200 且零写请求；skill 31/31、8/8 与检查脚本通过 | 2026-12-27 工作区 | PASS |
| AC-19 | 验收反馈 / frontend-design / SITE_PROBE_DESIGN.md | `SiteProbeEgressPanel.tsx`、`site-probes.css`、`USAGE.md`、`FEATURES.md`、`SITE_PROBE_DESIGN.md` | `probe` 浏览器组断言 3 个本地端口快捷按钮已移除、说明区包含“刷新页面后需重新点击扫描”；真实实例 8600 只读走查 | 2026-12-27 工作区 | PASS |
| AC-20 | 验收反馈 / API_CONTRACT.md / SITE_PROBE_DESIGN.md | `contracts.py`、`discovery.py`、`manager.py`、`shared/siteProbes.ts`、`SiteProbeEgressPanel.tsx` | 后端测试断言 `checked_at` 为带时区 ISO；`probe` 断言“上次扫描/测试”与相对时长（刚刚/分钟前/小时前/天前）；真实实例只读走查显示时间 | 2026-12-27 工作区 | PASS |
| AC-21 | 验收反馈 / frontend-design / SITE_PROBE_DESIGN.md | `SiteProbeEgressPanel.tsx`、`site-probes.css`、`USAGE.md`、`FEATURES.md`、`SITE_PROBE_DESIGN.md` | `probe` 断言直连默认折叠摘要、手动展开/收起、切代理模式自动展开、保存直连后收起与 390 折叠无横滚；真实 Edge 切换直连保存实测折叠并截图后恢复原设置 | 2026-12-27 工作区 | PASS |
| AC-22 | 验收反馈 / API_CONTRACT.md / SITE_PROBE_DESIGN.md | `contracts.py`、`discovery.py`、`manager.py`、`routers/site_probes.py`、`types/api.ts`、`api/hooks/siteProbes.ts`、`SiteProbeEgressPanel.tsx`、`USAGE.md` | `test_discover_proxy_entries_defaults_to_assume_available`、`test_discover_proxy_endpoint_contract`（默认与 `verify_connectivity=true`）；`probe` 断言默认“未验证（按可用处理）”摘要与开启 DoH 验证摘要/耗时；真实接口与真实 Edge 走查两种模式 | 2026-12-27 工作区 | PASS |
| AC-23 | 验收反馈 / SITE_PROBE_DESIGN.md | `discovery.py`（原生 Win32 枚举、监听表解析、PowerShell 回退）、`tests/test_site_probes.py` | `test_parse_windows_listening_table_ipv4_and_ipv6`、`test_windows_collector_falls_back_to_powershell`、`test_discover_proxy_entries_default_concurrency_runs_all_candidates`；本机实测枚举 8.5–16ms；全量 344 tests、ruff/pyright 通过 | 2026-12-27 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-01..AC-12, AC-15, AC-17, AC-18, AC-20..AC-23 | 新增/更新契约、来源与单站覆盖、单次出口优先级、`all`/`selected`/`hosts` 范围、轮次创建即持久化与逐项落库、取消部分结果、失败与未完成重试、冻结参数沿用、已删除站点重试、轮次列表筛选分页与详情、删除站点保留快照、启动中断恢复、30 天清理与浏览器 UA/请求头断言；新增 `--flag=value`/长路径、通配控制口校验、相对 `-f` 与控制端口排除、Linux IPv6 回环过滤、发现分组多实例与 listener 断言、发现/测试 `checked_at` 带时区校验、Windows 监听表 IPv4/IPv6 解析、原生失败回退 PowerShell、默认不验证按可用返回、verify=True 全部并发与端点参数断言，保留既有判定矩阵与代理发现回归 |
| `tests/test_webui_api_paths.py` | 行为 | AC-14 | 同步新增/变更 `/api/v1` 路由路径检查（含 `POST /site-probes/runs/{run_id}/retry`）；不改弱现有断言 |
| `tests/test_zone_directory.py` | 测试基础设施（并发时序稳定） | 非功能，AC-14 全量门禁稳定性 | 新增 `_SignalingLock` 仅让既有同步用例等待后台任务真正排队取锁后再释放慢回源，不弱化断言、不改生产代码；修复全量并行下 `test_directory_sync_adopts_single_account_fresh_snapshot` 偶发 `'failed' != 'done'` |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为 | AC-01..AC-13, AC-16, AC-17, AC-19..AC-22 | 按方案 A 页面结构重写站点清单/详情覆盖/设置/出口配置/正常轮次与暂停站点/取消与刷新恢复/轮次记录/详情导出/重试/已中断轮次/390 卡片与响应式覆盖；补充行操作、候选添加、保存按钮图标与操作按钮不截断断言，发现结果两级下拉分组/切换/已添加/单端口禁用/390 面板无横滚断言，快捷按钮已移除、刷新需重新点击提示、发现/测试上次时间与相对时长断言，以及直连折叠/手动展开收起/代理模式自动展开/保存直连收起、默认未验证摘要与开启 DoH 验证摘要断言 |
| `webui/frontend/tests/browser_accept_lib/suites/link.py` | 新增覆盖 | AC-04, AC-13 | 新增域名管理页“发送到拨测”三种动作、预览、单次出口、来源标签与不建立持续同步验收 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为（夹具扩展） | AC-01..AC-11, AC-17, AC-20, AC-22 | 扩展拨测站点来源/覆盖字段、设置/代理/轮次列表与详情/重试/已中断轮次/三种发送动作的 mock 响应与状态；发现夹具按 `verify_connectivity` 动态返回：默认未验证（discovered=4、skipped=0、verified=false、耗时 3ms）或验证开启（discovered=6、skipped=2、verified=true、耗时 42ms），均与当次 `checked_at` 一致，测试响应同样返回 `checked_at`；既有响应语义与首屏数据保持兼容 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py`、`suites/responsive.py` | 未修改回归 | AC-13, AC-14 | 未修改且全量通过；不改变既有断言 |
| skills 真源 `network-access/tests/{test_inspect_mihomo,test_probe_local_proxies}.py` | 行为 | AC-18（skill 侧） | 新增通配控制口归一与 Windows tcpv6 监听枚举用例；31/31、8/8 通过；已随提交 `2044f05` 推送 |
| skills 真源 `frontend-qa/SKILL.md`、`frontend-qa/references/definition-of-done.md`、`ai-verified-delivery/SKILL.md`、`references/verify-and-templates.md` | 规范补充 | AC-19, AC-20（交付与验收习惯） | 交付简报要求从刷新后默认页写逐动作路径、强调按需触发/刷新后需重新触发；UI 完成清单新增数据时效（上次拉取/扫描/测试时间与相对时长）检查；已随提交 `f2705d8` 推送 origin/github/gitee |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - 本轮（反馈优化五）：`uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_webui_api_paths` → 68 tests OK（退出码 0）；`ProxyDiscoveryTest` 新用例（IPv4/IPv6 监听表解析、PowerShell 回退、默认按可用返回、`verify=True` 全部并发）OK；ruff / pyright 0 errors。
  - 本轮：`npm --prefix webui/frontend run build` → 入口 325.75 kB（gzip 99.08 kB），`SiteProbesPage` 102.21 kB（gzip 25.78 kB）；`browser_accept.py --only probe --jobs 1` → `BROWSER PASS`（18.21s）。
  - 本轮：`tools/verify.ps1`（默认并行，日志 `verify_full17.log`）→ 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest 344 tests OK、ruff、pyright（0 errors）、frontend-build、api-smoke、live-service（端口 8600 最新、112 个 METHOD/path、SPA 首页正常）、visual-accept（probe 17.68s、link 6.60s、zones 29.36s、responsive 14.76s 等 11 组全部 PASS）、whitespace-tracked。
  - 本轮真实实例：`serve-webui.ps1 -RestartAll` 按原绑定 `127.0.0.1`、端口 `8600`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv` 与免口令模式重启（PID 30132），`-Status -RequireFresh` 退出码 0。`GET /api/v1/site-probes/proxy/discover?doh_provider=cloudflare` 默认返回 200（http≈39ms、api_elapsed=18ms、discovered=12、returned=12、skipped=0、verified=false，分组 Clash Verge 9 / xray.exe 2 / Clash Verge 客户端 1，含 `checked_at`）；`verify_connectivity=true` 返回 200（http≈4.1s、verified=true、skipped 随上游网络波动，响应不含 secret/路径/凭据）。真实 Edge 标签页（asset `SiteProbesPage-CBTwNYKX.js`）实测：代理模式下区块自动展开且验证开关默认关闭；默认发现 36ms 显示“发现 12 个本机候选（未验证可用性，按可用处理）”；勾选后重新发现 4197ms 显示“已检查 12 个候选端口，跳过 9 个不可用或非 HTTP 端口”（当次上游波动）。临时把默认出口切到直连并保存后代理池折叠为摘要（已保存 2 个代理，1 启用）并截图，随后恢复原 `egress_mode=proxy` 与 2 个代理（1 启用）且调度保持关闭；截图 `C:\Users\Administrator\AppData\Local\Temp\opencode\user_view_check\browse_real_user_egress_collapsed.png`、`browse_real_user_egress_unverified.png`、`browse_real_user_egress_verified.png`。
  - 此前轮次：`uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_webui_api_paths tests.test_db_migrate` → 69 tests OK（退出码 0）；`ProxyDiscoveryTest` 7 用例 OK；ruff 通过。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS 325.75 kB（gzip 99.07 kB），预算 450 kB / gzip 140 kB；`SiteProbesPage` 99.66 kB（gzip 25.02 kB），`ZonesPage` 269.26 kB（gzip 61.63 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe --jobs 1`（带截图）→ `BROWSER PASS`（17.99s）；全量 `tools/verify.ps1`（默认并行，日志 `verify_full16.log`）→ 9/9 PASS，`VERIFY PASS`，退出码 0：backend-unittest（22 个测试文件、340 tests OK）、backend-compile、backend-ruff、backend-pyright（0 errors）、frontend-build（入口 325.75 kB / gzip 99.07 kB，`SiteProbesPage` 99.66 kB）、api-smoke、live-service（端口 8600 最新；运行实例路由一致 112 个 METHOD/path；SPA 首页正常）、visual-accept（email、removal、export、core、responsive、directory、auth、settings、link、probe 17.96s、zones 29.15s 全部 PASS）、whitespace-tracked。
  - 验证说明：`tests/test_zone_directory.py` 的 `_SignalingLock` 已修复同步采用用例的释放时机竞态；此前全量并行下另有既有取消用例偶发 409，单独与最终全量均通过，未改该用例。最终版本默认并行全量一次通过；最新聚焦 69 tests OK。
  - 真实实例：`serve-webui.ps1 -RestartAll` 按原绑定 `127.0.0.1`、端口 `8600`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv` 与免口令模式重启（最终 PID 20868）；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 退出码 0。`GET /api/v1/site-probes/proxy/discover` 返回 200 且包含 `checked_at`（示例 `2026-12-27T12:47:40.412+00:00`）；响应不含 secret/本机路径/凭据。通过 browse 控制的真实 Edge 标签页（`http://127.0.0.1:8600/probes` → 出口配置 → 发现本机代理，资产 `SiteProbesPage-D1TPnFen.js`）只读确认：页面无 `.site-probe-proxy-presets` 且无 `mihomo 7890`/`v2rayN HTTP 10809` 按钮；说明区显示“点击后才显示本次结果，不保存且刷新页面后需重新点击扫描”；发现摘要显示“上次扫描：1 分钟前（12/27 20:46）”（停留期间相对时长刷新）；截图 `C:\Users\Administrator\AppData\Local\Temp\opencode\user_view_check\browse_real_user_egress_updated.png`。
  - 参考仓库与本地 skill 修补：核对 `ai-ecom-crawler` 的 `proxy/discovery.py`、`models.py`、`health.py` 与 `docs/124`、`docs/132` 后，修改 `network-access` 真源（`inspect_mihomo.py` 控制口通配归一、`probe_local_proxies.py` Windows TCPv6 监听枚举、`references/proxy-registry.md` 与 `references/mihomo-inspection.md` 补内核/GUI 区分、监听器绑定、参数解析与控制口说明、对应单测）；`test_inspect_mihomo.py` 31/31、`test_probe_local_proxies.py` 8/8、`check-skills.py --no-harness --strict` 与 `check-links.py` 通过；已随 `2044f05` 提交推送。最新交付说明与数据时效规则补丁在 `frontend-qa`、`ai-verified-delivery` 真源，已随提交 `f2705d8` 推送 origin/github/gitee。
- 未运行项与原因：未执行真实外网站点拨测与完整 DoH 可用性验证（按项目边界不向真实站点发起未授权探测；发现探针仅针对本机代理完成 DoH 连通性验证）；未在 Linux 实机验证 systemd 守护与 IPv6 扫描；未向真实 Cloudflare 账号提交任何写入；触屏硬件、读屏软件与 Firefox/Safari 未实测。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新规格；相对旧实现的行为变更包括站点来源与单站覆盖、`source`/覆盖字段校验、`selected` 包含暂停站点、`hosts` 一次性轮次、轮次创建即持久化与逐项落库、终态/中断轮次跨重启详情与重试、服务重启不再返回 `404` 失效而是 `interrupted`、删除站点保留轮次与运行项快照、导出文件名改为 `site_probe_latest_<时间戳>.csv` / `site_probe_run_<run_id>_*` 并统一公式注入防护、“拨测设置”不再含代理、域名页“发送到拨测”提供三种动作；本规格新增 AC-15/AC-16（UA 与图标）、AC-17（两级下拉）、AC-18（本地发现解析加固）、AC-19（移除重复快捷按钮并按需发现提示）、AC-20（发现/测试时间与相对时长）、AC-21（出口配置直连折叠/展开收起）、AC-22（发现默认不验证与可开关 DoH 验证）与 AC-23（Windows 原生枚举速度与回退），相关文档、契约与浏览器验收已同步并全量重跑。
- 反向检查：逐项核对变更文件——后端（`webui/backend/site_probes/{contracts,egress,manager,runner,store,task,discovery}.py`、`webui/backend/site_probes/checker.py`、`webui/backend/db.py`、`webui/backend/routers/site_probes.py`）→ AC-02..AC-12、AC-15、AC-17、AC-18、AC-20..AC-23；测试（`tests/test_site_probes.py`、`tests/test_webui_api_paths.py`、`tests/test_zone_directory.py`、`webui/frontend/tests/browser_accept_lib/{fixtures.py,suites/probe.py,suites/link.py}`）→ AC-01..AC-23；前端（`webui/frontend/src/pages/{SiteProbesPage.tsx,ZonesPage.tsx}`、`components/{SiteProbeDialogs.tsx,AddToProbesDialog.tsx}`、`components/site-probes/{SiteProbeSiteDetailDialog,SiteProbeRunDetailDialog,SiteProbeRunsPanel,SiteProbeEgressPanel}.tsx`、`api/hooks/siteProbes.ts`、`shared/{csv.ts,siteProbes.ts}`、`types/api.ts`、`styles/site-probes.css`）→ AC-01..AC-13、AC-16、AC-17、AC-19..AC-22；文档（`webui/specs/site-probe-redesign.md`、`webui/SITE_PROBE_DESIGN.md`、`webui/API_CONTRACT.md`、`webui/DECISIONS.md`、`webui/FEATURES.md`、`webui/USAGE.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/TABLE_DESIGN.md`、`webui/DEPLOY.md`、`webui/CROSS_ACCOUNT_DESIGN.md`、`webui/ZONE_LIST_SELECTION_DESIGN.md`、`webui/ZONES_BULK_TOOLS_DESIGN.md`、`webui/frontend/README.md`）→ AC-14；新增原型/需求材料 `webui/frontend/prototype/site-probes-v2/` 作为设计依据；本地 `network-access` skill 的 references/scripts/tests 修补 → AC-18 参考核对（已提交 `2044f05`）；交付说明与数据时效规则补丁在 `frontend-qa`/`ai-verified-delivery` 真源（已随 `f2705d8` 推送）；既有未跟踪文件 `webui/frontend/prototype/site-probes-redesign.html` 未改动。
