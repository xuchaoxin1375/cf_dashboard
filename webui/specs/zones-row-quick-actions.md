## zones-row-quick-actions 域名列表行快捷操作气泡与右键菜单

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T2 / L2；理由与影响面：域名管理页表格与卡片的行操作入口、共享表格浮层原语、焦点/键盘/触屏交互、大量浏览器验收定位器与文档；不改后端接口、目录数据、路由协议与持久化结构。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[USAGE.md](../USAGE.md)、[frontend/README.md](../frontend/README.md)，规范来源 `admin-console-design` 的 `references/feature-patterns.md` 行快捷操作气泡与 `assets/examples/table-workbench/src/table/RowContextMenu.tsx`、`src/lib/context-menu.ts`，以及 `frontend-design` 的 `references/interaction.md` 行与条目快捷操作气泡、行与条目上下文菜单。

### 目标与用户结果

- 目标：用行快捷操作气泡与右键上下文菜单替代域名列表每行/卡片横排的多个文字操作，缩小操作列并让域名相关的复制、打开与促活动作在鼠标、键盘与触屏上都更快可达。
- 用户/角色：在域名管理页（当前账号或全部账号范围）浏览、复制域名信息、打开详情或邮箱设置、催激活域名的运维使用者。
- 成功结果：表格操作列由 `248px` 收窄为 `76px` 且每行只保留一个 `⋯` 按钮；域名名称悬停/聚焦或点击 `⋯` 在侧边弹出纵向快捷操作气泡（含新增“复制域名”，保留详情、邮箱、复制 NS、复制 Zone ID、催激活）；在行/卡片非交互区域右键弹出同一动作集的上下文菜单；气泡、右键菜单、`⋯` 按钮、卡片与摘要抽屉共用同一动作源、顺序、禁用原因与处理函数；打开/关闭浮层不改变行高、列宽、滚动位置与勾选/批量范围。

### 范围

- 包含：域名管理页表格与卡片视图的行快捷操作气泡、单 `⋯` 操作列（`76px`）与卡片头部 `⋯` 入口；新增“复制域名”；右键上下文菜单（含键盘 `ContextMenu`/`Shift+F10`）；行/卡片高亮与浮层互斥；摘要抽屉操作接入同一动作源；共享表格原语（快捷动作类型/菜单组件/定位与键盘）及样式；更新现有浏览器验收定位器并新增气泡/右键/复制/键盘/窄屏覆盖；同步设计、使用、功能基线、决策与前端说明文档。
- 不包含：DNS 记录表与网站拨测表的操作列改造（共享原语按本规格落地，后续按同一契约推广）；后端/API 契约、目录数据、路由与持久化变化；批量操作、筛选、工具栏、摘要抽屉字段与分区变化；触屏长按模拟右键；右键菜单的二级子菜单与自定义快捷键。
- 后续阶段：DNS 记录表与网站拨测表接入同一快捷动作菜单（启动条件：本规格验收通过并确认需要统一三表操作入口）；不在此规格交付。
- 支持范围：桌面宽屏/窄屏（320/390 回退）、鼠标、键盘与触屏点按；`prefers-reduced-motion` 与深色主题；当前客户端已支持的 Chromium 验收环境，Firefox/Safari 与读屏软件未实测时在交付中注明。

### 约束与正确结果依据（Oracle）

