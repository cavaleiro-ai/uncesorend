@echo off
rem Cofre: conversa e notas so na memoria RAM (pasta cofre\). Abre a janela do cofre sem o chat.
rem Opcional: start_cofre.bat --pc ID  (comeca a conversa num PC salvo no chat; "local" = este PC)
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo [erro] Ambiente virtual .venv nao encontrado. Execute o instalar.bat primeiro.
    pause
    exit /b 1
)

rem -B: sem __pycache__ (nada gravado em disco); -E e -s: ignora variaveis PYTHON* e pacotes do usuario
start "" ".venv\Scripts\pythonw.exe" -B -E -s -X utf8 -m cofre %*
endlocal
