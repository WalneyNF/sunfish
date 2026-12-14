@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo   ATUALIZAR SUNFISH NNUE TRAINING STUDIO
echo ==========================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $base='https://raw.githubusercontent.com/WalneyNF/sunfish/master/'; $files=@(@{u='training_studio_server.py';p='training_studio_server.py'},@{u='prepare_pgn_training.py';p='prepare_pgn_training.py'},@{u='start_neural_studio.bat';p='start_neural_studio.bat'},@{u='neural_studio/training.html';p='neural_studio/training.html'}); foreach($f in $files){$dest=Join-Path (Get-Location) $f.p; $dir=Split-Path $dest -Parent; New-Item -ItemType Directory -Force -Path $dir | Out-Null; Invoke-WebRequest -UseBasicParsing -Uri ($base+$f.u) -OutFile $dest; Write-Host ("Atualizado: " + $f.p) -ForegroundColor Green}"
if errorlevel 1 (
  echo.
  echo ERRO ao atualizar. Verifique sua conexao e tente novamente.
  pause
  exit /b 1
)
echo.
echo Atualizacao concluida. Seus datasets em training_runs nao foram alterados.
pause
endlocal
