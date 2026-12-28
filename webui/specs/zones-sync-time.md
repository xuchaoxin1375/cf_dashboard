## zones-sync-time 域名目录逐条同步时间

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T2 / L2；理由与影响面：目录快照数据结构、目录读取与匹配接口、离线详细导出时间语义、域名管理表格/卡片/摘要字段与测试
- 采用方式：轻量；复用设计文档/契约：[API_CONTRACT.md](../API_CONTRACT.md)、[CROSS_ACCOUNT_DESIGN.md](../CROSS_ACCOUNT_DESIGN.md)、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md)、[ZONE_EXPORT_DESIGN.md](../ZONE_EXPORT_DESIGN.md)、[TABLE_DESIGN.md](../TABLE_DESIGN.md)

### 目标与用户结果

- 目标：域名管理页当前只显示账号聚合更新时间，用户无法判断每个域名条目自身最近一次读取/刷新时间。
- 用户/角色：在 `/zones` 查看、筛选或刷新域名目录的用户。
- 成功结果：每条域名记录携带自己的 `synced_at`；表格、卡片与摘要抽屉显示相对同步时间并可取得精确时间；可按同步时间排序；整号同步与所选刷新分别维护正确的时间语义。

### 范围

- 包含：目录条目 `synced_at` 字段的存储、读取、旧快照回退、刷新所选更新、匹配接口返回、离线详细导出取值；域名管理列表新增“同步时间”列、卡片与摘要同步展示、同步时间排序、相对时间定时刷新、精确时间提示、列偏好迁移、文档与测试。
- 不包含：为同步时间新增服务端筛选条件；为 DNS 记录表或网站拨测表增加同步时间；修改整号同步新鲜度判定或账号 `stale` 规则；改变 Cloudflare 写入行为。
- 后续阶段：无。
- 支持范围：现有桌面与窄屏浏览器验收环境、深色主题与减少动效；不要求后端数据库新增列或迁移脚本。

### 约束与正确结果依据（Oracle）

- 数据不变量：
  - 每个已缓存目录条目都返回 `synced_at` 字符串：整号成功同步时等于该次账号同步时间；所选刷新成功时只把目标条目更新为刷新完成时间；旧快照条目缺失该字段时读取回退为账号 `synced_at`。
  - 所选刷新不改变账号 `synced_at`、`last_attempt_at`、`last_error` 与其他条目的 `synced_at`。
  - 离线详细导出中已有缓存行的 `synced_at` 取该条目 `synced_at`（缺失时回退账号 `synced_at`）；所选导出缓存缺失行仍使用账号 `synced_at`；在线导出仍为逐行读取完成时间。
  - 账户覆盖统计、账号 `stale`/`needs_sync`、目录 `revision`、删除与失效语义不变。
- UI 不变量：
  - 表格“同步时间”列与账号 `synced_at` 解耦，按条目值显示；“状态”之后插入，属于可选列，默认显示、可排序。
  - 表格、卡片与摘要抽屉显示相对时间（如“刚刚 / N 分钟前 / N 小时前 / N 天前”），悬停/可访问名称或摘要同时提供精确时间；无值显示“—”。
  - 旧列偏好缺少 `syncedAt` 时插入到 `status` 后，保留既有列顺序与宽度；卡片简洁模式遵循列显隐与顺序，详细模式固定顺序包含“同步时间”。
  - 加载、错误、空态、深色主题、窄屏卡片与表格容器横滚行为不回归。
- Oracle：[API_CONTRACT.md](../API_CONTRACT.md) 目录条目与导出字段、[TABLE_DESIGN.md](../TABLE_DESIGN.md) 列定义与验收清单、[ZONE_DIRECTORY_REFRESH_DESIGN.md](../ZONE_DIRECTORY_REFRESH_DESIGN.md) 所选刷新语义、[ZONE_EXPORT_DESIGN.md](../ZONE_EXPORT_DESIGN.md) 时间字段语义。

### 验收条件

