@echo off
setlocal
cd /d "%~dp0"

rem ---- find Python (the Microsoft Store stub fails --version, so test by running it) ----
set "PY="
py --version >nul 2>nul && set "PY=py"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
    echo [ERROR] Python is not installed on this PC.
    echo         Install Python 3.11+ from python.org and tick
    echo         "Add python.exe to PATH" during installation,
    echo         or install Python from the Microsoft Store.
    echo         Then double-click run.bat again.
    pause
    exit /b 1
)

rem ---- create venv on first run ----
if not exist .venv (
    echo Creating virtual environment (first run only^)...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat

echo Installing/updating dependencies...
python -m pip install -q --upgrade pip >nul 2>nul
pip install -q --no-cache-dir -r requirements.txt
if errorlevel 1 (
    echo Retrying with a purged download cache...
    pip cache purge >nul 2>nul
    pip install --no-cache-dir -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed. Check your internet connection
        echo         and the messages above. If a hash-mismatch error repeats, an
        echo         antivirus or proxy may be intercepting downloads.
        pause
        exit /b 1
    )
)

rem ---- first-run config ----
if not exist .env (
    copy .env.example .env >nul
    echo Created .env from .env.example.
    echo Edit .env to add your GARMIN_EMAIL and GARMIN_PASSWORD, then for the
    echo first Garmin login run:  python -m app.cli.garmin_login
)

if not exist data mkdir data

if "%PORT%"=="" set PORT=8765

echo.
echo Starting AI Running Coach at http://localhost:%PORT%
echo Keep this window open while using the app. Press CTRL+C to stop.
echo.
start "" http://localhost:%PORT%
python -m uvicorn app.main:app --host 0.0.0.0 --port %PORT%

echo.
echo Server stopped (or failed to start - see messages above).
pause
