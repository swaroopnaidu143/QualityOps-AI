$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Project virtual environment interpreter not found." }
& $python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
& $python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8100
if ($LASTEXITCODE -ne 0) { throw "Backend exited with an error." }