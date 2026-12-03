@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo  Australian Powerball Analytics Workbench
echo ============================================
echo.

REM Pick a Python launcher (py -3, then python, then python3).
set "PYCMD="
where py >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD (
    where python >nul 2>nul && set "PYCMD=python"
)
if not defined PYCMD (
    echo [ERROR] Python was not found on PATH.
    echo Install Python 3.12 or newer from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)

REM Create a local virtual environment on first run.
if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment .venv ...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/3] Using existing virtual environment.
)

echo [2/3] Installing / checking dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. Check your internet connection.
    pause
    exit /b 1
)

echo [3/3] Starting the workbench at http://127.0.0.1:8501
echo.
echo  Keep this window open while you use the app.
echo  Close it (or press Ctrl+C) to stop the server.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py ^
    --server.address 127.0.0.1 ^
    --server.port 8501 ^
    --browser.gatherUsageStats false

echo.
echo Server stopped.
pause
