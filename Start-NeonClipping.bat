@echo off
title NeonClipping (band karne ke liye ye window band karo)
if not defined NEONCLIPPING_PORT set NEONCLIPPING_PORT=8770

REM Include bundled portable FFmpeg if present
if exist "%~dp0ffmpeg\bin\ffmpeg.exe" set "PATH=%~dp0ffmpeg\bin;%PATH%"

REM 1. Ensure Ollama background server is running so AI model never gives an error
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
    powershell -NoProfile -Command "try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:11434/api/tags -TimeoutSec 1 | Out-Null}catch{Start-Process -FilePath '%LOCALAPPDATA%\Programs\Ollama\ollama.exe' -ArgumentList 'serve' -WindowStyle Hidden}"
)

REM 2. If NeonClipping is already running, just open the browser
powershell -NoProfile -Command "try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:%NEONCLIPPING_PORT%/healthz -TimeoutSec 2 | Out-Null; exit 0}catch{exit 1}"
if %errorlevel%==0 (
    start "" http://127.0.0.1:%NEONCLIPPING_PORT%
    exit /b 0
)

REM 3. First-time setup (if .venv or FFmpeg missing) OR direct launch
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
    if errorlevel 1 pause
    exit /b %errorlevel%
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
    if errorlevel 1 pause
    exit /b %errorlevel%
)
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:$env:NEONCLIPPING_PORT/healthz -TimeoutSec 2 | Out-Null; Start-Process http://127.0.0.1:$env:NEONCLIPPING_PORT; break}catch{Start-Sleep 1}}"
"%~dp0.venv\Scripts\python.exe" app.py
if errorlevel 1 pause
