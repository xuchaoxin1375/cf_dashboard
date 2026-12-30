## stale-chunk-auto-reload 旧标签页懒加载失败自动刷新

### 状态

- 状态：VERIFIED（2026-12-30 用户验收通过并确认提交；自动刷新、冷却兜底与真实实例验证完成）
- 日期：2026-12-30
- 风险/等级：T1 / L1；理由与影响面：仅前端入口基础模块、全局错误边界与历史分析图表错误边界；不改后端、接口契约、数据或权限。
- 采用方式：轻量；复用设计文档/契约：[frontend/README.md](../frontend/README.md)、[FEATURES.md](../FEATURES.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)

### 目标与用户结果

- 目标：前端重新构建部署后，仍在旧标签页中的用户切换到懒加载路由或组件时，旧构建的异步 chunk 已不存在，当前只显示“页面渲染失败”与手动按钮，不会自动恢复。
- 用户/角色：在单机或局域网打开 WebUI 标签页，期间服务端前端构建更新（如重启或重新部署）的运维使用者。
- 成功结果：旧标签页触发旧 chunk 加载失败时自动刷新一次并加载新构建页面；若刷新后仍失败（部署损坏、离线或缓存未更新），不循环刷新，保留现有失败界面与“重新加载”按钮；非 chunk 加载类渲染错误不自动刷新。

### 范围

- 包含：前端 chunk 加载错误识别、`sessionStorage` 单次冷却防循环、`vite:preloadError` 与全局/图表错误边界触发自动刷新、浏览器验收 `reload` 分组与文档同步。
- 不包含：主动轮询新版本或定时强制刷新页面；离线缓存/PWA 缓存策略；后端静态资源响应头与缓存策略调整；非 chunk 类渲染异常恢复。
- 后续阶段：无。
- 支持范围：现有 React/Vite 构建产物与支持 `sessionStorage`、ES module 动态导入的现代浏览器；跨平台同现有 WebUI。

### 约束与正确结果依据（Oracle）

- 状态/数据不变量：不修改业务数据、认证状态或路由参数；刷新保留当前 URL 与查询参数。
- 错误与恢复：仅识别动态导入/chunk 预加载错误（如 `Failed to fetch dynamically imported module`、`Failed to load module script`、`Unable to preload CSS` 等）并自动刷新；同一标签页 15 秒冷却窗口内最多自动刷新一次，第二次失败展示现有失败页且不继续自动刷新；`sessionStorage` 不可用时跳过自动刷新；手动“重新加载”始终可用；普通渲染错误走原错误边界，不刷新。
- 质量目标：不新增依赖、不改变入口构建体积门禁（仍满足 ≤450 kB min / ≤140 kB gzip）；不引起旧标签页无限刷新循环。
- Oracle：用户 2026-12-30 截图反馈 `Failed to fetch dynamically imported module: http://localhost:8600/assets/Advanced-BZcx2Jq8.js` 与“没有自动刷新吗?”；[frontend-qa](../../../Users/Administrator/.config/opencode/skills/frontend-qa/SKILL.md) 对生产构建更新后旧标签页懒加载 chunk 404/动态导入失败应提供预加载失败兜底的诊断要求；Vite `vite:preloadError` 生命周期约定。

### 验收条件

- AC-01 [MUST] Given 旧标签页引用的异步 chunk 已随新构建下线，When 用户进入依赖该懒加载 chunk 的路由或组件且首次请求失败，Then 页面自动刷新一次并加载新构建，目标路由正常渲染，无需手动点击“重新加载”。
- AC-02 [MUST] Given 自动刷新后同一 chunk 仍加载失败，When 页面再次触发该懒加载，Then 15 秒冷却内不再次自动刷新，显示现有“页面渲染失败”错误页与错误信息，并保留“重新加载”按钮；手动点击后可再次加载。
- AC-03 [MUST] Given 页面发生非动态导入类渲染异常，When 全局错误边界捕获，Then 不自动刷新，仍显示错误页与手动按钮。
- AC-04 [MUST] Given 实现完成，When 运行前端构建与浏览器验收 `reload` 分组、`tools/verify.ps1` 全量验证和真实常驻实例只读走查，Then 构建与门禁通过、真实实例加载新构建且页面正常；同步 `frontend/README.md`、`FEATURES.md` 与本记录。

### 设计说明（如适用）

