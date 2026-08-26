$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

& "$PSScriptRoot\setup.ps1" -ForRelease
& .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onefile --collect-all pystray --collect-all PIL --name LocalTranscriber src\main.py

Write-Host "Готово: dist\LocalTranscriber.exe"
