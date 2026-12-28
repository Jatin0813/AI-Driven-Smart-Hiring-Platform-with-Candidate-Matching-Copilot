@echo off
setlocal
cd /d "%~dp0web" || exit /b 1
set NEXT_TELEMETRY_DISABLED=1
echo Building the local Next.js website. Stop the project before rebuilding.
call npm.cmd ci --no-audit --no-fund
if errorlevel 1 goto error
call npm.cmd run build
if errorlevel 1 goto error
echo Ready. Open Start-My-Project.cmd.
exit /b 0
:error
echo Build failed. Check the message above. Node.js and npm are required for a rebuild.
pause
exit /b 1
