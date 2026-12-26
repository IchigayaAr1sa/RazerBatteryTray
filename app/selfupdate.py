"""自更新：把新包解到临时目录，交给一个独立的 PowerShell 脚本替换 exe 并重启。

为什么用 .ps1 而不是 .cmd：批处理里引号、百分号、等待循环、错误分支都很难写对，
PowerShell 有 try/catch、Start-Process、Get-Process，几十行就能把「等旧进程退出 →
备份 → 替换 → 拉起 → 失败回滚」写清楚。Windows 自带 PowerShell，不需要额外依赖。

对外接口：
    stage(zip_path)                 解压新包，返回 {"exe":…, "assets":…, "dir":…}
    write_applier(staged, install_dir)  生成替换脚本，返回 .ps1 路径
    launch_applier(script_path)     脱离当前进程启动脚本
    install_dir_for_running_app()   当前 exe 所在目录
    can_self_update()               只有 PyInstaller 打包后才能自更新
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

EXE_NAME = "Voltpebble.exe"
LEGACY_EXE_NAME = "RazerBatteryTray.exe"   # 仅用于读取旧兼容包/过渡版本
STAGE_DIR_NAME = "VoltpebbleUpdate"


def stage(zip_path: str, stage_dir: str | None = None) -> dict:
    """把更新包解压到临时目录，返回 exe 与 assets 的位置。"""
    root = stage_dir or os.path.join(tempfile.gettempdir(), STAGE_DIR_NAME)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(root)
    exe = _find_member(root, EXE_NAME)
    if not exe:
        raise RuntimeError("更新包里没有找到 %s" % EXE_NAME)
    assets = os.path.dirname(_find_member(root, os.path.join("assets", "app_icon.ico")) or "")
    internal = os.path.join(os.path.dirname(exe), "_internal")
    return {"exe": exe, "assets": assets or None, "dir": root,
            "internal": internal if os.path.isdir(internal) else None}


def _find_member(root: str, name: str) -> str:
    """在解压目录里找某个文件；包里通常带一层版本号目录，所以按后缀匹配。"""
    name = name.replace("\\", "/")
    target = name.split("/")[-1]
    fallback = ""
    for base, _dirs, files in os.walk(root):
        for fname in files:
            if fname != target:
                continue
            path = os.path.join(base, fname)
            rel = os.path.relpath(path, root).replace("\\", "/")
            if rel == name or rel.endswith("/" + name):
                return path
            fallback = fallback or path
    return fallback


APPLIER = r"""$ErrorActionPreference = 'Stop'
$log   = '{log}'
$target = '{target}'
$stage  = '{stage}'
$name   = '{exe_name}'
$newExe = '{new_exe}'
$newAssets = '{new_assets}'
$newInternal = '{new_internal}'
$meiList = '{mei_list}'
$failedFlag = '{failed_flag}'
$startedFlag = '{started_flag}'
$procName = [IO.Path]::GetFileNameWithoutExtension($name)

