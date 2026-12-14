@echo off
setlocal
REM Encerra o worker e o llama-server dele caso tenham ficado orfaos, e mostra a VRAM.
echo VRAM antes:
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*worker.main*' }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host ('  worker encerrado PID ' + $_.ProcessId) } } else { Write-Host '  nenhum worker rodando' }"
taskkill /F /IM llama-server.exe >nul 2>&1 && echo   llama-server encerrado || echo   nenhum llama-server rodando
timeout /t 3 /nobreak >nul
echo VRAM depois:
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>nul
pause
endlocal
