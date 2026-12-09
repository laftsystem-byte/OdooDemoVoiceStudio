<#
.SYNOPSIS
    تثبيت المتطلبات الأساسية لـ OdooDemoVoiceStudio
.DESCRIPTION
    يفحص ويثبت Python و FFmpeg تلقائياً على Windows
#>

$ErrorActionPreference = "Continue"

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

# Check if running as admin (needed for some installations)
function Test-Admin {
    $currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($currentUser)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Check if winget is available
function Test-Winget {
    return (Get-Command winget -ErrorAction SilentlyContinue) -ne $null
}

Write-Header "OdooDemoVoiceStudio - تثبيت المتطلبات"

# ==========================================
# 1. Check/Install Python
# ==========================================
Write-Step "فحص Python..."

$pythonInstalled = $false
$pythonVersion = $null

# Try to find Python
foreach ($cmd in @("python", "python3", "py")) {
    try {
        $version = & $cmd --version 2>&1
        if ($version -match "Python 3\.(10|11)") {
            $pythonInstalled = $true
            $pythonVersion = $version
            Write-Success "Python موجود: $version"
            break
        } elseif ($version -match "Python 3\.12") {
            Write-Warning "Python 3.12 موجود لكن Coqui TTS لا يدعمه"
            Write-Warning "سيتم تثبيت Python 3.11..."
        }
    } catch {}
}

if (-not $pythonInstalled) {
    Write-Step "تثبيت Python 3.11..."
    
    if (Test-Winget) {
        Write-Host "    جاري التثبيت عبر winget..." -ForegroundColor Gray
        winget install Python.Python.3.11 --accept-package-agreements --accept-source-agreements
        
        if ($LASTEXITCODE -eq 0) {
            Write-Success "تم تثبيت Python 3.11"
            Write-Warning "أعد تشغيل PowerShell ثم شغل هذا السكربت مرة أخرى"
        } else {
            Write-Error "فشل تثبيت Python"
            Write-Host ""
            Write-Host "حمّل Python 3.11 يدوياً من:" -ForegroundColor Yellow
            Write-Host "https://www.python.org/downloads/release/python-3119/" -ForegroundColor Cyan
        }
    } else {
        Write-Warning "winget غير موجود"
        Write-Host ""
        Write-Host "حمّل Python 3.11 يدوياً من:" -ForegroundColor Yellow
        Write-Host "https://www.python.org/downloads/release/python-3119/" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "تأكد من تفعيل 'Add Python to PATH' أثناء التثبيت!" -ForegroundColor Red
    }
}

# ==========================================
# 2. Check/Install FFmpeg
# ==========================================
Write-Host ""
Write-Step "فحص FFmpeg..."

$ffmpegInstalled = (Get-Command ffmpeg -ErrorAction SilentlyContinue) -ne $null

if ($ffmpegInstalled) {
    $ffmpegVersion = & ffmpeg -version 2>&1 | Select-Object -First 1
    Write-Success "FFmpeg موجود: $ffmpegVersion"
} else {
    Write-Step "تثبيت FFmpeg..."
    
    if (Test-Winget) {
        Write-Host "    جاري التثبيت عبر winget..." -ForegroundColor Gray
        winget install Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
        
        if ($LASTEXITCODE -eq 0) {
            Write-Success "تم تثبيت FFmpeg"
            
            # Add to PATH for current session
            $ffmpegPath = "C:\ffmpeg\bin"
            if (Test-Path $ffmpegPath) {
                $env:PATH += ";$ffmpegPath"
            }
        } else {
            Write-Error "فشل تثبيت FFmpeg"
        }
    } else {
        Write-Warning "winget غير موجود"
        Write-Host ""
        Write-Host "حمّل FFmpeg يدوياً من:" -ForegroundColor Yellow
        Write-Host "https://www.gyan.dev/ffmpeg/builds/" -ForegroundColor Cyan
        Write-Host ""
        Write-Host "بعد التحميل:" -ForegroundColor Yellow
        Write-Host "1. فك الضغط إلى C:\ffmpeg" -ForegroundColor Gray
        Write-Host "2. أضف C:\ffmpeg\bin إلى PATH" -ForegroundColor Gray
    }
}

# ==========================================
# 3. Summary
# ==========================================
Write-Header "الملخص"

$pythonOK = $false
$ffmpegOK = $false

# Re-check Python
foreach ($cmd in @("python", "python3", "py")) {
    try {
        $version = & $cmd --version 2>&1
        if ($version -match "Python 3\.(10|11)") {
            $pythonOK = $true
            break
        }
    } catch {}
}

# Re-check FFmpeg
$ffmpegOK = (Get-Command ffmpeg -ErrorAction SilentlyContinue) -ne $null

if ($pythonOK) {
    Write-Success "Python 3.10/3.11 ✓"
} else {
    Write-Error "Python 3.10/3.11 ✗ - يحتاج تثبيت"
}

if ($ffmpegOK) {
    Write-Success "FFmpeg ✓"
} else {
    Write-Error "FFmpeg ✗ - يحتاج تثبيت"
}

Write-Host ""

if ($pythonOK -and $ffmpegOK) {
    Write-Success "كل المتطلبات موجودة!"
    Write-Host ""
    Write-Host "الخطوة التالية - شغّل:" -ForegroundColor Yellow
    Write-Host "    .\setup_env.ps1" -ForegroundColor Cyan
    Write-Host ""
} else {
    Write-Warning "بعض المتطلبات ناقصة"
    Write-Host ""
    Write-Host "بعد تثبيتها، أعد تشغيل PowerShell وشغّل:" -ForegroundColor Yellow
    Write-Host "    .\Install-Prerequisites.ps1" -ForegroundColor Cyan
    Write-Host ""
}

Read-Host "اضغط Enter للإغلاق"
