@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo [erro] .venv nao encontrado. Rode windows\setup_node.bat primeiro.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 windows\run_node.py %*
if errorlevel 1 pause
endlocal
