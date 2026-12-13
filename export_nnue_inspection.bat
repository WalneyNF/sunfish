@echo off
setlocal
cd /d "%~dp0"
echo =====================================================
echo Sunfish NNUE - Exportar inspecao de pesos compactados
echo =====================================================
set /p NET=Informe o caminho completo do arquivo .sfnn: 
if not exist "%NET%" (
  echo Arquivo nao encontrado.
  pause
  exit /b 1
)
python "%~dp0export_nnue_inspection.py" "%NET%" --output "%~dp0neural_studio\nnue-inspection.json"
if errorlevel 1 (
  echo Falha ao inspecionar a rede. Verifique Python e arquivo .sfnn.
  pause
  exit /b 1
)
echo.
echo Abra neural_studio\nnue_weights.html e carregue neural_studio\nnue-inspection.json
start "" "%~dp0neural_studio\nnue_weights.html"
pause
endlocal
