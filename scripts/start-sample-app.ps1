$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Stage3.Common.ps1')
Initialize-Stage3
Invoke-Stage3Python @('-m', 'sample_app.migrate')
Invoke-Stage3Python @('-m', 'sample_app.seed')
if (Test-QualityShopHealth) { Write-Host 'QualityShop is already healthy at http://127.0.0.1:8200'; exit 0 }
$log = Join-Path $script:Stage3Root 'artifacts\logs'
New-Item -ItemType Directory -Force -Path $log | Out-Null
$proc = Start-Process -FilePath $script:Stage3Python -ArgumentList '-m','uvicorn','sample_app.main:app','--host','127.0.0.1','--port','8200','--no-access-log' -WorkingDirectory $script:Stage3Root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $log 'qualityshop.out.log') -RedirectStandardError (Join-Path $log 'qualityshop.err.log') -PassThru
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    if (Test-QualityShopHealth) { Write-Host "QualityShop is healthy at http://127.0.0.1:8200 (PID $($proc.Id))."; exit 0 }
}
throw 'QualityShop failed to become healthy; see artifacts/logs/qualityshop.err.log.'
