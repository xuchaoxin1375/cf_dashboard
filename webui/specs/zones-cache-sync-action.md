## zones-cache-sync-action 域名管理页缓存同步卡刷新图标绑定同步动作

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T1 / L1；理由与影响面：仅调整 `/zones` 概览区“缓存与同步”卡右上角图标的交互、样式、浏览器验收与文档；不改后端接口、目录快照、同步状态机、权限与自动拉取语义。
- 采用方式：轻量；复用设计文档/契约：[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[specs/zones-kpi-notices.md](zones-kpi-notices.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：缓存与同步卡右上角的刷新图标外观可点但未绑定任何操作，用户点击无响应；将其改为真实同步快捷按钮，消除“假按钮”并保留同步面板完整进度与重试能力。
- 用户/角色：在 `/zones` 查看目录缓存新鲜度并需要手动同步当前范围账号的运维使用者。
- 成功结果：缓存卡本体仍为只读指标卡；右上角刷新图标是可聚焦、可键盘触发的按钮，可访问名称为“同步全部”或“同步当前账号”，点击发起与同步面板/通知一致的手动同步，同步中禁用并旋转，失败给出既有提示。

### 范围

- 包含：概览区缓存卡图标按钮化（全部/当前账号范围、禁用与忙态、可访问名称与提示、悬停/焦点/禁用样式与触达区）、复用既有 `refreshScope()` 与请求载荷、浏览器验收断言、规格/设计/决策/功能/使用/前端说明文档同步。
- 不包含：整卡点击或卡片筛选语义变更；同步接口、`stale_only` 自动同步语义、并发与取消/重试状态机；同步面板布局与行为；其他 KPI 卡片。
- 后续阶段：无。
- 支持范围：现有 React/Vite 前端、`/zones` 桌面与窄屏、深色主题与 `prefers-reduced-motion`。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：卡片图标只触发手动同步 `POST /api/v1/zones/directory/sync {stale_only: false}`；全部账号范围 `accounts: []`，单账号范围 `accounts: [scope]`，与同步面板“同步全部/同步当前账号”及通知同步动作一致；不改变当前搜索、状态筛选、排序、分页、选择与账号范围；默认手动模式下页面加载/切换范围仍不隐式同步；目录读取仍只读缓存。
- 状态与恢复：`scopeSyncing`、`startSync.isPending` 或目录读取中时按钮禁用且不重复提交；同步中/提交中设置 `aria-busy="true"`、保持可访问名称并旋转图标（减少动效下由全局规则停止旋转）；失败沿用 `refreshScope()` 的“同步失败：…”通知并保留旧数据；部分失败/取消后的重试仍由同步面板“重试失败账号”承担。
- 质量目标：缓存卡本体仍为 `div`，仅图标为 `<button>`，不伪装整卡可点；按钮可用键盘聚焦并有可见焦点，触达区不小于 32px；与既有 KPI 卡片图标尺寸、颜色与卡片布局对齐，1440/1024/768/390 无横向溢出。
- Oracle：既有 `refreshScope()` 行为与[API_CONTRACT.md](../API_CONTRACT.md) 的“跨账号域名目录与同步”、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md) 概览卡片与同步语义、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md) 严格手动边界、[specs/zones-kpi-notices.md](zones-kpi-notices.md) 卡片与动作审计（本记录取代其中“缓存卡不同步按钮/只读图标”的取舍，其余继续有效）。

### 验收条件

- AC-01 [MUST] Given 域名管理页概览区渲染完成且当前范围就绪，When 查看缓存与同步卡，Then 缓存卡本体保持非按钮只读卡片，右上角刷新图标为真实 `<button>` 且带 `data-zones-cache-sync`；可访问名称为“同步全部”（全部账号）或“同步当前账号”（单账号），`title` 说明对应动作；三张状态筛选卡仍为 `button` + `aria-pressed`。
- AC-02 [MUST] Given 当前范围就绪且未在同步/读取目录，When 点击缓存卡同步按钮，Then 只发起一次 `POST /api/v1/zones/directory/sync`，全部账号载荷为 `{"accounts": [], "stale_only": false}`、单账号载荷为 `{"accounts": [scope], "stale_only": false}`；当前筛选/范围以外的列表状态不被重置，完成后缓存卡与同步面板按现有查询刷新更新。
- AC-03 [MUST] Given 当前范围同步进行中、手动同步提交中或目录读取中，When 查看或尝试点击缓存卡同步按钮，Then 按钮处于禁用状态且不重复提交；同步中/提交中 `aria-busy="true"`、图标带旋转动画（`prefers-reduced-motion` 下不旋转）；同步请求失败时沿用“同步失败：…”提示并保留旧缓存数据。
- AC-04 [MUST] Given 既有文档、规格与验收测试，When 交付，Then 更新 CROSS_ACCOUNT_DESIGN、DECISIONS、FEATURES、USAGE、frontend/README 与本规格/旧规格后续变更记录；`zones`/`directory` 浏览器组、前端构建与 `tools/verify.ps1` 通过；真实常驻实例加载新构建并完成只读走查。

### 设计说明（如适用）

