@echo off
setlocal
set "ROOT=C:\CDRSbase"
if not exist "%ROOT%\Runtime\Python\python.exe" (
  echo CDRS runtime is missing. Run INSTALL.bat first.
  pause
  exit /b 1
)
"%ROOT%\Runtime\Python\python.exe" "%ROOT%\app\main.py"
if errorlevel 1 pause
endlocal
