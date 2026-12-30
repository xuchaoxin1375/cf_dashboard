> 注：2026-12-30 后续变更 [site-probe-5xx-recheck.md](site-probe-5xx-recheck.md) 调整了无挑战 5xx 补查 DoH 与 `any_http` 对 5xx 的判定；本记录保留当时历史。

## site-probe-basic-mode-timing 拨测基础模式仅 HEAD 探测路径与阶段耗时展示

### 状态

- 状态：VERIFIED（自动化门禁、真实实例只读走查与用户界面验收均已通过）
- 日期：2026-12-27
- 风险/等级：T2 / L2；理由与影响面：网站拨测默认探测流程（基础方式成功路径不再查询 DNS，失败时补查 DoH）、`ProbeResultView.elapsed_ms` 与 `DnsView.status=skipped` 契约变化、前端站点清单/详情/轮次/CSV 耗时展示；不新增数据库列，不改变结论优先级、取消/重试/调度/代理与 Cloudflare 引擎调用链。
- 采用方式：轻量；复用设计文档/契约：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md)、[API_CONTRACT.md](../API_CONTRACT.md)、[DECISIONS.md](../DECISIONS.md)、[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)、[specs/site-probe-fast-default.md](site-probe-fast-default.md)

### 目标与用户结果

- 目标：把默认拨测进一步收敛为“**发一次 HEAD 请求探测路径（默认 `/robots.txt` 或单站健康路径），任一 HTTP 响应即达成基本目的**”，成功路径不承担 DNS 与首页开销；同时把每个探测阶段耗时和单站合计耗时直接标注在列表摘要、站点详情、轮次详情与 CSV 导出中，让结果更简单、更轻量、更透明。
- 用户/角色：维护大批量独立站点清单、希望快速确认站点是否基本可达并一眼看清耗时分布的运维用户。
- 成功结果：
  - 默认基础方式 `minimal` 成功时请求数降为一次探测路径 HEAD（HEAD 不可用时的同协议 GET 回退仍只取响应头），不再先查 DoH、不请求首页、不读正文；只有探测路径在 HTTPS 与 HTTP 均无 HTTP 响应时才补查 DoH 区分停止解析/解析异常/不可达/探测失败。
  - `head`/`standard` 保留为进阶选项（先 DoH 解析，可查看首页参考或正文前 64KB 停放特征），界面标注为“进阶”，不作为默认。
  - 结果新增单站合计耗时 `elapsed_ms`；`dns.status` 支持 `skipped`。站点清单 DNS 摘要显示耗时/未查询，新增“耗时”列（卡片同步）显示合计，站点详情阶段卡片/元信息/历史、轮次详情逐项表与站点/轮次 CSV 均能看到各阶段与合计耗时。
  - 判定口径保持“任意 HTTP 响应即视为可达”（含 3xx/4xx/5xx/405/501 与明确挑战信号），停放 URL 特征命中仍按 `suspected_suspended`；旧历史结果无需迁移即可显示合计耗时并继续可读旧 `home_skipped` 原因码。

### 范围

- 包含：
  - 默认 `minimal` 改为先 HEAD 探测路径；成功时 `dns.status=skipped`、`dns.elapsed_ms=0`、`home.skipped=true`，不写入 `home_skipped` 原因码；失败时补查 DoH（主备切换与判定沿用现有规则）并记录 `dns` 阶段耗时。
  - `head`/`standard` 维持先 DoH 再探测路径与可选首页的进阶流程；界面选项文案将二者标为“进阶”。
  - `ProbeResultView` 新增顶层 `elapsed_ms`（已执行阶段 `elapsed_ms` 之和）；`DnsStatus` 与前端类型新增 `skipped`；`store._result_from_row` 与持久化轮次结果读取时对旧结果按阶段求和补齐 `elapsed_ms`。
  - 站点清单表格与卡片：DNS 摘要含耗时/未查询、探测路径与首页摘要含耗时、新增可隐藏且偏好持久的“耗时”列（合计耗时，悬停显示分项）。
  - 站点详情：元信息显示合计耗时与分项、DNS 卡片显示耗时或未查询说明、历史表新增“耗时”列；轮次详情逐项表新增“耗时”列（悬停分项），轮次元信息保留轮次总耗时。
  - 站点最新结果 CSV 与轮次详情 CSV（全部/所选）增加 `dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary` 字段。
  - 同步更新接口契约、设计/使用/功能/决策/后端/前端文档与测试验收。
