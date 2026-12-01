@echo off
rem Builds the release .exe on this PC: dist\Loader Zoom\Loader Zoom.exe and
rem dist\PedalForge-<version>-win64.zip (+ .sha256), the files that go into a GitHub release.
rem Uses the project's .venv (created by "Loader Zoom.bat") and installs requirements-build.txt in it.
setlocal
set "ROOT=%~dp0."
set "PY=%ROOT%\.venv\Scripts\python.exe"
cd /d "%ROOT%" || goto error
if not exist "%PY%" (
  echo Rode "Loader Zoom.bat" uma vez antes / run "Loader Zoom.bat" once first.
  goto error
)
"%PY%" -m pip install --disable-pip-version-check -q -r requirements-build.txt || goto error
for /f "usebackq delims=" %%v in (`call "%PY%" -c "import sys; sys.path.insert(0, 'loader'); from version import VERSION; print(VERSION)"`) do set "VER=%%v"
if "%VER%"=="" goto error
echo Gerando / building PedalForge %VER% ...
"%PY%" -m PyInstaller --noconfirm --clean pedalforge.spec || goto error
set "ZIP=dist\PedalForge-%VER%-win64.zip"
rem the .zip (with LEIA-ME.txt) and its .sha256: release\package.py, the same as the release workflow
"%PY%" release\package.py || goto error
echo.
echo Pronto / done:
echo   dist\Loader Zoom\Loader Zoom.exe   (teste antes / test it first)
echo   %ZIP%
echo   %ZIP%.sha256
pause
exit /b 0
:error
echo.
echo ERRO / ERROR
pause
exit /b 1
