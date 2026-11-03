@echo off
cd /d "%~dp0"
echo Servidor en http://localhost:8000/  (Ctrl+C para detener)
".venv\Scripts\python.exe" run_waitress.py
pause
