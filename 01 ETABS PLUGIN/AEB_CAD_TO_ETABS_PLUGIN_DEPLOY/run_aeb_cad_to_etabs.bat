@echo off
setlocal

cd /d "%~dp0"

echo ============================================
echo  AEB CAD-to-ETABS Web App
echo  AEB Engineering - Doha, Qatar
echo ============================================
echo.

if not exist "%~dp0app.py" (
    echo ERROR: app.py not found in:
    echo %~dp0
    echo.
    pause
    exit /b 1
)

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found.
    echo Please install Python 3.11 or newer from https://python.org
    echo and make sure the python command is available on PATH.
    echo.
    pause
    exit /b 1
)

if not exist "%~dp0outputs" mkdir "%~dp0outputs"
if not exist "%~dp0uploads" mkdir "%~dp0uploads"

echo Starting server...
echo.
echo  Open your browser at: http://localhost:8000
echo.
echo  Press Ctrl+C to stop.
echo.

python app.py

pause
