# One-time download of the gated Pyannote model to the user's local app folder.
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Hf = Join-Path $ProjectRoot ".venv\Scripts\hf.exe"
$ModelDirectory = Join-Path $env:LOCALAPPDATA "LocalTranscriber\models\speaker-diarization-community-1"

if (-not (Test-Path -LiteralPath $Python) -or -not (Test-Path -LiteralPath $Hf)) {
    throw "Run scripts\setup.ps1 first."
}

$ModelConfig = Join-Path $ModelDirectory "config.yaml"
if (Test-Path -LiteralPath $ModelConfig) {
    Write-Host "Pyannote model is already installed: $ModelDirectory"
    exit 0
}

$ModelPage = "https://huggingface.co/pyannote/speaker-diarization-community-1"
Write-Host "A browser page will open. Sign in and accept the Community-1 model conditions."
Write-Host $ModelPage
Start-Process $ModelPage
Read-Host "After accepting the conditions, return here and press Enter"

& $Hf auth whoami
$Token = ""
if ($LASTEXITCODE -ne 0) {
    Write-Host "Paste a Hugging Face Read token below. The token will be visible on screen."
    $Token = (Read-Host "Hugging Face token").Trim()
    if (-not $Token) {
        throw "A Hugging Face token is required to download the model."
    }
    & $Hf auth login --token $Token --force
    if ($LASTEXITCODE -ne 0) {
        throw "Hugging Face login failed."
    }
}

New-Item -ItemType Directory -Force -Path $ModelDirectory | Out-Null
if ($Token) {
    & $Hf download pyannote/speaker-diarization-community-1 --token $Token --local-dir $ModelDirectory
} else {
    & $Hf download pyannote/speaker-diarization-community-1 --local-dir $ModelDirectory
}
$Token = ""
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ModelConfig)) {
    throw "Model download failed. Make sure the Community-1 conditions were accepted and run setup.ps1 again."
}

Write-Host "Pyannote model installed: $ModelDirectory"
Write-Host "Session audio can now be processed locally."
