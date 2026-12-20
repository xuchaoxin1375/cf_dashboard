## 项目定位

- 独立维护的 Cloudflare DNS WebUI：FastAPI 后端 + React/Vite 单一前端(`webui/frontend/`)，默认单机单用户，支持可信局域网访问与口令。
- 当前阶段：按独立项目的当前定位持续演进结构；新能力按“契约先行 + 领域模块”实现，引擎拆分在根目录 `cf_engine/` 包中，按领域边界继续重构，不以“遗留/兼容”为由拒绝调整。
- 档位：个人/小团队单机运维工具；不预置多租户、分布式部署、独立任务队列平台或微服务拆分。
- 定位原则：项目定位或用户意图变化时先对齐当前目标并更新文档/决策，历史拆分背景只作背景说明，不构成保留过时结构或旧兼容的理由。

## 验证入口

- 全量验证（提交前默认）：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1
  ```

- 无法运行 Playwright 时：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual
  ```

- 单项后端测试示例：

  ```powershell
  python -X utf8 -m unittest tests.test_zone_batch_tasks -v
  ```

- 前端构建：`npm --prefix webui/frontend run build`。
- Ruff 与 Pyright 规则统一在 [pyproject.toml](pyproject.toml)，由 `tools/verify.ps1` 调用；依赖安装与开发环境见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 文档入口

文档地图与唯一归属见 [README.md 的“文档”节](README.md#文档)。开始改动前先看对应正本：

- API 字段、状态机、错误模型与兼容边界：[webui/API_CONTRACT.md](webui/API_CONTRACT.md)
- 后端模块职责、依赖方向、状态归属与扩展步骤：[webui/BACKEND.md](webui/BACKEND.md)
- 架构与产品决策及取代关系：[webui/DECISIONS.md](webui/DECISIONS.md)
- 启动、架构概览与接口索引：[webui/README.md](webui/README.md)
- 前端结构、加载策略、已接 API 与验收覆盖：[webui/frontend/README.md](webui/frontend/README.md)
- 部署、升级与排障：[webui/DEPLOY.md](webui/DEPLOY.md)；页面操作：[webui/USAGE.md](webui/USAGE.md)

## 改动约束

- **契约先行**：新增或修改 `/api/v1` 行为，先更新 `webui/API_CONTRACT.md` 与契约测试，再改实现；请求与响应使用 Pydantic 模型，路由声明 `response_model`，422 的 `detail` 保持字符串。
- **模块边界**：路由只做鉴权、校验与响应映射；业务逻辑放 `services/` 或独立领域包(如 `jobs/`、`zone_batches/`)；引擎调用经 `engine_adapter` 或领域网关，后端其他模块不直接导入 `cf_engine`，不在路由、服务层继续堆逻辑，不直接新增对引擎私有成员的访问。现有债务与整改安排见 `webui/BACKEND.md`。
- **状态归属**：任务管理器、扫描任务、代理配置、缓存与口令内存态都假设单进程；不要增加多 worker 部署。长任务使用后台任务 + 快照轮询；如果要做跨重启持久化或多实例，先写设计说明/决策，再引入 SQLite 持久任务或外部队列，不靠全局变量堆锁。
- **真实账号边界**：自动化测试、验证和浏览器验收一律不向真实 Cloudflare 账号提交写入；只读走查可以，写入验证需明确授权并使用测试域名。真实配置、凭据、`cf_web.db`、日志、导出与快照目录不得提交；示例使用 `example.com` 等保留域名与 RFC 5737 文档地址。
- **界面与文档同步**：界面改动按对应设计/验收 skill 补齐加载、错误、空态与窄屏覆盖，验收确认后再提交；文档与实现同步修改，决策变化写入 `webui/DECISIONS.md` 并标注取代关系。
- **验证收尾**：完成改动后运行与影响面相称的检查；涉及后端、契约、构建或工具配置时跑 `tools/verify.ps1`，不能运行浏览器验收时在交付中明确写出未执行项。