- 操作列与卡片：表格操作列固定 `76px` 并保持粘右、可见表头“操作”和每行单个 `⋯` 按钮（32px 图标按钮，`aria-label="操作 {域名}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls`）；不横排多个图标，不做 hover-only；卡片在头部名称右侧使用同一 `⋯` 按钮并移除底部横排动作行，“更多字段与操作”保留；站点拨测页面的 `.zone-actions` 结构不变。
- 动作源与顺序：`详情 → 邮箱 → 复制域名 → 复制 NS → 复制 Zone ID → 催激活（仅 pending/moved）`；气泡、右键菜单、`⋯` 按钮、卡片与摘要抽屉共用同一构造器、文案、图标、权限、禁用原因与处理函数；详情/邮箱沿用 `zoneDetailPath` 与既有 route state；复制域名复制 `zone.name`，复制 NS/Zone ID 沿用既有实现与禁用条件；复制成功/失败 Toast 沿用既有文案风格并区分对象；催激活沿用既有请求、忙态与失败提示。
- 气泡触发：主标识（域名名称按钮）鼠标悬停延迟 `150ms` 打开，移出宽限 `180ms` 供指针跨间隙移入气泡，移入保持；失焦、点外、`Esc`、`Tab` 或选择动作后关闭；移出/失焦示例延迟 `160ms`；触屏不触发悬停；单击/`Enter`/`Space` 主标识仍执行原主操作（打开摘要抽屉）并先关闭气泡；已有模态 `dialog[open]` 时不弹出；`⋯` 按钮悬停不自动展开，点击切换，键盘 `Enter`/`Space`/`↑`/`↓` 或触屏点按展开同一气泡；已有 `dialog[open]` 或没有可用动作时不打开空气泡。
- 气泡结构：`role="menu"`、对象化可访问名（`快捷操作 {域名}`）、`aria-describedby` 指向顶部提示行（“点击域名打开摘要”）；宽 `248px`、动作行高 `36px`、表面/边框/8px 圆角/项目浮层阴影令牌；顶部提示行 + 图标+文字动作；只在提示行与动作列表之间保留一条 1px 分隔线，动作行之间无分隔线、按钮无边框；禁用项显示原因并跳过键盘循环；超出可用高度时只有内容区滚动。
- 气泡定位：复用共享锚定浮层边界/抽屉避让逻辑并扩展侧边放置；优先触发元素右侧间隔 `12px`、箭头指向触发元素中心，右侧不足翻到左侧，两侧都不足回退上方/下方并水平夹取视口；垂直居中并夹取顶栏下方至视口底部；portal 到 `body` 用视口坐标，不被表格滚动容器裁剪；滚动/缩放/锚点、内容或布局尺寸变化时重算；避让 `[data-popover-drawer="push"]`；320/390 回退上下方且完整位于视口内、不撑出页面横向滚动。
- 右键菜单：仅在表格行/卡片本身有可用单条动作且目标不是输入框、可编辑区、链接、按钮、已选中的文本或空白区域时响应 `contextmenu` 并阻止原生菜单；作用于指针下当前行/卡片，不改变无关勾选、批量选择、行活动态或摘要抽屉；非交互区域右键不触发摘要抽屉；动作集、顺序、禁用原因与气泡一致；键盘在行/卡片或其内控件聚焦时按 `ContextMenu`/`Shift+F10`（`tr`/卡片保留 `tabIndex=-1` 供关闭回焦，不新增整行 Tab 停靠点）打开同一菜单并聚焦首项；菜单 `role="menu"`、`aria-label="操作 {域名}"`、`position: fixed`、宽 `248px`、指针定位并夹取/翻转在视口内、不被表格容器裁切、超出高度内部滚动；打开后 `↑/↓` 循环跳过禁用项、`Home/End` 首末项、`Enter/Space` 激活（原生链接 `Space` 也触发）、`Esc`/`Tab` 关闭并回焦触发行/条目或触发控件；点外部关闭不抢焦点；焦点离开、滚动或缩放时关闭；打开/关闭不改变行高、列宽、滚动位置、勾选或批量范围。
- 互斥与回焦：气泡与右键菜单互斥，打开任一即关闭另一个；打开其他行/卡片的菜单替换当前菜单；选择动作后关闭并回焦触发元素，焦点恢复不重新触发展开；摘要抽屉打开时关闭该行气泡；点击气泡/右键菜单内部不误关；焦点恢复抑制在下一次用户按键或重新聚焦后解除；Esc 优先关闭顶层浮层，不误关摘要抽屉或模态弹窗。
- 无障碍与视觉：打开气泡/菜单时对应行/卡片高亮（不改行高或选中态），触发元素设置 `aria-expanded`/`aria-controls`；域名按钮保留 `aria-haspopup="dialog"`/`aria-expanded` 表达主操作摘要抽屉并在气泡打开时追加 `aria-controls` 指向菜单，`⋯` 按钮完整提供 `aria-haspopup="menu"`/`aria-expanded`/`aria-controls`；浮层非模态、无遮罩、无焦点陷阱；深色主题与 `prefers-reduced-motion` 下可用；`title` 不是唯一说明入口。
- Oracle：`admin-console-design` 的 `references/feature-patterns.md#行快捷操作气泡`、`references/tables.md` 固定功能列与行操作、`assets/examples/table-workbench/src/table/RowContextMenu.tsx` 与 `src/lib/context-menu.ts`；`frontend-design` 的 `references/interaction.md` 行与条目快捷操作气泡、行与条目上下文菜单；项目 `webui/TABLE_DESIGN.md`、`webui/DECISIONS.md` 浮层便捷关闭约定与既有浏览器组。

