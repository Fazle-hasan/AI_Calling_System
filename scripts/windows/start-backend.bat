@echo off
cd /d "%~dp0..\..\backend"
call .venv\Scripts\activate.bat
python -m uvicorn src.main:app --host 0.0.0.0 --port 8000
pause
