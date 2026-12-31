## site-probe-row-quick-actions 网站拨测站点清单行快捷操作气泡与右键菜单

### 状态

- 状态：VERIFIED（2026-12-31 用户验收通过；构建、定向套件、全量验证与真实实例只读走查均通过）
- 日期：2026-12-31
- 风险/等级：T2 / L2；理由与影响面：站点清单表格/卡片行操作入口、共享 `RowActionMenu` 与站点动作源、键盘/触屏/焦点交互、既有浏览器验收定位器与文档；不改后端接口、数据模型、路由协议与持久化结构。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)，规范来源 `admin-console-design` 的 `references/feature-patterns.md` 行快捷操作气泡与 `references/tables.md`、`frontend-design` 的 `references/interaction.md` 行与条目快捷操作气泡/上下文菜单，参考项目已验收实现 `ZonesPage` 行快捷操作与 `RowActionMenu`。

### 目标与用户结果

- 目标：按行快捷操作气泡规范完整收敛 `/probes` 站点清单的行操作：用行尾单个 `⋯` 与主标识悬停/聚焦侧边气泡替代横排文字按钮，支持右键上下文菜单，并让气泡、右键菜单、`⋯`、卡片头部 `⋯` 与摘要抽屉共用同一动作构造器、顺序、文案、图标、禁用原因与处理函数。
- 用户/角色：在网站拨测站点清单浏览、筛选、查看摘要/详情、立即拨测或移出站点的运维使用者。
- 成功结果：表格操作列由 `196px` 收窄为 `76px` 且每行只保留一个 `32px` `⋯` 按钮；主机名悬停 `150ms` 或键盘聚焦在主标识侧边弹出 `248px` 纵向气泡（顶部提示“点击主机名打开摘要”，动作顺序固定为 `查看完整详情 → 立即拨测 → 打开网站 → 移出清单`，禁用项显示原因）；主机名单击/Enter/Space 仍打开摘要抽屉；卡片头部只保留 `⋯` 入口并移除底部行内动作行，简洁卡“更多字段与操作”保留；行/卡片非交互区域右键与 `ContextMenu`/`Shift+F10` 打开同一动作集的上下文菜单；摘要抽屉动作与行快捷操作同源；打开/关闭浮层不改变行高、列宽、滚动位置、勾选与批量范围；气泡与右键菜单互斥，键盘/触屏可达，回焦不重新触发展开。

### 范围

- 包含：站点清单表格与卡片视图的行快捷操作气泡、单 `⋯` 操作列（`76px`）与卡片头部 `⋯`；右键上下文菜单（含键盘 `ContextMenu`/`Shift+F10`）；行/卡片高亮与气泡/右键菜单互斥；摘要抽屉接入同一动作构造器与两级交接保持；共享 `RowActionMenu` 向后兼容扩展（外链动作 `href`/`target`/`rel`、危险样式 `danger`、右键滚动快照作用域 `contextScopeEl` 忽略无位移伪滚动事件）；更新/迁移既有浏览器验收定位器并新增气泡/右键/卡片/窄屏覆盖；同步设计、功能、使用、决策、前端说明与变更规格。
- 不包含：后端/API 契约、站点数据、路由与持久化变化；拨测记录表与历史分析表操作列改造（保留既有文字行操作）；批量选择、筛选、排序、工具栏、摘要字段与两级交接语义变化；触屏长按模拟右键；右键菜单二级子菜单与自定义快捷键。
- 后续阶段：如需统一拨测记录表为同一 `⋯` 气泡/右键协议，另建变更规格并回归。
- 支持范围：桌面宽屏/窄屏（320/390 回退）、鼠标、键盘与触屏点按；`prefers-reduced-motion` 与深色主题；当前 Chromium 验收环境；Firefox/Safari、真实触屏硬件与读屏软件未实测时在交付中注明。

### 约束与正确结果依据（Oracle）

