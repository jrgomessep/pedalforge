@echo off
rem Zoom G3/G5 IR loader: builds CabIR with your IRs and builds/sends the firmware.
rem The pedal (G3 or G5) is recognized from the official updater you pick in the window.
rem On first run it creates the project's Python environment (.venv) and installs the dependencies.
setlocal
set "RAIZ=%~dp0."
set "PY=%RAIZ%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Primeira execucao: criando o ambiente Python do projeto em .venv ...
  py -3 -m venv "%RAIZ%\.venv" || goto erro
  "%PY%" -m pip install --disable-pip-version-check -q -r "%RAIZ%\requirements.txt" || goto erro
)
"%PY%" -c "import numpy, scipy, pefile, PIL, soundfile" 2>nul || (
  echo Instalando dependencias que faltam ...
  "%PY%" -m pip install --disable-pip-version-check -q -r "%RAIZ%\requirements.txt" || goto erro
)
if "%STOMPSMITH_DEBUG%"=="1" goto debug
rem pythonw: opens only the window, no console (errors show up in a message box)
start "" "%RAIZ%\.venv\Scripts\pythonw.exe" "%RAIZ%\loader\loader.py" %*
exit /b 0
:debug
rem debug mode (Loader Zoom - debug.bat): console open with the full log and errors
echo Loader Zoom em modo debug: o registro e os erros aparecem nesta janela.
echo.
"%PY%" -X faulthandler "%RAIZ%\loader\loader.py" %*
echo.
echo Loader fechado (codigo %errorlevel%).
pause
exit /b %errorlevel%
:erro
echo.
echo Algo deu errado (veja a mensagem acima).
pause
exit /b 1
