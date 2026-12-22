@echo off
setlocal
call "%~dp0Baslat.cmd" --kaggle %*
exit /b %errorlevel%
