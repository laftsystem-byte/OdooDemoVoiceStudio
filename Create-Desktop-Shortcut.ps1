# Create Desktop Shortcut for OdooDemoVoiceStudio
$ProjectPath = $PSScriptRoot
$ShortcutPath = [Environment]::GetFolderPath("Desktop") + "\OdooDemoVoiceStudio.lnk"

$WScriptShell = New-Object -ComObject WScript.Shell
$Shortcut = $WScriptShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = Join-Path $ProjectPath "OdooDemoVoiceStudio.bat"
$Shortcut.WorkingDirectory = $ProjectPath
$Shortcut.Description = "Egyptian Arabic Voiceover Generator"
$Shortcut.Save()

Write-Host "[OK] Desktop shortcut created: $ShortcutPath" -ForegroundColor Green
Write-Host ""
Write-Host "Double-click the shortcut on your Desktop to run the app!" -ForegroundColor Cyan
