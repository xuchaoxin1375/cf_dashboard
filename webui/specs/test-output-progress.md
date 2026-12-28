## test-output-progress 测试运行器输出细化与心跳

### 状态

- 状态：VERIFIED
- 日期：2026-12-28
- 风险/等级：T1 / L1；理由与影响面：只改测试运行器、浏览器验收分段标记、验证入口输出与文档，不改变产品行为、接口契约、断言覆盖或退出码语义
- 采用方式：轻量；复用设计文档/契约：[test-efficiency.md](test-efficiency.md)（并行/等待/耗时基线）

### 目标与用户结果

- 目标：解决测试命令长时间无输出和耗时细节不足导致的等待焦虑与执行效率难以定位的问题。
- 用户/角色：开发者在本地迭代、代理在提交前验证时，可以实时看到当前阶段、已耗时与耗时热点。
- 成功结果：
  - `browser_accept.py` 默认输出每个 suite 的启动行、每个业务分段完成耗时 `[section]`、无输出超过 10 秒时的 `[heartbeat]` 心跳与总耗时/最慢分段；`--timing` 额外输出 startup/server-ready/browser-launch 等初始化阶段。
  - `tools/verify.ps1` 输出步骤开始行 `[RUN]`、全局无输出超过 10 秒时的 `[alive]` 心跳（含进行中步骤与各自耗时）以及结束时的可读 `[summary]` 最慢步骤摘要；汇总 JSON 结构保持不变。
  - `tools/run_backend_tests.py` 输出文件启动行 `[file] RUN`，单个用例持续超过 10 秒时输出 `[heartbeat]` 行（含当前用例与已耗时）。
  - `tools/web_smoke.ps1` 输出启动、服务就绪与总耗时，长时间等待服务时定期提示。
  - 长浏览器 suite（zones、settings、export、email、removal，以及 core、directory 的过长分段）在自然业务边界补充 `timer.mark` 检查点，使耗时能定位到具体子流程。

### 范围

- 包含：浏览器验收 `SectionTimer` 默认分段行/心跳/可选启动阶段细节、并行与串行 suite 启动行、长 suite 检查点；`verify.ps1` 步骤开始行/心跳/人类可读摘要；`run_backend_tests.py` 文件启动行与长用例心跳；`web_smoke.ps1` 阶段耗时；文档与规格同步。
- 不包含：产品行为、接口契约、断言内容、测试组划分、覆盖集合、并行调度策略与退出码语义；不新增测试依赖或外部服务。
- 后续阶段：新增 suite 或自然分段再次长时间无输出时，在业务边界补 `timer.mark` 或复用既有心跳；不按时间强行拆分 suite 并行度。
- 支持范围：Windows PowerShell 5.1；Python 3.10+；Playwright Chromium。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：不改变 `BROWSER PASS/FAIL`、`SMOKE PASS`、退出码、截图目录保留/清理规则；`verify.ps1` 的汇总 JSON 字段、步骤顺序与失败判定不变；`--timing`、`--jobs`、`-Jobs`、`-SkipVisual`、`-VisualSuites`、`-Shots`、`-NoShots`、`-LivePort` 语义不变；不删除、弱化或改写既有断言。
- 错误与恢复：心跳线程为守护线程并在结果/计时器结束时停止，不阻止进程退出；失败时保留现有完整 traceback/输出与截图；新增输出不改变异常传播与资源回收（`run_serial` 的 `finally`、`run_parallel` 的进程/截图清理、`verify.ps1` 的 runspace 清理、`run_backend_tests.py` 的 Pool 终止）。
- 质量目标：浏览器验收默认在每个业务分段完成后输出耗时，单个业务分段持续超过 10 秒时输出心跳（约 1 秒轮询粒度）；`verify.ps1` 全局无输出达到 10 秒时输出活跃步骤与各自耗时；后端单用例运行超过 10 秒时输出心跳；心跳线程开销不改变原有耗时目标。
- Oracle：`web-app-testing` 对测试运行器实时进度、耗时输出、最慢项汇总与失败保留的要求；[test-efficiency.md](test-efficiency.md) 的并行与等待基线；既有 `browser_accept.py`、`run_backend_tests.py`、`web_smoke.ps1`、`verify.ps1` 输出契约；本次用户确认的“运行器 + 长 suite 检查点、默认常显”范围。

### 验收条件

