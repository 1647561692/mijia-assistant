@echo off
setlocal EnableExtensions

cd /d "%~dp0.."
set "ROOT=%CD%"

if not exist "%ROOT%\.venv\Scripts\pythonw.exe" (
    echo First launch: initializing project-local Python environment...
    call "%ROOT%\scripts\setup-windows.bat"
    if errorlevel 1 (
        echo.
        echo Setup failed. Please run scripts\run-windows-debug.bat and check the error message.
        pause
        exit /b 1
    )
)

if not exist "%ROOT%\data\logs" mkdir "%ROOT%\data\logs"

start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m mijia_assistant
exit /b 0
