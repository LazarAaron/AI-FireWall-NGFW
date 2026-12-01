param(
    [switch]$NonInteractive,
    [switch]$RecreateVenv,
    [switch]$ForceReinstall
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath "$RepoRoot"

$Arch = $env:PROCESSOR_ARCHITECTURE
if (-not $Arch) { $Arch = "unknown" }
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Aurora Command Setup - Windows ($Arch)" -ForegroundColor Cyan
Write-Host "  Project Root: $RepoRoot" -ForegroundColor Gray
Write-Host "==========================================================" -ForegroundColor Cyan

function Refresh-SessionPath {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $combined = @($machinePath, $userPath) | Where-Object { $_ }
    if ($combined.Count -gt 0) {
        $env:Path = ($combined -join ";")
    }
}

function Test-WingetAvailable {
    $cmd = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $cmd) { return $false }
    try {
        $null = & $cmd.Source --version 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-Python313 {
    $candidates = @()

    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        try {
            $exe = & $pyLauncher.Source -3.13 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path -LiteralPath $exe.Trim())) {
                $candidates += $exe.Trim()
            }
        } catch {}
    }

    foreach ($name in @("python3.13", "python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source) {
            $candidates += $cmd.Source
        }
    }

    $knownPaths = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        "C:\Program Files\Python313\python.exe",
        "C:\Python313\python.exe"
    )
    foreach ($kp in $knownPaths) {
        if ($kp -and (Test-Path -LiteralPath $kp)) {
            $candidates += $kp
        }
    }

    foreach ($cand in ($candidates | Select-Object -Unique)) {
        try {
            $ok = & "$cand" -c "import sys; print(int(sys.version_info[:2] == (3, 13)))" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ok.Trim() -eq "1") {
                return $cand
            }
        } catch {}
    }
    return $null
}

function Find-Node22 {
    $candidates = @()
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if ($nodeCmd -and $nodeCmd.Source) {
        $candidates += $nodeCmd.Source
    }
    $knownNodes = @(
        "C:\Program Files\nodejs\node.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\nodejs\node.exe")
    )
    foreach ($kn in $knownNodes) {
        if ($kn -and (Test-Path -LiteralPath $kn)) {
            $candidates += $kn
        }
    }

    foreach ($cand in ($candidates | Select-Object -Unique)) {
        try {
            $ver = (& "$cand" -v 2>$null).Trim()
            if ($LASTEXITCODE -eq 0 -and $ver -match "^v22\.") {
                $nodeDir = Split-Path -Parent $cand
                $npmCmd = Join-Path $nodeDir "npm.cmd"
                if (-not (Test-Path -LiteralPath $npmCmd)) {
                    $npmFound = Get-Command npm.cmd -ErrorAction SilentlyContinue
                    if (-not $npmFound) { $npmFound = Get-Command npm -ErrorAction SilentlyContinue }
                    if ($npmFound) { $npmCmd = $npmFound.Source }
                }
                if ($npmCmd -and (Test-Path -LiteralPath $npmCmd)) {
                    return @{ Node = $cand; Npm = $npmCmd; Version = $ver }
                }
            }
        } catch {}
    }
    return $null
}

function Request-UserApproval {
    param([string]$PromptText)
    if ($NonInteractive) { return $false }
    $reply = Read-Host "$PromptText [y/N]"
    return ($reply -match "^(?i:y|yes)$")
}

$WingetOk = Test-WingetAvailable

