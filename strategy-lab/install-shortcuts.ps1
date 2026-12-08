# Right-click > Run with PowerShell (or:  powershell -ExecutionPolicy Bypass -File install-shortcuts.ps1)
# Puts a "Strategy Lab" shortcut on your Desktop and, if you answer Y, starts the lab every time you log in to Windows.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$bat = Join-Path $here "start-lab.bat"
$sh = New-Object -ComObject WScript.Shell
function Make($path) { $l = $sh.CreateShortcut($path); $l.TargetPath = $bat; $l.WorkingDirectory = $here; $l.WindowStyle = 7; $l.Description = "Strategy Lab"; $l.Save() }
Make (Join-Path ([Environment]::GetFolderPath("Desktop")) "Strategy Lab.lnk")
Write-Host "Desktop shortcut created."
$a = Read-Host "Also start it automatically when you log in to Windows? (Y/N)"
if ($a -match '^[Yy]') { Make (Join-Path ([Environment]::GetFolderPath("Startup")) "Strategy Lab.lnk"); Write-Host "Will start at login (minimised). To undo, delete 'Strategy Lab' from shell:startup." }
