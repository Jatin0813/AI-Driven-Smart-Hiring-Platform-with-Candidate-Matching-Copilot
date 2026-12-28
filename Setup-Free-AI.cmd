@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title Recruitment Copilot - Free AI setup
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -u -m scripts.setup_free_ai
if errorlevel 1 goto error
pause
exit /b 0
:error
echo Setup stopped. Check the message above before trying again.
pause
exit /b 1
