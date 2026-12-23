@echo off
setlocal
cd /d "%~dp0"

rem Launch the overlay with the windowed Python interpreter so no console stays open.
where pyw >nul 2>nul
if %ERRORLEVEL%==0 (
  start "" pyw -3 "%~dp0overlay.pyw" %*
  exit /b 0
)

where pythonw >nul 2>nul
if %ERRORLEVEL%==0 (
  start "" pythonw "%~dp0overlay.pyw" %*
  exit /b 0
)

echo Python 3 was not found.
echo Install Python 3 from https://www.python.org/downloads/
echo On the installer, enable "tcl/tk and IDLE" and "Add python.exe to PATH".
pause
exit /b 1
