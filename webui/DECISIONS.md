# 决策记录（WebUI 单一前端重建）

> 当前项目定位与最新取代关系见文末“2026-12-20 项目定位对齐独立仓库与持续重构原则”；历史条目保留当时背景。

- 日期：2026-10-07；决定：FastAPI + 单文件原生前端（当时为 `webui/v1/dist/index.html`，v1 已于 2026-11-16 移除），后端 `/api/v1` 为主 + `/api` 兼容。
- 为什么：仅自己本机用，浏览器打开最快；当时 v1 无 Node 重依赖，`npm run build` 仅复制；复用引擎 `SPEED_PRESETS`/校验/失败清单，不由前端算。v2 已改用 Vite + React，需 Node 构建。
- 放弃了：Vite+React（v1 阶段放弃，后于 v2 重启并采用）、Tauri 桌面壳（要窗口托盘才需要）、双前端（历史主败因）。
- 假设：Python 3.10+ 且愿装 fastapi/uvicorn（当前依赖要求，见 `DEPLOY.md`）；契约沿用 WEBUI_LESSONS 第一节；无需对外监听。

## 最新 skill 落地（2026-10-08，复用口径：直觉层冻结，功能层自定义）

- 复用项：工具栏九层骨架（搜索＋筛选草稿应用＋显示＋导入＋导出＋新增 primary 最右）、计数条、复选列、排序与 `aria-sort`（原三态，2026-11-16 改为两态，见文末）、代理与 TTL 与备注与详情与警告列、短名显示、列宽调节（热区＋键盘步长＋还原＋持久）与显示区重置、行内展开与新增卡共用同一表单同一校验、悬浮批量条与删除撤销、导入预检门、窄屏卡片。功能接线（列定义、字段、导航项、校验函数体）按本机运维业务重写，对接真实接口。
- 有意未做（非目标，配套元素不留半套）：
  - 配额上限数：无配额查询接口，计数条如实显示条数，不虚构上限。
  - 记录编辑草稿持久化：编辑仅实例内，符合表单规范；操作页新建类表单已持久化草稿。

## 2026-11-15 草稿与正式施工的边界

- 决定：设计草稿只用于确认布局、信息架构与交互方向，不作实现目标；正式实现按 `admin-console-design` 的完整状态模型与验收底线补齐。
- 为什么：`drafts/draft-b.html` 只有顶栏折叠按钮和静态页脚，v2 按草稿落地时漏掉 fable 外壳的 Rail 悬停/键盘临时展开、页脚收起/展开、Esc、`[` 快捷键与覆盖式槽宽不变；这些项在 v1 的 `TASKS.md` 已有记录，重写时没有回查。
- 后果：施工前列 skill 对照清单，草稿未覆盖的条目默认纳入；验收补测悬停/焦点 peek、Esc、页脚按钮、主内容几何不变与快捷键，只测草稿画出的按钮不算完成。

## 2026-11-16 记录表列宽与排序缓存

- 决定：记录表按总量分档。首次请求 50 条：`total <= 50` 直接本地；`51–500` 再用 `all=true` 取一次全量；`>500` 保持服务端分页。补齐 sonnet 式列宽调节；排序改为三态（2026-11-16 晚改两态，见下一条）。编辑/批量改内容成功后直接更新前端缓存；批量删除本地移除并在服务端分页模式下后台刷新当前页。
- 为什么：用户实际 zone 通常不超过 10 条，分页下每次排序都请求后端不符合参考稿的即时体验；但直接对所有 zone 全量加载又会让大 zone 首包和内存变大。按总量分档兼顾两种规模。
- 范围：后端保留服务端分页与排序接口供大 zone/导出使用，并加 30 秒记录缓存减少切换域名/刷新的重复 Cloudflare 请求；`POST /api/v1/records/refresh` 供“刷新”按钮显式绕过。导入因响应不带完整记录，成功后后台重拉一次。
- 后果：阈值固定为 500，超过后排序/筛选/翻页仍会请求后端（缓存命中后通常很快）；外部在 Cloudflare 控制台改记录后，需等缓存过期或点刷新才可见。

## 2026-11-16 跨账号查找改为后台扫描

- 决定：v2 的跨账号查找使用 `POST /api/v1/find/scans` 创建内存扫描，`GET /api/v1/find/scans/{id}` 轮询进度，`POST /api/v1/find/scans/{id}/cancel` 取消；v2 默认 `stop_on_first=true`（命中一个账号即停止），可切换“扫描全部账号”；旧 `GET /api/v1/find?domain=` 保留同步兼容，并保持扫描全部账号。
- 为什么：59 个账号串行扫描实测 78.6 秒，页面只有按钮转圈，用户会把等待误判为无结果；原实现只查 `status=active`，pending/moved 会被误报为不存在；命中后同步拉取全部 DNS 记录又放大延迟。多数查找只需要确认“在哪个账号”，命中即停更符合实际使用。
- 范围：扫描只按 zone 名查询一次，不拉 DNS 记录，不按 active 过滤；每账号记录 hit/miss/error；命中即停或取消时，剩余账号标记为“未检查”，不混入“未找到”或“失败”；界面显示已检查数、未检查数、当前账号、命中/未找到/失败与结构化扫描记录；扫描不写入任务历史。
- 继续查询：命中即停或取消后，页面提供“继续查询剩余 N 个账号”，在原扫描上继续检查未检查账号；继续阶段使用原扫描速度且不再提前停止，结果、未找到与失败计数累加，全部检查完后 `complete=true`。
- 后果：扫描结果在内存中保留最近 20 个，服务重启后丢失；命中即停只保证“至少一个命中”，不保证全局唯一或全部账号；需要完整结果时可继续查询或取消勾选再扫；旧同步接口仅作兼容；任务日志结构化另做。

## 2026-11-16 任务日志改为结构化时间线

- 决定：Job 追加日志时同时记录时间戳；`/api/v1/jobs/{id}/logs` 返回原始 `logs` 与结构化 `events`；前端主视图显示执行时间线，原始 CLI 文本折叠在“原始日志（排障用）”。
- 为什么：原实现把引擎 CLI 的 `====` 分隔线、`key=value`、`[DRY-...]` 原样塞进 `<pre>`，不像 Web 界面；错误与账号汇总也难以扫读。
- 范围：解析已知前缀（INFO/WARN/ERR/DRY/FOUND/MISS/CHECK/ACCOUNT-*/VERDICT 等），参数行并入“任务开始”，缩进行并入上一条详情；未识别噪声只保留在原始日志，不进入时间线。
- 后果：解析器是展示层适配，不改变引擎输出；新增日志前缀需要补映射；原始日志仍保留用于排障与下载。

