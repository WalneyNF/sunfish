@echo off
setlocal
cd /d "%~dp0"
set /p SOURCE=Caminho do PGN, pasta ou ZIP:
if "%SOURCE%"=="" exit /b 1
python -m chess_archive.import_cli "%SOURCE%"
pause
