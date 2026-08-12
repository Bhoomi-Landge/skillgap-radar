@echo off
REM Start backend (API) then frontend (UI)
cd /d "%~dp0backend"
if not exist venv (
  python -m venv venv
  call venv\Scripts\activate
  pip install -r requirements.txt
) else (
  call venv\Scripts\activate
)
start "DTM API" cmd /k python app.py
cd /d "%~dp0frontend"
if not exist node_modules (
  call npm install
)
start "DTM UI" cmd /k npm run dev
echo.
echo API  http://127.0.0.1:5050
echo UI   http://127.0.0.1:5173
echo.
pause