- AC-01 [MUST] Given 账号整号同步成功，When 读取目录视图或按清单匹配，Then 每个条目 `synced_at` 等于该账号 `synced_at`，并随快照持久化且重启后保持。
- AC-02 [MUST] Given 已有成功快照且条目缺少 `synced_at`（旧快照），When 读取目录或离线导出，Then 条目 `synced_at` 回退为账号 `synced_at`，不报错且不影响其他字段。
- AC-03 [MUST] Given 所选刷新成功更新目标条目，When 再次读取目录或重启后读取，Then 仅目标条目 `synced_at` 更新为刷新完成时间，其他条目与账号级 `synced_at`/`last_attempt_at`/`last_error` 保持不变。
- AC-04 [MUST] Given 离线导出全部/筛选与所选导出，When 输出详细 CSV，Then 已有缓存行 `synced_at` 取条目值（缺失回退账号值），缓存缺失行仍取账号值，在线导出不变。
- AC-05 [MUST] Given `/zones` 域名列表，When 查看表格、排序、悬停或聚焦同步时间，Then “同步时间”列位于“状态”之后，默认显示且可隐藏/调整/按列排序，显示相对时间并可取得精确时间。
- AC-06 [MUST] Given 卡片简洁/详细模式与摘要抽屉，When 查看条目，Then 卡片简洁遵循列显隐与顺序、详细固定字段与摘要抽屉均在状态后显示同步时间（相对与精确时间）；无值显示“—”。
- AC-07 [MUST] Given 默认与最小列宽、列偏好迁移、窄屏与深色/减少动效，When 验收，Then 表头文案/排序图标/列宽把手不重叠、单元格内容不越界，旧偏好缺列插入到 `status` 后，390 卡片与表格容器滚动无页面横滚，交互可用。
- AC-08 [MUST] Given 契约、设计、使用与验证文档，When 交付，Then 文档正本与变更规格同步更新，受影响单测、构建、浏览器验收与真实常驻实例只读走查通过。

### 设计说明（如适用）

- 设计文档/ADR：见上方 Oracle 与 [DECISIONS.md](../DECISIONS.md) 域名同步时间决策。
- 关键决策：
  - `synced_at` 作为目录条目字段保存在既有 `zones_json` 中，不新增 SQLite 列；整号同步统一写入账号同步时间，所选刷新写入本次成功更新时间，旧快照读取回退账号时间。
  - 表格列放在“状态”后，优先展示数据新鲜度且保持 Zone ID/Nameservers 相邻；列 key 为 `syncedAt`，默认宽 `120px`，最小宽度由表头安全宽度计算。旧偏好通过 `insertMissingAfter: { syncedAt: "status" }` 插入。
  - 相对时间由页面内 30 秒时钟驱动，与网站拨测“最近拨测”一致；精确时间使用本地 `YYYY-MM-DD HH:mm:ss`，悬停 `title` 与 `aria-label` 提供，摘要抽屉同时可见。
  - 离线导出按条目时间输出，反映所选刷新后的真实数据时间；缓存缺失行没有条目数据，继续使用账号 `synced_at`。