## 2026-11-16 邮箱转发先验证再启用

- 决定：Cloudflare Email Routing 按“先添加并验证目标地址、再启用路由并设置 catch-all”实现；目标地址按账号共享，验证一次可复用到同账号其他域名。
- 为什么：目标地址验证是异步邮件步骤；未验证就切 MX，catch-all 不会生效，来信会被 Cloudflare 拒绝（Address does not exist），已有邮箱可能中断。
- 范围：WebUI 只配置 catch-all；按前缀的 routing rule、重发验证邮件、删除目标地址仍在 Cloudflare 控制台。provision 表单在目标邮箱未验证时给出中断风险提示，本轮不调整引擎既有执行顺序。
- 后果：新增 `/api/v1/email-routing/addresses`、`status`、`complete` 契约与目标地址状态面板；真实账号首次使用需 API Token 具备 Email Routing Addresses / Rules / Settings 权限，并先在目标邮箱完成验证。

## 2026-11-16 邮箱转发面板按账号级/域名级双列分层

- 决定：`EmailRoutingPanel` 采用 A2 双列工作台。左列账号级目标地址库负责账号选择、地址列表、验证状态与添加；右列域名级启用只负责域名、目标、状态和完成配置。已验证地址默认选中，待验证地址折叠在“账号内待验证地址”里；风险确认与高级详情按需展开。
- 为什么：目标地址是账号级资源，验证一次可复用于同账号任意域名；把它和域名级启用混在同一表单，会让用户误以为每个域名都要重新输入和验证。双列把“先选/验证地址，再启用域名”的依赖关系直接画出来，也避免状态区一次暴露全部技术字段。
- 范围：只改邮箱转发面板；`ProvisionPanel` 与 `Inspector` 的目标邮箱字段保持原样，后续再评估是否统一到账号级已验证地址选择器。1024px 及以下双列堆叠；待验证地址被选中时自动展开；API 契约不变。
- 后果：完成配置前必须先有已验证目标地址；切换账号会清空域名与目标选择；已有 catch-all 或非 Cloudflare MX 时仍走内联二次确认。A1 单列草稿保留在 `drafts/email-routing/draft-a.html` 供回退。
- 后续：Provision 与 Inspector 的目标选择已在下条“邮箱转发未验证不再预切换 MX”中统一。

## 2026-11-16 邮箱转发未验证不再预切换 MX

- 决定：`configure_email_routing` 在目标邮箱未验证时只确保目标地址存在并返回 `pending_verification`，不读取所需记录、不写 DNS、不启用路由；`ProvisionPanel` 与 Inspector 的邮箱目标只列账号内已验证地址，缺少已验证目标时阻断预览/执行。
- 为什么：旧顺序会先补 MX/启用路由，再因未验证而不设 catch-all；期间来信可能被拒。目标验证是外部异步步骤，未确认前不能切换生产收信。
- 范围：CLI `--provision`、WebUI 任务与 API 共用同一引擎方法，因此一并生效；已有已验证目标的行为不变。`ProvisionPanel` 关闭邮箱步骤后仍可执行其他步骤；Inspector 留空目标即跳过邮箱步骤。
- 后果：未验证目标不再产生任何 zone 级邮箱改动；此前依赖“先切 MX 再等验证”的流程需要改为先验证再执行。取代“2026-11-16 邮箱转发先验证再启用”中“本轮不调整引擎执行顺序”的结论。

## 2026-11-16 出口代理保存列表与开关分离

- 决定：新增 `GET/PUT /api/v1/proxy`，顶栏代理徽标与侧栏页脚打开设置弹窗；当前进程保存代理列表，总开关控制是否启用，每条代理另有单项开关。点“保存配置”按总开关与单项开关重建内存代理池。
- 为什么：本机直连 Cloudflare 有时偏慢；只靠启动参数要停服重启。用户还需要保留多个代理、只启用其中几个，并能在不删除配置的情况下整体停用，因此不能把“保存”等同于“启用”。
- 范围：代理 URL 仅支持 HTTP/HTTPS；`GET` 返回脱敏地址与稳定 id，已有条目只传 id 即可切换开关，服务端保留原凭据；新增条目必须带 url。总开关关闭时仍保存列表但不建代理池；空列表表示清空。审计只记总数、启用数与模式，不记 URL 与凭据。进行中的任务仍持有原代理池，保存后新发起的请求才生效。
- 后果：配置只驻内存，重启 WebUI 后回到启动参数或直连；`serve-webui.ps1 -Restart` 也不会保存页面内设置。启动参数会作为初始列表（全部启用、总开关开），页面可继续增删或关闭。需要固定代理时仍用 `-Proxy` / `-ProxyFile`。

## 2026-11-16 记录表排序列头改两态

- 决定：v2 记录表表头排序改为两态——点新列从升序开始，再点同列在升序/降序间切换，不再点回“未排序”；回到 Cloudflare 返回顺序用工具栏“重置排序”（排序激活时出现），窄屏用工具栏“排序”下拉里的“默认顺序”。
- 为什么：三态（升 → 降 → 无）从降序切回升序要点两下，第三次点击静默取消排序用户也料不到；单人运维场景“点一下换方向”比“保留还原能力”更常用。参考 skill 允许按产品采用两态，故不算违约。
- 范围：只改 v2；≤1023px 卡片视图此前没有任何排序入口，本次在工具栏补“排序”下拉（桌面隐藏，避免与表头重复）；`aria-sort` 语义不变，未排序仍为 `none`。
- 后果：验收脚本断言从“第三次点击回到未排序”改为“第三次切回升序 + 重置排序回 none”，并新增 768 卡片视图排序断言；`clearFilters` 仍只清搜索/类型/代理，清排序走“重置排序”或下拉默认项。

## 2026-11-16 新增记录弹窗直接写入

- 决定：v2 的“新增记录”弹窗直接 `POST /api/v1/records`，成功后关闭弹窗并刷新当前记录范围；不再先生成 `dry_run` 预览任务再跳到抽屉执行。预览路径保留在右侧批量抽屉的“添加域名或记录”，与命令行 dry-run 同源。
- 为什么：Cloudflare 官方控制台就是表单直写；单条新增还要经过“预览 → 切抽屉 → 执行”，多两步，也容易找不到刚填的参数。逐条预览的实际价值在批量与命令行场景。
- 范围：弹窗补齐备注与 MX 优先级字段，校验与编辑弹窗一致；后端契约不变（`POST /api/v1/records` 已存在，导入也复用它）；打开新增弹窗不再顺带打开批量抽屉。
- 后果：单条新增成功后按当前范围后台重拉一次（接口不返回新记录 id，无法就地插入缓存）；需要先看再写或一次加多条时仍走批量抽屉。

