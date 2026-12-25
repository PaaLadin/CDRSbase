@echo off
setlocal EnableExtensions
set "ROOT=C:\CDRSbase"
set "PYVER=3.14.11"
set "PYPLATFORM=amd64"
set "PYURL=https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe"
set "PYHASH=6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae"
if not defined PROCESSOR_ARCHITEW6432 if /i "%PROCESSOR_ARCHITECTURE%"=="x86" (
  set "PYPLATFORM=win32"
  set "PYURL=https://www.python.org/ftp/python/3.14.11/python-3.14.11.exe"
  set "PYHASH=b25337568e107d111c8129b66fb1fb2f264e45149dc4979da00c3212eb670577"
)
set "PYDIR=%ROOT%\Runtime\Python"
set "TEMPINSTALL=%TEMP%\cdrs-python-%PYVER%-%PYPLATFORM%.exe"

powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent()); if($p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}"
if errorlevel 1 (
  echo Requesting administrator permission...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'cmd.exe' -ArgumentList '/c ""%~f0""' -Verb RunAs"
  exit /b
)

if not exist "%ROOT%" mkdir "%ROOT%"
if not exist "%ROOT%\app" mkdir "%ROOT%\app"
if not exist "%ROOT%\Runtime" mkdir "%ROOT%\Runtime"

if not exist "%~dp0app\main.py" (
  echo ERROR: app\main.py was not found next to INSTALL.bat.
  pause
  exit /b 2
)

robocopy "%~dp0app" "%ROOT%\app" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo ERROR: Could not copy application files.
  pause
  exit /b 3
)

if exist "%PYDIR%\python.exe" if exist "%PYDIR%\pythonw.exe" (
  "%PYDIR%\python.exe" -c "import tkinter, sqlite3; print('runtime-ok')" >nul 2>&1
  if not errorlevel 1 goto :runtime_ready
)

echo Downloading Python %PYVER% from python.org...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri '%PYURL%' -OutFile '%TEMPINSTALL%'"
if errorlevel 1 (
  echo ERROR: Python download failed. Check the Internet connection and try again.
  pause
  exit /b 4
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$h=(Get-FileHash -LiteralPath '%TEMPINSTALL%' -Algorithm SHA256).Hash.ToLowerInvariant(); if($h -ne '%PYHASH%'){Write-Error 'Python installer SHA256 mismatch'; exit 10}"
if errorlevel 1 (
  del /q "%TEMPINSTALL%" >nul 2>&1
  echo ERROR: Downloaded installer failed its SHA256 check.
  pause
  exit /b 5
)

if not exist "%PYDIR%" mkdir "%PYDIR%"
echo Installing private Python runtime...
"%TEMPINSTALL%" /quiet InstallAllUsers=1 TargetDir="%PYDIR%" AssociateFiles=0 Include_exe=1 Include_lib=1 Include_pip=0 Include_tcltk=1 Include_launcher=0 Include_doc=0 Include_test=0 PrependPath=0 Shortcuts=0
if errorlevel 1 (
  echo ERROR: Python installation failed.
  pause
  exit /b 6
)
del /q "%TEMPINSTALL%" >nul 2>&1

:runtime_ready
if not exist "%PYDIR%\pythonw.exe" (
  echo ERROR: pythonw.exe is missing from the private runtime.
  pause
  exit /b 9
)

"%PYDIR%\python.exe" -c "import tkinter, sqlite3; print('runtime-ok')" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python or Tkinter is not available after installation.
  pause
  exit /b 7
)

if not exist "%ROOT%\app\main.py" (
  echo ERROR: Application files are missing.
  pause
  exit /b 8
)

echo Preparing writable database and log folders...
"%PYDIR%\python.exe" -c "import pathlib,subprocess; r=pathlib.Path(r'C:\CDRSbase'); d=r/'\u0411\u0430\u0437\u0430'; l=r/'\u041b\u043e\u0433\u0438'; (d/'\u0420\u0435\u0437\u0435\u0440\u0432\u043d\u044b\u0435 \u043a\u043e\u043f\u0438\u0438').mkdir(parents=True,exist_ok=True); l.mkdir(parents=True,exist_ok=True); [subprocess.run(['icacls.exe',str(p),'/grant','*S-1-5-32-545:(OI)(CI)M','/T','/C'],check=True,capture_output=True) for p in (d,l)]"
if errorlevel 1 (
  echo ERROR: Could not prepare writable database folders.
  pause
  exit /b 10
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_shortcut.ps1"
if errorlevel 1 (
  echo WARNING: Desktop shortcut could not be created. Use C:\CDRSbase\START.bat.
) else (
  echo Desktop shortcut created.
)

copy /y "%~dp0app\START.bat" "%ROOT%\START.bat" >nul

echo.
echo CDRS is installed in C:\CDRSbase
 echo Database and backups will be stored in C:\CDRSbase\
 echo Run the desktop shortcut named CDRS Video Catalog.
echo.
pause
endlocal
