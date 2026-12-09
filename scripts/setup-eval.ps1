# Installs the evaluation-only packages into the backend venv (big download: PyTorch, ~1 GB).
# Run once before using eval\run_all.py:
#   powershell -ExecutionPolicy Bypass -File scripts\setup-eval.ps1
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run scripts\setup.ps1 first (the backend venv is missing).' }

Write-Host 'Installing evaluation packages (presidio, seqeval, bert-score, faker) ...'
& $py -m pip install -r (Join-Path $root 'eval\requirements-eval.txt')

# llm-guard is optional and pins older versions of several packages. If it cannot be installed,
# the harness skips the "LLM Guard" row and says so in results.md.
$ErrorActionPreference = 'Continue'
Write-Host 'Trying to install llm-guard (optional) ...'
& $py -m pip install llm-guard
if ($LASTEXITCODE -ne 0) {
    Write-Host 'llm-guard could not be installed - the evaluation will skip that baseline.' -ForegroundColor Yellow
}
Write-Host 'Evaluation packages ready.' -ForegroundColor Green
