@echo off
title SortWise Setup Helper
echo ====================================================
echo SortWise - Client Setup & Environment Verification
echo ====================================================
echo.

cd /d "%~dp0"

echo [1/4] Checking Python environment...
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python is not installed or not in your Windows PATH.
    echo Please install Python 3.10+ from https://www.python.org
    echo IMPORTANT: Make sure to check "Add python.exe to PATH" during installation.
    echo.
    goto end
)
python --version
echo [OK] Python is available.
echo.

echo [2/4] Installing Python backend dependencies...
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r backend/requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [WARNING] Some Python dependencies had installation warnings.
) else (
    echo [OK] Python dependencies verified.
)
echo.

echo [3/4] Checking Node.js and Desktop dependencies...
node --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    node --version
    if not exist "node_modules" (
        echo Installing root dependencies...
        call npm install
    )
    if not exist "desktop\node_modules" (
        echo Installing desktop shell dependencies...
        cd /d "%~dp0desktop"
        call npm install
        cd /d "%~dp0"
    )
    if not exist "dist\index.html" (
        echo Building frontend assets...
        call npm run build
    )
    echo [OK] Frontend and desktop dependencies ready.
) else (
    echo [NOTICE] Node.js not detected in PATH.
    echo If you want to use the native desktop window, install Node.js 18+ from https://nodejs.org
    echo If you already built the frontend, you can still run browser mode via launch-backend.bat.
)
echo.

echo [4/4] Checking local Ollama AI engine...
where ollama >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [NOTICE] Ollama was not found in PATH.
    echo For 100%% offline AI classification:
    echo   1. Download Ollama from: https://ollama.com
    echo   2. Open terminal and run: ollama pull llama3.2:3b
    echo   3. Start Ollama service:  ollama serve
    echo.
    echo *Note: SortWise will still run and use built-in heuristic matching even if Ollama is paused.
) else (
    echo [OK] Ollama is installed on this system.
    echo Verifying local model status:
    ollama list
)
echo.

echo ====================================================
echo Setup complete!
echo To run SortWise on this computer:
echo    Double-click: launch-desktop.bat
echo ====================================================
echo.

:end
pause
