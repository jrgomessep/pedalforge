@echo off
rem Zoom G3/G5 IR loader: builds CabIR with your IRs and builds/sends the firmware.
rem The pedal (G3 or G5) is recognized from the official updater you pick in the window.
rem On first run it creates the project's Python environment (.venv) and installs the dependencies.
setlocal
set "ROOT=%~dp0."
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Primeira execucao / first run: criando o ambiente Python / creating the Python environment in .venv ...
  py -3 -m venv "%ROOT%\.venv" || goto error
  "%PY%" -m pip install --disable-pip-version-check -q -r "%ROOT%\requirements.txt" || goto error
)
"%PY%" -c "import numpy, scipy, pefile, PIL, soundfile" 2>nul || (
  echo Instalando dependencias / installing missing dependencies ...
  "%PY%" -m pip install --disable-pip-version-check -q -r "%ROOT%\requirements.txt" || goto error
)
if "%PEDALFORGE_DEBUG%"=="1" goto debug
rem pythonw: opens only the window, no console (errors show up in a message box)
start "" "%ROOT%\.venv\Scripts\pythonw.exe" "%ROOT%\loader\loader.py" %*
exit /b 0
:debug
rem debug mode (Loader Zoom - debug.bat): console open with the full log and errors
echo Loader Zoom em modo debug / debug mode: o registro e os erros aparecem aqui / the log and errors show up here.
echo.
"%PY%" -X faulthandler "%ROOT%\loader\loader.py" %*
echo.
echo Loader fechado / closed (codigo / code %errorlevel%).
pause
exit /b %errorlevel%
:error
echo.
echo Algo deu errado / something went wrong (veja acima / see above).
pause
exit /b 1
