## sidebar-domain-nav 侧栏域名入口扁平化

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：仅调整全局侧栏导航层级、相关样式与浏览器验收/文档，不改路由、后端接口、目录缓存、添加域名弹窗或任务语义。
- 采用方式：轻量；复用设计文档/契约：[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)

### 目标与用户结果

- 目标：取消侧栏“域名”下的二级子菜单，将“域名”改为直达域名管理页（`/zones`）的顶层导航项；移除侧栏独立的“添加域名”入口，让“添加域名”统一从域名管理页页头主操作进入。
- 用户/角色：使用全局侧栏在域名管理、网站拨测、高级工具与设置之间切换的运维使用者。
- 成功结果：侧栏只保留一个“域名”顶层导航入口，带原地球图标、当前账号域名数徽标与悬停/读屏提示，点击直接进入 `/zones`，在 `/zones` 与 `/zones/:account/:zone` 均显示为当前导航项；侧栏不再出现可展开的“域名”父按钮、“添加域名”或“域名管理”二级子项；域名管理页页头与空态的“添加域名”按钮、顶栏域名选择器的行内添加入口仍打开同一建域弹窗。

### 范围

- 包含：将 `Sidebar.tsx` 的域名二级菜单替换为单个 `NavLink` 顶层入口（保留图标、徽标、动态提示与激活态）；移除侧栏 `onAddZone` 接线与 `AppChrome` 对应传参；删除不再使用的二级菜单 CSS 与 Rail 隐藏规则；更新浏览器验收定位器/断言、设计文档、使用说明、功能基线、决策记录与变更规格。
- 不包含：域名管理页结构与“添加域名”主操作、空态添加入口、顶栏域名选择器行内“添加”快捷入口、`AddZonesDialog`、域名详情页与路由、后端接口、API 契约、目录同步与缓存、其他侧栏分组或 Rail/peek/抽屉交互模型。
- 后续阶段：无。
- 支持范围：桌面展开、Rail/peek、≤1024 抽屉与 390 窄屏导航；1440/390 等既有验收视口。

### 约束与正确结果依据（Oracle）

- 导航层级：侧栏不再有可展开的“域名”父按钮、`aria-expanded` 切换、`nav-submenu`/`nav-sub`/`nav-sublink` 结构或“添加域名”“域名管理”二级入口；顶层“域名”为原生链接，使用 `aria-current="page"` 表达 `/zones` 及 `/zones/:account/:zone` 的激活态。
- 入口收敛：侧栏不提供“添加域名”入口；添加域名仍可从 `/zones` 页头主按钮（`data-add-zone`）与跨账号空态按钮打开，且打开弹窗不依赖读取已有域名列表；顶栏域名选择器中的行内“添加”快捷入口保留且语义不变。
- 既有侧栏行为不变：Rail 图标中心、悬停/键盘 peek、点击导航保持 peek 到指针离开、手动收起抑制、Esc 回焦、移动端抽屉开关与焦点语义均保持；徽标与动态提示仍随当前账号域名计数/待激活数量更新。
- 清理：删除只服务于二级菜单的 CSS（`.nav-submenu`、`.nav-sub`、`.nav-sublink`、`.nav-caret` 等）且不留下失效 Rail 隐藏选择器；顶层导航项间距与分组分隔仍符合现有侧栏布局断言。
- Oracle：[DECISIONS.md](../DECISIONS.md) 的账号与域名选择、[USAGE.md](../USAGE.md) 的导航/添加入口说明、[frontend/README.md](../frontend/README.md) 的 `Sidebar` 结构说明、既有浏览器组 `core`/`directory`/`settings`/`responsive`。

### 验收条件

- AC-01 [MUST] Given 任意页面（桌面展开/Rail peek/390 抽屉），When 查看侧栏导航，Then 仅有一个顶层“域名”链接（`data-domain-nav`，`/zones`）携带地球图标、当前账号域名数徽标与动态提示；不存在“域名”展开按钮、`aria-expanded` 域名父项、`.nav-submenu`/`.nav-sublink` 或侧栏“添加域名”入口。
- AC-02 [MUST] Given 位于 `/zones` 或 `/zones/:account/:zone`，When 检查侧栏状态或点击“域名”链接，Then 该链接带 `aria-current="page"` 与激活样式；点击后导航到 `/zones`；从详情页点击返回域名管理不丢失既有列表视图恢复行为。
- AC-03 [MUST] Given 位于域名管理页且未加载账号单账号域名列表，When 点击页头“添加域名”按钮（或空态添加按钮/顶栏选择器行内添加），Then 打开同一建域弹窗且不新增单账号 `GET /api/v1/zones` 请求；侧栏不再提供该入口。
- AC-04 [MUST] Given 本次实现完成，When 交付验证，Then 侧栏二级菜单专用样式与接线已清理；相关浏览器组断言已更新且未削弱 Rail/peek/抽屉与添加域名覆盖；文档正本已同步；前端构建、受影响浏览器组与 `tools/verify.ps1` 通过（如实际执行），真实常驻实例只读走查无回归。

### 设计说明（如适用）

