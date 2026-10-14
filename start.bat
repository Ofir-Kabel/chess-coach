@echo off
rem Start Chess Coach (if not already running) and open it in the browser.
cd /d "%~dp0"
set URL=http://127.0.0.1:8000

curl -s -o nul %URL%/health && goto open

start "Chess Coach server - close to stop" /min .venv\Scripts\python.exe -m chess_coach.api

set /a tries=0
:wait
curl -s -o nul %URL%/health && goto open
set /a tries+=1
if %tries% geq 30 (
    echo Chess Coach did not start within 30 seconds. Check the "Chess Coach server" window for errors.
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
goto wait

:open
start "" %URL%
