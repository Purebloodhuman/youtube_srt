@echo off
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at backend\.venv
    echo Please run: python -m venv backend\.venv ^&^& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    pause
    exit /b 1
)

for /f %%P in ('backend\.venv\Scripts\python.exe -c "import socket; s=socket.socket(); p=next((port for port in range(8000, 8100) if s.connect_ex(('127.0.0.1', port)) != 0), 8000); s.close(); print(p)"') do set PORT=%%P

echo.
echo ============================================================
echo   SubForge SRT Studio (Midnight Bento Glass)
echo   URL: http://127.0.0.1:%PORT%
echo ============================================================
echo.

start "" "http://127.0.0.1:%PORT%"
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port %PORT%