- 操作列与卡片入口：表格操作列固定 `76px` 并粘右，表头“操作”，每行仅一个 `32px` `⋯` 按钮（`class="row-quick-trigger"`、`aria-label="操作 {host}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls="site-probe-row-quick-menu"`、`data-site-quick-trigger`），不横排多个图标或文字按钮，不做 hover-only；操作列不纳入列宽持久化。卡片头部名称/外链/状态右侧放同一 `⋯` 按钮并移除底部横排动作行，简洁卡“更多字段与操作”保留；主标识单击/Enter/Space 仍打开摘要抽屉并先关闭气泡；已有模态 `dialog[open]` 或站点模态遮罩 `.modal-backdrop` 时不弹出气泡。
- 动作源与顺序：`buildSiteActions(site)` 为唯一构造器，固定顺序 `查看完整详情 → 立即拨测 → 打开网站 → 移出清单`；气泡、右键菜单、`⋯` 按钮、卡片头部入口与摘要抽屉共用同一 `RowActionItem[]` 生成结果（文案、图标、`data-open-site`/`data-run-site`/`data-remove-site`、外链 `href/target/rel`、危险样式、禁用条件与原因、标题与处理函数）；主标识悬停/聚焦延迟 `150ms` 打开侧边气泡，移出宽限 `180ms` 供指针跨间隙移入，移入保持；失焦/点外/`Esc`/`Tab`/选择动作关闭；空可用动作不打开空气泡。
- 禁用与原因：`立即拨测` 在站点被任一活动运行项占用或启动拨测请求进行中禁用，占用时显示“正在拨测”、启动中显示“启动中”并保留 `title` 原文；`移出清单` 在存在活动运行或启动中禁用，活动运行显示“拨测进行中”、启动中显示“启动中”，禁用项在菜单内显示原因并被键盘循环跳过；`查看完整详情`、`打开网站` 始终可用；`打开网站` 指向 `https://{host}/` 并带 `target="_blank"` 与 `rel="noopener noreferrer"`，只作浏览器人工查看。
- 气泡结构与定位：复用共享 `RowActionMenu`（`role="menu"`、`aria-label="快捷操作 {host}"`、`aria-describedby` 指向顶部提示行“点击主机名打开摘要”、`hint` 与动作区仅一条 `1px` 分隔线、动作行无分隔线与边框）；宽 `248px`、动作行高 `36px`、portal 到 `body` 以视口固定定位，不被表格横滚容器裁剪；右侧→左侧→上下回退并夹取视口；桌面/横滚/320/390 视口内完整可见且不撑出页面横向滚动；滚动、缩放、锚点/菜单/文档尺寸变化重算；打开时对应行/卡片高亮（`data-quick-open="true"`）且不改变行高/列宽/滚动/勾选/批量范围。
- `⋯` 与键盘：鼠标悬停 `⋯` 不自动展开，点击切换；`Enter`/`Space` 打开并聚焦首项、`↑`/`↓` 打开并聚焦末项/首项，已展开时在触发元素上按 `↑`/`↓` 进入菜单边缘；菜单内 `↑/↓` 循环跳过禁用项、`Home`/`End` 到首末可用项、`Enter`/`Space` 激活（原生链接 `Space` 触发点击）、`Esc`/`Tab` 关闭并回焦触发元素；点外关闭不抢焦点；选择动作后关闭并回焦触发元素但不重新触发展开；程序化回焦（含摘要/详情/移除弹窗关闭回焦）不重新触发气泡；打开菜单时清空关闭/打开计时器并避免重复打开。
- 右键上下文菜单：仅在表格行/卡片本身有可用动作且右键目标不是输入框、可编辑区、链接、按钮、标签、已选中的文本或空白区域时响应 `contextmenu` 并阻止原生菜单；作用于指针下当前行/卡片，不改变无关勾选、批量选择、行活动态或摘要抽屉；非交互区域右键不触发摘要抽屉；菜单 `role="menu"`、`aria-label="操作 {host}"`、`position: fixed`、宽 `248px`，顶部为对象标识行 + 图标动作列表，无箭头；指针打开按指针位置定位并翻转/夹取在视口内；键盘在行/卡片或其内控件聚焦时按 `ContextMenu`/`Shift+F10` 打开同一菜单并聚焦首项；`↑/↓/Home/End`、`Enter/Space`、`Esc`/`Tab` 回焦、点外/滚动/缩放关闭；忽略聚焦可滚动容器产生的无位移伪滚动事件，真实滚动位置变化仍关闭；气泡与右键菜单互斥，打开任一即替换另一个。
- 摘要与卡片同源：摘要抽屉（宽屏非模态侧栏覆盖/窄屏模态底部弹窗）、两级交接顺序、回焦原触发元素、移出后回退剩余站点或“添加站点”按钮保持既有行为；摘要动作顺序与键 `detail`/`run`/`open-site`/`remove` 与行菜单一致；卡片悬停/聚焦主机名、点击卡片 `⋯`、右键卡片与卡片摘要详情均使用同一动作源；卡片右键不打开摘要。
- 无障碍与视觉：气泡/菜单为 `role="menu"` 非模态临时浮层，不设遮罩/焦点陷阱；触发元素设置 `aria-expanded`/`aria-controls`，主机名保留 `aria-haspopup="dialog"`/`aria-expanded` 并在气泡打开时追加 `aria-controls`；已展开高亮使用 `data-quick-open="true"` 与共享样式；深色主题下浮层非白底；`prefers-reduced-motion: reduce` 下菜单不播放动画；禁用项保持可读对比度并显示原因；`title` 不是唯一说明入口。
- Oracle：`admin-console-design` `references/feature-patterns.md#行快捷操作气泡`、`references/tables.md` 行操作列；`frontend-design` `references/interaction.md` 行与条目快捷操作气泡、行与条目上下文菜单；`adaptive-responsive-guide` hover 仅增强；项目 `webui/TABLE_DESIGN.md`、`webui/SITE_PROBE_DESIGN.md`、`webui/DECISIONS.md`、`webui/specs/zones-row-quick-actions.md` 与既有浏览器组。

