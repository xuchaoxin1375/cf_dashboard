## site-probe-5xx-recheck 拨测 5xx 补查 DNS 与不再默认判正常

### 状态

- 状态：VERIFIED（自动化门禁、真实实例只读门禁与用户界面验收均已通过）
- 日期：2026-12-30
- 风险/等级：T2 / L2；理由与影响面：触及网站拨测默认快速方式的判定链、`any_http` 语义与原因码、统计结论分布、前端判定标准文案与既有测试断言；不改变接口字段、数据库结构、鉴权、出口模型或 Cloudflare 调用链
- 采用方式：轻量；复用设计文档/契约：`webui/SITE_PROBE_DESIGN.md`、`webui/API_CONTRACT.md`、`webui/FEATURES.md`、`webui/DECISIONS.md`、`webui/specs/site-probe-ok-standard.md`

### 目标与用户结果

- 目标：修正默认快速拨测把代理或网关返回的 5xx（尤其 502）当作“站点有 HTTP 响应即正常”的误判；收到无明确挑战标记的 5xx 时补查 DoH 归因，并把非 5xx 之外的 HTTP 响应作为 `any_http` 的正常前提。
- 用户/角色：维护拨测清单、依赖站点结论与历史可用率的单机运维用户。
- 成功结果：
  - 探测路径返回无挑战标记的 5xx 时，站点结论不再为绿色 `ok`；DNS 停止解析/解析异常优先判为 `suspected_suspended`/`dns_error`，不再被代理 502 掩盖。
  - 代理或网关 5xx 但 DNS 正常时判为 `http_status_error`，计入连续异常、KPI 与历史可用率分母。
  - 普通 2xx/3xx/4xx（及明确反爬挑战响应）仍保持快速路径，不增加 DNS 或首页请求。
  - 既有冻结标准、历史结果与旧原因码保持可读，不重算历史。

### 范围

- 包含：
  - `minimal` 模式收到可达 HTTP 响应后，遇到无明确挑战标记的 5xx（500–599）时补查 DoH A/AAAA；按既有 DNS 归因优先级产出 `suspected_suspended`、`dns_error` 或 `probe_error`，DNS 正常时继续按探测路径状态判定。
  - 正常判定标准 `any_http` 收窄为“非 5xx HTTP 响应（反爬挑战响应例外）”；无挑战标记的 5xx 在 `minimal`/`head`/`standard` 三种方式下均判 `http_status_error`，原因码使用 `probe_path_status_error`（消息含实际状态码与生效标准）。
  - 明确挑战响应（如响应头 `cf-mitigated: challenge` 或显式正文挑战标记）保持既有按状态码走标准的规则：`any_http` 下仍为 `ok` 并写 `http_challenge`，`http_200` 下非 200 仍为 `http_status_error` 并保留 `http_challenge`；挑战 5xx 不触发 `minimal` 补查 DoH。
  - `head`/`standard` 原有的先查 DoH 行为不变；探测路径判定收窄后，首页 5xx/超时仍仅作参考，不改变站点结论。
  - 前端判定标准/探测方式标签与提示、`webui/USAGE.md` 等当前行为文档同步；旧历史中的 `probe_path_http_error` 仍可读取。
- 不包含：
  - 不做 NS 委派一致性、RDAP/WHOIS 或期望 NS 对比（P1 后续阶段）；不按代理/网关响应来源拆分新结论。
  - 不改 DoH 主备切换规则（仍仅在请求层失败时切换一次），不做异常 DNS 结果的备用解析器二次确认。
  - 不改变接口字段、枚举取值、默认设置值、数据库结构或旧历史统计；不增加 `probe_mode`/`ok_standard` 新枚举值。
  - 不改 HTST/重定向/超时/并发/代理池/调度/重试语义，不实现注册局检查。
- 后续阶段：NS 委派一致性校验（比较 CF zone 分配的 NS 与公网/RDAP NS）、异常 DNS 结论的备用解析器复核在 P1 变更记录中规划；启动条件为本变更交付后继续推进拨测精度。
- 支持范围：同现有单机单用户 WebUI（Windows/Linux，现代浏览器），SQLite 既有数据无需迁移。

### 约束与正确结果依据（Oracle）

