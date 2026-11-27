"""用 Windows Raw Input 测鼠标的实时上报率（Hz）。

Raw Input 是系统鼠标栈唯一向普通程序开放的实时上报通道 —— 直接数 WM_INPUT
条数即可得到真实报告率（MouseTester 等工具用的就是这个办法）。
HID 集合本身被系统鼠标驱动独占，read() 永远读不到东西（实测 0 条）。

用法：
    py -3 probe_rate_raw.py [秒数] [VID] [PID]     默认 6 秒 / 1532 / 00BF
"""
import ctypes
import sys
import time
from ctypes import wintypes

user32 = ctypes.windll.user32

WM_INPUT = 0x00FF
WM_DESTROY = 0x0002
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIM_TYPEMOUSE = 0

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT),
                ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD),
                ("hwndTarget", wintypes.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD),
                ("dwSize", wintypes.DWORD),
                ("hDevice", wintypes.HANDLE),
                ("wParam", wintypes.WPARAM)]


class _ButtonUnion(ctypes.Union):
    _fields_ = [("ulButtons", wintypes.ULONG),
                ("parts", ctypes.c_ushort * 2)]


class RAWMOUSE(ctypes.Structure):
    _fields_ = [("usFlags", wintypes.USHORT),
                ("_pad", wintypes.USHORT),
                ("buttons", _ButtonUnion),
                ("ulRawButtons", wintypes.ULONG),
                ("lLastX", wintypes.LONG),
                ("lLastY", wintypes.LONG),
                ("ulExtraInformation", wintypes.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]


user32.GetRawInputDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                          ctypes.c_void_p,
                                          ctypes.POINTER(wintypes.UINT)]
user32.GetRawInputDeviceInfoW.restype = wintypes.UINT
user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                   ctypes.c_void_p,
                                   ctypes.POINTER(wintypes.UINT),
                                   wintypes.UINT]
user32.GetRawInputData.restype = wintypes.UINT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                   wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                           wintypes.UINT]
user32.RegisterRawInputDevices.restype = wintypes.BOOL


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HICON)]


def device_name(hdevice):
    size = wintypes.UINT(0)
    user32.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, None,
                                  ctypes.byref(size))
    if not size.value:
        return ""
    buf = ctypes.create_unicode_buffer(size.value)
    user32.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, buf,
                                  ctypes.byref(size))
    return buf.value