- AC-01 [MUST] Given 运行 `browser_accept.py`（串行或 `--jobs` 并行），When suite 开始、业务分段完成、分段持续超过 10 秒或全部结束，Then 输出 `[start] suite <name>`（并行每个 worker 与串行每个选中 suite）、每个业务分段 `[section] <elapsed>s <名称>`、心跳 `[heartbeat] <elapsed>s in <当前分段>` 与 `[timing] total=... slowest: ...`；`--timing` 额外输出 `[timing] startup/server-ready/browser-launch: ...`；`BROWSER PASS/FAIL`、退出码与截图语义不变。
- AC-02 [MUST] Given 运行 zones、settings、export、email、removal、core、directory 浏览器组，When 业务流经自然边界（表格/卡片/摘要、设置与刷新、离线/在线导出、邮箱各部分、移除扫描/预览/删除、core 邮箱/向导/附件/排序、directory 查找详情失败态），Then 计时器记录并输出对应分段耗时；分段覆盖原有断言与流程不缺失。
- AC-03 [MUST] Given 运行 `tools/verify.ps1`，When 步骤启动、全局无输出达到 10 秒或全部结束，Then 输出 `[RUN] <step>`、`[alive] <elapsed>s active: <step> <elapsed>s, ...` 与 JSON 前的 `[summary] total=... result=... steps=... failed=... slowest: ...`；末尾 JSON 字段与值结构不变，任一步 FAIL 仍返回非零，既有参数语义不变。
- AC-04 [MUST] Given 运行 `tools/run_backend_tests.py`（`--jobs 0`、`--jobs N>1` 或 `--jobs 1`），When 文件开始执行或单个用例运行超过 10 秒无结果，Then 输出 `[file] RUN <module>` 或 `[heartbeat] <elapsed>s in <test id>`（worker 带模块前缀）；原有逐用例 `[test]`、`[file] PASS/FAIL`、最慢用例/模块 `[slowest]`/`[modules]`/`[summary]`、完整失败 traceback 与退出码不变。
- AC-05 [MUST] Given 运行 `tools/web_smoke.ps1`，When 启动服务、等待就绪与结束时，Then 输出 `[smoke] starting server on port <port>`、`[smoke] server ready elapsed=...s`、`[smoke] total elapsed=...s`，等待超过 5 秒时输出 `[smoke] waiting for server ready elapsed=...s`；`SMOKE PASS` 与退出语义不变。
- AC-06 [MUST] Given 本次测试基础设施改动，When 提交前复核，Then 只包含运行器输出/心跳、suite `timer.mark` 检查点、文档与规格；不改变产品代码、接口契约、断言或覆盖集合；全量 `tools/verify.ps1` 通过。

### 设计说明（如适用）

