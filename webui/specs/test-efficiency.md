## test-efficiency 测试执行效率与运行器可观测性

### 状态

- 状态：VERIFIED（测试基础设施范围）；全量 `tools/verify.ps1` 的 `live-service` 受并行工作区未提交后端改动影响，交付时单独说明
- 日期：2026-12-26
- 风险/等级：T1 / L1；理由与影响面：只改测试运行器、浏览器验收等待方式与验证入口选项，不改变产品行为、接口契约或断言覆盖
- 采用方式：轻量；复用设计文档/契约：无（测试基础设施改动）

### 目标与用户结果

- 目标：降低浏览器验收与日常验证耗时，同时保留全部测试覆盖与断言语义。
- 用户/角色：开发者与代理在本地迭代、提交前验证时获得更快的反馈和可定位的耗时输出。
- 成功结果：浏览器验收全量按 suite 多进程并行，固定等待大幅减少，默认回归不采集截图；测试失败仍能定位到 suite 与具体断言；需要截图时可通过 `-Shots` 或直接调用 `browser_accept.py` 采集。

### 范围

- 包含：`browser_accept.py` 按 suite 并行 worker（`--jobs`）、截图目录按 suite 分目录；固定 `wait_for_timeout` 改为条件/动画/布局/截图等待；`verify.ps1` 默认 `--no-shots` 与 `-Shots` 开关；文档同步。
- 不包含：生产代码行为、接口契约、断言内容、测试组划分与覆盖集合变更。
- 后续阶段：`verify.ps1` 步骤级并行与后端测试文件级并行（后续评估）；目录/核心 suite 内部拆分（满足触发条件后再做）。
- 支持范围：Windows PowerShell 5.1；Python 3.10+；Playwright Chromium。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：不改变 `BROWSER PASS/FAIL`、退出码与截图保留语义；失败时不删除截图目录；`--jobs 1` 保持串行原路径与共享 page 行为。
- 错误与恢复：任一 worker 失败时父进程汇总失败 suite 并返回非零；worker 独立服务/浏览器在自身 `finally` 中回收；父进程按 suite 子目录统一保留或清理截图。
- 质量目标：全量浏览器验收墙钟从约 145s 降到约 43s（`--no-shots --jobs 4`）；固定等待总时长从 22.55s 降到 0.65s（仅保留有界轮询与负向检查 settle）；默认 `verify.ps1` 不采集截图。
- Oracle：`web-app-testing` 的“测试策略与套件健康度”“测试提速与并行对照”；既有 `browser_accept.py` 输出契约与 `webui/frontend/README.md` 验收说明。

### 验收条件

- AC-01 [MUST] Given 多 suite 运行，When 使用默认 `--jobs 0` 或显式 `--jobs N>1`，Then 各 suite 在独立服务/浏览器/夹具进程中并行执行，全部通过时输出 `BROWSER PASS shots=...` 且退出码 0；`--jobs 1` 仍按原串行路径执行。
- AC-02 [MUST] Given 浏览器验收执行，When 执行排序、面板开关、抽屉开关、视口变化、主题切换、导航开关和截图前停留，Then 使用条件/动画/布局等待而非固定 sleep；`--no-shots` 跳过截图专用等待，负向检查保留有界 settle。
- AC-03 [MUST] Given 运行 `tools/verify.ps1`，When 未显式指定截图选项，Then visual-accept 传 `--no-shots`；When 指定 `-Shots` 且未指定 `-NoShots`，Then 采集截图；`-NoShots` 兼容保留并优先。
- AC-04 [MUST] Given 本次测试基础设施改动，When 复核，Then 断言与覆盖集合未删弱，测试与门禁修改均有基础设施理由，文档与命令同步。

### 设计说明（如适用）

