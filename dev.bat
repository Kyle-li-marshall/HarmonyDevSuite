@echo off
REM HarmonyAINativeSUITE Windows launcher
REM Usage:
REM   dev.bat           — Start frontend + backend (web mode)
REM   dev.bat --backend — Backend only
REM   dev.bat --build   — Build frontend + production mode
REM   dev.bat --cli     — CLI mode (equivalent to suite.bat)
REM   dev.bat --install — Install all dependencies
setlocal

set REPO_DIR=%~dp0
set VENV_PYTHON=%REPO_DIR%.venv\Scripts\python.exe

REM Check prerequisites
where uv >nul 2>&1
if errorlevel 1 (
    echo [ERROR] uv not installed. Install: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm not installed. Please install Node.js 18+ from https://nodejs.org
    exit /b 1
)

REM Use venv Python if available, otherwise fall back to uv run
if exist "%VENV_PYTHON%" (
    "%VENV_PYTHON%" "%REPO_DIR%suite.py" %*
) else (
    REM First run: create venv first, then use suite.py
    echo [INFO] First run: creating virtual environment...
    uv sync --all-groups
    uv run python "%REPO_DIR%suite.py" %*
)

endlocal
