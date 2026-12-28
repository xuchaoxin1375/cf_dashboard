# 贡献指南

## 开发环境

前置：已安装 uv 与 Node.js（版本要求见 [webui/DEPLOY.md](webui/DEPLOY.md)）。以下命令在仓库根目录执行：

```powershell
uv sync --locked
npm ci --prefix webui/frontend
npm --prefix webui/frontend run build
```

- `uv sync --locked` 按 `uv.lock` 创建或同步 `.venv`，包含运行时依赖与 `dev` 依赖组。
- 升级 Python 依赖使用 `uv add <包>` 或 `uv add --dev <包>`，同时提交 `pyproject.toml` 与 `uv.lock`；不要手改锁文件。
- 浏览器验收首次需要执行 `uv run --locked playwright install chromium`。

前端改动后重新构建：

```powershell
npm --prefix webui/frontend run build
```

Ruff 与 Pyright 规则在 [pyproject.toml](pyproject.toml) 统一维护，`tools/verify.ps1` 通过 `uv run --locked` 调用；新增检查规则前先验证能拦住真实错误。

## 验证

提交前运行：

```powershell
powershell -File tools/verify.ps1
```

无法运行 Playwright 浏览器验收时，至少运行 `powershell -File tools/verify.ps1 -SkipVisual`，并在说明中注明未执行的项。项目代理协作入口与改动约束见 [AGENTS.md](AGENTS.md)。

`tools/verify.ps1` 会自动收集 `tests/test_*.py`，并在 `api-smoke` 后执行 `live-service`：只读检查本机常驻 WebUI 的后端是否晚于源码、OpenAPI 路由是否与当前代码一致、SPA 首页是否正常。发现运行中的旧实例时该步骤失败，未发现运行实例时记为 `SKIP`。默认检查 8600，可用 `-LivePort` 指定端口；接口或构建变更后不要只看隔离测试通过，详见 [webui/DEPLOY.md](webui/DEPLOY.md#验证与测试) 与 [webui/DEPLOY.md](webui/DEPLOY.md#常见问题)。

`tools/verify.ps1` 按依赖并行执行步骤（默认最多 4 个步骤，`-Jobs 0|1|N` 可调整或回退串行；`frontend-build` 完成后才运行 `api-smoke`、`live-service` 与 `visual-accept`），实时按步骤前缀输出日志、步骤开始行 `[RUN]` 与无输出超过 10 秒时的 `[alive]` 心跳，结束输出每步耗时、`[summary]` 最慢步骤摘要与汇总 JSON（含 `elapsed_s`）；后端单测由 `tools/run_backend_tests.py` 运行，默认按测试文件多进程并行（`--jobs 0` 自动上限 4，`--jobs 1` 回退串行），输出 `[file] RUN` 文件启动行、逐用例耗时、长用例心跳与最慢用例/模块汇总；`tools/web_smoke.ps1` 轮询任务终态并输出关键阶段耗时，而非固定等待。浏览器验收默认按 suite 多进程并行（自动 worker 上限 4，`browser_accept.py --jobs 1` 可回退串行），默认输出 suite 启动行、每个业务分段完成耗时 `[section]`、无输出超过 10 秒时的 `[heartbeat]` 心跳与最慢分段汇总（`--timing` 额外输出启动/浏览器初始化阶段）；`verify.ps1` 默认跳过截图，需要视觉证据时加 `-Shots`。日常按触达范围选测（`-VisualSuites`、`--only`、`--smoke`），提交前再跑全量；新增或修改测试时同时检查耗时与覆盖价值，避免固定等待、重复覆盖和无关全量，测试策略与套件健康度按 `web-app-testing` 执行。

## 提交约定

- 提交信息使用 `type: 摘要`，常用类型：`fix`、`feat`、`refactor`、`docs`、`test`、`chore`。
- 一个提交只处理一个完整目的；界面改动请在验收确认后提交。
- 不提交真实配置、凭据、客户数据、导出文件与日志；示例统一使用 `example.com` 等保留域名和 RFC 5737 文档地址。

## 模块边界

根目录 `cf_engine/` 是 Cloudflare 引擎包。新增能力先按 [webui/SPEC_WORKFLOW.md](webui/SPEC_WORKFLOW.md) 补变更规格、AC 与任务/验证追踪（测试与门禁修改同样登记归属，不删弱必需用例），再更新 [webui/API_CONTRACT.md](webui/API_CONTRACT.md) 与契约测试，并按 [webui/BACKEND.md](webui/BACKEND.md) 的模块职责与扩展步骤实现；引擎调用经 `engine_adapter` 或领域网关（如 `webui/backend/zone_batches/`），路由保持鉴权、校验与响应映射。改动引擎后重跑完整验证。
