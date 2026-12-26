#Requires -Version 5.1
<#
.SYNOPSIS
  cf_dashboard 统一验证入口：后端单测/编译/lint、前端构建、API 冒烟、真实实例门禁与浏览器验收。

.DESCRIPTION
  按步骤输出 PASS/FAIL/SKIP 与汇总 JSON，任一步 FAIL 即返回非零退出码。
  默认执行 L2 全量；-SkipVisual 跳过 Playwright 浏览器验收。
  后端单测自动发现 tests/test_*.py；live-service 步骤只读检查本机常驻 WebUI：
  发现运行实例但后端过期、未就绪或 OpenAPI 与当前代码不一致时 FAIL；未发现运行实例时 SKIP。
  运行前应已执行 uv sync --locked；需要浏览器验收时还要安装
  Playwright Chromium（uv run --locked playwright install chromium）。

.PARAMETER Level
  验收级别标签，仅写入汇总与输出，不改变步骤集合。默认 L2。

.PARAMETER SkipVisual
  跳过 Playwright 浏览器验收；其余步骤照常执行。

.PARAMETER VisualSuites
  只运行指定浏览器验收组（传给 browser_accept.py --only），如 export 或 settings,export。

.PARAMETER NoShots
  浏览器验收跳过分段截图（传给 browser_accept.py --no-shots）。

.PARAMETER LivePort
  常驻 WebUI 检查端口，默认 8600。只读检查，不重启或修改服务。

.EXAMPLE
  powershell -File tools/verify.ps1 -SkipVisual

.EXAMPLE
  powershell -File tools/verify.ps1 -VisualSuites export -NoShots

.EXAMPLE
  powershell -File tools/verify.ps1

.EXAMPLE
  powershell -File tools/verify.ps1 -LivePort 8600
#>
[CmdletBinding()]
param(
  [string]$Level = 'L2',
  [switch]$SkipVisual,
  [string]$VisualSuites = '',
  [switch]$NoShots,
  [int]$LivePort = 8600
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

function Get-CompactOutput {
  param([string]$Text, [int]$Last = 3)
  $lines = @($Text -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last $Last)
  return ($lines -join ' | ')
}

function Invoke-LiveServiceCheck {
  param([int]$Port)
  $statusScript = Join-Path $root 'serve-webui.ps1'
  $statusOut = & powershell -NoProfile -ExecutionPolicy Bypass -File $statusScript -Status -RequireFresh -Port $Port 2>&1 | Out-String
  $statusCode = $LASTEXITCODE
  if ($statusCode -eq 3) {
    Add-Step 'live-service' 'SKIP' ("端口 $Port 未发现运行中的 WebUI")
    return
  }
  if ($statusCode -ne 0) {
    Add-Step 'live-service' 'FAIL' ("status exit=$statusCode " + (Get-CompactOutput $statusOut 5))
    return
  }
  $routeScript = Join-Path $here 'live_route_check.py'
  $routeOut = & uv run --locked python -X utf8 $routeScript --port $Port 2>&1 | Out-String
  $routeCode = $LASTEXITCODE
  if ($routeCode -eq 0) {
    Add-Step 'live-service' 'PASS' ("端口 $Port 最新；" + (Get-CompactOutput $routeOut 2))
  }
  else {
    Add-Step 'live-service' 'FAIL' ("route exit=$routeCode " + (Get-CompactOutput $routeOut 4))
  }
}

Push-Location $root
try {
  # 后端契约与回归测试：自动发现 tests/test_*.py，避免新增测试漏出门禁
  Invoke-Step 'backend-unittest' {
    & uv run --locked python -X utf8 -m unittest discover -s tests -t . -p 'test_*.py'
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

  # 常驻实例门禁：运行实例必须已加载最新后端且 OpenAPI 与当前代码一致；未运行时跳过
  Invoke-LiveServiceCheck -Port $LivePort

  # 浏览器验收
  if ($SkipVisual) {
    Add-Step 'visual-accept' 'SKIP' '用户显式 -SkipVisual'
  }
  else {
    Invoke-Step 'visual-accept' {
      $visualArgs = @('-X', 'utf8', (Join-Path $root 'webui/frontend/tests/browser_accept.py'))
      if ($VisualSuites) { $visualArgs += @('--only', $VisualSuites) }
      if ($NoShots) { $visualArgs += '--no-shots' }
      & uv run --locked python @visualArgs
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
