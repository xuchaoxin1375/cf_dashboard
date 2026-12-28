## site-probe-tab-memory 网站拨测工作区页签记忆与深链

### 状态

- 状态：IMPLEMENTED（全量 `tools/verify.ps1`、常驻实例只读走查与用户界面验收均已通过）
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：仅前端 `/probes` 工作区页签状态、URL 查询参数、浏览器本地偏好与键盘交互；不修改后端接口、状态机、数据库、轮次逻辑或 Cloudflare 调用链。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[USAGE.md](../USAGE.md)、[FEATURES.md](../FEATURES.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：解决拨测工作区刷新后回到第一个“站点清单”页签的问题，并让页签状态可刷新恢复、可收藏/深链打开且能被键盘正确切换。
- 用户/角色：在“拨测记录/出口配置”页签查看或维护配置的运维用户。
- 成功结果：
  - 在任一页签刷新页面或从侧栏重新进入 `/probes`，保持上次页签；无合法偏好时回到默认“站点清单”。
  - `拨测记录`/`出口配置` 写入 `?tab=runs`/`?tab=egress`，支持直接打开、收藏与刷新；默认“站点清单”保持裸 `/probes`（清理 `tab` 参数），保留其他查询参数。
  - 域名管理页“发送到网站拨测”弹窗的“打开网站拨测”入口显式进入站点清单，不受浏览器记住的其他页签影响。
  - 页签支持 `←`/`→`/`Home`/`End` 键盘切换与 roving tabindex，焦点落在目标页签。

### 范围

- 包含：`cf-site-probes-tab` 本地偏好与 `?tab=` URL 同步、非法值回退与 URL 规范化、运行时自动切回站点清单同样持久化、页签键盘导航、`ZonesPage` “打开网站拨测”显式目标、`probe` 与 `link` 浏览器验收、文档正本同步。
- 不包含：不持久化站点清单的搜索/筛选/排序/页码/勾选或轮次详情弹窗；不改变“拨测记录”与“出口配置”内部状态；不新增后端接口或数据库字段；不改变其他页面页签行为。
- 后续阶段：无。
- 支持范围：既有单机单用户 WebUI、桌面与窄屏断点、浅色/深色主题与隐私模式（`localStorage` 不可用时 URL 仍保持刷新后的页签）。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 页签仅允许 `sites`、`runs`、`egress`；URL `tab` 参数合法值优先于本地偏好，非法或缺失时依次回退 `localStorage` 值与 `sites`。
  - 切换页签使用 `replace` 更新当前历史记录，不增加浏览器后退步骤；其他查询参数与 hash 保留；`sites` 省略 `tab` 查询参数。
  - `localStorage` 键固定为 `cf-site-probes-tab`；读写异常（隐私模式/存储不可用）不阻断页面，URL 参数仍可保持刷新后的页签。
  - 进入 `/probes?tab=sites` 或从“打开网站拨测”进入时落到站点清单，更新本地偏好并规范化 URL 为 `/probes`。
  - 运行时自动切回站点清单（启动/重试轮次、添加/批量导入站点）与点击页签共用同一路径，状态、偏好与 URL 保持一致。
  - 页签 `role=tab`/`aria-selected`/`aria-controls` 与面板 `role=tabpanel` 保持；仅活动页签 `tabIndex=0`，其余为 `-1`；方向键循环切换并移动焦点，`Home`/`End` 移到首尾。
- 错误与恢复：非法 `?tab=` 被忽略并替换为已记住页签或默认站点清单；URL 或本地偏好都不可用时默认站点清单；不显示错误页。
- 质量目标：刷新后无站点清单页签闪烁；既有 390/768/1024/1440 与深色主题布局不变；页签切换不发出额外业务请求（仅目标面板自身查询）。
- Oracle：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“前端页面与联动”、[USAGE.md](../USAGE.md)“网站拨测”、用户需求（2026-12-28：刷新后记住当前页签并改进设计）。

### 验收条件

- AC-01 [MUST] Given 打开 `/probes` 默认站点清单，When 点击或键盘切换到“拨测记录”或“出口配置”，Then 对应页签 `aria-selected=true`、面板挂载，URL 分别为 `?tab=runs`/`?tab=egress`，`cf-site-probes-tab` 写入对应值；切回“站点清单”时 URL 清理 `tab` 参数。
- AC-02 [MUST] Given 当前位于“拨测记录”或“出口配置”，When 刷新页面，Then 刷新后仍停留在同一页签且面板可见，URL 与本地偏好一致；Given 浏览器记住某页签，When 直接打开裸 `/probes`，Then 恢复该页签并把 URL 规范化为带对应 `tab` 参数。
- AC-03 [MUST] Given 本地无偏好，When 直接打开 `/probes?tab=runs` 或 `/probes?tab=egress`，Then 直接进入指定页签并写入本地偏好；Given `?tab=unknown`，Then 回退已记住页签或默认“站点清单”并清理/修正 URL；Given 已记住“出口配置”，When 从域名管理页“发送到网站拨测”弹窗点击“打开网站拨测”，Then 进入 `/probes` 站点清单、偏好更新为 `sites`。
- AC-04 [MUST] Given 焦点位于页签，When 按 `→`/`←`/`Home`/`End`，Then 切换到对应页签并移动焦点，非活动页签不进入 Tab 顺序；给定运行时启动/重试轮次或添加站点，Then 自动回到站点清单且 URL/偏好同步，刷新后保持。
- AC-05 [MUST] Given 实现完成，When 运行前端构建、`probe`/`link` 浏览器组与全量 `tools/verify.ps1`，Then 全部通过；文档正本同步且常驻实例加载新构建完成只读走查。

### 设计说明（如适用）

- 设计文档：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)“前端页面与联动”补充页签状态规则；[USAGE.md](../USAGE.md) 与 [FEATURES.md](../FEATURES.md) 同步可见行为。
- 关键决策：
  - 页签是页面导航状态，用 URL 查询参数表达（可刷新、可收藏、可深链）并同步 `localStorage` 作为裸 `/probes` 与侧栏重入的偏好回退；URL 合法显式参数始终优先，避免双重来源冲突。
  - 默认“站点清单”不写 `tab=sites`，保持既有裸 `/probes` 地址稳定，并把显式 `?tab=sites` 规范化为 `/probes`；`replace` 更新避免在浏览器历史中堆叠页签记录。
  - 页签辅助函数独立到 `src/shared/siteProbeTabs.ts`，校验合法值、容错存储异常，并保留其他查询参数。
  - 域名管理“打开网站拨测”以 `?tab=sites` 表达明确目标，与“记住上次页签”不冲突。
  - 按 WAI-ARIA tabs 模式补齐 roving tabindex 与方向键/首尾键切换，复用导航按钮现有视觉，不新增样式或依赖。
