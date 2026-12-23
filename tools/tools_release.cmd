@echo off
setlocal EnableExtensions
rem ============================================================
rem  One-shot release pipeline (ASCII-only, CRLF).
rem  Steps: PyInstaller build -> build_release.py -> verify the
rem  packaged exe is fresh -> [install] / [publish].
rem  Usage: tools_release.cmd [install] [publish]
rem  Kept ASCII-only: cmd.exe misreads non-ASCII batch lines when
rem  the console code page is 65001. The installer is called via
rem  tools_install.py (Chinese file name stays in Python).
rem ============================================================
set "ROOT=%~dp0.."
pushd "%ROOT%"

set "VER="
for /f "tokens=3" %%v in ('findstr /b "APP_VERSION" app\razer_tray.py') do set "VER=%%~v"
set "VER=%VER:"=%"
if not defined VER goto :noversion
echo === RazerBatteryTray release: version %VER%

echo.
echo [1/3] PyInstaller build
py -3 -m PyInstaller app\RazerBatteryTray.spec --noconfirm --clean
if errorlevel 1 goto :fail
if not exist "dist\RazerBatteryTray\RazerBatteryTray.exe" goto :fail
"dist\RazerBatteryTray\RazerBatteryTray.exe" --probe > "%TEMP%\rbt_probe.txt" 2>&1
type "%TEMP%\rbt_probe.txt"

echo.
echo [2/3] Package (refresh dist\RazerBatteryTray-%VER% and the zip)
py -3 tools\build_release.py
if errorlevel 1 goto :fail

echo.
echo [3/3] Verify the packaged exe is the one just built
py -3 -c "import os,sys;v=sys.argv[1];a=os.path.getmtime(os.path.join('dist','RazerBatteryTray','RazerBatteryTray.exe'));b=os.path.getmtime(os.path.join('dist','RazerBatteryTray-'+v,'RazerBatteryTray.exe'));print('      build   exe mtime',a);print('      release exe mtime',b);sys.exit(0 if abs(a-b)<300 else 1)" %VER%
if errorlevel 1 (
  echo       [X] packaged exe is stale - do NOT install; check build_release.py
  goto :fail
)

if /i "%~1"=="install" call :do_install
if /i "%~2"=="install" call :do_install
if /i "%~1"=="publish" call :do_publish
if /i "%~2"=="publish" call :do_publish

echo.
echo === done: %VER%
popd
exit /b 0

:do_install
echo.
echo [extra] Install locally
py -3 tools\tools_install.py %VER%
if errorlevel 1 goto :fail
goto :eof

:do_publish
echo.
echo [extra] Upload to OSS
py -3 tools\tools_publish_update.py --version %VER%
if errorlevel 1 goto :fail
goto :eof

:noversion
echo [X] cannot read APP_VERSION from razer_tray.py
popd
exit /b 1
:fail
echo [X] aborted - nothing was installed or published
popd
exit /b 1
