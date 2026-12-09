# One-time setup for a fresh clone (Windows).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$py = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $py)) {
    Write-Host 'Creating Python venv in backend\.venv ...'
    python -m venv (Join-Path $backend '.venv')
}

Write-Host 'Installing Python packages ...'
& $py -m pip install --upgrade pip
& $py -m pip install -r (Join-Path $backend 'requirements.txt')

Write-Host 'Downloading spaCy model en_core_web_sm ...'
& $py -m spacy download en_core_web_sm

$envFile = Join-Path $backend '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root '.env.example') $envFile
    Write-Host 'Created backend\.env from .env.example - add your GEMINI_API_KEY there.'
}

Write-Host 'Installing frontend packages ...'
Push-Location $frontend
npm install
Pop-Location

Write-Host 'Setup complete. Start with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1' -ForegroundColor Green