# [1/7] Python 3.13 detection & optional approved bootstrap
Write-Host "[1/7] Checking Python 3.13..."
$PythonExe = Find-Python313
if (-not $PythonExe) {
    $anyPy = Get-Command python -ErrorAction SilentlyContinue
    if ($anyPy) {
        $foundVer = (& $anyPy.Source --version 2>$null)
        Write-Host "[UNSUPPORTED] Found $foundVer, but Aurora Command requires Python 3.13 (pinned wheels)." -ForegroundColor Yellow
    } else {
        Write-Host "[MISSING] Python 3.13 was not found on PATH or standard install locations." -ForegroundColor Yellow
    }

    if ($NonInteractive) {
        Write-Error "Python 3.13 is required. In non-interactive mode, install Python 3.13 first (winget install -e --id Python.Python.3.13 or https://www.python.org/downloads/) and re-run."
        exit 1
    }

    if ($WingetOk -and (Request-UserApproval "Install Python 3.13 automatically via winget (Python.Python.3.13)?")) {
        Write-Host "Installing Python 3.13 via winget..."
        & winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) {
            Write-Error "winget installation of Python 3.13 failed (exit $LASTEXITCODE). Download manually from https://www.python.org/downloads/."
            exit 1
        }
        Refresh-SessionPath
        $PythonExe = Find-Python313
        if (-not $PythonExe) {
            Write-Host "[ACTION REQUIRED] Python 3.13 was installed, but the current terminal cannot locate it yet." -ForegroundColor Yellow
            Write-Host "Close this PowerShell window, open a new PowerShell window, and re-run: .\scripts\setup_windows.ps1"
            exit 1
        }
    } else {
        Write-Host "[ACTION REQUIRED] Install Python 3.13 from https://www.python.org/downloads/ (check 'Add python.exe to PATH') and re-run .\scripts\setup_windows.ps1." -ForegroundColor Yellow
        if ($WingetOk) {
            Write-Host "  Or run: winget install -e --id Python.Python.3.13"
        }
        exit 1
    }
}
$PyVerStr = (& "$PythonExe" --version 2>$null).Trim()
Write-Host "[PASS] $PyVerStr found ($PythonExe)" -ForegroundColor Green

# [2/7] Node.js 22 & npm detection
Write-Host "[2/7] Checking Node.js 22 and npm..."
$NodeInfo = Find-Node22
if (-not $NodeInfo) {
    $anyNode = Get-Command node -ErrorAction SilentlyContinue
    if ($anyNode) {
        $foundNodeVer = (& $anyNode.Source -v 2>$null)
        Write-Host "[UNSUPPORTED] Found Node.js $foundNodeVer, but Node.js 22 LTS is required (.nvmrc)." -ForegroundColor Yellow
    } else {
        Write-Host "[MISSING] Node.js 22 LTS and npm were not found." -ForegroundColor Yellow
    }

    if ($NonInteractive) {
        Write-Error "Node.js 22 LTS is required. Install Node.js 22 from https://nodejs.org/ and re-run."
        exit 1
    }

    if ($WingetOk -and (Request-UserApproval "Attempt to install Node.js 22 via winget (OpenJS.NodeJS.22)?")) {
        & winget install -e --id OpenJS.NodeJS.22 --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $NodeInfo = Find-Node22
        if (-not $NodeInfo) {
            Write-Host "[ACTION REQUIRED] Node.js 22 could not be resolved in this session. Open a new terminal or install Node.js 22 LTS from https://nodejs.org/ and re-run .\scripts\setup_windows.ps1." -ForegroundColor Yellow
            exit 1
        }
    } else {
        Write-Host "[ACTION REQUIRED] Install Node.js 22 LTS from https://nodejs.org/ and re-run .\scripts\setup_windows.ps1." -ForegroundColor Yellow
        exit 1
    }
}
$NpmVer = (& $NodeInfo.Npm --version 2>$null).Trim()
Write-Host "[PASS] Node.js $($NodeInfo.Version) found" -ForegroundColor Green
Write-Host "[PASS] npm $NpmVer available" -ForegroundColor Green

# [3/7] Virtual environment creation / validation
Write-Host "[3/7] Preparing project-local .venv..."
$VenvDir = Join-Path "$RepoRoot" ".venv"
$VenvPython = Join-Path "$VenvDir" "Scripts\python.exe"

