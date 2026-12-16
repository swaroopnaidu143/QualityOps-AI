$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('-m', 'automation.defect.demo')
$report = Get-ChildItem -LiteralPath (Join-Path $script:Stage3Root 'reports\regression') -Filter 'defect-demo-*.json' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $report) { throw 'No controlled defect evidence was generated.' }
Invoke-Stage3Python @('-m', 'automation.persist_results', $report.FullName)