- 不包含：
  - 不改变“任意 HTTP 响应视为可达”的判定口径，不把判定收窄为仅 HTTP 200；不改变结论优先级。
  - 不移除 `head`/`standard` 进阶能力，不移除单站健康检查路径覆盖、停放/投诉特征识别或“打开网站”外链。
  - 不优化 DoH A/AAAA 串行查询（仍按主解析器 A/AAAA 顺序查询；基础成功路径已不承担该开销），不新增数据库列或对旧数据做破坏性迁移，不改变取消/重试/定时/代理/历史保留语义。
- 后续阶段：若后续仍有失败补查与进阶方式耗时压力，可在单独变更中评估 DoH A/AAAA 并行或只查 A（需重新评估对只有 AAAA 站点与主备切换语义的影响）；本轮不实施。
- 支持范围：沿用当前单机单进程 WebUI、SQLite 持久化与浏览器支持；桌面宽屏为主，窄屏沿用现有卡片与弹窗约定。

### 约束与正确结果依据（Oracle）

- 用户确认需求（2026-12-27 会话）：
  - 默认基础模式即通过 HEAD 请求 robots 路径；只要 robots 有响应，即认为基本测试目的达到；域名未停止解析是最基础确认。
  - 成功路径跳过 DNS，仅失败时补查 DoH 用于归因；DNS、首页、正文停放检测等更完整能力属于进阶要求，可提供但不作为默认。
  - 保留 `head`/`standard` 作为进阶选项；耗时需覆盖列表摘要、详情、轮次与导出。
  - 判定口径保持“任意 HTTP 响应可达”，不严格限定 200。
- 状态/权限/数据不变量：
  - 基础方式成功时对探测路径只发起一次 HTTP 请求（`HEAD`；仅在连接/TLS/重定向/请求错误或 405/501 场景按现有规则同协议回退 `GET` 一次且 `read_body=false`），不发起任何 DoH 请求、不请求首页路径 `/`、不读取正文；探测路径收到任意 HTTP 状态码（含 3xx/4xx/5xx/405/501/反爬挑战）均为可达并返回 `ok`，除非命中停放 URL 特征为 `suspected_suspended`。
  - 基础方式仅在探测路径在 HTTPS 与 HTTP 尝试后均无 HTTP 响应（含代理错误）时补查 DoH；补查结果归因：`NXDOMAIN`/无有效 A/AAAA => `suspected_suspended`；`SERVFAIL`/`REFUSED`/其他错误 => `dns_error`；DoH 主备均不可达 => `probe_error`；DoH 正常但探测路径为代理错误 => `probe_error`；DoH 正常且无响应 => `web_unreachable`。成功路径 `dns.status="skipped"`、`elapsed_ms=0`、`a/aaaa/cname=[]`、`error=""`；新结果不再写 `home_skipped` 原因码。
  - `head`/`standard` 保持先 DoH 解析再探测路径与可选首页；`head` 与回退 GET 不读正文，`standard` 仅读取正文前 64KB；首页慢/超时/5xx/挑战只作参考不改变结论；`head`/`standard` 标签在界面明确标注“进阶”。
  - `elapsed_ms` 为已执行阶段耗时之和：`dns.status != "skipped"` 计入 `dns.elapsed_ms`，`!robots.skipped` 计入 `robots.elapsed_ms`，`!home.skipped` 计入 `home.elapsed_ms`；旧历史缺少顶层字段时由阶段求和补齐（不要求顶层已存）；结果仍不保存响应正文、代理地址与凭据。
  - 时间展示与导出数值同源：界面显示的阶段耗时/合计耗时、CSV 的 `dns_elapsed_ms`/`robots_elapsed_ms`/`home_elapsed_ms`/`total_elapsed_ms`/`timing_summary` 必须与结果 JSON 一致；跳过阶段 CSV 数值为空字符串，合计始终为数值；保留 UTF-8 BOM 与公式注入防护。