- 替代方案：仅把账号 `synced_at` 填入行内（改动小但刷新所选后不准确，已由用户确认排除）；只在摘要展示（未满足表格可见性，已排除）。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02, AC-03, AC-04 | 更新契约与后端存储/网关/导出/匹配实现，补后端单测 | `tests/test_zone_directory.py`、`tests/test_zone_directory_refresh.py`、`tests/test_zone_export.py`、`tests/test_zone_directory_match.py` | PASS |
| T-02 | AC-05, AC-06, AC-07 | 前端类型/相对时间/列定义/排序/表格/卡片/摘要/列偏好接入，更新文档正本 | `webui/frontend/src/pages/ZonesPage.tsx`、`shared/zoneDirectory.ts`、`styles/zones.css`、文档 | PASS |
| T-03 | AC-07, AC-08 | 更新浏览器夹具与验收检查，运行构建、受影响测试、`tools/verify.ps1` 与真实实例只读走查，完成规格状态 | 验收日志与截图 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | API_CONTRACT 目录条目 | `store.py`、`gateway.py`、`contracts.py` | `test_zone_directory` 整号同步时间/重启恢复与 `test_zone_directory_match` 返回时间 | 2026-12-28 工作区；verify 371/371 | PASS |
| AC-02 | API_CONTRACT 旧快照规则 | `store.py`、`routers/zone_directory.py` | `test_legacy_snapshot_item_synced_at_falls_back_to_account_time`、`test_offline_export_all_account_filter_headers_and_old_snapshot` | 2026-12-28 工作区；verify 371/371 | PASS |
| AC-03 | ZONE_DIRECTORY_REFRESH_DESIGN | `store.py`、`refresh_runner.py` | `test_refresh_selected_updates_only_target_and_preserves_account_meta`、`test_refresh_task_404_after_restart_and_data_persists` | 2026-12-28 工作区；verify 371/371 | PASS |
| AC-04 | ZONE_EXPORT_DESIGN | `routers/zone_directory.py`、`csv_export.py` | `test_offline_export_all_account_filter_headers_and_old_snapshot` 刷新后导出与缺失行时间 | 2026-12-28 工作区；verify 371/371 | PASS |
| AC-05 | TABLE_DESIGN 列定义 | `ZonesPage.tsx`、`shared/zoneDirectory.ts`、`zones.css` | `browser_accept.py --only zones` 列位置/相对精确时间/排序/旧快照回退 | 2026-12-28 工作区；verify 全组 PASS | PASS |
| AC-06 | TABLE_DESIGN 卡片与摘要 | `ZonesPage.tsx`、`zones.css` | `browser_accept.py --only zones` 简洁/详细卡片与桌面/窄屏摘要 | 2026-12-28 工作区；verify 全组 PASS | PASS |
| AC-07 | TABLE_DESIGN 验收清单 | `ZonesPage.tsx`、`table-preferences.ts` | `core` 最小列宽/旧偏好迁移插入状态后、`zones` 窄屏/深色/减少动效 | 2026-12-28 工作区；verify 全组 PASS | PASS |
| AC-08 | SPEC_WORKFLOW | 文档正本、规格 | 全量 `tools/verify.ps1` 9/9 PASS、真实实例 8600 只读走查 | 2026-12-28 工作区 | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_zone_directory.py` | 行为/新增覆盖 | AC-01, AC-02 | 断言逐条时间等于账号同步时间、持久化与旧快照回退 |
| `tests/test_zone_directory_refresh.py` | 行为/新增覆盖 | AC-03 | 断言目标更新时间、非目标与账号级字段不变、重启保持 |
| `tests/test_zone_export.py` | 行为 | AC-02, AC-04 | 断言离线导出按条目时间与旧快照回退 |
| `tests/test_zone_directory_match.py` | 新增覆盖 | AC-01 | 断言匹配返回条目携带 `synced_at` |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 测试基础设施/行为 | AC-05, AC-06, AC-07 | 模拟条目级 `synced_at` 与离线导出时间语义，保持原用例意图 |
| `webui/frontend/tests/browser_accept_lib/suites/zones.py` | 行为/新增覆盖 | AC-05, AC-06, AC-07 | 更新卡片字段期望并新增同步时间显示/排序/抽屉检查 |
| `webui/frontend/tests/browser_accept_lib/suites/core.py` | 行为覆盖扩展 | AC-07 | 最小列宽循环纳入 `syncedAt`、单元格越界检查纳入 `time`、新增显式旧 `columnOrder` 缺列插入状态后检查 |
| `webui/frontend/tests/browser_accept_lib/suites/zones_quick.py` | 测试基础设施（无行为变更） | 回归 | 新增列后原 `.filler-cell` 右键目标可能被气泡或横向滚动影响，改为对同一非交互行单元格派发等价 `contextmenu` 事件，互斥断言不变；操作列/行高/布局检查全部保留 |
| `tools/verify.ps1` | 无变更 | 门禁 | 沿用统一验证入口 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `npm --prefix webui/frontend run build`：通过（`tsc -b` + Vite 构建 + 入口体积检查；入口 JS 340.16 kB / gzip 103.85 kB）。
  - `uv run --locked python -X utf8 -m unittest tests.test_zone_directory tests.test_zone_directory_refresh tests.test_zone_export tests.test_zone_directory_match`：65 个用例通过（定向验证）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only zones`：通过（`BROWSER PASS`，含新增同步时间列/排序/卡片/摘要检查；截图目录 `C:/Users/Administrator/AppData/Local/Temp/cf_ui_accept_yaahke91`，新增 `zones_sync_time_1440.png`）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过：backend-unittest 371/371、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service（8600 最新、路由一致、SPA 正常）、visual-accept 全部 11 个浏览器组（core/email/removal/responsive/directory/settings/export/probe/link/auth/zones）、whitespace-tracked。
  - 真实常驻实例：`serve-webui.ps1 -Restart -Port 8600` 按当前绑定与配置重启，PID 50392，保持仅 `127.0.0.1`、未设口令、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`；独立复核 `serve-webui.ps1 -Status -RequireFresh -Port 8600` 退出码 0（进程存活、端口与 `/api/v1/meta` 正常）。只读走查 `http://127.0.0.1:8600/zones`：资产 `assets/index-BSBqCnuD.js` / `assets/index-Q7v_6HHC.css`，表头 `域名/账号/状态/同步时间/Zone ID/Nameservers`，50 行 DOM 与 50 个 `time.zone-sync-time`，首行示例“1 天前”与 `title="同步时间：2026-12-27 14:13:03"`，页面横向溢出 `-15`，零 `pageerror`；只读 `GET /api/v1/zones/directory` 返回 909 条且全部带非空 `synced_at`（旧快照回退生效），未触发 Cloudflare 写入。截图：`C:/Users/Administrator/AppData/Local/Temp/opencode/live_zones_sync_time.png`。
- 未运行项与原因：Firefox/Safari、真实触屏硬件、读屏软件未实测（沿用项目浏览器验收环境说明）；真实实例仅做只读走查，未向真实 Cloudflare 账号提交写入。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更，补充了目录条目 `synced_at` 契约、刷新所选时间语义与离线导出取值；原基线规格不失效。
- 反向检查：全部源码与测试改动均对应 AC-01 至 AC-08；`zones_quick.py` 仅因新增列调整右键目标派发方式并保留原互斥断言；文档改动为该行为与验证记录的同步更新。
