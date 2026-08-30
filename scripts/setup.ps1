# Prepares a development computer: Python environment and project packages.
# Use -ForRelease to also install Inno Setup for building the Windows installer.
param(
    [switch]$ForRelease,
    [switch]$SkipDiarization
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

function Invoke-PythonCommand {
    param([string[]]$Arguments)

    & .venv\Scripts\python.exe @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "A Python package installation failed. See the error message above."
    }
}

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "Python Launcher and winget were not found. Install Python 3.11 (64-bit) manually."
    }
    winget install --id Python.Python.3.11 --exact --source winget --accept-package-agreements --accept-source-agreements
    throw "Python was installed. Close this terminal, open a new one, then run this script again."
}

if (-not (Test-Path ".venv\\Scripts\\python.exe")) {
    py -3.11 -m venv .venv
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    winget install --id Gyan.FFmpeg.Shared --exact --source winget --accept-package-agreements --accept-source-agreements
}

Invoke-PythonCommand -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip')
Invoke-PythonCommand -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt')

if (-not $SkipDiarization) {
    & "$PSScriptRoot\download_diarization.ps1"
    if ($LASTEXITCODE -ne 0) {
        throw "The diarization model installation failed."
    }
}

if ($ForRelease -and -not (Get-Command iscc -ErrorAction SilentlyContinue)) {
    winget install --id JRSoftware.InnoSetup --exact --source winget --accept-package-agreements --accept-source-agreements
}

Write-Host "Done. Check with: .\.venv\Scripts\python.exe -m unittest discover -s tests -v"