## 2026-11-16 移除 v1 旧前端

- 决定：删除 `webui/v1/`（源码、构建产物、验收脚本与设计稿）；`start_web_ui.py` 只托管 `webui/v2/dist`；`serve-webui.ps1` 移除 `-V1`/`-V2`，只保留 v2 入口。
- 为什么：v2 已覆盖全部功能并稳定使用，v1 仅作回退；保留两套前端会让交互对齐、构建与验收继续产生双份成本。
- 范围：同步更新 `ReadMe.md`、`webui/README.md`、`USAGE.md`、`REDESIGN.md`、`v2/README.md`、`tools/verify.ps1` 与 `.gitignore`；`/api/v1` 是后端接口版本，不受本次删除影响。
- 后果：`--v1`、`--frontend-v1`、`-V1`、`-V2` 不再可用；如需旧四页界面，只能从 Git 历史取回对应提交。

## 2026-11-16 固定 WebUI 依赖与部署入口

- 决定：运行时依赖写入 `webui/requirements.txt`（直接依赖固定版本），验证依赖写入 `webui/requirements-dev.txt`；Node 版本写入 `webui/v2/package.json` 的 `engines`；首次部署、升级、回滚与排障集中到 `webui/DEPLOY.md`。
- 为什么：此前只有零散的 `pip install requests` 与 fastapi/uvicorn 提示，干净环境无法一次装齐；`webui/v2/dist/` 被 Git 忽略，但文档没有明确“必须先构建”；Python 3.9 的旧说法也与当前 fastapi/uvicorn 要求不符。
- 后果：升级 Python 或前端依赖时需同步更新 requirements 与部署文档；部署统一使用 `npm ci` 按锁文件安装，`npm install` 只用于有意升级依赖。

## 2026-12-14 域名管理独立为账号级建域入口

- 决定：新增 `/zones` 域名管理页与侧栏入口（带当前账号域名数徽标）；建 zone 走独立接口 `POST /api/v1/zones/batch`，目标账号 + 批量域名，直接创建、默认跳过已存在；接口返回每个域名的 zone id、状态与 nameservers，页面支持复制与 CSV 导出。原“添加域名或记录”保留为批量预览入口，但记录默认值改为空、范围提示区分“新建 zone”与“当前域名记录”，执行完成后失效 zone 缓存。
- 为什么：原入口在右侧批量抽屉，必须先选一个已有域名；账号没有任何域名时无法进入。默认记录 `www:A:198.51.100.10` 会在只填新域名时顺带创建无关记录；创建后不展示 Cloudflare 分配的 nameservers，域名列表缓存也不失效，新域名看不到。把“只建 zone”做成账号级操作，才能服务“把一批域名加入指定账号、稍后改 NS”的实际流程。
- 范围：只创建 zone，不写 DNS 记录、不修改注册商 NS、不建站、不配置 SSL/邮箱/安全/加速；单次最多 50 个，客户端超时 300 秒；查重只看目标账号，域名在其他账号时会由 Cloudflare 报错；已存在默认跳过，可取消勾选改为失败；结果写审计，创建成功后失效后端 zone 缓存。`GET /api/v1/zones` 增加 `name_servers` 字段。
- 放弃：复用现有 `add` 任务走预览→执行（用户明确选择直接创建；单对象直写与新增记录的策略一致）；给引擎副本新增批量方法（引擎保持逐字副本，WebUI 在服务层循环现有 `create_zone`）。
- 后果：批量建 zone 是同步请求，没有任务页的进度/取消；超过 50 个需分批。真实账号建域尚未验收，当前通过后端契约测试、浏览器 mock 与页面走查；首次真实使用先用测试域名核对 nameservers 与注册商流程。本条中的同步建域接口形态与“引擎保持逐字副本”定位已被下方“2026-12-20 批量建域改为后台任务与契约先行”取代：`POST /api/v1/zones/batch` 仅保留为兼容入口，前端改用 `batch-tasks` 后台任务，遗留引擎按本仓库自有模块维护。

## 2026-12-14 域名列表改为按需加载，侧栏域名改为二级菜单

- 决定：默认不读取当前账号的域名列表，也不自动选中第一个域名；工作台在未选域名时显示“未选择域名”，由用户从顶栏域名选择器或域名管理页选择。侧栏原来的“域名管理”单项改为默认折叠的“域名”二级菜单，含“添加域名”和“域名管理”；“添加域名”直接打开全局建域弹窗，不要求先加载已有域名。
- 为什么：要执行的操作不一定依赖账号内已有域名，典型场景是往指定账号批量加新域名；启动时按账号拉取全部 zone 会为这个场景产生不必要的 Cloudflare 请求和等待。原来的侧栏单项也把“添加”和“管理”混在一个入口里，添加新域名还得先进入列表页。
- 范围：域名列表只在打开顶栏域名选择器、进入 `/zones`、邮箱转发面板时读取；建域弹窗由 App 统一渲染，侧栏、工作台空态与域名管理页共用；侧栏域名数徽标只在列表已加载时显示。`useZones` 增加 `enabled` 参数，ZonesPage 与 EmailRoutingPanel 仍按需启用。建域、删域、provision 执行后仍失效 zone 缓存。
- 后果：首次打开工作台不再自动展示某个域名的记录，需要先选域名；已选域名只保留在当前页面会话，刷新后需重选。取代上一条中“侧栏域名管理入口带徽标”的单入口形态，不影响账号级建域接口与默认跳过已存在域名的策略。

## 2026-12-14 顶栏账号与域名选择器拆分，账号改为显式选择

