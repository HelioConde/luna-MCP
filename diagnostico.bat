@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    echo === Diagnostico local ===
    ".venv\Scripts\python.exe" luna_bridge.py --local-doctor
    echo === Diagnostico GitHub ===
    ".venv\Scripts\python.exe" luna_bridge.py --doctor --unattended
) else (
    echo === Diagnostico local ===
    py -3 luna_bridge.py --local-doctor
    echo === Diagnostico GitHub ===
    py -3 luna_bridge.py --doctor --unattended
)
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
