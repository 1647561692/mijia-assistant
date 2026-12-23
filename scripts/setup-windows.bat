@echo off
setlocal EnableExtensions

cd /d "%~dp0.."
set "ROOT=%CD%"
set "UV_EXE="

where uv >nul 2>nul
if not errorlevel 1 (
    set "UV_EXE=uv"
    goto uv_ready
)

if exist "%USERPROFILE%\.local\bin\uv.exe" (
    set "UV_EXE=%USERPROFILE%\.local\bin\uv.exe"
    goto uv_ready
)

echo [1/4] uv was not found. Installing uv for the current user...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
if exist "%USERPROFILE%\.local\bin\uv.exe" (
    set "UV_EXE=%USERPROFILE%\.local\bin\uv.exe"
) else (
    echo.
    echo uv installation failed. Please install uv manually from https://docs.astral.sh/uv/ and run this script again.
    exit /b 1
)

:uv_ready
echo [2/4] Installing project-local Python 3.12...
set "UV_PYTHON_INSTALL_DIR=%ROOT%\.python"
"%UV_EXE%" python install 3.12 --install-dir "%ROOT%\.python"
if errorlevel 1 exit /b 1

echo [3/4] Creating .venv and installing dependencies...
"%UV_EXE%" venv --python 3.12 "%ROOT%\.venv" --clear
if errorlevel 1 exit /b 1

"%UV_EXE%" pip install --python "%ROOT%\.venv\Scripts\python.exe" -e "%ROOT%"
if errorlevel 1 exit /b 1

echo [4/4] Verifying installation...
"%ROOT%\.venv\Scripts\python.exe" -c "import PySide6, mijia_assistant"
if errorlevel 1 (
    echo.
    echo Installation verification failed.
    exit /b 1
)

echo.
echo Setup completed: %ROOT%\.venv
exit /b 0
