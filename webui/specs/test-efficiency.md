## test-efficiency 测试执行效率与运行器可观测性

### 状态

- 状态：VERIFIED（测试基础设施范围）；2026-12-27 追加后端单测并行与验证步骤并行
- 日期：2026-12-26（浏览器验收并行与等待收敛）；2026-12-27（后端单测与验证入口步骤并行）
- 风险/等级：T1 / L1；理由与影响面：只改测试运行器、浏览器验收等待方式与验证入口选项，不改变产品行为、接口契约或断言覆盖
- 采用方式：轻量；复用设计文档/契约：无（测试基础设施改动）

### 目标与用户结果

- 目标：降低浏览器验收、后端单测与日常验证的耗时，同时保留全部测试覆盖与断言语义。
- 用户/角色：开发者与代理在本地迭代、提交前验证时获得更快的反馈和可定位的耗时输出。
- 成功结果：浏览器验收全量按 suite 多进程并行，固定等待大幅减少，默认回归不采集截图；后端单测默认按测试文件多 worker 并行，单文件仍有逐用例耗时；`verify.ps1` 按依赖并行执行验证步骤，同时前端构建门禁后置步骤不抢跑；需要截图时可通过 `-Shots` 或直接调用 `browser_accept.py` 采集。

### 范围

- 包含：`browser_accept.py` 按 suite 并行 worker（`--jobs`）、截图目录按 suite 分目录；固定 `wait_for_timeout` 改为条件/动画/布局/截图等待；`run_backend_tests.py` 默认多 worker 动态调度测试文件与 `--jobs 1` 串行回退；`verify.ps1` 按依赖并行步骤、`-Jobs` 开关、默认 `--no-shots` 与 `-Shots`；文档同步。
- 不包含：生产代码行为、接口契约、断言内容、测试组划分与覆盖集合变更。
- 后续阶段：目录/核心 suite 内部拆分（并行全量 42.76s，按 4 worker 串行总量 144.62s 的理论下限约 36.2s，收益上限约 6.5s，暂不做）；后端单测若继续增长可再评估更高 worker 上限。
- 支持范围：Windows PowerShell 5.1；Python 3.10+；Playwright Chromium。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：不改变 `BROWSER PASS/FAIL`、退出码与截图保留语义；失败时不删除截图目录；`--jobs 1` 保持串行原路径与共享 page 行为；后端单测 `--jobs 1` 保持原发现与串行运行路径。
- 错误与恢复：浏览器任一 worker 失败时父进程汇总失败 suite 并返回非零，worker 在自身 `finally` 中回收服务/浏览器；后端 worker 的导入错误、失败与异常经队列保留完整 traceback 并返回非零，父进程 `Pool` 在异常路径终止回收；验证入口任一步 FAIL 即返回非零，运行中的 runspace 在 `finally` 中停止释放。
- 质量目标：全量浏览器验收墙钟从约 145s 降到约 43s（`--no-shots --jobs 4`）；固定等待总时长从 22.55s 降到 0.65s；后端单测 293 个用例墙钟从约 19.8s 降到约 5.4–6.3s（默认 4 worker）；`verify.ps1 -SkipVisual` 约 37.8s 降到约 12–13s；全量 `verify.ps1` 约 76.7s 降到约 47–52s；默认 `verify.ps1` 不采集截图。
- Oracle：`web-app-testing` 的“测试策略与套件健康度”“测试提速与并行对照”“测试资源预算与回收”；既有 `browser_accept.py`、`run_backend_tests.py` 与 `web_smoke.ps1` 输出契约；`webui/DEPLOY.md`／`CONTRIBUTING.md` 验证说明。

### 验收条件

- AC-01 [MUST] Given 多 suite 运行，When 使用默认 `--jobs 0` 或显式 `--jobs N>1`，Then 各 suite 在独立服务/浏览器/夹具进程中并行执行，全部通过时输出 `BROWSER PASS shots=...` 且退出码 0；`--jobs 1` 仍按原串行路径执行。
- AC-02 [MUST] Given 浏览器验收执行，When 执行排序、面板开关、抽屉开关、视口变化、主题切换、导航开关和截图前停留，Then 使用条件/动画/布局等待而非固定 sleep；`--no-shots` 跳过截图专用等待，负向检查保留有界 settle。
- AC-03 [MUST] Given 运行 `tools/verify.ps1`，When 未显式指定截图选项，Then visual-accept 传 `--no-shots`；When 指定 `-Shots` 且未指定 `-NoShots`，Then 采集截图；`-NoShots` 兼容保留并优先。
- AC-04 [MUST] Given 本次测试基础设施改动，When 复核，Then 断言与覆盖集合未删弱，测试与门禁修改均有基础设施理由，文档与命令同步。
- AC-05 [MUST] Given 运行 `tools/run_backend_tests.py`，When 使用默认 `--jobs 0` 或 `--jobs N>1` 且有多个测试文件，Then worker 进程动态领取测试文件并行执行，实时输出逐用例耗时、逐文件结果与最慢用例/模块汇总，全部通过退出 0；`--jobs 1` 回退串行；任一文件或用例失败时保留完整错误/traceback 并退出 1；默认自动 worker 上限 4，参数非法或目录缺失退出 2。
- AC-06 [MUST] Given 运行 `tools/verify.ps1`，When 不带 `-Jobs 1`，Then 独立步骤并行执行（默认自动上限 4，`-Jobs N` 可调），`frontend-build` 完成后才启动 `api-smoke`、`live-service` 与 `visual-accept`，日志按步骤前缀实时输出，汇总 JSON 仍按固定顺序列出全部步骤且任一步 FAIL 返回非零；`-Jobs 1` 串行回退；`-SkipVisual`、`-NoShots`、`-Shots`、`-LivePort` 语义保持。
- AC-07 [MUST] Given 本轮追加的测试基础设施改动，When 提交前复核，Then 只提交测试运行器/验证入口/文档/规格记录，不混入并行工作区的业务改动，且所有改动有对应 AC 或基础设施归属。

