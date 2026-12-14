@echo off
setlocal
cd /d "%~dp0.."
echo ============================================================
echo  Setup do no de inferencia - Windows, sem Docker
echo ============================================================

REM ---------- 0. Python 3.12 ----------
py -3.12 -c "import sys" >nul 2>&1
if errorlevel 1 goto :install_python
echo [0/5] Python 3.12 OK
goto :venv

:install_python
echo [0/5] Python 3.12 nao encontrado. Tentando instalar pelo winget ...
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
py -3.12 -c "import sys" >nul 2>&1
if errorlevel 1 goto :python_fail
echo [0/5] Python 3.12 instalado
goto :venv

:python_fail
echo [erro] Instale o Python 3.12 manualmente: https://www.python.org/downloads/windows/
echo        Marque "Add python.exe to PATH" e "py launcher", depois rode este arquivo de novo.
pause
exit /b 1

REM ---------- 1. venv do gateway ----------
:venv
if not exist ".venv\Scripts\python.exe" goto :venv_create
".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
if errorlevel 1 goto :venv_recreate
echo [1/5] .venv OK
goto :venv_deps

:venv_recreate
echo [1/5] .venv invalido - copiado de outro PC - recriando ...
rmdir /s /q .venv

:venv_create
echo [1/5] Criando .venv ...
py -3.12 -m venv .venv
if errorlevel 1 goto :venv_fail

:venv_deps
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -q -r gateway\requirements.txt
if errorlevel 1 goto :pip_fail
goto :model

:venv_fail
echo [erro] falha ao criar o venv
pause
exit /b 1

:pip_fail
echo [erro] pip install falhou; verifique a internet e rode de novo
pause
exit /b 1

REM ---------- 2. llama.cpp + modelo ----------
:model
set "GGUF=cognitivecomputations_Dolphin-Mistral-24B-Venice-Edition-Q6_K.gguf"
if exist "windows\node.env" for /f "usebackq tokens=1,* delims==" %%A in (`findstr /b "GGUF_FILE=" windows\node.env`) do set "GGUF=%%B"
set "NEED_DL=0"
if not exist "..\llama.cpp\llama-server.exe" set "NEED_DL=1"
if not exist "..\models\%GGUF%" set "NEED_DL=1"
if "%NEED_DL%"=="0" goto :model_ok
echo [2/5] llama.cpp e/ou modelo %GGUF% ausentes: baixando pelo instalador da pasta principal - motor ~0,6 GB + modelo ~19 GB ...
if not exist "..\instalar.ps1" goto :no_root
powershell -NoProfile -ExecutionPolicy Bypass -File "..\instalar.ps1" --modelo "%GGUF%" --sem-abrir
if errorlevel 1 goto :dl_fail
if not exist "..\llama.cpp\llama-server.exe" goto :outra_pasta
if not exist "..\models\%GGUF%" goto :outra_pasta
goto :driver

:outra_pasta
echo [aviso] o motor ou o modelo ja estava em outra pasta do projeto. Aponte LLAMA_SERVER_EXE e MODEL_PATH em windows\node.env.
goto :driver

:model_ok
echo [2/5] llama.cpp e modelo %GGUF% OK
goto :driver

:no_root
echo [erro] ..\instalar.ps1 nao encontrado. Copie a pasta "uncesorend" inteira, nao so "inference-node".
pause
exit /b 1

:dl_fail
echo [erro] download falhou; rode este arquivo de novo para retomar
pause
exit /b 1

REM ---------- 3. driver NVIDIA ----------
:driver
nvidia-smi >nul 2>&1
if errorlevel 1 goto :no_driver
echo [3/5] Driver NVIDIA OK
goto :nodeenv

:no_driver
echo [3/5] AVISO: nvidia-smi nao encontrado. Instale o driver NVIDIA em nvidia.com/drivers.
echo        Sem driver o modelo roda na CPU, muito lento.

REM ---------- 4. node.env ----------
:nodeenv
if exist "windows\node.env" goto :nodeenv_keep
".venv\Scripts\python.exe" -X utf8 -c "import secrets,pathlib,socket; p=pathlib.Path('windows/node.env.example').read_text(encoding='utf-8'); p=p.replace('WORKER_API_KEY=troque-esta-chave','WORKER_API_KEY='+secrets.token_hex(32)).replace('NODE_ID=pc-casa','NODE_ID='+socket.gethostname().lower()); pathlib.Path('windows/node.env').write_text(p,encoding='utf-8'); print('[4/5] node.env criado com chave aleatoria')"
goto :summary

:nodeenv_keep
echo [4/5] node.env ja existe - mantido

REM ---------- 5. resumo ----------
:summary
".venv\Scripts\python.exe" -c "import re; s=open('windows/node.env',encoding='utf-8').read(); print('       WORKER_API_KEY =', re.search(r'^WORKER_API_KEY=(.*)$', s, re.M).group(1)); print('       GATEWAY_PORT   =', re.search(r'^GATEWAY_PORT=(.*)$', s, re.M).group(1))"
echo [5/5] Pronto.
echo.
echo   Iniciar o no ....................: windows\start_node.bat
echo   Liberar a porta no firewall .....: windows\firewall_allow.bat  - como administrador
echo   Expor para o VPS - Tailscale etc.: docs\WINDOWS_NODE.md
echo.
endlocal
exit /b 0
