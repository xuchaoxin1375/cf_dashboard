# 网站拨测重设计 · 方案原型

本目录是“长期监测清单优先”需求基线下的三套可交互静态原型，用于比较信息架构与操作路径，不进入生产构建，也不访问真实 Cloudflare 或真实站点。需求基线见 [REQUIREMENTS.md](REQUIREMENTS.md)。2026-12-27 已选定**方案 A 经典清单台**作为实现基底，变更规格与验收条件见 [site-probe-redesign.md](../../../specs/site-probe-redesign.md)。

## 预览入口

本地静态预览服务（沿用现有预览进程）地址：

- 方案总览：<http://127.0.0.1:8791/site-probes-v2/index.html>
- 方案 A 经典清单台：<http://127.0.0.1:8791/site-probes-v2/a-console.html>
- 方案 B 总览 + 常驻详情：<http://127.0.0.1:8791/site-probes-v2/b-master-detail.html>
- 方案 C 健康看板：<http://127.0.0.1:8791/site-probes-v2/c-board.html>

若预览服务未运行，在 `webui/frontend/prototype` 目录启动静态服务，例如：

```shell
python -X utf8 -m http.server 8791 --bind 127.0.0.1 --directory /path/to/webui/frontend/prototype
```

也可以直接用浏览器打开各 HTML 文件（同目录相对引用 `common.css`、`common.js`）。

## 目录文件

| 文件 | 作用 |
| --- | --- |
| [REQUIREMENTS.md](REQUIREMENTS.md) | 产品需求基线：定位、对象、功能范围、规则、模块边界与轮次状态图 |
| [index.html](index.html) | 方案总览与对比入口 |
| [a-console.html](a-console.html) | 方案 A：经典清单台（表格 + 顶部页签 + 弹窗详情） |
| [b-master-detail.html](b-master-detail.html) | 方案 B：总览 + 常驻详情（左侧清单联动右侧详情） |
| [c-board.html](c-board.html) | 方案 C：健康看板（按状态自动分栏的卡片看板） |
| [common.css](common.css) / [common.js](common.js) | 共享设计令牌、示例数据、站点详情、出口配置、Cloudflare 导入、轮次详情与模拟拨测控制器 |

既有原型 [../site-probes-redesign.html](../site-probes-redesign.html) 保持原样，未在本轮修改。

## 三套方案对比

| 维度 | A 经典清单台（已选定） | B 总览 + 常驻详情 | C 健康看板 |
| --- | --- | --- | --- |
| 主张 | 以站点清单表格为主角，成熟运维控制台形态；其他信息收进页签与弹窗 | “先看哪里有问题”，再在右侧常驻面板查看与调整单站 | 状态一眼可见，按启用状态与最新结论自动分栏，卡片扫描 |
| 主界面 | 摘要条 + 结论筛选 chips + 表格 + 拨测记录/出口配置页签 | 4 个可点击 KPI + 左侧站点列表 + 右侧站点详情/历史/设置 | 四栏看板：异常 / 正常 / 未测 / 已暂停 |
| 优点 | 信息密度高、跨站点对比指标直接、与项目既有主数据表规范一致；批量选择与列扩展自然 | 单站查看与调整不用开关弹窗；关注优先级明显；适合每天“扫一眼再处理” | 状态分组直观、视觉扫描成本低；对少量站点很友好 |
| 代价 | 单站详情需弹窗；状态概览不如看板直观 | 左侧列表信息密度低于表格；窄屏需要上下堆叠 | 站点多时页面很长；横向指标对比弱于表格；后期仍需表格视图 |
| 适用 | 站点数量会持续增长、需要横向对比与批量操作的默认方案 | 日常巡检以处理异常单站为主的个人/小团队 | 站点数较少、重视状态概览的辅助视图或首页摘要 |

**推荐方案 A**：与需求基线“长期监测清单优先”及项目既有表格/列偏好/批量条规范最一致，扩展站点数量和列都自然。可吸收 B 的“需要关注”KPI 入口作为摘要快捷筛选，以及 C 的状态分栏作为后续可选视图；不建议三套布局同时实现。

## 三套原型共有的关键交互

- **独立工作区头部**：模块自带站点清单 / 拨测记录 / 出口配置三个区段与“拨测设置、从 Cloudflare 导入、添加站点”入口，不依赖宿主顶栏状态。
- **站点清单与单站覆盖**：每站显示生效出口与是否单站覆盖；站点详情展示 DNS/`robots.txt`/首页阶段明细、测量条件、最近历史，并可修改“参与定时拨测、探测方式、出口”。
- **批量操作**：勾选站点出现底部批量条：立即拨测所选、启用自动拨测、暂停自动拨测、清除选择。
- **立即拨测与运行进度**：真实进度条、已完成计数、当前站点、已用时、结论计数；可取消本轮，取消后已完成结果保留，未完成项不写入站点最新结果。
- **Cloudflare 导入与三种动作**：同一弹窗内选择“加入清单 / 立即拨测 / 加入并拨测”；预览新增与已在清单数量；立即拨测不加入清单但保留轮次记录；加入并拨测可选单次出口。
- **拨测记录**：轮次列表展示状态、结论计数、出口/探测方式、耗时与可重试数量；轮次详情含搜索、类型筛选、勾选导出（模拟）、全部导出（模拟）与“重试失败/未完成”，重试生成关联新轮次并沿用原轮次出口/方式。
- **出口配置独立**：默认出口单选、代理列表开关/测试/删除/添加、本机发现（模拟）；校验默认代理池至少有一个启用代理；说明与 Cloudflare API 出口代理相互独立及出口优先级。
- **拨测设置**：定时开关、间隔（5–1440 校验）、默认探测方式、DoH 主解析器；与出口配置分开。

