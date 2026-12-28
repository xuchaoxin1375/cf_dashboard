#Requires -Version 5.1
<#
.SYNOPSIS
  cf_dashboard 统一验证入口：后端单测/编译/lint、前端构建、API 冒烟、真实实例门禁与浏览器验收。

.DESCRIPTION
  按依赖并行执行验证步骤（默认最多 4 个步骤同时运行，-Jobs 可调整），
  实时输出带步骤前缀的子进程日志、步骤开始行 [RUN]；无输出超过 10 秒时输出
  [alive] 心跳与进行中步骤耗时。结束时输出 PASS/FAIL/SKIP、每步耗时、可读的
  最慢步骤摘要 [summary] 与汇总 JSON（含 elapsed_s），任一步 FAIL 即返回非零退出码。
  默认执行 L2 全量；-SkipVisual 跳过 Playwright 浏览器验收。
  frontend-build 完成后才运行 api-smoke、live-service 与 visual-accept。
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
  兼容保留：浏览器验收跳过分段截图（默认已跳过）；与 -Shots 同时使用时以 -NoShots 为准。

.PARAMETER Shots
  浏览器验收采集分段截图（默认跳过，仅做功能回归）；需要视觉证据时使用。

.PARAMETER LivePort
  常驻 WebUI 检查端口，默认 8600。只读检查，不重启或修改服务。

.PARAMETER Jobs
  同时执行的验证步骤数；0=自动（按 CPU 上限 4），1=串行；默认 0。

.EXAMPLE
  powershell -File tools/verify.ps1 -SkipVisual

.EXAMPLE
  powershell -File tools/verify.ps1 -SkipVisual -Jobs 1

.EXAMPLE
  powershell -File tools/verify.ps1 -VisualSuites export

.EXAMPLE
  powershell -File tools/verify.ps1 -VisualSuites export -Shots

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
  [switch]$Shots,
  [int]$LivePort = 8600,
  [int]$Jobs = 0
)

$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
$root = Split-Path -Parent $here
$totalWatch = [System.Diagnostics.Stopwatch]::StartNew()

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Output '未找到 uv：请先安装 uv，并在仓库根目录执行 uv sync --locked'
  exit 2
}
if ($Jobs -lt 0) {
  Write-Output '-Jobs 必须 >= 0'
  exit 2
}
if ($Jobs -eq 0) {
  $Jobs = [math]::Min(4, [math]::Max(1, [math]::Floor([Environment]::ProcessorCount / 2)))
}

$stepOrder = @(
  'backend-unittest',
  'backend-compile',
  'backend-ruff',
  'backend-pyright',
  'frontend-build',
  'api-smoke',
  'live-service',
  'visual-accept',
  'whitespace-tracked'
)

function New-StepResult {
  param([string]$Name, [string]$Status, [string]$Detail, [double]$Elapsed = 0)
  [pscustomobject]@{
    name      = $Name
    status    = $Status
    detail    = $Detail
    elapsed_s = [math]::Round($Elapsed, 2)
  }
}

function Write-VerifyLine {
  param([string]$Text)
  Write-Output $Text
  $script:VerifyLastOutputAt = $totalWatch.Elapsed.TotalSeconds
}

function Write-StepResult {
  param($Result)
  Write-VerifyLine ("[{0}] {1} {2} ({3:N2}s)" -f $Result.status, $Result.name, $Result.detail, $Result.elapsed_s)
}

function New-StepWrapper {
  param([string]$ActionText)
  $header = @'
$ErrorActionPreference = 'Continue'
$script:VerifyStatusOverride = $null
$script:VerifyDetailOverride = $null
$global:LASTEXITCODE = 0
try {
  Set-Location -LiteralPath $root
  & {
'@
  $footer = @'
  } 2>&1 | ForEach-Object { Write-Output ([string]$_) }
} catch {
  Write-Output ($_.Exception.Message)
  $global:LASTEXITCODE = 1
}
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 0 }
[pscustomobject]@{
  __verifyStepResult = $true
  name = $StepName
  code = [int]$code
  status = $script:VerifyStatusOverride
  detail = $script:VerifyDetailOverride
}
'@
  return $header + "`n" + $ActionText + "`n" + $footer
}

