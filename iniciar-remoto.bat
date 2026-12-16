@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -u luna_bridge.py --unattended
) else (
    py -3 -u luna_bridge.py --unattended
)
pause