### 验收条件

- AC-01 [MUST] Given 域名管理页表格视图（当前账号或全部账号范围，含 320/390 窄屏容器内横滚），When 渲染表格，Then 操作列固定宽 `76px` 且粘右、表头文案为“操作”，每行仅有一个 `⋯` 图标按钮并带 `aria-label="操作 {域名}"`、`title="操作"`、`aria-haspopup="menu"`、`aria-expanded`、`aria-controls`；表格不存在横排多个文字行操作；`⋯` 悬停不自动展开，点击可切换气泡；操作列不纳入列宽持久化。
- AC-02 [MUST] Given 域名管理页表格或卡片视图，When 指针悬停域名名称超过 `150ms` 或键盘聚焦域名名称，Then 在触发元素侧边打开对应域名的快捷操作气泡（`role="menu"`、`aria-label="快捷操作 {域名}"`、`aria-describedby` 指向提示行），包含 `详情 / 邮箱 / 复制域名 / 复制 NS / 复制 Zone ID` 及仅 `pending`/`moved` 的 `催激活`；顶部提示行与动作列表之间仅一条分隔线；打开/关闭不改变行高、列宽、滚动位置、勾选与批量选择。
- AC-03 [MUST] Given 快捷操作气泡已通过悬停打开，When 指针离开触发元素并在 `180ms` 宽限期结束前移入气泡，Then 气泡保持打开；When 移出超过宽限期、失焦超过关闭延迟、点击外部、按 `Esc`/`Tab` 或选择动作，Then 气泡关闭；点外关闭不抢焦点，`Esc`/`Tab` 将焦点还给触发元素且不重新触发展开；`↑/↓/Home/End` 在可用动作间循环并跳过禁用项；禁用项显示禁用原因；单击/`Enter`/`Space` 域名仍打开摘要抽屉并关闭气泡；已有模态 `dialog[open]` 时不弹出新气泡。
- AC-04 [MUST] Given 气泡已打开或悬停在触发元素，When 视口为桌面宽屏、表格横向滚动后、或 320/390 窄屏，Then 气泡优先在触发元素右侧间隔 `12px` 并带指向触发元素中心的箭头，右侧放不下翻到左侧，两侧都不足回退上方/下方并夹取在视口内；气泡 portal 到 `body` 不被表格滚动容器裁剪，不越出视口、不遮住推开式抽屉、不撑出页面横向滚动；滚动/缩放/尺寸变化后位置重算。
- AC-05 [MUST] Given 快捷操作气泡中的动作，When 选择“复制域名”/“复制 NS”/“复制 Zone ID”，Then 剪贴板写入对应值并显示带域名的成功 Toast 或失败提示；缺少 NS/Zone ID 时对应项禁用并显示原因；When 选择“催激活”，Then 关闭气泡并沿用既有 `POST /api/v1/zones/{account}/{zone}/activate`（或现有催激活请求）路径、忙态、成功 Toast 与缓存失效；When 选择“详情”/“邮箱”，Then 关闭气泡并沿用既有详情路由与 route state（含 `openEmail`），支持键盘修饰打开新标签。
- AC-06 [MUST] Given 域名管理页表格行或卡片非交互区域，When 桌面右键点击，Then 阻止原生菜单并在指针位置打开同一动作集的上下文菜单（`role="menu"`、`aria-label="操作 {域名}"`），定位在视口内且空间不足时翻转/夹取，不被表格容器裁切；不改变勾选、批量选择、行活动态，也不打开摘要抽屉；When 右键输入框、链接、按钮、可编辑区、已有文本选区或空白区域，Then 保留浏览器原生菜单且不打开自定义菜单。
- AC-07 [MUST] Given 焦点位于域名表格行/卡片或其内控件，When 按 `ContextMenu` 或 `Shift+F10`，Then 打开该行/卡片的上下文菜单并聚焦首个可用动作；`↑/↓` 循环跳过禁用项、`Home/End` 首末项、`Enter`/`Space` 激活、`Esc`/`Tab` 关闭并回焦触发行/条目或触发控件；点外部、焦点离开、滚动或缩放关闭；气泡与右键菜单互斥，选择动作后关闭并回焦触发元素且不重新展开；右键菜单与气泡使用同一动作构造器、顺序、文案、图标、禁用原因与处理函数。
- AC-08 [MUST] Given 域名管理页卡片视图与摘要抽屉，When 查看卡片头部与抽屉操作，Then 卡片头部名称右侧提供同一 `⋯` 入口、原底部横排动作行移除、简洁卡片“更多字段与操作”保留；悬停/聚焦卡片域名、点击卡片 `⋯`、右键卡片与摘要抽屉均提供同一动作集（含新增“复制域名”与原有详情/邮箱/复制 NS/复制 Zone ID/催激活）；摘要抽屉宽屏非模态/点外关闭/窄屏模态与既有行为不变；`≤800px` 卡片与 320/390 无页面横向滚动。
- AC-09 [MUST] Given 快捷操作气泡、右键菜单与现有浮层共存，When 打开任意一个再打开另一个、打开摘要抽屉、点击嵌套模态或切换表格/卡片/账号范围，Then 浮层按互斥规则关闭或替换且无残留、无报错，`pageerror` 为零；深色主题与 `prefers-reduced-motion` 下可打开/关闭且焦点与位置正确；现有表格基线量测（表头 40px、行高 44px、把手 10px 与 2×20px 分隔线、粘左/粘右）保持通过。
- AC-10 [MUST] Given 本次实现完成，When 交付验证，Then 共享原语与 `ZonesPage` 接入完成，浏览器验收定位器已迁移到新的菜单打开流程且未削弱既有详情/邮箱/复制/催激活/摘要抽屉覆盖，新增气泡与右键菜单覆盖通过；设计/使用/功能基线/决策/前端说明/变更规格已同步；前端构建、受影响浏览器组与 `tools/verify.ps1` 通过（如实际执行），真实常驻实例只读走查无回归。