## 建议走查路径

1. 打开方案 A，点击任意站点名或“详情”，查看阶段明细并修改探测方式/出口/自动拨测开关。
2. 点击“从 Cloudflare 导入”，切换“立即拨测 / 加入清单 / 加入并拨测”，观察预览计数与单次出口选择，确认后查看运行进度与拨测记录（一次性拨测不增加站点清单）。
3. 在站点清单点击“立即拨测全部启用”，运行中点击“取消本轮”；随后在进度条点击“查看记录”，在轮次详情点击“重试失败/未完成”，确认新轮次以“重试失败/未完成”开始。
4. 打开“出口配置”，停用唯一启用的代理后保存，确认出现校验错误；重新启用/测试后保存。
5. 依次查看方案 B 的 KPI 筛选与右侧常驻详情、方案 C 的自动分栏与卡片批量操作，比较同样的任务在哪套布局下更直觉。

## 原型模拟边界

- 示例站点、阶段明细、历史轮次与 Cloudflare 域名列表均为固定或规则生成的模拟数据；域名只使用 `example.com` 等保留域名与 RFC 5737 文档地址。
- 拨测结果按主机名规则生成（如含 `blog`/`promo` 判疑似停止解析、含 `old` 判无法访问、含 `api` 判解析异常、含 `probe-fail` 判探测失败，其余正常），每站模拟耗时约 0.5 秒。
- “发现本机代理”仅模拟添加 `http://127.0.0.1:7890`；代理连通性测试模拟返回“成功 · 86ms”；CSV 导出与刷新页面后的状态恢复仅以提示或页面内存演示，不产生真实文件或持久化。
- 站点历史、轮次计数与“已用时间”为演示用固定/周期更新值；真实实现需冻结轮次参数、落库 SQLite 并处理并发锁与取消边界。
- 不对应任何后端接口变更；生产实现前需按需求基线更新 API 契约、数据表与设计文档。

## 调研来源

以下来源于 2026-12-27 检索阅读，用于提炼成熟产品模式与邻仓借鉴点：

- Uptime Kuma 代理列表与单监控覆盖（默认代理、应用到已有监控）：[PR #840](https://github.com/louislam/uptime-kuma/pull/840)、[ProxyDialog.vue](https://github.com/louislam/uptime-kuma/blob/a4391104870397e8767bfe6a5e6d4de3c7eb71b9/src/components/ProxyDialog.vue)、[API 文档](https://github.com/louislam/uptime-kuma/wiki/API-Documentation/692198f84f3675a53a8ece7eb91a6a84566ee98e)。
- UptimeRobot 批量上传、监控组与批量动作：[批量上传帮助](https://help.uptimerobot.com/en/articles/12088840-optimizing-mass-monitor-management-with-bulk-upload-feature)、[监控分组](https://help.uptimerobot.com/en/articles/11358543-how-to-group-monitors-in-uptimerobot-organize-your-monitors-easily)、[批量动作](https://help.uptimerobot.com/en/articles/11358503-how-to-use-bulk-monitor-actions-in-uptimerobot)。
- Better Stack 监控分组与创建时粘贴批量导入：[Grouping and ordering monitors](https://betterstack.com/docs/uptime/grouping-and-ordering-monitors/)、[Bulk importing monitors](https://betterstack.com/docs/uptime/bulk-importing-monitors/)。
- Checkly 组作为共享配置模板与单检查覆盖：[Groups](https://checklyhq.com/docs/platform/groups)。
- Oh Dear 站点下的多项检查与单项启用/禁用/立即运行：[Checks API](https://ohdear.app/docs/api/checks)、[What checks does Oh Dear perform?](https://ohdear.app/docs/features/what-checks-does-oh-dear-perform)。
- 腾讯云与阿里云云拨测的即时拨测与定时任务划分、监测点组：[腾讯云即时拨测概述](https://cloud.tencent.com/document/product/280/76620)、[阿里云发起即时拨测](https://help.aliyun.com/zh/arms/cloud-dial-test-2-0/initiate-instant-synthetic-monitoring)。
- `domain-checker` 任务控制、保守判定与历史设计：`C:/repos/domain-checker/docs/ARCHITECTURE.md`。
- `domain-dashboard` 注册局查询历史、并发状态与结果表规范：`C:/repos/domain-dashboard/docs/design/whois-lookup.md`、`C:/repos/domain-dashboard/docs/design/whois-history-concurrency.md`、`C:/repos/domain-dashboard/docs/design/whois-result-table-standards.md`、`C:/repos/domain-dashboard/docs/design/domain-status.md`。