- 设计文档/ADR：无；复用 `web-app-testing` 的并行对照与运行器可观测性规则。
- 机制图/关键决策/替代方案/失败与回滚：父进程按 `SUITE_COST_ORDER` 从长到短调度，worker 通过环境变量标记并复用 `browser_accept.py` 单 suite 串行路径；截图根目录由父进程持有，子目录传给 worker。替代方案为线程内并行或重写夹具，成本高且 Playwright 同步 API/共享状态不适合，不采用。失败时保留 worker 日志与截图根目录；`--jobs 1` 可回退串行。
### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01 | `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --jobs 4 --no-shots --timing` | 本次会话输出：PASS，44.34s（等待收敛前）/42.76s（等待收敛后），串行基线 144.62s | PASS |
| T-02 | AC-02 | 全量并行 + `--only responsive --timing`（带截图）+ `--only link,auth --jobs 2 --timing`（带截图） | 本次会话输出：全部 PASS；固定等待 150 处/22.55s → 7 处/0.65s | PASS |
| T-03 | AC-03 | `tools/verify.ps1` 默认运行 visual-accept；`browser_accept.py --only responsive --timing` 带截图 | 本次会话输出：visual-accept PASS 42.46s；responsive 带截图 PASS 12.98s | PASS |
| T-04 | AC-04 | `git diff --check`、文档审查、逐文件归属复核 | 本次会话工作区 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 并行对照规则 | `browser_accept.py`、`browser_accept_lib/cli.py` | T-01/T-02 | 工作区 `2026-12-26` | PASS |
| AC-02 | 运行器可观测与等待规则 | `page_helpers.py`、`suites/*.py` | T-02/T-03 | 工作区 `2026-12-26` | PASS |
| AC-03 | 验证入口契约 | `tools/verify.ps1`、文档 | T-03 | 工作区 `2026-12-26` | PASS |
| AC-04 | 规格测试变更归属 | `webui/specs/test-efficiency.md` 与改动文件 | T-04 | 工作区 `2026-12-26` | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept.py`、`browser_accept_lib/cli.py` | 门禁/运行器 | 测试基础设施理由：suite 并行与截图目录汇总 | 原单 suite 串行路径保留，失败/截图语义保持 |
| `webui/frontend/tests/browser_accept_lib/page_helpers.py` | 测试基础设施 | 条件/布局/动画/截图等待辅助 | 不改变断言语义 |
| `webui/frontend/tests/browser_accept_lib/suites/*.py` | 测试基础设施 | 固定等待替换为可观察条件 | 全量并行与带截图场景重跑通过 |
| `tools/verify.ps1` | 门禁 | 默认 `--no-shots` 与 `-Shots` opt-in | 保留 `-NoShots` 兼容；visual-accept PASS |
| `AGENTS.md`、`CONTRIBUTING.md`、`webui/DEPLOY.md`、`webui/frontend/README.md`、`webui/BACKEND.md`、`webui/SPEC_WORKFLOW.md` | 文档 | 命令、默认行为与测试路由同步 | 与实现一致 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --jobs 4 --no-shots --timing` → `BROWSER PASS`，墙钟 43s（并行合计 42.76s）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only responsive --timing` → `BROWSER PASS shots=<tmp>`，12.98s。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only link,auth --jobs 2 --timing` → `BROWSER PASS shots=<tmp>`，2.97s；截图按 `auth/`、`link/` 子目录生成。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → visual-accept PASS 42.46s；`live-service` 因并行工作区未提交后端改动导致运行实例过期而 FAIL（非本变更引入，未重启用户服务）。
- 未运行项与原因：全量 `verify.ps1` 未在并行后端改动稳定的最终提交上重新通过；`-SkipVisual`/后端单测项本轮未重复运行（本变更不触碰后端代码；此前提交 `056d4ac` 已验证）。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：测试等待方式与运行器变更使旧浏览器验收耗时证据失效，已用新命令重跑并记录。
- 反向检查：全部变更文件均归属 AC-01..AC-04 或测试基础设施理由；未修改产品断言与覆盖集合，未提交并行工作区的业务文件。