- 浏览器验收：`SectionTimer` 默认打印业务分段（跳过 bootstrap 分段，`--timing` 补全），使用后台守护线程在超过 10 秒无输出时打印当前分段与分段内耗时；mark 与 finish 加锁保证行不交错，`finish` 幂等并停止线程；并行父进程为每个 worker 输出 `[start] suite`、用锁串行化父进程行输出，worker 行继续按 `[suite]` 前缀转发。
- 后端单测：`TimedResult` 跟踪当前用例与开始时间，后台守护线程仅在当前用例持续无输出时输出心跳；`_emit_line` 统一加锁更新时间戳并负责队列/直接输出；文件启动行在并行 worker 与串行首次遇到模块时各输出一次。
- 验证入口：沿用现有 runspace 并行编排，仅在调度启动、无输出检查与最终汇总处增加输出行；子进程日志仍走 `[step]` 前缀并刷新最近输出时间；不改 runspace/依赖/结果协议。
- 长 suite 检查点：只在现有业务注释/流程边界增加 `timer.mark`，不拆分测试函数、不改夹具或断言；`removal` 重点把原 486–986 行单段拆成扫描/预览/删除三段，`core` 把原过长分段拆成邮箱、向导、高级页附件、批量建域、域名表排序显示等语义段。
- 替代方案：为每个分段单独加外部进度文件或轮询 API 成本过高，且测试运行器只需终端可读进度；保持现有前缀行协议并增加默认行/心跳最轻。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-01, AC-02 | 目标浏览器组（zones/settings/export/email/removal、core/directory）、`--timing` 冒烟、SectionTimer 与 Playwright 等待心跳探针、全量并行验证 | 本文件“验证记录与变更”（全量日志 `C:/Users/Administrator/AppData/Local/Temp/opencode/verify_test_output_progress.log`） | PASS |
| T-02 | AC-03 | `tools/verify.ps1 -SkipVisual`、伪 `uv` 静默步骤心跳探针与全量 `tools/verify.ps1` | 同上 | PASS |
| T-03 | AC-04 | 真实后端单测（371 用例）与临时双慢用例包（`--jobs 2`，每用例 12.5s） | 同上 | PASS |
| T-04 | AC-05 | `tools/web_smoke.ps1 -Port 8611` | 同上 | PASS |
| T-05 | AC-06 | diff 复核、断言未改确认、文档同步、ruff/py_compile/PowerShell 解析/git diff --check 与全量验证 | 同上 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 运行器输出契约与心跳 | `webui/frontend/tests/browser_accept.py`、`browser_accept_lib/cli.py` | T-01 目标组默认分段/启动行、`--timing` 初始化阶段、心跳探针、全量并行 | 工作区 `2026-12-28` | PASS |
| AC-02 | 自然分段检查点 | `browser_accept_lib/suites/{zones,settings,export,email,removal,core,directory}.py` | T-01 目标组运行输出与 `timer.mark` diff 复核 | 工作区 `2026-12-28` | PASS |
| AC-03 | 验证入口输出与 JSON 契约 | `tools/verify.ps1` | T-02 `[RUN]`/`[alive]`/`[summary]` 与全量 JSON/退出码 | 工作区 `2026-12-28` | PASS |
| AC-04 | 后端单测运行器输出契约 | `tools/run_backend_tests.py` | T-03 371 用例真实运行与双慢用例并行心跳探针 | 工作区 `2026-12-28` | PASS |
| AC-05 | 冒烟输出与等待契约 | `tools/web_smoke.ps1` | T-04 端口 8611 运行与 `SMOKE PASS` | 工作区 `2026-12-28` | PASS |
| AC-06 | 规格测试变更归属与全量验证 | 文档、规格、运行器与 `timer.mark` 变更 | T-05 diff 复核、静态检查与全量 `tools/verify.ps1` | 工作区 `2026-12-28` | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `webui/frontend/tests/browser_accept.py`、`browser_accept_lib/cli.py` | 门禁/运行器 | AC-01：默认分段耗时、启动行、心跳、线程与输出锁 | 不改变断言、覆盖、截图与退出码 |
| `webui/frontend/tests/browser_accept_lib/suites/{zones,settings,export,email,removal,core,directory}.py` | 测试基础设施 | AC-02：仅新增 `timer.mark` 自然分段标记 | 不修改断言、夹具、locator 或流程 |
| `tools/verify.ps1` | 门禁/运行器 | AC-03：`[RUN]`、`[alive]`、`[summary]` | JSON 字段、退出码与参数语义保持 |
| `tools/run_backend_tests.py` | 门禁/运行器 | AC-04：`[file] RUN` 与长用例心跳 | 逐用例/文件/慢项/失败输出与退出码保持 |
| `tools/web_smoke.ps1` | 门禁/运行器 | AC-05：启动/就绪/总耗时与等待提示 | `SMOKE PASS` 与非零退出语义保持 |
| `CONTRIBUTING.md`、`webui/DEPLOY.md`、`webui/SPEC_WORKFLOW.md`、`webui/frontend/README.md`、`webui/specs/test-output-progress.md` | 文档/规格 | AC-06：命令与输出说明同步 | 仅记录当前行为，不重复正文 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only zones,settings,export,email,removal --jobs 4`：exit=0，`BROWSER PASS shots=disabled`，`[timing] total=43.84s`；默认输出 `[start] suite ...`、各业务 `[section] <秒>s <分段>` 与每 suite `[timing] total=... slowest: ...`；zones 首段由约 30.85s 拆为 1.54s/2.10s/4.07s/10.25s/… 等自然分段（摘要抽屉 10.25s 最长）。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only core,directory --jobs 2`：exit=0，`BROWSER PASS shots=disabled`，`[timing] total=43.85s`；core 原 8.90s 混合段拆为邮箱/向导/附件列宽/批量建域/排序显示等 0.3–2.0s 分段；directory 查找详情加载/失败态拆为 3.40s/4.78s。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --no-shots --only smoke --timing`：exit=0，输出 `[timing] startup: 1.13s`、`server-ready: 0.33s`、`browser-launch: 0.06s`、`[section] 1.49s smoke` 与 `[timing] total=3.01s slowest: ...`，`BROWSER PASS shots=disabled`。
  - Playwright 等待心跳探针（临时替换 link runner 为 `ctx.page.wait_for_timeout(11500)`）：exit=0，输出 `[heartbeat] 10.6s in 慢速 Playwright 等待分段`、`[section] 11.56s 慢速 Playwright 等待分段`、`[timing] total=13.08s ...`、`BROWSER PASS shots=disabled`；直接 `SectionTimer` 睡眠探针同样输出 `[heartbeat] 10.1s in 探针分段` 后 `[section] 10.60s 探针分段`。
  - `uv run --locked python -X utf8 tools/run_backend_tests.py --slowest 5`：exit=0，`[summary] total=17.90s tests=371 ok=371 fail=0 error=0 skip=0 files=22`；输出 `[file] RUN <module>`、逐用例耗时与最慢用例/模块。
  - 临时双慢用例包（`test_slow_a.py`、`test_slow_b.py` 各 `time.sleep(12.5)`）`tools/run_backend_tests.py --jobs 2`：exit=0，输出两条 `[file] RUN`、`[test_slow_a] [heartbeat] 10.1s in ...`、`[test_slow_b] [heartbeat] 10.1s in ...`、`[file] PASS ... 12.50s` 与 `[summary] total=12.87s tests=2 ok=2 fail=0 error=0 skip=0 files=2`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/web_smoke.ps1 -Port 8611`：exit=0，输出 `[smoke] starting server on port 8611`、`[smoke] server ready elapsed=1.8s`、`[smoke] total elapsed=3.06s` 与 `SMOKE PASS`。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -SkipVisual`：exit=0，输出 `[RUN]` 步骤开始行、每步 `[PASS] ... (elapsed)`、`[summary] total=17.23s result=VERIFY PASS steps=9 failed=0 slowest: ...`，JSON 为 `VERIFY PASS`、9 步含 visual-accept SKIP，`live-service` 端口 8600 最新。
  - 伪 `uv` 静默步骤心跳探针（临时 PATH 注入约 16s 静默、exit=0 的 `uv.cmd`；`verify.ps1 -SkipVisual`）：exit=0，输出 `[alive] 14.8s active: backend-unittest 14.6s, backend-pyright 14.6s, backend-compile 14.5s, backend-ruff 10.1s` 与 `[alive] 31.1s active: live-service 14.6s`，验证全局无输出心跳。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`（全量）：exit=0，`VERIFY PASS`，9/9 PASS：backend-unittest 21.82s（371/371）、backend-compile、backend-ruff、backend-pyright 24.82s、frontend-build、api-smoke 3.56s、live-service 3.96s（端口 8600 最新、113 条 METHOD/path、SPA 正常）、visual-accept 80.68s（默认 `--no-shots`，全 11 组通过，实时捕获 `[visual-accept] [email] [heartbeat] 10.2s in 邮箱入口、列表视图返回与设置面板开关。`）、whitespace-tracked；`[summary] total=82.55s result=VERIFY PASS steps=9 failed=0 slowest: ...`，日志 `C:/Users/Administrator/AppData/Local/Temp/opencode/verify_test_output_progress.log`。
  - 静态检查：修改的 Python 文件 `py_compile` exit=0；`ruff check` 全部通过（`All checks passed!`）；`verify.ps1` 与 `web_smoke.ps1` PowerShell 解析错误 0；`git diff --check` exit=0（仅现有 CRLF 换行提示）；全量验证后仅同步 `webui/DEPLOY.md` 的浏览器验收输出说明与本规格证据，未改代码或测试，另行复核文档空白与空白检查。
