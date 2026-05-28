@echo off
echo ============================================
echo  AEB CAD-to-ETABS Web App  v1.1
echo  AEB Engineering - Doha, Qatar
echo ============================================
echo.
echo  NO installation required.
echo  Uses Python standard library only.
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found.
    echo Please install Python 3.11+ from https://python.org
    pause
    exit /b 1
)

echo Starting server...
echo.
echo  Open your browser at:  http://localhost:8000
echo.
echo  Press Ctrl+C to stop.
echo.

cd /d "%~dp0"
python app.py

pause
