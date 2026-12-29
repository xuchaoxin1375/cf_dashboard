## zones-more-popover 工具栏“更多操作”桌面锚定气泡与悬停预览

### 状态

- 状态：VERIFIED
- 日期：2026-12-29
- 风险/等级：T2 / L2；理由与影响面：`/zones` 工具栏共享浮层 `ToolbarMoreSheet`、`AnchoredPopover` 扩展与 `table-sheets.css`，仅前端交互/样式与浏览器验收，不改后端、API 契约、数据或权限。
- 采用方式：轻量；复用设计文档/契约：`webui/TABLE_DESIGN.md`、`admin-console-design/references/feature-patterns.md`（工具栏“更多操作”的响应式承载）、`adaptive-responsive-guide/references/patterns.md`、`frontend-design/references/modal-window.md`、`web-animation-guide/references/overlay-sequence.md`。

### 目标与用户结果

- 目标：按最新 `admin-console-design` 规范改造表头上方“更多”的设计规范与实现，桌面端由居中贴底模态弹窗改为锚定“更多”按钮的非模态气泡，并支持悬停预览、点击固定与完整焦点/交接语义。
- 用户/角色：在桌面浏览器操作域名管理页表格或卡片列表的用户；窄屏/触屏用户保持既有底部弹窗体验。
- 成功结果：桌面点击、键盘或鼠标悬停均可打开“更多操作”气泡，悬停不抢焦点且可跨间隙移入，点击固定后不因移出关闭；窄屏仍弹出原生模态底部弹窗；跨断点直接关闭当前浮层；内容与动作同源。

### 范围

- 包含：`ToolbarMoreSheet` 视口分流、桌面锚定气泡与指针/焦点事件、约 120ms 悬停展开/约 200ms 宽限收起、点击固定、跨断点关闭与定时器清理、`AnchoredPopover` 的 `panelRef`/指针事件扩展、桌面样式、受影响浏览器测试（`zones`/`core`/`directory`）与正本文档同步。
- 不包含：其它表格工具栏引入“更多操作”浮层；后端接口或数据变更；触屏硬件、读屏软件、Firefox/Safari 实测。
- 后续阶段：无。
- 支持范围：Chromium 浏览器验收与构建；桌面 `>800px`、窄屏 `≤800px`；项目既有 Chromium Playwright 与真实常驻实例只读走查。

### 约束与正确结果依据（Oracle）

- 视口断点：沿用项目 `useViewMode` 的 `DEFAULT_NARROW_VIEW_QUERY`（`(max-width: 800px)`）；工具栏容器分档只决定动作行内或收纳，不决定浮层外壳。
- 桌面外壳：`>800px` 使用 `.popover-panel.toolbar-more-popover`（`role="dialog"`、无 `aria-modal`、`360px`、`position: fixed`、portal 到 `body`、箭头指向、上下翻转/视口夹取/推开抽屉避让、固定标题/摘要/关闭与唯一 `.toolbar-more-body` 正文滚动），不渲染桌面 `dialog.table-sheet.toolbar-sheet`。
- 窄屏外壳：`≤800px` 保持原生 `<dialog>` 模态底部弹窗（遮罩、焦点圈定、正文内滚、退出动画与 `onExited` 回焦后执行动作）。
- 悬停：只对 `pointerType === "mouse"` 生效，触屏/笔不触发；约 `120ms` 展开预览且不抢焦点，移入气泡保持，移出按钮与气泡约 `200ms` 宽限收起；预览已展开时点击“更多”转固定而非收起，固定再点才关闭且不因移出关闭。
- 键盘与焦点：点击/键盘打开为固定态且焦点进入面板容器（`tabIndex={-1}`），Tab 可达关闭与控件；`Esc`/关闭按钮/选择动作回焦“更多”，点外/焦点移出关闭不抢焦点；选择动作先关闭浮层并回焦“更多”，再执行目标动作一次（桌面即时关闭，窄屏保留退出交接）。
- 跨断点：展开期间（固定或预览）跨过 `800px` 直接关闭当前浮层，不瞬切换壳或双挂载；关闭/卸载清理悬停定时器。
- 同源：两种外壳共用摘要、分区、动作项与动作源；无内容/单动作回放规则保持。
- 错误与恢复：Esc、关闭按钮、点外、焦点移出、触控与跨断点路径均可关闭且无残留；动作仅执行一次，target 面板/弹窗继续以“更多”为锚点。
- Oracle：`webui/TABLE_DESIGN.md` 单行自适应工具栏与验收清单；`admin-console-design/references/feature-patterns.md`；`frontend-design/references/modal-window.md`；`web-animation-guide/references/overlay-sequence.md`。

### 验收条件

