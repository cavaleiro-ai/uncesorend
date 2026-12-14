@echo off
REM Libera a porta do gateway no Firewall do Windows. Execute como ADMINISTRADOR.
REM Necessario para Tailscale/rede local/port-forward. Nao e necessario com Cloudflare Tunnel.
set PORT=%1
if "%PORT%"=="" set PORT=8181
netsh advfirewall firewall add rule name="Inference Node %PORT%" dir=in action=allow protocol=TCP localport=%PORT%
if errorlevel 1 (echo [erro] execute este arquivo como administrador) else (echo Porta %PORT% liberada.)
pause
