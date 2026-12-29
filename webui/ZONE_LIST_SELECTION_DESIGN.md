## 按清单勾选域名设计

本文定义域名管理页（`/zones`）“按清单勾选”功能：粘贴或导入域名清单，在当前账号范围的目录快照中匹配 zone，把命中项加入表格勾选，再沿用现有批量条执行复制 NS、导出所选、刷新所选、发送到拨测、批量催激活与移除域名。接口字段与错误模型以 [API_CONTRACT.md](API_CONTRACT.md) 的“目录按清单匹配”为正本，模块职责以 [BACKEND.md](BACKEND.md) 为准；表格与列表沿用现有原语，不新增近似表格或一次性样式。

> 入口位置更新（2026-12-27）：随域名表单行自适应工具栏与摘要抽屉改版，“按清单勾选”与“仅看已选（N）”动作已从域名工具栏内联位置迁入“更多操作”弹窗（保留 `data-zone-list-select-trigger`、`data-zones-selected-only` 与全部语义）；当前规范见 [specs/zones-card-view-summary-drawer.md](specs/zones-card-view-summary-drawer.md) 与 [TABLE_DESIGN.md](TABLE_DESIGN.md)。

### 目标与非目标

- **目标**：在域名管理页提供“按清单勾选”入口。匹配当前顶部账号范围（全部账号或单账号）的完整目录缓存，忽略搜索、状态筛选与分页；支持粘贴与 `.txt`/`.csv` 文件导入、默认写法清理与关闭清理两种匹配模式、重复与无效行反馈、未命中原因说明、默认追加勾选与“先清空当前选择”，应用后清空搜索/状态筛选并进入“仅看已选”视图。
- **账号范围与重名**：CSV 可选 `account` 列限定账号；未指定账号的条目命中范围内所有同名 zone，预览逐条列出账号。应用后进入“仅看已选”确保命中项不被分页或筛选隐藏。
- **只读边界**：匹配只读取本地目录快照与当前账号配置，不访问 Cloudflare，不修改目录缓存、账号配置或任何 zone；真正的批量操作仍由用户点击现有批量条后分别确认执行。
- **非目标**：不替代“按清单移除”（后者 fresh 读取账号并作为删除任务执行）、不新增批量操作类型、不提供离线快照导出匹配或跨重启任务持久化、不在“跨账号查找”弹窗内增加勾选联动、不提供服务端选择状态。
- **与既有选择规则的关系**：搜索、状态与条件筛选变化只改变当前筛选结果 F 与筛选内外计数，不清空已选 S；仅“按清单勾选”应用时仍显式清空搜索与状态筛选并进入“仅看已选”。筛选外已选可通过工具栏“选择范围”菜单的“仅选当前筛选结果（M）”一步收窄（详见 [TABLE_DESIGN.md](TABLE_DESIGN.md)“选择作用域与跨页选择”）。

### 关键决策

- **入口放在域名工具栏**：`ZonesPage` 表格工具栏新增“按清单勾选”按钮，打开独立弹窗 `ZoneListMatchDialog`；与搜索、状态、排序同一操作区。替代方案是放在页头任务按钮组，但该功能不创建后台任务、不访问远端，工具栏更贴近表格筛选与勾选语义。该入口现已随单行自适应工具栏迁入“更多操作”弹窗（见上方入口位置更新说明）。
- **后端匹配接口**：新增只读 `POST /api/v1/zones/directory/match`，由 `zone_directory` 领域模块解析清单并匹配目录快照。替代方案是浏览器用已加载的 `/api/v1/zones/directory` 本地匹配；后端接口可复用统一解析与账号归一规则，返回可区分的未命中原因与稳定契约，并便于后端单测覆盖边界。
- **当前账号范围的全目录匹配**：请求携带 `scope`（`all` 或 `account`）与 `account`；与顶部账号范围一致，忽略当前搜索、状态筛选与分页。替代方案是始终全账号匹配或只匹配当前可见筛选结果；前者会勾选当前范围外条目，后者与“按清单”语义不符。
- **匹配命中结果统一按目录顺序返回**：不按输入顺序重排命中行；未命中条目按输入顺序返回，便于核对清单。
- **应用后自动“仅看已选”**：新增表内 `仅看已选（N）` 切换；应用清单时清空搜索与状态筛选、回到第 1 页并自动开启该视图。仅看已选是可见性视图，只影响当前页 P 与可见行，不改变当前筛选全集 F，筛选变化保留选择与该视图。
- **本地选择状态**：弹窗不保存服务端状态，也不写 `sessionStorage`；命中项直接写入 `ZonesPage` 现有本机勾选状态（随账号范围沿用既有 `cf-zones-directory-selected` / `cf-zones-selected` 持久化）。关闭弹窗不修改选择，只有点击确认勾选才一次性写入。

