# Cloudflare DNS Dashboard

Cloudflare DNS WebUI：FastAPI 后端 + React/Vite 单工作台。项目从
`scripts` 仓库的 `wp/woocommerce/woo_df/pys/cf_api` 拆分而来，原 Python 主脚本
`cloudflare_dns_tool.py` 仍以副本形式保留在本仓库根目录，便于独立运行。

## 能力

- 多账号、多域名 DNS 记录的查询、预览、批量更新、删除、导入与导出
- 域名管理：账号级批量创建 zone、默认跳过已存在、查看/复制/导出 nameservers；顶栏账号与域名分开选择，账号需显式选中；侧栏“域名”二级菜单支持直接添加，默认不加载已有域名列表
- 失败清单重跑、请求异常报告、任务进度与日志
- 邮箱转发、跨账号查找、代理池与速度档位
- 服务端分页与前端本地筛选/排序，桌面与窄屏布局

## 目录

```text
cf_dashboard/
├─ cloudflare_dns_tool.py   # 引擎副本，来源见下节
├─ start_web_ui.py          # FastAPI 启动入口
├─ serve-webui.ps1          # Windows 后台服务管理
├─ webui/
│  ├─ backend/              # FastAPI 路由、任务与 SQLite
│  ├─ v2/                   # React + TypeScript 前端
│  ├─ drafts/               # 交互设计稿，静态 mock
│  └─ *.md                  # 部署、使用、决策与优化记录
├─ tests/                   # WebUI 后端契约与回归测试
├─ tools/                   # 验证、冒烟与引擎同步脚本
└─ WEBUI_LESSONS.md         # 设计约束与历史教训
```

## 引擎副本

`cloudflare_dns_tool.py` 是 scripts 仓库同名文件的**逐字副本**，拆分时版本为
`20260929`。本仓库的 `webui/backend/engine_adapter.py` 直接加载根目录这份副本。

升级引擎时从 scripts 仓库同步，不要在本仓库单独改引擎实现：

```powershell
powershell -File tools/sync-engine.ps1 -Source <scripts-repo>/wp/woocommerce/woo_df/pys/cf_api/cloudflare_dns_tool.py
```

只检查是否漂移、不写入：

```powershell
powershell -File tools/sync-engine.ps1 -Source <scripts-repo>/wp/woocommerce/woo_df/pys/cf_api/cloudflare_dns_tool.py -Check
```

同步后执行 `tools/verify.ps1 -SkipVisual`，确认后端契约仍然通过。引擎副本保留上游的
默认配置路径；启动时建议显式传 `-Config` 或设置 `CF_CONFIG_PATH`。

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
npm ci --prefix webui/v2
npm --prefix webui/v2 run build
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
python -m unittest tests.test_webui tests.test_webui_extra tests.test_db_migrate `
  tests.test_records_api tests.test_find_scan tests.test_log_events `
  tests.test_webui_api_paths tests.test_webui_email_routing tests.test_webui_proxy `
  tests.test_zones_api
```

浏览器验收需要安装开发依赖与 Chromium：

```powershell
pip install -r webui/requirements-dev.txt
python -m playwright install chromium
```

## 文档

- [webui/README.md](webui/README.md)：架构、接口与启动方式
- [webui/DEPLOY.md](webui/DEPLOY.md)：依赖、首次部署、升级与排障
- [webui/USAGE.md](webui/USAGE.md)：页面操作
- [webui/DECISIONS.md](webui/DECISIONS.md)：关键决策
- [webui/OPTIMIZE.md](webui/OPTIMIZE.md)：优化项与验收证据
- [WEBUI_LESSONS.md](WEBUI_LESSONS.md)：设计约束与历史教训
- [CONTRIBUTING.md](CONTRIBUTING.md)：开发、验证与提交约定
- [SECURITY.md](SECURITY.md)：漏洞报告与敏感信息处理

## 安全

- 配置文件 `cf_config.csv` / `cf_config.json`、`cf_web.db`、日志、导出与快照目录均不入库。
- 页面口令走请求头 `X-Auth-Token`；401 时页面显示访问口令输入框，成功后写入浏览器 `localStorage`。登录后可在顶栏修改口令，新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外，不存明文）。命令行口令不会写入日志，`-Status` 的进程命令行会对 `--password` 脱敏。
- 账号、域名与业务数据示例统一使用 `example.com` 等保留域名与 RFC 5737 文档地址；引擎副本保留上游的帮助示例。
- 生产使用前请确认配置文件的存放位置与访问权限；漏洞报告方式见 [SECURITY.md](SECURITY.md)。

## 许可证

Apache License 2.0，版权归 `xuchaoxin1375`，详见 [LICENSE](LICENSE)。

## 与 scripts 仓库的关系

- 本仓库负责 WebUI 与引擎副本；scripts 仓库保留 CLI、引擎测试与其他工具。
- 引擎公共 API 变化会影响本仓库，修改 scripts 侧引擎后应同步副本并重跑本仓库测试。
- 本仓库不反向修改 scripts 仓库；跨仓库变更分别提交。