- 替代方案与取舍：
  - 仅 `localStorage`：实现更少，但不能深链/收藏，且从“打开网站拨测”进入会继承旧页签；未采用。
  - 仅 URL 查询参数：刷新与深链可用，但从侧栏重新进入裸 `/probes` 不记得上次页签，隐私模式也只依赖 URL；未采用。
  - 持久化搜索/筛选/分页等整页状态：超出本次“刷新后页签被重置”的问题，会扩大状态恢复与回归面；留作后续独立需求。
- 失败与回滚：纯前端页签状态与查询参数，无后端/数据库/持久化格式变更；回退该前端改动即恢复原有默认页签行为；存储不可用时退化为 URL 与默认值。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01..AC-05 | 新增页签辅助函数与页面/入口实现，更新规格与设计正本 | 文档 diff | PASS |
| T-02 | AC-01..AC-04 | `npm --prefix webui/frontend run build`；`browser_accept.py --no-shots --only probe,link --timing` | 构建与浏览器组输出 | PASS |
| T-03 | AC-05 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；常驻实例只读走查 | 全量门禁输出、`serve-webui.ps1 -Status -RequireFresh -Port 8600`、实例走查脚本与截图 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户需求；SITE_PROBE_DESIGN.md 页签规则 | `src/shared/siteProbeTabs.ts`、`SiteProbesPage.tsx`（`selectTab`、页签按钮/键盘处理） | `probe` 组：默认页签状态、键盘 `→`/`End`/`Home`、URL 与 localStorage 同步 | 当前工作区 | PASS |
| AC-02 | 用户需求“刷新后记住” | `SiteProbesPage.tsx`（URL 优先 + `storedTab` 回退、规范化 effect） | `probe` 组：runs/egress 刷新保持、裸 `/probes` 恢复并规范化 URL | 当前工作区 | PASS |
| AC-03 | 深链与入口约定 | `SiteProbesPage.tsx`（非法参数回退/修正）、`ZonesPage.tsx`（`/probes?tab=sites`） | `probe` 组：深链 `?tab=runs`、`?tab=unknown` 回退；`link` 组：记住 egress 时从发送弹窗打开仍进站点清单 | 当前工作区 | PASS |
| AC-04 | WAI-ARIA tabs 模式；既有自动切回站点清单行为 | `SiteProbesPage.tsx`（roving tabindex、`handleTabKeyDown`、`selectTab("sites")` 调用点） | `probe` 组：非活动 tabindex、焦点跟随；既有轮次/添加流程测试保持通过 | 当前工作区 | PASS |
| AC-05 | SPEC_WORKFLOW 与交付门禁 | 文档正本、全量门禁、常驻实例 | `verify.ps1`（VERIFY PASS，含 `live-service`）、`serve-webui.ps1 -Status -RequireFresh -Port 8600` 与真实实例只读走查 | 当前工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 新增覆盖 | AC-01..AC-04 | 新增页签默认状态、键盘切换/焦点、刷新保持、裸 `/probes` 恢复、深链、非法参数回退断言；既有列偏好、流程、取消/重试与响应式断言未删弱 |
| `webui/frontend/tests/browser_accept_lib/suites/link.py` | 新增覆盖 | AC-03 | 在“打开网站拨测”前写入 egress 偏好，验证入口仍进入站点清单且偏好同步为 sites；既有三种发送动作断言保留 |
| `webui/frontend/src/shared/siteProbeTabs.ts` | 新增 | AC-01..AC-03 | 页签合法值校验、URL 参数读取、本地偏好读写与查询参数构造 |
| `webui/frontend/src/pages/SiteProbesPage.tsx`、`ZonesPage.tsx` | 行为 | AC-01..AC-04 | 页签状态来源、同步与键盘交互；“打开网站拨测”显式目标 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 测试基础设施 | AC-05（全量门禁稳定通过） | 全部验收组并行运行时，懒加载页面分块可能晚于顶栏壳层出现；landing 先 `wait_for_selector("[data-zones-page]", timeout=10_000)` 再断言，不删弱“默认落地页应显示域名管理”检查 |
| 文档正本（`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`webui/frontend/README.md`） | 文档同步 | AC-05 | 同步页签记忆、URL 参数、键盘行为与决策，不改接口契约 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `341.55 kB`（gzip `104.19 kB`），`SiteProbesPage` chunk `115.10 kB`（gzip `29.84 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only probe,link --timing` → `BROWSER PASS`（`probe` 28.17s、`link` 6.95s）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → exit `0`，`VERIFY PASS`（71.68s）；`backend-compile`/`backend-ruff`/`backend-unittest`/`backend-pyright`/`frontend-build`/`api-smoke`/`live-service`/`visual-accept`/`whitespace-tracked` 全部 PASS。`live-service` 报告端口 8600 最新、运行实例路由一致（113 个 METHOD/path）、SPA 首页正常；`visual-accept` 输出 `BROWSER PASS shots=disabled`（含 `probe`/`link`/`core` 全组）。前次全量运行在并行负载下暴露 `core` landing 懒加载竞态，已按上表补等待后复跑通过；一次后端 `test_zone_directory` 计时型用例在并行负载下偶发失败，单独及最终全量复跑均通过。
  - 常驻实例：`serve-webui.ps1 -Status -RequireFresh -Port 8600` → exit `0`；PID 36644，绑定 `127.0.0.1:8600`，配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`，免口令模式，入口 `http://localhost:8600/`。原 PID 15576 走查前已不在，按原参数重启后复核。只读走查（`C:/Users/Administrator/AppData/Local/Temp/opencode/real_probe_tab_memory_check.py`）返回 `ok=true`：初始 `sites` 且无查询参数；点击 `runs`/`egress` 刷新后仍保持并分别带 `?tab=runs`/`?tab=egress`；裸 `/probes` 恢复 `egress` 并规范化为 `?tab=egress`；`ArrowLeft`/`Home` 切换并移动焦点到对应页签，无 pageerror/console error；截图 `site_probes_tab_{runs,egress,sites}_real_1440.png`（位于 `C:/Users/Administrator/AppData/Local/Temp/opencode/`）。
- 未运行项与原因：无；用户界面验收已于 2026-12-28 确认通过。无后端/接口/数据库/部署变更。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建本记录；`probe.py`/`link.py` 新增页签断言，不改变既有测试预期；`core.py` 仅修复并行验收下 landing 懒加载等待竞态；无后端/API/数据库/门禁配置变更。
- 反向检查：`src/shared/siteProbeTabs.ts`、`src/pages/SiteProbesPage.tsx`、`src/pages/ZonesPage.tsx` → AC-01..AC-04；`tests/.../probe.py`、`tests/.../link.py` → AC-01..AC-04；`tests/.../core.py` → AC-05 全量门禁稳定性；文档正本与本记录 → AC-05。
