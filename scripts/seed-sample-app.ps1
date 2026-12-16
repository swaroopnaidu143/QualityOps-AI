$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('-m', 'sample_app.migrate')
Invoke-Stage3Python @('-m', 'sample_app.seed')