def _inject_move(dx, dy):
    """用 SendInput 注入一次相对移动（自检用）。"""
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT)]
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    inp = INPUT()
    inp.type = 0                      # INPUT_MOUSE
    inp.mi.dx = dx
    inp.mi.dy = dy
    inp.mi.dwFlags = 0x0001           # MOUSEEVENTF_MOVE
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    selftest = "--selftest" in sys.argv
    seconds = float(args[0]) if args else 6.0
    vid = args[1] if len(args) > 1 else "1532"
    pid = args[2] if len(args) > 2 else "00BF"
    want = ("VID_%s&PID_%s" % (vid.upper(), pid.upper())).lower()

    counts = {"total": 0, "ours": 0, "dx": 0}
    names = {}
    sizes = {}
    stamps = []
    per_sec = []

    def wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            counts["total"] += 1
            raw = RAWINPUT()
            size = wintypes.UINT(ctypes.sizeof(raw))
            n = user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(raw),
                                       ctypes.byref(size),
                                       ctypes.sizeof(RAWINPUTHEADER))
            if n:
                h = raw.header.hDevice
                name = names.get(h)
                if name is None:
                    name = device_name(h) if h else ""
                    names[h] = name
                if want in name.lower():
                    counts["ours"] += 1
                    counts["dx"] = counts.get("dx", 0) + abs(raw.mouse.lLastX) + abs(raw.mouse.lLastY)
                    sizes[raw.header.dwSize] = sizes.get(raw.header.dwSize, 0) + 1
                    stamps.append(time.perf_counter())

        elif msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(wndproc)
    hinst = ctypes.windll.kernel32.GetModuleHandleW(None)
    cls = WNDCLASSEXW()
    cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
    cls.style = 0
    cls.lpfnWndProc = proc
    cls.hInstance = hinst
    cls.lpszClassName = "DshRawRateProbe"
    if not user32.RegisterClassExW(ctypes.byref(cls)):
        print("RegisterClassEx 失败:", ctypes.GetLastError())
        return 1
    hwnd = user32.CreateWindowExW(0, "DshRawRateProbe", "rate", 0,
                                  0, 0, 0, 0, None, None, hinst, None)
    if not hwnd:
        print("CreateWindowEx 失败:", ctypes.GetLastError())
        return 1

    rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd)
    ok = user32.RegisterRawInputDevices(ctypes.byref(rid), 1,
                                        ctypes.sizeof(RAWINPUTDEVICE))
    if not ok:
        print("RegisterRawInputDevices 失败:", ctypes.GetLastError())
        return 1

    print("=" * 70)
    if selftest:
        print("自检模式：由程序注入 2000 次/秒 的鼠标移动，验证计数上限")
    else:
        print("Raw Input 实时上报率测量：%.1f 秒" % seconds)
        print("请在这段时间里持续移动鼠标（缓慢绕圈即可）")
    print("=" * 70)

    msg = wintypes.MSG()

    def pump():
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    if not selftest:
        for i in (3, 2, 1):
            print("  %d ..." % i, flush=True)
            end = time.perf_counter() + 1.0
            while time.perf_counter() < end:
                pump()
                time.sleep(0.001)

    t0 = time.perf_counter()
    sec_mark = t0
    last_ours = 0
    last_total = 0
    injected = 0
    target_hz = 2000.0
    next_shot = t0
    while True:
        now = time.perf_counter()
        if now - t0 >= seconds:
            break
        pump()
        if selftest and now >= next_shot:
            _inject_move(1 if (injected // 2) % 2 == 0 else -1, 0)
            injected += 1
            next_shot += 1.0 / target_hz
            if next_shot < now:          # 落后了就重新对齐，避免追不上时狂发
                next_shot = now + 1.0 / target_hz
        if now - sec_mark >= 1.0:
            d = counts["ours"] - last_ours
            per_sec.append(d)
            extra = ("  注入 %d 次" % injected) if selftest else ""
            print("  第 %d 秒：%6d 条  ≈ %7.1f Hz%s"
                  % (len(per_sec), d, d / (now - sec_mark), extra), flush=True)
            last_ours = counts["ours"]
            last_total = counts["total"]
            sec_mark = now
        time.sleep(0.0002)

    elapsed = time.perf_counter() - t0
    ours, total = counts["ours"], counts["total"]
    print("-" * 70)
    print("耗时 %.2f 秒；本机鼠标上报 %d 条（全部鼠标设备 %d 条）" % (elapsed, ours, total))
    print("移动量合计 |dx|+|dy| = %d，平均 %.2f /条（自检注入每次 1 像素，"
          "若合计≈注入次数说明系统把多条报文合并了）" % (counts["dx"], counts["dx"] / max(1, ours)))
    if sizes:
        print("报文长度分布：", sizes)
    if selftest:
        print("自检：注入 %d 次 → 数到 %d 条（%.0f%%）"
              % (injected, ours, 100.0 * ours / max(1, injected)))
    if names:
        print("检测到的鼠标设备：")
        for h, n in names.items():
            mark = "  ← 目标" if want in n.lower() else ""
            print("   %s%s" % (n or "(无名)", mark))
    if ours:
        # 间隔统计（去掉前 0.3 秒的启动期）
        st = [t for t in stamps if t - t0 > 0.3]
        gaps = [b - a for a, b in zip(st, st[1:])]
        gaps.sort()
        avg_hz = len(st) / max(0.001, (st[-1] - st[0])) if len(st) > 1 else 0
        print("-" * 70)
        print("平均 %8.1f Hz" % avg_hz)
        if gaps:
            print("上报间隔 中位 %6.0f µs  最小 %6.0f µs  最大 %6.0f µs"
                  % (gaps[len(gaps) // 2] * 1e6, gaps[0] * 1e6, gaps[-1] * 1e6))
            print("→ 换算：中位 %.0f Hz  最快 %.0f Hz"
                  % (1 / max(1e-9, gaps[len(gaps) // 2]), 1 / max(1e-9, gaps[0])))
        print("每秒分布：", per_sec)
    else:
        print("没数到上报 —— 请一边移动鼠标一边重跑。")
    user32.DestroyWindow(hwnd)
    return 0



if __name__ == "__main__":
    sys.exit(main())
