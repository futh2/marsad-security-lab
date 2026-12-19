$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$statePath = Join-Path $root "output\app-pids.json"
if (-not (Test-Path $statePath)) {
    Write-Host "No saved application processes were found."
    exit 0
}

$state = Get-Content -Raw $statePath | ConvertFrom-Json
foreach ($processId in @($state.api, $state.ui)) {
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($process) {
        Stop-Process -Id $processId
    }
}
Remove-Item -LiteralPath $statePath
Write-Host "Local Security Lab stopped."

