@echo off
setlocal EnableExtensions

cd /d "%~dp0.."
set "ROOT=%CD%"

if not exist "%ROOT%\.venv\Scripts\python.exe" (
    echo First launch: initializing project-local Python environment...
    call "%ROOT%\scripts\setup-windows.bat"
    if errorlevel 1 (
        echo.
        echo Setup failed.
        pause
        exit /b 1
    )
)

echo Starting Mijia Assistant in console mode...
echo Working directory: %ROOT%
echo.

"%ROOT%\.venv\Scripts\python.exe" -m mijia_assistant %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo Mijia Assistant exited with code %EXIT_CODE%.
    echo Log file: %ROOT%\data\logs\app.log
    pause
)

exit /b %EXIT_CODE%
