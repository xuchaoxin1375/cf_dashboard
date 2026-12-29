## zones-kpi-notices 域名管理页 KPI 卡片、动作层级与通知收纳

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：调整 `/zones` 的概览呈现、页头动作分组、同步入口、通知与选择器提示，及对应浏览器验收与文档；不改后端接口、缓存语义、同步状态机、权限与数据迁移。
- 采用方式：轻量；复用设计文档/契约：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：把 `/zones` 从单行文本指标与平铺动作的形态，改为“可行动的概览卡片 + 低频工具收纳 + 统一同步入口”的工作台；默认配置说明（自动拉取已关闭/手动模式）不再常驻；保留并强化高频筛选、同步恢复与导出路径。
- 用户/角色：管理多 Cloudflare 账号与大量域名的单机运维使用者，在 `/zones` 完成日常查找、状态筛选、同步缓存、导出与低频清理任务。
- 成功结果：首屏由 4 张 KPI 卡片展示域名、待处理与缓存同步健康度，点击状态卡即可筛选；页头只保留少量清晰入口，低频查找/清理收进“工具”菜单；同步只由同步面板统一发起；默认配置说明只出现在通知、设置页与无缓存空态。

### 范围

- 包含：概览区 4 张 KPI 卡片（全部域名/待激活/待迁移/缓存与同步）及骨架加载、两列响应式、状态筛选与 `aria-pressed` 同步、日期感知更新时间与新鲜度分布条；页头“工具”菜单收纳跨账号查找/按清单移除/移除待迁移；移除与同步面板重复的页头“刷新”按钮；同步面板空闲摘要去除手动模式与更新时间重复；通知铃铛去除与卡片重复的待激活/待迁移筛选动作、保留同步恢复动作与设置入口；更新设计/功能/操作文档、规格记录、浏览器验收与 `frontend-design`/`admin-console-design` 动作与 IA 审计指导。
- 不包含：后端接口与同步参数、缓存 TTL、目录快照结构；设置页工作台；表格工具栏/分页/批量条内部交互；不新增通知内快捷开关或新的批量能力。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/zones` 与顶栏域名选择器；桌面 1440/1280、1024/768/390 窄屏。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：目录读取仍只读缓存；默认关闭自动拉取时页面加载、切换范围、打开选择器均不隐式访问 Cloudflare；手动/自动语义与后端严格手动边界不变；卡片筛选仅操作本地状态筛选，不发起请求、不改变范围/选择以外的数据。
- 错误与恢复：加载态显示 4 张骨架卡与“正在读取账号域名…”/“读取中…”，不出现 0 计数；目录读取失败不渲染全 0 卡片；同步失败/部分失败/取消与未同步/待更新仍可在通知和同步面板识别与恢复；通知浮层保留点外关闭不抢焦点、Esc/关闭/Tab 回焦。
- 质量目标：1440/1024/768/390 无页面横向溢出；390 卡片为两列；通知与工具菜单不越出视口；KPI 数值 `tabular-nums`，标签/数值/状态层级一致；卡片与菜单复用既有 `AnchoredPopover`、`.bulk-tools-*`、按钮与令牌体系，不新增装饰性视觉体系。
- Oracle：本记录“动作与 IA 取舍论证”、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、skills 真源 `frontend-design/references/action-ia-audit.md` 的动作与 IA 审计要求；既有浏览器验收组 `directory`、`settings`、`zones`、`responsive`。

### 验收条件

- AC-01 [MUST] Given 域名管理页加载完成且当前范围有数据，When 概览区渲染，Then 显示 4 张 KPI 卡片：全部域名（数值/单位、已激活与待处理、状态分布条）、待激活（数值、等待 NS 生效提示）、待迁移（数值、迁移处理提示）、缓存与同步（已缓存/总账号数、日期感知更新时间、新鲜度分布条与待更新/未同步/缓存最新状态）；桌面 4 列、≤1023px 两列；`更新于` 对非当天时间显示日期或“昨天”；筛选生效时概览标题行显示 `筛选 x/y`，无筛选时不常驻；不得常驻“自动拉取已关闭 · 手动同步/手动模式”文本，概览区保留 `data-zones-auto-sync` 与 `data-directory-manual-mode` 属性。
- AC-02 [MUST] Given 域名管理页首次加载目录或目录读取失败，When 概览区渲染，Then 加载中显示“正在读取账号域名…”/“读取中…”与 4 张骨架卡且不显示 0 数值；读取失败显示“目录读取失败”且不渲染 0 数值卡片。
- AC-03 [MUST] Given 当前范围有域名且用户点击“全部域名/待激活/待迁移”任一张状态卡，When 卡片触发筛选，Then 表格状态筛选与卡片 `aria-pressed` 同步切换、不发起 API 请求、筛选结果正确；通过更多操作或通知改变状态筛选时卡片选中态同步；筛选生效时概览显示 `筛选 x/y`。
- AC-04 [MUST] Given 页头操作区，When 用户查看或键盘操作，Then 页头常驻“工具”“批量工具”“导出”“添加域名”等精简入口，低频的跨账号查找、按清单移除、移除待迁移位于“工具”菜单（`aria-haspopup="menu"`、分组、方向键/Home/End/Esc/点外/Esc 回焦）；菜单项可打开各自既有弹窗；页头不再有与同步面板重复的“刷新”按钮，同步统一由页内同步面板发起且路径保持可直接点击；有缓存时同步面板摘要显示“已加载缓存”而不重复手动模式或更新时间。
- AC-05 [MUST] Given 自动拉取关闭（默认），When 页面加载、切换范围或打开顶栏选择器，Then 不隐式发起 `POST /api/v1/zones/directory/sync`；通知浮层保留严格手动说明、同步恢复动作与“前往设置”入口，不再重复卡片已有的待激活/待迁移筛选动作，warning/error 角标与焦点规则保持不变；有缓存时选择器底部不常驻手动模式说明，无缓存时保留手动同步空态与跳转入口。
- AC-06 [MUST] Given 既有域名管理工具栏、分页、选择、导出、刷新所选、同步面板与设置工作台，When 本次改动后回归，Then 这些行为不回归；1440/1024/768/390 无页面横向溢出，390 卡片为两列，通知与工具菜单在视口内；文档、设计决策与 skills 动作审计指导已同步，`tools/verify.ps1` 通过，真实常驻实例加载新构建且 `/zones` 只读走查无 `pageerror`。

### 动作与 IA 取舍论证

| 动作/元素 | 对应工作流与场景 | 频率/风险 | 决策与理由 | 路径与替代方案 |
| --- | --- | --- | --- | --- |
| 添加域名 | 新建 zone（日常建站/批量建域入口） | 中高频，写入 | 保留页头唯一主操作（primary） | 1 次点击打开弹窗；不收纳，避免主任务多一步 |
| 导出 split button | 导出当前范围详细 CSV（在线/离线） | 中频，只读/耗时任务 | 保留页头 secondary split button；批量条继续承载导出所选 | 1 次点击主按钮或菜单选择离线；保持范围与模式显式 |
| 批量工具 | 跨域名记录级批量动作的入口 | 中频、预览后执行 | 保留页头菜单；与详情页共用 `BulkToolsMenu`，带作用域上下文 | 1 次打开菜单 + 选动作；不并入“工具”菜单，保留分组与上下文提示 |
| 跨账号查找 | 按清单扫描未缓存/跨账号域名 | 低频/只读任务 | 收进页头“工具”菜单的“查找”分组；表格搜索已覆盖已缓存全账号域名，避免页头常驻多个搜索入口 | 2 次点击（工具→查找）；相对减少页头主任务干扰，可接受 |
| 按清单移除、移除待迁移 | 清理迁移/指定清单域名 | 低频、破坏性任务 | 收进“工具”菜单“清理”分组并保持危险色图标与确认弹窗；避免与日常操作并排误触 | 工具菜单多 1 次点击；换取更小误触面与页头留白 |
| 同步（完整账号目录） | 手动刷新过期缓存或首次同步 | 中高频、只读但耗时/限流 | 唯一主入口保留在页内同步面板（1 次点击）；删除页头重复“刷新”；通知 stale 提示保留恢复动作作为上下文快捷方式，与同步面板共享同一 `refreshScope` 与禁用状态 | 页头少一个重复入口；同步面板就在概览卡下方，路径未变长 |
| 状态筛选 | 定位待激活/待迁移/全部域名 | 高频、只读 | 新增 3 张可点击状态卡作为 1 次点击快捷入口；工具栏“状态筛选”保留给键盘/更多操作与完整状态集；二者同步 `aria-pressed` | 卡片 1 次点击，对比原“更多→状态下拉”2 次点击；不额外发请求 |
| 通知内待激活/待迁移筛选 | 处理通知中的待办项 | 低频、只读 | 删除通知内重复的筛选动作，仅保留说明并指向卡片；避免同一动作多常驻入口 | 用户在卡片一键筛选；通知仍保留同步恢复动作与设置入口，打开通知无副作用 |
| 缓存与同步卡 | 判断缓存是否新鲜/是否需要同步 | 高频 glance、只读 | 用缓存覆盖（61/61）、日期感知更新时间、新鲜度分布条与待更新/未同步状态替代单行指标堆叠；不同步按钮，避免与同步面板重复动作 | 读一眼即知；恢复动作由同步面板/通知提供，卡片不伪装可点 |
| 通知配置说明 | 了解手动/自动策略 | 低频、说明 | 收进通知与设置页；不常驻页头/同步面板/选择器 | 需要时查看，减少常驻噪声 |

### IA、排版与美观取舍

- 信息层级：页头只留标题与少量操作；概览区承载“状态一眼可见 + 卡片筛选”；同步面板承载同步操作与进度；表格工具栏承载查找/筛选/视图；避免同权重区块超过必要数量。
- 视觉：4 张卡片使用项目 `surface`/`line`/`radius-lg`/`shadow-1` 与既有语义色；图标仅辅助识别，状态同时由数字、文字与色彩表达；不复用装饰性渐变/毛玻璃。数字使用 26px（≤520px 24px）加粗与 `tabular-nums`，标签 11px、辅助说明 11px、底部状态 10px，层级与既有 13px 正文兼容。卡片状态条为细线信息而非装饰。
- 响应式：桌面 4 列、≤1023px 两列；390 不折叠成单列以保持概览可扫；卡片最小高度与骨架保持一致，减少加载跳动。
- 交互与可访问性：卡片筛选使用真实 `<button>` + `aria-pressed`，键盘可达、焦点可见；缓存卡为只读 `div`，不做可点样；工具菜单复用 `.bulk-tools-*` 菜单协议与 `AnchoredPopover`，方向键/Home/End/Esc/点外关闭/回焦；所有入口保持同一处理器与阻断状态。

### 设计说明（如适用）

- 设计文档/ADR：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 的“域名管理页结构”“页内同步面板”“顶栏域名选择器”；[DECISIONS.md](../DECISIONS.md) 的“域名管理页概览卡片与动作层级”。
- 机制图/关键决策/替代方案/失败与回滚：保留页面级通知与共享 `AnchoredPopover`，不新增全局状态或接口；概览卡全部由现有目录/设置/同步查询派生，柱状分布为纯 CSS 宽度。替代方案（继续用单行 KPI 文本、把 KPI 做成装饰性大卡、给每张卡增加操作按钮、保留页头所有按钮平铺）均未采用：分别缺乏可扫性/可行动性、增加无意义视觉权重、造成重复动作与路径不清、违反主操作收敛与低频收纳原则。回滚为恢复旧页头/旧 KPI 行与工具入口，无数据与接口迁移。
- 复用原语：`ZoneNoticesBell`、共享 `AnchoredPopover`、`.bulk-tools-*` 菜单样式与 `ACTION` 风格、现有按钮/状态令牌、`skeleton-line`；新增 `ZonesToolsMenu` 仅组合既有菜单协议。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-03 | 重构概览 KPI 卡片与骨架加载、日期感知缓存时间、筛选联动与两列响应式 | 浏览器 `zones`/`directory` 组与截图 | VERIFIED |
| T-02 | AC-04, AC-05 | 新增 `ZonesToolsMenu` 收纳低频动作；移除页头重复刷新；通知去重与同步面板摘要去重 | 浏览器 `zones`/`directory`/`settings`/`removal`/`responsive` 组 | VERIFIED |
| T-03 | AC-06 | 更新文档/决策/规格与 skills 动作审计指导，运行构建、`tools/verify.ps1` 与真实实例只读走查 | 验证记录与仓库外截图/证据 | VERIFIED |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 本记录动作/IA 取舍、CROSS_ACCOUNT_DESIGN.md | `ZonesPage.tsx` 概览卡片、`shared/zoneDirectory.ts` | browser `zones`/`directory` 卡片数值、日期与状态 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-02 | 本记录质量目标、CROSS_ACCOUNT_DESIGN.md | `ZonesPage.tsx` 骨架与错误分支、`zones.css` | browser `directory` 加载态 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-03 | 本记录动作/IA 取舍 | `ZonesPage.tsx` 卡片按钮、`zones.css` | browser `zones` 卡片筛选/更多操作/通知断言 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-04 | 本记录动作/IA 取舍、ZONES_BULK_TOOLS_DESIGN.md | `ZonesPage.tsx`、`ZonesToolsMenu.tsx`、`ZoneDirectorySyncPanel.tsx` | browser `zones` 工具菜单、`directory` 加载态、`removal`/`core` 弹窗入口 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-05 | ZONE_DIRECTORY_REFRESH_DESIGN.md 严格手动 | `ZonesPage.tsx`、`ZoneNoticesBell.tsx`、`ResourceSwitcher.tsx` | browser `settings` 手动模式/选择器、`zones` 通知与 stale 同步 | 2026-12-28 构建 + verify.ps1 | PASS |
| AC-06 | SPEC_WORKFLOW.md、AGENTS.md、skills 动作审计指导 | 文档、测试、skills 真源 | `tools/verify.ps1`、真实实例 `8600` 只读走查、skills 检查 | 2026-12-28 构建 + verify.ps1 + skills 校验 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为 | AC-01..AC-05 | 更新为 KPI 卡片/工具菜单/通知去重/卡片筛选断言，新增过期缓存与 390 两列断言 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为 | AC-02, AC-04 | 更新加载态骨架、KPI 数值与同步面板发起同步断言；通过 helper 打开工具菜单 |
| `webui/frontend/tests/browser_accept_lib/suites/settings.py` | 行为 | AC-05 | 更新概览区手动模式属性与缓存状态断言，保留不自动同步验证 |
| `webui/frontend/tests/browser_accept_lib/suites/smoke.py`、`core.py`、`removal.py`、`responsive.py`、`page_helpers.py`、`browser_accept.py` | 行为/基础设施 | AC-04 | 统一通过 `open_zones_tool` helper 打开工具菜单，不弱化原查找/移除弹窗断言 |
| 文档正本与 skills 真源 | 文档 | AC-06 | 同步更新 CROSS_ACCOUNT_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README、CROSS_ACCOUNT_FIND_DESIGN、ZONE_LIST_REMOVAL_DESIGN、ZONES_BULK_TOOLS_DESIGN、ZONE_DIRECTORY_REFRESH_DESIGN；skills 真源新增 action-ia-audit 并接入 frontend-design/admin-console-design |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 341.37 kB / gzip 104.13 kB，`ZonesPage` 277.62 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones`：通过（KPI 卡片/筛选、工具菜单键盘、通知去重、过期缓存同步、390 两列）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones,directory,settings`：通过（含加载态骨架、卡片数值、同步面板统一入口）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步通过，后端 367 用例全通过，`frontend-build` 通过，`live-service` 端口 8600 最新、113 条路由一致，`visual-accept` 11 组全通过，总耗时 `93.19s`）。
  - skills 真源校验：`uv run --locked python scripts/check-skills.py --no-harness --strict` 与 `scripts/check-links.py` 均通过（58 个 skill，1820 个内部链接 0 问题；未提交）。
  - 真实实例只读走查：`http://127.0.0.1:8600/zones` 新构建显示 4 张 KPI 卡片（全部域名 910/待激活 1/待迁移 1/缓存与同步 61/61 更新于昨天 14:13、待更新 61）、页头“工具”菜单（跨账号查找/按清单移除/移除待迁移，`MoreHorizontal` 溢出入口）、“已加载缓存”同步面板摘要；点击待激活卡片只改本地筛选（1 行、0 个新增 `/api/v1/` 请求）再回全部；1440/390 无横向溢出（390 卡片两列），零 `pageerror`。
