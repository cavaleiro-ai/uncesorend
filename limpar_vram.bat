@echo off
setlocal
REM Encerra qualquer processo deste projeto que ainda esteja com o modelo na VRAM
REM (llama-server, launcher do chat, frontend do chat, no Windows, gateway) e mostra a GPU depois.
REM Uso:  limpar_vram.bat          -> so os processos do projeto
REM       limpar_vram.bat comfy    -> tambem pede ao ComfyUI (porta 8188) para descarregar os modelos dele
echo ============================================================
echo  Limpar VRAM - processos do projeto Dolphin
echo ============================================================
echo.
echo VRAM antes:
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>nul || echo   nvidia-smi nao encontrado

echo.
echo [1/3] Encerrando llama-server.exe ...
taskkill /F /IM llama-server.exe >nul 2>&1 && echo   llama-server encerrado || echo   nenhum llama-server rodando

echo [2/3] Encerrando launcher / frontend / no Windows / gateway deste projeto ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and ($_.CommandLine -like '*app\launcher.py*' -or $_.CommandLine -like '*app/launcher.py*' -or $_.CommandLine -like '*app\frontend.py*' -or $_.CommandLine -like '*app/frontend.py*' -or $_.CommandLine -like '*run_node.py*' -or $_.CommandLine -like '*app.main:create_app*') }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host ('  encerrado PID ' + $_.ProcessId) } } else { Write-Host '  nenhum processo Python do projeto rodando' }"

if /i "%~1"=="comfy" goto :comfy
goto :after

:comfy
echo [3/3] Pedindo ao ComfyUI para descarregar os modelos (porta 8188) ...
curl -s -o nul -w "  ComfyUI respondeu HTTP %%{http_code}\n" -X POST http://127.0.0.1:8188/free -H "Content-Type: application/json" -d "{\"unload_models\": true, \"free_memory\": true}" || echo   ComfyUI nao respondeu
goto :after

:after
if /i not "%~1"=="comfy" echo [3/3] ComfyUI nao foi tocado. Para descarregar os modelos dele tambem: limpar_vram.bat comfy
timeout /t 3 /nobreak >nul
echo.
echo VRAM depois:
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>nul
echo.
echo Processos ainda usando a GPU (se a lista estiver vazia, a VRAM restante e do Windows/driver):
nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>nul
echo.
pause
endlocal
