## 域名邮箱设置与转发设置设计

本文定义在域名详情页与域名管理页直接管理 Cloudflare Email Routing 的界面与接口方案：补齐域名邮箱设置（启用 / 停用、子地址开关、状态与 DNS 信息）、转发设置（catch-all、按前缀的转发规则、账号目标邮箱默认值），并把账号注册邮箱作为默认转发目标。接口字段以 [API_CONTRACT.md](API_CONTRACT.md) 为准；域名详情容器沿用 [ZONE_DETAIL_DESIGN.md](ZONE_DETAIL_DESIGN.md) 的页面内右侧面板与记录区锁定规则；目标表展示沿用 [TABLE_DESIGN.md](TABLE_DESIGN.md)。

**状态**：VERIFIED（已实现并通过自动化验证与用户验收；真实 Cloudflare 账号写入未实测）。

### 目标与非目标

**目标**

- 在域名详情页动作栏提供“邮箱设置”，打开页面内右侧面板，直接管理当前域名的邮箱设置与转发设置，不再跳转高级页或 Cloudflare 控制台。
- 在域名管理页行操作提供“邮箱”入口，导航到域名详情页并自动展开邮箱设置面板，返回时恢复原列表视图。
- 在高级页“邮箱转发”与配置向导中同步新能力与默认目标：账号注册邮箱优先作为默认转发目标，已验证时免手动验证。
- 保持现有目标地址按账号共享的层级；域名级设置与转发规则仍作用于单个域名。

**非目标**

- 不在域名管理页做批量邮箱启用或批量规则配置任务。
- 不提供目标地址删除、重发验证邮件或直接修改验证状态（PATCH 标记 verified）；验证状态只以 Cloudflare 返回为准，重发与删除仍走控制台链接。
- 不管理 Worker 动作规则、Drop 规则或由 Wrangler 管理的规则；这类现有规则只读展示并说明去控制台维护。
- 不提供解锁 / 重锁 Cloudflare 管理的 DNS 记录；不提供 Email Sending（发信）、子域名 Email Routing 接入或活动日志。
- 不向真实 Cloudflare 账号提交写入验收。

### 已确认决策

| 决策项 | 结论 | 理由与替代方案 |
| --- | --- | --- |
| 域名邮箱设置范围 | 启用 / 停用 Email Routing、子地址（`support_subaddress`）开关、状态与所需 DNS / MX 信息 | 覆盖域名级邮箱开关与常用设置；停用会停止收信并移除 Cloudflare 管理的路由 DNS 记录，因此必须二次确认。DNS 解锁/重锁 API 能力弱且风险高，不纳入 |
| 转发设置范围 | catch-all 转发与按前缀的 literal 转发规则（创建、编辑、启停、删除），目标限已验证邮箱 | 仅支持“转发到邮箱”动作；Drop 与 Worker 动作、Wrangler 管理规则只读，避免错误改写外部托管配置 |
| 详情页承载 | 动作栏“邮箱设置”打开页面内右侧面板：桌面推挤记录区、窄屏覆盖；记录表保留可见但锁定交互 | 复用现有 `zone-detail-action-drawer` 容器与焦点/遮罩语义，不新增页签或破坏满高详情布局；居中弹窗无法与记录对照 |
| 域名管理入口 | 行操作新增“邮箱”链接，导航到 `/zones/:account/:zone` 并自动展开邮箱设置面板 | 与“详情”共用同一详情路由与列表视图恢复，不新增批量任务 |
| 账号注册邮箱配置 | 新增可选字段 `cf_account_email`（JSON 与表格格式均可选）；Global API Key 账号与旧 `cf_api_email` 仍可兜底，Token 账号不因此改变认证方式 | API Token 配置不保存账号邮箱；可选字段避免要求额外用户资料权限猜测账号邮箱。无效或未配置时不猜测，回退到已有已验证地址 |
| 账号邮箱免验证行为 | 目标地址以 Cloudflare API 返回的 `verified` 为准；账号注册邮箱在显式写入动作中若尚未出现在目标列表，先创建再回读；返回已验证则直接继续，仍待验证则停止且不修改 DNS、MX、路由或规则 | 账号注册邮箱通常由 Cloudflare 自动标记为已验证，但官方文档未单独承诺该例外；不能绕过验证或伪造已验证状态 |
| 默认目标同步 | 域名详情面板、高级页邮箱转发与配置向导均优先预选账号注册邮箱；旧高级页入口保留 | 同一动作多入口共用同一数据源、校验、阻断条件与风险提示 |
| 旧入口与新入口共存 | 保留 `/advanced/email-routing` 与配置向导邮箱步骤，复用同一组邮箱设置 / 转发组件 | 不迁移删除既有入口；文档与交互一致更新 |

