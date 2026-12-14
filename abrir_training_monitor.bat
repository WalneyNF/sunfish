@echo off
setlocal
cd /d "%~dp0"
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8765/training_monitor.html"
python -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0neural_studio"
