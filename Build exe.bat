@echo off
rem Builds the release .exe on this PC: dist\Loader Zoom\PedalForge.exe and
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
rem the installer (Inno Setup 6: winget install JRSoftware.InnoSetup), when it is on this PC
set "ISCC="
for %%d in ("%LOCALAPPDATA%\Programs\Inno Setup 6" "%ProgramFiles(x86)%\Inno Setup 6" "%ProgramFiles%\Inno Setup 6") do if exist "%%~d\ISCC.exe" set "ISCC=%%~d\ISCC.exe"
if defined ISCC (
  "%ISCC%" /Q /DAppVersion=%VER% release\installer.iss || goto error
) else (
  echo Inno Setup nao encontrado: instalador nao gerado / Inno Setup not found: no installer.
)
echo.
echo Pronto / done:
echo   dist\Loader Zoom\PedalForge.exe   (teste antes / test it first)
echo   %ZIP%
echo   %ZIP%.sha256
if defined ISCC echo   dist\PedalForge-%VER%-setup.exe
pause
exit /b 0
:error
echo.
echo ERRO / ERROR
pause
exit /b 1
