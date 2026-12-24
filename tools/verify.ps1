#Requires -Version 5.1
<#
.SYNOPSIS
  cf_dashboard 统一验证入口：后端单测/编译/lint、前端构建、API 冒烟与浏览器验收。

.DESCRIPTION
  按步骤输出 PASS/FAIL/SKIP 与汇总 JSON，任一步 FAIL 即返回非零退出码。
  默认执行 L2 全量；-SkipVisual 跳过 Playwright 浏览器验收。
  运行前应已执行 uv sync --locked；需要浏览器验收时还要安装
  Playwright Chromium（uv run --locked playwright install chromium）。

.PARAMETER Level
  验收级别标签，仅写入汇总与输出，不改变步骤集合。默认 L2。

.PARAMETER SkipVisual
  跳过 Playwright 浏览器验收；其余步骤照常执行。

.EXAMPLE
  powershell -File tools/verify.ps1 -SkipVisual

.EXAMPLE
  powershell -File tools/verify.ps1
#>
[CmdletBinding()]
param(
  [string]$Level = 'L2',
  [switch]$SkipVisual
)

$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
$root = Split-Path -Parent $here
$steps = New-Object System.Collections.ArrayList

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Output '未找到 uv：请先安装 uv，并在仓库根目录执行 uv sync --locked'
  exit 2
}

function Add-Step {
  param([string]$Name, [string]$Status, [string]$Detail)
  [void]$steps.Add([pscustomobject]@{ name = $Name; status = $Status; detail = $Detail })
  Write-Output ("[{0}] {1} {2}" -f $Status, $Name, $Detail)
}

function Invoke-Step {
  param([string]$Name, [scriptblock]$Action)
  try {
    $out = & $Action 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0) {
      Add-Step $Name 'PASS' 'exit=0'
    }
    else {
      Add-Step $Name 'FAIL' ("exit=" + $LASTEXITCODE + " " + ($out | Select-Object -Last 5))
    }
  }
  catch {
    Add-Step $Name 'FAIL' $_.Exception.Message
  }
}

Push-Location $root
try {
  # 后端契约与回归测试
  Invoke-Step 'backend-unittest' {
    & uv run --locked python -X utf8 -m unittest `
      tests.test_webui `
      tests.test_webui_extra `
      tests.test_webui_auth `
      tests.test_db_migrate `
      tests.test_records_api `
      tests.test_find_scan `
      tests.test_log_events `
      tests.test_webui_api_paths `
      tests.test_webui_email_routing `
      tests.test_webui_proxy `
      tests.test_zones_api `
      tests.test_zone_batch_tasks `
      tests.test_zone_removal_tasks `
      tests.test_jobs_runner `
      tests.test_cf_engine
  }

  # Python 语法编译
  Invoke-Step 'backend-compile' {
    & uv run --locked python -m compileall -q start_web_ui.py cf_engine webui/backend tests
  }

  # Ruff（规则在 pyproject.toml）
  Invoke-Step 'backend-ruff' {
    & uv run --locked ruff check cf_engine webui/backend tests start_web_ui.py
  }

  # Pyright（检查范围在 pyproject.toml）
  Invoke-Step 'backend-pyright' {
    & uv run --locked pyright
  }

  # 前端构建
  Invoke-Step 'frontend-build' { & npm --prefix webui/frontend run build }

  # API 冒烟：临时假配置，不访问真实 Cloudflare 账号
  Invoke-Step 'api-smoke' {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'web_smoke.ps1') -Port 8601
  }

  # 浏览器验收
  if ($SkipVisual) {
    Add-Step 'visual-accept' 'SKIP' '用户显式 -SkipVisual'
  }
  else {
    Invoke-Step 'visual-accept' {
      & uv run --locked python -X utf8 (Join-Path $root 'webui/frontend/tests/browser_accept.py')
    }
  }

  # 空白错误：只检查任务跟踪路径，CRLF 差异按仓库治理豁免
  $isGitWorkTree = $false
  try {
    $isGitWorkTree = ((& git rev-parse --is-inside-work-tree 2>$null) -join '') -eq 'true'
  }
  catch {
    $isGitWorkTree = $false
  }
  if (-not $isGitWorkTree) {
    Add-Step 'whitespace-tracked' 'SKIP' '当前目录不是 Git 工作区'
  }
  else {
    Invoke-Step 'whitespace-tracked' {
      & git -c core.whitespace=cr-at-eol diff --check -- `
        cf_engine start_web_ui.py serve-webui.ps1 tests webui tools
    }
  }
}
finally {
  Pop-Location
}

$failed = @($steps | Where-Object { $_.status -eq 'FAIL' }).Count
$summary = [pscustomobject]@{
  level   = $Level
  total   = $steps.Count
  failed  = $failed
  steps   = $steps
  result  = if ($failed -eq 0) { 'VERIFY PASS' } else { 'VERIFY FAIL' }
}
$summary | ConvertTo-Json -Depth 4
exit $failed
