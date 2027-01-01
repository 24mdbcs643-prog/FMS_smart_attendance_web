@echo off
title FMS Group of Colleges - Smart Attendance System
cd /d "%~dp0"

echo ========================================================
echo   FMS Group of Colleges - Smart Attendance System
echo ========================================================
echo.

echo [1/3] Checking Python packages...
py -c "import flask, pymysql, dotenv, qrcode, requests, authlib" 2>nul
if errorlevel 1 (
    echo [INFO] Installing dependencies from requirements.txt...
    py -m pip install -r requirements.txt
    echo.
)

echo [2/3] Checking MySQL connection and database setup...
py scripts\check_setup.py
if errorlevel 1 (
    echo.
    echo [STOPPED] Setup could not finish. Please fix the message above and run start_app.bat again.
    pause
    exit /b 1
)

echo.
echo [3/3] Opening browser at http://127.0.0.1:5000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:5000"

echo Starting Flask server... (Keep this window open while using the website)
py app.py

echo.
echo Server stopped. Press any key to close.
pause >nul
