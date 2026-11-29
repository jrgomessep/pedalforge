@echo off
rem G3 Loader with a console: shows the full log and errors (for troubleshooting).
setlocal
set "G3_DEBUG=1"
call "%~dp0Loader G3.bat" %*
