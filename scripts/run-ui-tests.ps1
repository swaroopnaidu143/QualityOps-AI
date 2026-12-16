$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
if (-not (Test-QualityShopHealth)) { & (Join-Path $PSScriptRoot 'start-sample-app.ps1') }
Invoke-Stage3Python @('-m', 'pytest', 'automation\playwright', '-q')
$report = Get-ChildItem -LiteralPath (Join-Path $script:Stage3Root 'reports\ui') -Filter 'ui-*.json' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $report) { throw 'No Chromium execution report was generated.' }
Invoke-Stage3Python @('-m', 'automation.persist_results', $report.FullName)
