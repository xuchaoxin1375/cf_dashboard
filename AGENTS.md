## 项目定位

- Cloudflare DNS WebUI：FastAPI 后端 + React/Vite 前端(`webui/frontend/`)，默认单机单用户，支持可信局域网访问与口令。
- 档位：个人/小团队单机运维工具；不预置多租户、分布式部署、独立任务队列平台或微服务拆分。
- 结构：根目录 `cf_engine/` 是 Cloudflare 引擎包；后端路由、领域模块与 `engine_adapter` 位于 `webui/backend/`；前端位于 `webui/frontend/`。

## 验证入口

- 环境准备：`uv sync --locked`；前端构建依赖使用 `npm ci --prefix webui/frontend`。
- 全量验证（提交前默认）：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1
  ```

- 局部改动按触达范围选测（未触达的浏览器组不重跑）：`tools/verify.ps1 -VisualSuites <组>`（如 `export`、`settings,export`，组见 `webui/frontend/README.md`；默认跳过截图，需要视觉证据时加 `-Shots`）；改共享布局、路由、全局状态、契约或测试基础层，以及提交/发布前再跑全量。

- 无法运行 Playwright 时：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual
  ```

- 单项后端测试示例：

  ```powershell
  uv run --locked python -X utf8 -m unittest tests.test_zone_batch_tasks -v
  ```

- 前端构建：`npm --prefix webui/frontend run build`。
- Ruff 与 Pyright 规则统一在 [pyproject.toml](pyproject.toml)，由 `tools/verify.ps1` 通过 `uv run --locked` 调用；依赖安装与开发环境见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 文档入口

