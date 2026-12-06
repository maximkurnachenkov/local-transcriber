# One-time download of the gated Pyannote model to the user's local app folder.
$ErrorActionPreference = "Stop"
$ModelDirectory = "$env:LOCAL_TRANSCRIBER_DIARIZATION_MODEL".Trim()
if (-not $ModelDirectory) {
    $ModelDirectory = Join-Path $env:LOCALAPPDATA "LocalTranscriber\models\speaker-diarization-community-1"
}

# Use the same Community-1 snapshot for all files.
$ModelPage = "https://huggingface.co/pyannote/speaker-diarization-community-1"
$Revision = "3533c8cf8e369892e6b79ff1bf80f7b0286a54ee"
$Files = [ordered]@{
    "config.yaml" = "5CE2BFA9A938DC132CEC1172592D65173CBB8F444EA1E4133F10F9391DE155BE"
    "embedding/pytorch_model.bin" = "6F10FF60898A1D185FA22E1D11E0BFA8A92EFEC811F11BCA48CB8CAFEBEFD929"
    "segmentation/pytorch_model.bin" = "7AD24338D844FB95985486EB1A464E32D229F6D7A03C9ABE60F978BACF3F816E"
    "plda/plda.npz" = "9B77BCD840692710DD3496F62ECFEED8D8E5F002FD991B785079B244EAB7D255"
    "plda/xvec_transform.npz" = "325F1CE8E48F7E55E9C8AA47E05D2766B7C48C4B25B8DE8DD751E7A4CC5FBE8F"
}

function Get-Sha256 {
    param([string]$Path)

    $Hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        $Stream = [System.IO.File]::OpenRead($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path))
        try {
            return [BitConverter]::ToString($Hasher.ComputeHash($Stream)).Replace("-", "")
        } finally {
            $Stream.Dispose()
        }
    } finally {
        $Hasher.Dispose()
    }
}

$MissingFiles = $Files.Keys | Where-Object {
    $Path = Join-Path $ModelDirectory $_
    -not (Test-Path -LiteralPath $Path -PathType Leaf) -or
        (Get-Sha256 $Path) -ne $Files[$_]
}
if (-not $MissingFiles) {
    Write-Host "Pyannote model is already installed: $ModelDirectory"
    exit 0
}

$Token = "$env:HF_TOKEN".Trim()
if (-not $Token) {
    Write-Host "Sign in and accept the Community-1 model conditions: $ModelPage"
    Start-Process $ModelPage
    Write-Host "Create a Read token at https://huggingface.co/settings/tokens, then paste it here."
    $Secret = Read-Host "Hugging Face token" -AsSecureString
    $Token = [PSCredential]::new("HuggingFace", $Secret).GetNetworkCredential().Password.Trim()
    $Secret.Dispose()
}
if (-not $Token) {
    throw "A Hugging Face Read token is required to download the model."
}

foreach ($File in $MissingFiles) {
    $Path = Join-Path $ModelDirectory $File
    $Parent = Split-Path -Parent $Path
    New-Item -ItemType Directory -Force -Path $Parent | Out-Null
    $Temporary = Join-Path $Parent ([guid]::NewGuid().ToString() + ".part")
    try {
        Write-Host "Downloading $File"
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 120 -ErrorAction Stop -OutFile $Temporary `
            -Uri "$ModelPage/resolve/$Revision/${File}?download=true" -Headers @{ Authorization = "Bearer $Token" }
        if ((Get-Sha256 $Temporary) -ne $Files[$File]) {
            throw "The downloaded file failed its integrity check."
        }
        Move-Item -LiteralPath $Temporary -Destination $Path -Force
    } catch {
        throw "Download failed for $File. Check your connection and access to Community-1, then run this downloader again. $($_.Exception.Message)"
    } finally {
        Remove-Item -LiteralPath $Temporary -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "Pyannote model installed: $ModelDirectory"
Write-Host "Session audio can now be processed locally."
exit 0
