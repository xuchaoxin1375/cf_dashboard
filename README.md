# Cloudflare DNS Dashboard

Cloudflare DNS WebUI：FastAPI 后端 + React/Vite 单工作台，独立维护前端、后端、领域模块、测试与文档。根目录 `cf_engine/` 是仓库自有的 Cloudflare 引擎包，任务与领域网关经适配层调用它；新能力按契约与领域模块实现，不直接向引擎堆逻辑，并按当前需求持续重构。

## 能力

- 多账号、多域名 DNS 记录的查询、预览、批量更新、删除、导入与导出
- 域名管理：账号级批量创建 zone、默认跳过已存在、查看/复制/导出 nameservers；批量建域为后台异步任务，支持并发与重试参数调整、真实进度、逐项状态、限流退避、取消、继续未处理项与重试失败项；顶栏账号与域名分开选择，账号需显式选中；侧栏“域名”二级菜单支持直接添加，默认不加载已有域名列表
- 失败清单重跑、请求异常报告、任务进度与日志
- 邮箱转发、跨账号查找、代理池与速度档位
- 服务端分页与前端本地筛选/排序，桌面与窄屏布局

## 目录

| 路径 | 职责 |
| --- | --- |
| `AGENTS.md` | 代理协作入口：项目定位、验证命令、文档入口与改动约束 |
| `pyproject.toml` | Ruff 与 Pyright 工具配置 |
| `cf_engine/` | 仓库自有的引擎包：账号配置、传输重试、限流/代理、DNS/zone/邮箱操作、批量任务与 provision |
| `start_web_ui.py` | FastAPI 启动入口 |
| `serve-webui.ps1` | Windows 后台服务管理 |
| `webui/backend/` | FastAPI 路由、任务、领域模块与 SQLite |
| `webui/frontend/` | React + TypeScript 前端 |
| `webui/drafts/` | 交互设计草稿，静态页面，不接后端 |
| `webui/*.md` | 接口契约、功能清单、部署、使用与决策文档 |
| `tests/` | WebUI 后端契约与回归测试 |
| `tools/` | 验证与冒烟脚本 |
| `WEBUI_LESSONS.md` | 设计约束与历史教训 |

实时文件列表可用 `tree`、`ls` 或 `fd` 查看。

## 引擎模块

`cf_engine/` 是本仓库自有的引擎包，版本标识见 `cf_engine/constants.py` 的 `VERSION`。内部按领域拆分为配置、日志总线、领域规则、模型、失败汇总、限速重试、代理、传输客户端、zone/DNS/邮箱操作、批量任务、provision 与快照导出模块；公开 API 从 `cf_engine/__init__.py` 导出。本项目按独立项目维护，按当前产品需求持续演进。

- 任务、服务与领域网关经 `webui/backend/engine_adapter.py` 调用 `cf_engine`，后端其他模块不直接导入引擎包。
- 新能力先按 [webui/API_CONTRACT.md](webui/API_CONTRACT.md) 定义契约与契约测试，再由领域模块（如 `webui/backend/zone_batches/`）通过网关封装引擎调用，不在路由或存量服务层继续堆逻辑。
- 启动时建议显式传 `-Config` 或设置 `CF_CONFIG_PATH`。

## 环境

- Windows 10/11（当前验证平台）
- Python >= 3.10
- Node.js `^20.19.0` 或 `>=22.12.0`（仅构建前端）
- PowerShell 5.1+（`serve-webui.ps1`）

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r webui/requirements.txt
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
.\serve-webui.ps1 -Config <config>
```

打开 [http://localhost:8600/](http://localhost:8600/)。默认仅监听 `127.0.0.1`；
对外监听必须加 `-Lan -Password <初始口令>`。

局域网访问：

```powershell
$env:CF_WEB_PASSWORD = '<初始口令>'
.\serve-webui.ps1 -Restart -Lan
.\serve-webui.ps1 -Status   # 输出 http://192.168.x.x:8600/
```

浏览器打开局域网地址后输入同一口令；进入后点顶栏钥匙图标修改为长期口令。
新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外），重启后仍生效，
其他设备旧口令立即失效。防火墙放行、忘记口令、切回本机与安全边界见
[webui/USAGE.md](webui/USAGE.md) 的“局域网访问”。

## 服务管理

- `.\serve-webui.ps1`：后台启动 8600，已在运行则复用
- `.\serve-webui.ps1 -Status`：查看进程、端口与接口
- `.\serve-webui.ps1 -Restart`：重启并保持现有配置
- `.\serve-webui.ps1 -Stop`：停止指定端口的服务
- `.\serve-webui.ps1 -Logs -Lines 100`：查看 `webui.log`
- `.\serve-webui.ps1 -Ports`：列出本机所有 WebUI 服务

后端代码改动后必须 `-Restart`；前端重新构建后刷新页面即可。完整参数与排障见
[webui/README.md](webui/README.md) 与 [webui/DEPLOY.md](webui/DEPLOY.md)。

## 验证

```powershell
powershell -File tools/verify.ps1 -SkipVisual   # 单测、编译、lint、构建、API 冒烟
powershell -File tools/verify.ps1               # 追加 Playwright 浏览器验收
```

单独跑后端契约测试：

```powershell
python -m unittest tests.test_webui tests.test_webui_extra tests.test_webui_auth `
  tests.test_db_migrate tests.test_records_api tests.test_find_scan tests.test_log_events `
  tests.test_webui_api_paths tests.test_webui_email_routing tests.test_webui_proxy `
  tests.test_zones_api tests.test_zone_batch_tasks tests.test_jobs_runner tests.test_cf_engine
```

