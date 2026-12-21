# WebUI 依赖与部署

本文说明 Cloudflare DNS WebUI 的依赖、首次部署、配置、升级与排障。日常操作见 [USAGE.md](USAGE.md)，接口与架构见 [README.md](README.md)。

适用范围：Windows 本机单用户；后台管理脚本 `serve-webui.ps1` 依赖 PowerShell 5.1+。其他平台可在仓库根目录前台运行 `uv run --locked python start_web_ui.py`，但未做验收，也不适用 `serve-webui.ps1` 的进程管理。

## 版本与依赖

| 组件 | 要求 | 说明 |
|---|---|---|
| uv | 已在 0.12.17 验证 | 管理 Python 环境与依赖，按 `uv.lock` 同步 `.venv` |
| Python | `>= 3.10`（`.python-version` 固定 3.13，已在 3.13.15 验证） | 依赖由 `uv` 安装到项目 `.venv` |
| Node.js | `^20.19.0` 或 `>=22.12.0`（已在 24.21.0 验证） | 仅构建前端，运行时不启动 Node |
| npm | 随 Node 安装（已在 11.19.0 验证） | 按 `package-lock.json` 安装前端依赖 |
| PowerShell | `5.1+` | `serve-webui.ps1` 的进程管理与 `-Lan` 等参数 |

Python 依赖声明在 [pyproject.toml](../pyproject.toml)，版本由 [uv.lock](../uv.lock) 锁定：

- 运行时依赖：`fastapi`、`uvicorn`、`python-multipart`（上传接口）、`requests`（Cloudflare API 请求）、`pandas` 与 `openpyxl`（CSV/Excel 配置读取）。
- 开发与验证依赖（`dependency-groups.dev`）：`httpx`（TestClient）、`playwright`（浏览器验收）、`pyright`、`ruff`。

前端依赖与锁文件在 [frontend/package.json](frontend/package.json)、[frontend/package-lock.json](frontend/package-lock.json)。`webui/frontend/dist/` 是构建产物，已被 Git 忽略；干净检出后必须构建，不能只同步 Python 依赖。

首次安装需要能访问 PyPI 与 npm registry；受限网络按实际环境配置镜像或代理，本文不固定地址。

## 首次部署

以下命令在仓库根目录执行。

- 同步 Python 环境：

  ```powershell
  uv sync --locked
  ```

  `uv sync --locked` 按 `uv.lock` 创建或更新 `.venv`，包含开发依赖；只运行服务时可用 `uv sync --locked --no-dev` 跳过测试与构建工具。

  成功判据：`uv run --locked python -c "import fastapi, uvicorn, multipart, requests, pandas, openpyxl"` 无输出、退出码为 `0`。

- 安装前端依赖并构建：

  ```powershell
  npm ci --prefix webui/frontend
  npm --prefix webui/frontend run build
  ```

  `npm ci` 按锁文件安装，适合部署；只在有意升级依赖时用 `npm install`。成功判据：生成 `webui/frontend/dist/index.html`。

- 准备账号配置。配置文件放在仓库外，可从模板复制：

  - JSON 模板：[examples/cf_config.template.json](../examples/cf_config.template.json)，支持 API Token 或 Email + Global API Key 两种认证方式，也可附加 `default_server_ip`、`email_routing_verified` 字段。
  - CSV 模板：[examples/cf_config.template.csv](../examples/cf_config.template.csv)，适用于 CSV/Excel 表格；必需列为 `cf_api_email`、`cf_api_key`，可选列为 `account`、`email_routing_verified`。需要 API Token 时使用 JSON 配置。

  示例 JSON 结构：

  ```json
  {
    "accounts": {
      "example-account": {
        "cf_api_token": "<YOUR_CLOUDFLARE_API_TOKEN>"
      }
    }
  }
  ```

  将模板复制到仓库外并填写真实凭据，例如 `<config-dir>/cf_config.json`。真实 Token、Key 与账号信息不要提交到 Git。

- 启动服务。显式指定配置路径，避免依赖默认桌面路径：

  ```powershell
  .\serve-webui.ps1 -Config <config-dir>/cf_config.json
  .\serve-webui.ps1 -Status
  ```

  默认监听 `127.0.0.1:8600`。需要局域网访问时（口令不是 Cloudflare API Token）：

  ```powershell
  $env:CF_WEB_PASSWORD = '<初始口令>'
  .\serve-webui.ps1 -Restart -Lan
  .\serve-webui.ps1 -Status
  ```

  无口令拒绝绑定 `0.0.0.0`；环境变量可避免口令留在命令行历史。`-Status` 会输出 `http://192.168.x.x:8600/`；浏览器首次打开会显示访问口令页，输入同一口令即可。进入后点顶栏钥匙图标可修改访问口令：新口令以 PBKDF2 哈希写入当前用户的 `cf_dashboard/auth.json`（Windows 默认 `%LOCALAPPDATA%\cf_dashboard\auth.json`），重启后仍生效，其他设备旧口令立即失效。后续启动优先使用口令文件，不再依赖环境变量或明文命令行参数。防火墙、忘记口令、切换回本机与 HTTP 安全边界见 [USAGE.md](USAGE.md) 的“局域网访问”。