- 未运行项与原因：浏览器验收仅在 Windows + Playwright Chromium 验证；Firefox/Safari、读屏软件与本机触屏硬件不在测试基础设施输出改动范围内。真实常驻 WebUI 仅由 `verify.ps1` 的 `live-service` 做只读版本/路由/SPA 检查，未重启服务、未触发 Cloudflare 写入。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新变更；`browser_accept.py --timing` 业务分段行由 `[timing] <name>: <秒>s` 调整为 `[section] <秒>s <name>`，初始化阶段仍为 `[timing] ...`；新增默认分段行/心跳与长 suite 检查点不改变断言、覆盖与退出码；[test-efficiency.md](test-efficiency.md) 的并行/等待/耗时目标仍有效，其旧的输出行格式描述由本规格更新。
- 反向检查：全部修改文件可追溯 AC-01..AC-06；`browser_accept_lib/suites/*.py` 的 diff 仅包含 `timer.mark` 新增/重命名（已用 `git diff --unified=0` 复核），未改断言、夹具、locator、流程或覆盖集合；`tools/verify.ps1` 保持原 JSON 字段/顺序与退出码；`run_backend_tests.py` 与 `web_smoke.ps1` 保持原成功/失败输出语义；未改动 `webui/frontend/prototype/site-probes-redesign.html`。