- 状态/权限/数据不变量：
  - 结论优先级保持 `probe_error > suspected_suspended > dns_error > web_unreachable > http_status_error > ok`。
  - `minimal` 在探测路径返回可达 HTTP 响应后，仅当响应为无挑战标记的 5xx 时补查 DoH；其余可达状态仍记 `dns.status=skipped`、不请求首页、不读取正文。
  - `minimal` 因 5xx 补查后：DoH 主备均请求层失败记 `probe_error`（`doh_unavailable`）；`NXDOMAIN` 或无 A/AAAA 记 `suspected_suspended`；`SERVFAIL`/`REFUSED`/其他 DNS 错误记 `dns_error`；DNS 正常时按状态码判定并得到 `http_status_error`。
  - 无挑战标记的 5xx 在任何 `ok_standard` 下均不满足 `ok`；`any_http` 仅对非 5xx HTTP 响应（以及显式挑战响应）视为满足；`http_200` 仍仅最终状态码 200 满足。
  - 明确挑战信号存在时维持旧规则：`any_http` 下 5xx 可作为 `ok` 并附 `http_challenge`；`http_200` 下非 200 判 `http_status_error` 并附 `http_challenge`；两种标准下均不被 5xx 触发额外 DoH。
  - 停放/投诉特征始终优先判 `suspected_suspended`；首页慢/超时/5xx/挑战仍不改变站点结论，仅作附加提示。
  - 探测路径收到非挑战 5xx 且 DNS 正常时，原因码为 `probe_path_status_error`，消息包含实际状态码与生效标准；旧历史的 `probe_path_http_error` 仍可读，不回写结论或计数。
  - 单站 `elapsed_ms` 为已执行阶段之和：5xx 补查后包含 DoH 与探测路径耗时。
  - 轮次/运行项/结果冻结 `ok_standard` 的机制不变，重试沿用冻结标准；旧历史不按新语义重算。
- 错误与恢复：
  - 5xx 补查 DoH 的错误沿用既有 DoH 主备切换与 `probe_error`/`dns_error` 归类；任何情况下不把 HTTP 5xx 和 DNS 异常同时误报为 `ok`。
  - 非法枚举、路径、设置保存校验、代理校验、取消/重试/重启恢复语义不变。
- 质量目标：正常非 5xx 快速路径不增加请求；仅 5xx 站点承担至多一次主 DoH（A/AAAA）查询开销，主备失败再沿用一次切换。
- Oracle：用户 2026-12-30 确认推进本方案；既有 `webui/SITE_PROBE_DESIGN.md`/`webui/API_CONTRACT.md` 判定优先级与阶段语义；HTTP 5xx 响应与 DNS NXDOMAIN 的协议语义；既有测试中的挑战、停放、首页参考行为。

### 验收条件

- AC-01 [MUST] Given 默认 `minimal` + `any_http` 站点，When 探测路径返回 200/301/403/404 且无明确挑战标记，Then 判 `ok`，`dns.status=skipped`，不请求首页、不读取正文，且仅发出探测路径 HEAD 请求；前端标签为“非 5xx HTTP 响应（宽泛）”。
- AC-02 [MUST] Given `minimal` 站点（`any_http` 或 `http_200`），When 探测路径返回无挑战标记的 502（或任意 500–599 非挑战响应），Then 即使已收到 HTTP 响应也补查 DoH A/AAAA；若 DNS 正常则判 `http_status_error`，原因码为 `probe_path_status_error` 且消息含实际状态码与生效标准，`dns.status=ok`、不请求首页/不读正文，`elapsed_ms` 含 DNS 与探测路径耗时。
- AC-03 [MUST] Given `minimal` 站点收到无挑战标记的 5xx 并补查 DoH，When DoH 返回 `NXDOMAIN`、无 A/AAAA、`SERVFAIL`/`REFUSED`/其他错误，或主备均请求失败，Then 分别判 `suspected_suspended`（对应 `dns_nxdomain`/`dns_no_records`）、`dns_error`（对应原因码）或 `probe_error`（`doh_unavailable`），且 DNS 结论优先于 HTTP 状态异常；保留已取得的探测路径响应元数据。
- AC-04 [MUST] Given 探测路径返回带明确反爬/JavaScript 挑战信号的 5xx，When 冻结标准为 `any_http` 或 `http_200`，Then `minimal` 不补查 DoH；`any_http` 判 `ok` 并写 `http_challenge`，`http_200` 判 `http_status_error` 并同时保留 `probe_path_status_error` 与 `http_challenge`；挑战 403 与挑战 200 的既有判定不变。
- AC-05 [MUST] Given `head`/`standard` 进阶方式，When DoH 正常且探测路径返回无挑战标记的 5xx，Then `any_http` 判 `http_status_error`（不再 `ok`），`http_200` 仍判 `http_status_error`；探测路径 200 而首页返回 5xx/超时仍仅作 `home_http_error`/`home_timeout` 等参考提示并保持 `ok`；停放/投诉特征仍优先 `suspected_suspended`。
- AC-06 [MUST] Given 既有历史结果、冻结标准与统计，When 升级运行新代码，Then 不新增数据库列或迁移，不修改旧结果结论与计数；旧结果/旧原因码 `probe_path_http_error` 仍可读，旧历史不被重算，新轮次 `http_status_error` 正常计入 KPI、连续异常、轮次计数与历史分析可用率分母。
- AC-07 [MUST] Given 前端界面与文档，When 打开拨测设置/站点详情/历史分析与帮助文档，Then 判定标准标签与提示、探测方式提示及 `SITE_PROBE_DESIGN.md`/`API_CONTRACT.md`/`FEATURES.md`/`DECISIONS.md`/`USAGE.md`/`frontend/README.md`/`webui/README.md` 同步为非 5xx 语义；浏览器 `probe` 组通过；`tools/verify.ps1` 与真实常驻实例只读门禁通过。
- AC-08 [MUST] Given 本变更测试与规格，When 交付，Then 新增/调整单测覆盖 AC-01~AC-06、测试修改归属与反向检查记录在本规格，旧证据按本次重跑更新。