### 设计说明（如适用）

- 浏览器并行：父进程按 `SUITE_COST_ORDER` 从长到短调度，worker 通过环境变量标记并复用 `browser_accept.py` 单 suite 串行路径；截图根目录由父进程持有，子目录传给 worker；替代方案为线程内并行或重写夹具，成本高且 Playwright 同步 API/共享状态不适合，不采用。
- 后端单测并行：`run_backend_tests.py` 使用 `spawn` 上下文创建最多 `jobs` 个常驻 worker，通过共享结果队列/完成哨兵实时回传 `[test]`/`[file]` 行并由父进程汇总耗时；worker 初始化时预加载 `webui.backend.deps`，避免拆分进程后直接导入 `jobs` 触发既有的后端循环导入。相较每个文件启动一次子进程，常驻 worker 显著降低模块导入开销；`--jobs 1` 仍走原 `discover` 串行路径作为回退。
- 验证入口并行：每个步骤在独立 runspace 中运行，按依赖与优先级调度（`frontend-build` 优先且门禁 `api-smoke`/`live-service`/`visual-accept`），子进程输出经 `PSDataCollection` 流式前缀打印，结果对象回传状态/自定义详情；`live-service` 保持原 `serve-webui.ps1 -Status -RequireFresh` + `live_route_check.py` 只读逻辑；`-Jobs 1` 回退串行步骤。
- 替代方案：把 `verify.ps1` 整体改写为 Python 编排会替换既有验证入口并引入双入口维护成本，不采用；以当前 PowerShell 5.1 兼容的 runspace 实现增量并行。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01 | `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --jobs 4 --no-shots --timing` | 本次会话输出：PASS，44.34s（等待收敛前）/42.76s（等待收敛后），串行基线 144.62s | PASS |
| T-02 | AC-02 | 全量并行 + `--only responsive --timing`（带截图）+ `--only link,auth --jobs 2 --timing`（带截图） | 本次会话输出：全部 PASS；固定等待 150 处/22.55s → 7 处/0.65s | PASS |
| T-03 | AC-03 | `tools/verify.ps1` 默认运行 visual-accept；`browser_accept.py --only responsive --timing` 带截图 | 本次会话输出：visual-accept PASS 42.46s；responsive 带截图 PASS 12.98s | PASS |
| T-04 | AC-04 | `git diff --check`、文档审查、逐文件归属复核 | 本次会话工作区 | PASS |
| T-05 | AC-05 | `tools/run_backend_tests.py` 分别以 `--jobs 4`、`--jobs 0`、`--jobs 2`、`--jobs 6`、`--jobs 1` 运行；临时失败测试包验证失败与导入错误路径 | 本次会话输出：293 tests 全通过；`--jobs 4` 墙钟 5.43s/6.30s、默认 `--jobs 0` 5.77s、`--jobs 2` 9.92s、`--jobs 6` 5.54s；临时包 exit=1（tests=4 ok=2 fail=1 error=1 files_failed=2） | PASS |
| T-06 | AC-06 | `verify.ps1 -SkipVisual -LivePort 65530`、`verify.ps1 -SkipVisual -Jobs 1`、`verify.ps1` 默认全量（LivePort 8600）及 8600 过期时失败路径 | 本次会话输出：`-SkipVisual` 墙钟 12.23–15.11s（最新 13.29s，pyright 12.81s）；`-Jobs 1` 25.07s PASS；默认全量 51.74s `VERIFY PASS`（live-service PASS 2.92s）；过期 8600 场景 `VERIFY FAIL` exit=1、failed=1 | PASS |
| T-07 | AC-07 | ruff、`py_compile`、PowerShell 5.1/7 语法解析、`git diff --check`、工作区文件归属复核 | 本次会话输出：ruff/py_compile/PowerShell parse/diff-check 全部通过；只暂存本轮测试基础设施与文档 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 并行对照规则 | `browser_accept.py`、`browser_accept_lib/cli.py` | T-01/T-02 | 工作区 `2026-12-26` | PASS |
| AC-02 | 运行器可观测与等待规则 | `page_helpers.py`、`suites/*.py` | T-02/T-03 | 工作区 `2026-12-26` | PASS |
| AC-03 | 验证入口契约 | `tools/verify.ps1`、文档 | T-03 | 工作区 `2026-12-26` | PASS |
| AC-04 | 规格测试变更归属 | `webui/specs/test-efficiency.md` 与改动文件 | T-04 | 工作区 `2026-12-26` | PASS |
| AC-05 | 并行对照与运行器可观测性 | `tools/run_backend_tests.py` | T-05 | 工作区 `2026-12-27` | PASS |
| AC-06 | 依赖门禁与错误恢复 | `tools/verify.ps1` | T-06 | 工作区 `2026-12-27` | PASS |
| AC-07 | 规格测试变更归属 | 本轮提交暂存清单 | T-07 | 工作区 `2026-12-27` | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept.py`、`browser_accept_lib/cli.py` | 门禁/运行器 | 测试基础设施理由：suite 并行与截图目录汇总 | 原单 suite 串行路径保留，失败/截图语义保持 |
| `webui/frontend/tests/browser_accept_lib/page_helpers.py` | 测试基础设施 | 条件/布局/动画/截图等待辅助 | 不改变断言语义 |
| `webui/frontend/tests/browser_accept_lib/suites/*.py` | 测试基础设施 | 固定等待替换为可观察条件 | 全量并行与带截图场景重跑通过 |
| `tools/run_backend_tests.py` | 门禁/运行器 | 测试基础设施理由：多 worker 动态调度、实时输出与失败保留 | `--jobs 1` 保留原串行 discover 路径；293 用例覆盖不变 |
| `tools/verify.ps1` | 门禁/运行器 | 按依赖并行步骤、默认 `--no-shots`、`-Shots` opt-in、`-Jobs` 开关 | 保留 `-NoShots` 兼容与全部步骤；visual-accept/flags 语义保持 |
| `AGENTS.md`、`CONTRIBUTING.md`、`webui/DEPLOY.md`、`webui/frontend/README.md`、`webui/BACKEND.md`、`webui/SPEC_WORKFLOW.md`、`webui/DECISIONS.md` | 文档 | 命令、默认行为、测试路由与决策同步 | 与实现一致；AGENTS 并行工作区手工新增行未回退 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --jobs 4 --no-shots --timing` → `BROWSER PASS`，墙钟 43s（并行合计 42.76s）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only responsive --timing` → `BROWSER PASS shots=<tmp>`，12.98s。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only link,auth --jobs 2 --timing` → `BROWSER PASS shots=<tmp>`，2.97s；截图按 `auth/`、`link/` 子目录生成。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --jobs 4 --slowest 0` → `[summary] total=5.28s tests=293 ok=293 fail=0 error=0 skip=0 files=22`，墙钟 5.43s；`--jobs 1` 串行墙钟 17.6s（summary total=16.82s）。
  - 临时失败测试包（3 个文件：失败、导入错误、通过）`--jobs 2` → exit=1，`tests=4 ok=2 fail=1 error=1 files_failed=2`，traceback 完整输出。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual -LivePort 65530` → `VERIFY PASS`，墙钟 13.29s（JSON `elapsed_s=13.01`，backend-unittest 6.92s，backend-pyright 12.81s）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual -Jobs 1` → `VERIFY PASS`，墙钟 25.07s（含 live-service PASS）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`（默认 LivePort 8600）→ `VERIFY PASS`，墙钟 51.74s（JSON `elapsed_s=51.44`，visual-accept 49.81s，backend-pyright 20.66s，live-service PASS 2.92s）。
  - 8600 过期场景：`verify.ps1 -SkipVisual -LivePort 8600`（并行工作区后端改动未重启实例时）→ `VERIFY FAIL`，exit=1，failed=1，`live-service` 保留原始过期诊断；之后并行工作区自行重启 8600 后恢复 PASS，本改动未重启用户服务。
  - 期间工作区存在并行业务改动与前端构建活动，一次全量 `verify.ps1` 的 visual-accept 出现 `responsive/directory/link` 失败；随后单独 `browser_accept.py --only responsive,link --no-shots --jobs 2` 通过且全量 `verify.ps1` 重跑 `VERIFY PASS`，未能复现该失败。
- 未运行项与原因：全量 `verify.ps1` 未在并行业务改动稳定后的最终提交上重跑；测试基础设施改动已独立验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：测试运行器、等待方式与验证入口变更使旧单步耗时证据失效，已用新命令重跑并记录；旧浏览器并行证据保留并补充新证据。
- 反向检查：全部暂存变更均归属 AC-01..AC-07 或测试基础设施理由；未修改产品断言与覆盖集合，未提交并行工作区的业务文件与用户手工改动。
