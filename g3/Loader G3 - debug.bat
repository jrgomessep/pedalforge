@echo off
rem Loader G3 com console: mostra o registro e os erros completos (para diagnosticar problemas).
setlocal
set "G3_DEBUG=1"
call "%~dp0Loader G3.bat" %*