function Start-VerifyStep {
  param($Def, [hashtable]$Variables)
  $runspace = [runspacefactory]::CreateRunspace()
  $runspace.Open()
  foreach ($key in $Variables.Keys) {
    $runspace.SessionStateProxy.SetVariable($key, $Variables[$key])
  }
  $runspace.SessionStateProxy.SetVariable('StepName', $Def.name)
  $ps = [powershell]::Create()
  $ps.Runspace = $runspace
  [void]$ps.AddScript((New-StepWrapper $Def.action.ToString()))
  $outputCollection = New-Object 'System.Management.Automation.PSDataCollection[object]'
  $inputCollection = New-Object 'System.Management.Automation.PSDataCollection[object]'
  $async = $ps.BeginInvoke($inputCollection, $outputCollection)
  return [pscustomobject]@{
    def       = $Def
    name      = $Def.name
    runspace  = $runspace
    ps        = $ps
    async     = $async
    output    = $outputCollection
    readIndex = 0
    lines     = New-Object 'System.Collections.Generic.List[string]'
    result    = $null
    endError  = $null
    started   = [System.Diagnostics.Stopwatch]::StartNew()
  }
}

function Read-StepOutput {
  param($Step)
  $out = $Step.output
  while ($Step.readIndex -lt $out.Count) {
    $item = $out[$Step.readIndex]
    $Step.readIndex++
    if ($null -ne $item -and $null -ne $item.PSObject.Properties['__verifyStepResult']) {
      $Step.result = $item
      continue
    }
    $line = [string]$item
    $Step.lines.Add($line)
    Write-Host ("[{0}] {1}" -f $Step.name, $line)
    $script:VerifyLastOutputAt = $totalWatch.Elapsed.TotalSeconds
  }
}

function Complete-VerifyStep {
  param($Step)
  Read-StepOutput $Step
  $code = 1
  $statusOverride = ''
  $detailOverride = ''
  $endError = $Step.endError
  try {
    $Step.ps.EndInvoke($Step.async) | Out-Null
  }
  catch {
    $endError = $_.Exception.Message
  }
  Read-StepOutput $Step
  if ($null -ne $Step.result) {
    $code = [int]$Step.result.code
    if ($Step.result.status) { $statusOverride = [string]$Step.result.status }
    if ($Step.result.detail) { $detailOverride = [string]$Step.result.detail }
  }
  else {
    $errorText = @($Step.ps.Streams.Error | ForEach-Object { [string]$_ }) -join ' | '
    if ($errorText -or $endError) {
      $endError = (@($endError, $errorText) | Where-Object { $_ }) -join ' | '
    }
  }
  $Step.started.Stop()
  $elapsed = $Step.started.Elapsed.TotalSeconds
  try { $Step.ps.Dispose() } catch { }
  try { $Step.runspace.Close() } catch { }
  try { $Step.runspace.Dispose() } catch { }

  if ($statusOverride) {
    $status = $statusOverride
    $detail = $detailOverride
    if (-not $detail) { $detail = "exit=$code" }
  }
  elseif ($code -eq 0) {
    $status = 'PASS'
    $detail = 'exit=0'
  }
  else {
    $status = 'FAIL'
    $tail = @($Step.lines | Where-Object { $_.Trim() } | Select-Object -Last 5) -join ' | '
    if ($endError) { $tail = (@($tail, $endError) | Where-Object { $_.Trim() }) -join ' | ' }
    $detail = ("exit=" + $code + " " + $tail).TrimEnd()
  }
  return New-StepResult $Step.name $status $detail $elapsed
}

