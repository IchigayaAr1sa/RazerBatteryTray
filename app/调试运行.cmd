@echo off
chcp 65001 >nul
title Razer Battery Tray (debug)
echo ==== Razer 鼠标电量托盘 · 调试模式 ====
echo.
py -3 "%~dp0razer_tray.py" %*
echo.
echo ==== 程序已退出，按任意键关闭窗口 ====
pause >nul