### 接口契约

`POST /api/v1/zones/directory/match`

请求体 `ZoneDirectoryMatchRequest`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `scope` | `all\|account` | 默认 `all`；匹配当前范围的目录缓存 |
| `account` | string | `scope=account` 时必填，必须是已配置账号名（忽略大小写归一为配置显示名）；`scope=all` 时忽略 |
| `text` | string | 清单原文，UTF-8 字节上限 2MB，去重后最多 500 条有效条目 |
| `normalize` | boolean | 默认 `true`；按规范化域名匹配，`false` 时按原始写法精确匹配 |

响应 `200` 为 `ZoneDirectoryMatchResponse`：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `revision` | integer | 匹配时目录快照版本号 |
| `scope`、`account` | enum / string | 回显归一后的范围；`account` 在 `scope=all` 时为空字符串 |
| `normalize` | boolean | 回显本次匹配模式 |
| `accounts_total`、`accounts_cached_total` | integer | 范围内账号数与其中已有目录缓存的账号数 |
| `unsynced_accounts` | array[string] | 范围内尚未同步缓存（`synced_at` 为空）的账号名，按配置顺序 |
| `entries_total`、`account_entries_total` | integer | 去重后的有效清单条目数与其中限定账号的条目数 |
| `duplicate_total`、`invalid_total` | integer | 重复丢弃条数与无效行数 |
| `invalid_items` | object[] | 无效行前 200 条：`{line, raw, reason}`，`reason` 为“缺少域名”或“域名格式无效” |
| `matched_entries_total` | integer | 至少命中一个 zone 的清单条目数 |
| `matched_total` | integer | 命中的 zone 条目总数，等于 `len(items)` |
| `items` | `DirectoryZoneItem[]` | 命中 zone，字段与目录视图一致（`account`、`name`、`status`、`id`、`name_servers`），按目录顺序排序并去重 |
| `missing` | object[] | 未命中条目，按输入顺序：`{account, zone, reason}`；`reason` 为 `unknown_account` / `out_of_scope` / `account_unsynced` / `not_found` |

错误：

| 状态码 | 触发条件 |
| --- | --- |
| `400` | 空清单、超 2MB、无有效条目、有效条目超过 500、`scope=account` 缺少或未知账号、当前无可用账号；`detail` 为可直接展示的中文说明 |
| `401` | 启用口令时鉴权失败 |
| `422` | 请求体字段类型或必填字段错误（沿用统一字符串 `detail`） |
| `502` | 账号配置读取失败或引擎初始化失败 |

### 清单解析规则

- 文本按 UTF-8 解析，可带 BOM；换行归一为 `\n`；空文本返回 `400 请提供域名清单`；超 2MB 返回 `400 清单内容过大（上限 2MB）`。
- 首个非空 CSV 记录包含 `zone` 或 `domain` 列（不区分大小写，优先 `zone`）时按 CSV 解析，可选 `account` 列，其余列忽略；否则按纯文本逐行解析，每行一个条目，空行与 `#` 开头注释忽略。纯文本不按逗号或空格拆列。
- `normalize=true` 时使用现有域名提取规则：从域名、URL、Markdown 链接或通配符提取 hostname，统一小写并忽略开头 `www.`、协议、路径、端口与末尾点；不把任意子域名截成根域名。`normalize=false` 时仅去首尾空白，保留大小写、协议、`www.`、路径、端口等原始写法，长度超过 300 字符记为“域名格式无效”；空值记为“缺少域名”。
- `account` 列去首尾空白后按已配置账号名忽略大小写归一到配置显示名；未知账号保留原文用于未命中原因。去重键为 `(account.lower(), zone)`，其中 `zone` 在 `normalize=true` 时为规范化域名、`false` 时为原始 zone 文本；重复条目计数后丢弃。
- 有效去重条目超过 500 条返回 `400 清单条目超出上限（最多 500 条）`；无效行明细最多返回前 200 条，`invalid_total` 保留完整计数。

### 匹配与未命中原因

