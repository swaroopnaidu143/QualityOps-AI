$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$folder = Join-Path (Get-Location) 'secrets'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$secret = Join-Path $folder 'grafana-admin-password'
if (-not (Test-Path -LiteralPath $secret)) {
    $bytes = New-Object byte[] 32
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($bytes) } finally { $random.Dispose() }
    [IO.File]::WriteAllText($secret, [Convert]::ToBase64String($bytes))
}
$previous = $env:QUALITYOPS_GRAFANA_PASSWORD
try {
    $env:QUALITYOPS_GRAFANA_PASSWORD = [IO.File]::ReadAllText($secret).Trim()
    docker compose -f compose.yaml -f compose.stage4.yaml -f compose.monitoring.yaml --profile monitoring up -d --build monitor-backend prometheus grafana
    if ($LASTEXITCODE) { throw 'Monitoring services could not start.' }
} finally { $env:QUALITYOPS_GRAFANA_PASSWORD = $previous }
Write-Host 'Prometheus: http://127.0.0.1:9091 | Grafana: http://127.0.0.1:3001 (private local credential stored under secrets/)'
