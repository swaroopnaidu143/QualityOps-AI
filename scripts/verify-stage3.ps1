$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('-m', 'pip', 'check')
Invoke-Stage3Python @('-m', 'ruff', 'check', 'backend', 'automation', 'sample_app')
Invoke-Stage3Python @('-m', 'ruff', 'format', '--check', 'backend', 'automation', 'sample_app')
Invoke-Stage3Python @('-m', 'alembic', 'check')
Invoke-Stage3Python @('-m', 'pytest', 'backend\tests', '-q', '--cov=backend.app', '--cov-report=term-missing')
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose configuration is invalid.' }
& (Join-Path $PSScriptRoot 'start-sample-app.ps1')
& (Join-Path $PSScriptRoot 'run-regression.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Stage 3 regression verification failed.' }
Invoke-Stage3Python @('-m', 'scripts.verify_retail_ingest')
Write-Host 'Stage 3 verification completed. Full dataset ingestion is separate: scripts/import-retail-data.ps1 -FullDataset.'
