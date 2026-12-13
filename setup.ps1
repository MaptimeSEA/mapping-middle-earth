# One-step setup for Windows. Easiest way to run it: double-click setup.bat
#
# Everything is installed INSIDE this folder. Nothing else on your computer
# is changed, and deleting the folder removes it all again.
#
#   .pixi-home\   the pixi program (a single file that installs the rest) and its downloads
#   .pixi\        the workshop environment: Python, Tesseract, GDAL, PDAL, Jupyter ...

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes downloads much faster in Windows PowerShell
Set-Location -LiteralPath $PSScriptRoot

$PixiVersion = "v0.86.0"
$PixiHome = Join-Path $PSScriptRoot ".pixi-home"
$PixiBin = Join-Path $PixiHome "bin"
$Pixi = Join-Path $PixiBin "pixi.exe"
$env:PIXI_HOME = $PixiHome
$env:PIXI_CACHE_DIR = Join-Path $PixiHome "cache"   # keep downloads in this folder too

Write-Host ""
Write-Host "== Mapping Middle-earth: setup =="
Write-Host ""

# ---- 1. Get pixi -------------------------------------------------------------
if (Test-Path -LiteralPath $Pixi) {
    Write-Host "[1/3] pixi is already here."
}
else {
    Write-Host "[1/3] Downloading pixi $PixiVersion into this folder ..."
    New-Item -ItemType Directory -Force -Path $PixiBin | Out-Null
    $Zip = Join-Path $PixiHome "pixi.zip"
    $Url = "https://github.com/prefix-dev/pixi/releases/download/$PixiVersion/pixi-x86_64-pc-windows-msvc.zip"
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Zip

    # Check the download arrived intact, when pixi's published checksum can be fetched.
    $Sum = "$Zip.sha256"
    try { Invoke-WebRequest -UseBasicParsing -Uri "$Url.sha256" -OutFile $Sum } catch { }
    if (Test-Path -LiteralPath $Sum) {
        $Expected = ("$(Get-Content -LiteralPath $Sum -Raw)".Trim() -split '\s+')[0]   # "checksum  file name"
        Remove-Item -LiteralPath $Sum
        if ($Expected -match '^[0-9a-fA-F]{64}$') {
            $Actual = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash
            if ($Expected -ne $Actual) {   # -ne ignores upper and lower case
                Remove-Item -LiteralPath $Zip
                throw "The pixi download looks damaged (checksum mismatch). Please run setup.bat again."
            }
        }
    }
    Expand-Archive -LiteralPath $Zip -DestinationPath $PixiBin -Force
    Remove-Item -LiteralPath $Zip
    if (-not (Test-Path -LiteralPath $Pixi)) {
        throw "pixi did not download correctly. Check your internet connection and run setup.bat again."
    }
}

# ---- 2. Install the workshop environment ---------------------------------------
Write-Host ""
Write-Host "[2/3] Installing the workshop environment."
Write-Host "      This downloads about 600 MB the first time, so give it a few minutes."
Write-Host "      It needs about 3 GB of free disk space."
Write-Host ""
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "pixi.lock")) {
    & $Pixi install --frozen      # exactly the versions the workshop was tested with
}
else {
    & $Pixi install
}
if ($LASTEXITCODE -ne 0) {
    throw "Installing the environment failed. See the message above. A common cause on Windows is a very long folder path: try moving this folder to something short like C:\middle-earth and run setup.bat again."
}

# ---- 3. Check it -----------------------------------------------------------------
Write-Host ""
Write-Host "[3/3] Checking that everything works ..."
Write-Host ""
& $Pixi run check
if ($LASTEXITCODE -ne 0) {
    throw "The check found a problem. See the list above."
}

Write-Host ""
Write-Host "Setup finished. To open the workshop, double-click start.bat"
Write-Host ""
