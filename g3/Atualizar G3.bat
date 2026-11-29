@echo off
rem Zoom G3 update launcher: pick the firmware (.bin) and open the Zoom updater with it.
py "%~dp0g3_atualizar.py" %*
if errorlevel 1 pause
