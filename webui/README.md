# WebUI（单一前端重建）

后端 `webui/backend/`，前端 `webui/v2/`（Vite + React + TypeScript，单工作台）。旧 v1 四页前端已移除。

前端源码与构建产物在 `webui/v2/`；依赖、首次部署、升级与回滚见
[DEPLOY.md](DEPLOY.md)。后端模块职责、依赖方向与扩展步骤见 [BACKEND.md](BACKEND.md)，后端接口契约见
[API_CONTRACT.md](API_CONTRACT.md)，独立项目功能清单见 [FEATURES.md](FEATURES.md)，状态与功能对照见
[v2/README.md](v2/README.md) 与 [REDESIGN.md](REDESIGN.md)。

交互方案草稿见 [drafts/index.html](drafts/index.html)：三版静态 mock，不接后端。
已选定草稿 B（全局侧栏 + 顶栏资源切换 + 弹窗编辑 + 右侧批量抽屉）并在
`webui/v2/` 落地；草稿只确认布局与交互方向，正式实现按 `admin-console-design`
补齐外壳细节（默认展开、页脚收起/展开、Rail 悬停与键盘临时展开、Esc、`[`）。
A/C 保留供回退。

功能级原型：邮箱转发面板（账号级目标邮箱 + 域名级启用转发）见
[drafts/email-routing/index.html](drafts/email-routing/index.html)；A1 单列 / A2 双列两版，
已选定 A2 并在 v2 落地，A1 保留供回退；草稿为静态 mock，不接后端。

## 启动（后台，不占 shell）

以下命令假定已按 [DEPLOY.md](DEPLOY.md) 安装 Python 依赖并构建 `webui/v2/dist/`。

```powershell
.\serve-webui.ps1                        # 启动 8600（Hidden 后台，shell 立即返回；已在跑则复用）
.\serve-webui.ps1 -Status                # 快查 8600（进程 PID + 端口探活 + meta）
.\serve-webui.ps1 -Restart               # 重启 8600（配置/绑定/代理保持现状；优先复用口令文件，否则复用旧口令）
$env:CF_WEB_PASSWORD = '<pwd>'
.\serve-webui.ps1 -Restart -Lan          # 重启并绑定 0.0.0.0 对外分享（无口令拒绝）
.\serve-webui.ps1 -Restart -NoLan        # 重启并切回仅本机（保留口令文件或旧口令）
.\serve-webui.ps1 -Restart -NoLan -NoPassword  # 切回仅本机并停用口令（口令文件归档为 .disabled-<时间戳>）
.\serve-webui.ps1 -Port 8601 -Status     # 查别的端口（Status/Stop/Restart 均可组合 -Port）
.\serve-webui.ps1 -Port 8601             # 在 8601 启动另一个实例
.\serve-webui.ps1 -Ports                 # 列出本机所有 WebUI 服务（只读）
.\serve-webui.ps1 -RestartAll            # 重启本机所有 WebUI 服务（逐个模式保持）
.\serve-webui.ps1 -Logs -Lines 100       # 看 webui.log 末尾（Hidden 启动排障全靠它）
.\serve-webui.ps1 -Stop                  # 停掉 8600 上的服务（按端口精确匹配）
```

- 对标 `frontend_design/serve-preview.ps1` 的管理模型：端口空闲直接拉起并等就绪反馈；
  已是本服务则复用；被别的程序占用则询问新端口（回车自动顺延）。