### 设计说明（如适用）

- 设计文档/ADR：实现后同步 [TABLE_DESIGN.md](../TABLE_DESIGN.md)（操作列宽度、行快捷操作气泡与右键菜单规范、共享原语表、验收清单）、[DECISIONS.md](../DECISIONS.md)（行快捷操作与右键菜单决策）、[FEATURES.md](../FEATURES.md)、[USAGE.md](../USAGE.md) 与 [frontend/README.md](../frontend/README.md)；不在本规格复制设计正文。
- 机制图：

```mermaid
stateDiagram-v2
  [*] --> 空闲
  空闲 --> 悬停等待: 域名悬停/聚焦
  悬停等待 --> 气泡打开: 150ms / 菜单可用且无模态
  悬停等待 --> 空闲: 提前移出
  空闲 --> 气泡打开: 点击 ⋯ / 键盘 Enter/Space/↑/↓ / 触屏点按
  气泡打开 --> 气泡打开: 指针进入气泡取消关闭
  气泡打开 --> 关闭宽限: 指针移出 / 失焦
  关闭宽限 --> 气泡打开: 180ms 内重新进入
  关闭宽限 --> 空闲: 超时 / 点外 / Esc / Tab / 选择动作
  气泡打开 --> 空闲: 点外 / Esc / Tab / 选择动作 / 点击域名打开摘要
  空闲 --> 右键菜单: 行/卡片非交互区右键 或 ContextMenu/Shift+F10
  气泡打开 --> 右键菜单: 右键替换（互斥）
  右键菜单 --> 空闲: 点外 / Esc / Tab / 选择动作 / 焦点离开 / 滚动 / 缩放
```

