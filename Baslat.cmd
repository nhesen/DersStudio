@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
if errorlevel 1 (
  echo.
  echo Xeta oldu. Yuxaridaki mesaja ve docs\SETUP.md faylina baxin.
  pause
  exit /b 1
)