### 验收条件

- AC-01 [MUST] Given 站点清单表格视图（桌面或横滚表格），When 渲染表格，Then 操作列固定宽 `76px` 且粘右、表头文案“操作”，每行仅有一个 `⋯` 图标按钮（`aria-label="操作 {host}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls`、`data-site-quick-trigger`）且尺寸 `32×32px`；表格不存在横排文字行操作按钮；`⋯` 悬停不自动展开，点击可切换气泡；操作列不纳入列宽持久化。
- AC-02 [MUST] Given 站点清单表格或卡片视图，When 主标识悬停超过 `150ms` 或键盘聚焦主机名，Then 在触发元素侧边打开对应主机名的快捷操作气泡（`role="menu"`、`aria-label="快捷操作 {host}"、`aria-describedby` 指向提示行“点击主机名打开摘要”），动作顺序固定为 `查看完整详情 / 立即拨测 / 打开网站 / 移出清单`，仅提示行与动作列表之间一条分隔线、动作行无边框；打开/关闭不改变行高、列宽、滚动位置、勾选与批量范围；打开时对应行/卡片 `data-quick-open="true"`。
- AC-03 [MUST] Given 气泡已通过悬停打开，When 指针离开触发元素并在 `180ms` 宽限期结束前移入气泡，Then 气泡保持打开；移出超过宽限期、失焦、点外、`Esc`/`Tab` 或选择动作后关闭；点外关闭不抢焦点，`Esc`/`Tab` 回焦触发元素且不重开；`↑/↓/Home/End` 在可用动作间循环并跳过禁用项；禁用项显示原因；单击/`Enter`/`Space` 主机名仍打开摘要抽屉并关闭气泡；已有 `dialog[open]` 或 `.modal-backdrop` 时不弹出新气泡；摘要、详情弹窗、移除确认弹窗关闭回焦后不重新触发气泡。
- AC-04 [MUST] Given 气泡已打开或悬停触发，When 视口为桌面宽屏、表格横向滚动后或 320/390 窄屏，Then 气泡优先在触发元素右侧间隔 `12px` 并带指向触发元素中心的箭头，右侧不足翻到左侧，两侧都不足回退上方/下方并夹取在视口内；气泡 portal 到 `body` 不被表格横滚容器裁剪，不越出视口、不撑出页面横向滚动；滚动/缩放/尺寸变化后位置重算；`≤640px` 回退上下方。
- AC-05 [MUST] Given 站点清单表格行或卡片非交互区域，When 桌面右键点击，Then 阻止原生菜单并在指针位置打开同一动作集的上下文菜单（`role="menu"`、`aria-label="操作 {host}"`、无箭头、宽 `248px`），定位在视口内且空间不足时翻转/夹取，不被表格容器裁剪；不改变勾选、批量选择、行活动态，也不打开摘要抽屉；When 右键输入框、链接、按钮、标签、可编辑区、已有文本选区或空白区域，Then 保留浏览器原生菜单且不打开自定义菜单；When 焦点位于行/卡片或其内控件按 `ContextMenu`/`Shift+F10`，Then 打开该行/卡片上下文菜单并聚焦首个可用动作；`↑/↓` 循环跳过禁用项、`Home/End` 首末项、`Enter/Space` 激活、`Esc`/`Tab` 关闭并回焦触发行/条目或触发控件；点外部、真实滚动或缩放关闭；气泡与右键菜单互斥。
- AC-06 [MUST] Given 站点快捷操作菜单或摘要抽屉，When 选择“查看完整详情”/“立即拨测”/“移出清单”，Then 分别沿用既有站点详情弹窗、单站拨测流程与移除确认弹窗（先关闭菜单并回焦触发元素；摘要入口仍保持两级交接与移除后焦点回退）；占用中/启动中时“立即拨测”禁用并显示原因，活动运行/启动中时“移出清单”禁用并显示原因；未占用站点可正常发起单站拨测；取消移除不删除站点；“打开网站”为 `https://{host}/` 新标签外链并带 `noopener noreferrer`；气泡、右键菜单、`⋯`、卡片入口与摘要抽屉的动作 key/文案/顺序一致。
- AC-07 [MUST] Given 站点卡片视图、深色主题与 `prefers-reduced-motion: reduce`，When 1440 切换卡片、390/320 默认卡片，Then 卡片头部仅有一个 `⋯`、无底部动作行、简洁卡保留“更多字段与操作”；卡片悬停/聚焦主机名、点击 `⋯`、右键卡片与摘要抽屉使用同一动作集；深色主题气泡非浅底；减少动效下气泡无动画；390/320 气泡回退上下方并完整位于视口内、页面无横向溢出；零 `pageerror`。
- AC-08 [MUST] Given 既有站点清单与共享表格能力，When 切换视图/密度、打开/关闭/切换摘要抽屉或执行搜索、结论/条件筛选、排序、列宽/列序/显示选项、选择范围、跨页选择、批量条、导出、刷新、详情与移除，Then 既有语义与断言保持；共享 `RowActionMenu` 外链/危险样式/右键滚动快照扩展不回归域名管理行快捷操作；`probe` 与 `zones` 浏览器组通过；零 `pageerror`。
- AC-09 [MUST] Given 本次实现完成，When 交付验证，Then 前端构建、受影响浏览器 `probe`/`zones` 套件与全量 `tools/verify.ps1` 通过；`TABLE_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`FEATURES.md`、`USAGE.md`、`DECISIONS.md`、`frontend/README.md` 与本规格同步；真实常驻实例加载最新构建并完成只读走查（`/probes?tab=sites` 气泡、右键、卡片与摘要，不向真实 Cloudflare 或真实拨测目标提交写入）。

### 设计说明（如适用）

- 设计文档/ADR：实现同步 [TABLE_DESIGN.md](../TABLE_DESIGN.md)（操作列宽度、行快捷操作气泡与右键菜单规范、共享原语表、验收清单）、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)（站点清单表格/卡片/摘要行操作与动作源）、[DECISIONS.md](../DECISIONS.md)、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md) 与 [frontend/README.md](../frontend/README.md)；不在本规格复制设计正文。
- 机制图：

```mermaid
stateDiagram-v2
  [*] --> 空闲
  空闲 --> 悬停等待: 主机名悬停/聚焦
  悬停等待 --> 气泡打开: 150ms / 菜单可用且无模态
  悬停等待 --> 空闲: 提前移出
  空闲 --> 气泡打开: 点击 ⋯ / 键盘 Enter/Space/↑/↓ / 触屏点按
  气泡打开 --> 气泡打开: 指针进入气泡取消关闭
  气泡打开 --> 关闭宽限: 指针移出 / 失焦
  关闭宽限 --> 气泡打开: 180ms 内重新进入
  关闭宽限 --> 空闲: 超时 / 点外 / Esc / Tab / 选择动作
  气泡打开 --> 空闲: 点外 / Esc / Tab / 选择动作 / 点击主机名打开摘要
  空闲 --> 右键菜单: 行/卡片非交互区右键 或 ContextMenu/Shift+F10
  气泡打开 --> 右键菜单: 右键替换（互斥）
  右键菜单 --> 空闲: 点外 / Esc / Tab / 选择动作 / 焦点离开 / 真实滚动 / 缩放
