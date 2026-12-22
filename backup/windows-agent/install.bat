@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "REQ_FILE=%SCRIPT_DIR%\requirements.txt"
set "CFG_FILE=%SCRIPT_DIR%\agent_config.json"

echo ============================================================
echo   PeekPage Windows 11 Backup Agent - Installer Only
echo ============================================================
echo.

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
    echo Install Python 3.11+ from https://www.python.org/downloads/ and check "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

echo [OK] Using Python: %SYS_PY%
%SYS_PY% --version

if not exist "%VENV_PY%" (
    echo.
    echo [INFO] Creating dedicated virtual environment at "%VENV_DIR%"...
    %SYS_PY% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        echo.
        pause
        exit /b 1
    )
) else (
    echo [OK] Dedicated virtual environment already exists.
)

echo.
echo [INFO] Upgrading pip...
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip.
    echo.
    pause
    exit /b 1
)

echo.
echo [INFO] Installing requirements.txt...
"%VENV_PY%" -m pip install -r "%REQ_FILE%"
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies from "%REQ_FILE%".
    echo.
    pause
    exit /b 1
)

echo.
echo [INFO] Verifying critical dependencies...
"%VENV_PY%" -c "import fastapi, uvicorn, psutil, requests, pydantic, dotenv; print('[OK] All critical dependencies verified.')"
if errorlevel 1 (
    echo [ERROR] One or more dependencies failed to import.
    echo.
    pause
    exit /b 1
)

echo.
echo [INFO] Validating agent_config.json...
"%VENV_PY%" -c "import json, sys; json.load(open(sys.argv[1], encoding='utf-8')); print('[OK] Configuration JSON is valid.')" "%CFG_FILE%"
if errorlevel 1 (
    echo [ERROR] agent_config.json is missing or invalid JSON.
    echo.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Installation completed successfully!
echo   Run start_agent.bat or install_and_start.bat to start.
echo ============================================================
echo.
pause
exit /b 0
