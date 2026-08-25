$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
& .venv\Scripts\python.exe -m unittest discover -s tests -v
