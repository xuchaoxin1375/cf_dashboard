# Cloudflare DNS Dashboard

在浏览器中管理多个 Cloudflare 账号与域名的单机 Web 工具：FastAPI 后端 + React/Vite 单页前端，支持 DNS 记录维护、批量操作、域名管理、邮箱转发、出口代理与可信局域网访问。

## 功能

- 多账号、多域名 DNS 记录的查询、预览、批量更新、删除、导入与导出
- 域名管理：账号级批量创建 zone、默认跳过已存在、查看/复制/导出 nameservers；批量建域为后台异步任务，支持调整并发与重试参数、实时进度、逐项状态、限流退避、取消、继续未处理项与重试失败项
- 跨账号待迁移域名移除：域名管理页顶部“移除待迁移”打开弹窗，先选择“当前账号”或“全部账号”范围，再创建后端异步任务并行扫描选中账号（最多同时扫描 4 个账号）中状态为 `moved` 的域名；扫描过程中显示并发槽位、各账号状态与 Zone 总数/待迁移数量明细、实时发现域名紧凑表格与进度日志，完成后在同一表格勾选确认，后台删除前逐项复核状态；支持取消、失败项重试、更换范围、刷新恢复、缓存失效与审计
- 批量操作任务、失败清单重跑、请求异常报告、任务进度与日志
- 邮箱转发、跨账号查找、出口代理与速度档位
- 服务端分页与前端本地筛选/排序，桌面与窄屏布局
- 访问口令与可信局域网访问

## 环境要求

- Windows 10/11（当前验证平台）
- uv（管理 Python 依赖与虚拟环境）
- Python >= 3.10（`.python-version` 固定使用 3.13）
- Node.js `^20.19.0` 或 `>=22.12.0`（仅构建前端）
- PowerShell 5.1+（`serve-webui.ps1`）

## 快速开始

首次部署前确认已安装 uv 与 Node.js。以下命令在仓库根目录执行：

```powershell
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
.\serve-webui.ps1 -Config <config>
```

配置模板见 [examples/cf_config.template.json](examples/cf_config.template.json) 与 [examples/cf_config.template.csv](examples/cf_config.template.csv)，请复制到仓库外填写真实凭据；格式与部署步骤见 [webui/DEPLOY.md](webui/DEPLOY.md)。

打开 [http://localhost:8600/](http://localhost:8600/)。默认仅监听 `127.0.0.1`；对外监听必须加 `-Lan -Password <初始口令>`。

局域网访问：

```powershell
$env:CF_WEB_PASSWORD = '<初始口令>'
.\serve-webui.ps1 -Restart -Lan
.\serve-webui.ps1 -Status
```

浏览器打开局域网地址后输入同一口令；进入后点顶栏钥匙图标修改为长期口令。新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外），重启后仍生效，其他设备旧口令立即失效。防火墙放行、忘记口令与安全边界见 [webui/USAGE.md](webui/USAGE.md#局域网访问)。

## 服务管理

- `.\serve-webui.ps1`：后台启动 8600，已在运行则复用
- `.\serve-webui.ps1 -Status`：查看进程、端口与接口
- `.\serve-webui.ps1 -Restart`：重启并保持现有配置
- `.\serve-webui.ps1 -Stop`：停止指定端口的服务
- `.\serve-webui.ps1 -Logs -Lines 100`：查看 `webui.log`
- `.\serve-webui.ps1 -Ports`：列出本机所有 WebUI 服务

后端代码改动后必须 `-Restart`；前端重新构建后刷新页面即可。完整参数与排障见 [webui/README.md](webui/README.md) 与 [webui/DEPLOY.md](webui/DEPLOY.md)。

## 验证

```powershell
powershell -File tools/verify.ps1 -SkipVisual   # 单测、编译、lint、构建、API 冒烟
powershell -File tools/verify.ps1               # 追加 Playwright 浏览器验收
```

单独跑后端契约测试：

```powershell
uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra tests.test_webui_auth `
  tests.test_db_migrate tests.test_records_api tests.test_find_scan tests.test_log_events `
  tests.test_webui_api_paths tests.test_webui_email_routing tests.test_webui_proxy `
  tests.test_zones_api tests.test_zone_batch_tasks tests.test_zone_removal_tasks tests.test_jobs_runner tests.test_cf_engine
```

浏览器验收需要安装 Chromium：

```powershell
uv run --locked playwright install chromium
```

## 文档

下表是文档唯一归属地图：同一事实只在本表指定的正本维护，其他文档只保留入口或最短提示。

| 文档 | 负责内容 |
| --- | --- |
| [README.md](README.md) | 项目概览、快速开始、服务管理与文档地图 |
| [AGENTS.md](AGENTS.md) | 代理协作入口、验证命令、改动约束与文档入口 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 开发环境、依赖升级、验证要求与提交约定 |
| [SECURITY.md](SECURITY.md) | 敏感信息边界与漏洞报告 |
| [webui/README.md](webui/README.md) | 启动方式、架构概览与接口索引 |
| [webui/FEATURES.md](webui/FEATURES.md) | 产品定位、功能清单与边界 |
| [webui/DEPLOY.md](webui/DEPLOY.md) | 依赖、首次部署、配置、升级、回滚与排障 |
| [webui/USAGE.md](webui/USAGE.md) | 页面操作手册 |
| [webui/API_CONTRACT.md](webui/API_CONTRACT.md) | 后端接口约定、错误模型与批量建域/待迁移域名移除任务状态机 |
| [webui/BACKEND.md](webui/BACKEND.md) | 后端模块职责、依赖方向、状态归属与扩展步骤 |
| [webui/DECISIONS.md](webui/DECISIONS.md) | 架构与产品决策 |
| [webui/frontend/README.md](webui/frontend/README.md) | 前端结构、加载策略、接口覆盖与验收 |

## 目录

| 路径 | 职责 |
| --- | --- |
| `cf_engine/` | Cloudflare 引擎包：配置、传输、限流与代理、DNS/zone/邮箱操作、批量任务与 provision |
| `webui/backend/` | FastAPI 路由、任务、领域模块与 SQLite |
| `webui/frontend/` | React + TypeScript 前端 |
| `start_web_ui.py`、`serve-webui.ps1` | 服务启动入口与 Windows 后台服务管理 |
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
