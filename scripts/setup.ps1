$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Project virtual environment interpreter not found: $python" }
$code = @'
from pathlib import Path
import secrets
root=Path.cwd()
env=root/".env"
lines=env.read_text(encoding="utf-8-sig").splitlines() if env.exists() else (root/".env.example").read_text(encoding="utf-8-sig").splitlines()
values={}
for line in lines:
    item=line.strip()
    if item and not item.startswith("#") and "=" in item:
        key,value=item.split("=",1); values[key.strip()]=value.strip()
for key in ("POSTGRES_PASSWORD","REDIS_PASSWORD","JWT_SECRET_KEY"):
    value=values.get(key,"")
    if not value or value.startswith("replace-with-"):
        values[key]=secrets.token_urlsafe(48)
result=[]; seen=set()
for line in lines:
    item=line.strip()
    if item and not item.startswith("#") and "=" in item:
        key=item.split("=",1)[0].strip()
        if key in values:
            if key in seen: continue
            result.append(f"{key}={values[key]}"); seen.add(key); continue
    result.append(line)
for key,value in values.items():
    if key not in seen: result.append(f"{key}={value}")
env.write_text("\n".join(result).rstrip()+"\n",encoding="utf-8")
'@
$code | & $python -
if ($LASTEXITCODE -ne 0) { throw "Secret initialization failed." }
& $python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
Write-Host "Setup complete. Local credentials remain in ignored .env."