- AC-01 [MUST] Given `1440×1000` 桌面视口 `/zones` 表格视图，When 点击或键盘打开“更多”，Then 渲染锚定气泡（`360px`、`role=dialog`、无 `aria-modal`、固定定位/箭头/下方展开、头与摘要固定且正文唯一滚动、视口内无页面横滚），不渲染 `dialog.table-sheet.toolbar-sheet`；触发按钮 `aria-expanded=true` 且 `aria-controls` 指向面板；焦点进入面板容器，Tab 到关闭按钮，`Esc` 与关闭按钮回焦“更多”。
- AC-02 [MUST] Given 桌面精确鼠标或触屏/笔指针，When 悬停/移入/移出“更多”与气泡、悬停后点击触发按钮，Then 约 `120ms` 延迟且 `40ms` 不提前展开、预览不抢焦点、移入保持、移出保留宽限后关闭、触屏不触发；预览时点击转固定且移出 280ms 不关闭，再次点击关闭；点外关闭不抢焦点。
- AC-03 [MUST] Given 桌面气泡与窄屏底部弹窗，When 执行动作或打开目标浮层，Then 两种外壳的摘要、分区与动作源一致；桌面选择动作立即关闭并回焦“更多”后执行一次，窄屏保留退出动画→卸载回焦→执行不回归；`cardView` 排序/卡片显示/视图切换等直接控件仍生效并关闭。
- AC-04 [MUST] Given 浮层固定或悬停预览展开时视口跨过 `800px` 断点，When 视口变窄/变宽或再次打开，Then 当前浮层直接关闭且不瞬切/双挂载，无残留 dialog/popover，`aria-expanded` 为 false；`801px` 打开为气泡、`800px` 打开为模态底部弹窗。
- AC-05 [MUST] Given 本次改动，When 运行前端构建、受影响浏览器组与 `tools/verify.ps1`，Then 构建与测试通过，入口体积不超预算；`TABLE_DESIGN.md`、`frontend/README.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md` 与本记录同步。

### 设计说明（如适用）

