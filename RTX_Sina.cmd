@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
title DersStudio - RTX
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONNOUSERSITE=1"
set "PIP_NO_CACHE_DIR=1"
set "DERS_LOW_VRAM=1"
if not exist "DersStudio_Profil.zip" (
  echo DersStudio_Profil.zip faylini RTX_Sina.cmd ile eyni qovluga qoyun.
  pause
  exit /b 1
)
echo DersStudio - RTX. Ilk acilisda proqram fayllari yuklenir.
call Baslat.cmd --setup-only
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -X utf8 -u -m scripts.rtx_test
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
