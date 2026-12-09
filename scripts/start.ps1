# Starts the PromptGate backend and frontend in two separate PowerShell windows,
# then opens the app in your browser.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'

if (-not (Test-Path (Join-Path $backend '.venv\Scripts\python.exe'))) {
    Write-Host 'Python venv not found. Run scripts\setup.ps1 first.' -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host 'node_modules not found. Run scripts\setup.ps1 first.' -ForegroundColor Red
    exit 1
}

Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
    '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle = 'PromptGate backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
)

Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
    '-NoExit', '-Command',
    "`$host.UI.RawUI.WindowTitle = 'PromptGate frontend'; npm run dev"
)

Write-Host 'Waiting for servers to start...'
Start-Sleep -Seconds 5
Start-Process 'http://localhost:5173'
Write-Host 'Backend:  http://localhost:8000/health'
Write-Host 'Frontend: http://localhost:5173'