- 决定：首次打开不自动选中配置里的第一个账号；顶栏原来的“账号 / 域名”双列切换器拆成两个独立选择器——账号选择器只负责账号，域名选择器只负责当前账号的域名。未选账号时点域名选择器会先打开账号选择器；选择账号会清空当前域名并重置域名列表的按需加载标记。
- 为什么：账号是操作范围的第一层，默认取第一个账号容易让用户在未确认归属时执行任务；账号与域名放在同一个双列弹层里，也会让“先选账号、再选域名”的依赖关系不明显。分开后，账号显式确认，域名列表只属于当前账号。
- 范围：账号选择器打开时不请求 zone；域名选择器打开时才按账号读取域名。账号菜单显示账号名与认证类型；域名菜单提供搜索、添加、管理和空账号提示。域名管理页仍保留页内账号下拉，便于在页面内切换；建域弹窗仍可独立选择目标账号；邮箱转发面板在无全局账号时也不再自动取第一个账号。
- 后果：刷新或直接打开页面后需要重新选择账号；`/zones` 直接打开且未选账号时先显示“先选择账号”，页内账号下拉可直接补选。浏览器验收改为分别打开账号/域名选择器，并断言只选账号不会请求域名列表。

## 2026-12-14 局域网访问补口令门禁与启动说明

- 决定：前端在任意 API 返回 401 时显示独立访问口令页；验证成功后把口令写入浏览器 `localStorage`（`cf_token`），刷新免输；口令失效或服务重启换口令后重新提示。后端继续用 `X-Auth-Token` 校验，`-Lan` 无口令仍拒绝绑定。`serve-webui.ps1` 增加 `-NoPassword`，用于 `-Restart -NoLan` 时清除旧口令；`-Lan` 与 `-NoPassword` 互斥。启动说明补齐局域网绑定、地址获取、防火墙放行、切回本机与 HTTP 安全边界。
- 为什么：此前 `-Lan` 虽能绑定 `0.0.0.0` 并要求口令，但前端没有口令输入界面，实测局域网页面只能拿到 401，账号与域名都加载不出来；排障文档却写“在页面输入口令”，与实际不符。没有门禁的局域网支持不可用。
- 范围：口令只存浏览器 `localStorage`，不写配置文件与日志；旧口令的迟到 401 不会清除用户刚输入的新口令；`-Status` 的进程命令行对 `--password` 脱敏。服务仍是 HTTP 明文，只用于可信局域网；防火墙不自动修改，文档给出管理员命令；访客网络、AP 隔离与公网暴露不在支持范围。
- 后果：局域网首次访问多一步口令输入；本机无口令模式不受影响。`-Restart -NoLan` 默认保留口令，需再加 `-NoPassword` 才恢复本机免口令。

## 2026-12-14 访问口令支持页面修改并持久化

- 决定：登录后顶栏增加“修改访问口令”入口。用户提交当前口令、新口令与确认后，后端校验当前令牌与当前口令，把新口令以 PBKDF2-HMAC-SHA256（60 万次迭代、随机盐）写入当前用户配置目录的 `cf_dashboard/auth.json`；写文件采用临时文件、`fsync` 与原子替换，失败时保留旧口令。写入成功后内存立即切换到新哈希，本浏览器把 `localStorage` 的 `cf_token` 更新为新口令，其他设备下一次请求返回 401。
- 启动口令来源：`-NoPassword`（停用并归档口令文件）→ 显式 `-Password`（临时覆盖）→ 口令文件 → `CF_WEB_PASSWORD` → 旧进程口令；对外绑定没有任何来源时拒绝启动。页面修改成功后，后续 `-Restart` 默认使用口令文件，进程命令行不再带明文口令。`-NoPassword` 把现有口令文件改名为 `.disabled-<时间戳>`，便于回退。
- 为什么：此前的口令只能通过启动参数或环境变量设置，没有页面修改入口；局域网联调只能用临时口令，交付说明也只能让用户重新执行启动命令。认证功能缺少“修改、持久化、失效旧会话、忘记口令恢复”这几步，逻辑不完整；把明文写进配置文件又不符合凭据保护要求。
- 替代方案：只改内存（重启回退，不完整）；明文口令文件（泄露面更大）；系统凭据库（Windows 可用 DPAPI/凭据管理器，但跨平台与无依赖启动成本更高，当前单用户局域网场景不需要）；先做命令行 `-ChangePassword`（可用，但用户仍要回终端，且口令继续走进程参数）。
- 范围：只做单用户访问口令，不引入多用户、角色、审计账号或公网 HTTPS；口令文件不写入仓库、日志或进程命令行，状态输出只显示来源与路径；`auth.json` 只存哈希，仍按敏感文件保护。密码最少 8 个字符，首尾空格忽略，新口令不能与当前口令相同。忘记口令时用 `-Password` 临时覆盖启动后立即修改，或删除/改名口令文件后重新设置；哈希不可反推。
- 后果：页面修改后其他设备需要重新输入新口令；`-Status` 会显示使用口令文件还是运行时参数；把 `%LOCALAPPDATA%` 下的 `auth.json` 复制到其他机器即可迁移同一口令（仍需文件权限保护）。服务仍是 HTTP 明文，只用于可信局域网，不能据此把 8600 暴露到公网。

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant A as POST /api/v1/auth/password
    participant D as 口令文件
    U->>F: 当前口令 + 新口令 + 确认
    F->>A: X-Auth-Token: 当前口令
    A->>A: 校验令牌、当前口令、长度与重复
    A->>D: 写临时文件 → fsync → 原子替换
    D-->>A: 新哈希生效
    A-->>F: 200
    F->>F: localStorage 写入新口令
    Note over F,D: 其他设备旧口令下一次请求返回 401
