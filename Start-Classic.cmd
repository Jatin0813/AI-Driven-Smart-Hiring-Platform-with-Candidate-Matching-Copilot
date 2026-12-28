@echo off
setlocal
call "%~dp0Start-My-Project.cmd" --streamlit %*
exit /b %errorlevel%
