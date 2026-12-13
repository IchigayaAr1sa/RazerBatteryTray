@echo off
setlocal EnableExtensions
rem ============================================================
rem  One-shot release pipeline, so no step gets skipped.
rem  (2026-11-27 mistake: rebuilt with PyInstaller but forgot
rem   build_release.py, so the installer copied the OLD exe.)
rem
rem  Usage:
rem    tools_release.cmd                 build + package only
rem    tools_release.cmd install         ... then install locally
rem    tools_release.cmd publish         ... then upload to OSS
rem    tools_release.cmd install publish all steps
rem
rem  File is saved as GBK + CRLF on purpose: cmd.exe misparses
rem  LF-only files and non-ASCII text under code page 936.
rem ============================================================
set "ROOT=%~dp0"
pushd "%ROOT%"

set "VER="
for /f "tokens=3" %%v in ('findstr /b "APP_VERSION" razer_tray.py') do set "VER=%%~v"
set "VER=%VER:"=%"
if not defined VER goto :noversion
echo === RazerBatteryTray release: version %VER%

echo.
echo [1/3] PyInstaller build
py -3 -m PyInstaller RazerBatteryTray.spec --noconfirm --clean
if errorlevel 1 goto :fail
if not exist "dist\RazerBatteryTray\RazerBatteryTray.exe" goto :fail
"dist\RazerBatteryTray\RazerBatteryTray.exe" --probe > "%TEMP%\rbt_probe.txt" 2>&1
type "%TEMP%\rbt_probe.txt"

echo.
echo [2/3] Package (refresh dist\RazerBatteryTray-%VER% and the zip)
py -3 build_release.py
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
echo [extra] Install to %LOCALAPPDATA%\RazerBatteryTray
pushd "dist\RazerBatteryTray-%VER%"
call "°²×°.cmd" <nul
popd
chcp 936 >nul
goto :eof

:do_publish
echo.
echo [extra] Upload to OSS
py -3 tools_publish_update.py --version %VER%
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