### 信息架构与机制

```mermaid
flowchart LR
    Z["域名管理行“邮箱”<br>Link /zones/:account/:zone + openEmail"] --> D["ZoneDetailPage<br>动作栏“邮箱设置”"]
    D --> E["页面内右侧邮箱面板<br>域名设置 / 转发设置"]
    A["高级页 邮箱转发"] --> C["共享邮箱设置与转发组件"]
    P["高级页 配置向导<br>默认账号注册邮箱"] --> C
    E --> C
    C --> API["/api/v1/email-routing/*"]
    API --> S["services/email_routing"]
    S --> G["engine_adapter / cf_engine"]
    G --> CF["Cloudflare Email Routing API"]
    CFG["cf_engine/config<br>可选 cf_account_email"] --> S
```

```mermaid
sequenceDiagram
    participant U as 用户
    participant UI as 邮箱面板
    participant API as /api/v1/email-routing
    participant CF as Cloudflare
    U->>UI: 点击“启用并转发到账号注册邮箱”
    UI->>API: POST /addresses（账号邮箱未在目标列表时）
    API->>CF: POST /accounts/{id}/email/routing/addresses
    API->>CF: GET /accounts/{id}/email/routing/addresses
    CF-->>API: 返回 verified 状态
    alt 已返回已验证
        UI->>API: POST /complete（目标邮箱）
        API->>CF: 校验 active、补齐所需 DNS、启用路由、设置 catch-all
        API-->>UI: ok 与记录结果
        UI->>API: 重新读取 status 与 addresses
    else 仍待验证
        API-->>UI: pending_verification
        UI-->>U: 提示等待 Cloudflare 验证；不修改 DNS/MX/路由
    end
```

- 页面入口分层：域名管理行“邮箱”只负责导航并在路由 state 写入 `openEmail` 标记；详情页“邮箱设置”按钮始终可见，不依赖勾选记录；从域名管理进入时保留 `zonesView` 与 `zoneMeta`，面包屑返回仍恢复列表视图。
- 右侧面板互斥：详情页同一时间只渲染一个右侧面板（记录批量动作面板或邮箱设置面板）；打开邮箱面板时关闭任务抽屉并收起已选快捷条但不丢失已选；关闭后回焦“邮箱设置”触发按钮。桌面 `>1024px` 推挤不困焦点，`<=1024px` 覆盖并在面板内循环焦点。
- 账号级与域名级：目标邮箱由账号级列表维护并在高级页与详情面板共享同一套查询缓存；域名设置、catch-all 与规则属于当前账号的当前域名，不在账号间复用。

### 后端职责与数据归属

- **配置**：`cf_engine/config.py` 解析可选 `cf_account_email`，账号对象新增 `account_email` 字段；Token 认证仍只使用 `cf_token`，`email` 保持认证语义不混用；Global API Key 账号的 `account_email` 优先取 `cf_account_email`，缺省回退 `cf_api_email`；无效格式视为未配置。CSV / Excel 兼容可选列 `cf_account_email`，JSON 同样接受；现有必需列与认证校验不变。
- **引擎**：`cf_engine/email_routing.py` 在现有目标地址、设置读取、所需 DNS、启用与 catch-all 方法上补充：读取设置区分失败与未启用（`raise_errors`）、更新设置（`support_subaddress`）、停用路由（`DELETE /zones/{zone_id}/email/routing/dns`）、读取与设置 catch-all 启停 / 转发目标（停用时保留当前 action）、分页列出命名规则、读取单条、创建、更新（启停、收件地址与转发目标合并提交）与删除规则。
- **适配与服务**：catch-all 归一化补充 `action_type` 并支持显式抛出读取错误；`services/email_routing.py` 保持单一编排入口，集中完成邮箱格式 / 规则地址校验、规则可编辑判定、已验证目标检查、同地址重复规则检查、操作后的状态归一化与响应组装；路由只做鉴权、参数校验与响应映射。
- **状态与持久化**：邮箱设置、规则与地址不落本地数据库；不新增持久化表。每次写入后前端重新读取 `addresses` 与 `status` 展示云端真实状态；启用或停用会影响 DNS 记录，后端同步失效该 `(account, zone_id)` 的记录缓存，前端失效记录页查询。失败不伪造成功，也不尝试跨 API 回滚已写入的部分（例如 DNS 已补写但启用失败时保留事实并在刷新后展示）。
- **权限与错误**：继续经现有代理池与重试机制访问 Cloudflare；权限不足映射 `502` 并保留引擎错误文本；业务校验失败返回 `400` 字符串 `detail`；未知账号 `400`、未知域名或规则 `404`、结构错误 `422`。

