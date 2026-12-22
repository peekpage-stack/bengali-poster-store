@echo off
setlocal EnableExtensions

set "PID_FILE=%LOCALAPPDATA%\PeekPageBackupAgent\agent.pid"

echo ========================================
echo   Stop PeekPage Windows Backup Agent
echo ========================================
echo.

if not exist "%PID_FILE%" (
    echo [INFO] No running agent PID file found at:
    echo        "%PID_FILE%"
    echo If the agent window is open, press Ctrl+C inside it.
    echo.
    pause
    exit /b 0
)

set /p AGENT_PID=<"%PID_FILE%"
if not defined AGENT_PID (
    echo [WARNING] PID file is empty. Removing stale PID file.
    del /q "%PID_FILE%" >nul 2>&1
    pause
    exit /b 0
)

rem Verify the PID actually belongs to PeekPage windows-agent\main.py before stopping
powershell -NoProfile -Command "$pidNum = [int]'%AGENT_PID%'; $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $pidNum) -ErrorAction SilentlyContinue; if (-not $p) { Write-Host '[INFO] Process is no longer running. Removing stale PID file.'; exit 2 }; if ($p.CommandLine -match 'windows-agent.*main\.py') { Stop-Process -Id $pidNum -Force; Write-Host ('[OK] Stopped PeekPage Backup Agent (PID ' + $pidNum + ').'); exit 0 } else { Write-Host '[WARNING] Refusing to stop PID %AGENT_PID%: does not match PeekPage windows-agent main.py.'; exit 3 }"
set "STOP_RC=%ERRORLEVEL%"

if "%STOP_RC%"=="0" del /q "%PID_FILE%" >nul 2>&1
if "%STOP_RC%"=="2" del /q "%PID_FILE%" >nul 2>&1

echo.
pause
exit /b 0
