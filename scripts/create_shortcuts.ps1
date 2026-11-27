$WshShell = New-Object -ComObject WScript.Shell
$DesktopPath = [Environment]::GetFolderPath('Desktop')
$ShortcutPath = Join-Path $DesktopPath "AyurSutra.lnk"

# Desktop Shortcut
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = "d:\DL\AyurSutra.exe"
$Shortcut.WorkingDirectory = "d:\DL"
$Shortcut.IconLocation = "d:\DL\AyurSutra.ico"
$Shortcut.Description = "AyurSutra Clinical Workstation Launcher"
$Shortcut.Save()

# Project Folder Shortcut
$FolderShortcutPath = "d:\DL\AyurSutra - Launch.lnk"
$FolderShortcut = $WshShell.CreateShortcut($FolderShortcutPath)
$FolderShortcut.TargetPath = "d:\DL\AyurSutra.exe"
$FolderShortcut.WorkingDirectory = "d:\DL"
$FolderShortcut.IconLocation = "d:\DL\AyurSutra.ico"
$FolderShortcut.Description = "Launch AyurSutra Platform"
$FolderShortcut.Save()

Write-Host "Created Desktop Shortcut at: $ShortcutPath"
Write-Host "Created Project Shortcut at: $FolderShortcutPath"
