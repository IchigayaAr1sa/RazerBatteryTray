@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title Voltpebble - 安装

set "SRC=%~dp0"
if "%SRC:~-1%"=="\" set "SRC=%SRC:~0,-1%"
set "RUNKEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Run"
set "RUNNAME=Voltpebble"

rem 免 Python 模式：包里带了 Voltpebble.exe 就用它（什么都不用装）
set "EXE="
if exist "%SRC%\Voltpebble.exe" set "EXE=%SRC%\Voltpebble.exe"

echo.
echo ============================================================
echo   Voltpebble  安装程序
echo ============================================================
echo   把通知区的小电量图标装到本机，并设置开机自启。
if defined EXE (echo   模式: 免 Python（使用包里的 Voltpebble.exe）) else (echo   模式: 使用本机 Python 3 运行)
echo.

rem ---------- 1. 运行环境 ----------
set "PY="
set "PYW="
if defined EXE (
  echo [1/5] 使用自带的 Voltpebble.exe，不需要 Python
  goto :env_ok
)
for /f "delims=" %%i in ('py -3 -c "import sys,os;print(sys.executable)" 2^>nul') do set "PY=%%i"
if not defined PY (
  for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" if not defined PY set "PY=%%D\python.exe"
  )
)
if not defined PY (
  for %%P in (python.exe) do if not "%%~$PATH:P"=="" set "PY=%%~$PATH:P"
)
if not defined PY goto :nopython
for %%i in ("!PY!") do set "PYDIR=%%~dpi"
set "PYW=!PYDIR!pythonw.exe"
if not exist "!PYW!" set "PYW=!PY!"
echo [1/5] Python: !PY!

rem ---------- 2. 依赖 ----------
"!PY!" -c "import PIL" >nul 2>&1
if errorlevel 1 (
  echo [2/5] 缺少 Pillow，正在安装...
  "!PY!" -m pip install --quiet pillow
  "!PY!" -c "import PIL" >nul 2>&1
  if errorlevel 1 (
    echo       [!] 装不上 Pillow —— 图标画不出来。请手动执行: "!PY!" -m pip install pillow
  ) else (
    echo       Pillow 已装好
  )
) else (
  echo [2/5] Pillow 已就绪
)
goto :env_done
:env_ok
echo [2/5] 依赖已经打进 exe，无需安装
:env_done

rem ---------- 3. 安装目录 ----------
set "DEST=%LOCALAPPDATA%\Voltpebble"
if defined RAZER_TRAY_HOME set "DEST=%RAZER_TRAY_HOME%"
if defined VOLTPEBBLE_HOME set "DEST=%VOLTPEBBLE_HOME%"
echo [3/5] 安装目录: %DEST%
if not exist "%DEST%" mkdir "%DEST%"
if not exist "%DEST%" goto :failed

rem 先停掉正在运行的旧实例（否则文件被占用）
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe' OR Name='Voltpebble.exe' OR Name='RazerBatteryTray.exe'\" | Where-Object { $_.CommandLine -like '*razer_tray*' -or $_.Name -eq 'Voltpebble.exe' -or $_.Name -eq 'RazerBatteryTray.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
ping -n 2 127.0.0.1 >nul

