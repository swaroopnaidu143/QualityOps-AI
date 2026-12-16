$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "Compose configuration is invalid." }
docker compose up -d postgres redis
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL/Redis startup failed." }
Write-Host "QualityOps PostgreSQL and Redis started."