- 设计文档/ADR：[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)。
- 关键决策：只有一个二级子项时，保留分组只会增加一次展开操作并占用导航空间，因此将“域名”提升为带完整行为的顶层 `NavLink`；使用与同级“网站拨测”一致的 `nav-link` 样式，保留原有 `Globe2` 图标、`nav-badge` 计数与动态 `title`/`aria-label`。替代方案“保留“域名管理”子项并改成静态分组标题”仍需点击层级或产生不可点击标题，不采用；“把添加域名并入域名二级菜单之外再增加顶栏入口”与目标“减少入口”冲突，不采用。顶栏域名选择器内的行内“添加”属于选择器上下文动作而非导航入口，且不占独立侧栏入口，保持原样。失败/回滚仅为恢复 `Sidebar.tsx`、`AppChrome.tsx`、`shell.css` 及相关测试/文档，无数据迁移。
- 替代/历史记录：本记录替代 [DECISIONS.md](../DECISIONS.md) 中“侧栏‘域名’是默认折叠的二级菜单，包含‘添加域名’与‘域名管理’”的旧入口描述；其余账号/域名选择、路由与目录规则继续有效。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | 扁平化 `Sidebar` 域名入口、清理侧栏接线与样式；更新浏览器定位器覆盖顶层激活态、无二级菜单/侧栏添加入口与页头添加入口 | 浏览器 `core`/`directory`/`settings`/`responsive` 组 | PASS |
| T-02 | AC-04 | 文档/规格同步、前端构建、`tools/verify.ps1` 与真实常驻实例只读走查 | 验证记录 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | DECISIONS.md、USAGE.md | `webui/frontend/src/components/Sidebar.tsx`、`webui/frontend/src/app/AppChrome.tsx`、`webui/frontend/src/styles/shell.css` | browser `core` 落地页与侧栏结构断言、`responsive` 390 侧栏（pass） | 2026-12-28 工作区 | PASS |
| AC-02 | DECISIONS.md、ZONE_DETAIL_DESIGN.md | `Sidebar.tsx`、`AppRoutes` 路由 | browser `core` Rail/peek 与详情往返导航断言（pass） | 2026-12-28 工作区 | PASS |
| AC-03 | USAGE.md、FEATURES.md | `ZonesPage.tsx`（既有 `data-add-zone` 与空态按钮）、`ResourceSwitcher.tsx`（既有行内添加） | browser `core` 页头添加与 `directory` 批量建域路径（pass） | 2026-12-28 工作区 | PASS |
| AC-04 | SPEC_WORKFLOW.md、AGENTS.md | 文档、规格、测试、构建产物 | `npm --prefix webui/frontend run build`（pass）、`tools/verify.ps1` 各步骤与真实实例走查 | 2026-12-28 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为/定位器调整 | AC-01, AC-02, AC-03 | 替换二级菜单展开与侧栏添加定位器为顶层链接与页头添加；新增无二级菜单/侧栏添加入口与激活态断言；保留 Rail/peek 行为验证 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为/定位器调整 | AC-03 | 批量建域重试/恢复路径改用页头“添加域名”，保留全部弹窗与进度断言；侧栏返回域名管理改用顶层链接 |
| `webui/frontend/tests/browser_accept_lib/suites/settings.py` | 行为/定位器调整 | AC-01 | 从设置返回域名管理改用顶层链接，去除二级菜单展开步骤 |
| `webui/frontend/tests/browser_accept_lib/suites/responsive.py` | 行为/定位器调整 | AC-01 | 390 侧栏可见性断言改用顶层域名链接；保留导航关闭与页面无横滚断言 |
| `webui/frontend/tests/browser_accept.py` | 测试说明文案 | 测试基础设施理由 | 更新覆盖摘要，不改变套件组织或门禁 |
| 文档正本与变更规格 | 文档 | AC-04 | 更新 DECISIONS、USAGE、FEATURES、README、frontend/README、相关设计说明与旧规格替代说明 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：PASS；`tsc -b && vite build && node scripts/check-bundle.mjs` 通过，入口 `340.16 kB / gzip 103.85 kB`（预算 `450 / 140 kB`）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only core,directory,settings,responsive`：PASS（`core` 39.17s、`directory` 44.94s、`settings` 14.05s、`responsive` 16.65s）。
  - 当前运行实例 `http://localhost:8600/` 只读走查：`serve-webui.ps1 -Status -RequireFresh -Port 8600` 退出码 0；页面首屏命中最新构建 bundle；DOM 断言 `[data-domain-nav]` 数量 1、文本“域名”、`href="/zones"`、`aria-current="page"`、无二级菜单/侧栏“添加域名”节点；从 `/probes` 点击侧栏“域名”往返 `/zones` 正常；控制台/页面零错误。
  - 截图核对（临时目录 `C:\Users\Administrator\AppData\Local\Temp\cf_ui_accept_go3d02fp`）：`core/sidebar_expanded_1440.png`、`core/sidebar_rail_1440.png`、`core/zones_landing_1440.png`、`responsive/nav_390.png` 显示单个顶层“域名”入口含徽标、无子菜单、激活态与 Rail 图标正常。
- `tools/verify.ps1` 全量步骤证据：`backend-unittest`（367/367 PASS，第二轮与 `-Jobs 1`）、`backend-compile`、`backend-ruff`、`backend-pyright`、`frontend-build`、`api-smoke`、`live-service`、`whitespace-tracked` 均 PASS；`visual-accept` 全部 11 组在首轮全量运行 PASS（`shots=disabled`），受影响的 `core` 在独立运行与定向组均 PASS。并行高负载下出现过与本次改动无关的瞬时波动（既有 `test_zone_directory` 取消时序、`test_zone_batch_tasks` 审计末次调用、`core` 任务抽屉懒加载超时与测试页重载连接被拒绝），对应源文件未改动，单独重跑/定向运行均通过；未修改或放宽任何门禁与既有断言。
- 未运行项与原因：无新增未运行项；真实 Cloudflare 写入未执行（本改动不触及账号写入）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本记录替代旧侧栏二级菜单入口描述；旧测试定位器随新入口更新，未删弱既有覆盖。
- 反向检查：本次变更文件均可追溯至 AC-01..AC-04 或测试基础设施理由（定位器随 DOM 结构迁移与测试说明文案）。