- 验证：

  ```powershell
  Invoke-RestMethod http://127.0.0.1:8600/api/v1/meta
  ```

  浏览器打开 `http://127.0.0.1:8600/`，能加载账号列表与域名即可。也可以运行 API 冒烟：

  ```powershell
  .\tools\web_smoke.ps1 -Port 8601
  ```

  它使用临时假配置启动独立实例，不访问真实 Cloudflare 账号；成功输出 `SMOKE PASS`。

## 配置与运行时文件

| 路径 | 作用 | 是否入库 |
|---|---|---|
| `webui/frontend/dist/` | 前端构建产物，FastAPI 静态托管 | 否，必须构建 |
| `webui/frontend/node_modules/` | 前端构建依赖，仅构建时需要 | 否 |
| `.venv/` | uv 管理的 Python 虚拟环境 | 否，由 `uv sync --locked` 生成 |
| `webui.log`、`webui.log.1` | 服务日志，超过 512KB 轮转一份 | 否 |
| `<config-dir>/cf_web.db` | 任务历史与审计 SQLite（WAL） | 否，运行时生成 |
| `<config-dir>/cf_backup/` | 变更前快照默认目录 | 否，运行时生成 |
| `<config-dir>/cf_export/` | 导出文件默认目录 | 否，运行时生成 |
| `<config-dir>/cf_config.csv` 或 `.json` | 账号与默认配置 | 否，含凭据 |

- 配置路径默认取 `CF_CONFIG_PATH`，未设置时用 `~/Desktop/deploy_configs/cf_config.csv`；`-Config` 与 `--config` 可覆盖。
- 数据库、快照与导出目录都跟随配置文件所在目录，迁移配置时这些运行数据不会自动跟随。
- 页面内设置的出口代理只驻内存，重启后恢复启动参数或直连，不写入配置文件。
- 日志查看：`.\serve-webui.ps1 -Logs -Lines 100`。

## 端口与访问

| 端口 | 用途 |
|---|---|
| `8600` | WebUI 默认端口 |
| `8612` | Vite 开发服务器（`npm run dev`，仅开发） |
| `8613` | Vite 预览服务器（`npm run preview`，仅开发） |

- 默认仅监听 `127.0.0.1`，不对外暴露。
- `-Lan` 绑定 `0.0.0.0`，必须设置口令；浏览器首次打开会显示访问口令页，成功后写入 `localStorage`（`cf_token`）。
- 登录后顶栏钥匙图标可修改口令。当前口令校验通过后，新口令以 PBKDF2 哈希写入当前用户配置目录的 `cf_dashboard/auth.json`（Windows 默认 `%LOCALAPPDATA%\cf_dashboard\auth.json`）；该文件不在仓库内，只有哈希，但仍按敏感文件保护。其他设备旧口令立即失效，本浏览器自动改用新口令。
- 通过 `serve-webui.ps1` 启动时的口令来源优先级：`-NoPassword` 停用口令并归档口令文件 → 显式 `-Password` 临时覆盖 → 口令文件 → `CF_WEB_PASSWORD` → 上次运行进程的口令。页面修改成功后，后续 `-Restart` 默认使用口令文件，进程命令行不再带明文口令。
- 服务为 HTTP 明文，只应在可信局域网使用。服务器首次监听时 Windows 可能弹窗，需在服务器上允许；对方仍无法访问时，在服务器上以管理员 PowerShell 放行 TCP 端口：

  ```powershell
  New-NetFirewallRule -DisplayName 'cf_dashboard WebUI 8600' -Direction Inbound -Protocol TCP -LocalPort 8600 -Action Allow
  ```

- 切回仅本机：`.\serve-webui.ps1 -Restart -NoLan` 默认保留口令；要停用口令用 `-Restart -NoLan -NoPassword`，现有口令文件会归档为 `.disabled-<时间戳>`。
- 忘记口令：用 `.\serve-webui.ps1 -Restart -Lan -Password '<临时口令>'` 覆盖启动一次，进入后立即修改；或删除/改名 `auth.json` 后重新设置。口令文件只存哈希，无法反推原口令。
- 同一端口只跑一个实例；多实例可用 `-Port` 指定不同端口，用 `-Ports` 查看。

## 升级与回滚

升级前先停服务并备份配置目录中的运行数据：

```powershell
.\serve-webui.ps1 -Stop
Copy-Item <config-dir>/cf_web.db <config-dir>/cf_web.db.bak
```

如目录中存在 `cf_web.db-wal`、`cf_web.db-shm`，一并复制。配置文件和快照目录按同样方式备份。

升级步骤：

```powershell
git pull --ff-only
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
.\serve-webui.ps1 -Restart
.\serve-webui.ps1 -Status
```

