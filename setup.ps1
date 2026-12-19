$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
& ".venv\Scripts\python.exe" -m playwright install chromium --no-shell
Push-Location "frontend"
try {
    npm install
} finally {
    Pop-Location
}
Write-Host "Application dependencies are ready. No WSL/Kali tool was installed."
