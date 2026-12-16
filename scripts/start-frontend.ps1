param(
    [switch]$WithBackend,
    [switch]$Demo
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontend = Join-Path $root 'frontend'
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontendUrl = 'http://127.0.0.1:5174'
$backendUrl = 'http://127.0.0.1:8100'
Set-Location -LiteralPath $root
if ($Demo) { $WithBackend = $true }
$logs = Join-Path $root 'artifacts\logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null

function Get-LocalHttp($Url) {
    try { return Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 }
    catch { return $null }
}

function Test-PortInUse($Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $client.Dispose() }
}

function Wait-LocalHttp($Url, $Marker, $Process) {
    for ($i = 0; $i -lt 30; $i++) {
        $response = Get-LocalHttp $Url
        if ($response -and $response.Content.Contains($Marker)) { return }
        if ($Process.HasExited) { break }
        Start-Sleep -Seconds 1
    }
    throw "Service did not become available at $Url. See the corresponding Stage 5 log in artifacts/logs."
}

$existingBackend = Get-LocalHttp "$backendUrl/openapi.json"
if ($WithBackend) {
    if (-not (Test-Path -LiteralPath $python)) { throw 'The project virtual environment is required.' }
    if (-not $existingBackend) {
        if (Test-PortInUse 8100) { throw 'Port 8100 is in use by another service.' }
        docker compose up -d --wait postgres redis
        if ($LASTEXITCODE) { throw 'Could not start local PostgreSQL and Redis.' }
        & $python -m alembic upgrade head
        if ($LASTEXITCODE) { throw 'QualityOps migrations did not complete.' }
    } elseif (-not $existingBackend.Content.Contains('/api/v1/dashboard/overview')) {
        throw 'Port 8100 already serves an older or unrelated API. Restart the QualityOps backend before continuing.'
    }
    $previous = $env:DEMO_ENABLED
    try {
        if ($Demo) {
            $env:DEMO_ENABLED = 'true'
            & $python -m backend.app.scripts.seed_demo --local-service-owner
            if ($LASTEXITCODE) { throw 'The restricted local demo could not be seeded.' }
        }
        if (-not $existingBackend) {
            $backend = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8100','--no-access-log' -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'stage5-backend.out.log') -RedirectStandardError (Join-Path $logs 'stage5-backend.err.log')
            Wait-LocalHttp "$backendUrl/openapi.json" '/api/v1/dashboard/overview' $backend
        }
    } finally {
        $env:DEMO_ENABLED = $previous
    }
    if ($Demo -and $existingBackend) {
        Write-Host 'Using the existing backend. The running process must have DEMO_ENABLED=true for guest sign-in.'
    }
}

$existingFrontend = Get-LocalHttp $frontendUrl
if ($existingFrontend -and $existingFrontend.Content.Contains('QualityOps AI')) {
    Write-Host "Frontend already running at $frontendUrl"
    exit 0
}
if ($existingFrontend -or (Test-PortInUse 5174)) { throw 'Port 5174 is occupied by another service.' }
if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\.bin\vite.cmd'))) {
    Push-Location -LiteralPath $frontend
    try {
        npm.cmd ci
        if ($LASTEXITCODE) { throw 'Frontend dependency installation failed.' }
    } finally { Pop-Location }
}
$ui = Start-Process -FilePath $env:ComSpec -ArgumentList '/d','/c','npm.cmd run dev' -WorkingDirectory $frontend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'stage5-frontend.out.log') -RedirectStandardError (Join-Path $logs 'stage5-frontend.err.log')
Wait-LocalHttp $frontendUrl 'QualityOps AI' $ui
Write-Host "Frontend: $frontendUrl"
Write-Host "Backend: $backendUrl"
