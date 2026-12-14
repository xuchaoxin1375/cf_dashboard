#Requires -Version 5.1
<#
.SYNOPSIS
  从 scripts 仓库同步 cloudflare_dns_tool.py 到本仓库根目录。

.DESCRIPTION
  本仓库的引擎是 scripts 仓库同名文件的逐字副本。该脚本用于升级时同步，
  不做任何代码改写；同步后请重新运行 tools/verify.ps1 -SkipVisual。
  使用 -Check 只比较源文件与副本的 SHA-256，不写入。

.PARAMETER Source
  scripts 仓库中 cloudflare_dns_tool.py 的完整路径。

.PARAMETER Check
  只比较哈希，不复制。返回码：0=一致，1=有差异，2=路径或文件错误。

.EXAMPLE
  powershell -File tools/sync-engine.ps1 -Source <scripts-repo>/wp/woocommerce/woo_df/pys/cf_api/cloudflare_dns_tool.py

.EXAMPLE
  powershell -File tools/sync-engine.ps1 -Source <scripts-repo>/wp/woocommerce/woo_df/pys/cf_api/cloudflare_dns_tool.py -Check
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true, HelpMessage = 'scripts 仓库中 cloudflare_dns_tool.py 的完整路径')]
  [string]$Source,
  [switch]$Check
)

$ErrorActionPreference = 'Stop'

try {
  $engineSource = (Resolve-Path -LiteralPath $Source -ErrorAction Stop).ProviderPath
}
catch {
  Write-Error "源文件不存在或无法访问: $Source"
  exit 2
}
if (-not (Test-Path -LiteralPath $engineSource -PathType Leaf)) {
  Write-Error "源路径不是文件: $engineSource"
  exit 2
}

$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root 'cloudflare_dns_tool.py'
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
  Write-Error "目标副本不存在: $target"
  exit 2
}

$versionLine = Get-Content -LiteralPath $engineSource -TotalCount 200 -Encoding UTF8 |
  Select-String -Pattern '^VERSION\s*=\s*"([^"]+)"' |
  Select-Object -First 1
$version = if ($versionLine) { $versionLine.Matches[0].Groups[1].Value } else { 'unknown' }

$sourceHash = (Get-FileHash -LiteralPath $engineSource -Algorithm SHA256).Hash
$targetHash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash

if ($Check) {
  if ($sourceHash -eq $targetHash) {
    Write-Host "引擎副本一致（version=$version）"
    exit 0
  }
  Write-Host "引擎副本有差异（源 version=$version）"
  Write-Host "源: $engineSource"
  Write-Host "副本: $target"
  exit 1
}

if ($sourceHash -eq $targetHash) {
  Write-Host "引擎副本已是最新（version=$version），未写入"
  exit 0
}

Copy-Item -LiteralPath $engineSource -Destination $target -Force
$copiedHash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
if ($copiedHash -ne $sourceHash) {
  Write-Error "复制后哈希不一致，请检查磁盘或权限: $target"
  exit 2
}

Write-Host "已同步引擎副本（version=$version）"
Write-Host "源: $engineSource"
Write-Host "目标: $target"
Write-Host '下一步: powershell -File tools/verify.ps1 -SkipVisual'
exit 0