- 关键决策：操作列使用单一 `⋯` 按钮和 `76px` 固定宽度，行操作不再横排撑宽表格；快捷动作仍以域名名称为主入口，悬停/聚焦在侧边显示临时气泡，`⋯` 与右键菜单提供等价键盘/触屏/鼠标入口，任何入口都不成为唯一入口；动作集合在页面内由一个构造器生成，避免气泡、右键菜单、卡片与摘要抽屉漂移；共享原语放在 `components/table/`（复用 `popover-position.ts` 的视口夹取与 `useAnchoredPopover` 的抽屉避让/重算思路，新增侧边/指针放置与菜单键盘层），不另写一套近似表格样式；右键菜单参考 `table-workbench` 的 `RowContextMenu` 与 `positionContextMenu` 适配项目令牌与动作源，不照搬示例数据。
- 替代方案与取舍：只在操作列横排图标会增加操作列宽度且触屏命中区拥挤，不采用；把动作只藏在右键菜单会失去可见入口与触屏可达，不采用；为右键菜单与气泡各写动作列表会违反同源与禁用原因一致要求，不采用；暂不改 DNS 记录/网站拨测表以避免同轮扩大影响面，后续复用共享原语。
- 失败/回滚：仅前端交互与样式，无数据迁移；失败时回退 `ZonesPage`、共享原语与样式改动及对应测试/文档即可恢复既有横排操作列与摘要抽屉行为。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01 ~ AC-05, AC-08 | 落地共享 `RowActionMenu`/定位与动作类型，改造 `ZonesPage` 操作列、卡片、域名触发与摘要抽屉动作源，新增复制域名 | 前端构建、`zones`/`core`/`responsive` 等受累浏览器组 | PASS |
| T-02 | AC-06, AC-07 | 接入行/卡片右键菜单与键盘快捷键，复用动作源与视口夹取 | `zones` 浏览器组新增覆盖 | PASS |
| T-03 | AC-09, AC-10 | 更新定位器与新增气泡/右键/键盘/窄屏/深色/减少动效验收，同步文档正本与变更规格，运行构建与 `tools/verify.ps1`，真实常驻实例只读走查 | 验证记录与真实实例走查 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | feature-patterns.md 行快捷操作气泡、TABLE_DESIGN.md | `ZonesPage.tsx`、`table-row-actions.css` | browser `zones`（`zones_quick.py`）操作列 76px/单 `⋯`/粘右量测 | 2026-12-28 工作区 | PASS |
| AC-02 | feature-patterns.md 行快捷操作气泡、interaction.md | `ZonesPage.tsx`、`RowActionMenu.tsx` | browser `zones` 悬停/聚焦气泡结构、提示行、动作顺序与行高亮 | 2026-12-28 工作区 | PASS |
| AC-03 | interaction.md 行快捷操作气泡 | `ZonesPage.tsx` 触发状态机、`RowActionMenu.tsx` 键盘/关闭逻辑 | browser `zones` 150ms/180ms/160ms、Esc/Tab/点外回焦、禁用跳过、摘要/模态互斥 | 2026-12-28 工作区 | PASS |
| AC-04 | feature-patterns.md 定位与回退 | `popover-position.ts`、`RowActionMenu.tsx`、`table-row-actions.css` | browser `zones` 右/左侧定位、820 横滚 portal、390/320 上下回退与无横向溢出 | 2026-12-28 工作区 | PASS |
| AC-05 | 既有复制/催激活规范 | `ZonesPage.tsx` 动作构造器、`copyDomainName` | browser `zones` 复制域名/NS/ID 剪贴板与 Toast、催激活请求、详情/邮箱链接 | 2026-12-28 工作区 | PASS |
| AC-06 | interaction.md 上下文菜单与参考 `RowContextMenu` | `ZonesPage.tsx`、`RowActionMenu.tsx`、`popover-position.ts` | browser `zones` 指针定位/翻转夹取、交互目标/文本选区/空白保留原生菜单、不改勾选/摘要 | 2026-12-28 工作区 | PASS |
| AC-07 | interaction.md 上下文菜单 | `RowActionMenu.tsx`、`ZonesPage.tsx` 键盘处理 | browser `zones` Shift+F10/ContextMenu、方向键/Home/End、Esc/Tab 回焦、滚动关闭与气泡互斥 | 2026-12-28 工作区 | PASS |
| AC-08 | TABLE_DESIGN.md 摘要抽屉、feature-patterns.md | `ZonesPage.tsx` 卡片与 `buildZoneActions` | browser `zones` 卡片头部 `⋯`/无旧动作行/摘要抽屉动作一致含复制域名/深色与减少动效 | 2026-12-28 工作区 | PASS |
| AC-09 | 既有浮层与主题规范 | 共享浮层/样式 | browser `zones`/`responsive`/`core`/`email`/`directory`/`smoke` 回归 | 2026-12-28 工作区 | PASS |
| AC-10 | SPEC_WORKFLOW.md、AGENTS.md | 测试、文档、规格 | 构建、`tools/verify.ps1`（9 步全 PASS）、真实实例 8600 只读走查与最新资产确认 | 2026-12-28 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/page_helpers.py` | 定位器/辅助迁移 | AC-01 ~ AC-08 | 新增 `open_zone_row_actions`/`click_zone_row_action`/`zone_item_locator`，供既有详情/邮箱导航用例复用，保留原导航断言强度 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 调用接入 | AC-01 ~ AC-09 | 调用 `zones_quick.run_quick_actions_checks`，保留既有卡片/工具栏/摘要抽屉全部断言 |
| `webui/frontend/tests/browser_accept_lib/suites/zones_quick.py` | 行为覆盖 | AC-01 ~ AC-09 | 新增操作列 76px、单 `⋯`、气泡/悬停/聚焦/宽限/回焦、定位回退、复制/催激活、右键菜单与键盘、卡片/摘要同源、深色/减少动效、390/320 覆盖 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py`、`directory.py`、`responsive.py`、`email.py`、`smoke.py`、`export.py` 等 | 定位器迁移 | AC-01、AC-05、AC-08 | 将直接点击行“详情/邮箱”链接改为先打开快捷菜单再选择同一动作；保留所有导航与筛选恢复断言 |
| 文档正本与变更规格 | 文档 | AC-10 | 同步 TABLE_DESIGN、DECISIONS、FEATURES、USAGE、frontend/README 与规格状态 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 JS 340.16 kB / gzip 103.86 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones`：通过；`--only zones`（采集截图）通过，新截图 `zones_row_quick_bubble_1440.png`、`zones_row_context_menu_1440.png`、`zones_row_quick_bubble_dark_1440.png`、`zones_row_quick_card_390.png`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only smoke,email,responsive,core,directory`：通过。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`（9/9 步骤 PASS：backend-unittest 370/370、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service、visual-accept、whitespace-tracked）。首次全量运行时 `test_zone_batch_tasks` 出现一次与本次改动无关的偶发失败，单独重跑、重跑 runner 与二次全量均通过。
  - 真实常驻实例只读走查（`http://localhost:8600/zones`）：进程 PID 14096（仅本机 127.0.0.1，无口令），`/api/v1/meta` 正常；页面加载最新资产 `assets/index-CQU26i6m.js` 与 `assets/index-CemXgdIn.css`，SPA 记录 50 行 DOM、50 个 `.row-quick-trigger`、0 个旧 `.zones-table .zone-actions`；只读点击首行 `⋯` 打开 `role="menu"` 气泡（动作顺序：详情/邮箱/复制域名/复制 NS/复制 Zone ID），Esc 关闭，无 `pageerror`、无后端写入。
- 未运行项与原因：Firefox/Safari、真实触屏硬件、读屏软件未实测（沿用项目浏览器验收环境说明）；真实实例仅做只读走查，未向真实 Cloudflare 账号提交写入。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本规格新增；旧直接点击 `[data-open-zone-detail]`/`[data-open-zone-email]` 行链接的 15 处浏览器断言已迁移为经行快捷菜单选择同动作（菜单项保留原 `data-open-zone-*` 定位属性但不直接常驻可见），其余断言未删弱。
- 反向检查：实现文件（`RowActionMenu.tsx`、`popover-position.ts`、`useAnchoredPopover.ts`、`ZonesPage.tsx`、`table-row-actions.css`、`table-sheets.css`、`zones.css`、`index.css`）、测试文件与文档修改均追溯到 AC-01 ~ AC-10 或明确测试迁移/样式清理理由。
