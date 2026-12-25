$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'CDRS Video Catalog.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($shortcutPath)
$link.TargetPath = 'C:\CDRSbase\Runtime\Python\pythonw.exe'
$link.Arguments = '"C:\CDRSbase\app\main.py"'
$link.WorkingDirectory = 'C:\CDRSbase\app'
$link.IconLocation = "$env:SystemRoot\System32\shell32.dll, 167"
$link.Description = 'CDRS - local video catalogue'
$link.Save()
