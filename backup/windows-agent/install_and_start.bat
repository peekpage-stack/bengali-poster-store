@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "REQ_FILE=%SCRIPT_DIR%\requirements.txt"
set "CFG_FILE=%SCRIPT_DIR%\agent_config.json"
set "MAIN_PY=%SCRIPT_DIR%\main.py"

echo ========================================
echo        PEEKPAGE BACKUP ENGINE
echo       One-Click Setup ^& Startup
echo ========================================
echo.

rem 1. Detect Python 3
set "SYS_PY="
where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1 && set "SYS_PY=py -3"
)
if not defined SYS_PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        python --version >nul 2>&1 && set "SYS_PY=python"
    )
)
if not defined SYS_PY (
    echo [ERROR] Python 3 is not installed or not in PATH.
    echo Please install Python 3.11+ from https://www.python.org/downloads/
    echo and check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('%SYS_PY% --version 2^>^&1') do echo [OK] Python environment detected (%%V)

rem 2. Create dedicated virtual environment if missing
if not exist "%VENV_PY%" (
    echo [INFO] Creating dedicated virtual environment...
    %SYS_PY% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment at "%VENV_DIR%".
        echo.
        pause
        exit /b 1
    )
)
echo [OK] Virtual environment ready

rem 3. Install dependencies only if missing
"%VENV_PY%" -c "import fastapi, uvicorn, psutil, requests, pydantic, dotenv" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Upgrading pip...
    "%VENV_PY%" -m pip install --upgrade pip
    if errorlevel 1 (
        echo [ERROR] Failed to upgrade pip. Check your internet connection and retry.
        echo.
        pause
        exit /b 1
    )
    echo [INFO] Installing dependencies from requirements.txt...
    "%VENV_PY%" -m pip install -r "%REQ_FILE%"
    if errorlevel 1 (
        echo [ERROR] Dependency installation failed. Engine was NOT started.
        echo.
        pause
        exit /b 1
    )
) else (
    echo [OK] Required dependencies already installed
)

rem 4. Verify critical imports
"%VENV_PY%" -c "import fastapi, uvicorn, psutil, requests, pydantic, dotenv" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Dependency verification failed. Run install.bat to inspect errors.
    echo.
    pause
    exit /b 1
)
echo [OK] Dependencies verified

rem 5. Validate agent_config.json
if not exist "%CFG_FILE%" (
    echo [ERROR] Configuration file missing: "%CFG_FILE%"
    echo.
    pause
    exit /b 1
)
"%VENV_PY%" -c "import json, sys; json.load(open(sys.argv[1], encoding='utf-8'))" "%CFG_FILE%" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] agent_config.json contains invalid JSON.
    echo.
    pause
    exit /b 1
)
echo [OK] Configuration validated

rem 6. Check external Windows backup tools (Restic, pg_dump, pg_restore — NOT in requirements.txt)
echo.
"%VENV_PY%" -c "import sys; sys.path.insert(0, r'%SCRIPT_DIR%'); from windows_tools import print_tool_readiness_report; print_tool_readiness_report()"

rem 7. Start the agent (generates fresh temporary 6-digit pairing token in memory)
echo [INFO] Starting Windows Backup Agent (keep this window open)...
echo.
"%VENV_PY%" "%MAIN_PY%"
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" (
    echo [ERROR] PeekPage Backup Engine stopped with exit code %EXIT_CODE%.
) else (
    echo [INFO] PeekPage Backup Engine stopped cleanly.
)
pause
exit /b %EXIT_CODE%
