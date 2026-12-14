@echo off
REM Nome antigo. A instalacao agora e uma so, pelo instalar.bat da pasta principal:
REM chat + servidor, com um motor e um modelo usados pelos dois.
if exist "%~dp0..\instalar.bat" (
    call "%~dp0..\instalar.bat" %*
) else (
    echo [erro] instalar.bat nao encontrado na pasta principal ^(um nivel acima desta^). Baixe o projeto completo.
    pause
)
