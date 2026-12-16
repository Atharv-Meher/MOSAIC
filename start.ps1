<#
.SYNOPSIS
    Starts MOSAIC 2.0 (FastAPI Backend + Next.js Workbench).
.DESCRIPTION
    Ensures .env and frontend dependencies exist, launches the API on port 8000
    and the Next.js UI on port 3000, and stops both cleanly on exit.
#>

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

if (-not (Test-Path (Join-Path $RootDir ".env"))) {
    Copy-Item (Join-Path $RootDir ".env.example") (Join-Path $RootDir ".env")
    Write-Host "[MOSAIC] Created .env from .env.example" -ForegroundColor Cyan
}

$WebDir = Join-Path $RootDir "apps\web"
if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
    Write-Host "[MOSAIC] Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $WebDir
    & npm.cmd install
    Pop-Location
}

Write-Host "[MOSAIC] Starting FastAPI backend on http://localhost:8000 ..." -ForegroundColor Green
$ApiProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "services.api.app:app", "--host", "0.0.0.0", "--port", "8000" `
    -WorkingDirectory $RootDir `
    -PassThru -NoNewWindow

Write-Host "[MOSAIC] Starting MOSAIC background worker ..." -ForegroundColor Green
$WorkerProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "services.worker.main" `
    -WorkingDirectory $RootDir `
    -PassThru -NoNewWindow

Write-Host "[MOSAIC] Starting Next.js workbench on http://localhost:3000 ..." -ForegroundColor Green
$WebProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory $WebDir `
    -PassThru -NoNewWindow

Write-Host ""
Write-Host "  MOSAIC 2.0 is running:" -ForegroundColor Yellow
Write-Host "    Workbench UI : http://localhost:3000"
Write-Host "    API Docs     : http://localhost:8000/docs"
Write-Host "    Health Check : http://localhost:8000/health/ready"
Write-Host "    Worker       : active (services.worker.main)"
Write-Host ""
Write-Host "  Press Ctrl+C to stop all services." -ForegroundColor DarkGray

try {
    while (-not $ApiProc.HasExited -and -not $WorkerProc.HasExited -and -not $WebProc.HasExited) {
        Start-Sleep -Seconds 1
    }
}
finally {
    Write-Host "`n[MOSAIC] Shutting down services..." -ForegroundColor Cyan
    if (-not $ApiProc.HasExited) { Stop-Process -Id $ApiProc.Id -Force -ErrorAction SilentlyContinue }
    if (-not $WorkerProc.HasExited) { Stop-Process -Id $WorkerProc.Id -Force -ErrorAction SilentlyContinue }
    if (-not $WebProc.HasExited) { Stop-Process -Id $WebProc.Id -Force -ErrorAction SilentlyContinue }
}
