## table-selection-invert 主数据表反选动作与文案完整性

### 状态

- 状态：VERIFIED（自动化验证、真实实例只读走查与用户界面验收均已通过）
- 日期：2026-12-29
- 风险/等级：T2 / L2；理由与影响面：三张主数据表共用选择范围菜单与批量条的反选动作、标签/副文案、禁用原因位置、窄屏菜单滚动与批量条命名；不修改后端接口、数据结构或持久化。
- 采用方式：轻量；复用设计文档/契约：[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[ZONE_DETAIL_DESIGN.md](../ZONE_DETAIL_DESIGN.md)、[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)；前序规格：[table-selection-scope.md](table-selection-scope.md)。

### 目标与用户结果

- 目标：按 `admin-console-design` 最新表格选择作用域与选择范围菜单标准，补全反选动作并让用户在执行前清楚看到当前已选数、反选后的选中数、筛选外保留与禁用原因。
- 用户/角色：在域名管理、网站拨测站点清单或 DNS 记录表中筛选、跨页勾选后用“选择范围”或批量条执行反选的用户。
- 成功结果：
  - 选择范围菜单完整提供“全选当前筛选结果/取消当前筛选已选”“反选本页”“反选当前筛选结果”“全部反选（M-Y）”，筛选外存在已选时最后追加“仅选当前筛选结果（M）”。
  - “全部反选（M-Y）”括号显示扣除已选后的剩余未选数（即反选后筛选内选中数），副文案为“扣除已选 Y 条，选中其余 M-Y 条”，行为与反选当前筛选结果一致。
  - 所有菜单项按当前已选数给出结果副文案；禁用项在副文案位置只显示原因，不叠加普通副文案。
  - 批量条反选动作统一命名为“反选当前页（N）”，仍只切换当前页可选项并保留其他页与筛选外已选。
  - 菜单在窄屏或短视口下受视口约束，列表内部可滚动且方向键可滚动到禁用项/末项。

### 范围

- 包含：共享 `selection.ts` 的摘要规范化、菜单动作构造与文案；`SelectionScopeControl.tsx` 菜单渲染、禁用原因位置与焦点滚动；`table-selection.css` 菜单滚动与条目不收缩；三页批量条按钮命名；三张主表的 `pageSelectedCount` 接入；三张表文档、浏览器验收与截图。
- 不包含：新增接口或修改 `/api/v1/records/selection` 契约；修改选择集合运算语义（`toggle`/`invert`/`replace` 核心行为不变）；改变动作上限或原因气泡机制；弹窗内无分页紧凑表。
- 后续阶段：无。
- 支持范围：桌面 1440/1280/1024、窄屏 390/320 与短视口；Chromium 浏览器验收；浅色/深色与 `prefers-reduced-motion` 沿用现有验收。

### 约束与正确结果依据（Oracle）

- 作用域模型沿用 P/F/S：F = 当前列表与全部生效筛选下的完整结果（跨页、跨排序、不受仅看已选影响）；M = |F|；Y = |S ∩ F|；Z = |S ∖ F|；X = |S| = Y + Z；`M-Y` 为筛选内未选数，也是反选当前筛选结果后筛选内选中数。
- 菜单顺序固定：`全选当前筛选结果（M）`/`取消当前筛选已选（M）`（两态）、`反选本页（N）`、`反选当前筛选结果（M）`、`全部反选（M-Y）`，仅 Z > 0 时最后追加 `仅选当前筛选结果（M）`。
- 标签括号默认保持作用域总数；副文案规则：全选显示筛选内已选与新增选中数，全选态显示全部取消与保留筛选外已选；反选本页/反选当前筛选结果显示当前已选与取消/其余选中数（已选 0 显示将选中全部，已全选显示将全部取消）；全部反选固定副文案 `扣除已选 Y 条，选中其余 M-Y 条`；仅选显示 `将移除筛选外已选 Z 条`。
- 全部反选与反选当前筛选结果行为一致：只对 F 逐项取反，取消已选 Y 条、选中其余 M-Y 条，保留筛选外已选 Z 条；动作执行期间与现有本地/服务端快照路径共用同一回调。
- 异常计数夹取：Y 限制在 `[0, M]`、Z 与页已选/页总数不小于 0 且页已选不超过页总数，不显示负数；摘要总数按规范后的 `Y + Z` 呈现。
- 禁用项保持可聚焦 `aria-disabled="true"` 且在副文案位置只显示原因文本，不渲染普通副文案；点击/Enter/Space 不执行、不发请求、不关闭菜单。
- 批量条按钮文案统一为 `反选当前页（N）`，只切换当前页 P 并保留其他页与筛选外已选；空页/锁定原因仍按原机制禁用并给出可读原因。
- 菜单最大高度受视口约束，列表区域 `overflow-y: auto`，条目不因 flex 压缩；方向键/Home/End 聚焦时滚动到可见位置。
- Oracle：`admin-console-design` 的 `SKILL.md`、`references/table-selection-scope.md`、`references/feature-patterns.md`（工具栏选择范围菜单）与 `references/tables.md`（表结构与选择）；本项目 [TABLE_DESIGN.md](../TABLE_DESIGN.md)“选择作用域与跨页选择”。

### 验收条件

- AC-01 [MUST] Given 三张主表任一选择范围菜单，When 打开菜单，Then 按固定顺序显示全选/取消当前筛选结果、反选本页、反选当前筛选结果、全部反选（M-Y），仅 Z > 0 时最后显示仅选当前筛选结果（M）；全部反选括号为 M-Y，副文案精确为“扣除已选 Y 条，选中其余 M-Y 条”，行为同反选当前筛选结果且保留 Z。
- AC-02 [MUST] Given Y=0、0<Y<M、Y=M 与 Z>0 等状态，When 查看菜单各项，Then 标签括号使用正确作用域总数/剩余数，副文案按规则显示当前已选与结果；异常 Y/Z/页计数被夹取且无负数；禁用项保留 `aria-disabled` 并在副文案位置只显示原因，不显示普通副文案，键盘可聚焦读取原因且 Enter/Space 不执行。
- AC-03 [MUST] Given 三张主表存在已选集合，When 查看并操作批量条反选动作，Then 文案为“反选当前页（N）”，只切换当前页 P 并保留其他页与筛选外已选；当前页无可选项或锁定状态仍禁用并显示原因。
- AC-04 [MUST] Given 1001 条域名已选 10 条、本地 201 条记录、服务端 620 条筛选记录与失败重试场景，When 使用全部反选/反选本页/反选当前筛选结果，Then 菜单文案、实际选中数与摘要一致：1001 条部分已选时显示 `全部反选（991）`，点击后选中 991 条；服务端选择快照仍只带筛选参数，失败保留原 S 可重试；反选当前页保留其他页已选。
- AC-05 [MUST] Given 390×900 与 390×360 短视口，When 从“更多操作”打开锚定菜单并导航到末项，Then 菜单不越出视口、不被裁剪，列表内部可滚动且焦点末项可见；Esc/动作关闭回焦正确；三张主表页面无横向溢出。
- AC-06 [MUST] Given 本次改动，When 运行构建、受影响浏览器验收、全量 `tools/verify.ps1` 与真实实例只读走查，Then 全部通过；`TABLE_DESIGN.md`、`DECISIONS.md`、`ZONE_DETAIL_DESIGN.md`、`SITE_PROBE_DESIGN.md`、`frontend/README.md`、`FEATURES.md`、`USAGE.md` 等文档与实现一致；截图在过渡动画结束后采集。

### 设计说明

- 设计文档/ADR：[TABLE_DESIGN.md](../TABLE_DESIGN.md) 与 [DECISIONS.md](../DECISIONS.md)。
- 参考实现与复用清单：
  - 参考实现：现有 `components/table/selection.ts`、`SelectionScopeControl.tsx`、`styles/table-selection.css` 与三页现有工具栏/批量条接线；`admin-console-design` 最新选择范围菜单规则与表格工作台参考。
  - 复用原语：`AnchoredPopover`、共享选择纯函数、`ReasonTooltipButton`、既有 `data-selection-scope-action` 约定和批量条 `ReasonTooltipButton`；不新增近似菜单或私有表格样式。
  - 差异与取舍：在现有菜单中追加“全部反选”动作并统一副文案与禁用原因位置；批量条反选改名“反选当前页”；菜单列表增加 flex 约束与焦点滚动。无新模块，无需机制图。
- 替代方案：将“全部反选”合并为“反选当前筛选结果”的不同文案会丢失 skill 明确要求的并列入口与剩余未选数可见性，因此保留两个动作但共用同一回调。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01/02 | 扩展 `selection.ts` 摘要规范化与五动作构造/文案；调整 `SelectionScopeControl.tsx` 禁用原因位置与焦点滚动、`table-selection.css` 滚动/条目不收缩 | `npm --prefix webui/frontend run build`；浏览器 `directory`/`probe`/`core` | `webui/frontend/src/components/table/selection.ts`、`SelectionScopeControl.tsx`、`webui/frontend/src/styles/table-selection.css` | PASS |
| T-02 | AC-03/04 | 三页接入 `pageSelectedCount`，批量条文案改为“反选当前页（N）”；新增/更新浏览器验收覆盖 1001 条 10/991 反选、201 条本地、620 条服务端快照/失败重试与 390x360 菜单滚动 | 浏览器 `core`/`zones`/`directory`/`probe` | `ZonesPage.tsx`、`SiteProbesPage.tsx`、`ZoneDetailPage.tsx`、`BulkMode.tsx`、`tests/browser_accept_lib/suites/` | PASS |
| T-03 | AC-05/06 | 同步文档与规格，采集动画结束后的新截图，运行全量 `tools/verify.ps1` 并做真实实例只读走查 | 验证记录与截图 | 文档正本、`webui/frontend/README.md`、`webui/specs/table-selection-invert.md` | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | admin-console-design 选择范围菜单动作顺序/全部反选公式 | `selection.ts`、`SelectionScopeControl.tsx` | 浏览器 `probe`/`directory` 菜单项顺序与全部反选文案；`core` 201/1001 与服务端 100 全部反选点击结果 | 2026-12-29 工作区 | PASS |
| AC-02 | 选择范围菜单标签括号/副文案/禁用原因/计数夹取 | `selection.ts`（`normalizeSelectionSummary`、`buildSelectionScopeActions`）、`SelectionScopeControl.tsx` | 浏览器 `directory` 禁用反本页原因仅占副文案、`core` Y=0/部分/全选推导文案；代码夹取逻辑 | 2026-12-29 工作区 | PASS |
| AC-03 | 批量条“反选当前页（N）”与只切换 P | `ZonesPage.tsx`、`SiteProbesPage.tsx`、`BulkMode.tsx` | 浏览器 `zones`/`probe`/`core` 批量条文案与反选当前页保留其他页已选断言 | 2026-12-29 工作区 | PASS |
| AC-04 | 1001/201/620 数据场景与本地/服务端快照 | `ZoneDetailPage.tsx`、`selection.ts`、`core.py` | 浏览器 `core` 1001 条已选 10→全部反选 991→清除；201 本地全部反选；620 服务端全部反选/失败保留/重试 520 剩余 | 2026-12-29 工作区 | PASS |
| AC-05 | 菜单视口约束、内部滚动、焦点可见、无横向溢出 | `SelectionScopeControl.tsx`、`table-selection.css`、`zones.py` | 浏览器 `zones` 390 菜单锚定、390x360 滚动与 End 末项可见、Esc 回焦；全量视觉组无横滚 | 2026-12-29 工作区 | PASS |
| AC-06 | SPEC_WORKFLOW 验证与文档同步 | 文档正本、测试与本规格 | `tools/verify.ps1 -Jobs 2` 全量 9/9 PASS、截图验收、真实实例 8600 只读走查 | 2026-12-29 工作区 | PASS（待用户验收） |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为覆盖扩展 | AC-01/02/03/04 | 本地 201 条改为用全部反选选取并验证全选态文案；服务端 620 条初始用全部反选并验证失败重试 100/520 文案；1001 条新增已选 10→全部反选 991 与菜单文案；新增反选当前页批量条文案断言；保留原超限/快照断言强度 |
| `webui/frontend/tests/browser_accept_lib/suites/directory.py` | 行为覆盖扩展 | AC-01/02 | 选择范围菜单增加 5 项顺序、全部反选文案、仅选移除文案与禁用原因替换副文案断言；保留键盘/回焦/仅选行为 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为覆盖扩展 | AC-01/03 | 菜单增加全部反选与副文案/顺序断言，End 焦点改为 `invert-all-filtered`；批量条文案改“反选当前页（1）” |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为覆盖扩展 | AC-03/05 | 批量条文案改“反选当前页（3）”；新增 390 选择范围菜单锚定、390x360 内部滚动/End 焦点可见/Esc 回焦更多断言 |
| `webui/specs/table-selection-invert.md` | 新增规格 | AC-06 | 记录本次反选优化范围、AC、RTM 与验证证据 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 JS 340.18 kB / gzip 103.85 kB，预算 450 kB / 140 kB；`ZonesPage` 296.22 kB、`ZoneDetailPage` 60.53 kB、`SiteProbesPage` 123.96 kB）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only zones --jobs 1`（含截图）：`BROWSER PASS`，包含 390×900 菜单锚定与 390×360 短视口内部滚动/End 末项可见/Esc 回焦验证；截图 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_asyvbm08`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only core,directory,probe,zones --jobs 2`：`BROWSER PASS`（全部受影响组通过）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only core,directory,probe --jobs 2`（含截图）：`BROWSER PASS`，截图 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_ls281sv_`；验证 1001 条已选 10→全部反选 991→清除、201 条本地全部反选/全选态文案、620 条服务端全部反选/失败保留/重试 520 剩余与 200/500/1000 上限气泡未回归。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -Jobs 2`：`VERIFY PASS`，9/9 步骤通过、退出码 0、总耗时 91.34s；backend-unittest 374/374、backend-compile、backend-ruff、backend-pyright（0 errors）、frontend-build、api-smoke、live-service（8600 最新、路由一致 114 个 METHOD/path、SPA 正常）、visual-accept 11 组全部通过（89.52s，零 `pageerror` 失败）、whitespace-tracked。
  - 真实常驻实例：`serve-webui.ps1 -Restart -Port 8600` 按当前模式重启为 PID 43424（`127.0.0.1`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`、未设口令、保持运行）；独立调用 `-Status -RequireFresh -Port 8600` 退出码 0。只读浏览器走查 `/zones`：选择范围菜单 4 个动作 `toggle-filtered`/`invert-page`/`invert-filtered`/`invert-all-filtered`，含 `全部反选（…）` 与 `扣除已选…` 副文案，Esc 回焦触发按钮；`/probes` 菜单同为 4 个动作且含全部反选；控制台 `errors=[]`；未执行 Cloudflare 写入。
  - 关键验收截图（临时证据目录 `C:/Users/Administrator/AppData/Local/Temp/opencode/table-selection-invert-evidence`）：`zones_selection_scope_filtered_1440.png`（筛选外已选、全部反选与仅选共 5 项、禁用反本页原因替换副文案）、`zones_invert_all_partial_1440.png`（1001 条已选 10 条：`全部反选（991）` 与 `扣除已选 10 条，选中其余 991 条`）、`records_selection_scope_1440.png`、`probe_selection_scope_1440.png`、`zones_selection_scope_1440.png`、`zones_selection_scope_390.png`（窄屏完整四项）、`zones_selection_bulk_card_1440.png`（批量条“反选当前页（3）”）。
- 未运行项与原因：真实触屏硬件、读屏软件、Firefox/Safari 未实测；真实 Cloudflare 写入未执行。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本变更替代前序规格 [table-selection-scope.md](table-selection-scope.md) 中反选入口与批量条命名相关描述；旧证据保留为历史，受影响浏览器断言与文档已同步，并为新动作补齐 1001/201/620 与短视口滚动覆盖。
- 反向检查：全部源码、测试、夹具与文档改动均对应当前 AC-01 至 AC-06 或已登记的测试基础设施理由；未提交，既有未跟踪用户文件 `webui/frontend/prototype/site-probes-redesign.html` 保持不变。
