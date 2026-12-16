$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
docker compose -f compose.yaml -f compose.stage4.yaml stop execution-worker browser-worker execution-dispatcher qualityshop
if ($LASTEXITCODE -ne 0) { throw 'Stage 4 worker shutdown failed.' }
