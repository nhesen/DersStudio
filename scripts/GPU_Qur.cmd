@echo off
setlocal
call "%~dp0..\Baslat.cmd" --full --cuda
exit /b %errorlevel%
