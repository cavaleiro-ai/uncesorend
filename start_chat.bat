@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [erro] Ambiente virtual .venv nao encontrado. Execute o instalar.bat primeiro.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -X utf8 app\launcher.py %*
if errorlevel 1 pause
endlocal
