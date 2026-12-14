@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [erro] .venv nao encontrado. Rode o instalar.bat da pasta principal primeiro.
    pause
    exit /b 1
)
REM Padrao: abre o PAINEL local no navegador (trocar modelo, configurar, limpar VRAM, iniciar/parar o worker).
REM   start_worker.bat --cli [--model N]   -> modo console antigo (menu no terminal, sem painel)
if /i "%~1"=="--cli" goto :cli
".venv\Scripts\python.exe" -X utf8 -m worker.panel %*
if errorlevel 1 pause
goto :fim

:cli
shift
".venv\Scripts\python.exe" -X utf8 -m worker.main %1 %2 %3 %4 %5
if errorlevel 1 pause

:fim
endlocal
