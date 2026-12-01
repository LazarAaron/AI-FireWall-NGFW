param(
    [switch]$NoBrowser,
    [switch]$SmokeTest
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path "$RepoRoot" ".venv\Scripts\python.exe"
$FrontendDir = Join-Path "$RepoRoot" "frontend"
$NodeModules = Join-Path "$FrontendDir" "node_modules"

if (-not (Test-Path -LiteralPath "$VenvPython")) {
    Write-Error "Virtual environment not found at .venv. Run .\scripts\setup_windows.ps1 first."
    exit 1
}
if (-not (Test-Path -LiteralPath "$NodeModules")) {
    Write-Error "Frontend dependencies not found at frontend\node_modules. Run .\scripts\setup_windows.ps1 first."
    exit 1
}

$Stage1Model = Join-Path "$RepoRoot" "ml\experiments\v2\final_evaluation\candidate_models\v2_stage1_full_15_portable\xgb_classifier.json"
$Stage2Model = Join-Path "$RepoRoot" "ml\experiments\v2\final_evaluation\candidate_models\v2_stage2_B_tuned.joblib"
if (-not (Test-Path -LiteralPath "$Stage1Model") -or -not (Test-Path -LiteralPath "$Stage2Model")) {
    Write-Error "Required ML model artifacts are missing. Verify ml/experiments/v2/final_evaluation/candidate_models/ or run .\scripts\setup_windows.ps1."
    exit 1
}

# Verify WebSocket library is installed before launching Uvicorn
& "$VenvPython" -c "import websockets" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error "WebSocket library ('websockets') is missing in .venv. Re-run .\scripts\setup_windows.ps1."
    exit 1
}

function Test-PortInUse {
    param([int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        $connected = $async.AsyncWaitHandle.WaitOne(250, $false)
        if ($connected -and $client.Connected) {
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

if (Test-PortInUse -Port 8000) {
    Write-Error "Port 8000 is already in use on 127.0.0.1. Stop the existing backend process and retry."
    exit 1
}
if (Test-PortInUse -Port 5173) {
    Write-Error "Port 5173 is already in use on 127.0.0.1. Stop the existing frontend process and retry."
    exit 1
}

$BackendOutLog = Join-Path $env:TEMP "ngfw_backend_stdout.log"
$BackendErrLog = Join-Path $env:TEMP "ngfw_backend_stderr.log"
$FrontendOutLog = Join-Path $env:TEMP "ngfw_frontend_stdout.log"
$FrontendErrLog = Join-Path $env:TEMP "ngfw_frontend_stderr.log"

$BackendProc = $null
$FrontendProc = $null

function Stop-ChildProcesses {
    if ($FrontendProc -and -not $FrontendProc.HasExited) {
        try { & taskkill /PID $FrontendProc.Id /T /F 2>$null | Out-Null } catch {}
    }
    if ($BackendProc -and -not $BackendProc.HasExited) {
        try { & taskkill /PID $BackendProc.Id /T /F 2>$null | Out-Null } catch {}
    }
}

try {
    Write-Host "Starting Aurora Command Backend on http://127.0.0.1:8000 ..."
    $BackendProc = Start-Process -FilePath "$VenvPython" `
        -ArgumentList @("-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000") `
        -WorkingDirectory "$RepoRoot" `
        -RedirectStandardOutput "$BackendOutLog" `
        -RedirectStandardError "$BackendErrLog" `
        -NoNewWindow -PassThru

    Write-Host "Starting Aurora Command Frontend on http://127.0.0.1:5173 ..."
    $NpmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
    if (-not $NpmCmd) { $NpmCmd = Get-Command npm -ErrorAction Stop }
    $FrontendProc = Start-Process -FilePath $NpmCmd.Source `
        -ArgumentList @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5173") `
        -WorkingDirectory "$FrontendDir" `
        -RedirectStandardOutput "$FrontendOutLog" `
        -RedirectStandardError "$FrontendErrLog" `
        -NoNewWindow -PassThru

    # Poll backend /health for genuine ML readiness (up to 45s)
    $BackendReady = $false
    for ($i = 0; $i -lt 90; $i++) {
        if ($BackendProc.HasExited) {
            Write-Host "ERROR: Backend exited early with code $($BackendProc.ExitCode)." -ForegroundColor Red
            if (Test-Path "$BackendErrLog") { Get-Content "$BackendErrLog" -Tail 30 }
            exit 1
        }
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
            if ($health.status -eq "ok" -and $health.ml_engine_ready -eq $true) {
                $BackendReady = $true
                break
            }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $BackendReady) {
        Write-Host "ERROR: Backend ML engine did not become ready in time." -ForegroundColor Red
        if (Test-Path "$BackendErrLog") { Get-Content "$BackendErrLog" -Tail 30 }
        exit 1
    }

    # Poll frontend Vite server (up to 20s)
    $FrontendReady = $false
    for ($i = 0; $i -lt 40; $i++) {
        if ($FrontendProc.HasExited) {
            Write-Host "ERROR: Frontend exited early with code $($FrontendProc.ExitCode)." -ForegroundColor Red
            if (Test-Path "$FrontendErrLog") { Get-Content "$FrontendErrLog" -Tail 30 }
            exit 1
        }
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:5173/" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $FrontendReady = $true
                break
            }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $FrontendReady) {
        Write-Host "ERROR: Frontend did not become ready in time." -ForegroundColor Red
        exit 1
    }

    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Cyan
    Write-Host "  AI-Driven NGFW - Aurora Command is READY" -ForegroundColor Green
    Write-Host "  Dashboard URL: http://127.0.0.1:5173/" -ForegroundColor White
    Write-Host "  Backend API:   http://127.0.0.1:8000/docs" -ForegroundColor White
    Write-Host "  Press Ctrl+C to stop both services cleanly." -ForegroundColor Yellow
    Write-Host "==========================================================" -ForegroundColor Cyan

    if (-not $NoBrowser -and -not $SmokeTest -and $env:NGFW_NO_BROWSER -ne "1") {
        Start-Process "http://127.0.0.1:5173/"
    }

    if ($SmokeTest) {
        Write-Host "Smoke test verified both services ready. Shutting down..."
        exit 0
    }

    while (-not $BackendProc.HasExited -and -not $FrontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
    Write-Host "One of the child services stopped unexpectedly. Cleaning up..." -ForegroundColor Yellow
    exit 1
} finally {
    Stop-ChildProcesses
    Write-Host "Stopped Aurora Command backend and frontend."
}