文档地图与唯一归属见 [README.md 的“文档”节](README.md#文档)。开始改动前先看对应正本：

- 轻量规格驱动流程、变更规格/任务/RTM 与测试变更追踪：[webui/SPEC_WORKFLOW.md](webui/SPEC_WORKFLOW.md)
- API 字段、状态机与错误模型：[webui/API_CONTRACT.md](webui/API_CONTRACT.md)
- 批量任务进度展示标准、扫描条目有序编号、并发与紧凑表格：[webui/TASK_PROGRESS_DESIGN.md](webui/TASK_PROGRESS_DESIGN.md)
- 主数据表表头、排序、列宽/列顺序/显示列偏好与显示选项交互：[webui/TABLE_DESIGN.md](webui/TABLE_DESIGN.md)
- 批量操作浮条（术语、材质、布局与验收）：[webui/BULK_DOCK_DESIGN.md](webui/BULK_DOCK_DESIGN.md)
- 域名详情页、面包屑与列表视图恢复、复选框批量模式、批量工具菜单与作用域、页面内右侧动作面板与全局任务抽屉设计：[webui/ZONE_DETAIL_DESIGN.md](webui/ZONE_DETAIL_DESIGN.md)
- 域名管理页跨域名/多账号批量工具设计（常驻菜单、三档作用域、`zone_targets` 目标契约、账号隔离与失败重跑）：[webui/ZONES_BULK_TOOLS_DESIGN.md](webui/ZONES_BULK_TOOLS_DESIGN.md)
- 跨账号域名目录、快照缓存、同步并发与页内进度设计：[webui/CROSS_ACCOUNT_DESIGN.md](webui/CROSS_ACCOUNT_DESIGN.md)
- 跨账号查找入口迁移与批量域名查找设计（域名管理页弹窗、清单解析、任务与控制语义）：[webui/CROSS_ACCOUNT_FIND_DESIGN.md](webui/CROSS_ACCOUNT_FIND_DESIGN.md)
- 按清单批量移除域名设计（清单解析、账号匹配、未匹配原因与任务交互）：[webui/ZONE_LIST_REMOVAL_DESIGN.md](webui/ZONE_LIST_REMOVAL_DESIGN.md)
- 按清单勾选域名设计（目录只读匹配接口、清单解析、未命中原因与仅看已选）：[webui/ZONE_LIST_SELECTION_DESIGN.md](webui/ZONE_LIST_SELECTION_DESIGN.md)
- 域名详细导出设计（在线详细导出任务、离线缓存导出、split button、CSV 字段与目录快照详情扩展）：[webui/ZONE_EXPORT_DESIGN.md](webui/ZONE_EXPORT_DESIGN.md)
- 网站拨测站点清单、DoH/HTTP 判定、轮次调度、代理出口与存储设计：[webui/SITE_PROBE_DESIGN.md](webui/SITE_PROBE_DESIGN.md)
- 后端模块职责、依赖方向、状态归属与扩展步骤：[webui/BACKEND.md](webui/BACKEND.md)
- 架构与产品决策：[webui/DECISIONS.md](webui/DECISIONS.md)
- 启动、架构概览与接口索引：[webui/README.md](webui/README.md)
- 前端结构、加载策略、接口覆盖与验收：[webui/frontend/README.md](webui/frontend/README.md)
- 部署、升级与排障：[webui/DEPLOY.md](webui/DEPLOY.md)；页面操作：[webui/USAGE.md](webui/USAGE.md)

## 改动约束

- **契约先行**：新增或修改 `/api/v1` 行为，先更新 `webui/API_CONTRACT.md` 与契约测试，再改实现；请求与响应使用 Pydantic 模型，路由声明 `response_model`，422 的 `detail` 保持字符串。
- **测试与门禁改动**：编写或修改测试、测试脚本/运行器、测试分组或验证门禁前，按 `web-app-testing` 核对测试范围、编写合理性与执行效率（快速/完整模式、进度与耗时输出、并行前提）；脚本实现按 `scripting-best-practices`。
- **轻量规格驱动**：按 [webui/SPEC_WORKFLOW.md](webui/SPEC_WORKFLOW.md) 定级并维护变更规格记录（模板 [webui/specs/TEMPLATE.md](webui/specs/TEMPLATE.md)）、AC、任务/RTM 与证据；测试文件、断言、fixture 或门禁的修改都需追溯到 AC 或写明测试基础设施理由，不得为通过而删弱必需用例或放宽门禁。
- **模块边界**：路由只做鉴权、校验与响应映射；业务逻辑放在 `services/` 或独立领域包（如 `jobs/`、`zone_batches/`、`site_probes/`）；引擎调用统一经 `engine_adapter` 或领域网关，其他后端模块不直接导入 `cf_engine`，不访问引擎私有成员；网站拨测只经 `requests` 访问 DoH 与目标站点。
- **状态归属**：任务管理器、扫描任务、代理配置、缓存、口令与网站拨测活动轮次内存态都假设单进程；不要增加多 worker 部署。长任务使用后台任务 + 快照轮询；如果要做跨重启持久化或多实例，先写设计说明/决策，再引入 SQLite 持久任务或外部队列，不靠全局变量堆锁。
- **真实账号边界**：自动化测试、验证和浏览器验收一律不向真实 Cloudflare 账号提交写入；只读走查可以，写入验证需明确授权并使用测试域名。真实配置、凭据、`cf_web.db`、日志、导出与快照目录不得提交；示例使用 `example.com` 等保留域名与 RFC 5737 文档地址。
- **界面与文档同步**：界面改动按对应设计/验收 skill 补齐加载、错误、空态与窄屏覆盖，验收确认后再提交；文档与实现同步修改，决策变化写入 `webui/DECISIONS.md`。
- **表格接入门禁**：任何页内数据表或类表格列表（主数据表、记录列表、历史分析表、轮次详情、弹窗/任务紧凑表）新增或改版前，先按 [TABLE_DESIGN.md](webui/TABLE_DESIGN.md) 的“页内数据表盘点与档位接入清单”声明档位（基础/紧凑/查找/操作/工作台）、参照实现、复用原语与显式差异，并加载 `admin-console-design` 表格门禁；表头排序与表头字段分隔线/列宽配置属于所有带表头数据表的基础配置，默认复用共享表头/排序/列宽原语（主表与查找档经 `DataTableHead`，紧凑表按 `zone-result-table` 协议；仅固定只读摘要或 [TASK_PROGRESS_DESIGN.md](webui/TASK_PROGRESS_DESIGN.md) 等已写明理由的固定顺序过程表可关闭；无排序语义的列保持普通表头，不渲染假排序按钮），不得手写近似表头、排序按钮、私有 `nth-child` 列宽或一次性单元格样式。验收须断言共享原语真实挂载、表头/行几何、默认排序/方向切换/显式重置与 `aria-sort`、操作列与窄屏；未登记或未复用不得以“简化表格”为由绕过。
- **表格工具栏与计数**：表头工具栏保持单行齐平；搜索框不另设可见字段标签行，使用 `sr-only` label、`aria-label` 与 placeholder 承担名称；同一行控件同高同字号（项目控制档 `32px` 高 / `12px` 字号，不把按钮、开关或计数压成 `11px` 小字）并垂直居中。结果总数与筛选计数只在表尾 `TableFooter` 与生效筛选条 `ActiveFilterBar` 呈现，工具栏不重复显示 `显示 x/y`、`共 N 条` 或“读取中…”小字（无分页的紧凑表可保留一处同字号结果数）。细则见 [TABLE_DESIGN.md](webui/TABLE_DESIGN.md)。
- **筛选一致性**：主数据表新增或改造筛选入口时按 [TABLE_DESIGN.md](webui/TABLE_DESIGN.md) 的“筛选一致性”执行：列表外入口触发筛选后，目标表格面板内显示可移除的生效筛选条（chips、`筛选后 x / 全部 y`、清除全部），表尾补充筛选前总数，筛选空态提供清除；同一语义字段只保留一个状态源，条件面板使用原生字段条件行与唯一行约束，不插固定槽位或叠加同字段 AND；概览统计与筛选结果分离；`更多操作` 弹窗只承载动作与视图选项，不重复内嵌筛选字段，触发按钮不显示筛选计数徽标；单 chip 移除只清对应层，仅看已选退出保留选择集合。当前已在 `/zones` 落地，其他主表改造前保持既有行为。
- **浮层便捷关闭**：非模态抽屉、锚定气泡、轻量摘要/选择/筛选浮层与普通信息弹窗默认支持点击外部关闭（与 Esc、关闭按钮并存）；宽屏非模态点外关闭不抢焦点、留在实际点击目标，Esc/关闭按钮与窄屏模态遮罩关闭后回焦触发元素；点击另一触发器可切换内容或关闭后打开，点击内部不误关。破坏性二次确认、含未保存草稿/修改、重要或危险信息、必须显式确认或不可中断执行的浮层不默认点外关闭，须显式取消/关闭或先确认；新增浮层在验收中覆盖该行为。
- **验证收尾**：完成改动后运行与影响面相称的检查；涉及后端、契约、构建或工具配置时跑 `tools/verify.ps1`，不能运行浏览器验收时在交付中明确写出未执行项。`verify.ps1` 会自动发现 `tests/test_*.py`，并通过 `live-service` 步骤只读检查本机常驻 WebUI；该步骤发现运行实例过期、未就绪或 OpenAPI 与代码不一致会直接失败，未发现运行实例才跳过。
- **常驻服务交付门禁**：涉及后端、接口或前端构建的改动，交付前必须确认真实运行实例已加载新代码（`serve-webui.ps1 -Status -RequireFresh` 或 `verify.ps1` 的 `live-service`）；若实例过期，先按当前绑定/配置/口令模式重启，再只读验证端口、健康接口、改动路由、页面渲染与控制台/日志，服务保持运行且模式未变。`api-smoke`、临时端口和 Playwright mock 通过不等于用户实际入口已更新；交付说明要区分隔离验证与真实实例验证结果。
