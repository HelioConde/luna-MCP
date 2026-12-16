@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" luna_bridge.py --doctor --unattended
) else (
    py -3 luna_bridge.py --doctor --unattended
)
pause
