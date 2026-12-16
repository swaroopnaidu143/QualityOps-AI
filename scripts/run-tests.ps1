$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $python -m pytest
if ($LASTEXITCODE -ne 0) { throw "Pytest failed." }
& $python -m pytest --cov=backend.app --cov-report=term-missing
if ($LASTEXITCODE -ne 0) { throw "Coverage run failed." }