### 设计说明（如适用）

- 设计文档/ADR：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)；本记录补充本次变更规格。
- 裁剪理由：不新增接口字段或模块，沿用 `ProbeChecker` 与既有原因/结论枚举；只在现有检查器内增加 5xx 补查分支与状态标准收窄。
- 关键决策：
  - 将“收到 HTTP 响应”与“正常”分离：5xx 可能是代理/网关对 NXDOMAIN 或上游故障的自造响应，不能作为单独可达证据；先补查 DoH，再按 DNS/状态分层得出结论。
  - 收窄 `any_http` 含义但保留枚举值与默认值：避免数据库/契约枚举迁移与大量历史兼容；旧历史冻结解释保持不变，新轮次按新语义判定。
  - 挑战 5xx 保留旧例外：明确挑战信号是目标站点的反爬交互，不是代理不可达证据，继续按状态码走标准，避免误伤正常挑战站点。
  - 明确 DNS 异常优先于 HTTP 5xx：这样“NS 被重置/域名停止解析但代理返回 502”会落到 DNS 异常结论，而不是仅显示 HTTP 状态异常。
- 替代方案：
  - 仅把默认 `ok_standard` 改成 `http_200`：能把 502 标成异常，但不会补查 DNS、仍无法区分 NS/DNS 根因，且会扩大 3xx/4xx 误报；不采用。
  - 所有 `minimal` 响应都先查 DoH：会破坏默认快速路径的轻量目标并增加全部站点请求；不采用，仅对 5xx 异常路径补查。
  - 新增 `any_non_5xx`/`proxy_5xx` 独立结论或标准：契约、迁移与前端统计面扩大；本轮不采用。
- 失败与回滚：无数据库变更；回退代码与前端构建后旧行为恢复，历史数据无需转换。5xx 补查 DoH 失败按既有错误归类，不伪造 `ok`。
- 机制图：

