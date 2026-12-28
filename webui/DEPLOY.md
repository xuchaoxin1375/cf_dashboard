# WebUI 依赖与部署

本文说明 Cloudflare DNS WebUI 的依赖、首次部署、配置、升级与排障。日常操作见 [USAGE.md](USAGE.md)，接口与架构见 [README.md](README.md)。

适用范围：Windows 本机单用户；后台管理脚本 `serve-webui.ps1` 依赖 PowerShell 5.1+。网站拨测的目标部署服务器为 Linux，可将整个 WebUI 部署到能正常访问目标站点的服务器并按“Linux 部署与 systemd 守护”运行；Linux 启动与 systemd 示例未在本仓库的 Linux 实机验证，Windows 仍为当前验证平台。

## 版本与依赖

| 组件 | 要求 | 获取与说明 |
|---|---|---|
| uv | 已在 0.12.17 验证 | 管理 Python 环境与依赖，按 `uv.lock` 同步 `.venv`；安装见 [uv 官方安装说明](https://docs.astral.sh/uv/getting-started/installation/) |
| Python | `>= 3.10`（`.python-version` 固定 3.13，已在 3.13.15 验证） | 通常由 uv 按 `.python-version` 自动准备；若自动下载受限，可自行安装 Python 3.13 后重试 |
| Node.js | `^20.19.0` 或 `>=22.12.0`（已在 24.21.0 验证） | 仅构建前端，运行时不启动 Node；下载见 [Node.js 官网](https://nodejs.org/en/download) |
| npm | 随 Node 安装（已在 11.19.0 验证） | 按 `package-lock.json` 安装前端依赖 |
| PowerShell | `5.1+` | `serve-webui.ps1` 的进程管理与 `-Lan` 等参数 |
| Git | 建议安装 | 克隆仓库与执行 `git pull` 升级；安装见 [Git 官网](https://git-scm.com/downloads)。使用 ZIP 包可不安装 |

Python 依赖声明在 [pyproject.toml](../pyproject.toml)，版本由 [uv.lock](../uv.lock) 锁定：

- 运行时依赖：`fastapi`、`uvicorn`、`python-multipart`（上传接口）、`requests`（Cloudflare API 请求）、`pandas` 与 `openpyxl`（CSV/Excel 配置读取）。
- 开发与验证依赖（`dependency-groups.dev`）：`httpx`（TestClient）、`playwright`（浏览器验收）、`pyright`、`ruff`。

前端依赖与锁文件在 [frontend/package.json](frontend/package.json)、[frontend/package-lock.json](frontend/package-lock.json)。`webui/frontend/dist/` 是构建产物，已被 Git 忽略；干净检出后必须构建，不能只同步 Python 依赖。

首次安装需要能访问 PyPI 与 npm registry；受限网络按实际环境配置镜像或代理，本文不固定地址。

## 首次部署

以下命令均在仓库根目录的 PowerShell 中执行。如果运行 `.\serve-webui.ps1` 时提示“在此系统上禁止运行脚本”，在命令前加 `powershell -NoProfile -ExecutionPolicy Bypass -File`，其余参数保持不变（只影响本次调用，不修改系统策略）。例如：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\serve-webui.ps1 -Status
```

### 获取代码

还没有仓库代码时，用 Git 克隆；后续升级也可直接执行 `git pull`：

```powershell
git clone https://github.com/xuchaoxin1375/cf_dashboard.git
cd cf_dashboard
```

也可以下载 ZIP 并解压到任意非系统目录；ZIP 包没有 Git 历史，升级方式见“从 ZIP 包升级”。

### 安装依赖并构建前端

同步 Python 环境：

```powershell
uv sync --locked
```

`uv sync --locked` 按 `uv.lock` 创建或更新 `.venv`，包含开发依赖；只运行服务时可用 `uv sync --locked --no-dev` 跳过测试与构建工具。

成功判据：`uv run --locked python -c "import fastapi, uvicorn, multipart, requests, pandas, openpyxl"` 无输出、退出码为 `0`。

安装前端依赖并构建：

```powershell
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
```

`npm ci` 按锁文件安装，适合部署；只在有意升级依赖时用 `npm install`。成功判据：生成 `webui/frontend/dist/index.html`。

### 准备 Cloudflare API Token 与账号配置

1. 在 Cloudflare 控制台创建 API Token，官方步骤见 [Create API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/)。选择 **Create token** 后使用 **Start from scratch**（或自定义 Token），按实际会用到的功能添加权限：

   | 使用场景 | 建议权限 |
   | --- | --- |
   | 查看账号下的域名与 DNS 记录 | `Zone: Read`、`DNS: Read` |
   | 新增、编辑、删除 DNS 记录 | `DNS: Edit` |
   | 添加、移除、催激活域名 | `Zone: Edit` |
   | 配置 SSL、安全、加速等 Zone 设置 | `Zone Settings: Edit` |
   | 邮箱转发 | `Email Routing Addresses`、`Email Routing Rules` 与相关 Settings 权限（均选 Edit；以 Token 创建页的权限名称为准） |
   | 使用“添加域名”或“邮箱转发”时解析账号 ID | `Account Settings: Read` |

   Cloudflare 控制台的权限名称可能随版本显示为 Read/Edit 或 Read/Write，按对应名称勾选即可；权限不足时相关操作会返回 403。Token 密钥只在创建时显示一次，请立即保存到安全位置。

2. 将配置模板复制到仓库外，再填入真实凭据：

   ```powershell
   New-Item -ItemType Directory -Force "$HOME/cf_dashboard_config" | Out-Null
   Copy-Item examples/cf_config.template.json "$HOME/cf_dashboard_config/cf_config.json"
   ```

   编辑 `$HOME/cf_dashboard_config/cf_config.json`，把 `<YOUR_CLOUDFLARE_API_TOKEN>` 替换为真实 Token。`accounts` 下的键名 `example-account` 是页面显示的账号名称，可以改成容易辨认的名字；多个账号就添加多个条目：

   ```json
   {
     "accounts": {
       "personal": {
         "cf_api_token": "<YOUR_CLOUDFLARE_API_TOKEN>"
       },
       "team": {
         "cf_api_token": "<YOUR_SECOND_CLOUDFLARE_API_TOKEN>"
       }
     }
   }
   ```

   JSON 也支持 Email + Global API Key（`cf_api_email` 与 `cf_api_key`）方式，但优先推荐 API Token；还可附加 `default_server_ip`、`email_routing_verified`、`cf_account_email` 可选字段。`cf_account_email` 表示账号注册邮箱（小写规范化），配置有效时作为邮箱转发默认目标并出现在目标地址响应中：Token 账号仅使用显式 `cf_account_email`（不改变认证字段与 `email` 语义），Global API Key 账号缺省回退 `cf_api_email`；缺失或格式无效时视为未配置，不猜测。CSV 模板见 [examples/cf_config.template.csv](../examples/cf_config.template.csv)，必需列为 `cf_api_email`、`cf_api_key`，可选列为 `account`、`email_routing_verified`、`cf_account_email`（CSV/Excel 同名列，空值忽略）。需要 API Token 时使用 JSON 配置；真实配置、Token 与 Key 放在仓库外，不要提交到 Git。

### 启动与验证

显式指定配置路径，避免依赖默认桌面路径：

```powershell
.\serve-webui.ps1 -Config "$HOME/cf_dashboard_config/cf_config.json"
.\serve-webui.ps1 -Status
```

默认监听 `127.0.0.1:8600`。如果 8600 被其他程序占用，脚本会提示输入新端口（直接回车自动顺延）。`-Status` 应显示 `WebUI 正常（200）`、绑定 `127.0.0.1` 和本地入口地址。浏览器打开 [http://127.0.0.1:8600/](http://127.0.0.1:8600/)，在顶栏依次选择账号和域名，能看到 DNS 记录即部署成功。

需要局域网访问时，先设置初始访问口令（口令不是 Cloudflare API Token），再绑定 `0.0.0.0`：

```powershell
$env:CF_WEB_PASSWORD = '<初始口令>'
.\serve-webui.ps1 -Restart -Lan
.\serve-webui.ps1 -Status
```

上面的 `-Restart -Lan` 假定 8600 上的服务正在运行；若服务已停止，改用 `.\serve-webui.ps1 -Config "$HOME/cf_dashboard_config/cf_config.json" -Lan` 并同样先设置口令。无口令拒绝绑定 `0.0.0.0`；环境变量可避免口令留在命令行历史。`-Status` 会输出 `http://192.168.x.x:8600/`；浏览器首次打开会显示访问口令页，输入同一口令即可。进入后点顶栏钥匙图标可修改访问口令：新口令以 PBKDF2 哈希写入当前用户的 `cf_dashboard/auth.json`（Windows 默认 `%LOCALAPPDATA%\cf_dashboard\auth.json`），重启后仍生效，其他设备旧口令立即失效。后续启动优先使用口令文件，不再依赖环境变量或明文命令行参数。防火墙、忘记口令、切换回本机与 HTTP 安全边界见 [USAGE.md](USAGE.md#局域网访问)。

验证服务元信息，成功时返回包含 `version` 字段的 JSON：

```powershell
Invoke-RestMethod http://127.0.0.1:8600/api/v1/meta
```

也可以运行 API 冒烟：它使用临时假配置启动独立实例，不访问真实 Cloudflare 账号，成功输出 `SMOKE PASS`。

```powershell
.\tools\web_smoke.ps1 -Port 8601
```

## 配置与运行时文件

| 路径 | 作用 | 是否入库 |
|---|---|---|
| `webui/frontend/dist/` | 前端构建产物，FastAPI 静态托管 | 否，必须构建 |
| `webui/frontend/node_modules/` | 前端构建依赖，仅构建时需要 | 否 |
| `.venv/` | uv 管理的 Python 虚拟环境 | 否，由 `uv sync --locked` 生成 |
| `webui.log`、`webui.log.1` | 服务日志，超过 512KB 轮转一份 | 否 |
| `<config-dir>/cf_web.db` | 任务历史、审计、跨账号目录快照与网站拨测站点/设置/历史 SQLite（WAL；运行时可能同时存在 `cf_web.db-wal`、`cf_web.db-shm`） | 否，运行时生成 |
| `<config-dir>/cf_backup/` | 变更前快照默认目录 | 否，运行时生成 |
| `<config-dir>/cf_export/` | 导出文件默认目录 | 否，运行时生成 |
| `<config-dir>/cf_config.csv` 或 `.json` | 账号与默认配置 | 否，含凭据 |
| `%LOCALAPPDATA%\cf_dashboard\auth.json` | 页面访问口令的 PBKDF2 哈希（Windows 默认位置） | 否，仓库外；按敏感文件保护 |

- 配置路径默认取 `CF_CONFIG_PATH`，未设置时用 `~/Desktop/deploy_configs/cf_config.csv`；`-Config` 与 `--config` 可覆盖。
- 数据库、快照与导出目录都跟随配置文件所在目录，迁移配置时这些运行数据不会自动跟随。
- 备份或迁移运行数据时，先停止服务，并把 `cf_web.db` 与同目录中存在的 `cf_web.db-wal`、`cf_web.db-shm` 一起复制；只复制 `cf_web.db` 可能漏掉尚未合并的写入。
- 全局“出口代理”弹窗只作用于 Cloudflare API，配置驻内存，重启后恢复启动参数或直连，不写入配置文件；拨测模块使用独立拨测代理，保存到配置同目录的 `cf_web.db`（含凭据），重启后保留，请限制数据库文件与配置目录访问权限。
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
- 忘记口令：服务仍在运行时用 `.\serve-webui.ps1 -Restart -Lan -Password '<临时口令>'` 覆盖启动一次，进入后立即修改；服务已停止时在启动命令中加入 `-Config`、`-Lan` 与 `-Password '<临时口令>'`。也可以删除或改名 `auth.json` 后重新设置；口令文件只存哈希，无法反推原口令。
- 同一端口只跑一个实例；多实例可用 `-Port` 指定不同端口，用 `-Ports` 查看。

## Linux 部署与 systemd 守护

用于把整个 WebUI 部署到能正常访问目标网站的 Linux 服务器（例如需要从境外网络发起拨测）。以下命令以 Debian/Ubuntu 风格为例，服务用户、安装目录与路径可按实际调整；这些步骤未在 Linux 实机验证，首次部署请配合 `curl` 与页面实际走查确认。

前提：

- 已安装 `git`、`uv`、Node.js `^20.19.0` 或 `>=22.12.0` 与 npm；Python 运行时由 `uv sync --locked` 按 `.python-version` 准备。
- 服务器能访问 PyPI 与 npm registry；访问目标网站与 DoH（`cloudflare-dns.com` / `dns.google`）的网络链路正常，或被配置的出口代理可达。
- 对外监听必须启用访问口令；HTTP 明文只用于可信内网，建议配合防火墙白名单、SSH 隧道或反向代理 TLS，不直接暴露公网。

准备目录与代码：

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin cf-dashboard
sudo mkdir -p /opt/cf-dashboard /var/lib/cf-dashboard /var/log/cf-dashboard
sudo chown -R cf-dashboard:cf-dashboard /var/lib/cf-dashboard /var/log/cf-dashboard
sudo git clone https://github.com/xuchaoxin1375/cf_dashboard.git /opt/cf-dashboard
cd /opt/cf-dashboard
sudo -u cf-dashboard uv sync --locked --no-dev
sudo -u cf-dashboard npm ci --prefix webui/frontend
sudo -u cf-dashboard npm --prefix webui/frontend run build
```

配置与运行数据：把仓库外准备好的账号配置放到 `/var/lib/cf-dashboard/cf_config.json` 并限制权限；数据库 `cf_web.db`、拨测站点/设置/历史与网站在同目录生成。`/var/lib/cf-dashboard` 需要服务用户可写：

```bash
sudo cp /path/to/cf_config.json /var/lib/cf-dashboard/cf_config.json
sudo chown cf-dashboard:cf-dashboard /var/lib/cf-dashboard/cf_config.json
sudo chmod 600 /var/lib/cf-dashboard/cf_config.json
```

初始化访问口令文件（推荐流程）：先只在回环地址临时启动一次，通过 SSH 隧道打开页面并在顶栏钥匙入口修改为长期口令，修改会把 PBKDF2 哈希写入 `/var/lib/cf-dashboard/auth.json`：

```bash
sudo -u cf-dashboard /opt/cf-dashboard/.venv/bin/python /opt/cf-dashboard/start_web_ui.py \
  --host 127.0.0.1 --port 8600 \
  --config /var/lib/cf-dashboard/cf_config.json \
  --password '<初始口令>' \
  --auth-file /var/lib/cf-dashboard/auth.json
# 在本地另开终端建立隧道后访问 http://127.0.0.1:8600/ 修改口令：
# ssh -L 8600:127.0.0.1:8600 <user>@<server>
```

确认 `/var/lib/cf-dashboard/auth.json` 已生成后按 `Ctrl+C` 停止临时进程。也可以先在 systemd 启动命令中临时使用 `--password` 启动一次并修改口令，随后改为 `--auth-file`；不要把长期口令写入公开文档或提交到仓库。若需要重启后仍保留出口代理列表，可在 `ExecStart` 中增加 `--proxy-file /etc/cf-dashboard/proxies.txt` 或一个或多个 `-P <url>`；代理文件权限设为 `600`。

systemd 单元示例 `/etc/systemd/system/cf-dashboard.service`：

```ini
[Unit]
Description=cf_dashboard WebUI
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=cf-dashboard
Group=cf-dashboard
WorkingDirectory=/opt/cf-dashboard
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/cf-dashboard/.venv/bin/python /opt/cf-dashboard/start_web_ui.py \
  --host 0.0.0.0 --port 8600 \
  --config /var/lib/cf-dashboard/cf_config.json \
  --auth-file /var/lib/cf-dashboard/auth.json \
  --log-file /var/log/cf-dashboard/webui.log
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=/var/lib/cf-dashboard /var/log/cf-dashboard

[Install]
WantedBy=multi-user.target
```

启用、检查与日志：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cf-dashboard
sudo systemctl status cf-dashboard --no-pager
curl -fsS http://127.0.0.1:8600/api/v1/meta
curl -fsS -H 'X-Auth-Token: <口令>' http://127.0.0.1:8600/api/v1/site-probes/sites
sudo tail -n 100 /var/log/cf-dashboard/webui.log
sudo journalctl -u cf-dashboard -n 100 --no-pager
```

- 防火墙只放行可信来源访问 8600，或让其仅监听回环并通过带 HTTPS 的反向代理/内网访问；不要绕过口令直接暴露公网。
- 网站拨测的定时调度线程随 WebUI 进程运行，进程需持续运行；定时设置、站点、出口代理、轮次/运行项与站点历史保存在 `/var/lib/cf-dashboard/cf_web.db`。升级时重新执行 `uv sync --locked`、`npm ci`、`npm run build` 后 `sudo systemctl restart cf-dashboard`。
- 备份时先停服务，一并复制 `/var/lib/cf-dashboard/cf_web.db*`、`cf_config.json`、`auth.json` 与代理文件（如使用）；这些文件含凭据或运行数据，不得入库。
- 若在“出口配置”页签选择默认出口或单站覆盖“走拨测代理”，请在该页签添加并启用至少一个拨测代理（仅支持 HTTP/HTTPS，可先点“发现本机代理”或手动添加并测试连通性）；发现功能只读检查当前主机代理进程、mihomo 运行时配置与回环控制 API，不保存结果、不返回 secret/凭据/本机路径，WSL/容器内的入口需手动填写；需要代理但无可用代理时保存与发起会被拒绝，不会回退直连。全局“出口代理”不影响拨测出口。

## 升级与回滚

升级会同时更新后端代码、Python 依赖和前端构建产物；只执行 `git pull` 不会让新版本生效。升级前先记录当前配置路径、端口和访问模式，并备份运行数据。

### 升级前准备

在仓库根目录打开 PowerShell，按实际情况修改下面的变量（示例使用前面创建的 JSON 配置；CSV/Excel 配置把 `$configPath` 改成实际路径即可）：

```powershell
$configPath = "$HOME/cf_dashboard_config/cf_config.json"
$configDir = Split-Path -Parent $configPath
$port = 8600
git rev-parse --short HEAD
```

记下最后一条命令输出的提交短哈希，回滚时使用。确认服务当前状态：

```powershell
.\serve-webui.ps1 -Port $port -Status
```

若显示绑定 `0.0.0.0`，说明当前是局域网模式，升级后启动时也要带 `-Lan`。然后停止服务并备份数据库与配置：

```powershell
.\serve-webui.ps1 -Port $port -Stop
$backupDir = "$configDir/backup-$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory -Force $backupDir | Out-Null
Get-ChildItem -LiteralPath $configDir -Filter 'cf_web.db*' | Copy-Item -Destination $backupDir
Copy-Item -LiteralPath $configPath -Destination $backupDir
```

备份目录位于配置目录下，包含 `cf_web.db`（以及存在时的 `cf_web.db-wal`、`cf_web.db-shm`）和配置文件；其中仍有凭据与数据，请勿提交到 Git 或公开分享。快照与导出目录如也需要保留，可按同样方式复制。

`-Restart` 只能在旧服务仍在运行时沿用配置、端口和绑定模式；执行 `-Stop` 后旧进程信息已消失，必须用显式参数重新启动。

### 从 Git 升级

确认工作区没有会妨碍更新的未提交改动：

```powershell
git status --short
```

应无输出。若显示有本地修改，先确认并处理这些改动（不要用 `git reset --hard` 直接丢弃），否则 `git pull --ff-only` 可能拒绝执行。

```powershell
git pull --ff-only
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
```

启动更新后的服务。本机模式：

```powershell
.\serve-webui.ps1 -Config $configPath -Port $port
.\serve-webui.ps1 -Port $port -Status
```

局域网模式（原来绑定 `0.0.0.0` 时）：已有 `auth.json` 口令文件可直接启动；没有口令文件时先在当前 shell 设置 `CF_WEB_PASSWORD`：

```powershell
$env:CF_WEB_PASSWORD = '<原口令>'
.\serve-webui.ps1 -Config $configPath -Port $port -Lan
.\serve-webui.ps1 -Port $port -Status
```

启动成功后打开页面，在顶栏选择账号和域名，确认记录能加载；异常时查看日志：

```powershell
.\serve-webui.ps1 -Logs -Lines 100
```

如果升级时没有停止服务（例如只重建了前端），对仍在运行的服务执行 `.\serve-webui.ps1 -Restart` 可沿用当前配置、端口和绑定模式；前端重新构建后刷新页面即可。

### 从 ZIP 包升级

如果最初下载的是 ZIP 包，当前目录不是 Git 仓库，不能执行 `git pull`：

- 按“升级前准备”停止服务并备份运行数据。
- 把新版 ZIP 解压到新目录，在新目录执行 `uv sync --locked`、`npm ci --prefix webui/frontend`、`npm --prefix webui/frontend run build`。
- 在新目录用同一份配置启动：`.\serve-webui.ps1 -Config $configPath -Port $port`（局域网再加 `-Lan` 与口令），确认页面和数据正常后再决定是否删除旧目录；保留旧目录可直接用于回滚。

### 回滚

回滚代码与依赖（Git 安装方式）：

```powershell
.\serve-webui.ps1 -Port $port -Stop
git checkout <previous-commit>
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
```

把 `<previous-commit>` 换成升级前记下的提交短哈希。`git checkout` 后处于分离 HEAD 状态；再次升级前先执行 `git checkout main` 回到主分支，再按升级步骤操作。如果回滚目标版本尚未使用 `uv.lock`，按该提交的部署说明同步依赖后再启动。

数据库结构升级后不保证能被旧代码直接读取。仅当旧版本启动或读取数据库报错、且确认要回滚数据时，再恢复升级前备份；先确保服务已停止，并只替换配置目录下的 `cf_web.db*`：

```powershell
$backupDir = Get-ChildItem -LiteralPath $configDir -Filter 'backup-*' -Directory |
  Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
if ($backupDir -and (Test-Path -LiteralPath "$backupDir/cf_web.db")) {
  Get-ChildItem -LiteralPath $configDir -Filter 'cf_web.db*' | Remove-Item -Force
  Get-ChildItem -LiteralPath $backupDir -Filter 'cf_web.db*' | Copy-Item -Destination $configDir
  Write-Host "已从 $backupDir 恢复数据库文件"
} else {
  Write-Host '未找到可用的 backup-* 数据库备份，本次未修改数据库'
}
```

恢复后重新启动（局域网模式按上文加 `-Lan`）：

```powershell
.\serve-webui.ps1 -Config $configPath -Port $port
.\serve-webui.ps1 -Port $port -Status
```

ZIP 包安装的回滚：停止服务，恢复到旧版目录后用同一份 `$configPath` 启动；如遇数据库不兼容，按上面的方式从 `backup-*` 恢复数据库文件。

## 验证与测试

| 目的 | 命令 | 前置 |
|---|---|---|
| 服务状态与接口 | `.\serve-webui.ps1 -Status` | 服务已启动 |
| 运行实例门禁 | `.\serve-webui.ps1 -Status -RequireFresh -Port 8600` | 服务已启动；退出码 0 最新、1 过期/未就绪、3 未发现 WebUI |
| API 冒烟（假配置） | `.\tools\web_smoke.ps1 -Port 8601` | 已执行 `uv sync --locked`；端口空闲 |
| 后端契约测试 | `uv run --locked python -X utf8 tools/run_backend_tests.py` | 在仓库根目录执行；默认按测试文件多 worker 并行（`--jobs 0` 自动上限 4，`--jobs 1` 串行），输出逐用例耗时与最慢用例/模块汇总 |
| 浏览器验收 | `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py` | 已构建 `dist`；已安装 Chromium |
| 全量门禁 | `.\tools\verify.ps1` | 开发依赖、Playwright Chromium、已执行 `npm ci` |

`tools\verify.ps1 -SkipVisual` 可跳过浏览器验收，只跑单测、编译、lint、构建、API 冒烟与常驻实例检查。`tools\verify.ps1` 按依赖并行执行步骤（默认最多 4 个步骤，`-Jobs 0` 自动、`-Jobs 1` 回退串行），`frontend-build` 完成后才运行 `api-smoke`、`live-service` 与 `visual-accept`；实时按步骤前缀输出日志、步骤开始行 `[RUN]` 与无输出超过 10 秒时的 `[alive]` 心跳，记录每步耗时，结束输出 `[summary]` 最慢步骤摘要与含 `elapsed_s` 的汇总 JSON；`tools\web_smoke.ps1` 轮询任务终态并输出启动/就绪/总耗时与状态变化耗时，不再固定等待。`live-service` 步骤会调用 `serve-webui.ps1 -Status -RequireFresh` 和只读的 `tools/live_route_check.py`（比较运行实例 OpenAPI 路由与当前代码、检查 SPA 首页），发现运行中的旧实例时返回失败；未发现运行实例时标记 `SKIP`。默认检查 8600，可用 `-LivePort` 指定其他端口。运行实例检查只读，不会触发 Cloudflare 写入或重启服务。

浏览器验收默认采集截图；快速回归可加 `--no-shots` 跳过截图，`--cleanup-shots` 在成功后清理截图目录（失败时保留）；默认输出每个 suite 的启动行、每个业务分段完成耗时 `[section]`、分段运行超过 10 秒无新输出时的 `[heartbeat]` 心跳与总耗时/最慢 5 段，`--timing` 额外输出 startup/server-ready/browser-launch 等初始化阶段。多 suite 默认按 suite 多进程并行（`--jobs N`，0=自动按 CPU 上限 4，`--jobs 1` 回退串行），每个 worker 使用独立服务、浏览器与夹具。用例按业务域分组，可用 `--only <组>`（如 `--only core,export`）只跑受影响组，`--smoke` 跑约 3 秒核心冒烟；组名为 `core`、`removal`、`responsive`、`directory`、`settings`、`export`、`probe`、`link`、`auth`、`smoke`。`verify.ps1` 的 `-VisualSuites` 对应 `--only`，默认传 `--no-shots`，需要截图时加 `-Shots`。

安装 Playwright 浏览器：

```powershell
uv run --locked playwright install chromium
```

## 常见问题

| 现象 | 先查 | 处理 |
|---|---|---|
| 提示“在此系统上禁止运行脚本” | 当前 PowerShell 执行策略 | 在 `.\serve-webui.ps1` 命令前加 `powershell -NoProfile -ExecutionPolicy Bypass -File`，其余参数不变（例如 `powershell -NoProfile -ExecutionPolicy Bypass -File .\serve-webui.ps1 -Status`）；也可在个人电脑且组织允许时执行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 后重新打开终端 |
| `未找到 uv` | PATH 中是否有 `uv` | 安装 uv 后重新打开终端，在仓库根目录执行 `uv sync --locked` |
| `ModuleNotFoundError: No module named 'fastapi'` | 是否用项目环境执行 | 在仓库根目录执行 `uv sync --locked`，用 `uv run --locked python ...` 或 `.venv/Scripts/python.exe` 运行 |
| `Python 版本过低` 或依赖预检失败 | `uv run --locked python -V` | 在仓库根目录执行 `uv sync --locked`，不要绕过 `uv.lock` 手工装包 |
| `前端未构建：... npm run build` | `webui/frontend/dist/index.html` 是否存在 | 执行 `npm ci --prefix webui/frontend` 与 `npm --prefix webui/frontend run build` |
| `npm ci` 报 Node 版本不满足 `engines` | `node --version` | 升级到 Node `^20.19.0` 或 `>=22.12.0` |
| 启动 5 秒未就绪 | `.\serve-webui.ps1 -Logs -Lines 100` | 按日志处理；常见为依赖缺失、配置路径错误或端口冲突 |
| 端口被占用 | `.\serve-webui.ps1 -Port 8600 -Status`、`-Ports` | 停旧实例、换 `-Port`，或按提示选择空闲端口 |
| 页面能开但接口 404 | 进程启动时间是否早于代码修改 | 服务仍在运行时执行 `.\serve-webui.ps1 -Restart`；已停止时用 `-Config` 重新启动 |
| 账号列表为空，或选择账号后返回 401/403 | 配置路径是否正确、Token 是否已替换、Token 权限是否足够 | 检查 `$HOME/cf_dashboard_config/cf_config.json`（或实际配置）中的 `accounts` 与 Token，按首次部署的权限表补齐权限，保存后刷新页面；必要时看 `.\serve-webui.ps1 -Logs -Lines 100` |
| 升级后 `-Restart` 报配置文件不存在或绑定回 127.0.0.1 | 是否先执行过 `-Stop` | 服务已停止时 `-Restart` 无法沿用旧进程信息；用 `-Config` 指向实际配置重新启动，局域网模式再加 `-Lan` |
| 返回 401 | 是否设置了口令 | 在页面输入口令；仍失败时检查浏览器 `localStorage` 的 `cf_token` 是否被清除，或重启时口令是否已更换 |
| 启动报口令文件不可用 | 文件是否损坏或被手工编辑 | 把 `auth.json` 改名或删除后重新设置；不要手工改哈希 |
| 修改口令失败 | 当前口令与目录权限 | 确认当前口令正确；检查 `%LOCALAPPDATA%/cf_dashboard` 是否可写。错误信息不会回显口令 |
| 重启后仍是旧口令 | 是否显式传了 `-Password`，以及是否存在 `auth.json` | 显式 `-Password` 优先于口令文件；存在 `auth.json` 时 `CF_WEB_PASSWORD` 不会覆盖它；不带口令参数的 `-Restart` 才使用口令文件 |
| `npm run build` 报入口体积超预算 | 首屏入口 JS 超过 450 kB / gzip 140 kB | 按 [前端 README](frontend/README.md) 的“构建体积”拆路由/面板或移除重依赖；不要调高 `chunkSizeWarningLimit` 静音 |
| 上传文件返回 500 | 项目环境是否完整 | 在仓库根目录重新执行 `uv sync --locked` |
| 局域网无法访问 | 是否使用 `-Lan` 且设置了口令 | 先在服务器本机访问 `http://<局域网IP>:8600/` 验证绑定，再检查 Windows 防火墙与访客/AP 隔离 |

## 平台边界

- Windows 是当前验证平台；`serve-webui.ps1` 的 `-Status`、`-Logs`、`-Restart`、`-Lan` 等管理能力都依赖 PowerShell。
- 网站拨测目标服务器为 Linux，按上文“Linux 部署与 systemd 守护”运行；Linux/macOS 命令行入口已按跨平台方式实现，但本仓库当前只在 Windows 验证，Linux 实机启动与 systemd 步骤尚未实测。不要假定 `serve-webui.ps1` 或 Windows 路径默认值可用，启动时必须显式传 `--config`。
- 对外长期运行与 TLS 保护需自行按服务器环境补充反向代理与防火墙规则；WebUI 默认 HTTP 明文，只用于可信网络或 SSH 隧道。