rem ---------- 4. 复制文件 ----------
if defined EXE (
  copy /y "%EXE%" "%DEST%\" >nul
  if not exist "%DEST%\Voltpebble.exe" goto :failed
  rem 文件夹版（1.7.4 起）：Python 运行时在 exe 旁边的 _internal 里，
  rem 必须整目录同步。/MIR 会顺手删掉旧版本留下的多余文件。
  if exist "%SRC%\_internal" (
    robocopy "%SRC%\_internal" "%DEST%\_internal" /MIR /NFL /NDL /NJH /NJS /NP >nul
    if not exist "%DEST%\_internal\python313.dll" if not exist "%DEST%\_internal\base_library.zip" goto :failed
  )
) else (
  for %%F in (razer_tray.py device_panel.py report_rate.py report_rate_hist.py) do (
    if exist "%SRC%\%%F" copy /y "%SRC%\%%F" "%DEST%\" >nul
  )
  for %%F in (tools_fetch_product_image.py tools_prepare_mouse_image.py README.md) do (
    if exist "%SRC%\%%F" copy /y "%SRC%\%%F" "%DEST%\" >nul
  )
  if not exist "%DEST%\razer_tray.py" goto :failed
)
rem 两种模式都要的辅助文件（卸载程序、快捷启动脚本、文档、更新日志）
for %%F in (卸载.cmd 启动电量托盘.vbs README.md CHANGELOG.md 更新日志.txt) do (
  if exist "%SRC%\%%F" copy /y "%SRC%\%%F" "%DEST%\" >nul
)
rem 这两个是给源码方式用的（要 razer_tray.py / report_rate.py），exe 模式下别放，
rem 否则用户双击会报"找不到文件"（踩过的坑）
if not defined EXE (
  for %%F in (测量报告率.cmd 调试运行.cmd) do (
    if exist "%SRC%\%%F" copy /y "%SRC%\%%F" "%DEST%\" >nul
  )
)
if exist "%SRC%\assets" (
  if not exist "%DEST%\assets" mkdir "%DEST%\assets"
  copy /y "%SRC%\assets\*.png" "%DEST%\assets\" >nul
  copy /y "%SRC%\assets\*.ico" "%DEST%\assets\" >nul 2>nul
)
echo [4/5] 程序文件已复制

rem ---------- 5. 开机自启 + 启动 ----------
if defined EXE (
  set RUNCMD="%DEST%\Voltpebble.exe"
  set "LAUNCH=%DEST%\Voltpebble.exe"
) else (
  set RUNCMD="!PYW!" "%DEST%\razer_tray.py"
  set "LAUNCH=!PYW!"
)
rem 自启交给程序自己写（--enable-autostart）：Run 项 + 「启动」文件夹 vbs 双保险，
rem 还会把标记文件写回 '1' 并清掉任务管理器的"已禁用"记录 —— 手写注册表做不到这些。
rem 用 start /wait：exe 是无控制台的窗口程序，cmd 不等它就会跑过头。
if defined EXE (
  start /wait "" "%DEST%\Voltpebble.exe" --enable-autostart >nul 2>&1
) else (
  "!PY!" "%DEST%\razer_tray.py" --enable-autostart
  if errorlevel 1 echo       [警告] 写自启时出错了，可稍后在托盘菜单里点「修复开机自启」
)
set "VBS=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\%RUNNAME%.vbs"
if exist "%VBS%" (
  echo [5/5] 开机自启已设置（Run 项 + 「启动」文件夹入口）
) else (
  reg query "%RUNKEY%" /v "%RUNNAME%" >nul 2>&1
  if errorlevel 1 (
    echo [5/5] 自启入口没写进去 —— 有些"启动项优化"软件（联想电脑管家等）会拦。
    echo       程序启动后会自动重试；也可以右键托盘图标 -^> 更多 -^> 修复开机自启。
  ) else (
    echo [5/5] 已设置开机自启（Run 项）: !RUNCMD!
  )
)

if not defined RAZER_TRAY_SKIP_RUN (
  if defined EXE (
    start "" "%DEST%\Voltpebble.exe"
  ) else (
    start "" "!PYW!" "%DEST%\razer_tray.py"
  )
  echo       已启动，看任务栏右侧的通知区（绿底数字就是电量）。
)

echo.
echo ============================================================
echo   装好了
echo ------------------------------------------------------------
echo   * 图标第一次会自己"钉"到任务栏通知区；如果没看到，点通知区的
echo     ^^ 箭头找那个绿色数字，或者直接运行 %DEST%\启动电量托盘.vbs
echo   * 左键/双击图标 = 打开设备面板（电量曲线、DPI 档位、报告率）
echo   * 右键图标 = 菜单（刷新、切换设备、低电量提醒、开机自启、退出）
echo   * 卸载：运行 %DEST%\卸载.cmd（或解压目录里的 卸载.cmd）
echo ============================================================
echo.
pause
exit /b 0

:nopython
echo [X] 没找到 Python 3，而且包里也没有 Voltpebble.exe。
echo.
echo     这个版本的包要用系统里的 Python 跑（需要 3.8 或更高）。
echo     装 Python 时记得勾选 "Add python.exe to PATH"。
echo     下载: https://www.python.org/downloads/windows/
echo.
pause
exit /b 1

:failed
echo [X] 复制文件失败 —— 检查目标目录权限，或者先退出正在运行的托盘程序再试。
pause
exit /b 1