- 设计文档/ADR：见上方 Oracle 与 [DECISIONS.md](../DECISIONS.md) 域名管理页概览卡片与动作层级；详细取舍在本记录。
- 关键决策与替代方案：保留整卡只读、仅将视觉上已像动作入口的刷新图标改为真实按钮，复用 `refreshScope()` 同一处理器与禁用条件，避免新增第二套同步请求逻辑；替代方案“整卡可点同步”扩大误触面并混入筛选卡语义，“仅定位到同步面板”不满足刷新图标预期，“换掉图标保持只读”无法提供一键同步，均未采用。失败回滚为恢复装饰性图标与只读样式，无数据与接口迁移。
- 动作与 IA 取舍：缓存判断与手动同步均属 `/zones` 高频主线；卡片图标 1 次点击直达同步，与下方同步面板及通知动作共用同一 `refreshScope()`、载荷与忙态，面板继续承载取消、进度与失败账号重试，不增加新的同步配置或隐式请求。
- 复用原语：现有 `.zones-kpi-card-icon.is-accent` 视觉、按钮禁用/忙态语义、`Loader2`/`RefreshCw` 旋转模式与 `zones.css` 卡片布局；不新增组件或视觉令牌。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 缓存卡图标按钮化、复用 `refreshScope()`、样式与忙态/禁用/失败处理 | `webui/frontend/src/pages/ZonesPage.tsx`、`styles/zones.css` | PASS |
| T-02 | AC-01, AC-02, AC-03 | 更新 `zones`/`directory` 浏览器验收：按钮语义、范围载荷、同步中禁用/旋转与失败提示 | `webui/frontend/tests/browser_accept_lib/suites/zones.py`、`directory.py` | PASS |
| T-03 | AC-04 | 更新设计/决策/功能/使用/前端文档，运行构建、浏览器组、`tools/verify.ps1` 与真实实例只读走查 | 验证记录、截图与常驻实例 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | CROSS_ACCOUNT_DESIGN 概览卡片、本规格动作取舍 | `ZonesPage.tsx` 缓存卡图标、`zones.css` | browser `zones` 卡片结构与可访问名称断言；真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-02 | API_CONTRACT 目录同步、refreshScope 载荷 | `ZonesPage.tsx` `refreshScope` 与按钮 onClick | browser `zones` 全部/单账号点击载荷断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-03 | ZONE_DIRECTORY_REFRESH_DESIGN 严格手动、错误提示 | `ZonesPage.tsx` 禁用/忙态、`zones.css` | browser `directory` 同步中状态、`zones` 提交忙态/失败提示/减少动效断言 | 2026-12-29 工作区；verify 9/9 PASS | PASS |
| AC-04 | SPEC_WORKFLOW、项目验证门禁 | 文档正本、规格、测试 | 构建、浏览器组、`tools/verify.ps1`、真实实例只读走查 | 2026-12-29 工作区；verify 9/9 PASS | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为/新增覆盖 | AC-01, AC-02, AC-03 | 新增缓存卡图标按钮语义、全部/单账号同步载荷、失败提示与减少动效断言，保留既有筛选/通知/布局检查 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为/新增覆盖 | AC-01, AC-03 | 在既有运行中/部分失败同步场景断言缓存卡按钮禁用、`aria-busy` 与旋转，保留原同步面板断言 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 340.18 kB / gzip 103.85 kB，`ZonesPage` 296.43 kB / gzip 70.14 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones,directory`：`directory` 通过；`zones` 首次运行因新测试未从 `ctx` 取 `hold_paths` 报 `NameError`，补齐测试助手引用后重跑 `--only zones` 返回 `BROWSER PASS`（新增缓存卡同步按钮段 1.14s 通过）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过，总耗时 90.82s；`backend-unittest` 22 文件 374/374 通过，`frontend-build` 通过，`live-service` 端口 8600 最新、运行实例 114 个 METHOD/path 路由一致、SPA 首页正常，`visual-accept` 11 组全通过（89.08s），`whitespace-tracked` 通过。
  - 真实常驻实例只读走查：`http://127.0.0.1:8600/zones` 加载新构建资产 `/assets/index-BQRM_92W.js`；缓存卡为 `DIV`，内部 `[data-zones-cache-sync]` 为 `BUTTON`，`aria-label`/`title` 均为“同步全部”，`cursor: pointer`，26×26 图标含 32px 伪元素触达区并在卡片边界内，可键盘聚焦（`:focus-visible` 可见焦点环）；当前真实缓存状态 `stale`（61/61 账号、61 个账号待更新），50 行目录、无横向溢出（`scrollWidth - innerWidth = -15`）、零 `pageerror`、零控制台错误；同步面板显示“已加载缓存 / 同步全部 / 查看详情”。未点击真实实例同步按钮，未访问真实 Cloudflare 接口。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/live_zones_cache_sync_1440.png`、`C:/Users/Administrator/AppData/Local/Temp/opencode/live_zones_cache_sync_card.png`。
- 未运行项与原因：真实实例上的实际同步提交未点击（只读走查，避免触发真实 Cloudflare 请求，点击/载荷/失败由浏览器路由拦截测试覆盖）；Firefox/Safari、真实触屏硬件与读屏软件未实测（沿用项目浏览器验收环境说明）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更；`specs/zones-kpi-notices.md` 的“缓存卡不同步按钮/只读图标”及“同步只由同步面板统一发起”由本记录取代，其余卡片、通知、严格手动语义继续有效；旧浏览器验收中相关断言已更新并随全量 `verify.ps1` 重跑，旧证据失效。
- 反向检查：全部变更文件可追溯 AC-01 至 AC-04 或文档同步理由；未修改同步接口、后端实现、快照结构与其它页面；未触碰工作区既有未跟踪文件 `webui/frontend/prototype/site-probes-redesign.html`。
