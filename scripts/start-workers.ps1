param([switch]$GeneralOnly)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
docker compose -f compose.yaml -f compose.stage4.yaml up -d --wait postgres redis qualityshop-db
if ($LASTEXITCODE -ne 0) { throw 'Stage 4 infrastructure could not start.' }
Invoke-Stage3Python @('-m', 'alembic', 'upgrade', 'head')
Invoke-Stage3Python @('-m', 'scripts.init_stage4_shop')
$previousDb = $env:QUALITYSHOP_POSTGRES_DB
$previousCredentials = $env:QUALITYSHOP_FIXTURE_CREDENTIALS
try {
    $env:QUALITYSHOP_POSTGRES_DB = 'qualityshop_stage4'
    $env:QUALITYSHOP_FIXTURE_CREDENTIALS = '.credentials-stage4'
    Invoke-Stage3Python @('-m', 'sample_app.migrate')
    Invoke-Stage3Python @('-m', 'sample_app.seed')
} finally {
    $env:QUALITYSHOP_POSTGRES_DB = $previousDb
    $env:QUALITYSHOP_FIXTURE_CREDENTIALS = $previousCredentials
}
New-Item -ItemType Directory -Path 'artifacts/executions' -Force | Out-Null
$services = @('qualityshop', 'execution-dispatcher', 'execution-worker')
if (-not $GeneralOnly) { $services += 'browser-worker' }
docker compose -f compose.yaml -f compose.stage4.yaml up -d --build @services
if ($LASTEXITCODE -ne 0) { throw 'Stage 4 workers could not start.' }
