@echo off
setlocal
cd /d "%~dp0"
title Sunfish - Treinamento com PGN
echo ==========================================================
echo SUNFISH NNUE - TREINAR COM SUAS PARTIDAS PGN
echo ==========================================================
echo.
set /p PGN=Arquivo PGN ou pasta com PGNs: 
if not exist "%PGN%" (echo Caminho nao encontrado.&pause&exit /b 1)
set /p SF= Caminho completo do stockfish.exe: 
if not exist "%SF%" (echo Stockfish nao encontrado.&pause&exit /b 1)
set /p DEPTH=Profundidade Stockfish [10]: 
if "%DEPTH%"=="" set DEPTH=10
set /p MAX=Maximo de posicoes [20000]: 
if "%MAX%"=="" set MAX=20000
set /p EPOCHS=Epocas de treinamento [5]: 
if "%EPOCHS%"=="" set EPOCHS=5
set /p THREADS=Threads CPU [2]: 
if "%THREADS%"=="" set THREADS=2
set /p HASH=Hash Stockfish MB [256]: 
if "%HASH%"=="" set HASH=256
set /p NAME=Nome do experimento [pgn_experiment]: 
if "%NAME%"=="" set NAME=pgn_experiment
set "EXP=training_runs\%NAME%"
if not exist "%EXP%" mkdir "%EXP%"
echo.
echo [1/3] Preparando ambiente...
python -c "import chess,torch" >nul 2>&1
if errorlevel 1 (
  echo Instalando dependencias Python...
  python -m pip install chess==1.9.4
  if errorlevel 1 goto :error
  python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  if errorlevel 1 goto :error
)
where zstd >nul 2>&1
if errorlevel 1 (echo zstd.exe nao encontrado no PATH. Instale Zstandard CLI.&goto :error)
echo.
echo [2/3] Extraindo e avaliando posicoes dos PGNs...
python prepare_pgn_training.py --pgn "%PGN%" --stockfish "%SF%" --out "%EXP%\positions.jsonl.zst" --depth %DEPTH% --max-positions %MAX% --threads %THREADS% --hash %HASH%
if errorlevel 1 goto :error
echo.
echo [3/3] Treinando NNUE em CPU e registrando metricas...
python run_training_monitor.py --telemetry-dir "%EXP%\telemetry" --log "%EXP%\training.log" -- --data "%EXP%\positions.jsonl.zst" --N 128 --kb 1 --epochs %EPOCHS% --batch 256 --limit %MAX% --quiet 0 --threads %THREADS% --cache "%EXP%\positions-cache.pkl" --out "%EXP%\network.pickle" --float-out "%EXP%\network-float.pickle"
if errorlevel 1 goto :error
echo.
echo Convertendo a melhor rede para formato compactado...
python nnue_4k\packed\build_ext.py "%EXP%\network.pickle" "%EXP%\network.sfnn"
if errorlevel 1 goto :error
echo Exportando pesos float para o visualizador real...
python export_training_network.py "%EXP%\network-float.pickle" --output "%EXP%\trained-network.json"
if errorlevel 1 goto :error
echo.
echo ==========================================================
echo TREINAMENTO CONCLUIDO
echo Rede: %EXP%\network.sfnn
echo Pesos float: %EXP%\trained-network.json
echo Metricas: %EXP%\telemetry\metrics.json
echo ==========================================================
echo Para testar no Arena, use o caminho da rede na configuracao do motor.
pause
exit /b 0
:error
echo.
echo ERRO: etapa interrompida. Leia a mensagem acima.
pause
exit /b 1
