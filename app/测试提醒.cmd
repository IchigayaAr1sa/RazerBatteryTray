@echo off
chcp 65001 >nul
title 测试提醒（验证全屏游戏里是否会被打扰）
rem 创建一个触发文件，托盘程序会在 2 秒内发一条测试通知。
rem 用它可以在全屏/无边框全屏游戏里验证"游戏时静音"是否生效：
rem   * 没弹窗 + razer_tray.log 里出现「通知被抑制（无边框全屏）」= 抑制生效
rem   * 弹窗了 = 没识别为全屏，请把情况告诉我
> "%~dp0notify_test.trigger" echo 1
echo 已请求发送一条测试提醒（2 秒内）。
echo 请切回游戏，观察是否弹窗；随后可查看 razer_tray.log 末尾几行确认判断结果。
timeout /t 3 >nul
