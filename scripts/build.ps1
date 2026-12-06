param([switch]$SkipSetup)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not $SkipSetup) {
    & "$PSScriptRoot\setup.ps1" -ForRelease -SkipDiarization
}

$Python = ".\.venv\Scripts\python.exe"
& $Python -c "import tkinter; tkinter.Tcl()"
if ($LASTEXITCODE -ne 0) {
    throw "Python cannot load Tcl/Tk, which is required for the application window."
}
$Ffmpeg = & $Python -c "from src.transcription import find_media_tool; print(find_media_tool('ffmpeg') or '')"
if ($LASTEXITCODE -ne 0 -or -not $Ffmpeg) {
    throw "FFmpeg was not found. Run scripts\setup.ps1 first."
}
$FfmpegBin = Split-Path -Parent $Ffmpeg
$FfmpegLicense = Join-Path (Split-Path -Parent $FfmpegBin) "LICENSE"
if (-not (Test-Path -LiteralPath (Join-Path $FfmpegBin "ffprobe.exe")) -or
    -not (Test-Path -LiteralPath $FfmpegLicense)) {
    throw "Use the complete FFmpeg package with ffmpeg.exe, ffprobe.exe and LICENSE."
}

& $Python -m PyInstaller --noconfirm --clean --windowed --onedir --collect-all pystray --collect-all PIL --collect-all pyannote.audio --collect-all pyannote.core --name LocalTranscriber src\main.py
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed to build LocalTranscriber."
}

$FfmpegDestination = New-Item -ItemType Directory -Force -Path "dist\LocalTranscriber\ffmpeg"
$FfmpegFiles = Get-ChildItem -LiteralPath $FfmpegBin -File |
    Where-Object { $_.Name -in @("ffmpeg.exe", "ffprobe.exe") -or $_.Extension -eq ".dll" }
Copy-Item -LiteralPath $FfmpegFiles.FullName -Destination $FfmpegDestination.FullName
Copy-Item -LiteralPath $FfmpegLicense -Destination $FfmpegDestination.FullName

# GigaAM loads Python modules named in the model. TorchCodec loads its DLLs by name.
$Packages = ".venv\Lib\site-packages"
foreach ($Package in @("gigaam", "sentencepiece", "torchcodec")) {
    $Destination = New-Item -ItemType Directory -Force -Path "dist\LocalTranscriber\_internal\$Package"
    $RuntimeFiles = Get-ChildItem -LiteralPath (Join-Path $Packages $Package) -File |
        Where-Object { $_.Extension -in @(".py", ".pyd", ".dll") }
    Copy-Item -LiteralPath $RuntimeFiles.FullName -Destination $Destination.FullName
}

Write-Host "Build ready: dist\LocalTranscriber\LocalTranscriber.exe"
