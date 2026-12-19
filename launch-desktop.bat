@echo off
title SortWise Desktop Launcher
echo ====================================================
echo Starting SortWise - Offline AI File Organizer
echo ====================================================
echo.

cd /d "%~dp0"
set ELECTRON_RUN_AS_NODE=

:: Start backend if not already running
echo Checking backend service on http://127.0.0.1:8000...
curl -s http://127.0.0.1:8000/api/health >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Starting SortWise Python Backend service...
    start "SortWise Backend" /min python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
    ping 127.0.0.1 -n 3 >nul
) else (
    echo Backend service is already running.
)

:: Launch Electron desktop shell
echo Launching SortWise Desktop application...
if exist "%~dp0desktop\node_modules\electron\dist\electron.exe" (
    start "" "%~dp0desktop\node_modules\electron\dist\electron.exe" "%~dp0desktop" --no-sandbox
) else (
    cd /d "%~dp0desktop"
    call npx electron . --no-sandbox
)

echo.
echo SortWise application is running.