### 接口契约摘要

完整字段、模型与错误约束写入 [API_CONTRACT.md](API_CONTRACT.md) 的“邮箱转发与域名邮箱设置”一节；以下为接口职责摘要：

| 接口 | 职责 |
| --- | --- |
| `GET /api/v1/email-routing/addresses` | 现有目标地址列表；响应增加 `account_email`（配置且格式有效的账号注册邮箱，否则空字符串） |
| `POST /api/v1/email-routing/addresses` | 现有添加目标地址；新地址创建后立即回读，若 Cloudflare 已标记已验证则返回 `verified=true` 与相应文案；未验证保持待验证提示 |
| `GET /api/v1/email-routing/status` | 扩展现有状态：`settings_status`、`support_subaddress`、`settings_error`、`catch_all.action_type`、`catch_all_error`、`rules`（`id/name/enabled/matcher_type/address/action_type/forward_to/source/priority/editable/read_only_reason`）与 `rules_error`；单项失败保留其余字段 |
| `POST /api/v1/email-routing/complete` | 现有“已验证目标 → 补齐 DNS、启用并设置 catch-all”入口不变 |
| `POST /api/v1/email-routing/disable` | 停用当前域名 Email Routing；已停用时幂等返回 `changed=false`；成功后失效记录缓存 |
| `PUT /api/v1/email-routing/settings` | 更新域名 `support_subaddress`，返回归一化设置；`enabled` 不接受作为开关，停用走 disable |
| `PUT /api/v1/email-routing/catch-all` | 启用并转发到已验证目标，或停用并保留现有动作；启用目标未验证返回 `400` |
| `POST /api/v1/email-routing/rules` | 创建按前缀的 literal 转发规则：地址支持本地部分（自动补 `@zone`）或属于当前域名 / 子域名的完整邮箱且不超过 90 字符；目标必须已验证；同地址重复返回 `400` |
| `PUT /api/v1/email-routing/rules/{rule_id}` | 修改规则的收件地址、转发目标与启停状态，至少变更一项；仅允许非 Wrangler 管理的 literal 转发规则，其余返回 `400` 并说明只读原因 |
| `DELETE /api/v1/email-routing/rules/{rule_id}` | 删除规则；仅允许非 Wrangler 管理的 literal 转发规则；删除后该地址落入已启用 catch-all，否则会被拒绝 |

- 规则列表包含非转发与 Wrangler 管理的规则，便于用户看清实际生效配置；`editable` 与 `read_only_reason` 由后端统一计算，前后端不各写一套判断。
- 所有写接口不直接信任前端传入的“已验证”标记，均在服务端重新读取账号目标地址校验。
- 规则操作先按 `zone + rule_id` 读取 / 在列表中定位当前规则，缺失返回 `404`；更新时合并当前 `name`、`priority` 与当前匹配条件再提交完整 PUT，不改变非目标字段。

### 前端结构与交互

#### 共享组件与既有实现复用

- 复用并扩展现有 `src/components/EmailRoutingPanel.tsx` 与 `src/components/email-routing/*`：将账号目标地址列表 / 添加表单 / 目标选择 / 域名启用状态 / 风险确认 / 高级详情拆成可嵌入任意容器的共享区块；高级页保留账号、域名选择器与双列布局，详情面板固定账号、域名并以单列堆叠展示同一组区块。
- 详情面板复用 `zone-detail-action-drawer` 外壳类、`zd-drawer-head` / `zd-drawer-scroll` 结构与 `zone-detail.css` 的推挤、覆盖、遮罩规则；不新建第二套抽屉样式。域名管理行入口复用 `.table-action` 行操作规格与共享 `DataTableHead` 操作列，不新增表格列或私有表格样式。
- 表单、开关、状态行与确认样式沿用 `email-routing.css` 中现有类与全局语义令牌；只为面板内新结构（规则列表、内联规则表单、设置行）补充有作用域的新类名，不硬编码颜色，不引入新图标库。

#### 域名详情页与域名管理页入口

