@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 测量鼠标的实时上报率（报告率）。
echo 程序会倒数 3 秒，然后测 5 秒 —— 请在这 5 秒内持续移动鼠标（绕圈即可）。
echo.
where py >nul 2>nul && (py -3 report_rate.py 5) || (
  for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" "%%D\python.exe" report_rate.py 5
  )
)
echo.
pause
