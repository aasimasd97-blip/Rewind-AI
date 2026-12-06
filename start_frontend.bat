@echo off
setlocal enabledelayedexpansion

set "REPO_ROOT=%~dp0"
if "%REPO_ROOT:~-1%"=="\" set "REPO_ROOT=%REPO_ROOT:~0,-1%"
set "FRONTEND_DIR=%REPO_ROOT%\frontend"

if not exist "%FRONTEND_DIR%\package.json" (
    echo [ERROR] Frontend directory not found at "%FRONTEND_DIR%".
    exit /b 1
)

if not exist "%FRONTEND_DIR%\node_modules" (
    echo [ERROR] Frontend dependencies not installed in "%FRONTEND_DIR%\node_modules".
    echo Run "cd frontend && npm install" first.
    exit /b 1
)

cd /d "%FRONTEND_DIR%"

echo ==================================================
echo   Rewind AI - Frontend Server Launcher
echo ==================================================
echo Frontend Dir    : %FRONTEND_DIR%
echo Application URL : http://127.0.0.1:5173
echo ==================================================

call npm run dev
if errorlevel 1 (
    echo [ERROR] Frontend dev server exited with an error.
    exit /b 1
)