```

- 参考实现与复用清单（动手门禁）：
  - 参考实现：`ZonesPage` 行快捷操作状态机（`quickMenu`、150ms/180ms 定时、`suppressFocusOpenRef`、右键/键盘接入、`contextScopeEl` 滚动快照）与已验收共享 `RowActionMenu`、`table-row-actions.css`。
  - 复用原语：`RowActionMenu`（bubble/context 共用菜单、portal 定位、键盘循环、禁用原因、Esc/Tab/点外关闭）、`focusRowActionEdge`、`popover-position`、`SideSummaryDrawer`、`DataTableHead` 操作列表头、`ResizableColgroup` 操作列宽与选择/摘要既有原语。
  - 差异：动作集由域名管理的详情/邮箱/复制动作改为站点动作（查看完整详情/立即拨测/打开网站/移出清单），`RowActionItem` 向后兼容扩展外链（`href/target/rel`）与危险样式（`danger`）；主标识气泡提示为“点击主机名打开摘要”；`hasModalDialogOpen` 同时识别站点既有 `.modal-backdrop` 模态；`RowActionMenu` 的右键滚动关闭忽略无位移伪滚动事件（并更新 `zones_quick` 使用真实窗口滚动），不改变真实滚动关闭语义。
- 关键决策：操作列收窄为 `76px` 且每行仅一个 `⋯`，卡片头部同入口并移除底部文字动作行；动作源统一为 `buildSiteActions`，气泡、右键菜单、`⋯`、卡片与摘要抽屉共享 `RowActionItem[]`；主标识气泡临时态不提供 pin/持久化；摘要详情/移除沿用既有两级交接；扩展共享 `RowActionMenu` 而不是另写近似菜单或私有动作列表；`suppressFocusOpenRef` 在程序化回焦时设置，并仅在无模态时的下一次用户按键或指针按下时清除，避免摘要/详情/移除弹窗关闭回焦重开气泡。
- 失败/回滚：仅前端交互、共享菜单向后兼容字段与样式，无数据迁移；失败时回退 `SiteProbesPage`、`RowActionMenu`、`table-row-actions.css`、`site-probes.css`、测试与文档改动即可恢复原行内文本操作与摘要动作。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 共享 `RowActionMenu` 兼容扩展 + `SiteProbesPage` 单一动作源/单 ⋯ 操作列/卡片头部入口/摘要同源 | AC-01, AC-02, AC-06, AC-08 | 前端构建 + `probe` / `zones` 套件 | 见验证记录 | PASS |
| T-02 主机名悬停/聚焦气泡、150/180ms 时序、键盘/触屏入口、模态抑制、定位回退、焦点恢复抑制 | AC-02, AC-03, AC-04, AC-07 | `probe_quick` 浏览器验收 | 见验证记录 | PASS |
| T-03 行/卡片右键上下文菜单、键盘 `ContextMenu`/`Shift+F10`、排除交互目标/选区/空白、互斥与滚动关闭 | AC-05, AC-07 | `probe_quick` 浏览器验收 | 见验证记录 | PASS |
| T-04 迁移既有直接行按钮断言、新增 `probe_quick` 覆盖、更新 `zones_quick` 真实滚动 | AC-01 ~ AC-08 | `probe`、`zones` 与全量 `tools/verify.ps1` | 见验证记录 | PASS |
| T-05 文档同步、真实 8600 常驻实例只读走查与截图验收 | AC-09 | `serve-webui.ps1 -Status -RequireFresh`、只读走查、构建与全量验证 | 见验证记录 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | feature-patterns.md 行快捷操作气泡、TABLE_DESIGN.md | `SiteProbesPage.tsx`（`ACTION_W=76`、`quickTrigger`）、`table-row-actions.css` | browser `probe`（`probe_quick.py`）操作列 76px/单 32px `⋯`/粘右/无旧按钮 | 2026-12-31 工作区 | PASS |
| AC-02 | feature-patterns.md、interaction.md、SITE_PROBE_DESIGN.md | `buildSiteActions`、`siteHostButton`、`RowActionMenu.tsx` | browser `probe` 150ms/40ms 提前、提示行、动作顺序/属性、禁用原因、行高亮、布局与勾选不变 | 2026-12-31 工作区 | PASS |
| AC-03 | interaction.md 行快捷操作气泡 | `SiteProbesPage.tsx` 快速状态机、`suppressFocusOpenRef`、`RowActionMenu.tsx` | browser `probe` 180ms 宽限跨间隙、失焦/点外/Esc/Tab/选择回焦不重开、摘要/详情/移除弹窗回焦不重开、`dialog[open]`/`.modal-backdrop` 抑制、主机名打开摘要 | 2026-12-31 工作区 | PASS |
| AC-04 | feature-patterns.md 定位与回退 | `RowActionMenu.tsx`、`popover-position.ts`、`table-row-actions.css` | browser `probe` 820 横滚左翻/portal/视口内、390/320 上下回退与无横向溢出 | 2026-12-31 工作区 | PASS |
| AC-05 | interaction.md 上下文菜单、`RowActionMenu` 共享层 | `handleSiteContextMenu`、`handleSiteItemKeyDown`、`RowActionMenu.tsx` | browser `probe` 指针定位/视口夹取、交互目标/选区/空白保留原生、不改勾选/摘要/活动态、Shift+F10/ContextMenu/方向键/Tab 回焦、真实滚动关闭与互斥 | 2026-12-31 工作区 | PASS |
| AC-06 | 既有站点动作语义与摘要交接 | `buildSiteActions`、`handleSiteDetailAction`、`handleSiteRemoveAction`、`SideSummaryDrawer` | browser `probe` 详情/移除/取消回焦、摘要动作 keys/标签一致、单站启动挂起禁用原因、既有单站/批量/摘要交接断言 | 2026-12-31 工作区 | PASS |
| AC-07 | TABLE_DESIGN.md 卡片、主题与减少动效 | `SiteProbesPage.tsx` 卡片头部 `⋯`、`table-row-actions.css`、`site-probes.css` | browser `probe` 卡片头部单入口/无旧动作行/简洁扩展保留、卡片悬停/右键/摘要同源、深色气泡非白底、减少动效无动画、390/320 无溢出 | 2026-12-31 工作区 | PASS |
| AC-08 | 既有站点清单与共享原语回归 | `RowActionMenu.tsx`、`ZonesPage.tsx`、`SiteProbesPage.tsx`、测试 | browser `probe` 全量、`zones` 全量、后端单测/Pyright/Ruff/构建 | 2026-12-31 工作区 | PASS |
| AC-09 | SPEC_WORKFLOW.md、AGENTS.md | 测试、文档、规格、运行实例 | 构建、`tools/verify.ps1`（9 步全 PASS）、真实实例 8600 只读走查与最新资产确认 | 2026-12-31 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/page_helpers.py` | 定位器/辅助迁移 | AC-01 ~ AC-06 | 新增 `site_item_locator`/`open_site_row_actions`/`click_site_row_action`，供既有详情/拨测/移出导航用例复用，保留原请求/结果/布局断言强度 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 调用接入与定位器迁移 | AC-01 ~ AC-08 | 将 `[data-run-site]`/`[data-open-site]`/直接移除按钮点击迁移为打开快捷菜单选择同一动作；占用/禁用检查改为打开菜单断言禁用与原因；新增 `run_site_quick_actions_checks` 调用 |
| `webui/frontend/tests/browser_accept_lib/suites/probe_quick.py` | 行为覆盖 | AC-01 ~ AC-07 | 新增操作列 76px/单 `⋯`、气泡悬停/聚焦/150ms/180ms、动作同源与禁用原因、键盘/触屏入口、摘要/详情/移除交接、右键菜单与键盘/排除/互斥/滚动、卡片/深色/减少动效、820 横滚与 390/320 回退 |
| `webui/frontend/tests/browser_accept_lib/suites/zones_quick.py` | 共享层回归适配 | AC-08 | 右键滚动关闭改用真实窗口滚动（保持“滚动关闭”语义，不被无位移伪滚动快照忽略） |
| `webui/frontend/src/pages/SiteProbesPage.tsx`、`RowActionMenu.tsx`、`ZonesPage.tsx`、`table-row-actions.css`、`site-probes.css` | 实现 | AC-01 ~ AC-08 | 站点动作构造器与快速菜单状态机、单 ⋯ 操作列/卡片入口、摘要同源；共享菜单外链/危险样式/滚动快照向后兼容扩展 |
| 文档正本与变更规格 | 文档 | AC-09 | 同步 TABLE_DESIGN、SITE_PROBE_DESIGN、FEATURES、USAGE、DECISIONS、frontend/README 与本规格状态 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 JS 343.18 kB（gzip 104.93 kB，预算 450 kB / 140 kB），`SiteProbesPage` 156.78 kB、`ZonesPage` 277.17 kB；真实实例首页引用最新 `assets/index-BaMBj-Gd.js`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe --jobs 1`：`BROWSER PASS`，96.19s，退出码 0（新增行快捷操作段 14.99s；含 `probe_quick` 操作列 76px/单 `⋯`、150ms/180ms 气泡、摘要/详情/移除弹窗回焦不重开、`dialog[open]`/`.modal-backdrop` 抑制、右键菜单与 `ContextMenu`/`Shift+F10`、卡片/深色/减少动效、820 横滚与 390/320 上下回退）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones --jobs 1`：`BROWSER PASS`，117.19s（优化 `contextScopeEl` 前首次回归；最终全量复验中 `zones` 44.30s PASS），共享 `RowActionMenu` 外链/危险样式/滚动快照扩展未回归域名行快捷操作。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：最终 `VERIFY PASS`，9/9 PASS，总耗时 144.66s，退出码 0（`backend-unittest` 23 个文件 390 tests OK、`backend-pyright` 0 errors、`backend-ruff`/`backend-compile`、`frontend-build`、`api-smoke`、`live-service` 端口 8600 最新且 117 个 METHOD/path 一致、`visual-accept` 全组 `BROWSER PASS shots=disabled`、`whitespace-tracked` 通过）；首轮全量中 `probe_quick` 的“右键交互目标保留原生菜单”断言受前序悬停计时干扰而失败，已将该组测试改为派发可取消 `contextmenu` 事件以隔离悬停副作用（保留原生菜单与不打开自定义菜单断言），随后 `probe` 与全量复验通过。
  - 真实常驻实例只读走查：`serve-webui.ps1 -Status -RequireFresh -Port 8600` 通过（PID 836，`http://localhost:8600/`，绑定 `127.0.0.1`，原配置与免口令模式未变）；Playwright 只读加载 `/probes?tab=sites`（910 个站点、每页 50 条）：1440 默认表格共 50 行，操作列表头“操作”宽 76px、每行恰 1 个 32×32 `⋯`（`aria-label="操作 accessorytrail.com"`）、旧行文字动作 0 个、无页面横溢；悬停首行主机名弹出 `role=menu` 气泡（`variant=bubble` 右置，提示“点击主机名打开摘要”，动作 `查看完整详情/立即拨测/打开网站/移出清单`，`data-quick-open=true`，行高 44px 不变，打开网站 `https://accessorytrail.com/`）；首行状态单元格右键打开 `variant=context` 菜单（同动作集、无箭头、未打开摘要）；卡片视图 50 张、简洁模式 3 列、头部 `⋯` 50 个、旧动作行 0 个、`更多字段与操作` 50 个；800 视图默认卡片单列、工具栏 `compact`、头部 `⋯` 50 个；390 卡片 `⋯` 气泡 `placement=below`、框 `x=130 y=478 248×194.39` 完整在视口内且无页面横溢；摘要抽屉动作键/标签与行快捷菜单一致；全程 6 次站点接口请求均为 GET、零控制台/页面错误、未执行任何写入。截图保存于 `C:\Users\Administrator\AppData\Local\Temp\opencode\probe-card-view-acceptance\`（本轮 `probe_row_quick_table_1440.png`、`probe_row_quick_bubble_1440.png`、`probe_row_context_menu_1440.png`、`probe_row_quick_cards_1440.png`、`probe_row_quick_cards_800.png`、`probe_row_quick_card_390.png`、`probe_row_summary_1440.png`，并与上一轮 6 张截图一并在 `http://127.0.0.1:8611/` 可预览）。
