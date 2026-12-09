<# 
.SYNOPSIS
    OdooDemoVoiceStudio - Environment Setup Script
.DESCRIPTION
    Sets up the Python virtual environment and installs all dependencies.
    Handles common Windows issues with TTS packages gracefully.
.NOTES
    Run this script once before using the application.
#>

param(
    [switch]$GPU,          # Install CUDA-enabled PyTorch
    [switch]$SkipTTS,      # Skip TTS engine installation
    [switch]$Verbose       # Show verbose output
)

$ErrorActionPreference = "Continue"
$ProjectRoot = $PSScriptRoot
$VenvPath = Join-Path $ProjectRoot ".venv"
$RequirementsPath = Join-Path $ProjectRoot "requirements.txt"

# Colors for output
function Write-ColorOutput($ForegroundColor) {
    $fc = $host.UI.RawUI.ForegroundColor
    $host.UI.RawUI.ForegroundColor = $ForegroundColor
    if ($args) {
        Write-Output $args
    }
    $host.UI.RawUI.ForegroundColor = $fc
}

function Write-Header($text) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host " $text" -ForegroundColor Cyan
    Write-Host "========================================" -ForegroundColor Cyan
}

function Write-Step($text) {
    Write-Host "[*] $text" -ForegroundColor Yellow
}

function Write-Success($text) {
    Write-Host "[✓] $text" -ForegroundColor Green
}

function Write-Error($text) {
    Write-Host "[✗] $text" -ForegroundColor Red
}

function Write-Warning($text) {
    Write-Host "[!] $text" -ForegroundColor DarkYellow
}

function Write-Info($text) {
    Write-Host "    $text" -ForegroundColor Gray
}

# Check Python installation
function Test-PythonInstallation {
    Write-Step "Checking Python installation..."
    
    $pythonCmd = $null
    
    # Try different Python commands
    @("python", "python3", "py -3") | ForEach-Object {
        if (-not $pythonCmd) {
            try {
                $version = & $_ --version 2>&1
                if ($version -match "Python 3\.(10|11|12)") {
                    $pythonCmd = $_
                    Write-Success "Found: $version"
                }
            } catch {}
        }
    }
    
    if (-not $pythonCmd) {
        Write-Error "Python 3.10, 3.11, or 3.12 is required but not found."
        Write-Info "Download from: https://www.python.org/downloads/"
        Write-Info "Recommended: Python 3.11.x"
        return $null
    }
    
    return $pythonCmd
}

# Check FFmpeg installation
function Test-FFmpegInstallation {
    Write-Step "Checking FFmpeg installation..."
    
    $ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
    
    if ($ffmpeg) {
        $version = & ffmpeg -version 2>&1 | Select-Object -First 1
        Write-Success "Found: $version"
        return $true
    }
    
    # Check common locations
    $commonPaths = @(
        "C:\ffmpeg\bin\ffmpeg.exe",
        "C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\*\ffmpeg*\bin\ffmpeg.exe"
    )
    
    foreach ($path in $commonPaths) {
        $found = Get-Item $path -ErrorAction SilentlyContinue
        if ($found) {
            Write-Success "Found FFmpeg at: $($found.FullName)"
            Write-Warning "FFmpeg is not in PATH. Add to PATH for best experience."
            return $true
        }
    }
    
    Write-Warning "FFmpeg not found. Install with:"
    Write-Info "  winget install Gyan.FFmpeg"
    Write-Info "  OR download from: https://ffmpeg.org/download.html"
    Write-Info "The app will still run but video features require FFmpeg."
    return $false
}

# Create virtual environment
function New-VirtualEnvironment($pythonCmd) {
    Write-Step "Creating virtual environment..."
    
    if (Test-Path $VenvPath) {
        Write-Info "Virtual environment already exists at: $VenvPath"
        $response = Read-Host "Recreate it? (y/N)"
        if ($response -eq "y" -or $response -eq "Y") {
            Remove-Item -Recurse -Force $VenvPath
        } else {
            return $true
        }
    }
    
    try {
        & $pythonCmd -m venv $VenvPath
        if ($LASTEXITCODE -ne 0) {
            throw "venv creation failed"
        }
        Write-Success "Virtual environment created at: $VenvPath"
        return $true
    } catch {
        Write-Error "Failed to create virtual environment: $_"
        return $false
    }
}

# Activate virtual environment and get pip path
function Get-VenvPip {
    $pipPath = Join-Path $VenvPath "Scripts\pip.exe"
    if (Test-Path $pipPath) {
        return $pipPath
    }
    return $null
}

function Get-VenvPython {
    $pythonPath = Join-Path $VenvPath "Scripts\python.exe"
    if (Test-Path $pythonPath) {
        return $pythonPath
    }
    return $null
}

# Install core dependencies
function Install-CoreDependencies($pip) {
    Write-Step "Upgrading pip and installing core dependencies..."
    
    try {
        # Upgrade pip
        & $pip install --upgrade pip wheel setuptools
        
        # Install core packages
        Write-Info "Installing customtkinter..."
        & $pip install customtkinter pillow
        
        Write-Info "Installing audio packages..."
        & $pip install soundfile sounddevice numpy scipy pydub
        
        Write-Success "Core dependencies installed"
        return $true
    } catch {
        Write-Error "Failed to install core dependencies: $_"
        return $false
    }
}

