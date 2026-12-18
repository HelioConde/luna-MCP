@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente MCP ausente. Execute preparar-mcp.bat primeiro.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" integracoes\luna_mcp_probe.py
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