- 设计文档/ADR：`webui/TABLE_DESIGN.md`、`webui/DECISIONS.md`。
- 机制图/关键决策/替代方案/失败与回滚：`ToolbarMoreSheet` 以受控 `open` 表示固定态、内部 `previewOpen` 表示悬停预览，`isNarrow = useMediaQuery(DEFAULT_NARROW_VIEW_QUERY)` 决定外壳；桌面复用 `AnchoredPopover`（新增可选 `panelRef` 与 `onPointerEnter`/`onPointerLeave`），窄屏继续复用 `BottomSheetDialog`；`openModeRef` 与 `breakpointClosing` 共同阻止跨断点瞬时渲染另一外壳；`focusin`/`pointerenter`/`pointerleave` 与 120/200ms 定时器驱动预览、固定、焦点移出与清理；未采用桌面底部弹窗或第三套浮层实现。回滚为恢复 `ToolbarMoreSheet` 统一 `BottomSheetDialog` 渲染与既有测试定位器。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 共享浮层与样式：AnchoredPopover 扩展、ToolbarMoreSheet 视口分流/悬停/固定/交接、table-sheets.css | AC-01, AC-02, AC-03, AC-04 | `npm --prefix webui/frontend run build`；浏览器 `zones` 桌面气泡与悬停、`zones` 390/800/801 断点、`core`/`directory` 动作交接与重置排序 | 构建通过（入口 340.18 kB / gzip 103.85 kB，预算 450/140）；`browser_accept.py --no-shots --only zones`、`--only core,directory,responsive` 均 BROWSER PASS | PASS |
| T-02 浏览器验收更新与新增：`zones.py` 桌面更多浮层测试与宽度 800/801 断言；`core.py`/`directory.py` 定位器按视口分支 | AC-01..AC-04 | 同上浏览器组 | 同 T-01 浏览器输出；`webui/frontend/tests/browser_accept_lib/suites/{zones,core,directory}.py` | PASS |
| T-03 正本同步：`TABLE_DESIGN.md`、`frontend/README.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md` 与本变更记录 | AC-05 | 文档审阅与空白/链接检查 | 对应文档、[zones-more-popover.md](zones-more-popover.md)；`verify.ps1` whitespace-tracked PASS | PASS |
| T-04 全量验证与真实实例只读走查 | AC-05 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；真实入口 `/zones` 桌面 1440 与窄屏 390 只读走查 | `verify.ps1` 9 步全 PASS（visual-accept 11 组全 PASS，live-service 端口 8600 最新/114 路由一致/SPA 200）；只读走查见下 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | TABLE_DESIGN.md；feature-patterns.md 工具栏“更多操作” | `ToolbarMoreSheet.tsx`、`AnchoredPopover.tsx`、`table-sheets.css` | browser `zones` 桌面更多操作首段（语义/几何/焦点/关闭按钮/点外） | 2026-12-29 工作区；`zones` BROWSER PASS；verify.ps1 PASS | PASS |
| AC-02 | modal-window.md 视口分流与混合触发；feature-patterns.md | `ToolbarMoreSheet.tsx` | browser `zones` 悬停延迟/跨间隙/宽限/固定/触屏 | 2026-12-29 工作区；`zones` BROWSER PASS | PASS |
| AC-03 | feature-patterns.md；overlay-sequence.md 更多操作交接 | `ToolbarMoreSheet.tsx` | browser `zones`/`directory`/`core` 动作交接与回归 | 2026-12-29 工作区；三组 BROWSER PASS + verify.ps1 visual 11 组 PASS | PASS |
| AC-04 | table-to-card.md；patterns.md 视口决定外壳 | `ToolbarMoreSheet.tsx` | browser `zones` 跨断点关闭与 800/801 断点分支 | 2026-12-29 工作区；`zones` BROWSER PASS | PASS |
| AC-05 | AGENTS.md 验证入口；SPEC_WORKFLOW.md | 文档与测试文件 | 构建 + `verify.ps1` + 真实实例只读走查 | 2026-12-29 工作区；9 步 PASS + 真实实例只读走查 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为 + 新增覆盖 | AC-01..AC-04 | `open_more` 按视口选择桌面气泡或窄屏 dialog；新增桌面气泡语义/几何/焦点/悬停/固定/跨断点测试；801/800 断点断言更新为对应外壳；既有断言保持 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为（定位器） | AC-03 桌面动作交接 | `reset_zone_sort` 在桌面定位 `.popover-panel.toolbar-more-popover`，窄屏回退 `dialog`；重置排序结果断言未变 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为（定位器） | AC-03 桌面/窄屏动作交接 | `open_zones_more` 按视口选择外层；按清单勾选、仅看已选与 390 布局断言保持 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过；入口 JS 340.18 kB（gzip 103.85 kB），预算 450 kB / gzip 140 kB。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones`：`BROWSER PASS`；新增桌面更多浮层分段通过（2.81s），全组 45.04s。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only core,directory,responsive`：三组全部 `exit=0`，`BROWSER PASS`（core 42.86s / directory 42.15s / responsive 16.97s）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤 PASS（backend-unittest 374/374；visual-accept 11 组全 PASS，88.56s；live-service：端口 8600 最新、114 个 METHOD/path 路由一致、SPA 首页正常；总耗时 90.38s）。
- 真实实例只读走查：`serve-webui.ps1 -Status -RequireFresh` 通过（PID 43424，`http://localhost:8600/`，绑定 `127.0.0.1`，未设口令，原配置/模式未变）。Playwright 只读加载 `/zones`：1440×1000 默认表格 50 行；悬停 40ms 面板数 0，随后展开且焦点未被抢；点击固定后焦点在面板容器；气泡宽 360、位置 `1068–1428`、`role=dialog`、无 `aria-modal`、placement=below、正文 `overflow-y=auto`、桌面 `dialog.table-sheet.toolbar-sheet` 数量 0、页面无横向溢出；Esc 关闭回焦“更多”。390×900 重新加载后默认卡片，点击打开原生模态底部弹窗（`aria-modal=true`、`:modal=true`、正文可滚、无页面横滚），Esc 关闭回焦“更多”。全程只读 GET，非 GET 请求 0，控制台/`pageerror` 0；截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/zones-more-hover-1440.png`、`zones-more-fixed-1440.png`、`zones-more-sheet-390.png`。
- 未运行项与原因：真实触屏硬件、读屏软件与 Firefox/Safari 未实测（环境仅 Chromium 自动化）；已用 `pointerType` 判定与合成触屏事件覆盖悬停排除逻辑。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新增本变更记录；历史记录 [zones-card-view-summary-drawer.md](zones-card-view-summary-drawer.md) 中“更多操作弹窗”外壳描述由本记录替代，其余规则继续有效；浏览器测试与构建结果在最终版本上重跑。
- 反向检查：变更文件均映射到 AC——`AnchoredPopover.tsx`/`ToolbarMoreSheet.tsx`/`table-sheets.css` → AC-01..AC-04；`zones.py`/`core.py`/`directory.py` → AC-01..AC-04；`TABLE_DESIGN.md`/`frontend/README.md`/`DECISIONS.md`/`FEATURES.md`/`USAGE.md`/本记录 → AC-05；未改动后端、API 契约或数据结构；`webui/frontend/prototype/` 下既有未跟踪用户文件未触碰。