- 局域网访问：启动后浏览器首次请求会收到 401，页面显示访问口令输入框；输入 `-Password` 或
  `CF_WEB_PASSWORD` 的初始口令后写入 localStorage（`cf_token`），刷新免输。登录后顶栏钥匙图标
  可修改口令，新口令以 PBKDF2 哈希写入 `%LOCALAPPDATA%\cf_dashboard\auth.json`（仓库外），
  重启后仍生效，其他设备旧口令立即失效。服务是 HTTP 明文，只应在可信局域网使用；
  防火墙、忘记口令与切换回本机见 [USAGE.md](USAGE.md#1-打开) 的“局域网访问”。
- 改了后端代码（`webui/backend/`、`start_web_ui.py`、`cloudflare_dns_tool.py`）后必须 `-Restart`；
  `-Status` 或复用已有服务时会对比代码修改时间与进程启动时间，可能过期时给出提示。
  前端 `dist` 每次请求从磁盘读取，重新构建后刷新页面即可，不必重启。
- 日志 `webui.log`（`--log-file` 追加，超 512KB 转 `.1` 备份，无 ANSI 着色）；Hidden 进程不保证跨会话存活，每次先 `-Status` 确认。
- 直接 `python start_web_ui.py` 仍可用（前台阻塞，仅调试用）；日常用 `serve-webui.ps1`。

## 前台启动（仅调试）

```bash
python start_web_ui.py --config <cf_config.csv|json> --port 8600
# 对外监听必须设口令
python start_web_ui.py --host 0.0.0.0 --port 8600 --password <pwd>
# 或使用已有口令文件（不存在时先加 --password 启动一次，页面修改后会写入）
python start_web_ui.py --host 0.0.0.0 --port 8600 --auth-file <path>/auth.json
```

- 默认仅监听 `127.0.0.1`；对外无口令拒绝启动。
- 口令走请求头 `X-Auth-Token`；前端在 401 时显示访问口令页，成功后写入 `localStorage`（`cf_token`）。页面修改口令后写入用户配置目录的 `cf_dashboard\auth.json`（PBKDF2 哈希）；直接启动可用 `--auth-file <path>` 指定该文件。
- 全局代理仅驻内存：启动参数 `-P URL` / `--proxy-file` 预设初始列表，或在页面顶栏“代理”/侧栏页脚打开设置后增删代理、切换总开关与单项开关；总开关关闭时只保存不启用。不写配置文件，重启恢复启动参数。审计只记数量、开关与模式。

## 架构

```mermaid
flowchart LR
    UI["v2 单工作台<br>webui/v2/dist"] --> API["FastAPI /api/v1<br>+ /api 兼容"]
    API --> MGR["JobManager 线程池<br>log 分流/三级进度/verdict"]
    API --> ZB["ZoneBatchManager<br>后台建域任务/逐项快照"]
    MGR --> ENG["engine_adapter 按路径加载<br>cloudflare_dns_tool.py"]
    ZB --> GW["zone_batches 领域网关<br>限速/重试/错误分类"]
    GW --> ENG
    ENG --> CF["Cloudflare REST API"]
    API --> DB[("sqlite cf_web.db<br>jobs_history/audit_log")]
    API --> SPA["SPA 回退防穿越"]
```

批量建域任务由 `ZoneBatchManager` 在进程内管理，`zone_batches` 领域网关把并发、请求间隔与重试参数传给引擎模块并映射逐项状态；任务与逐项结果不落库，服务重启后失效并返回 `404`。模块职责、依赖规则、状态归属与扩展步骤见 [BACKEND.md](BACKEND.md)。

```mermaid
sequenceDiagram
    participant U as 浏览/操作页
    participant A as FastAPI
    participant J as JobManager
    participant E as 引擎 batch_*
    U->>A: POST /api/v1/jobs（校验：范围/快照+DELETE/SSL）
    A->>J: submit（preview/execute）
    J->>E: 每账号 updater + progress_cb
    E-->>J: zone done/error/cancelled
    J->>J: verdict + 失败清单（上限2000）
    U->>A: GET jobs/{id}/logs?offset + failures.csv
```

## 接口

- 主接口 `/api/v1`：`meta/auth/password(POST)/accounts/proxy(GET|PUT)/zones(status|csv|batch|batch-tasks[POST|GET]|batch-tasks/{id}[/cancel|continue|retry])/records(GET/POST/PATCH/DELETE/bulk-delete/bulk-update/bulk-restore/import/export/refresh)/email-routing(addresses|status|complete)/find/scans(POST|GET|cancel|continue)/find?domain=/zones/activation-check/jobs/jobs/{id}[/logs|results|failures|anomalies|failures.csv|anomalies.csv|cancel|zones|exports|exports/{n}|rerun|execute]/resume-preview/resume-upload/whitelist-upload/history/audit`。
- 兼容旧端 `/api/meta`、`/api/accounts`。
- 分页一律服务端，上限 200/页；日志增量 `offset/limit`，同时返回原始 `logs` 与结构化 `events`；失败清单 CSV 含 BOM。
- 域名管理：`/zones` 账号级列表与后台批量建 zone。批量建域使用 `POST/GET /api/v1/zones/batch-tasks` 与 `POST /api/v1/zones/batch-tasks/{id}/cancel|continue|retry`，快照包含实时进度、生效参数、逐项状态、限流退避字段与结构化事件，完整契约见 [API_CONTRACT.md](API_CONTRACT.md)；任务由进程内 `ZoneBatchManager` 管理，服务重启后失效并返回 `404`。`POST /api/v1/zones/batch` 保留为同步兼容入口，WebUI v2 不再调用。批量建域只创建 zone、默认跳过已存在，返回 zone id/状态/nameservers，不写 DNS 记录。顶栏账号与域名拆成两个选择器，账号需显式选中；侧栏“域名”二级菜单默认折叠，含“添加域名”和“域名管理”；账号域名列表默认不读取，打开顶栏域名选择器或进入 `/zones` 时才按需加载。每轮建域收敛且存在新建项时失效后端 zone 缓存。
- 记录表按总量分档：首请求 50 条；`total <= 50` 直接本地，`51–500` 再用 `all=true` 取一次全量，`>500` 保持服务端分页。小 zone 的筛选/排序/翻页在前端本地完成，其他列表仍服务端分页。
- 记录读取在进程内缓存 30 秒，减少切换域名/刷新时的重复 Cloudflare 请求；单条/批量/导入/任务执行与邮箱转发写入后自动失效，`POST /api/v1/records/refresh` 供前端“刷新”显式绕过。
- 持久化 `sqlite3`（WAL），库文件在配置同目录 `cf_web.db`；旧库缺列自动迁移。
- `meta` 下发 `SPEED_PRESETS`、默认值、快照/导出目录与代理解析状态（启用数/总数/总开关），前端只读展示；代理列表与开关走 `GET/PUT /api/v1/proxy`（URL 脱敏、仅内存）。

## 约束

- 契约先行与模块边界：新能力先更新 [API_CONTRACT.md](API_CONTRACT.md) 与契约测试，再实现；批量建域放在独立的 `webui/backend/zone_batches/` 领域模块，路由只做鉴权、校验与响应映射，经网关封装引擎模块调用。详细边界、扩展步骤与现存债务见 [BACKEND.md](BACKEND.md)；路由、服务与任务执行器通过 `engine_adapter` 受控函数访问引擎，服务层使用领域异常而非 `HTTPException`，`cloudflare_dns_tool.py` 是本仓库自有引擎模块，按当前定位持续重构，不以历史同步或“遗留”标签拒绝拆分与替换。
- `engine_adapter` 按路径加载 `cloudflare_dns_tool.py`，`sys.exit` 转 `EngineError`，密钥脱敏。
- 提交校验与 CLI 对齐：删除类限定范围，删域名需快照目录 + `DELETE` 确认，`add_records` 预检，清单 2MB 上限。
- 单条校验与网页版对齐：仅 A/AAAA/CNAME 可开代理，代理开时 TTL 锁定 1，TTL 仅 1 或 60~86400。
- 任务三级进度：任务 → 账号卡 → 域名明细（`progress_cb`），结论复用 `build_final_verdict`。
