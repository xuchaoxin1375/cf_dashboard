# 贡献指南

## 开发环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r webui/requirements.txt -r webui/requirements-dev.txt
npm ci --prefix webui/v2
```

前端改动后重新构建：

```powershell
npm --prefix webui/v2 run build
```

## 验证

提交前运行：

```powershell
powershell -File tools/verify.ps1
```

无法运行 Playwright 浏览器验收时，至少运行 `tools/verify.ps1 -SkipVisual`，并在说明中注明未执行的项。

## 提交约定

- 提交信息使用 `type: 摘要`，常用类型：`fix`、`feat`、`refactor`、`docs`、`test`、`chore`。
- 一个提交只处理一个完整目的；界面改动请在验收确认后提交。
- 不提交真实配置、凭据、客户数据、导出文件与日志；示例统一使用 `example.com` 等保留域名和 RFC 5737 文档地址。

## 引擎副本

根目录 `cloudflare_dns_tool.py` 是 `scripts` 仓库的逐字副本。不要直接修改本仓库副本；引擎改动先在 `scripts` 仓库完成，再执行：

```powershell
powershell -File tools/sync-engine.ps1 -Source <scripts-repo>/wp/woocommerce/woo_df/pys/cf_api/cloudflare_dns_tool.py
```

同步后重跑本仓库验证。