- 错误与恢复：无效设置/路径/代理校验、取消、重试、重启恢复、30 天清理与定时调度语义不变；旧历史结果（含 `dns.status=unavailable`、旧 `home_skipped` 原因、无顶层 `elapsed_ms`）可正常读取，不伪造/不重写旧数据；API 响应模型与 OpenAPI 同步包含新字段/枚举。
- 质量目标：基础成功站点一轮内无 DoH 与首页请求（可通过假客户端调用序列断言）；阶段与合计耗时在列表、详情、历史、轮次与导出均可见且可取得完整值；1280 宽度与窄屏无页面级横向溢出；宽表仅容器内滚动。
- Oracle：[SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 判定/轮次/出口规则；[API_CONTRACT.md](../API_CONTRACT.md) 网站拨测接口；[SPEC_WORKFLOW.md](../SPEC_WORKFLOW.md)；本记录“用户确认需求”与验收条件。

### 验收条件

- AC-01 [MUST] Given 默认基础方式（`minimal`）与未配置首页探测的站点，When 探测路径（默认 `/robots.txt` 或单站健康路径）返回任一 HTTP 响应（含 3xx/4xx/5xx/405/501/明确挑战响应），Then `verdict=ok`（停放 URL 特征命中时仍为 `suspected_suspended`）、`dns.status=skipped`、`dns.elapsed_ms=0`、`home.skipped=true`、`reasons` 不含 `home_skipped`，客户端未发起任何 DoH 请求与首页请求、未读取正文，`elapsed_ms` 等于探测路径阶段耗时。
- AC-02 [MUST] Given 默认基础方式且探测路径在 HTTPS 与 HTTP 尝试后均无 HTTP 响应，When 执行失败归因，Then 才查询 DoH：`NXDOMAIN`/无记录为 `suspected_suspended`，`SERVFAIL`/`REFUSED`/其他错误为 `dns_error`，主备 DoH 均不可达为 `probe_error`，DoH 正常但探测路径为代理错误为 `probe_error`，DoH 正常且无响应为 `web_unreachable`；`elapsed_ms` 等于 `dns.elapsed_ms + robots.elapsed_ms`，调用顺序为探测路径请求在 DoH 请求之前。
- AC-03 [MUST] Given 进阶方式 `head` 或 `standard`，When 执行探测，Then 仍先 DoH 解析再探测路径与显式首页，`head` 与回退 GET 不读正文、`standard` 仅读前 64KB，首页慢/超时/5xx/挑战仅作提示不改变结论；设置与站点详情中二者标签/提示明确为进阶，默认选项为“快速（仅探测路径 HEAD）”并描述成功跳过 DNS 与首页、失败补查 DoH 的基础流程。
- AC-04 [MUST] Given 新结果、旧历史结果或持久化轮次结果，When 读取或序列化 `ProbeResultView`，Then 包含 `elapsed_ms` 且等于已执行阶段 `elapsed_ms` 之和；旧结果缺少顶层 `elapsed_ms` 时由阶段求和补齐；`DnsStatus` 支持 `skipped` 且前端类型同步；不新增或修改 SQLite 列。
- AC-05 [MUST] Given 站点清单/卡片、站点详情与历史、轮次详情，When 查看已完成结果，Then 阶段耗时（DNS 未查询/耗时、探测路径耗时、首页执行时耗时）与合计耗时可见：列表 DNS 摘要显示耗时或“未查询”、新增“耗时”列（卡片同步）显示合计并可通过列显示选项隐藏与持久化，悬停/标题含分项；站点详情元信息显示合计与分项、DNS 卡片显示耗时或未查询说明、历史表含“耗时”列；轮次详情逐项表含“耗时”列并保留轮次元信息总耗时。
- AC-06 [MUST] Given 导出站点最新结果 CSV 或轮次详情 CSV（全部/所选），When 导出，Then 包含 `dns_elapsed_ms`、`robots_elapsed_ms`、`home_elapsed_ms`、`total_elapsed_ms`、`timing_summary`；跳过阶段数值为空字符串、合计为数值、`timing_summary` 含 DNS/探测/合计描述；既有字段、UTF-8 BOM 与公式注入防护保持不变。
- AC-07 [MUST] Given 方案实现完成，When 运行受影响后端单测、契约/迁移测试、Ruff、Pyright、前端构建与浏览器 `probe` 组、全量 `tools/verify.ps1` 及真实实例只读走查，Then 全部通过，`SITE_PROBE_DESIGN.md`、`API_CONTRACT.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`README.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/frontend/README.md` 同步更新且旧证据失效后重跑；未执行项明确记录原因。

### 设计说明（如适用）

- 设计文档/ADR：以 [SITE_PROBE_DESIGN.md](../SITE_PROBE_DESIGN.md) 与 [API_CONTRACT.md](../API_CONTRACT.md) 为正本；本次为默认流程与展示字段增强，风险裁剪理由：不新增模块/数据表/权限边界，交互只复用现有表格列与详情/轮次/导出原语。
- 关键决策：
  - **基础方式先 HEAD 后补查 DNS**：通过实测（2026-12-27，代理 `127.0.0.1:7897`，最近 5 个日志站点）robots curl 总耗时约 1.46–3.41s，而既有 DoH A/AAAA 串行查询额外耗时约 1.4–1.8s（日志 DNS 阶段 1.4–2.8s），使整轮普遍超过 3s；将 DoH 从成功路径移除直接降低默认耗时与请求数，同时失败项仍能区分停止解析/解析异常/不可达/探测失败。
  - **`elapsed_ms` 派生而非落库**：由各阶段耗时求和并在读取旧结果时补齐，不新增数据库列，避免迁移与历史数据回填风险；阶段耗时继续随既有 `dns_json`/`robots_json`/`home_json` 持久化。
  - **耗时贯通展示与导出**：复用现有表格显示选项、卡片网格与详情/轮次表格原语，不新增独立图表或页面；CSV 使用数值列 + 可读摘要列同时满足筛选与人工阅读。
  - **保留任意 HTTP 响应可达与进阶模式**：用户确认不将判定收窄到仅 200（robots 404/403 站点常见），并保留 `head`/`standard` 作为显式进阶能力。
- 替代方案与取舍：
  - 默认完全不查 DNS：更简单但失败项无法区分停止解析与解析异常，用户已选择失败补查的折中方案。
  - 移除 `head`/`standard` 或只保留单一进阶模式：用户确认保留现有进阶选项，仅调整默认与界面标注。
  - 把总耗时写入 SQLite 新列：需要在旧库补列与回填，且可由阶段稳定求和派生，收益不足未采用。
- 失败与回滚：本次不新增数据库结构与持久化格式（`result_json` 多一个派生字段，旧版本可忽略），回退应用代码即可恢复原探测流程与界面；旧历史结果仍可读取；若出现展示/契约问题可独立回退前端展示或恢复旧的默认流程分支，不改动已保存历史。

```mermaid
flowchart TB
    S["轮次创建<br>冻结出口 / 方式 / 路径 / 并发"] --> M{"probe_mode"}
    M -->|"minimal 默认"| N["HEAD 探测路径<br>默认 /robots.txt 或单站健康路径"]
    N --> R{"收到 HTTP 响应？"}
    R -->|"是"| OK["ok 或特征命中 suspected_suspended<br>dns.status=skipped；不请求首页"]
    R -->|"否（HTTPS / HTTP 均无响应）"| D["补查 DoH A/AAAA（主备切换）"]
    D --> OUT["按结果归因：<br>suspected_suspended / dns_error /<br>web_unreachable / probe_error"]
    M -->|"head / standard 进阶"| A["先 DoH 解析 A/AAAA"]
    A --> P["探测路径 HEAD/GET + 可选首页<br>head 只读头，standard 读前 64KB"]
    P --> SAVE["写入结果：阶段 elapsed_ms<br>顶层 elapsed_ms=已执行阶段之和"]
    OK --> SAVE
    OUT --> SAVE
    SAVE --> UI["列表摘要与耗时列 / 站点详情与历史 /<br>轮次详情逐项表 / CSV 导出"]
```

- 图说明：默认基础方式在探测路径收到响应后立即得到结论与耗时（仅探测路径阶段），异常时补查 DoH 完成归因；所有模式统一按已执行阶段汇总 `elapsed_ms`，并贯通界面与导出展示。

### 任务与验证

| 任务 | AC | 验证命令/场景 | 证据位置 | 状态 |
| --- | --- | --- | --- | --- |
| T-01 契约与方案确认 | AC-01..AC-06 | 评审本记录并先更新 `API_CONTRACT.md`、`SITE_PROBE_DESIGN.md` | 文档 diff | PASS |
| T-02 后端基础流程、跳过 DNS 与失败补查 | AC-01..AC-04 | `tests.test_site_probes` 覆盖成功调用序列、失败补查顺序与归因、进阶模式回归、`elapsed_ms` 求和与旧结果补齐 | `uv run --locked python -X utf8 -m unittest tests.test_site_probes` | PASS |
| T-03 前端耗时展示、CSV 与设置文案 | AC-03, AC-05, AC-06 | 前端构建与 `probe` 浏览器组（列表耗时列、详情历史耗时、轮次详情耗时列、CSV 耗时字段） | `npm --prefix webui/frontend run build`；`browser_accept.py --only probe --no-shots` | PASS |
| T-04 文档同步与全量验证 | AC-07 | 同步正本文档、Ruff/Pyright/迁移测试、`tools/verify.ps1`、真实实例只读走查 | 全量 `tools/verify.ps1` `VERIFY PASS` 9/9（358 tests）；常驻实例 8600 最新并只读走查通过 | PASS |

### RTM

| AC | Oracle | 实现位置 | 验证 ID/场景 | 证据版本 | 状态 |
| --- | --- | --- | --- | --- | --- |
| AC-01 | 用户确认基础模式仅 HEAD 判响应；本文状态不变量 | `site_probes/checker.py`（`_check_minimal`、`_ok_reasons`、`_parking_result`）、`contracts.py`（`DnsStatus=skipped`、`elapsed_ms`） | `test_default_mode_is_minimal_and_skips_dns_and_home`、`test_minimal_mode_skips_dns_and_home_when_robots_responds`、`test_custom_probe_path_is_recorded_and_headers_only` | 当前工作区 | PASS |
| AC-02 | 用户确认失败时再查 DNS；现有判定优先级 | `checker.py`（`_check_minimal`、`_dns_issue_result`、`_resolve`） | `test_minimal_failure_queries_doh_after_robots_no_response` | 当前工作区 | PASS |
| AC-03 | 用户确认保留 head/standard 为进阶 | `checker.py`（`_check_impl`、`_ok_reasons`）、`shared/siteProbes.ts`（`SITE_PROBE_MODES`）、`SiteProbeDialogs.tsx`、`SiteProbeSiteDetailDialog.tsx` | `test_ok_site_records_dns_and_http`、`test_parking_signature_keyword_and_url`、`test_optional_home_challenge_is_reference_only_with_head_mode`、`test_standard_mode_detects_challenge_body_marker` 等既有进阶用例；`probe` 浏览器设置/详情/轮次断言 | 当前工作区 | PASS |
| AC-04 | 本文耗时求和与旧结果补齐不变量 | `contracts.py`（`stage_total_elapsed_ms`、`ProbeResultView` validator）、`store.py`（`_result_elapsed_ms`、`_result_from_row`、`get_persisted_run`） | `test_result_elapsed_ms_sums_executed_stages`；`tests.test_site_probes` 既有历史/旧结果读取断言 | 当前工作区 | PASS |
| AC-05 | 用户确认耗时覆盖列表/详情/轮次 | `shared/siteProbes.ts`、`SiteProbesPage.tsx`（耗时列/卡片/DNS 摘要）、`SiteProbeSiteDetailDialog.tsx`、`SiteProbeRunDetailDialog.tsx`、`styles/site-probes.css` | `probe` 浏览器组：表头耗时列、详情历史“耗时”“180 毫秒”、轮次详情耗时列表头 | 当前工作区 | PASS |
| AC-06 | 用户确认耗时覆盖导出；既有 CSV 防护 | `SiteProbesPage.tsx`、`SiteProbeRunDetailDialog.tsx` CSV 构造、`shared/csv.ts` | `probe` 浏览器组：最新 CSV `total_elapsed_ms`/`dns_elapsed_ms`/`robots_elapsed_ms`/`timing_summary`，轮次所选 CSV 耗时字段与既有 BOM/公式注入断言 | 当前工作区 | PASS |
| AC-07 | 本记录 AC-07 与项目交付门禁 | 文档正本、`tools/verify.ps1`、真实实例走查 | `tools/verify.ps1` `VERIFY PASS` 9/9；`serve-webui.ps1 -Port 8600 -Status -RequireFresh` 通过；真实 `/probes` 只读走查（表头耗时列、详情合计耗时、设置标签与轮次详情耗时列）| 当前工作区（2026-12-27） | PASS |

### 测试与门禁修改归属

| 修改文件/项 | 类型 | 归属 AC 或理由 | 复核说明 |
| --- | --- | --- | --- |
| `tests/test_site_probes.py` | 行为 | AC-01..AC-04 | 更新默认基础方式成功断言（跳过 DNS/首页、无 `home_skipped`、仅探测路径请求）；新增失败补查 DoH 顺序与归因用例、`elapsed_ms` 求和用例；保留且未删弱既有判定矩阵、进阶方式、代理与轮次用例 |
| `webui/frontend/tests/browser_accept_lib/fixtures.py` | 行为 | AC-01, AC-04..AC-06 | mock 结果补齐 `elapsed_ms` 与 `dns.status=skipped`，移除新快速成功结果的 `home_skipped` 原因，保持其它结论 mock 兼容 |
| `webui/frontend/tests/browser_accept_lib/suites/probe.py` | 行为/新增覆盖 | AC-03, AC-05, AC-06 | 更新进阶模式文案断言；补充列表表头耗时列、最新 CSV 与轮次所选导出耗时字段、站点详情历史耗时与轮次详情耗时列表头断言；既有流程断言保持 |
| 文档正本（`webui/API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`USAGE.md`、`FEATURES.md`、`DECISIONS.md`、`README.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/frontend/README.md`） | 文档同步 | AC-07 | 更新默认流程、字段枚举、耗时展示与验收范围，不改变既有契约边界 |

### 验证记录与变更

- 用户验收：2026-12-27 会话确认真实实例预览与界面验收通过，同意按仓库规范提交。
- 实际运行命令/结果/退出码：
  - `uv run --locked python -X utf8 -m unittest tests.test_site_probes tests.test_webui_api_paths tests.test_db_migrate -v` → 83 tests OK（含新增默认基础方式成功跳过 DNS/首页、失败补查 DoH 归因顺序、`elapsed_ms` 求和用例）。
  - `uv run --locked ruff check webui/backend tests` → All checks passed；`uv run --locked pyright` → 0 errors, 0 warnings, 0 informations。
  - `npm --prefix webui/frontend run build` → 通过；入口 JS `342.20 kB`（gzip `104.44 kB`），预算 `450 kB / 140 kB`。
  - `uv run --locked python -X utf8 webui/frontend/tests/browser_accept.py --only probe --no-shots` → `BROWSER PASS`；带截图 `--only probe` → `BROWSER PASS shots=C:\Users\ADMINI~1\AppData\Local\Temp\cf_ui_accept_ulntu4bg`（表头耗时列、详情历史“耗时/180 毫秒”、最新 CSV 与轮次所选导出耗时字段断言通过；截图确认 1440 布局无页面横滚）。
  - `powershell -NoProfile -ExecutionPolicy Bypass -File tools/verify.ps1` → `VERIFY PASS` 9/9（backend-unittest 358 tests OK、backend-compile、backend-ruff、backend-pyright、frontend-build、api-smoke、live-service 端口 8600 最新且 113 条路由一致、visual-accept 全组 `BROWSER PASS`、whitespace-tracked）。首次验证前按原绑定 `127.0.0.1:8600`、原配置与免口令模式 `serve-webui.ps1 -Restart -Port 8600` 重启（PID 7376）并独立复核 `-Status -RequireFresh` 通过。
  - 真实实例只读走查（`http://127.0.0.1:8600/probes`，客户端脚本 `C:/Users/Administrator/AppData/Local/Temp/opencode/real_probe_timing_check.py` 与截图 `C:/Users/Administrator/AppData/Local/Temp/opencode/site_probes_timing_real_1440.png`）：站点清单渲染 50 行、表头含“耗时”、首行显示耗时；站点详情含“耗时：”合计与 DNS 解析卡片；设置弹窗默认 `minimal` 标签“快速（仅探测路径 HEAD）”且提示含“补查 DoH”；轮次详情逐项表头含“耗时”，历史轮次结果 `elapsed_ms` 由阶段求和回填（如 `agridirectfrhub.com` 2094+1117=3211、`accessorytrail.com` 1428+860+743=3031），无控制台或页面错误；服务保持运行且绑定/认证模式未变。
  - 真实耗时核验（用户明确授权，只读 curl，脚本与结果 `C:/Users/Administrator/AppData/Local/Temp/opencode/probe_bench.py` / `probe_bench_result.json`）：经当前代理 `127.0.0.1:7897`、相同 Chrome UA 对最近 5 个日志站点（`agroequipementfrnova.com`、`agridirectfrhub.com`、`acquaproshopclub.com`、`accvolethub.com`、`accessorytrail.com`）请求 `/robots.txt`（HEAD），总耗时分别约 1457/2312/1507/2386/3412ms（3/5 在 2 秒内，受代理线路波动影响），与日志 robots 阶段 1335/1117/1281/2152/860ms 基本同量级；同线路 DoH A+AAAA 串行查询约 1410/1383/1753/1533/1711ms（日志 DNS 阶段 1428–2812ms），验证了默认成功路径移除 DoH 可降低整轮耗时的判断。
- 未运行项与原因：
  - 未在常驻实例上触发新的真实拨测轮次（会写入站点结果/历史），沿用只读接口、页面走查与假客户端单测验证新流程；真实外网批量拨测需用户验收后在目标环境执行。
  - Linux systemd 守护、真实代理凭据环境与真实外网拨测的自动化覆盖需在部署环境明确授权后验证。
- 规格/AC/Oracle/测试/门禁变更记录与旧证据失效：新建本变更记录；`site-probe-fast-default` 中“默认 `minimal` 成功仍先查 DoH、写 `home_skipped`”的旧断言与证据已失效，已按新 AC 更新 `tests/test_site_probes.py`、`webui/frontend/tests/browser_accept_lib/fixtures.py` 与 `suites/probe.py` 并在本记录登记；既有判定矩阵、进阶模式、代理、轮次与门禁覆盖保留未删弱。
- 反向检查：`webui/backend/site_probes/contracts.py`、`checker.py`、`store.py`、`webui/frontend/src/types/api.ts`、`shared/siteProbes.ts`、`pages/SiteProbesPage.tsx`、`components/SiteProbeDialogs.tsx`、`components/site-probes/SiteProbeSiteDetailDialog.tsx`、`SiteProbeRunDetailDialog.tsx`、`styles/site-probes.css` → AC-01..AC-06；测试（`tests/test_site_probes.py`、浏览器 `fixtures.py` 与 `suites/probe.py`）→ AC-01、AC-03..AC-06；文档与契约（`API_CONTRACT.md`、`SITE_PROBE_DESIGN.md`、`DECISIONS.md`、`FEATURES.md`、`USAGE.md`、`README.md`、`webui/README.md`、`webui/BACKEND.md`、`webui/frontend/README.md`、本记录）→ AC-07；真实只读 curl 核验属于会话证据（已按用户授权执行，不改仓库文件）。全部变更文件均可追溯到 AC 或文档同步。
