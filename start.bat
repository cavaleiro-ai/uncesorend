@echo off
REM START = worker LLM: abre o painel, carrega a LLM e atende os pedidos pela API (porta 8790).
REM (o chat local no navegador ficou em start_chat.bat)
setlocal
cd /d "%~dp0"
if not exist "firebase-worker\start_worker.bat" (
    echo [erro] pasta firebase-worker nao encontrada ao lado deste arquivo.
    pause
    exit /b 1
)
call "firebase-worker\start_worker.bat" %*
endlocal
