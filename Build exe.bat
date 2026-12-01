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
if exist "%ZIP%" del "%ZIP%"
rem LEIA-ME.txt at the root of the .zip (UTF-8 with BOM and CRLF, for Notepad)
"%PY%" -c "t = open('release/LEIA-ME.txt', encoding='utf-8').read(); open('dist/LEIA-ME.txt', 'w', encoding='utf-8-sig', newline='\r\n').write(t)" || goto error
powershell -NoProfile -Command "Compress-Archive -Path 'dist\LEIA-ME.txt','dist\Loader Zoom' -DestinationPath '%ZIP%'; (Get-FileHash '%ZIP%' -Algorithm SHA256).Hash.ToLower() + '  ' + (Split-Path '%ZIP%' -Leaf) | Set-Content -Encoding ascii '%ZIP%.sha256'" || goto error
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