- 路由读取当前全部账号配置，调用目录 `directory_view` 生成快照与账号缓存状态（与 `GET /api/v1/zones/directory` 同一只读路径，不访问 Cloudflare）；再按请求范围筛选账号行与条目，`revision` 取快照版本。
- 按缓存条目建立账号内域名索引：`normalize=true` 时键为规范化后的 zone 名，`false` 时键为快照中存储的原始 `name`。`items` 通过命中键集合从范围内目录条目按原顺序筛选，按 `(account, id, name)` 去重。
- 逐条处理清单条目：指定账号的条目只在归一后的该账号内查找；未指定账号的条目在范围内所有已缓存账号内查找，命中多个账号时全部进入 `items`，`matched_entries_total` 只计该清单条目一次。
- 未命中原因判定：

| `reason` | 含义 |
| --- | --- |
| `unknown_account` | 清单指定的账号不在当前配置中 |
| `out_of_scope` | 清单指定的账号已配置但不在请求账号范围内 |
| `account_unsynced` | 相关账号在范围内但尚无目录缓存（未指定账号时只要范围内存在未同步账号即按此说明） |
| `not_found` | 相关账号均有缓存且未找到匹配 zone |

- 不修改任何缓存或持久化数据；`syncing` 状态不影响读取已有快照。响应不包含账号凭据。

### 机制图

下图展示弹窗、域名管理页、匹配接口与目录存储之间的一次只读匹配与本地应用选择过程：

```mermaid
sequenceDiagram
    participant U as 按清单勾选弹窗
    participant Z as ZonesPage
    participant A as FastAPI /zones/directory/match
    participant S as 目录快照存储
    U->>U: 粘贴或导入清单，选择是否清理写法
    U->>A: POST match(scope, account, text, normalize)
    A->>S: directory_view(全部账号)
    S-->>A: 目录条目、账号缓存状态与 revision
    A->>A: 解析清单、归一账号、匹配当前范围目录
    A-->>U: 命中 zone、未命中原因、无效行、未同步账号
    U->>Z: 确认勾选(items, replaceExisting)
    Z->>Z: 写入勾选键，清空搜索/状态筛选，开启仅看已选
    Z->>Z: 沿用现有批量条操作
```

### 前端交互与状态

#### 入口与设置步骤

- `ZonesPage` 工具栏“更多操作”弹窗提供“按清单勾选”动作（`data-zone-list-select-trigger`）；在无可用账号、目录初次加载中禁用并说明原因。打开 `ZoneListMatchDialog`，弹窗副标题说明当前匹配范围（全部账号数量或当前账号名）及“忽略搜索、状态筛选与分页，只读本地目录缓存”。
- 设置视图包含：域名清单多行输入（打开时自动聚焦）、`.txt`/`.csv` 文件选择按钮（浏览器读取 UTF-8 文本，上限 2MB，填入文本框并显示文件名且不自动提交）、默认勾选的“清理清单写法”复选框与说明、内联错误提示。底栏提供“取消”和“匹配清单”。
- 点击“匹配清单”时若清单为空或超限在前端先行提示；提交后请求期间禁用关闭与操作按钮，失败保留输入与选项并就地显示错误（网络或 `400`/`502`），可再次点击匹配。

#### 结果与确认步骤

- 返回后展示结果摘要：有效条目、限定账号条目、重复、无效、命中条目数与命中 zone 数；存在未同步账号时显示警示并列出账号名（提示匹配结果不含这些账号）；存在无效行时以折叠明细展示行号、原文与原因；存在未命中时以折叠明细展示账号（如有）、域名与原因中文标签；命中项以折叠明细按目录顺序列出域名、账号与状态。
- 已选非空时显示“先清空当前选择（当前已选 N 个）”复选框，默认不勾选；摘要显示勾选后总数（默认追加，不改动未勾选域名）。同一命中项按当前账号范围的选择键去重，已存在于当前选择中的项不重复计数。
- 底栏提供“返回修改”（保留清单与选项，回到设置视图）和主按钮“勾选 N 个域名”；无命中时主按钮禁用并说明可返回修改清单或检查账号同步状态。`matched_total` 与当前页面 `zoneItems` 求交后为实际可写入项，若目录在弹窗期间发生变化导致部分命中不在当前目录，按实际可写入数提示差异。
- 点击确认后由 `ZonesPage` 一次性更新选择：`replaceExisting` 为真则清空后写入，否则合并写入；同时清空搜索关键字与状态筛选、回到第 1 页、清除批量失败记录并开启“仅看已选”；toast 说明已勾选数量、未命中或无效数量。

