$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$vite = Join-Path $root "frontend\node_modules\vite\bin\vite.js"
$node = (Get-Command node -ErrorAction Stop).Source

if (-not (Test-Path $python) -or -not (Test-Path $vite)) {
    throw "Run setup.ps1 first."
}

foreach ($port in 8787, 5300) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Stop the existing instance first."
    }
}

$output = Join-Path $root "output"
New-Item -ItemType Directory -Force -Path $output | Out-Null
$api = Start-Process -FilePath $python -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787") -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -RedirectStandardOutput (Join-Path $output "api.out.log") -RedirectStandardError (Join-Path $output "api.err.log") -PassThru
$ui = Start-Process -FilePath $node -ArgumentList @($vite, "--host", "127.0.0.1", "--port", "5300") -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden -RedirectStandardOutput (Join-Path $output "ui.out.log") -RedirectStandardError (Join-Path $output "ui.err.log") -PassThru

Start-Sleep -Seconds 2
$apiOwner = (Get-NetTCPConnection -State Listen -LocalPort 8787 -ErrorAction Stop).OwningProcess
$uiOwner = (Get-NetTCPConnection -State Listen -LocalPort 5300 -ErrorAction Stop).OwningProcess
@{ api = $apiOwner; ui = $uiOwner } | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $output "app-pids.json")
Start-Process "http://127.0.0.1:5300"
Write-Host "Local Security Lab is running at http://127.0.0.1:5300"
