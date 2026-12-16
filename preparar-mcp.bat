@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r integracoes\requirements.txt
if errorlevel 1 goto fail
echo Ambiente MCP preparado.
pause
exit /b 0
:fail
echo Falha ao preparar ambiente MCP.
pause
exit /b 1
