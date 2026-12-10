# Starts PromptGate: backend and frontend in two separate windows, waits until both answer,
# prints a status summary and opens http://localhost:5173.
#
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1          # normal
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo    # offline demo: mock replies, no internet needed
#
# Other switches: -Dev (backend auto-reloads on code changes), -NoBrowser.
# To stop: close the two windows titled "PromptGate backend" and "PromptGate frontend".
param(
    [switch]$Demo,
    [switch]$Dev,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$py = Join-Path $backend '.venv\Scripts\python.exe'
$healthUrl = 'http://127.0.0.1:8000/health'
$uiUrl = 'http://localhost:5173'

function Fail($text) { Write-Host $text -ForegroundColor Red; exit 1 }

function Get-Health {
    try { return Invoke-RestMethod -Uri $healthUrl -TimeoutSec 3 } catch { return $null }
}

function Test-Port([int]$port) {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    return [bool]$c
}

function Test-Ui {
    try {
        $r = Invoke-WebRequest -Uri $uiUrl -UseBasicParsing -TimeoutSec 3
        return $r.StatusCode -eq 200
    } catch { return $false }
}

if (-not (Test-Path $py)) { Fail 'Python venv not found. Run first:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1' }
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) { Fail 'node_modules not found. Run first:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1' }

Write-Host ''
Write-Host ('Starting PromptGate' + $(if ($Demo) { ' in DEMO MODE (offline, mock replies)' } else { '' })) -ForegroundColor White

# ------------------------------------------------------------------ backend
$existing = Get-Health
if ($existing) {
    if ($Demo -and -not $existing.demo_mode) {
        Fail ('A backend is already running WITHOUT demo mode. Close the "PromptGate backend" window ' +
              '(or the program using port 8000) and run this again.')
    }
    Write-Host 'Backend is already running on port 8000; reusing it.' -ForegroundColor Yellow
} elseif (Test-Port 8000) {
    $owner = (Get-NetTCPConnection -LocalPort 8000 -State Listen | Select-Object -First 1).OwningProcess
    Fail "Port 8000 is used by another program (process id $owner). Close it, or run:  Stop-Process -Id $owner"
} else {
    $envLine = if ($Demo) { "`$env:PROMPTGATE_DEMO_MODE = 'true'; " } else { '' }
    $reload = if ($Dev) { ' --reload' } else { '' }
    # --host 0.0.0.0 lets a phone on the same Wi-Fi reach the API (Windows may ask to allow Python).
    $cmd = "`$host.UI.RawUI.WindowTitle = 'PromptGate backend'; $envLine" +
           ".\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000$reload"
    Start-Process powershell -WorkingDirectory $backend -ArgumentList @('-NoExit', '-Command', $cmd)
    Write-Host 'Backend window opened.'
}

# ------------------------------------------------------------------ frontend
if (Test-Ui) {
    Write-Host 'Frontend is already running on port 5173; reusing it.' -ForegroundColor Yellow
} elseif (Test-Port 5173) {
    $owner = (Get-NetTCPConnection -LocalPort 5173 -State Listen | Select-Object -First 1).OwningProcess
    Fail "Port 5173 is used by another program (process id $owner). Close it, or run:  Stop-Process -Id $owner"
} else {
    $cmd = "`$host.UI.RawUI.WindowTitle = 'PromptGate frontend'; npm run dev"
    Start-Process powershell -WorkingDirectory $frontend -ArgumentList @('-NoExit', '-Command', $cmd)
}

# ------------------------------------------------------------------ wait for /health
$health = $existing
if (-not $health) { Write-Host 'Loading models and warming up ' -NoNewline }
$deadline = (Get-Date).AddSeconds(180)  # MuRIL on a laptop CPU can take a while to load
while (-not $health -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 1000
    Write-Host '.' -NoNewline
    $health = Get-Health
}
Write-Host ''
if (-not $health) {
    Fail 'The backend did not answer within 3 minutes. Look at the "PromptGate backend" window for the error.'
}

$deadline = (Get-Date).AddSeconds(60)
while (-not (Test-Ui) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 700 }
$uiOk = Test-Ui

# ------------------------------------------------------------------ summary
function Line($label, $ok, $text) {
    $mark = if ($ok) { '[ OK ]' } else { '[ -- ]' }
    $color = if ($ok) { 'Green' } else { 'Yellow' }
    Write-Host ('  {0} {1,-12} {2}' -f $mark, $label, $text) -ForegroundColor $color
}

$ner = $health.ner
$nerText = "$($ner.backend) ($($ner.model))"
if (-not $ner.loaded) { $nerText += ' - model not loaded, gazetteer only' }

if ($health.demo_mode) {
    $gemText = 'demo mode: mock replies (no internet needed)'
} elseif ($health.gemini.configured) {
    $gemText = "Gemini $($health.gemini.model)"
} else {
    $gemText = 'no GEMINI_API_KEY: mock replies  (add one with: notepad backend\.env)'
}

$ollamaExe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if ($health.ollama.active) {
    $olText = "Ollama $($health.ollama.model)"
} elseif ($health.demo_mode) {
    $olText = 'demo mode: private route uses the local fallback reply'
} elseif (Test-Path $ollamaExe) {
    $olText = 'Ollama is installed but not running: open "Ollama" from the Start menu, then refresh the page'
} else {
    $olText = 'Ollama not installed: private route uses the local fallback reply'
}

Write-Host ''
Write-Host 'PromptGate status' -ForegroundColor White
Line 'Backend' $true 'http://localhost:8000  (API docs: /docs)'
Line 'Frontend' $uiOk $(if ($uiOk) { $uiUrl } else { 'not answering yet: look at the "PromptGate frontend" window' })
Line 'NER' $ner.loaded $nerText
Line 'Cloud LLM' ([bool]$health.gemini.active) $gemText
Line 'Local LLM' ([bool]$health.ollama.active) $olText
Line 'Demo mode' $true $(if ($health.demo_mode) { 'ON' } else { 'off' })
if ($health.warmup_ms) { Line 'Warm-up' $true ("first scan already done ({0:N0} ms)" -f $health.warmup_ms) }

$lan = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -match '^(192\.168|10\.|172\.(1[6-9]|2\d|3[01]))' -and $_.PrefixOrigin -ne 'WellKnown' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if ($lan) { Write-Host "  Phone on the same Wi-Fi: http://${lan}:5173" -ForegroundColor DarkGray }
Write-Host ''

if (-not $NoBrowser -and $uiOk) { Start-Process $uiUrl }
