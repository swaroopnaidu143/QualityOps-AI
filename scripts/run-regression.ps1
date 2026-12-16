$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
& (Join-Path $PSScriptRoot 'run-api-tests.ps1')
if ($LASTEXITCODE -ne 0) { throw 'API regression failed.' }
& (Join-Path $PSScriptRoot 'run-ui-tests.ps1')
if ($LASTEXITCODE -ne 0) { throw 'UI regression failed.' }
& (Join-Path $PSScriptRoot 'run-data-quality.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Data-quality run failed.' }
& (Join-Path $PSScriptRoot 'demo-defect.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Controlled defect demo failed.' }
Write-Host 'QualityShop API, UI, database checks and controlled defect demo completed.'