- 未运行项与原因：未点击真实实例上的“同步全部/立即同步”或任何真实 Cloudflare 写入；同步与工具菜单打开弹窗由浏览器路由拦截测试覆盖（`tools/verify.ps1` 全组通过）；未做人工读屏软件实测，键盘焦点/ARIA 由 Playwright 覆盖。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更记录；旧规格 `zones-header-status-notices.md` 的页眉状态行/常驻手动标签/通知筛选动作/显示计数断言由本记录取代，其余铃铛焦点与面板折叠规则继续有效。文档正本 [CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[ZONES_BULK_TOOLS_DESIGN.md](../ZONES_BULK_TOOLS_DESIGN.md)、[CROSS_ACCOUNT_FIND_DESIGN.md](../CROSS_ACCOUNT_FIND_DESIGN.md)、[ZONE_LIST_REMOVAL_DESIGN.md](../ZONE_LIST_REMOVAL_DESIGN.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md)、[DECISIONS.md](../DECISIONS.md)、[frontend/README.md](../frontend/README.md) 已同步；skills 真源已新增 `frontend-design/references/action-ia-audit.md` 并在 `frontend-design`、`admin-console-design`、`design-spec` 与 README 索引接入（skills 仓库未提交，等待单独确认）。
- 反向检查：全部变更文件可追溯 AC-01..AC-06 或测试/文档基础设施理由；无后端接口、契约、同步参数或数据迁移改动。
- 后续变更：[specs/zones-more-status-removal.md](zones-more-status-removal.md) 已移除“更多操作”弹窗的状态筛选入口，并延续 [specs/zones-filter-state-sync.md](zones-filter-state-sync.md) 的单一状态条件；本记录中“通过更多操作改变状态”的描述由该记录替代，概览卡片与通知规则继续有效。另见 [specs/zones-cache-sync-action.md](zones-cache-sync-action.md)：缓存与同步卡右上角刷新图标已改为真实同步快捷按钮，取代本记录中“缓存卡不同步按钮/只读图标”与“同步只由同步面板统一发起”的取舍，其余卡片、通知与严格手动规则继续有效。
