@echo off
rem Zoom G3/G5 update launcher: pick the firmware (.bin) and the official updater of the same pedal,
rem and open the Zoom updater with that firmware.
setlocal
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py"
"%PY%" "%~dp0loader\atualizar.py" %*
if errorlevel 1 pause
