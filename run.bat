@echo off
setlocal
cd /d "%~dp0"
set "LISTEN=127.0.0.1"
if "%~1"=="--lan" set "LISTEN=0.0.0.0"
if not defined FLOODSENTINEL_PYTHON if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python311\python.exe" set "FLOODSENTINEL_PYTHON=%USERPROFILE%\AppData\Local\Programs\Python\Python311\python.exe"
if not defined FLOODSENTINEL_PYTHON set "FLOODSENTINEL_PYTHON=python"
if exist .env (
    "%FLOODSENTINEL_PYTHON%" -B -m uvicorn backend.app.pilot:app --env-file .env --host %LISTEN% --port 8000
) else (
    "%FLOODSENTINEL_PYTHON%" -B -m uvicorn backend.app.pilot:app --host %LISTEN% --port 8000
)
exit /b %errorlevel%
