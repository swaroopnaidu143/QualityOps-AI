$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('-m', 'pip', 'check')
Invoke-Stage3Python @('-m', 'ruff', 'check', 'backend', 'automation', 'sample_app', 'scripts/demo_stage4.py')
Invoke-Stage3Python @('-m', 'ruff', 'format', '--check', 'backend', 'automation', 'sample_app', 'scripts/demo_stage4.py')
docker compose -f compose.yaml -f compose.stage4.yaml config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Stage 4 Compose configuration is invalid.' }
Invoke-Stage3Python @('-m', 'alembic', 'upgrade', 'head')
Invoke-Stage3Python @('-m', 'alembic', 'check')
$previous = $env:POSTGRES_DB
try {
    $env:POSTGRES_DB = 'qualityops_test'
    Invoke-Stage3Python @('-m', 'alembic', 'upgrade', 'head')
} finally { $env:POSTGRES_DB = $previous }
Invoke-Stage3Python @('-m', 'pytest', 'backend/tests', '-q', '--cov=backend.app', '--cov-report=term')
& (Join-Path $PSScriptRoot 'demo-execution.ps1') -Full
