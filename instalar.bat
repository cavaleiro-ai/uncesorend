@echo off
REM Instala tudo de uma vez: chat no navegador + servidor (API), um motor e um modelo para os dois.
REM Opcoes: --modelo Q4_K_M (outra versao do modelo) | --so-chat (so o chat, modelo em outro PC) | --sem-abrir
REM         --aceito-termos (aceita os Termos de Uso e a Licenca sem perguntar, para instalacao automatica)
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
if errorlevel 1 (
    echo.
    echo A instalacao parou antes do fim. Leia a mensagem acima e rode o instalar.bat de novo: ele continua de onde parou.
    pause
)
endlocal
