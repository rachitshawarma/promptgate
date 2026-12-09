# Installs the fine-tuned MuRIL NER model downloaded from the Colab notebook.
#   powershell -ExecutionPolicy Bypass -File scripts\install-muril.ps1
# By default it takes muril-ner.zip from your Downloads folder and unzips it to backend\models\muril-ner\.
# Another zip location:  ... -File scripts\install-muril.ps1 -ZipPath "D:\somewhere\muril-ner.zip"
param(
    [string]$ZipPath = (Join-Path $HOME 'Downloads\muril-ner.zip'),
    [string]$Destination = ''
)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$py = Join-Path $backend '.venv\Scripts\python.exe'
if (-not $Destination) { $Destination = Join-Path $backend 'models\muril-ner' }

if (-not (Test-Path $ZipPath)) {
    Write-Host "Could not find $ZipPath" -ForegroundColor Red
    Write-Host 'Download muril-ner.zip from the Colab notebook (last step) into your Downloads folder, or pass -ZipPath.'
    exit 1
}

if (Test-Path $Destination) {
    Write-Host "Replacing the old model in $Destination ..."
    Remove-Item -Recurse -Force $Destination
}
New-Item -ItemType Directory -Force $Destination | Out-Null
Write-Host "Unzipping $ZipPath -> $Destination ..."
Expand-Archive -Path $ZipPath -DestinationPath $Destination -Force

# If the zip had an extra top folder, move its files up one level.
if (-not (Test-Path (Join-Path $Destination 'config.json'))) {
    $inner = Get-ChildItem $Destination -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'config.json') } | Select-Object -First 1
    if ($inner) {
        Get-ChildItem $inner.FullName | Move-Item -Destination $Destination
        Remove-Item -Recurse -Force $inner.FullName
    }
}
if (-not (Test-Path (Join-Path $Destination 'config.json'))) {
    Write-Host 'config.json is missing after unzipping: is this the right zip?' -ForegroundColor Red
    exit 1
}

Write-Host 'Checking that the backend can load it (takes ~10-30 s) ...'
$check = @"
import sys
sys.path.insert(0, r'$backend')
from pathlib import Path
from app.detection.ner_muril import MurilNER
ner = MurilNER(Path(r'$Destination'), lazy=False)
if not ner.available:
    sys.exit('Model did not load: ' + str(ner.error))
spans = ner.model_spans('Please send the invoice to Priyanka Menon in Pune.')
print('Loaded', ner.model, '| test sentence ->', [(s.text, s.type, round(s.confidence, 2)) for s in spans])
"@
& $py -c $check
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host 'Done. Restart the backend; http://localhost:8000/health should show "backend": "muril+gazetteer".' -ForegroundColor Green
