@echo off
setlocal
cd /d "%~dp0"

rem ---- find Python ----
set "PY=py"
where py >nul 2>nul || set "PY=python"
where %PY% >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.11+ from python.org
    echo         and tick "Add python.exe to PATH" during installation.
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
