<#
.SYNOPSIS
    OdooDemoVoiceStudio - Application Launcher
.DESCRIPTION
    Activates the virtual environment and launches the application.
#>

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$VenvPath = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $VenvPath "Scripts\python.exe"
$VenvActivate = Join-Path $VenvPath "Scripts\Activate.ps1"

# Check if venv exists
if (-not (Test-Path $VenvPython)) {
    Write-Host "[!] Virtual environment not found." -ForegroundColor Yellow
    Write-Host "    Run setup_env.ps1 first to set up the environment." -ForegroundColor Gray
    Write-Host ""
    
    $response = Read-Host "Run setup now? (Y/n)"
    if ($response -ne "n" -and $response -ne "N") {
        & (Join-Path $ProjectRoot "setup_env.ps1")
    }
    
    if (-not (Test-Path $VenvPython)) {
        Write-Host "[X] Setup incomplete. Exiting." -ForegroundColor Red
        exit 1
    }
}

# Set console encoding for Arabic support
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"

# Change to project directory
Set-Location $ProjectRoot

# Activate and run
Write-Host "[*] Starting OdooDemoVoiceStudio..." -ForegroundColor Cyan
Write-Host ""

try {
    # Run the application
    & $VenvPython -m app.main
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[!] Application exited with code: $LASTEXITCODE" -ForegroundColor Yellow
    }
} catch {
    Write-Host ""
    Write-Host "[X] Error: $_" -ForegroundColor Red
    Write-Host ""
    Write-Host "If this is an import error, try running setup_env.ps1 again." -ForegroundColor Gray
    pause
}
