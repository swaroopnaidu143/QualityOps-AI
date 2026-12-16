$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('scripts\configure_qualityshop.py')
Invoke-Stage3Python @('-m', 'pip', 'install', '-r', 'requirements-dev.txt')
Invoke-Stage3Python @('-m', 'pip', 'check')
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose configuration is invalid.' }
docker compose up -d qualityshop-db
if ($LASTEXITCODE -ne 0) { throw 'QualityShop PostgreSQL did not start.' }
Invoke-Stage3Python @('-m', 'sample_app.migrate')
Invoke-Stage3Python @('-m', 'sample_app.seed')
Invoke-Stage3Python @('-m', 'playwright', 'install', 'chromium')
Write-Host 'Stage 3 dependencies and isolated QualityShop database are ready.'
