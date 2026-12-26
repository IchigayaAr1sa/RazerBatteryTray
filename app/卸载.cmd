@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Voltpebble - 卸载

set "DEST=%LOCALAPPDATA%\Voltpebble"
set "LEGACY_DEST=%LOCALAPPDATA%\RazerBatteryTray"
if defined RAZER_TRAY_HOME set "DEST=%RAZER_TRAY_HOME%"
if defined VOLTPEBBLE_HOME set "DEST=%VOLTPEBBLE_HOME%"
set "RUNKEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Run"
set "RUNNAME=Voltpebble"
set "LEGACY_RUNNAME=RazerBatteryTray"

rem 先把自己复制到临时目录再执行 —— 因为最后要删掉安装目录，
rem 而 cmd 是一边读脚本一边执行的，脚本文件没了剩下的行就读不出来。
rem 这里用 goto 跳到文件最后一行的“转交”，让本脚本立刻结束（释放文件句柄）。
if not defined RAZER_TRAY_UNINST_TMP goto :handoff

:body
echo.
echo ============================================================
echo   Voltpebble  卸载程序
echo ============================================================
echo   安装目录: %DEST%
echo.

rem ---------- 1. 结束正在运行的实例 ----------
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe' OR Name='Voltpebble.exe' OR Name='RazerBatteryTray.exe'\" | Where-Object { $_.CommandLine -like '*razer_tray*' -or $_.Name -eq 'Voltpebble.exe' -or $_.Name -eq 'RazerBatteryTray.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
ping -n 2 127.0.0.1 >nul
echo [1/3] 已结束正在运行的托盘程序（如果本来没运行就跳过）

rem ---------- 2. 去掉开机自启（Run 项 + 「启动」文件夹里的备用脚本）----------
reg query "%RUNKEY%" /v "%RUNNAME%" >nul 2>&1
if errorlevel 1 (
  echo [2/3] 开机自启本来就没设置
) else (
  reg delete "%RUNKEY%" /v "%RUNNAME%" /f >nul 2>&1
  if errorlevel 1 (echo [2/3] [!] 删除自启项失败，可以手动到"启动应用"里关掉) else (echo [2/3] 已去掉开机自启)
)
rem 启动项优化软件（联想电脑管家等）可能把它搬到了 Run\LenovoDisabled
reg delete "%RUNKEY%\LenovoDisabled" /v "%RUNNAME%" /f >nul 2>&1
rem 备用自启：%APPDATA%\...\Startup\RazerBatteryTray.vbs
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\%RUNNAME%.vbs" (
  del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\%RUNNAME%.vbs" >nul 2>&1
  echo [2/3] 已删除「启动」文件夹里的备用自启脚本
)

rem 改名前的 RazerBatteryTray 自启项/备用脚本也一并清理（保留旧目录作为数据备份）
reg delete "%RUNKEY%" /v "%LEGACY_RUNNAME%" /f >nul 2>&1
reg delete "%RUNKEY%\LenovoDisabled" /v "%LEGACY_RUNNAME%" /f >nul 2>&1
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\%LEGACY_RUNNAME%.vbs" del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\%LEGACY_RUNNAME%.vbs" >nul 2>&1

rem ---------- 3. 清掉钉在通知区的图标设置 ----------
powershell -NoProfile -Command "$n=0; Get-ChildItem 'HKCU:\Control Panel\NotifyIconSettings' -ErrorAction SilentlyContinue | ForEach-Object { $p=Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue; if ($p.InitialTooltip -like '*雷蛇*' -or $p.InitialTooltip -like '*Voltpebble*') { Remove-Item $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue; $n++ } }; if ($n) { Write-Host ('      已清理 ' + $n + ' 条通知区图标设置') }" 2>nul
echo [3/3] 通知区图标设置已清理（图标会消失）

echo.
if defined RAZER_TRAY_PURGE goto :purge
set /p ANS=是否删除安装目录及其中的电量历史/配置？[y/N] 
if /i not "!ANS!"=="y" goto :keep
:purge
if exist "%DEST%" (
  rd /s /q "%DEST%" 2>nul
  if exist "%DEST%" (echo [!] 删除失败，请手动删除: %DEST%) else (echo 已删除 %DEST%)
) else (
  echo 安装目录不存在，跳过
)
if exist "%LEGACY_DEST%" (
  rd /s /q "%LEGACY_DEST%" 2>nul
  if exist "%LEGACY_DEST%" (echo [!] 旧目录未能完全删除，可手动删除: %LEGACY_DEST%) else (echo 已删除改名前的旧目录 %LEGACY_DEST%)
)
goto :done

:keep
echo 保留 %DEST%（电量历史与配置都在里面，下次覆盖安装还能接着用）

:done
echo.
echo 卸载完成。Synapse 不受影响，鼠标本身的设置也没动过。
echo.
pause
exit /b 0

rem ------------------------------------------------------------------
rem 转交：从安装目录里运行时，先把脚本复制到临时目录再执行（见开头说明）。
rem 这一行必须是文件最后一行 —— 子脚本跑完后本脚本直接结束，不再读任何行。
rem ------------------------------------------------------------------
:handoff
set "RAZER_TRAY_UNINST_TMP=1"
copy /y "%~f0" "%TEMP%\voltpebble_uninstall.cmd" >nul 2>&1
if not exist "%TEMP%\voltpebble_uninstall.cmd" goto :body
call "%TEMP%\voltpebble_uninstall.cmd"
