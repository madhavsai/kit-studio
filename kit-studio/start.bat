@echo off
cd /d "%~dp0"
start "" /b cmd /c "timeout /t 5 >nul & start http://127.0.0.1:8076"
python -m uvicorn server:app --host 127.0.0.1 --port 8076
pause
