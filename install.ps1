# ISBN Scanner - one-step Windows installer
#
# Run from the project folder (double-click install.bat), or from anywhere with:
#   irm https://raw.githubusercontent.com/uno-sebastian/isbn-scanner/main/install.ps1 | iex
#
# What it does (each step is skipped if already done):
#   1. finds Python 3.9+, or installs Python 3.12 for the current user (no admin needed)
#   2. downloads the project if this script isn't inside it
#   3. creates a .venv and installs requirements.txt
#   4. adds an "ISBN Scanner" shortcut to the desktop, then offers to start it

# "Continue" so harmless stderr from python/pip/winget doesn't abort Windows PowerShell 5.1;
# real failures are caught with exit-code checks and -ErrorAction Stop below.
$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoZip    = "https://github.com/uno-sebastian/isbn-scanner/archive/refs/heads/main.zip"
$PyVersion  = "3.12.8"
$DefaultDir = Join-Path $env:USERPROFILE "isbn-scanner"

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "    $msg" -ForegroundColor Green }

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user    = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

# Returns the full path of a working Python >= 3.9, or $null.
# Skips the Microsoft Store "python" shortcut, which only opens the Store.
function Find-Python {
    $candidates = @(
        @("py", "-3"),
        @("python"),
        @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"),
        @("$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"),
        @("$env:LOCALAPPDATA\Programs\Python\Python311\python.exe")
    )
    foreach ($c in $candidates) {
        $exe = $c[0]
        $rest = @()
        if ($c.Count -gt 1) { $rest = $c[1..($c.Count - 1)] }
        try {
            if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
            $out = & $exe @rest -c "import sys; print(sys.version_info >= (3, 9)); print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -and $out[0] -eq "True" -and $out[1] -notmatch "WindowsApps") {
                return $out[1].Trim()
            }
        } catch { }
    }
    return $null
}

function Install-Python {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Ok "Installing Python with winget (current user only)..."
        winget install --id Python.Python.3.12 --scope user --silent `
            --accept-package-agreements --accept-source-agreements | Out-Host
    } else {
        $arch = "amd64"
        if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { $arch = "arm64" }
        $url = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-$arch.exe"
        $installer = Join-Path $env:TEMP "python-$PyVersion-installer.exe"
        Ok "Downloading $url"
        Invoke-WebRequest $url -OutFile $installer -UseBasicParsing -ErrorAction Stop
        Ok "Running the Python installer (current user only)..."
        Start-Process $installer -Wait -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_launcher=1"
        Remove-Item $installer -ErrorAction SilentlyContinue
    }
    Refresh-Path
}

# ---- 1. Python ---------------------------------------------------------------
Step "Checking for Python"
$Python = Find-Python
if (-not $Python) {
    Install-Python
    $Python = Find-Python
    if (-not $Python) {
        throw "Python still isn't available. Install it from https://www.python.org/downloads/ and run this again."
    }
}
Ok "Using $Python"

# ---- 2. Project files ----------------------------------------------------------
Step "Locating the project"
$ProjectDir = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "scanner.py"))) {
    $ProjectDir = $PSScriptRoot
} elseif (Test-Path (Join-Path $DefaultDir "scanner.py")) {
    $ProjectDir = $DefaultDir
} else {
    Ok "Downloading the project to $DefaultDir"
    $zip = Join-Path $env:TEMP "isbn-scanner.zip"
    $tmp = Join-Path $env:TEMP "isbn-scanner-unzip"
    Invoke-WebRequest $RepoZip -OutFile $zip -UseBasicParsing -ErrorAction Stop
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip -DestinationPath $tmp -ErrorAction Stop
    $inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
    New-Item -ItemType Directory -Force -Path $DefaultDir | Out-Null
    Copy-Item (Join-Path $inner.FullName "*") $DefaultDir -Recurse -Force -ErrorAction Stop
    Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
    $ProjectDir = $DefaultDir
}
Ok "Project folder: $ProjectDir"
Set-Location $ProjectDir

# ---- 3. Virtual environment + packages ----------------------------------------------
Step "Setting up the virtual environment"
$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    & $Python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment." }
    Ok "Created .venv"
} else {
    Ok ".venv already exists"
}
& $VenvPython -m pip install --upgrade pip --quiet --disable-pip-version-check
& $VenvPython -m pip install -r requirements.txt --quiet --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "Installing the packages failed (see the messages above)." }
Ok "Packages installed"

# ---- 4. Desktop shortcut -------------------------------------------------------
Step "Creating a desktop shortcut"
try {
    $ErrorActionPreference = "Stop"
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $desktop "ISBN Scanner.lnk"))
    $lnk.TargetPath = Join-Path $ProjectDir "run.bat"
    $lnk.WorkingDirectory = $ProjectDir
    $lnk.Description = "Scan book barcodes into isbns.csv"
    $lnk.Save()
    Ok "Added 'ISBN Scanner' to the desktop"
} catch {
    Ok "Skipped (couldn't create the shortcut): $($_.Exception.Message)"
}

Write-Host "`nAll set. Scans are saved to $ProjectDir\isbns.csv" -ForegroundColor Green
$answer = Read-Host "Start the scanner now? (Y/n)"
if ($answer -eq "" -or $answer -match "^[Yy]") {
    & $VenvPython (Join-Path $ProjectDir "scanner.py")
}
