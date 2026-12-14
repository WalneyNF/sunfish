@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo   SUNFISH NNUE - TRAINING STUDIO
echo ==========================================
echo.
echo Iniciando servidor local...
echo Endereco: http://127.0.0.1:8765/training.html
start "" http://127.0.0.1:8765/training.html
python training_studio_server.py
if errorlevel 1 (
  echo.
  echo Falha ao iniciar. Verifique se Python esta instalado.
  pause
)
endlocal
