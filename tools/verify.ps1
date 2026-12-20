#Requires -Version 5.1
<#
.SYNOPSIS
  cf_dashboard 统一验证入口：后端单测/编译/lint、前端构建、API 冒烟与浏览器验收。

.DESCRIPTION
  按步骤输出 PASS/FAIL/SKIP 与汇总 JSON，任一步 FAIL 即返回非零退出码。
  默认执行 L2 全量；-SkipVisual 跳过 Playwright 浏览器验收。
  运行前应已安装 webui/requirements.txt，并在需要浏览器验收时安装
  webui/requirements-dev.txt 与 Chromium。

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
    & python -X utf8 -m unittest `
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
      tests.test_jobs_runner `
      tests.test_cf_engine
  }

  # Python 语法编译
  Invoke-Step 'backend-compile' {
    & python -m compileall -q start_web_ui.py cf_engine webui/backend tests
  }

  # Ruff（规则在 pyproject.toml；缺失则 SKIP 并给出安装指引）
  if (Get-Command ruff -ErrorAction SilentlyContinue) {
    Invoke-Step 'backend-ruff' {
      & ruff check cf_engine webui/backend tests start_web_ui.py
    }
  }
  else {
    Add-Step 'backend-ruff' 'SKIP' '未安装：pip install -r webui/requirements-dev.txt'
  }

  # Pyright（检查范围在 pyproject.toml；缺失则 SKIP）
  if (Get-Command pyright -ErrorAction SilentlyContinue) {
    Invoke-Step 'backend-pyright' { & pyright }
  }
  else {
    Add-Step 'backend-pyright' 'SKIP' '未安装 pyright'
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
      & python -X utf8 (Join-Path $root 'webui/frontend/tests/browser_accept.py')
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
