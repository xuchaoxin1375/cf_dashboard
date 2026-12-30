# Cloudflare DNS Dashboard

在浏览器中管理多个 Cloudflare 账号与域名的单机 Web 工具：FastAPI 后端 + React/Vite 单页前端，支持 DNS 记录维护、批量操作、域名管理、邮箱设置与转发规则、出口代理与可信局域网访问。

## 功能

- 多账号、多域名 DNS 记录：域名管理行“详情”进入二级域名详情页（面包屑、可刷新/深链/后退），记录表支持搜索、筛选、排序、分页、卡片视图、导出与单条新增/编辑/删除；勾选记录进入页面内批量模式（快捷条直接写入已选），操作栏“批量工具”菜单打开 4 类记录级动作面板（已选记录精确按 ID 或当前域名全部按条件匹配，表单 → 预览 → 执行），并支持导入与导出
- 域名管理页跨域名批量工具：页头常驻“批量工具”菜单，无需勾选即可打开更新记录内容、设置代理 / TTL、删除通配符记录、删除指向指定 IP 四类记录级动作；支持已选域名（精确 `(account, zone)` 目标）、当前账号全部域名与全部账号所有域名三档作用域，弹窗内按“填写参数 → 真实预览 → 执行”完成，切换作用域清除旧预览并保留草稿，范围附件展示与移除，执行成功保留页面勾选并回焦触发按钮；后端通过可选 `zone_targets` 按账号绑定显式域名范围，失败重跑按失败行收窄，未携带时旧请求语义不变
- 域名管理：账号级批量创建 zone、默认跳过已存在、查看/复制/导出 nameservers；批量建域为后台异步任务，支持调整并发与重试参数、实时进度、逐项状态、限流退避、取消、继续未处理项与重试失败项
- 跨账号域名目录与同步：按账号缓存全部 zone 到内存与 SQLite，服务重启后先展示上次快照，缺失或过期账号在后台以最多 4 个账号并发同步；域名管理页提供页内同步面板（进度、并发槽位、账号明细、事件日志、取消与失败重试），支持全部账号查看/搜索/筛选/排序/本地分页、顶栏“当前账号/全部账号”跨账号选择、导出全部或所选 CSV、跨账号批量催激活与移除所选域名；单条删除携带 `zone_id` 校验并精确移除缓存
- 跨账号待迁移域名移除：域名管理页顶部“移除待迁移”打开弹窗，先选择“当前账号”或“全部账号”范围，再创建后端异步任务并行扫描选中账号（最多同时扫描 4 个账号）中状态为 `moved` 的域名；扫描过程中显示并发槽位、各账号状态与 Zone 总数/待迁移数量明细、实时发现域名紧凑表格与进度日志，完成后在同一表格勾选确认，后台删除前逐项复核状态；支持取消、失败项重试、更换范围、刷新恢复、缓存失效与审计
- 按清单批量移除域名：域名管理页顶部“按清单移除”打开弹窗，粘贴或上传 `.txt`/`.csv` 域名清单（CSV 可带 `account` 列限定账号，2MB 内）并选择当前账号或全部账号范围；清单内域名为删除目标，解析预览有效/重复/无效行后后台任务最多 4 个账号并行 fresh 匹配任意状态 zone，展示并发槽位、账号匹配明细、实时匹配表、未匹配原因与进度日志；确认勾选后逐项复核 Zone ID 与名称再删除，支持取消、失败重试、更换清单/范围、刷新恢复与失效提示
- 网站拨测与健康检查：独立站点清单（手动/粘贴/CSV 导入，域名管理页可“加入拨测”），默认基础方式（`minimal`）只发一次 HEAD 请求对单个探测路径（默认 `robots.txt`，支持单站同主机健康检查路径覆盖）做只读响应头探测，非 5xx HTTP 响应或明确挑战响应即视为正常并结束，正常响应时不查 DNS、不请求首页、不读取正文，无响应或无挑战 5xx 时补查 DoH 归因（DNS 异常优先，DNS 正常则判 HTTP 状态异常）；支持显式启用的进阶方式含首页参考（HEAD）与含首页正文（GET 前 64KB），明确反爬/JavaScript 挑战只写原因提示、不执行脚本、不绕过；站点清单/卡片与详情提供“打开网站”新标签外链人工查看，并标注 DNS/探测路径/首页阶段耗时与单站合计耗时（历史与导出同步包含）；支持疑似停止解析/解析异常/无法访问/探测失败等结论、停放特征提示、每轮并发可配置（默认 32、范围 1–200）、手动与定时轮次、取消、历史与最新结果 CSV 导出；拨测设置内嵌独立拨测代理（可持久化、快捷填入本地端口、发现本机可用 HTTP 代理与保存前连通性测试），代理凭据脱敏回显并不进入结果/日志/审计/导出，支持 Linux 服务器部署与 systemd 守护
- 全局任务与日志右侧抽屉、预览任务、失败清单重跑、请求异常报告与任务进度
- 邮箱设置与转发（域名详情页右侧面板、域名管理行入口、账号注册邮箱默认目标、catch-all 与按前缀规则）、域名管理页跨账号查找（支持域名清单批量查找）、出口代理与速度档位
- 服务端分页与前端本地筛选/排序，桌面与窄屏布局
- 访问口令与可信局域网访问

