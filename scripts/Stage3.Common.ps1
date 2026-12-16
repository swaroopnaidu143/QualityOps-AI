$script:Stage3Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script:Stage3Python = Join-Path $script:Stage3Root '.venv\Scripts\python.exe'

function Initialize-Stage3 {
    Set-Location -LiteralPath $script:Stage3Root
    if (-not (Test-Path -LiteralPath $script:Stage3Python -PathType Leaf)) {
        throw 'Project .venv interpreter was not found. Run scripts/setup-stage3.ps1 first.'
    }
}

function Invoke-Stage3Python {
    param([Parameter(Mandatory)][string[]]$Arguments)
    & $script:Stage3Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python command failed with exit code $LASTEXITCODE." }
}

function Test-QualityShopHealth {
    try {
        $status = (& curl.exe --silent --max-time 2 --output NUL --write-out '%{http_code}' 'http://127.0.0.1:8200/health').Trim()
        return $status -eq '200'
    } catch { return $false }
}
