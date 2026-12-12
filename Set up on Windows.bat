@echo off
rem Sets up Screen Recognition on Windows. Double-click to run. Needs the internet once.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python isn't installed yet. Get it from https://www.python.org/downloads/
  echo Then double-click this file again.
  pause
  exit /b 1
)
if not exist ".venv-windows\Scripts\pythonw.exe" py -3 -m venv .venv-windows
if errorlevel 1 goto failed
".venv-windows\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Screen Recognition.lnk');$s.TargetPath=(Resolve-Path '.venv-windows\Scripts\pythonw.exe').Path;$s.Arguments='-m screenrecognition';$s.WorkingDirectory=(Get-Location).Path;$s.Save()"
if errorlevel 1 goto failed
echo.
echo Done. Start Screen Recognition from the shortcut on your desktop.
pause
exit /b 0
:failed
echo.
echo Something went wrong. The message above says what.
pause
exit /b 1
