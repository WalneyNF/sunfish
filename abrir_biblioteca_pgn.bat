@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (echo Python nao encontrado no PATH.& pause & exit /b 1)
python -c "import chess.pgn" >nul 2>nul
if errorlevel 1 (
  echo Instalando python-chess...
  python -m pip install chess==1.9.4
  if errorlevel 1 (echo Falha ao instalar dependencia.& pause & exit /b 1)
)
echo Iniciando Biblioteca PGN Sunfish...
python -m chess_archive.server
pause
