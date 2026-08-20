@echo off
REM suite.bat — HarmonyAINativeSUITE CLI wrapper for Windows
REM Usage:
REM   suite.bat scenario list
REM   suite.bat --json task create --scenario ... --agent opencode --source ... --target ...
REM   suite.bat serve
REM   suite.bat version

set REPO_DIR=%~dp0
set BACKEND_DIR=%REPO_DIR%Platform\backend

uv run --directory "%BACKEND_DIR%" python -m cli %*
