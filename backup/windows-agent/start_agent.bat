@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
cd /d "%SCRIPT_DIR%"

set "VENV_PY=%SCRIPT_DIR%\.venv\Scripts\python.exe"
set "MAIN_PY=%SCRIPT_DIR%\main.py"

echo ========================================
echo        PEEKPAGE BACKUP ENGINE
echo ========================================
echo.

if not exist "%VENV_PY%" (
    echo [ERROR] Dedicated virtual environment not found at "%SCRIPT_DIR%\.venv".
    echo Double-click install_and_start.bat or run install.bat first.
    echo.
    pause
    exit /b 1
)

if not exist "%MAIN_PY%" (
    echo [ERROR] Agent script missing: "%MAIN_PY%".
    echo.
    pause
    exit /b 1
)

"%VENV_PY%" -c "import fastapi, uvicorn, psutil, requests, pydantic, dotenv" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Missing required dependencies in "%SCRIPT_DIR%\.venv".
    echo Run install.bat or install_and_start.bat to install them.
    echo.
    pause
    exit /b 1
)

"%VENV_PY%" "%MAIN_PY%"
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" (
    echo [ERROR] Windows Backup Agent exited with error code %EXIT_CODE%.
) else (
    echo [INFO] Windows Backup Agent stopped cleanly.
)
pause
exit /b %EXIT_CODE%
