@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title Recruitment Copilot - My project
echo Starting Recruitment Copilot with your saved accounts and profiles...
if not exist "recruitment_copilot.db" (
  echo Your original database is missing from this folder. No database was created.
  goto error
)
if not exist ".venv\Scripts\python.exe" (
  echo Preparing the local Python environment...
  python -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -c "from importlib.util import find_spec; import sys; sys.exit(any(find_spec(name) is None for name in 'streamlit fastapi uvicorn requests sqlalchemy pymupdf docx rapidfuzz pdfplumber psycopg openai pydantic_settings multipart dotenv pandas'.split()))"
if errorlevel 1 (
  echo Installing missing packages. This step needs internet access.
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m scripts.run_original %*
if errorlevel 1 goto error
exit /b 0
:error
echo Check the message above. Your project folder is "%~dp0"
if /i not "%~1"=="--check" pause
exit /b 1