```mermaid
flowchart TD
    M["minimal：HEAD 探测路径"] --> R{"收到 HTTP 响应？"}
    R -->|"否"| D0["补查 DoH 归因<br>（既有失败路径）"]
    R -->|"是"| P{"提示停放/投诉特征？"}
    P -->|"是"| SUSP["suspected_suspended"]
    P -->|"否"| C{"无挑战标记的 5xx？"}
    C -->|"否"| S1["按冻结标准检查状态码<br>非 5xx / 挑战按旧规则"]
    C -->|"是"| D["补查 DoH A/AAAA"]
    D -->|"NXDOMAIN / 无记录"| SUSP2["suspected_suspended"]
    D -->|"SERVFAIL / REFUSED / 错误"| DE["dns_error"]
    D -->|"主备不可达"| PE["probe_error"]
    D -->|"DNS 正常"| S2["http_status_error<br>probe_path_status_error"]
```

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 | AC-07, AC-08 | 新增变更规格；更新设计/契约/FEATURES/DECISIONS/文档正本、前端标签提示与旧规格指引 | 本文件与文档正本 | DONE |
| T-02 | AC-01, AC-02, AC-03, AC-04, AC-05 | 修改 `checker.py`/`contracts.py` 判定逻辑并补单测 | `tests/test_site_probes.py` 执行输出 | DONE |
| T-03 | AC-06 | 运行既有统计/历史/迁移断言与新判定回归 | `tests.test_site_probes`、`tests.test_site_probe_analytics` 输出 | DONE |
| T-04 | AC-07 | 前端构建、浏览器 `probe` 组、全量 `tools/verify.ps1`、真实常驻实例只读检查 | 验证日志与截图路径 | DONE |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 既有快速路径规则 + 本记录 AC-01 | `checker.py`、`contracts.py`、`siteProbes.ts` | `test_minimal_mode_skips_dns_and_home_when_robots_responds`、`test_ok_standard_any_http_keeps_non_5xx_status_codes_ok`；浏览器 `probe` 组标签断言 | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-02 | 5xx/DNS 协议语义 + 本记录 AC-02 | `checker.py`、`contracts.py` | `test_minimal_5xx_rechecks_dns_and_marks_http_status_error` | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-03 | 既有 DNS 归因规则 + 本记录 AC-03 | `checker.py` | `test_minimal_5xx_dns_issue_takes_priority_over_http_status` | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-04 | 既有挑战规则 + 本记录 AC-04 | `checker.py`、`siteProbes.ts` | `test_challenge_header_is_reachable_with_reason_and_no_retry`、`test_ok_standard_challenge_follows_status_and_parking_wins` | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-05 | 既有进阶/首页参考规则 + 本记录 AC-05 | `checker.py`、`tests/test_site_probes.py` | `test_any_http_advanced_modes_mark_path_5xx_http_status_error`、`test_home_timeout_and_5xx_do_not_fail_site`、`test_ok_standard_http_200_advanced_modes_and_home_reference` | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-06 | 冻结历史规则 + 本记录 AC-06 | `checker.py`、既有统计链路 | `test_ok_standard_override_freeze_retry_and_statistics`、`test_old_schema_adds_ok_standard_columns_without_rewriting_history` 与历史分析测试 | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-07 | 文档同步与门禁规则 + 本记录 AC-07 | 文档正本、前端文案、浏览器断言 | `npm run build`、`browser` `probe` 组、全量 `tools/verify.ps1`、真实实例 `127.0.0.1:8600` | 2026-12-30 VERIFY PASS | VERIFIED |
| AC-08 | SPEC_WORKFLOW + 本记录 AC-08 | 本文件、测试归属表 | 反向检查与全量命令输出 | 2026-12-30 | VERIFIED |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-01~AC-06, AC-08 | 调整旧的 5xx 正常断言为新语义；新增 5xx 补查 DNS、挑战例外、进阶模式与 DNS 异常优先用例，保留其余既有覆盖 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/文案 | AC-07 | 判定标准标签断言从“任意 HTTP 响应（宽泛）”改为“非 5xx HTTP 响应（宽泛）”，不削弱界面覆盖 |
| `webui/frontend/src/shared/siteProbes.ts`、`SiteProbeDialogs.tsx` | 界面文案 | AC-07 | 标签与提示同步；保留原有控件与可访问性结构 |
| `webui/*.md`、`webui/frontend/README.md`、`webui/specs/site-probe-5xx-recheck.md` | 文档/规格 | AC-07, AC-08 | 当前行为正本同步，历史规格保留并加变更指引 |

### 验证记录与变更

- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_site_probe_analytics -q`：`Ran 96 tests in 17.363s`，`OK`，exit 0。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1 -Jobs 2 -VisualSuites probe -Shots`：后端 390 用例、构建、Ruff、Pyright、API 冒烟与 `probe` 浏览器组通过（`BROWSER PASS shots=C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_o0jnnm1d`），总 exit 1 仅因 `live-service` 发现 8600 运行实例是旧实例（未加载新后端代码）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File .\serve-webui.ps1 -Restart -Port 8600`：exit 0；重启后 `PID 18820`，保持 `127.0.0.1:8600`、配置 `C:\Users\Administrator\Desktop\deploy_configs\cf_config.csv`、无口令仅本机模式；`/api/v1/site-probes/settings` 与 `/probes` 均返回 200。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1`：`VERIFY PASS`，9/9 步骤通过（backend-unittest 390 用例、compile、ruff、pyright、frontend-build、api-smoke、live-service 端口 8600 最新且 117 个 METHOD/path 路由一致、浏览器全部组 `BROWSER PASS`、whitespace-tracked），总耗时 163.20s，exit 0。
- 未运行项与原因：
  - 未对真实外网域名或真实代理执行实网拨测；判定矩阵由本地假客户端单测与浏览器拦截夹具覆盖，不将单元测试当作真实外网可用性证明。
  - 未验证 Linux/macOS，沿用既有 Windows 验证范围。
  - P1 的公网 NS/期望 CF NS 对比、RDAP/WHOIS 与异常 DNS 备用解析器二次确认未实现，按本规格范围留作后续阶段。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：本变更替代 `site-probe-ok-standard.md` 中 `any_http` 对 5xx 的旧判定（5xx 不再仅提示仍 `ok`），并扩展 `minimal` 5xx 补查 DoH 行为；旧历史与旧证据不追溯重算，新证据按本次重跑更新。
- 反向检查：本次负责的变更均可追溯至 AC-01~AC-08（`checker.py`/`contracts.py`、`tests/test_site_probes.py`、前端标签提示与文档/规格）；工作区同时存在其他并行改动（自动拨测卡片与相关样式/测试、`site-probe-kpi-schedule.md`），不属于本规格，保留未改其逻辑；共享文件中仅同步本规格涉及的标签与提示文本。
