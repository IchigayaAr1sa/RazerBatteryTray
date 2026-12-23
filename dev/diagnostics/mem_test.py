# -*- coding: utf-8 -*-
"""实测内存占用：分阶段打印工作集 / 私有提交，并检查面板反复开关是否泄漏。"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

# 脚本在 dev/diagnostics/，正式模块在 app/：把两者都加进 sys.path 才能 import。
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_DIR = os.path.join(ROOT, "app")
for _p in (APP_DIR, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_psapi = ctypes.WinDLL("psapi")
_psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC),
                                        wintypes.DWORD]
_psapi.GetProcessMemoryInfo.restype = wintypes.BOOL


def mem():
    c = PMC()
    c.cb = ctypes.sizeof(c)
    ok = _psapi.GetProcessMemoryInfo(_kernel32.GetCurrentProcess(),
                                     ctypes.byref(c), c.cb)
    if not ok:
        raise OSError("GetProcessMemoryInfo failed")
    return c.WorkingSetSize, c.PagefileUsage, c.PeakWorkingSetSize


def mb(value):
    return value / 1024.0 / 1024.0


def report(tag):
    ws, pf, peak = mem()
    print("%-30s 工作集 %7.1f MB   私有提交 %7.1f MB   峰值 %7.1f MB"
          % (tag, mb(ws), mb(pf), mb(peak)))
    return pf


report("1. 空 Python 进程")
import razer_tray as rt                       # noqa: E402
report("2. + import 主程序(pystray/PIL)")
w = rt.BatteryWatcher()
w._scan()                                     # noqa: SLF001
report("3. + 解析日志")
print("      历史点数: %d" % len(w.history))
import device_panel as dp                     # noqa: E402
p = dp.Panel(w)
report("4. + 打开设备面板(Tk)")
for _ in range(20):
    p.refresh()
    p.root.update()
time.sleep(0.5)
report("5. + 连续刷新 20 次")
p.root.destroy()
time.sleep(0.5)
after_close = report("6. + 关闭面板")

print("\n反复开关面板（检查是否泄漏）：")
for i in range(4):
    q = dp.Panel(w)
    q.refresh()
    q.root.update()
    q.root.destroy()
    time.sleep(0.3)
    ws, pf, _ = mem()
    print("   第 %d 轮开关后: 工作集 %6.1f MB  私有提交 %6.1f MB  (相对关闭后 %+.1f MB)"
          % (i + 1, mb(ws), mb(pf), mb(pf - after_close)))
