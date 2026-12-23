# -*- mode: python ; coding: utf-8 -*-
# 打包成「文件夹版」（onedir）：dist\RazerBatteryTray\ 里是 exe + _internal\。
#
# 为什么不用 onefile：单文件版每次启动都要把自己解压到 %TEMP%\_MEIxxxx，
# 这个「自解压 + 释放文件 + 起子进程」的动作会被卡巴斯基的 PDM（行为分析）
# 判成 PDM:Trojan.Win32.Generic 一类的通用木马（1.7.1~1.7.3 都中过）。
# 文件夹版不向 %TEMP% 解压，启动也更快。

import os
# 2.0.0 起源码都在 app/ 下；这个 spec 也跟着在 app/，用 SPECPATH 拼绝对路径，
# 这样在仓库根执行 `py -m PyInstaller app\RazerBatteryTray.spec` 仍能找到入口/资源/图标。
APP_DIR = os.path.abspath(SPECPATH)

a = Analysis(
    [os.path.join(APP_DIR, 'razer_tray.py')],
    pathex=[APP_DIR],
    binaries=[],
    datas=[(os.path.join(APP_DIR, 'assets'), 'assets'), (os.path.join(APP_DIR, 'web'), 'web')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RazerBatteryTray',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(APP_DIR, 'assets', 'app_icon.ico')],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='RazerBatteryTray',
)
