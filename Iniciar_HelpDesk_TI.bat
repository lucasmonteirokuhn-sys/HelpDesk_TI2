@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
    start "" "http://127.0.0.1:8000"
    py -3 app.py
) else (
    start "" "http://127.0.0.1:8000"
    python app.py
)
pause