$stepDefinitions = @(
  [pscustomobject]@{
    name         = 'backend-unittest'
    dependencies = @()
    priority     = 3
    action       = {
      & uv run --locked python -X utf8 (Join-Path $here 'run_backend_tests.py')
    }
  },
  [pscustomobject]@{
    name         = 'backend-compile'
    dependencies = @()
    priority     = 6
    action       = {
      & uv run --locked python -m compileall -q start_web_ui.py cf_engine webui/backend tests
    }
  },
  [pscustomobject]@{
    name         = 'backend-ruff'
    dependencies = @()
    priority     = 7
    action       = {
      & uv run --locked ruff check cf_engine webui/backend tests start_web_ui.py
    }
  },
  [pscustomobject]@{
    name         = 'backend-pyright'
    dependencies = @()
    priority     = 4
    action       = {
      & uv run --locked pyright
    }
  },
  [pscustomobject]@{
    name         = 'frontend-build'
    dependencies = @()
    priority     = 1
    action       = {
      & npm --prefix webui/frontend run build
    }
  },
  [pscustomobject]@{
    name         = 'api-smoke'
    dependencies = @('frontend-build')
    priority     = 5
    action       = {
      & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'web_smoke.ps1') -Port 8601
    }
  },
  [pscustomobject]@{
    name         = 'live-service'
    dependencies = @('frontend-build')
    priority     = 8
    action       = {
      function Get-CompactLines {
        param([string]$Text, [int]$Last = 3)
        $lines = @($Text -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last $Last)
        return ($lines -join ' | ')
      }
      $statusScript = Join-Path $root 'serve-webui.ps1'
      $statusOut = & powershell -NoProfile -ExecutionPolicy Bypass -File $statusScript -Status -RequireFresh -Port $LivePort 2>&1 | Out-String
      $statusCode = $LASTEXITCODE
      if ($statusCode -eq 3) {
        $script:VerifyStatusOverride = 'SKIP'
        $script:VerifyDetailOverride = "端口 $LivePort 未发现运行中的 WebUI"
        $global:LASTEXITCODE = 0
        return
      }
      if ($statusCode -ne 0) {
        $compact = Get-CompactLines $statusOut 5
        $script:VerifyStatusOverride = 'FAIL'
        $script:VerifyDetailOverride = "status exit=$statusCode $compact"
        $global:LASTEXITCODE = 1
        return
      }
      $routeScript = Join-Path $here 'live_route_check.py'
      $routeOut = & uv run --locked python -X utf8 $routeScript --port $LivePort 2>&1 | Out-String
      $routeCode = $LASTEXITCODE
      if ($routeCode -eq 0) {
        $script:VerifyStatusOverride = 'PASS'
        $script:VerifyDetailOverride = "端口 $LivePort 最新；" + (Get-CompactLines $routeOut 2)
        $global:LASTEXITCODE = 0
      }
      else {
        $script:VerifyStatusOverride = 'FAIL'
        $script:VerifyDetailOverride = "route exit=$routeCode " + (Get-CompactLines $routeOut 4)
        $global:LASTEXITCODE = 1
      }
    }
  },
  [pscustomobject]@{
    name         = 'visual-accept'
    dependencies = @('frontend-build')
    priority     = 2
    action       = {
      $visualArgs = @('-X', 'utf8', (Join-Path $root 'webui/frontend/tests/browser_accept.py'))
      if ($VisualSuites) { $visualArgs += @('--only', $VisualSuites) }
      if (-not $Shots -or $NoShots) { $visualArgs += '--no-shots' }
      & uv run --locked python @visualArgs
    }
  },
  [pscustomobject]@{
    name         = 'whitespace-tracked'
    dependencies = @()
    priority     = 9
    action       = {
      & git -c core.whitespace=cr-at-eol diff --check -- `
        cf_engine start_web_ui.py serve-webui.ps1 tests webui tools
    }
  }
)

$runspaceVariables = @{
  root         = $root
  here         = $here
  VisualSuites = $VisualSuites
  Shots        = [bool]$Shots
  NoShots      = [bool]$NoShots
  SkipVisual   = [bool]$SkipVisual
  LivePort     = $LivePort
}

$results = @{}
$pending = @($stepDefinitions)
$active = New-Object System.Collections.ArrayList
$heartbeatSeconds = 10.0
$script:VerifyLastOutputAt = $totalWatch.Elapsed.TotalSeconds

Push-Location $root
try {
  if ($SkipVisual) {
    $skipResult = New-StepResult 'visual-accept' 'SKIP' '用户显式 -SkipVisual'
    $results['visual-accept'] = $skipResult
    $pending = @($pending | Where-Object { $_.name -ne 'visual-accept' })
    Write-StepResult $skipResult
  }

  $isGitWorkTree = $false
  try {
    $isGitWorkTree = ((& git rev-parse --is-inside-work-tree 2>$null) -join '') -eq 'true'
  }
  catch {
    $isGitWorkTree = $false
  }
  if (-not $isGitWorkTree) {
    $skipWs = New-StepResult 'whitespace-tracked' 'SKIP' '当前目录不是 Git 工作区'
    $results['whitespace-tracked'] = $skipWs
    $pending = @($pending | Where-Object { $_.name -ne 'whitespace-tracked' })
    Write-StepResult $skipWs
  }

  while ($pending.Count -gt 0 -or $active.Count -gt 0) {
    $startedAny = $false
    do {
      $startedAny = $false
      if ($active.Count -lt $Jobs) {
        $ready = @($pending | Where-Object {
            $def = $_
            $readyNow = $true
            foreach ($dep in $def.dependencies) {
              if (-not $results.ContainsKey($dep)) { $readyNow = $false; break }
            }
            $readyNow
          } | Sort-Object -Property priority)
        if ($ready.Count -gt 0) {
          $def = $ready[0]
          $pending = @($pending | Where-Object { $_.name -ne $def.name })
          $step = Start-VerifyStep $def $runspaceVariables
          Write-VerifyLine ("[RUN] {0}" -f $def.name)
          [void]$active.Add($step)
          $startedAny = $true
        }
      }
    } while ($startedAny -and $active.Count -lt $Jobs)

    foreach ($step in @($active)) {
      Read-StepOutput $step
      if (-not $step.async.IsCompleted) { continue }
      $result = Complete-VerifyStep $step
      [void]$active.Remove($step)
      $results[$result.name] = $result
      Write-StepResult $result
    }
    if ($active.Count -gt 0 -and ($totalWatch.Elapsed.TotalSeconds - $script:VerifyLastOutputAt) -ge $heartbeatSeconds) {
      $activeParts = @($active | ForEach-Object {
          "{0} {1:N1}s" -f $_.name, $_.started.Elapsed.TotalSeconds
        })
      Write-VerifyLine ("[alive] {0:N1}s active: {1}" -f $totalWatch.Elapsed.TotalSeconds, ($activeParts -join ', '))
    }
    if ($active.Count -gt 0) { Start-Sleep -Milliseconds 50 }
  }
}
finally {
  foreach ($step in @($active)) {
    try { $step.ps.Stop() } catch { }
    try { $step.ps.Dispose() } catch { }
    try { $step.runspace.Close() } catch { }
    try { $step.runspace.Dispose() } catch { }
  }
  Pop-Location
}

$totalWatch.Stop()
$steps = New-Object System.Collections.ArrayList
foreach ($name in $stepOrder) {
  if ($results.ContainsKey($name)) {
    [void]$steps.Add($results[$name])
  }
}
$failed = @($steps | Where-Object { $_.status -eq 'FAIL' }).Count
$summary = [pscustomobject]@{
  level     = $Level
  total     = $steps.Count
  failed    = $failed
  elapsed_s = [math]::Round($totalWatch.Elapsed.TotalSeconds, 2)
  steps     = $steps
  result    = if ($failed -eq 0) { 'VERIFY PASS' } else { 'VERIFY FAIL' }
}
$slowest = @($steps | Where-Object { $_.status -ne 'SKIP' } | Sort-Object -Property elapsed_s -Descending | Select-Object -First 5)
$slowestText = ($slowest | ForEach-Object { "{0}={1:N2}s" -f $_.name, $_.elapsed_s }) -join ', '
Write-Output ("[summary] total={0:N2}s result={1} steps={2} failed={3} slowest: {4}" -f $summary.elapsed_s, $summary.result, $summary.total, $summary.failed, $slowestText)
$summary | ConvertTo-Json -Depth 4
exit $failed
