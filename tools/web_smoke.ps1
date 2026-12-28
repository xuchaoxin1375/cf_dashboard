#Requires -Version 5.1
<#
.SYNOPSIS
  WebUI smoke test: start server, check meta/accounts/SPA,
  submit a dry_run job, poll status/logs/failures, stop server.
  Uses a temp dummy config only. No real accounts touched.
  Usage: powershell -File tools/web_smoke.ps1 [-Port 8601]
#>
param([int]$Port = 8601)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$smokeWatch = [System.Diagnostics.Stopwatch]::StartNew()
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  throw '未找到项目环境 .venv：请在仓库根目录执行 uv sync --locked'
}
& $python -c 'import fastapi, uvicorn, multipart, requests' 2>$null
if ($LASTEXITCODE -ne 0) {
  throw 'Python 依赖缺失：请在仓库根目录执行 uv sync --locked'
}
$tmp = Join-Path $env:TEMP 'cf_web_smoke'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$cfg = Join-Path $tmp 'cf_config.json'
[System.IO.File]::WriteAllText($cfg, '{"accounts":{"smoke":{"cf_api_token":"dummy"}}}')

Write-Output ("[smoke] starting server on port " + $Port)
$proc = Start-Process $python -ArgumentList @(
  (Join-Path $root 'start_web_ui.py'), '--port', "$Port", '--config', $cfg
) -WorkingDirectory $root -PassThru -WindowStyle Hidden
try {
  $ok = $false
  for ($i = 0; $i -lt 30; $i++) {
    try {
      $m = Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/meta" -TimeoutSec 3
      if ($m.version) { $ok = $true; break }
    } catch {
      Start-Sleep -Seconds 1
      if (($i + 1) % 5 -eq 0) {
        Write-Output ("[smoke] waiting for server ready elapsed=" + [math]::Round($smokeWatch.Elapsed.TotalSeconds, 2) + "s")
      }
    }
  }
  if (-not $ok) { throw 'server not ready' }
  Write-Output ("[smoke] server ready elapsed=" + [math]::Round($smokeWatch.Elapsed.TotalSeconds, 2) + "s")
  Write-Output ("meta ok version=" + $m.version)

  $a = Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/accounts" -TimeoutSec 5
  if ($a.items.Count -lt 1) { throw 'no accounts' }
  if (($a.items | ConvertTo-Json) -match 'dummy') { throw 'secret not masked' }
  Write-Output 'accounts ok (masked)'

  $wc = New-Object Net.WebClient
  $spaHtml = $wc.DownloadString("http://127.0.0.1:$Port/")
  if (-not $spaHtml -or $spaHtml -notmatch 'root') { throw 'SPA failed' }
  Write-Output 'spa ok'

  $body = @{
    mode = 'update'; accounts = @('smoke'); domains = @('example.com')
    new_content = '1.2.3.4'; record_type = 'auto'; dry_run = $true; speed = 'eco'
  } | ConvertTo-Json
  $job = Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/jobs" -Method Post `
    -ContentType 'application/json' -Body $body -TimeoutSec 10
  Write-Output ("job submitted " + $job.job_id)
  $watch = [System.Diagnostics.Stopwatch]::StartNew()
  $lastStatus = ''
  $st = $null
  while ($watch.Elapsed.TotalSeconds -lt 30) {
    $st = Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/jobs/$($job.job_id)" -TimeoutSec 5
    if ($st.status -ne $lastStatus) {
      $lastStatus = $st.status
      Write-Output ("job status=" + $st.status + " elapsed=" + [math]::Round($watch.Elapsed.TotalSeconds, 2) + "s")
    }
    if ($st.status -in @('done', 'failed', 'cancelled')) { break }
    Start-Sleep -Milliseconds 500
  }
  if ($null -eq $st -or $st.status -notin @('done', 'failed', 'cancelled')) {
    throw ("job not finished within 30s (status=" + $st.status + ")")
  }
  $lg = Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/jobs/$($job.job_id)/logs?limit=5" -TimeoutSec 5
  Write-Output ("job status=" + $st.status + " logs=" + $lg.total + " failures=" + $st.failure_count + " elapsed=" + [math]::Round($watch.Elapsed.TotalSeconds, 2) + "s")
  if ($lg.total -lt 1) { throw 'empty job logs' }
  Write-Output ("[smoke] total elapsed=" + [math]::Round($smokeWatch.Elapsed.TotalSeconds, 2) + "s")
  Write-Output 'SMOKE PASS'
} finally {
  if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
}