- `ZoneDetailPage` 动作栏在“批量工具”与“刷新”之间增加“邮箱设置”按钮（`data-email-settings-trigger`），图标与文案保持按钮外观；任何记录选择状态下都可打开。
- 详情页右侧面板状态从单一记录动作扩展为互斥的“记录动作 / 邮箱设置”；记录表 `locked` 在任一右侧面板打开时为真，`BulkMode` 在面板打开时收起并在关闭后恢复。任务抽屉打开时收起任意右侧面板；打开邮箱面板时如任务抽屉已开则关闭任务抽屉。
- 打开邮箱面板后焦点进入面板标题或首个控件；`Esc`、遮罩点击、关闭按钮关闭面板并回焦“邮箱设置”按钮；窄屏覆盖模式焦点限制在面板内，桌面推挤模式不困焦点；无嵌套弹窗。
- 域名管理行操作新增“邮箱”链接（`Link`，支持中键与新标签），`state` 传入 `zoneMeta`、`zonesView` 与 `openEmail: true`；`ZoneDetailRouteState` 增加可选 `openEmail?: boolean`，详情页初始化时据此打开邮箱面板。表格卡片视图（`<=1023px`）同样显示“邮箱”操作。面包屑返回保持原列表筛选与分页。

#### 邮箱设置面板内容

- **面板头部**：标题“邮箱设置”、账号 / 域名上下文与当前启用状态徽标、关闭按钮；固定头部，正文为唯一纵向滚动区。
- **域名邮箱设置区**：
  - 状态行展示 zone 状态、Email Routing 是否启用、Cloudflare 设置状态；`settings_error` 或 `zone_status != active` 时阻断启用并显示原因与刷新入口，不显示虚假“未启用”。
  - 未启用时提供主按钮“启用并转发到 `<当前目标>`”；当前目标优先为账号注册邮箱，否则为所选已验证目标；无可用目标时禁用并提示先添加目标邮箱。点击后按机制图执行目标确保 → 校验 active → 补齐所需 DNS → 启用 → 设置 catch-all → 刷新状态；若目标待验证则停止且不切换 MX。
  - 已启用时显示“停用 Email Routing”危险按钮：展开内联二次确认，说明会停止收信并移除 Cloudflare 管理的 MX/SPF/DKIM 记录；确认后执行，失败保留状态并报错；停用成功更新状态并刷新详情页 DNS 记录。
  - 子地址开关：显示 `support_subaddress` 当前值；切换即保存（`PUT /settings`），保存中禁用，失败回滚到确认值并就地显示错误与重试，不显示成功外推；不把 `enabled` 当设置开关。
  - 非 Cloudflare MX 冲突警告、所需记录与当前 MX 详情沿用现有展示（高级详情折叠）；`records_error` 保留可见。
- **转发设置区**：
  - 当前转发目标选择：展示账号目标邮箱（已验证优先、待验证折叠，沿用 `AddressRow`）；账号注册邮箱已配置但不在目标列表时显示“账号注册邮箱”候选行并标注未添加 / 待验证状态；可添加新目标邮箱并刷新验证状态。默认选择优先级：账号注册邮箱 → 第一个已验证地址 → 第一个待验证地址；未配置账号邮箱时不猜测。
  - 目标邮箱是账号级共享资源，面板内明确标注“账号级共享”；在详情面板添加目标邮箱与在高级页添加使用同一接口与刷新逻辑。
  - catch-all 卡片：显示当前启停状态、动作类型与目标。启用时目标为已验证邮箱或可自动添加的账号注册邮箱；目标不同或当前为非 forward 动作时，先内联确认覆盖影响再提交。停用 catch-all 保留当前动作且不删除其他规则。停用状态显示“启用 catch-all 转发到 `<当前目标>`”。
  - 按前缀转发规则列表：标题显示总数；每行展示收件地址、动作 / 转发目标、启停状态、来源（Wrangler 管理标识）与操作。可编辑规则提供启停切换（保存失败回滚）、编辑与删除；Wrangler 管理、非 literal 匹配或 drop / worker 动作规则只读展示并给出 `read_only_reason`，不提供伪禁用按钮或误导入口。
  - 新增 / 编辑规则表单：收件地址（只填本地部分自动补 `@当前域名`，也可填当前域名或子域名下的完整邮箱）、转发目标（已验证邮箱，账号注册邮箱可走确保流程）、启用状态；保存中禁用，错误内联并保留输入；重复地址在本地提示并由后端校验兜底。删除规则内联确认说明删除后邮件落入 catch-all（已启用）或会被拒绝（未启用）。
  - 规则与 catch-all 变更成功后刷新 `status` 与 `addresses` 查询；错误以面板内 `role=alert` 提示，不清空未提交表单。

#### 高级页与配置向导同步

