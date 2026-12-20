@echo off
title NoteForge Pro — Local AI Study Notes Studio
echo ======================================================
echo   NoteForge Pro (100%% Local / Offline Mode)
echo ======================================================
echo.
set CONDA_PY=C:\Users\aksha\anaconda3\envs\noteforge\python.exe
if not exist "%CONDA_PY%" (
    echo [ERROR] Conda env "noteforge" not found at %CONDA_PY%
    pause
    exit /b 1
)
echo [1/2] Checking frontend build...
if not exist "%~dp0frontend\dist\index.html" (
    echo Building frontend...
    pushd "%~dp0frontend"
    call npm.cmd run build
    popd
)
echo [2/2] Starting FastAPI server on http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
"%CONDA_PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause
