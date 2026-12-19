$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path (Split-Path -Parent $root) ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Run setup.ps1 first to create the local environment."
}
Set-Location $root
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
