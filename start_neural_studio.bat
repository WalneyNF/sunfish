@echo off
setlocal
cd /d "%~dp0"
echo Iniciando Sunfish Neural Studio...
echo Abra no navegador: http://127.0.0.1:8765
start "" http://127.0.0.1:8765
python -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0neural_studio"
endlocal
