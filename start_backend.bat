@echo off
setlocal enabledelayedexpansion

set "REPO_ROOT=%~dp0"
if "%REPO_ROOT:~-1%"=="\" set "REPO_ROOT=%REPO_ROOT:~0,-1%"
cd /d "%REPO_ROOT%"

set "VENV_PY=%REPO_ROOT%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    echo [ERROR] Python virtual environment not found at "%VENV_PY%".
    echo Run scripts\setup.ps1 first.
    exit /b 1
)

echo ==================================================
echo   Rewind AI - Backend Server Launcher
echo ==================================================
echo Project Root : %REPO_ROOT%
echo Backend URL  : http://127.0.0.1:8000
echo Swagger Docs : http://127.0.0.1:8000/docs
echo ==================================================

"%VENV_PY%" -c "import sys; sys.path.insert(0, 'backend'); from app.database.session import init_db; init_db()"
if errorlevel 1 (
    echo [ERROR] Backend preflight / database initialization failed.
    exit /b 1
)

"%VENV_PY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
if errorlevel 1 (
    echo [ERROR] Backend server exited with an error.
    exit /b 1
)