- 高级页“邮箱转发”保持账号 / 域名选择与双列布局，左列仍是账号级目标邮箱，右列新增域名邮箱设置（启用、停用、子地址开关）与转发设置（catch-all 与按前缀规则），复用详情面板同一组区块；目标默认优先账号注册邮箱。
- 高级页现有“启用转发并设置 catch-all”入口保留并遵循同一目标确保与待验证阻断语义；已有覆盖确认文案与风险提示继续有效。
- 配置向导（Provision）邮箱步骤：账号配置了账号注册邮箱时默认预选该邮箱；若该邮箱尚不在目标列表或未验证，选择项中显示状态并提供“添加账号邮箱 / 刷新验证状态”快捷动作，仍待验证时保持原有提交阻断，不提交未验证目标；未配置账号邮箱时维持仅列出已验证地址与“使用 X”快捷选择。
- 共享 `EmailRoutingNotes` 更新：移除“WebUI 目前只配置 catch-all”与“第一个域名也必须验证目标邮箱”等过时表述，补充账号注册邮箱通常自动验证、停用会移除 Cloudflare 管理的记录、按前缀规则与 catch-all 优先级、Wrangler / Drop / Worker 规则只读等边界。

### 响应式、可访问性与失败恢复

- 详情邮箱面板桌面 `>1024px` 宽 `400px`（`<=1180px` 为 `360px`）自右向左推挤记录区，`<=1024px` 覆盖记录区并带内遮罩，`<=768px` 占满记录区宽度；面板内表单单列、长邮箱文本可换行不撑宽面板，规则行与按钮自然换行，任何视口页面不出现横向滚动。
- 域名管理行“邮箱”在桌面表格操作列与窄屏卡片操作区均可见、可键盘聚焦、有明确可访问名称；操作列宽度遵循现有列宽/最小宽度约束，不挤压其他列内容。
- 所有按钮、开关、输入、单选与确认框有可见标签、键盘可达、错误与字段关联；图标按钮有可访问名称；关闭/取消/Esc 回焦触发入口；触控目标保持可点。
- 颜色仅使用现有语义令牌，深色主题与 `prefers-reduced-motion` 下沿用现有过渡关闭与焦点可见规则。
- 失败不伪造状态：启停与规则写入失败后重新读取云端或保留上次确认状态并显示错误；目标确保后启用失败如实说明已添加账号级目标与未完成事项；停用失败保留启用；子地址保存失败回滚开关；规则删除失败保留该行。并发写操作期间禁用对应控件防止重复提交，不同区块操作互不覆盖未提交输入。

### 验证与验收

- 后端契约与引擎测试：扩展 `tests/test_webui_email_routing.py` 覆盖账号邮箱配置解析（Token / Key / 可选字段 / 无效值忽略）、状态扩展与单项失败、停用幂等与缓存失效、子地址设置、catch-all 启停与目标校验、规则列表只读判定、创建 / 更新 / 删除、地址归一化与域后缀校验、重复地址拒绝、未验证目标拒绝、未知规则 `404`、Wrangler / 非转发规则拒绝、`422` 字符串 `detail`；扩展 `tests/test_cf_engine.py` 覆盖新引擎方法请求路径、方法、负载与分页。
- 前端构建与浏览器验收：新增独立 `email` 浏览器验收组（路由拦截 `/api/v1`，不访问真实 Cloudflare），覆盖域名管理行“邮箱”跳详情并展开、详情动作栏入口与右侧面板推挤 / 覆盖 / 显隐 / 焦点回退、域名启用与停用确认、子地址开关即时保存与失败回滚、目标账号邮箱默认与自动确保（已验证直接继续 / 待验证阻断且无 DNS 改动）、catch-all 启停 / 覆盖确认、规则创建 / 编辑 / 启停 / 删除 / 只读提示、高级页与配置向导默认邮箱同步、列表视图返回恢复、1440 / 1280 / 1024 / 768 / 390 与深色主题、零 `pageerror` 与页面无横滚；更新 `core` 既有邮箱断言与夹具数据以匹配新能力且不削弱原有断言。
- 统一验证：运行受影响后端单测、前端构建、浏览器 `email`、`core`、`directory`、`responsive` 与全量 `tools/verify.ps1`；确认入口体积不超预算。
- 常驻实例只读走查：确认运行实例加载新代码与构建，只读检查详情页入口、面板结构、域名管理行入口与高级页新设置；不向真实 Cloudflare 账号提交写入。
- 真实账号自动验证例外与写入路径未在真实账号验证，交付说明中标注。

### 后续候选

- 域名管理页按所选域名批量启用 Email Routing 并转发到账号注册邮箱；需要另行设计任务状态机、取消与失败重试语义。
- Drop 规则、Worker 动作规则管理、目标地址删除与验证重发；目标地址管理与运行数据持久化 / 审计按需另评。
