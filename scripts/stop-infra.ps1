$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
docker compose stop postgres redis
if ($LASTEXITCODE -ne 0) { throw "Infrastructure stop failed." }
Write-Host "QualityOps PostgreSQL and Redis stopped. Named volumes were retained."