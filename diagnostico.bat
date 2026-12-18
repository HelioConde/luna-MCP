@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
    set "PYTHON_ARGS="
) else (
    set "PYTHON_EXE=py"
    set "PYTHON_ARGS=-3"
)
echo === Diagnostico local (sem rede) ===
"%PYTHON_EXE%" %PYTHON_ARGS% luna_bridge.py --local-doctor
set "LOCAL_RESULT=%ERRORLEVEL%"
echo === Diagnostico GitHub ===
"%PYTHON_EXE%" %PYTHON_ARGS% luna_bridge.py --doctor --unattended
set "GITHUB_RESULT=%ERRORLEVEL%"
echo === Codigos de saida: local=%LOCAL_RESULT% GitHub=%GITHUB_RESULT% ===
set "RESULT=%LOCAL_RESULT%"
if "%RESULT%"=="0" set "RESULT=%GITHUB_RESULT%"
pause
exit /b %RESULT%