## 环境要求

- Windows 10/11（当前验证平台）；网站拨测目标服务器为 Linux，部署方式见 [webui/DEPLOY.md](webui/DEPLOY.md#linux-部署与-systemd-守护)（Linux 步骤未在本仓库实机验证）
- [uv](https://docs.astral.sh/uv/getting-started/installation/)：管理 Python 与项目依赖；通常由 uv 自动准备 `.python-version` 指定的 Python 3.13，下载受限时可自行安装 Python 3.13
- [Node.js](https://nodejs.org/en/download) `^20.19.0` 或 `>=22.12.0`：仅构建前端，运行时不启动 Node
- [Git](https://git-scm.com/downloads)：获取代码与升级；下载 ZIP 包使用时可不安装
- PowerShell 5.1+：运行 `serve-webui.ps1`

## 快速开始

还没有仓库代码时，先克隆并进入项目目录；已有代码直接跳过这两条命令：

```powershell
git clone https://github.com/xuchaoxin1375/cf_dashboard.git
cd cf_dashboard
```

以下命令在仓库根目录的 PowerShell 中执行。如果运行脚本时提示“在此系统上禁止运行脚本”，在 `.\serve-webui.ps1` 命令前加上 `powershell -NoProfile -ExecutionPolicy Bypass -File`（例如 `powershell -NoProfile -ExecutionPolicy Bypass -File .\serve-webui.ps1 -Status`），其余参数不变；详见 [webui/DEPLOY.md](webui/DEPLOY.md#常见问题)。

同步依赖、构建前端，并把配置模板复制到仓库外：

```powershell
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
New-Item -ItemType Directory -Force "$HOME/cf_dashboard_config" | Out-Null
Copy-Item examples/cf_config.template.json "$HOME/cf_dashboard_config/cf_config.json"
```

编辑 `$HOME/cf_dashboard_config/cf_config.json`，把 `<YOUR_CLOUDFLARE_API_TOKEN>` 替换为真实的 Cloudflare API Token；`example-account` 是页面显示的账号名，可改成容易辨认的名字，多个账号可添加多个条目。Token 创建步骤与所需权限见 [webui/DEPLOY.md](webui/DEPLOY.md#首次部署)。

启动并检查：

```powershell
.\serve-webui.ps1 -Config "$HOME/cf_dashboard_config/cf_config.json"
.\serve-webui.ps1 -Status
```

打开 [http://localhost:8600/](http://localhost:8600/)，在顶栏选择账号与域名（也可直接打开域名选择器跨账号搜索），能看到域名管理页（`/zones`）即启动成功；`-Status` 应显示 `WebUI 正常（200）`。默认仅监听 `127.0.0.1`。配置格式、CSV/Excel 配置与更多部署细节见 [webui/DEPLOY.md](webui/DEPLOY.md#首次部署)。

局域网访问：

```powershell
$env:CF_WEB_PASSWORD = '<初始口令>'
.\serve-webui.ps1 -Restart -Lan
.\serve-webui.ps1 -Status
```

上面的 `-Restart -Lan` 假定 8600 上的服务正在运行；若服务已停止，改用 `.\serve-webui.ps1 -Config "$HOME/cf_dashboard_config/cf_config.json" -Lan` 并先设置口令。对外监听必须加 `-Lan` 并设置口令（`CF_WEB_PASSWORD` 或 `-Password`）。浏览器打开局域网地址后输入同一口令；进入后点顶栏钥匙图标修改为长期口令。新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外），重启后仍生效，其他设备旧口令立即失效。防火墙放行、忘记口令与安全边界见 [webui/USAGE.md](webui/USAGE.md#局域网访问)。

## 服务管理

- `.\serve-webui.ps1`：后台启动 8600，已在运行则复用
- `.\serve-webui.ps1 -Status`：查看进程、端口与接口
- `.\serve-webui.ps1 -Restart`：重启 8600 并保持当前运行中的配置与绑定模式（其他端口加 `-Port`；服务已停止后无法沿用，需显式带 `-Config` 等参数）
- `.\serve-webui.ps1 -Stop`：停止指定端口的服务（默认 8600）
- `.\serve-webui.ps1 -Logs -Lines 100`：查看 `webui.log`
- `.\serve-webui.ps1 -Ports`：列出本机所有 WebUI 服务

后端代码改动后必须 `-Restart`；前端重新构建后刷新页面即可。完整参数与排障见 [webui/README.md](webui/README.md) 与 [webui/DEPLOY.md](webui/DEPLOY.md)。

## 升级

升级不是只执行 `git pull`：更新代码后还要同步 Python 依赖、重新构建前端并重启服务。升级前先停止服务，并备份配置目录中的 `cf_web.db*` 文件与配置文件；完整步骤（含保留配置与局域网模式、ZIP 包升级和回滚）见 [webui/DEPLOY.md](webui/DEPLOY.md#升级与回滚)。升级后执行 `.\serve-webui.ps1 -Status`，并在页面确认账号与域名能正常加载。

## 验证

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual   # 单测（自动发现）、编译、lint、构建、API 冒烟、常驻实例门禁
powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1               # 追加 Playwright 浏览器验收
```

`tools/verify.ps1` 的 `live-service` 步骤只读检查本机运行中的 WebUI（默认 8600）：后端过期、未就绪或运行实例 OpenAPI 与当前代码不一致会直接失败；没有运行实例时跳过。后端或接口改动后交付前还必须确保实际服务已重启并验证用户入口，详见 [webui/DEPLOY.md](webui/DEPLOY.md#验证与测试)。

单独跑后端契约测试：

```powershell
uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_webui_auth `
  tests.test_db_migrate tests.test_records_api tests.test_find_scan tests.test_log_events `
  tests.test_webui_api_paths tests.test_webui_email_routing tests.test_webui_proxy `
  tests.test_zones_api tests.test_zone_directory tests.test_zone_batch_tasks tests.test_zone_removal_tasks tests.test_site_probes tests.test_jobs_runner tests.test_cf_engine
```

浏览器验收需要安装 Chromium：

```powershell
uv run --locked playwright install chromium
```

## 文档

下表是文档唯一归属地图：同一事实只在本表指定的正本维护，其他文档只保留入口或最短提示。

| 文档 | 负责内容 |
| --- | --- |
| [README.md](README.md) | 项目概览、快速开始、服务管理、升级入口与文档地图 |
| [AGENTS.md](AGENTS.md) | 代理协作入口、验证命令、改动约束与文档入口 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 开发环境、依赖升级、验证要求与提交约定 |
| [SECURITY.md](SECURITY.md) | 敏感信息边界与漏洞报告 |
| [webui/README.md](webui/README.md) | 启动方式、架构概览与接口索引 |
| [webui/FEATURES.md](webui/FEATURES.md) | 产品定位、功能清单与边界 |
| [webui/DEPLOY.md](webui/DEPLOY.md) | 依赖、首次部署、配置、升级、回滚与排障 |
| [webui/USAGE.md](webui/USAGE.md) | 页面操作手册 |
| [webui/SPEC_WORKFLOW.md](webui/SPEC_WORKFLOW.md) | 轻量规格驱动交付流程、变更规格/任务/RTM 与测试代码/门禁变更追踪规范（模板 [webui/specs/TEMPLATE.md](webui/specs/TEMPLATE.md)） |
| [webui/API_CONTRACT.md](webui/API_CONTRACT.md) | 后端接口约定、错误模型与跨账号域名目录、目录按清单匹配、批量建域/待迁移域名移除任务状态机、邮箱转发与域名邮箱设置、网站拨测接口 |
| [webui/TASK_PROGRESS_DESIGN.md](webui/TASK_PROGRESS_DESIGN.md) | 批量任务进度展示设计标准、扫描条目有序编号、并发呈现与紧凑表格规范 |
| [webui/TABLE_DESIGN.md](webui/TABLE_DESIGN.md) | 主数据表表头、排序、列宽、列顺序、显示列偏好与显示选项交互规范 |
| [webui/BULK_DOCK_DESIGN.md](webui/BULK_DOCK_DESIGN.md) | 批量操作浮条（Dock）：术语边界、结构文案、主题化磨砂材质与回退、停靠/内嵌布局、状态交互、宿主扩展规则与验收 |
| [webui/ZONE_DETAIL_DESIGN.md](webui/ZONE_DETAIL_DESIGN.md) | 域名详情页、面包屑与列表视图恢复、复选框批量模式、批量工具菜单与作用域、页面内右侧动作面板与全局任务抽屉设计 |
| [webui/EMAIL_ROUTING_DESIGN.md](webui/EMAIL_ROUTING_DESIGN.md) | 域名邮箱设置与转发设置：详情页邮箱面板、域名管理行入口、账号注册邮箱默认目标、catch-all 与按前缀规则、只读规则边界与失败恢复设计 |
| [webui/ZONES_BULK_TOOLS_DESIGN.md](webui/ZONES_BULK_TOOLS_DESIGN.md) | 域名管理页跨域名/多账号批量工具：常驻菜单、三档作用域、`zone_targets` 目标契约、账号隔离与失败重跑设计 |
| [webui/CROSS_ACCOUNT_DESIGN.md](webui/CROSS_ACCOUNT_DESIGN.md) | 跨账号域名目录、快照缓存、同步并发策略与页内进度展示规范 |
| [webui/CROSS_ACCOUNT_FIND_DESIGN.md](webui/CROSS_ACCOUNT_FIND_DESIGN.md) | 跨账号查找移入域名管理页与批量域名查找：清单解析、任务状态、取消/继续与弹窗交互设计 |
| [webui/ZONE_LIST_REMOVAL_DESIGN.md](webui/ZONE_LIST_REMOVAL_DESIGN.md) | 按清单批量移除域名：清单解析、账号范围匹配、未匹配结算、任务状态与弹窗交互设计 |
| [webui/ZONE_LIST_SELECTION_DESIGN.md](webui/ZONE_LIST_SELECTION_DESIGN.md) | 按清单勾选域名：目录匹配接口、清单解析、未命中原因、选择键与仅看已选设计 |
| [webui/SITE_PROBE_DESIGN.md](webui/SITE_PROBE_DESIGN.md) | 网站拨测站点清单、DoH/HTTP 判定模型、轮次调度、代理出口与存储设计 |
| [webui/BACKEND.md](webui/BACKEND.md) | 后端模块职责、依赖方向、状态归属与扩展步骤 |
| [webui/DECISIONS.md](webui/DECISIONS.md) | 架构与产品决策 |
| [webui/frontend/README.md](webui/frontend/README.md) | 前端结构、加载策略、接口覆盖与验收 |

## 目录

| 路径 | 职责 |
| --- | --- |
| `cf_engine/` | Cloudflare 引擎包：配置、传输、限流与代理、DNS/zone/邮箱操作、批量任务与 provision |
| `webui/backend/` | FastAPI 路由、任务、领域模块与 SQLite |
| `webui/frontend/` | React + TypeScript 前端 |
| `start_web_ui.py`、`serve-webui.ps1` | 跨平台服务启动入口与 Windows 后台服务管理（Linux 用 systemd 示例，见部署文档） |
| `examples/` | 账号配置模板 |
| `tests/` | 后端契约与回归测试 |
| `tools/` | 验证与冒烟脚本 |
| `webui/*.md`、`pyproject.toml`、`uv.lock` | 项目文档、Python 依赖与工具配置 |

## 安全

- 配置文件 `cf_config.csv` / `cf_config.json`、`cf_web.db`、日志、导出与快照目录均不入库。
- 页面口令走请求头 `X-Auth-Token`；401 时页面显示访问口令输入框，成功后写入浏览器 `localStorage`。登录后可在顶栏修改口令，新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外，不存明文）。命令行口令不会写入日志，`-Status` 的进程命令行会对 `--password` 脱敏。
- 账号、域名与业务数据示例统一使用 `example.com` 等保留域名与 RFC 5737 文档地址。
- 生产使用前请确认配置文件的存放位置与访问权限；漏洞报告方式见 [SECURITY.md](SECURITY.md)。

## 许可证

Apache License 2.0，版权归 `xuchaoxin1375`，详见 [LICENSE](LICENSE)。
