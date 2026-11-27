# -*- mode: python ; coding: utf-8 -*-
# 打包成「文件夹版」（onedir）：dist\RazerBatteryTray\ 里是 exe + _internal\。
#
# 为什么不用 onefile：单文件版每次启动都要把自己解压到 %TEMP%\_MEIxxxx，
# 这个「自解压 + 释放文件 + 起子进程」的动作会被卡巴斯基的 PDM（行为分析）
# 判成 PDM:Trojan.Win32.Generic 一类的通用木马（1.7.1~1.7.3 都中过）。
# 文件夹版不向 %TEMP% 解压，启动也更快。

a = Analysis(
    ['razer_tray.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets')],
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
    icon=['assets/app_icon.ico'],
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
