@echo off
setlocal
set "SF_NET=%~dp0nnue_4k\packed\net128.sfnn"
python -u "%~dp0nnue_4k\sunfish_nnue.py"
endlocal
