@echo off
rem Zoom G3/G5 loader with a console: shows the full log and errors (for troubleshooting).
setlocal
set "PEDALFORGE_DEBUG=1"
call "%~dp0Loader Zoom.bat" %*
