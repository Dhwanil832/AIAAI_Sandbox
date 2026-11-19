@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

:: Project root = folder containing this script (no trailing backslash)
set PROJECT=%~dp0
if "%PROJECT:~-1%"=="\" set PROJECT=%PROJECT:~0,-1%

:: Find the safety-chatbot conda env (first match wins)
set ENV=
if exist "%USERPROFILE%\AppData\Local\anaconda3\envs\safety-chatbot\Scripts\uvicorn.exe" set ENV=%USERPROFILE%\AppData\Local\anaconda3\envs\safety-chatbot
if not defined ENV if exist "%USERPROFILE%\.conda\envs\safety-chatbot\Scripts\uvicorn.exe" set ENV=%USERPROFILE%\.conda\envs\safety-chatbot
if not defined ENV if exist "C:\ProgramData\anaconda3\envs\safety-chatbot\Scripts\uvicorn.exe" set ENV=C:\ProgramData\anaconda3\envs\safety-chatbot
if not defined ENV (
    echo ERROR: could not find the safety-chatbot conda env with uvicorn installed.
    pause
    exit /b 1
)

:: 0. Kill existing instances to prevent duplicates
taskkill /F /IM qdrant.exe /T >nul 2>&1
taskkill /F /IM minio.exe /T >nul 2>&1
taskkill /F /IM ollama.exe /T >nul 2>&1

:: 1. Ollama
start "Ollama" /min cmd /k "ollama serve"

:: 2. Qdrant
start "Qdrant" /min cmd /k "C:\qdrant\qdrant.exe"

:: 3. MinIO
start "MinIO" /min cmd /k "C:\minio\minio.exe server C:\minio\data --console-address :9001"

:: Wait for infrastructure to be ready
timeout /t 6 /nobreak >nul

:: 4. Backend — call uvicorn directly from conda env (no activate needed)
start "Backend" /min cmd /k "cd /d %PROJECT%\backend && %ENV%\Scripts\uvicorn.exe main:app --port 8000"

:: Wait for backend to seed DB
timeout /t 6 /nobreak >nul

:: 5. Frontend
start "Frontend" /min cmd /k "cd /d %PROJECT%\frontend && npm run dev"
