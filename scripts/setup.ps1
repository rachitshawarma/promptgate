# One-time setup for a fresh clone on Windows. Safe to run again: finished steps are skipped.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#
# What it does:
#   1. finds Python 3.11 and creates backend\.venv (if missing)
#   2. pip installs backend\requirements.txt (skipped when unchanged since the last run)
#   3. downloads the spaCy model en_core_web_sm (if missing)
#   4. npm installs the frontend (skipped when package-lock.json is unchanged)
#   5. copies .env.example to backend\.env (if missing)
param([switch]$Force)  # -Force: redo pip and npm installs even if nothing changed

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venv = Join-Path $backend '.venv'
$py = Join-Path $venv 'Scripts\python.exe'

function Step($text) { Write-Host ''; Write-Host "==> $text" -ForegroundColor Cyan }
function Ok($text) { Write-Host "    $text" -ForegroundColor Green }
function Info($text) { Write-Host "    $text" -ForegroundColor DarkGray }
function Fail($text) { Write-Host ''; Write-Host "SETUP FAILED: $text" -ForegroundColor Red; exit 1 }

# Runs a native program and stops if it fails ($ErrorActionPreference does not catch exit codes).
function Run([string]$what, [scriptblock]$cmd) {
    & $cmd
    if ($LASTEXITCODE -ne 0) { Fail "$what (exit code $LASTEXITCODE). Read the messages above." }
}

function FileHash([string]$path) { (Get-FileHash -Algorithm SHA256 $path).Hash }

function Find-Python311 {
    $candidates = @(
        @('py', '-3.11'),
        @('python3.11'),
        @('python'),
        @('python3')
    )
    foreach ($c in $candidates) {
        $exe = $c[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $cmdArgs = @($c | Select-Object -Skip 1)
        try {
            $ver = & $exe @cmdArgs -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        } catch { continue }
        if ($LASTEXITCODE -eq 0 -and "$ver".Trim() -eq '3.11') { return , $c }
    }
    return $null
}

Write-Host 'PromptGate setup' -ForegroundColor White

# ---------------------------------------------------------------- 1. Python venv
Step 'Python 3.11 virtual environment (backend\.venv)'
if (Test-Path $py) {
    $v = & $py -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
    Ok "already exists (Python $v)"
} else {
    $found = Find-Python311
    if (-not $found) {
        Fail ('Python 3.11 was not found. Install it from https://www.python.org/downloads/release/python-3119/ ' +
              '(tick "Add python.exe to PATH"), open a new PowerShell window and run this script again.')
    }
    $exe = $found[0]; $exeArgs = @($found | Select-Object -Skip 1)
    Info "using: $($found -join ' ')"
    Run 'creating the venv' { & $exe @exeArgs -m venv $venv }
    Ok 'created'
}

# ---------------------------------------------------------------- 2. pip install
Step 'Python packages (backend\requirements.txt)'
$req = Join-Path $backend 'requirements.txt'
$stamp = Join-Path $venv '.requirements.sha256'
$want = FileHash $req
if (-not $Force -and (Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $want)) {
    Ok 'up to date (requirements.txt unchanged since the last install)'
} else {
    Info 'this can take several minutes the first time (PyTorch is large) ...'
    Run 'upgrading pip' { & $py -m pip install --upgrade pip --disable-pip-version-check -q }
    Run 'installing requirements' { & $py -m pip install -r $req --disable-pip-version-check }
    Set-Content -Path $stamp -Value $want -Encoding ascii
    Ok 'installed'
}

# ---------------------------------------------------------------- 3. spaCy model
Step 'spaCy English model (en_core_web_sm)'
& $py -c "import en_core_web_sm" 2>$null
if ($LASTEXITCODE -eq 0) {
    Ok 'already installed'
} else {
    Run 'downloading en_core_web_sm' { & $py -m spacy download en_core_web_sm }
    Ok 'installed'
}

# ---------------------------------------------------------------- 4. npm install
Step 'Frontend packages (frontend\node_modules)'
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Fail 'Node.js is not installed. Install the LTS version from https://nodejs.org/, open a new PowerShell window and run this script again.'
}
$lock = Join-Path $frontend 'package-lock.json'
$npmStamp = Join-Path $frontend 'node_modules\.promptgate-lock.sha256'
$lockHash = if (Test-Path $lock) { FileHash $lock } else { 'none' }
if (-not $Force -and (Test-Path $npmStamp) -and ((Get-Content $npmStamp -Raw).Trim() -eq $lockHash)) {
    Ok 'up to date (package-lock.json unchanged since the last install)'
} else {
    Push-Location $frontend
    try {
        Run 'npm install' { npm install --no-fund --no-audit }
    } finally {
        Pop-Location
    }
    Set-Content -Path $npmStamp -Value $lockHash -Encoding ascii
    Ok 'installed'
}

# ---------------------------------------------------------------- 5. backend\.env
Step 'Settings file (backend\.env)'
$envFile = Join-Path $backend '.env'
if (Test-Path $envFile) {
    Ok 'already exists (left unchanged)'
} else {
    Copy-Item (Join-Path $root '.env.example') $envFile
    Ok 'created from .env.example. Optional: add your free Gemini key with:  notepad backend\.env'
}

Write-Host ''
Write-Host 'Setup complete.' -ForegroundColor Green
Write-Host 'Start PromptGate:           powershell -ExecutionPolicy Bypass -File scripts\start.ps1'
Write-Host 'Offline demo (no internet): powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Demo'