function Log($m) {{
    try {{ Add-Content -LiteralPath $log -Value ('[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $m) -Encoding UTF8 }} catch {{}}
}}

$targetExe = Join-Path $target $name
$backup    = "$targetExe.old"
$internalDst = Join-Path $target '_internal'
$internalBak = "$internalDst.old"

Log '开始更新'
# 旧进程是 PyInstaller onefile，会把自身的解压目录写进 _PYI_* 环境变量传给子进程。
# 不清掉的话，新版本启动时 bootloader 会去复用那个已经被删掉的旧解压目录，
# 表现为「Failed to load Python DLL」，而手动启动又一切正常。
foreach ($v in '_PYI_APPLICATION_HOME_DIR','_PYI_ARCHIVE_FILE','_PYI_PARENT_PROCESS_LEVEL','_MEIPASS','_MEIPASS2','TCL_LIBRARY','TK_LIBRARY') {{ Remove-Item -LiteralPath "Env:$v" -ErrorAction SilentlyContinue }}

# 1. 等旧进程退出（主程序收到通知后会自己 os._exit）
$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {{
    if (-not (Get-Process -Name $procName -ErrorAction SilentlyContinue)) {{ break }}
    Start-Sleep -Milliseconds 400
}}
Get-Process -Name $procName -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Log '旧进程已退出'

# 2. 不在这里动 %TEMP% 里的解压目录：别的实例（面板子进程）还在用自己那份，
#    改名/删除会让它们的 PyInstaller 收尾失败并弹「Failed to remove temporary directory」。
#    清理留给托盘菜单里的「清理临时文件」，由用户显式触发。

$ok = $false
try {{
    if (Test-Path -LiteralPath $backup) {{ Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue }}
    if (Test-Path -LiteralPath $internalBak) {{ Remove-Item -LiteralPath $internalBak -Recurse -Force -ErrorAction SilentlyContinue }}
    Move-Item -LiteralPath $targetExe -Destination $backup -Force
    Copy-Item -LiteralPath $newExe -Destination $targetExe -Force
    # 文件夹版（1.7.4 起）的运行时在 _internal 里：旧目录先改名备份，
    # 新目录整体拷进来；失败时靠下面 catch 里的回滚把两个都还原。
    if ($newInternal -and (Test-Path -LiteralPath $newInternal)) {{
        if (Test-Path -LiteralPath $internalDst) {{ Move-Item -LiteralPath $internalDst -Destination $internalBak -Force }}
        Copy-Item -LiteralPath $newInternal -Destination $internalDst -Recurse -Force
        Log '运行时目录已替换'
    }}
    Log '程序与资源已替换'
    if ($newAssets -and (Test-Path -LiteralPath $newAssets)) {{
        $assetDst = Join-Path $target 'assets'
        if (-not (Test-Path -LiteralPath $assetDst)) {{ New-Item -ItemType Directory -Path $assetDst | Out-Null }}
        Copy-Item -Path (Join-Path $newAssets '*') -Destination $assetDst -Recurse -Force
        Log '资源已更新'
    }}
    # 3. 先等两秒再启动：刚写进去的 exe 往往正被安全软件扫描，扫描期间拉起会偶发失败。
    Start-Sleep -Seconds 2

    # 4. 只启动一次、只等一次，失败就静默回滚：起不来时 PyInstaller 会弹错误框，
    #    连试三次等于连弹三个框，用户只会觉得程序坏了。
    #    判定依据是程序自己写的「启动标记」——失败时进程其实还活着，正卡在弹框上。
    Start-Sleep -Seconds 12
    Log '启动新版本'
    Remove-Item -LiteralPath $startedFlag -Force -ErrorAction SilentlyContinue
    Start-Process -FilePath $targetExe -WorkingDirectory $target
    for ($i = 0; $i -lt 80; $i++) {{
        Start-Sleep -Milliseconds 500
        if (Test-Path -LiteralPath $startedFlag) {{ $ok = $true; break }}
        if (-not (Get-Process -Name $procName -ErrorAction SilentlyContinue)) {{ break }}
    }}
    if ($ok) {{
        Log '更新完成'
        Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $internalBak) {{ Remove-Item -LiteralPath $internalBak -Recurse -Force -ErrorAction SilentlyContinue }}
        if (Test-Path -LiteralPath $failedFlag) {{ Remove-Item -LiteralPath $failedFlag -Force -ErrorAction SilentlyContinue }}
    }} else {{
        Get-Process -Name $procName -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        throw '新版本 40 秒内没有写出启动标记'
    }}
}} catch {{
    Log ('启动失败，回滚：' + $_.Exception.Message)
    try {{
        Set-Content -LiteralPath $failedFlag -Encoding UTF8 -Value ('上次自动更新失败，已回滚到原版本。原因：' + $_.Exception.Message)
    }} catch {{}}
    try {{
        if (Test-Path -LiteralPath $internalBak) {{
            try {{ Remove-Item -LiteralPath $internalDst -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}
            Move-Item -LiteralPath $internalBak -Destination $internalDst -Force
            Log '运行时目录已回滚'
        }}
        if (Test-Path -LiteralPath $backup) {{
            Copy-Item -LiteralPath $backup -Destination $targetExe -Force
            Start-Process -FilePath $targetExe -WorkingDirectory $target
            Log '已回滚到旧版本'
        }}
    }} catch {{ Log ('回滚也失败：' + $_.Exception.Message) }}
}}

Start-Sleep -Seconds 2
try {{ Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}
"""


def write_applier(installed: dict, install_dir: str, exe_name: str = EXE_NAME,
                  log_name: str = "update.log", data_dir: str | None = None) -> str:
    """生成替换脚本；installed = stage() 的返回值。返回 .ps1 路径。"""
    target = os.path.abspath(install_dir)
    script = os.path.join(installed["dir"], "_apply_update.ps1")
    body = APPLIER.format(
        log=os.path.join(target, log_name),
        target=target,
        stage=installed["dir"],
        exe_name=exe_name,
        new_exe=installed["exe"],
        new_assets=installed.get("assets") or "",
        new_internal=installed.get("internal") or "",
        mei_list=mei_dirs_file(data_dir or target),
        failed_flag=os.path.join(target, "update_failed.flag"),
        started_flag=os.path.join(target, "started.flag"),
    )
    with open(script, "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write(body)
    return script


def launch_applier(script_path: str) -> None:
    """隐藏窗口、脱离当前进程树，主程序随后可以放心退出。

    直接用 Popen 起 powershell + DETACHED_PROCESS 实测会静默失败（进程立刻退出、
    脚本一行都不执行），所以绕一层 wscript：VBS 的 Run(...,0,False) 天然无窗口、
    不挂在调用者的进程树上。

    两个坑：①VBS 用 utf-16 写会走 codecs 查找，更新脚本替换掉解压目录后
    可能连 base_library.zip 都找不到（现场真踩过），这里直接写 UTF-16LE 字节；
    ②wscript 走 System32 的绝对路径，不依赖 PATH。
    """
    vbs = os.path.join(os.path.dirname(script_path), "_apply_update.vbs")
    cmdline = ('powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass '
               '-WindowStyle Hidden -File "%s"' % script_path)
    body = 'CreateObject("WScript.Shell").Run "%s", 0, False\r\n' % cmdline.replace('"', '""')
    with open(vbs, "wb") as fh:
        fh.write(b"\xff\xfe" + body.encode("utf-16-le"))
    wscript = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                           "System32", "wscript.exe")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen([wscript, "//nologo", vbs], creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)


def mei_dirs_file(data_dir: str) -> str:
    """记录 onefile 每次运行解压出来的 _MEIxxxx 目录，替换时据此清理。"""
    return os.path.join(data_dir, "mei_dirs.txt")


def record_mei_dir(list_path: str, mei_dir: str) -> None:
    if not mei_dir:
        return
    try:
        seen = []
        if os.path.exists(list_path):
            with open(list_path, "r", encoding="utf-8") as fh:
                seen = [ln.strip() for ln in fh if ln.strip()]
        if mei_dir not in seen:
            seen.append(mei_dir)
        seen = seen[-40:]
        with open(list_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(seen) + "\n")
    except OSError:
        pass


def remove_dir_if_idle(path: str) -> bool:
    """试着删掉一个解压目录；目录里还有文件被进程打开（改名会失败）就当它还在用。

    只改名、不直接 rmtree：改名成功说明没有句柄占着，随后删除才安全。
    """
    if not path or not os.path.isdir(path):
        return False
    probe = path + ".del"
    try:
        os.rename(path, probe)
    except OSError:
        return False
    shutil.rmtree(probe, ignore_errors=True)
    return True


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def probe_staged(exe_path: str, timeout: float = 60.0, attempts: int = 3,
                 gap: float = 5.0) -> tuple[bool, str]:
    """先拿更新包里的 exe 跑一次 ``--probe``，确认它在本机能解压并启动。

    PyInstaller onefile 起不来的典型表现是启动瞬间弹「Failed to load Python DLL」：
    解压目录里的 DLL 没落地（安全软件扫描期间拉起、临时目录被清理、半截目录被复用…）。
    这类失败大多是**第一次启动才偶发**，所以最多试 ``attempts`` 次、每次隔 ``gap`` 秒。
    """
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    detail = ""
    for i in range(max(1, attempts)):
        if i:
            time.sleep(gap)
        try:
            proc = subprocess.run([exe_path, "--probe"], capture_output=True, timeout=timeout,
                                  creationflags=flags, cwd=os.path.dirname(exe_path))
        except subprocess.TimeoutExpired:
            detail = "启动超时（%d 秒）" % timeout
            continue
        except OSError as exc:
            detail = "无法启动：%r" % (exc,)
            continue
        out = (proc.stdout or b"").decode("utf-8", "replace").strip()
        err = (proc.stderr or b"").decode("utf-8", "replace").strip()
        if proc.returncode == 0 and out.startswith("probe "):
            return True, out
        detail = "退出码 %s，输出 %r %r" % (proc.returncode, out[:200], err[:200])
    return False, detail


def install_dir_for_running_app() -> str:
    return os.path.dirname(os.path.abspath(sys.executable))


def can_self_update() -> bool:
    return bool(getattr(sys, "frozen", False))