#### “仅看已选”视图

- 工具栏“更多操作”弹窗新增切换动作“仅看已选（N）”（`data-zones-selected-only`，`aria-pressed`）：无选择时禁用；选择非空时切换是否只显示当前范围已选条目；筛选在排序与分页之前执行，计数与分页按结果更新。
- 应用清单后自动开启；用户手动切换可关闭并查看全部域名，选择保留。清空选择或切换账号范围后自动退出；用户修改搜索/状态/条件筛选时保留选择与仅看已选视图（只显示 S∩F 行），筛选总集合 F 与筛选外计数同步更新。
- 搜索、状态与条件筛选变化仅回到第 1 页并清除批量失败，不再清空选择或退出仅看已选；仅看已选退出只由清空选择、切换账号范围或显式移除该筛选层触发。

#### 响应式与可访问性

- 弹窗宽度 `min(760px, 100%)`，正文独立滚动，底栏按钮可换行；390px 下弹窗与页面不横向滚动，命中/未命中明细在自身容器内滚动。
- 复用 `useDialogFocus` 的焦点约束、初始聚焦与关闭回焦；初始焦点在清单输入框，结果视图焦点在可用时的确认主按钮，否则“返回修改”。折叠明细使用原生 `details/summary`；错误与状态使用文字、图标与颜色共同表达；沿用全局 `prefers-reduced-motion` 规则。

### 失败与边界

- 请求失败不修改当前选择、筛选或视图；清单文本与选项保留供重试或返回修改。
- 匹配期间目录复核只读；若目录在请求前后变化，确认时只写入当前 `zoneItems` 中仍存在的命中键，并提示差异；后续目录刷新按既有规则清理失效选择键。
- 选择只保存在浏览器本机会话存储；不跨浏览器或服务端同步，服务重启不影响已缓存目录匹配接口本身，但目录缓存缺失会显示为 `account_unsynced`。
- 500 条有效条目与 2MB 为单次匹配上限；超过时需拆分清单分批匹配，已有选择可继续追加。

### 模块与验证

- 后端：`webui/backend/zone_directory/selection.py` 负责清单解析、账号归一、匹配与响应字典；模型加入 `webui/backend/zone_directory/contracts.py`；路由加入 `webui/backend/routers/zone_directory.py`（只做鉴权、参数转交与响应）。不新增后台任务、表结构或线程。
- 前端：新增 `src/components/ZoneListMatchDialog.tsx`、`src/shared/zoneListMatch.ts`（选择键与未命中原因文案）；`src/api/hooks/zoneDirectory.ts` 新增匹配 mutation；`src/pages/ZonesPage.tsx` 接入入口、应用选择、仅看已选与选择范围菜单；`src/types/api.ts` 增加请求/响应类型；样式复用弹窗与结果面板原语并仅补充必要布局类。
- 契约与路径：更新 `webui/API_CONTRACT.md`（新增“目录按清单匹配”）与 `tests/test_webui_api_paths.py` 的路径检查；同步 [README.md](README.md) 文档地图与 [FEATURES.md](FEATURES.md)、[USAGE.md](USAGE.md)、[DECISIONS.md](DECISIONS.md)、[BACKEND.md](BACKEND.md)、[webui/frontend/README.md](webui/frontend/README.md)。
- 后端单测：新增 `tests/test_zone_directory_match.py`，覆盖文本/CSV 解析、`zone`/`domain` 表头与 `account` 列、清理开关两种语义、重复与无效行、2MB 与 500 上限、空/缺账号/未知账号/无账号错误、全部与单账号范围、未同步账号、跨账号同名命中、指定账号限制与四类未命中原因、目录顺序与去重、只读不写缓存、路由契约与 `422` 字符串 `detail`。
- 浏览器验收：更新 `webui/frontend/tests/browser_accept.py` 的 mock 路由，覆盖入口打开与初始焦点、清单输入与文件导入、清理开关与请求载荷、结果统计/无效行/未命中原因/命中明细、先清空与追加、应用后清筛选并仅看已选、退出仅看已选保留选择、手动筛选保留选择并显示筛选外计数与“仅选当前筛选结果”一步收窄、选择范围菜单键盘/回焦、错误保留输入、390px 无页面横滚与容器内滚动；不向真实 Cloudflare 账号提交写入。
- 完成门禁：运行 `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；涉及后端与前端构建后按项目约定重启常驻 8600 实例，并在独立调用复核最新代码、健康接口、覆盖路由与页面可访问。
