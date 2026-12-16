@echo off
cd /d "%~dp0"
py -3 luna_bridge.py --doctor --unattended
pause