```

## 2026-12-14 前端入口体积改为路由懒加载

- 决定：`Workspace`、`ZonesPage`、`Advanced` 三个页面改为 `React.lazy` + `Suspense` 按路由加载；入口保留应用壳、认证、顶栏、侧栏与公共弹窗。新增 `webui/v2/scripts/check-bundle.mjs`，`npm run build` 末尾检查入口体积，预算 450 kB minified / 140 kB gzip，超限直接失败。
- 为什么：单入口构建达到 524.46 kB（gzip 152.82），触发 Vite 500 kB 警告；高级页、域名页与工作台的重组件都在首屏入口里，实际只有当前路由需要。按路由拆分后入口 384.91 kB（gzip 119.77），三个页面分别成为 71.02/8.49/59.45 kB 的按需 chunk，构建不再告警。
- 范围：不改后端与页面业务逻辑；路由首次访问时加载对应 chunk，`Suspense` 显示“正在加载页面…”。预算门禁按入口 minified 与 gzip 双指标检查，不调高 `chunkSizeWarningLimit` 静音；新增顶层依赖、路由或重面板后重跑构建，超限先拆首屏不需要的依赖或继续按需加载，再评估预算并记录理由。
- 后果：首屏多一次入口 + 当前路由 chunk 的请求，但入口传输量下降；切到未访问路由时会有短暂加载态。构建脚本现在会因入口超预算失败，CI 与 `tools/verify.ps1` 使用同一检查。

## 2026-12-20 跨账号查找命中增加详情弹窗

- 决定：跨账号查找命中行支持单击（或点域名按钮/键盘 Enter）在弹窗查看该域名的 Zone 信息与 DNS 记录；保留原有行内“打开工作台”按钮直接跳转工作台，弹窗底部也提供“打开工作台”。扫描命中结果补充 `nameservers`（沿用 `get_zone_by_name` 返回的 `name_servers`，缺省为空数组）；弹窗复用 `useRecordsBootstrap` 与工作台相同的记录分档加载与缓存，显示加载态、读取失败重试、空态，>500 条时只显示前 50 条并提示去工作台分页查看。
- 为什么：跨账号查找命中后常只想确认 zone 信息与解析记录，原有唯一操作“打开工作台”会离开查找页并丢失扫描进度上下文；在弹窗内只读查看更顺手。
- 范围：只改高级页“跨账号查找”与扫描命中响应（新增字段向后兼容）；不新增后端接口，不提供记录编辑/删除/批量操作；行内“打开工作台”跳转逻辑不变；记录表格复用 `.data-table`/`.data-table-wrap` 与记录列样式，新增弹窗布局与可点击域名/行样式。
- 后果：弹窗内 DNS 记录与工作台共享 `records-bootstrap` 缓存（30 秒 staleTime），可在弹窗内点“刷新”重新读取；超过 500 条记录不在弹窗内分页，需打开工作台；扫描命中弹窗中的状态与 nameservers 来自命中时的扫描结果。

## 2026-12-20 加载态与批量执行反馈统一

- 决定：统一域名列表与批量操作执行的加载展示。域名列表方面，顶栏账号/域名选择器、域名管理页与邮箱转发域名下拉在首次加载时显示骨架行/骨架卡片和读取中状态，加载中不展示 0 计数；刷新保留旧数据并显示刷新中，刷新失败保留上次结果并就地重试；打开域名选择器时同步声明请求，避免首帧闪出“该账号暂无域名”。批量操作方面，建 zone 弹窗在执行中显示执行面板（目标账号、已等待秒数、提交域名清单、不确定进度条，期间禁止关闭与重复提交）；批量改内容/删除增加忙态条与按钮 spinner；批量设代理在批量条按钮上显示“设置中…”并防重入；预览与任务使用真实任务进度、中文状态、骨架占位，提交执行/重跑/取消有按钮忙态并禁用。
- 为什么：原有加载反馈只有一行转圈文字或只变按钮文字，域名选择器加载中顶部显示 0、域名管理页先显示 0 个域名与 0/0 再整块跳成表格；建 zone 同步请求可能需要 1–2 分钟却只是整张表单置灰；预览运行中统计卡片显示误导性的 0；批量设代理和预览执行没有忙态，存在重复提交风险。
- 范围：只改前端加载与忙态展示，不改后端接口与任务模型；复用现有 `.skeleton-line`、`.progress-track`、`.status-pill`、`.button` 等原语与 `ZonesPage`/`ResourceSwitcher` 既有结构。无法获取逐项进度的批量建 zone 使用不确定进度条和真实已等待秒数，不虚构百分比；任务进度继续使用接口返回的进度值。
- 后果：`browser_accept.py` 通过挂起路由覆盖域名选择器/管理页加载、刷新保留旧数据、批量建域、批量设代理与预览执行忙态；后续新增列表或批量操作沿用同一加载状态样式与防重入模式。其中批量建 zone 的“不确定进度条”已被下条后台任务决策取代，改为真实进度与逐项状态。

## 2026-12-20 批量建域改为后台任务与契约先行

- 决定：批量建域改为后台异步任务。后端新增 [API_CONTRACT.md](API_CONTRACT.md) 与 [FEATURES.md](FEATURES.md)，按契约先行实现 `webui/backend/zone_batches/` 领域模块（请求/响应模型、遗留引擎网关、任务状态机、执行器、内存管理器）与 `/api/v1/zones/batch-tasks` 的创建、查询、取消、继续、重试接口；前端“添加域名”弹窗提交后进入执行/结果面板，按 1 秒轮询任务快照，参数可在弹窗内调整并保留上次选择。
- 为什么：旧同步 `POST /api/v1/zones/batch` 是单个长请求，批量域名最坏需要数分钟才返回，期间只有不确定进度条，看不到并发参数、当前处理项与限流退避，也不能取消、继续或只重试失败项；429 重试只留在日志里。批量操作需要真实进度与可恢复的执行过程。
- 范围：并发数 `workers` 1~20、请求间隔 `interval` 0~60 秒、最大重试 `max_retries` 0~10，默认 2 / 0.5 / 5；单批最多 50 个域名、同时执行 2 个批量任务、保留最近 20 个任务。逐项记录状态、耗时、错误分类与可重试标记，执行记录保留最近 400 条结构化事件；支持取消(不撤销已创建 zone)、继续未处理项、只重试可重试失败项，继续与重试前重新读取账号已有域名；每轮收敛写审计并失效 zone 缓存。任务与结果驻内存，前端用 `sessionStorage` 恢复任务标识，服务重启或任务淘汰返回 404 时保留最后快照并提示重新填写。旧 `POST /api/v1/zones/batch` 保持原契约作为兼容入口，前端不再调用。
- 项目定位：本仓库按独立项目维护，`cloudflare_dns_tool.py` 定位为仓库自有遗留引擎，不再要求与外部仓库逐字同步；移除同步脚本 `tools/sync-engine.ps1`。新能力经领域网关调用遗留引擎，路由只做鉴权、校验与响应映射；存量 `engine_adapter` 与旧服务层暂不改写。
- 后果：前端入口体积从 384.91 kB 增至 413.94 kB(gzip 119.77→126.15 kB)，仍在 450/140 预算内；新增 `tests/test_zone_batch_tasks.py` 覆盖任务生命周期、参数边界、限流回退、取消继续与重试前查重，浏览器验收用路由拦截覆盖执行中、限流退避、失败重试、取消继续、390 窄屏与刷新恢复/失效流程；真实账号建域尚未执行，首次使用仍应先用测试域名核对 nameservers 与注册商流程。遗留引擎与存量服务层的全面规范化留待后续按收益推进。

## 2026-12-20 工程基线规范化（第 1 波）

- 决定：按“存量维护与增量规范化”定位补齐工程基线：新增根目录 `AGENTS.md` 作为代理协作入口(项目档位、验证命令、文档入口、改动约束)，新增 `webui/BACKEND.md` 统一说明后端模块职责、依赖方向、状态归属、扩展步骤、测试入口与当前技术债的触发条件；根 `README.md` 的文档表作为唯一文档归属地图；Ruff 与 Pyright 配置收敛到 `pyproject.toml`，`tools/verify.ps1` 直接读取该配置。
- 为什么：上一阶段完成后，接口契约、决策与前后端说明已较完整，但缺少统一入口和文档主从关系；Ruff 规则写死在验证脚本参数里，Pyright 检查范围不显式；后端边界债务(旧服务使用 FastAPI 异常、直接访问遗留引擎内部、单文件引擎等)只散落在对话和决策中，缺少可复查的触发条件与处理方向。
- 范围：只改文档、代理入口与工具配置，不改运行时行为、API 契约或前端构建产物。`pyproject.toml` 保持原有 Ruff 检查项(`F401`、`F811`、`E9`)并声明 Python 3.10 目标版本，Pyright 保持只检查遗留引擎文件；`tools/verify.ps1` 步骤与验收范围不变。历史优化清单 `OPTIMIZE.md` 标注为历史记录，现行后端约束指向 `BACKEND.md`。
- 后果：后续新增后端能力先读 `AGENTS.md` 与 `BACKEND.md`，债务整改按 `BACKEND.md` 的债务表触发条件排期；本波不包含服务层去除 FastAPI `HTTPException` 依赖(仅清理服务层的框架异常依赖，FastAPI 继续作为唯一 HTTP 框架)、引擎访问收敛或 CI 引入(均已登记在 `BACKEND.md` 的技术债表，触发时再做)。

## 2026-12-20 服务层去除 HTTPException 依赖（第 2 波首切片）

- 决定：保留 FastAPI + Uvicorn + Pydantic 作为唯一 HTTP 框架；新增 `webui/backend/errors.py` 定义 `DomainError` 与 `InvalidInputError`、`NotFoundError`、`StateConflictError`。`services/accounts.py`、`services/jobs.py`、`services/zones.py` 改为抛出领域异常，不再导入 FastAPI 或直接抛 `HTTPException`；`app.py` 统一把领域异常映射为 `400/404/409`，把未转换的 `engine_adapter.EngineError` 映射为 `502`，响应仍为 `{"detail": "..."}`。
- 为什么：服务层承担业务规则与校验，不应知道 HTTP 框架类型；此前服务函数直接抛 `HTTPException`，导致独立调用、后台复用和测试都依赖 FastAPI 异常，框架边界不清。保留 FastAPI 不影响现有路由、鉴权与 OpenAPI 契约。
- 范围：只改异常表达与映射，不改 API 路径、状态码、错误文案、请求响应字段或前端调用；`routers/` 内与 HTTP 语义直接相关的 `HTTPException`(如任务不存在、导出路径越界等)保持不变。补充 `tests/test_webui_extra.py` 覆盖服务层领域异常类型、应用层映射与 `EngineError` 502；同时修正批量建域重试/继续测试对响应快照竞态的断言，并在 `API_CONTRACT.md` 明确响应可能是当前任意有效快照。
- 后果：服务层可在无 FastAPI 上下文中调用与测试；后续新增领域可沿用 `errors.py` 并在应用层统一映射，不再把 `HTTPException` 引入业务模块。`webui/BACKEND.md` 债务表移除该项；引擎访问收敛、遗留单文件引擎与 CI 仍在债务表按触发条件排期。

## 2026-12-20 收敛路由与服务的引擎访问（第 2 波切片 2）

- 决定：把路由、服务和启动入口对遗留引擎模块的直接访问收敛到 `engine_adapter` 的受控函数：新增 `engine_version`、`speed_presets`/`speed_preset`、`default_api_max_retries`、`zones_csv_fieldnames`、`failure_csv_fieldnames`、`retry_csv_fieldnames`、`main_domain_name`、`parse_add_record_spec`、`classify_failure`、`validate_proxy_url`、`sanitize_proxy_url`、`load_proxy_file`、`create_proxy_pool`；`build_updater` 增加 `always_rate_limit` 选项供批量建域保留自适应限速器。`routers/meta.py`、`routers/zones.py`、`services/jobs.py`、`services/find.py`、`services/proxy.py`、`services/zones.py`、`zone_batches/gateway.py` 与 `start_web_ui.py` 不再调用 `engine_adapter.engine()` 或 `get_engine()`，并移除未再使用的 `get_engine`。
- 为什么：路由和服务拿到引擎模块对象后可直接访问常量、类与内部函数，容易把新逻辑继续绑到遗留实现上；受控函数把访问面收敛到一处，名称表达业务含义并便于替换实现。批量建域此前在网关内重复构造限速器/updater，复用 `build_updater` 后减少一处构造差异。
- 范围：行为与 API 不变，速度档位/元信息/代理/域名规范化/CSV 列顺序/批量建域限速器行为由现有测试与新增检查回归。遗留 `jobs.py` 旧任务执行器(run_operation_job/_run_provision 与 log_print 全局替换)、`_safe_print` 包装与适配层内 `_request` 调用暂留，已更新为 `BACKEND.md` 债务表中的残留项，待修改任务执行器、日志/传输层或拆分引擎时处理。
- 后果：路由与 `services/` 不再直接接触引擎模块对象；后续新增能力只需在 `engine_adapter` 或领域网关补充受控函数并配测试。完整验证与常驻服务只读检查通过。

## 2026-12-20 显式日志与传输接口替换私有钩子（第 2 波切片 3）

- 决定：在遗留引擎 `CloudflareDNSUpdater` 增加公共方法 `api_request`(转发内部请求实现)、`set_output_listener`(替代对 `_safe_print` 的包装)与 `stop_requested`(替代 `_stop_event` 访问)；模块级新增 `add_log_listener`/`remove_log_listener`，`log_print` 向已注册监听器分发消息。`engine_adapter` 暴露日志监听注册函数并改用 `api_request`；`zone_batches/gateway.py` 改用 `set_output_listener`；`jobs.py` 不再替换模块级 `log_print`，改用显式监听器捕获任务日志，并把 provision 的停止判断改为 `stop_requested`；邮箱转发测试替身同步改用 `api_request`。
- 为什么：此前后端依赖 `_request`、`_safe_print`、`_stop_event` 和模块级 `log_print` 全局替换，属于对引擎内部实现和进程级全局状态的隐式耦合，重构或并发任务时容易失效；显式公共接口让日志监听与停止状态可发现、可测试、可替换。
- 范围：引擎对外行为、日志输出内容与任务日志分流语义不变，API 契约与前端不变。遗留 `jobs.py` 旧任务执行器仍直接使用引擎模块对象(`run_operation_job`/`_run_provision`)，作为 `BACKEND.md` 债务表唯一引擎访问残留项保留。新增测试覆盖显式日志监听与任务日志捕获、网关输出监听器委托。
- 后果：后端不再访问上述引擎私有成员或替换全局函数；后续拆引擎或替换日志/传输实现时按公共接口替换。完整验证与常驻服务只读检查通过。

## 2026-12-20 旧任务执行器收敛到受控引擎适配（第 2 波切片 4）

- 决定：在 `engine_adapter` 补充旧任务执行器所需受控入口：`default_api_retry_base_delay`/`default_api_retry_max_sleep`、`resume_filter_for_account`、`failure_rows_for_results`、`utc_now_iso`、`build_final_verdict`、`operation_stats`、`operation_result`、`batch_run_result`、`build_records_for_domain`、`zone_provision_options`、`provision_zone`；`build_updater` 增加可选 `retry_base_delay`/`retry_max_sleep`/`explicit_domains` 覆盖项。`jobs.py` 的 `run_operation_job` 与 `_run_provision` 改用这些受控函数，不再调用 `engine_adapter.engine()` 或持有引擎模块对象。
- 为什么：这是 `BACKEND.md` 引擎访问债务的最后一个入口；任务执行器此前直接读取引擎模块的类、常量和顶层函数，拆引擎或替换客户端时会牵动执行器。收敛后所有路由、服务、领域网关与任务执行器只依赖受控适配接口，`engine_adapter` 仍是唯一接触引擎模块布局的模块。
- 范围：行为、API 契约、日志输出、重试参数默认值、限速器创建条件、provision 预览/执行结果与任务状态判定不变；不改遗留引擎与前端。新增 `tests/test_jobs_runner.py` 覆盖适配 updater 选项透传、`run_operation_job` 成功/失败/provision 路径、重试默认值与后端模块无直接 `engine_adapter.engine` 访问守卫；`tools/verify.ps1` 纳入该测试。
- 后果：`engine_adapter` 成为唯一调用 `engine()` 的模块；后续拆出后端自有 Cloudflare 客户端时，先替换适配层实现并保持现有契约测试与执行器测试通过。`BACKEND.md` 债务表移除该项；单文件引擎拆分、旧同步接口兼容、CI 与前端包体预算仍按原触发条件保留。

## 2026-12-20 项目定位对齐独立仓库与持续重构原则

- 决定：项目按独立仓库的当前定位维护，`cloudflare_dns_tool.py` 统一视为仓库自有引擎模块，不再长期以“遗留引擎/外部同步副本/等待触发条件”为由保留过时结构。项目定位或用户意图变化时，先对齐当前目标并更新定位、文档与决策，再按稳定边界推进拆分、替换或删除；兼容只保留给有真实使用方和明确退出条件的路径。
- 为什么：项目已从 `scripts` 仓库独立拆分，但文档仍反复以遗留引擎、暂保留、按触发条件排期来框定自有代码，既让读者用户困惑，也会把历史前提当成拒绝重构的理由。项目定位和用户意图已经变化，指导文档应随当前立意调整，而不是过度保守维持遗留状态。
- 范围：统一更新 `AGENTS.md`、`README.md`、`CONTRIBUTING.md`、`SECURITY.md`、`WEBUI_LESSONS.md`、`webui/README.md`、`webui/API_CONTRACT.md`、`webui/BACKEND.md` 的定位、术语与债务表述；取代此前把 `cloudflare_dns_tool.py` 长期作为遗留例外、按原触发条件保留或“暂不改写”的定位。本次只对齐项目定位、文档与治理原则，不改变运行时行为与 API 契约，也不声称引擎拆分已经完成。
- 后果：后续改动按当前独立项目目标评估重构收益并主动推进引擎模块化，不再用“遗留/兼容”默认拒绝；历史记录中的旧定位保留为历史，但以本条及更新后的现行文档为准。

## 2026-12-20 移除兼容入口与 CLI（重构第 1 阶段）

- 决定：删除全部旧兼容入口：`GET /api/meta`、`GET /api/accounts`、同步 `POST /api/v1/zones/batch`、同步 `GET /api/v1/find`，以及对应服务函数、请求模型与测试；接口统一只保留 `/api/v1`。删除 `cloudflare_dns_tool.py` 的 CLI 入口：argparse 解析、各命令行模式、交互式账号选择、CLI 报表/退出结论与日志文件配置合计约 2500 行；引擎配置错误改为抛异常（`FileNotFoundError`/`ValueError`），由适配层统一转为 `EngineError`，不再使用 `sys.exit`。`build_final_verdict` 去掉 `failed_output`/`prog` 参数与 CLI 重跑命令提示，改为面向 Web 任务详情的重跑提示（同时消掉 `OPT-14` 的 CLI 文案残留）。
- 为什么：这些兼容入口在仓库内只剩测试与 `web_smoke.ps1` 使用，前端早已改用后台任务接口；CLI 占引擎约 30% 代码、无自动化测试，且把 CLI 文案与语义持续带回 Web。用户确认按独立 Web 工具定位维护，不保留没有真实使用方的兼容面。
- 范围：后端路由、服务、模型、`engine_adapter` 错误转换与 `start_web_ui.py` 代理文件错误处理；测试改为断言已删除路由返回 `404`；同步更新 `API_CONTRACT.md`、`BACKEND.md`、`README.md`、`webui/README.md`、`USAGE.md` 与 `tools/web_smoke.ps1`。不改变其余 `/api/v1` 行为与前端调用。
- 后果：外部调用方若仍使用旧兼容路径或 CLI 将失效；后续需要命令行时在新引擎包上重建薄 CLI。`tools/verify.ps1 -SkipVisual` 通过。

## 2026-12-20 引擎包拆分与后端领域模型收敛（重构第 2 阶段）

- 决定：把根目录 `cloudflare_dns_tool.py` 拆为仓库自有引擎包 `cf_engine/`，按职责分为 `constants`、`config`、`domain`、`log_bus`、`models`、`failures`、`backup`、`rate_limit`、`proxy`、`client`、`zones`、`dns`、`email_routing`、`batch_core`、`batch_update`、`batch_manage`、`batch_add`、`provision`、`updater` 与 `__init__` 公共导出；`CloudflareDNSUpdater` 由传输基类按 zone/DNS/邮箱/批量能力逐层继承组合。删除旧单文件与 `engine_adapter` 的 `importlib` 按路径加载、`engine()` 动态访问和 `sys.exit` 转换；`engine_adapter` 直接导入 `cf_engine` 公开 API，其他后端模块不得直接导入 `cf_engine`。把 `schemas.py`、`validate.py`、`common.py` 三个旧共享壳删除：请求/响应模型与记录校验归入 `services/records.py`、`services/proxy.py`、`services/find.py`、`services/email_routing.py`、`services/zones.py`、`services/accounts.py`、`jobs/contracts.py` 与路由局部模型，分页辅助归入 `pagination.py`；所有 `/api/v1` JSON 路由声明 `response_model`，并通过 OpenAPI 契约测试守卫。把 `jobs.py` 拆为 `jobs/` 领域包：`contracts` 模型与校验、`models` 任务状态与 CSV、`context` 线程日志上下文、`manager` 线程池与历史、`runner` 执行器；路由通过 `Job` 快照方法读取结果、失败与异常，不直接访问私有锁。
- 为什么：单文件引擎已超过五千行，CLI 删除后仍混合配置、传输、重试、领域操作与批量流程；按路径动态加载使类型检查与重构工具失效，也不利于直接测试新模块。共享 `schemas.py`/`validate.py`/`common.py` 把不同领域的请求、校验与分页混在一起，新领域只能继续堆进旧壳；`jobs.py` 混合任务模型、管理与执行器，路由还直接读写私有锁，边界不清。
- 范围：行为、API 路径、状态码、错误文案、日志文案、重试/限速/代理/provision 默认值保持不变（仅清理引擎内遗留 CLI 文案与快照工具标识为 `cf_engine`）；`start_web_ui.py` 代理文件错误处理、`serve-webui.ps1` 后端时间戳检测与 `tools/verify.ps1` 检查范围同步更新；`pyproject.toml` 的 Pyright 范围扩展到 `cf_engine/`、`webui/backend/` 与 `start_web_ui.py`。新增 `tests/test_cf_engine.py` 与 OpenAPI `response_model`/仅 `/api/v1` 契约测试，更新适配层 mock 与模块守卫；同步更新 `README.md`、`AGENTS.md`、`CONTRIBUTING.md`、`WEBUI_LESSONS.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/API_CONTRACT.md`、`webui/DEPLOY.md`、`webui/USAGE.md`。前端 `webui/v2` 重命名与结构拆分留待第 3 阶段。
- 后果：引擎按领域模块演进，新增 Cloudflare 能力放对应模块并只经适配层/网关暴露；后端路由与业务模块不再接触引擎模块对象，OpenAPI 响应结构可追踪；`BACKEND.md` 债务表移除单文件引擎项，补充记录路由 `/records` 编排后续下沉项。`tools/verify.ps1 -SkipVisual` 通过，后端单测与静态检查全部通过。

## 2026-12-20 前端目录与结构重构（重构第 3 阶段）

- 决定：把前端目录 `webui/v2/` 重命名为 `webui/frontend/`，包名改为 `cf-webui`，浏览器存储键 `cfv2-*` 改为 `cf-*`（认证事件改为 `cf:auth-required`），移除对旧 `cfv2-sidebar-rail` 键的回退读取。删除 `VITE_USE_MOCK` 开关与 `src/data/mock.ts`，所有前端 hook 只请求真实 `/api/v1`。把 `src/api/hooks.ts` 按领域拆到 `src/api/hooks/{shared,meta,accounts,zoneBatch,emailRouting,records,jobs,find,admin,index}.ts`；把 `src/types.ts` 与 `src/api/types.ts` 合并为 `src/types/{domain,api,index}.ts`，API 形状与页面模型分文件维护。拆分大文件：`App.tsx` 拆出 `app/{AppRoutes,AppOverlays,useRecordPage,preferences,constants}`；`Inspector.tsx` 拆出 `components/inspector/`；`EmailRoutingPanel.tsx` 拆出 `components/email-routing/`；`AddZonesDialog.tsx` 拆出 `components/add-zones/`；`Advanced.tsx` 拆出 `pages/advanced/`；`Workspace.tsx` 拆出 `pages/workspace/`；`styles.css` 按区域拆到 `src/styles/` 并由 `index.css` 按原顺序汇总。
- 为什么：`webui/v2` 与 `VITE_USE_MOCK` 是前端重建阶段的版本命名和开发期妥协，主线已只维护单一前端；内置 mock 分支与真实调用交织在 1700 行 hooks 中，既掩盖契约漂移又让新增接口需要在多处重复 mock 分支。`types.ts`/`api/types.ts` 两个入口并存，Inspector、邮箱转发、高级页、弹窗与样式集中在少数超大文件里，修改需要跨大段无关代码定位。
- 范围：行为、外观、路由、API 路径、查询缓存键与交互语义保持不变；仅改前端目录、包名、存储键与新会话默认偏好（旧 `cfv2-*` 偏好不回迁，需要重新选择主题/列宽/会话，进行中的建域任务因任务标识键变化不会跨升级恢复）。同步更新 `start_web_ui.py`、`serve-webui.ps1`、`tools/verify.ps1`、`.gitignore`、`tests/test_webui_api_paths.py`、`webui/frontend/tests/browser_accept.py`、根 README/AGENTS/CONTRIBUTING/WEBUI_LESSONS 与 webui 文档。`webui/DECISIONS.md`、`webui/TASKS.md`、`webui/REDESIGN.md` 等历史记录保留当时语境，不做追溯改写。
- 后果：前端源码按领域与页面分区，单文件职责更清晰；入口 JS 因移除 mock 从 413.94 kB 降到 368.10 kB（gzip 112.97 kB）；`webui/frontend` 成为唯一前端路径，后续新增 hook/类型/样式直接放入对应领域文件。顺带修复移动端展开侧栏时 `.sidebar.peek` 以更高特异性覆盖响应式 z-index、被遮罩拦截点击的问题（`responsive.css` 为展开态恢复 z-index 95）。样式拆分保持原有层叠顺序；构建、API 冒烟、后端单测与 Playwright 浏览器验收全量通过。
