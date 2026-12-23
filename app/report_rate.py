"""实时上报率（报告率）测量：用 Windows Raw Input 数鼠标上报条数。

为什么不用 HID：接收器的 HID 输入集合被系统鼠标驱动独占，用户态 read() 永远
读不到数据（实测 6 秒 0 条，而同期间光标在动）。Raw Input 是系统鼠标栈向普通
程序开放的实时通道 —— 每收到一条鼠标报文就投递一个 WM_INPUT，数它即可。

用法（CLI，测 5 秒）：
    py -3 report_rate.py 5

局限（诚实说明）：Windows 可能把连续移动合并成一条报文，鼠标静止时接收器
也可能降频，所以要在测量期间持续移动鼠标。measure() 同时统计"每条报文的
移动量"，合并严重时平均移动量会明显大于 1。
"""
import ctypes
import sys
import time
from ctypes import wintypes
from typing import Optional

user32 = ctypes.windll.user32

WM_INPUT = 0x00FF
WM_DESTROY = 0x0002
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007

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


_CTX = ctypes.WinDLL("user32", use_last_error=True)


def _declare(api):
    """给一个 user32 句柄对象声明全部函数签名。

    踩过的坑：原来只给 `user32`（windll）声明，消息循环里却用另一个实例
    `_CTX`（WinDLL）调用 —— 没声明签名的那个会把 LPARAM 当 32 位有符号整数，
    只要 lParam 高位置 1（指针常有的值）就抛
    `ctypes.ArgumentError: argument 4: OverflowError: int too long to convert`，
    而这个异常在 ctypes 回调里被吞掉，表现为"窗口过程静默失效"。
    """
    api.GetRawInputDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                           ctypes.c_void_p,
                                           ctypes.POINTER(wintypes.UINT)]
    api.GetRawInputDeviceInfoW.restype = wintypes.UINT
    api.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                    ctypes.c_void_p,
                                    ctypes.POINTER(wintypes.UINT),
                                    wintypes.UINT]
    api.GetRawInputData.restype = wintypes.UINT
    api.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM]
    api.DefWindowProcW.restype = LRESULT
    api.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                    wintypes.LPCWSTR, wintypes.DWORD,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                    wintypes.HINSTANCE, wintypes.LPVOID]
    api.CreateWindowExW.restype = wintypes.HWND
    api.RegisterClassExW.argtypes = [ctypes.c_void_p]
    api.RegisterClassExW.restype = wintypes.ATOM
    api.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                 wintypes.UINT, wintypes.UINT, wintypes.UINT]
    api.PeekMessageW.restype = wintypes.BOOL
    api.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                            wintypes.UINT]
    api.RegisterRawInputDevices.restype = wintypes.BOOL
    api.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    api.GetCursorPos.restype = wintypes.BOOL
    return api


_declare(user32)
_declare(_CTX)


def device_name(hdevice) -> str:
    size = wintypes.UINT(0)
    _CTX.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, None,
                                ctypes.byref(size))
    if not size.value:
        return ""
    buf = ctypes.create_unicode_buffer(size.value)
    _CTX.GetRawInputDeviceInfoW(hdevice, RIDI_DEVICENAME, buf,
                                ctypes.byref(size))
    return buf.value


def _cursor():
    pt = wintypes.POINT()
    _CTX.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


