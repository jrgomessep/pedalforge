@echo off
rem Lancador unico de atualizacao da Zoom G3: escolhe o firmware (.bin) e abre o updater da Zoom com ele.
py "%~dp0g3_atualizar.py" %*
if errorlevel 1 pause
