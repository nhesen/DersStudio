@echo off
setlocal
call "%~dp0..\Baslat.cmd" --full
exit /b %errorlevel%
