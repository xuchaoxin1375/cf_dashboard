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

Ruff 与 Pyright 规则在 [pyproject.toml](pyproject.toml) 统一维护，`tools/verify.ps1` 直接读取该配置；新增检查规则前先验证能拦住真实错误。

## 验证

提交前运行：

```powershell
powershell -File tools/verify.ps1
```

无法运行 Playwright 浏览器验收时，至少运行 `tools/verify.ps1 -SkipVisual`，并在说明中注明未执行的项。项目代理协作入口与改动约束见 [AGENTS.md](AGENTS.md)。

## 提交约定

- 提交信息使用 `type: 摘要`，常用类型：`fix`、`feat`、`refactor`、`docs`、`test`、`chore`。
- 一个提交只处理一个完整目的；界面改动请在验收确认后提交。
- 不提交真实配置、凭据、客户数据、导出文件与日志；示例统一使用 `example.com` 等保留域名和 RFC 5737 文档地址。

## 引擎模块与模块边界

根目录 `cloudflare_dns_tool.py` 是本仓库自有的引擎模块，按当前项目定位持续重构与演进，不以历史同步或“遗留”标签作为保留旧结构的理由。新增能力先更新 [webui/API_CONTRACT.md](webui/API_CONTRACT.md) 与契约测试，再按 [webui/BACKEND.md](webui/BACKEND.md) 的模块职责与扩展步骤实现，经领域网关(如 `webui/backend/zone_batches/`)封装引擎调用，不在路由或存量服务层继续堆逻辑；改动引擎后重跑完整验证。
