@echo off
chcp 65001 >nul
title 设备探测
echo.
echo  正在收集本机的外设与品牌软件信息，大概需要十几秒……
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools_probe_device.ps1"
echo.
pause
