@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating a local Python environment for Recruitment Copilot...
  python -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -c "import streamlit, fastapi, requests, sqlalchemy, pymupdf, docx, rapidfuzz, pdfplumber, psycopg, openai, pydantic_settings, multipart" >nul 2>&1
if errorlevel 1 (
  echo Installing the app's packages. Internet access is needed on the first run.
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m scripts.run_studio_demo %*
if errorlevel 1 goto error
exit /b 0
:error
echo Check the message above. Setup instructions are in README.md.
pause
exit /b 1
