@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" luna_dashboard.py
) else (
    py -3 luna_dashboard.py
)
pause