- 未运行项与原因：未向真实 Cloudflare 账号或真实拨测目标提交写入；Firefox/Safari、真实触屏硬件与读屏软件未实测；真实硬件长按/手势未测（右键菜单仅桌面指针与键盘，触屏走 `⋯` 按钮）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本规格新增；`specs/site-probe-card-view-summary-drawer.md` 中“行内保留立即拨测/详情/移出三个文字按钮”的行操作描述由本规格替代，其余视图/工具栏/摘要字段/两级交接规则有效；`probe.py` 直接行按钮定位器迁移为快捷菜单等价入口，保留原有拨测/详情/移出/占用禁用断言强度并新增覆盖；`zones_quick.py` 右键滚动关闭改用真实窗口滚动以匹配共享 `RowActionMenu` 忽略无位移伪滚动的修复。
- 反向检查：实现文件 `RowActionMenu.tsx`、`SiteProbesPage.tsx`、`ZonesPage.tsx`、`table-row-actions.css`、`site-probes.css` 均追溯至 AC-01 ~ AC-08；测试文件 `page_helpers.py`、`probe.py`、`probe_quick.py`、`zones_quick.py` 追溯至 AC-01 ~ AC-08 与测试迁移理由；文档与规格追溯至 AC-09；既有未跟踪原型 `webui/frontend/prototype/bulk-dock-compare.html`、`site-probes-redesign.html` 未触碰；未修改后端/API/数据模型。
