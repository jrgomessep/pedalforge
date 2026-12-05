@echo off
rem PedalForge app (PySide6, in development): patch editor + firmware in one window.
rem Uses the project's Python environment (.venv) created by "Loader Zoom.bat".
setlocal
set "ROOT=%~dp0."
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Primeira execucao / first run: criando o ambiente Python / creating the Python environment in .venv ...
  py -3 -m venv "%ROOT%\.venv" || goto error
)
"%PY%" -c "import PySide6" 2>nul || (
  echo Instalando dependencias / installing dependencies ...
  "%PY%" -m pip install --disable-pip-version-check -q -r "%ROOT%\requirements.txt" || goto error
)
cd /d "%ROOT%"
start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m app %*
exit /b 0
:error
echo.
echo Falhou / failed. Veja a mensagem acima / see the message above.
pause
exit /b 1