浏览器验收需要安装开发依赖与 Chromium：

```powershell
pip install -r webui/requirements-dev.txt
python -m playwright install chromium
```

## 文档

下表是文档唯一归属地图：同一事实只在本表指定的正本维护，其他文档只保留入口或最短提示。

| 文档 | 负责内容 |
| --- | --- |
| [README.md](README.md) | 项目概览、快速开始、服务管理、验证入口与文档地图 |
| [AGENTS.md](AGENTS.md) | 代理协作入口、验证命令、改动约束与文档入口 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 开发环境、验证要求、提交约定与模块边界 |
| [SECURITY.md](SECURITY.md) | 敏感信息边界与漏洞报告 |
| [webui/BACKEND.md](webui/BACKEND.md) | 后端模块职责、依赖方向、状态归属、扩展步骤与技术债整改安排 |
| [webui/API_CONTRACT.md](webui/API_CONTRACT.md) | 后端接口约定、错误模型与批量建域任务状态机 |
| [webui/FEATURES.md](webui/FEATURES.md) | 产品定位、功能清单、批量建域功能点与非目标 |
| [webui/DECISIONS.md](webui/DECISIONS.md) | 架构与产品决策及其取代关系 |
| [webui/README.md](webui/README.md) | 启动方式、架构概览与接口索引 |
| [webui/DEPLOY.md](webui/DEPLOY.md) | 依赖、首次部署、升级、回滚与排障 |
| [webui/USAGE.md](webui/USAGE.md) | 页面操作手册 |
| [webui/frontend/README.md](webui/frontend/README.md) | 前端结构、加载策略、已接真实 API 与验收覆盖 |
| [webui/OPTIMIZE.md](webui/OPTIMIZE.md) | 历史优化项与验收记录(含未完成旧项) |
| [webui/REDESIGN.md](webui/REDESIGN.md) | 单工作台重设计方案与实施历史（历史记录） |
| [webui/TASKS.md](webui/TASKS.md) | 历史开发清单与阶段记录 |
| [WEBUI_LESSONS.md](WEBUI_LESSONS.md) | 设计约束与历史教训 |

## 安全

- 配置文件 `cf_config.csv` / `cf_config.json`、`cf_web.db`、日志、导出与快照目录均不入库。
- 页面口令走请求头 `X-Auth-Token`；401 时页面显示访问口令输入框，成功后写入浏览器 `localStorage`。登录后可在顶栏修改口令，新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外，不存明文）。命令行口令不会写入日志，`-Status` 的进程命令行会对 `--password` 脱敏。
- 账号、域名与业务数据示例统一使用 `example.com` 等保留域名与 RFC 5737 文档地址。
- 生产使用前请确认配置文件的存放位置与访问权限；漏洞报告方式见 [SECURITY.md](SECURITY.md)。

## 许可证

Apache License 2.0，版权归 `xuchaoxin1375`，详见 [LICENSE](LICENSE)。

## 项目边界

- 本仓库独立维护 WebUI、领域模块、测试与文档，不依赖其他仓库的同步流程。
- 历史背景：项目最初从 `scripts` 仓库拆分而来，现作为独立项目维护；`cf_engine/` 是仓库自有引擎包，按当前定位持续演进，不保留过时的外部仓库约束。
