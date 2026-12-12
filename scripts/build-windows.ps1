#Requires -Version 5.1
<#
.SYNOPSIS
    Build the LinkBridge Windows executables and installer.

.DESCRIPTION
    Produces:
      dist/windows/LinkBridge.exe
      dist/windows/linkbridge-cli.exe
      dist/LinkBridge-<version>-windows-portable.zip
      dist/LinkBridge-<version>-windows-setup.exe   (when Inno Setup is installed)

.PARAMETER Python
    Python interpreter to use. Default: python.

.PARAMETER SkipInstaller
    Skip the Inno Setup step and only build the executables and portable zip.
#>
[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$PlatformTools = "",
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ($env:OS -ne "Windows_NT") {
    throw "This build script must run on Windows."
}

$versionMatch = Select-String -Path (Join-Path $root "pyproject.toml") -Pattern '^version = "([^"]+)"'
if (-not $versionMatch) {
    throw "Could not read the version from pyproject.toml."
}
$version = $versionMatch.Matches[0].Groups[1].Value

$icon = Join-Path $root "packaging\linkbridge.ico"
$versionFile = Join-Path $root "packaging\windows\version_info.txt"
$assetArg = "$root\linkbridge\assets;linkbridge\assets"
$outDir = Join-Path $root "dist\windows"
$workRoot = Join-Path $root "build"

if (-not (Test-Path $icon)) {
    throw "Missing packaging\linkbridge.ico. Run: python scripts/render_icon.py"
}

& $Python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is required. Install it with: $Python -m pip install pyinstaller"
}

if (Test-Path $outDir) {
    Remove-Item -Recurse -Force $outDir
}
New-Item -ItemType Directory -Force $outDir | Out-Null

Write-Host "Building LinkBridge $version for Windows..."

$guiArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "LinkBridge",
    "--icon", $icon,
    "--version-file", $versionFile,
    "--add-data", $assetArg,
    "--workpath", (Join-Path $workRoot "pyinstaller-gui"),
    "--distpath", $outDir,
    (Join-Path $root "scripts\windows_entry.py")
)
& $Python @guiArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed building LinkBridge.exe"
}

$cliArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean", "--onefile", "--console",
    "--name", "linkbridge-cli",
    "--icon", $icon,
    "--version-file", $versionFile,
    "--add-data", $assetArg,
    "--hidden-import", "linkbridge.gui",
    "--workpath", (Join-Path $workRoot "pyinstaller-cli"),
    "--distpath", $outDir,
    (Join-Path $root "scripts\cli_entry.py")
)
& $Python @cliArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed building linkbridge-cli.exe"
}

foreach ($doc in @("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md")) {
    Copy-Item (Join-Path $root $doc) (Join-Path $outDir $doc) -Force
}

# --------------------------------------------------------- bundle platform-tools
# Ship adb beside LinkBridge.exe so USB mode never asks the user to install
# platform-tools or run adb commands.
function Find-PlatformTools {
    param([string]$Explicit)
    $candidates = @()
    if ($Explicit) { $candidates += $Explicit }
    if ($env:LINKBRIDGE_PLATFORM_TOOLS) { $candidates += $env:LINKBRIDGE_PLATFORM_TOOLS }
    foreach ($var in @("ANDROID_HOME", "ANDROID_SDK_ROOT")) {
        $value = [Environment]::GetEnvironmentVariable($var)
        if ($value) { $candidates += (Join-Path $value "platform-tools") }
    }
    $candidates += (Join-Path $root "platform-tools")
    foreach ($candidate in $candidates) {
        if (Test-Path (Join-Path $candidate "adb.exe")) { return $candidate }
    }
    return $null
}

$platformToolsDir = Find-PlatformTools -Explicit $PlatformTools
if (-not $platformToolsDir) {
    Write-Host "Downloading Android platform-tools..."
    $archive = Join-Path $workRoot "platform-tools-windows.zip"
    $extract = Join-Path $workRoot "platform-tools-download"
    if (Test-Path $extract) { Remove-Item -Recurse -Force $extract }
    New-Item -ItemType Directory -Force $extract | Out-Null
    Invoke-WebRequest -UseBasicParsing `
        -Uri "https://dl.google.com/android/repository/platform-tools-latest-windows.zip" `
        -OutFile $archive
    Expand-Archive -Path $archive -DestinationPath $extract -Force
    $platformToolsDir = Join-Path $extract "platform-tools"
}
if (-not (Test-Path (Join-Path $platformToolsDir "adb.exe"))) {
    throw "Could not find adb.exe in $platformToolsDir"
}

$bundledTools = Join-Path $outDir "platform-tools"
if (Test-Path $bundledTools) { Remove-Item -Recurse -Force $bundledTools }
New-Item -ItemType Directory -Force $bundledTools | Out-Null
foreach ($file in @("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll")) {
    $source = Join-Path $platformToolsDir $file
    if (-not (Test-Path $source)) {
        throw "Missing $file in $platformToolsDir"
    }
    Copy-Item $source $bundledTools -Force
}
$notice = Join-Path $platformToolsDir "NOTICE.txt"
if (Test-Path $notice) {
    Copy-Item $notice $bundledTools -Force
}
Write-Host "Bundled adb from $platformToolsDir"

$zipPath = Join-Path $root "dist\LinkBridge-$version-windows-portable.zip"
if (Test-Path $zipPath) {
    Remove-Item -Force $zipPath
}
Compress-Archive -Path (Join-Path $outDir "*") -DestinationPath $zipPath
Write-Host "Built $zipPath"

if ($SkipInstaller) {
    Write-Host "Skipping Windows installer (-SkipInstaller)."
    exit 0
}

$iscc = $null
$candidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 7\ISCC.exe"
)
foreach ($candidate in $candidates) {
    if (Test-Path $candidate) {
        $iscc = $candidate
        break
    }
}
if (-not $iscc) {
    $command = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($command) {
        $iscc = $command.Source
    }
}

if (-not $iscc) {
    Write-Warning "Inno Setup 6 was not found. The portable zip is ready; install Inno Setup to build the setup.exe."
    exit 0
}

Write-Host "Building Windows installer with $iscc"
& $iscc "/DMyAppVersion=$version" "/DMySourceDir=$outDir" (Join-Path $root "packaging\windows\linkbridge.iss")
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed"
}

$setupPath = Join-Path $root "dist\LinkBridge-$version-windows-setup.exe"
if (Test-Path $setupPath) {
    Write-Host "Built $setupPath"
} else {
    throw "Expected installer was not created: $setupPath"
}