$NeedCreateVenv = $false
if ($RecreateVenv -and (Test-Path -LiteralPath "$VenvDir")) {
    Write-Host "Recreating .venv as requested..."
    Remove-Item -Recurse -Force -LiteralPath "$VenvDir"
    $NeedCreateVenv = $true
} elseif (-not (Test-Path -LiteralPath "$VenvPython")) {
    $NeedCreateVenv = $true
} else {
    $venvOk = $false
    try {
        $vCheck = & "$VenvPython" -c "import sys; print(int(sys.version_info[:2] == (3, 13)))" 2>$null
        $null = & "$VenvPython" -m pip --version 2>$null
        if ($LASTEXITCODE -eq 0 -and $vCheck.Trim() -eq "1") {
            $venvOk = $true
        }
    } catch {}
    if (-not $venvOk) {
        Write-Host "[WARN] Existing .venv is corrupted or wrong Python version." -ForegroundColor Yellow
        if ($NonInteractive -or (Request-UserApproval "Recreate .venv cleanly without touching project data?")) {
            Remove-Item -Recurse -Force -LiteralPath "$VenvDir"
            $NeedCreateVenv = $true
        } else {
            Write-Error "Cannot continue with corrupted .venv. Re-run with -RecreateVenv."
            exit 1
        }
    }
}

if ($NeedCreateVenv) {
    & "$PythonExe" -m venv "$VenvDir"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath "$VenvPython")) {
        Write-Error "Failed to create virtual environment at .venv."
        exit 1
    }
}
Write-Host "[PASS] Project-local .venv ready" -ForegroundColor Green

# [4/7] Backend dependency installation (requirements.txt)
Write-Host "[4/7] Checking/installing Python runtime dependencies from requirements.txt..."
$EnvAlreadyValid = $false
if (-not $ForceReinstall) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $null = & "$VenvPython" (Join-Path "$RepoRoot" "scripts\check_environment.py") 2>&1
        if ($LASTEXITCODE -eq 0) {
            $EnvAlreadyValid = $true
        }
    } catch {} finally {
        $ErrorActionPreference = $prevEap
    }
}

if (-not $EnvAlreadyValid) {
    & "$VenvPython" -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to upgrade pip inside .venv. Check internet connectivity and retry."
        exit 1
    }
    & "$VenvPython" -m pip install -r (Join-Path "$RepoRoot" "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to install requirements.txt into .venv. Check network/PyPI access and retry."
        exit 1
    }
}
Write-Host "[PASS] Python dependencies installed" -ForegroundColor Green

# [5/7] Frontend dependency installation (npm ci)
Write-Host "[5/7] Installing frontend dependencies via npm ci..."
$FrontendDir = Join-Path "$RepoRoot" "frontend"
$NodeModulesDir = Join-Path "$FrontendDir" "node_modules"
$SkipNpmCi = $false
if (-not $ForceReinstall -and (Test-Path -LiteralPath (Join-Path "$NodeModulesDir" ".package-lock.json"))) {
    Push-Location -LiteralPath "$FrontendDir"
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $null = & $NodeInfo.Npm ls --depth=0 2>&1
        if ($LASTEXITCODE -eq 0) { $SkipNpmCi = $true }
    } catch {} finally {
        $ErrorActionPreference = $prevEap
        Pop-Location
    }
}

if (-not $SkipNpmCi) {
    Push-Location -LiteralPath "$FrontendDir"
    try {
        & $NodeInfo.Npm ci
        if ($LASTEXITCODE -ne 0) {
            Write-Error "npm ci failed in frontend/. Check network/npm cache and retry."
            exit 1
        }
    } finally {
        Pop-Location
    }
}
Write-Host "[PASS] Frontend dependencies installed" -ForegroundColor Green

# [6/7] Environment & artifact integrity verification
Write-Host "[6/7] Verifying environment, WebSockets, and model SHA-256 checksums..."
& "$VenvPython" (Join-Path "$RepoRoot" "scripts\check_environment.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Environment or model artifact verification failed. See errors above."
    exit 1
}
Write-Host "[PASS] Stage 1 model verified" -ForegroundColor Green
Write-Host "[PASS] Stage 2 model verified" -ForegroundColor Green

# [7/7] CPU inference smoke test
Write-Host "[7/7] Running CPU-only inference verification..."
& "$VenvPython" (Join-Path "$RepoRoot" "scripts\verify_portability.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "CPU inference portability check failed."
    exit 1
}
Write-Host "[PASS] CPU inference passed" -ForegroundColor Green

Write-Host ""
Write-Host "[READY] Installation complete" -ForegroundColor Green
Write-Host "Launch Aurora Command with one command:"
Write-Host "  .\scripts\run_windows.ps1"
Write-Host "  (Optional: pass -NoBrowser to skip opening your browser automatically)"