# Install PyTorch
function Install-PyTorch($pip, $useGPU) {
    Write-Step "Installing PyTorch..."
    
    try {
        if ($useGPU) {
            Write-Info "Installing PyTorch with CUDA support..."
            & $pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu121
        } else {
            Write-Info "Installing PyTorch (CPU only)..."
            & $pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
        }
        
        Write-Success "PyTorch installed"
        return $true
    } catch {
        Write-Error "Failed to install PyTorch: $_"
        Write-Info "You can try manually: pip install torch torchaudio"
        return $false
    }
}

# Install TTS engines
function Install-TTSEngines($pip, $venvPython) {
    Write-Step "Installing TTS engines..."
    
    $engines = @()
    
    # Try Cairo-TTS
    Write-Info "Attempting to install cairo-tts..."
    try {
        & $pip install cairo-tts 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $engines += "cairo-tts"
            Write-Success "cairo-tts installed"
        }
    } catch {
        Write-Warning "cairo-tts not available: $_"
    }
    
    # Try Coqui TTS
    Write-Info "Attempting to install Coqui TTS (XTTS-v2)..."
    try {
        # Install dependencies first
        & $pip install librosa numba 2>&1 | Out-Null
        & $pip install TTS 2>&1
        if ($LASTEXITCODE -eq 0) {
            $engines += "TTS (XTTS-v2)"
            Write-Success "Coqui TTS installed"
        }
    } catch {
        Write-Warning "Coqui TTS installation had issues: $_"
        Write-Info "You can try: pip install TTS"
    }
    
    if ($engines.Count -eq 0) {
        Write-Warning "No TTS engines could be installed."
        Write-Info "The app will run with mock TTS for testing."
        Write-Info "To install manually:"
        Write-Info "  pip install cairo-tts    (for Egyptian Arabic)"
        Write-Info "  pip install TTS          (for XTTS-v2)"
    } else {
        Write-Success "Installed TTS engines: $($engines -join ', ')"
    }
    
    return $true
}

# Verify installation
function Test-Installation($venvPython) {
    Write-Step "Verifying installation..."
    
    $testScript = @"
import sys
print(f"Python: {sys.version}")

# Test imports
modules = {
    'customtkinter': 'CustomTkinter',
    'soundfile': 'SoundFile',
    'sounddevice': 'SoundDevice',
    'numpy': 'NumPy',
}

for mod, name in modules.items():
    try:
        __import__(mod)
        print(f"  [OK] {name}")
    except ImportError as e:
        print(f"  [MISSING] {name}: {e}")

# Test PyTorch
try:
    import torch
    cuda = torch.cuda.is_available()
    print(f"  [OK] PyTorch (CUDA: {cuda})")
except ImportError as e:
    print(f"  [MISSING] PyTorch: {e}")

# Test TTS
try:
    import cairo_tts
    print("  [OK] Cairo-TTS")
except ImportError:
    print("  [NOT INSTALLED] Cairo-TTS")

try:
    from TTS.api import TTS
    print("  [OK] Coqui TTS")
except ImportError:
    print("  [NOT INSTALLED] Coqui TTS")
"@
    
    $testFile = Join-Path $env:TEMP "test_install.py"
    $testScript | Out-File -FilePath $testFile -Encoding UTF8
    
    & $venvPython $testFile
    
    Remove-Item $testFile -ErrorAction SilentlyContinue
}

# Main setup
function Main {
    Write-Header "OdooDemoVoiceStudio Setup"
    Write-Host "Project Path: $ProjectRoot" -ForegroundColor Gray
    Write-Host ""
    
    # Check Python
    $pythonCmd = Test-PythonInstallation
    if (-not $pythonCmd) {
        exit 1
    }
    
    # Check FFmpeg
    Test-FFmpegInstallation
    
    # Create venv
    if (-not (New-VirtualEnvironment $pythonCmd)) {
        exit 1
    }
    
    $pip = Get-VenvPip
    $venvPython = Get-VenvPython
    
    if (-not $pip -or -not $venvPython) {
        Write-Error "Could not find pip/python in virtual environment"
        exit 1
    }
    
    # Install dependencies
    if (-not (Install-CoreDependencies $pip)) {
        exit 1
    }
    
    # Install PyTorch
    Install-PyTorch $pip $GPU
    
    # Install TTS engines (unless skipped)
    if (-not $SkipTTS) {
        Install-TTSEngines $pip $venvPython
    }
    
    # Verify
    Write-Header "Installation Verification"
    Test-Installation $venvPython
    
    # Done
    Write-Header "Setup Complete"
    Write-Success "To run the application:"
    Write-Host ""
    Write-Host "  .\run_app.ps1" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Or manually:" -ForegroundColor Gray
    Write-Host "  .\.venv\Scripts\Activate.ps1" -ForegroundColor Gray
    Write-Host "  python -m app.main" -ForegroundColor Gray
    Write-Host ""
    
    if (-not $GPU) {
        Write-Info "For GPU acceleration, reinstall with: .\setup_env.ps1 -GPU"
    }
}

# Run
Main
