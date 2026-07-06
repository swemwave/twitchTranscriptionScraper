@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Twitch Transcript - First-time setup
echo ==========================================
echo.

where py >nul 2>&1
if errorlevel 1 (
    echo Python was not found.
    echo Install Python 3.10, 3.11, or 3.12 from https://www.python.org/downloads/
    echo During installation, enable "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating the local Python environment...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo Could not create the Python environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

echo Updating pip...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo pip could not be updated.
    pause
    exit /b 1
)

echo Installing the application...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation failed. Check the messages above.
    pause
    exit /b 1
)

echo.
echo Setup complete.
echo Double-click run_windows.bat to open the app.
pause
