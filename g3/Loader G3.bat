@echo off
rem Loader de IRs da Zoom G3: monta o CabIR com os seus IRs e gera/envia o firmware.
rem Na primeira vez cria o ambiente Python do projeto (..\.venv) e instala as dependencias.
setlocal
set "RAIZ=%~dp0.."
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
if "%G3_DEBUG%"=="1" goto debug
rem pythonw: abre so a janela, sem console (erros aparecem numa caixa de mensagem)
start "" "%RAIZ%\.venv\Scripts\pythonw.exe" "%~dp0g3_loader.py" %*
exit /b 0
:debug
rem modo debug (Loader G3 - debug.bat): console aberto com o registro e os erros completos
echo Loader G3 em modo debug: o registro e os erros aparecem nesta janela.
echo.
"%PY%" -X faulthandler "%~dp0g3_loader.py" %*
echo.
echo Loader fechado (codigo %errorlevel%).
pause
exit /b %errorlevel%
:erro
echo.
echo Algo deu errado (veja a mensagem acima).
pause
exit /b 1
