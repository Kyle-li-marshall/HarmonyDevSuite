# 在 confidence 目录下调用 Node CLI（需 Node.js >= 18）
# 用法: .\run_score.ps1 -InputJson <batch.json> -OutputJson <ranked.json>
param(
    [Parameter(Mandatory = $true)]
    [string] $InputJson,
    [Parameter(Mandatory = $true)]
    [string] $OutputJson
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
Set-Location $here
node "$here\bin\cli.mjs" score -i $InputJson -o $OutputJson
