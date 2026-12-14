@echo off
REM Libera a porta da API direta do worker no Firewall do Windows. Rode como ADMINISTRADOR
REM (botao direito > Executar como administrador). So e preciso se o cliente estiver em OUTRA maquina.
REM Uso: firewall_api.bat          (porta = API_PORT do worker.env, padrao 8790)
REM      firewall_api.bat 9000     (porta explicita)
setlocal
cd /d "%~dp0"
set PORT=%~1
if "%PORT%"=="" (
    for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b /c:"API_PORT=" worker.env 2^>nul`) do set PORT=%%b
)
if "%PORT%"=="" set PORT=8790
netsh advfirewall firewall delete rule name="uncesorend worker API %PORT%" >nul 2>&1
netsh advfirewall firewall add rule name="uncesorend worker API %PORT%" dir=in action=allow protocol=TCP localport=%PORT%
if errorlevel 1 (
    echo [erro] nao foi possivel criar a regra. Execute este arquivo como administrador.
) else (
    echo Porta %PORT% liberada no Firewall do Windows para a API direta do worker.
)
pause
endlocal
