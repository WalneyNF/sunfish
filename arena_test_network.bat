@echo off
setlocal
cd /d "%~dp0"
set /p NET=Informe o caminho do arquivo .sfnn treinado: 
if not exist "%NET%" (echo Rede nao encontrada.&pause&exit /b 1)
set "SF_NET=%NET%"
python -u "%~dp0nnue_4k\sunfish_nnue.py"
endlocal