- 设计文档/ADR：无独立设计文档；恢复策略集中在 `src/shared/staleChunkReload.ts`，由入口安装 `vite:preloadError` 监听，并由全局 `ErrorBoundary` 与 `SiteProbeAnalyticsPanel` 的图表边界兜底调用。
- 机制图/关键决策/替代方案/失败与回滚：裁剪理由为单文件前端恢复逻辑、无跨模块契约。选用“首次失败自动刷新一次 + `sessionStorage` 15 秒冷却”，而非主动轮询新版本（会打断正在编辑或填写表单的用户），也非每次失败无保护刷新（部署异常时会无限循环）。冷却时间戳不因一次成功挂载而清除，确保刷新后立刻再次失败时能进入手动兜底；15 秒后若再次发生新部署导致的 chunk 失败仍可自动恢复。失败回滚为删除辅助模块调用并恢复原错误边界即可。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03 | `npm --prefix webui/frontend run build`；`uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only reload --no-shots` | 命令输出、`webui/specs/stale-chunk-auto-reload.md` | DONE |
| T-02 | AC-04 | `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`；真实实例只读走查 `http://localhost:8600/advanced/provision` | 命令输出与验收记录 | DONE |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户截图与反馈；Vite `vite:preloadError` | `src/shared/staleChunkReload.ts`、`src/main.tsx`、`src/components/ErrorBoundary.tsx`、`src/components/site-probes/SiteProbeAnalyticsPanel.tsx` | `reload` 浏览器组首次 chunk 失败自动刷新场景 | `2026-12-30` 构建 `index-DKHrhKPC.js` | PASS |
| AC-02 | 防循环约束 | `src/shared/staleChunkReload.ts` | `reload` 浏览器组持续失败冷却与手动重载场景 | `2026-12-30` 构建 `index-DKHrhKPC.js` | PASS |
| AC-03 | 现有错误边界行为 | `src/components/ErrorBoundary.tsx` | 代码检查与非 chunk 错误不刷新分支 | `2026-12-30` | PASS（代码检查） |
| AC-04 | 项目交付门禁 | 文档与测试 | 构建、`tools/verify.ps1`、真实实例走查 | `2026-12-30` | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept_lib/suites/reload.py`、`suites/__init__.py`、`cli.py`、`browser_accept.py` | 新增覆盖 | AC-01、AC-02 | 新增 `reload` 浏览器验收组，模拟旧 chunk 返回 HTML 与持续失败；不改弱既有断言 |
| `webui/frontend/README.md` | 行为/测试说明 | AC-04 | 同步恢复行为与 `reload` 测试组说明 |
| `webui/FEATURES.md` | 行为基线 | AC-04 | 同步失败恢复行为 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build` → 通过，入口 JS `343.17 kB`（gzip `104.92 kB`，预算 `450 / 140 kB`）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only reload --no-shots --timing` → `BROWSER PASS shots=disabled`，`reload` 耗时 `4.10s`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` 两次运行（`frontend-build`、`visual-accept` 含 `reload` 组 `BROWSER PASS shots=disabled`、`api-smoke`、`live-service`、`backend-pyright`、`backend-ruff`、`backend-compile`、`whitespace-tracked` 均通过；`live-service`：端口 8600 最新，运行实例路由一致，SPA 首页正常）均为 8/9 步通过；唯一失败是 `backend-unittest` 并行运行时无关移除任务的耗时断言（首次为 `tests.test_zone_list_removal_tasks` 2 项，第二次为 `tests.test_zone_removal_tasks` 1 项），对应文件单独运行分别 `Ran 8 tests ... OK` 与 `Ran 9 tests ... OK`。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 1` → 串行复跑全部后端用例 `Ran 390 tests in 40.590s ... OK`（390/390 通过），确认上述并行失败与本次前端改动无关。
  - 真实常驻实例只读走查：`http://localhost:8600/advanced/provision` 无头浏览器加载新入口 `index-DKHrhKPC.js`，`.advanced-page` 渲染、页面标题正常、请求方法仅 `GET`、控制台错误 0。
- 未运行项与原因：无；未触发任何真实 Cloudflare 写操作。`tools/verify.ps1` 的 `backend-unittest` 并行步骤受无关耗时断言抖动影响，已用全量串行运行补齐通过证据。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：首次实现与构建后按上述命令重验；旧证据不适用。
- 反向检查：全部变更文件可追溯到 AC-01～AC-04；`cli.py`/`suites/__init__.py`/`browser_accept.py` 的改动物为注册与说明 `reload` 测试组。
- 用户验收：2026-12-30 用户确认“验收通过并提交”。
