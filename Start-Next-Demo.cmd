@echo off
setlocal
call "%~dp0Start-Demo.cmd" --next %*
exit /b %errorlevel%
