$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "pip check failed." }
& $python -m pytest --cov=backend.app --cov-report=term-missing
if ($LASTEXITCODE -ne 0) { throw "Test/coverage verification failed." }
& $python -m ruff check backend
if ($LASTEXITCODE -ne 0) { throw "Ruff lint failed." }
& $python -m ruff format --check backend
if ($LASTEXITCODE -ne 0) { throw "Ruff format check failed." }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw "Docker Compose config validation failed." }
Write-Host "Local verification checks completed."