- 后端代码（`cf_engine/`、`webui/backend/`、`start_web_ui.py`）在进程启动时加载，升级后必须 `-Restart`。
- 前端 `dist` 每次请求从磁盘读取，只改前端时重新构建后刷新页面即可；升级流程统一重启更省判断。
- `cf_web.db` 的缺列由后端启动时自动补齐；仍建议升级前备份。数据库结构升级后不保证能被更旧代码直接读取，回滚时如遇数据库错误，恢复备份的 `cf_web.db` 后再启动。

回滚到上一个提交：

```powershell
git checkout <previous-commit>
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
.\serve-webui.ps1 -Restart
```

如果回滚目标版本尚未使用 `uv.lock`，按该提交的部署说明同步依赖后再启动。

## 验证与测试

| 目的 | 命令 | 前置 |
|---|---|---|
| 服务状态与接口 | `.\serve-webui.ps1 -Status` | 服务已启动 |
| API 冒烟（假配置） | `.\tools\web_smoke.ps1 -Port 8601` | 已执行 `uv sync --locked`；端口空闲 |
| 后端契约测试 | `uv run --locked python -X utf8 -m unittest tests.test_webui tests.test_webui_extra` | 在仓库根目录执行 |
| 浏览器验收 | `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py` | 已构建 `dist`；已安装 Chromium |
| 全量门禁 | `.\tools\verify.ps1` | 开发依赖、Playwright Chromium、已执行 `npm ci` |

`tools\verify.ps1 -SkipVisual` 可跳过浏览器验收，只跑单测、编译、lint、构建与 API 冒烟。

安装 Playwright 浏览器：

```powershell
uv run --locked playwright install chromium
```

## 常见问题

| 现象 | 先查 | 处理 |
|---|---|---|
| `未找到 uv` | PATH 中是否有 `uv` | 安装 uv 后重新打开终端，在仓库根目录执行 `uv sync --locked` |
| `ModuleNotFoundError: No module named 'fastapi'` | 是否用项目环境执行 | 在仓库根目录执行 `uv sync --locked`，用 `uv run --locked python ...` 或 `.venv/Scripts/python.exe` 运行 |
| `Python 版本过低` 或依赖预检失败 | `uv run --locked python -V` | 在仓库根目录执行 `uv sync --locked`，不要绕过 `uv.lock` 手工装包 |
| `前端未构建：... npm run build` | `webui/frontend/dist/index.html` 是否存在 | 执行 `npm ci --prefix webui/frontend` 与 `npm --prefix webui/frontend run build` |
| `npm ci` 报 Node 版本不满足 `engines` | `node --version` | 升级到 Node `^20.19.0` 或 `>=22.12.0` |
| 启动 5 秒未就绪 | `.\serve-webui.ps1 -Logs -Lines 100` | 按日志处理；常见为依赖缺失、配置路径错误或端口冲突 |
| 端口被占用 | `.\serve-webui.ps1 -Port 8600 -Status`、`-Ports` | 停旧实例、换 `-Port`，或按提示选择空闲端口 |
| 页面能开但接口 404 | 进程启动时间是否早于代码修改 | `.\serve-webui.ps1 -Restart` |
| 返回 401 | 是否设置了口令 | 在页面输入口令；仍失败时检查浏览器 `localStorage` 的 `cf_token` 是否被清除，或重启时口令是否已更换 |
| 启动报口令文件不可用 | 文件是否损坏或被手工编辑 | 把 `auth.json` 改名或删除后重新设置；不要手工改哈希 |
| 修改口令失败 | 当前口令与目录权限 | 确认当前口令正确；检查 `%LOCALAPPDATA%/cf_dashboard` 是否可写。错误信息不会回显口令 |
| 重启后仍是旧口令 | 是否显式传了 `-Password` 或设置 `CF_WEB_PASSWORD` | 显式 `-Password` 优先于口令文件；不带口令参数的 `-Restart` 才使用口令文件 |
| `npm run build` 报入口体积超预算 | 首屏入口 JS 超过 450 kB / gzip 140 kB | 按 [前端 README](frontend/README.md) 的“构建体积”拆路由/面板或移除重依赖；不要调高 `chunkSizeWarningLimit` 静音 |
| 上传文件返回 500 | 项目环境是否完整 | 在仓库根目录重新执行 `uv sync --locked` |
| 局域网无法访问 | 是否使用 `-Lan` 且设置了口令 | 先在服务器本机访问 `http://<局域网IP>:8600/` 验证绑定，再检查 Windows 防火墙与访客/AP 隔离 |

## 平台边界

- Windows 是当前验证平台；`serve-webui.ps1` 的 `-Status`、`-Logs`、`-Restart`、`-Lan` 等管理能力都依赖 PowerShell。
- Linux/macOS 可尝试在仓库根目录执行 `uv sync --locked` 后前台运行 `uv run --locked python start_web_ui.py --config <config> --port 8600`，但未在本仓库验收；不要假定 `serve-webui.ps1` 或 Windows 路径默认值可用，启动时必须显式传 `--config`。
- 对外长期运行、开机自启、反向代理与 HTTPS 不在当前部署范围；需要时先补相应 Runbook 与验证，不直接套用本机 Hidden 进程方式。
