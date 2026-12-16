$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
& (Join-Path $PSScriptRoot 'start-workers.ps1') -GeneralOnly
Invoke-Stage3Python @('-m','scripts.verify_performance_release')
