# 安全策略

## 支持范围

`main` 分支的最新代码。

## 报告漏洞

请使用 GitHub 的私密漏洞报告（仓库 **Security → Report a vulnerability**），不要公开提交 Issue。

报告中请包含影响范围、复现步骤、涉及提交与必要日志；提交前请移除 Token、Cookie、账号配置、真实域名与 IP。如果私密报告入口不可用，可通过 GitHub 主页联系维护者，但仍不要发送真实凭据。

## 敏感信息

- 不要提交 `cf_config.csv`、`cf_config.json`、Cloudflare API Token、页面口令、`cf_web.db`、日志与导出文件。
- 示例域名统一使用 `example.com` 等保留域名，IP 使用 RFC 5737 文档地址（`192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`）。
- 如果误提交了凭据，请立即在 Cloudflare 后台轮换 Token，并清理仓库历史。只删除文件不能消除已经公开的凭据风险。

## 范围

WebUI 后端、前端、遗留引擎模块、启动脚本与验证脚本。
