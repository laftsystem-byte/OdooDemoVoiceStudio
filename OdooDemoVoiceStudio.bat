@echo off
chcp 65001 >nul
title OdooDemoVoiceStudio
cd /d "%~dp0"

if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python311;%LOCALAPPDATA%\Programs\Python\Python311\Scripts;%PATH%"
)
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe" (
    set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin;%PATH%"
)

REM Check Python first
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [!] Python غير موجود - جاري تشغيل سكربت التثبيت...
    echo.
    powershell -ExecutionPolicy Bypass -File "%~dp0Install-Prerequisites.ps1"
    exit /b
)

REM Check FFmpeg
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo.
    echo [!] FFmpeg غير موجود - جاري تشغيل سكربت التثبيت...
    echo.
    powershell -ExecutionPolicy Bypass -File "%~dp0Install-Prerequisites.ps1"
    exit /b
)

REM Check if venv exists
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo [*] اول مرة تشغيل - جاري اعداد البيئة...
    echo.
    powershell -ExecutionPolicy Bypass -File "%~dp0setup_env.ps1"
    if errorlevel 1 (
        echo [!] فشل اعداد البيئة
        pause
        exit /b
    )
)

REM Run the app
echo.
echo [*] Starting OdooDemoVoiceStudio...
echo.
".venv\Scripts\python.exe" -m app.main

if errorlevel 1 (
    echo.
    echo [!] حدث خطأ اثناء التشغيل
    pause
)
