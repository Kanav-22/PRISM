@echo off
:: start_prism.cmd - launch PRISM on the lab PC (Windows).
:: Run from the repo root: deploy\start_prism.cmd
:: For auto-start on login: add a Task Scheduler entry (see docs/deployment_runbook.md).

setlocal

:: ------------------------------------------------------------------
:: Locate Python. Prefer venv inside the repo; fall back to system.
:: ------------------------------------------------------------------
set REPO=%~dp0..
if exist "%REPO%\.venv\Scripts\python.exe" (
    set PYTHON=%REPO%\.venv\Scripts\python.exe
) else (
    set PYTHON=python
)

:: ------------------------------------------------------------------
:: Activate the virtual environment if present.
:: ------------------------------------------------------------------
if exist "%REPO%\.venv\Scripts\activate.bat" (
    call "%REPO%\.venv\Scripts\activate.bat"
)

:: ------------------------------------------------------------------
:: Change to repo root so all package imports resolve correctly.
:: ------------------------------------------------------------------
cd /d "%REPO%"

:: ------------------------------------------------------------------
:: Set storage backend to postgres when SUPABASE_DB_URL is available.
:: The .env file is loaded by the Python process via python-dotenv.
:: PRISM_STORAGE_BACKEND overrides config.storage.backend at runtime.
:: ------------------------------------------------------------------
:: (No need to set it here; .env is auto-loaded by api/main.py.)

echo [PRISM] Starting server...
echo [PRISM] Open http://127.0.0.1:8000 in a browser (or the LAN IP if host=0.0.0.0).
echo [PRISM] Press Ctrl-C to stop.
echo.

%PYTHON% -m api.main

endlocal
