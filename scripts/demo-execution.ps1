param([switch]$Full)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
& (Join-Path $PSScriptRoot 'start-workers.ps1') -GeneralOnly:(-not $Full)
$argsForDemo = @('-m', 'scripts.demo_stage4')
if ($Full) { $argsForDemo += '--full' }
Invoke-Stage3Python $argsForDemo