def measure(seconds: float = 3.0, vid: Optional[str] = "1532",
            pid: Optional[str] = None, on_tick=None) -> dict:
    """测 `seconds` 秒内本机鼠标的上报率。

    vid / pid 用来筛设备路径：默认 vid="1532"（雷蛇）、pid=None（该厂商的任意型号），
    所以换一只雷蛇鼠标也能直接测；两者都给就是指定型号（如 pid="00BF" 是 DeathAdder V4 Pro）。
    vid=None 表示不限厂商。

    返回 {"reports","hz","elapsed","median_gap_us","min_gap_us","max_gap_us",
          "all_reports","avg_move","cursor_moves","devices"}。
    hz 为 0 表示期间没数到报文（通常是因为鼠标没动）。
    """
    if vid and pid:
        want = ("VID_%s&PID_%s" % (vid.upper(), pid.upper())).lower()
    elif vid:
        want = ("VID_%s&" % vid.upper()).lower()
    else:
        want = ""
    state = {"ours": 0, "all": 0, "move": 0.0}
    names = {}
    stamps = []

    def wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            state["all"] += 1
            raw = RAWINPUT()
            size = wintypes.UINT(ctypes.sizeof(raw))
            got = _CTX.GetRawInputData(lparam, RID_INPUT, ctypes.byref(raw),
                                       ctypes.byref(size),
                                       ctypes.sizeof(RAWINPUTHEADER))
            if got:
                h = raw.header.hDevice
                name = names.get(h)
                if name is None:
                    name = device_name(h) if h else ""
                    names[h] = name
                if want in name.lower():
                    state["ours"] += 1
                    state["move"] += abs(raw.mouse.lLastX) + abs(raw.mouse.lLastY)
                    stamps.append(time.perf_counter())
        elif msg == WM_DESTROY:
            _CTX.PostQuitMessage(0)
            return 0
        return _CTX.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(wndproc)          # 必须持有引用，否则被 GC
    hinst = ctypes.windll.kernel32.GetModuleHandleW(None)
    cls_name = "DshReportRateProbe"
    cls = WNDCLASSEXW()
    cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
    cls.lpfnWndProc = proc
    cls.hInstance = hinst
    cls.lpszClassName = cls_name
    _CTX.RegisterClassExW(ctypes.byref(cls))
    hwnd = _CTX.CreateWindowExW(0, cls_name, "rate", 0, 0, 0, 0, 0,
                                None, None, hinst, None)
    if not hwnd:
        raise OSError("CreateWindowEx 失败: %d" % ctypes.get_last_error())
    try:
        rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd)
        if not _CTX.RegisterRawInputDevices(ctypes.byref(rid), 1,
                                            ctypes.sizeof(RAWINPUTDEVICE)):
            raise OSError("RegisterRawInputDevices 失败: %d"
                          % ctypes.get_last_error())
        msg = wintypes.MSG()
        t0 = time.perf_counter()
        move_stamps = []             # 光标每次"位置变化"的时刻
        last_pos = _cursor()
        while True:
            now = time.perf_counter()
            if now - t0 >= seconds:
                break
            while _CTX.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                _CTX.TranslateMessage(ctypes.byref(msg))
                _CTX.DispatchMessageW(ctypes.byref(msg))
                now = time.perf_counter()
            pos = _cursor()
            if pos != last_pos:
                move_stamps.append(now)
                last_pos = pos
            if on_tick is not None:
                on_tick(now - t0, state["ours"])
            time.sleep(0.00005)      # 采样要够密：分辨 2000 Hz 需要 >4000 次/秒
        elapsed = time.perf_counter() - t0
    finally:
        _CTX.DestroyWindow(hwnd)

    ours = state["ours"]
    cursor_moves = len(move_stamps)
    gaps = sorted(b - a for a, b in zip(stamps, stamps[1:]))
    # 光标位置变化的间隔才是"链路真实交付率"：鼠标每发一次报文光标就更新一次，
    # 而 WM_INPUT 的消息条数会被 Windows 合并掉（实测能差 30 倍）。
    mgaps = sorted((b - a) * 1000.0 for a, b in zip(move_stamps, move_stamps[1:]))
    mn = len(mgaps)
    move_median = mgaps[mn // 2] if mn else 0.0
    move_p05 = mgaps[max(0, int(mn * 0.05))] if mn else 0.0
    move_hz = (1000.0 / move_median) if move_median > 0 else 0.0
    peak_move_hz = (1000.0 / move_p05) if move_p05 > 0 else 0.0
    peak = 0.0
    if len(stamps) > 1:
        win = 0.1                    # 100 毫秒滑窗里最多几条 → 换算成峰值速率
        j = 0
        for i in range(len(stamps)):
            while stamps[i] - stamps[j] > win:
                j += 1
            peak = max(peak, (i - j + 1) / win)
    result = {
        "reports": ours,
        "all_reports": state["all"],
        "elapsed": elapsed,
        "hz": ours / elapsed if elapsed > 0 else 0.0,
        "peak_hz": peak,
        "median_gap_us": (gaps[len(gaps) // 2] * 1e6) if gaps else 0.0,
        "min_gap_us": (gaps[0] * 1e6) if gaps else 0.0,
        "max_gap_us": (gaps[-1] * 1e6) if gaps else 0.0,
        "avg_move": (state["move"] / ours) if ours else 0.0,
        "total_move": state["move"],
        "cursor_moves": cursor_moves,
        "move_hz": move_hz,
        "move_median_ms": move_median,
        "move_p05_ms": move_p05,
        "peak_move_hz": peak_move_hz,
        "devices": [n for n in names.values() if n],
    }
    return result


def summarize(res: dict) -> str:
    """一句话结论，用于通知/菜单。

    优先报"光标更新间隔"推算的回报率（链路真实交付率），因为 WM_INPUT 的
    条数会被 Windows 合并掉 —— 实测同一时段前者 1136 Hz、后者只有 35 条/秒。
    同时说明：鼠标静止时不发报文，所以必须一直在动。
    """
    if not res.get("cursor_moves"):
        return "鼠标没动 —— 静止时设备不发报文，测量期间要持续快速移动"
    text = "实测回报率 ≈ %d Hz（光标更新中位间隔 %.2f ms" % (
        res.get("move_hz", 0.0), res.get("move_median_ms", 0.0))
    if res.get("peak_move_hz"):
        text += "，最快 %.0f Hz" % res["peak_move_hz"]
    text += "）"
    if res["reports"]:
        text += "；系统合并后 WM_INPUT 只数到 %.0f 条/秒" % res["hz"]
    else:
        text += "；WM_INPUT 一条都没收到（全被合并）"
    return text



def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    print("=" * 70)
    print("实时上报率测量：%.0f 秒，请持续移动鼠标（绕圈即可）" % seconds)
    print("=" * 70)
    for i in (3, 2, 1):
        print("  %d ..." % i, flush=True)
        time.sleep(1.0)

    def tick(t, n):
        pass

    res = measure(seconds, on_tick=tick)
    print("-" * 70)
    print("本机鼠标：WM_INPUT %d 条（全部鼠标设备 %d 条），耗时 %.2f 秒"
          % (res["reports"], res["all_reports"], res["elapsed"]))
    print("→ %s" % summarize(res))
    if res["cursor_moves"]:
        print("光标位置变化 %d 次（%.0f 次/秒），间隔 中位 %.2f ms / 5%% 分位 %.2f ms"
              % (res["cursor_moves"], res["cursor_moves"] / max(0.001, res["elapsed"]),
                 res["move_median_ms"], res["move_p05_ms"]))
    if res["reports"]:
        print("WM_INPUT 间隔 中位 %.0f µs / 最小 %.0f µs / 最大 %.0f µs"
              % (res["median_gap_us"], res["min_gap_us"], res["max_gap_us"]))
        print("报文合计位移 %d 像素（单条平均 %.1f 像素，>1 就是被合并过）"
              % (res["total_move"], res["avg_move"]))
    print("提示：报告率以「光标更新间隔」为准 —— 鼠标每发一次报文光标就动一次，")
    print("      而 WM_INPUT 的消息条数会被 Windows 合并（实测能差 30 倍）。")
    for name in res["devices"]:
        print("设备：%s" % name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
