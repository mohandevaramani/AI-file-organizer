@echo off
title SortWise Backend Server
echo ====================================================
echo Starting SortWise Local Backend Service
echo Endpoint: http://127.0.0.1:8000
echo ====================================================
echo.

cd /d "%~dp0"
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
pause
