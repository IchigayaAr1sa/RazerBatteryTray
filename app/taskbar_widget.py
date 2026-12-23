# -*- coding: utf-8 -*-
"""任务栏左侧电量小组件。

思路参考 OmniHID（MIT）：在任务栏最左侧画一个置顶、不抢焦点的小胶囊，
电量数字按状态着色；鼠标移上去显示详情浮窗，左键打开设备面板。

外观分三档：`signature` 曜石仪表（默认，充足档强调色实时跟随托盘的 icon_accent，
偏低 20–49% / 告急 <20% 分别取托盘 ICON_OPTIONS 里经 theme_palette 解析的
status_low / status_critical，默认鸢尾紫 / 玫红）、`auto` 跟随电量图标（直接复用
rt.make_icon 当前选中的 icon_style / icon_accent / icon_hide_bg）、`ring` 经典细圆环
（固定状态色板，不受主题色影响）。悬停卡片的缺省标题与状态文案跟随托盘
ICON_OPTIONS['language']（zh-CN 默认中文不变，en-US 用英文）。

实现要点：
  * 用 Tk 无边框窗口 + `-transparentcolor` 做「异形窗口」，胶囊圆角由
    Pillow 抗锯齿绘制，背景色取任务栏同色，边缘过渡自然；
  * 窗口加 `WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`（不进任务栏按钮、不抢焦点）
    并 `HWND_TOPMOST` 置顶；
  * 每 2 秒对一次 `Shell_TrayWnd` 的位置（任务栏自动隐藏 / 换边 / DPI 变化），
    前台是全屏应用或任务栏不可见时自动隐藏；
  * 只画，不含业务逻辑：外部调用 `update(level, charging, ...)` 推送数据。
"""

from __future__ import annotations

import ctypes
import os as _os
import queue
import time
from ctypes import wintypes

import tkinter as tk
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageTk

# ---------------------------------------------------------------------------
# 外观
# ---------------------------------------------------------------------------

KEY = "#18171E"            # 透明色键（默认值；实际会按任务栏当前底色采样，见 _bg_rgb）
KEY_RGB = (24, 23, 30)
# 扁平化：胶囊只留底色，不再描边（描边在亚克力任务栏上会显出一道亮圈）
CAPSULE_BG = (36, 35, 44)
HOVER_BG = (46, 45, 56)
CARD_BG = (33, 32, 41)
TEXT_DIM = (172, 170, 182)
RING_TRACK = (255, 255, 255, 46)
# 小组件外观：
#   signature  曜石仪表（默认）——石墨玻璃胶囊 + 仪表电池/闪电 + 近白读数；
#              充足档与悬停卡片实时跟随托盘当前 icon_accent（mint/blue/purple/orange/pink）
#   auto       跟随电量图标——沿用 2.0.0 的做法，直接渲染托盘当前选中的 icon_style，
#              icon_accent 与 icon_hide_bg 原样生效（透明底/曜石不透明底都由 icon_styles 决定）
#   ring       1.5 起的细圆环 + 百分比，原样保留为经典样式，使用固定状态色板
# 兼容：旧配置里除 ring/signature 外的其他值（包括 auto）都按 auto 处理。
WIDGET_ICON_STYLE = "signature"
WIDGET_STYLES = (
    ("signature", "曜石仪表"),
    ("auto", "跟随电量图标"),
    ("ring", "细圆环（经典）"),
)
WIDGET_STYLE_KEYS = [key for key, _ in WIDGET_STYLES]
WIDGET_STYLE_LABELS = dict(WIDGET_STYLES)

# 尺寸（逻辑像素，实际按 DPI 缩放）：比原来的 36 高小一圈，贴着托盘放
CAPSULE_H = 38
FONT_SIZE = 21
ICON_W = 17
PAD = 10
GAP = 5
MARGIN = 8                 # 胶囊右边缘与托盘区之间的空隙

TIP_TITLE = 13
TIP_BIG = 19
TIP_SMALL = 11

# 状态色：柔和、不刺眼，深色任务栏上可读
LEVEL_COLORS = (
    (70, (79, 209, 165)),    # 充足：薄荷绿
    (40, (242, 201, 76)),    # 中等：柔琥珀
    (20, (242, 153, 74)),    # 偏低：柔橙
    (0, (235, 87, 87)),      # 告急：柔红
)
CHARGING_COLOR = (86, 204, 242)   # 充电：天蓝（细圆环经典样式沿用）

# 曜石仪表的信号色板：与 WebView 的 tone 语义一致（>=50 充足 / 20–49 偏低 / <20 告急）。
# 充足档取托盘强调色；偏低/告急取 host ICON_OPTIONS 里由 theme_palette 解析好的
# status_low / status_critical 十六进制值（默认鸢尾紫 #8f9bff / 玫红 #ff5c9e）；
# 充电单独用冰蓝 + 闪电，不依赖电量档位。经典细圆环仍用上面的 LEVEL_COLORS，不变。
_WHITE = (255, 255, 255)
_STATUS_LOW_FALLBACK = "#8f9bff"
_STATUS_CRITICAL_FALLBACK = "#ff5c9e"
_STATUS_DEFAULT_CACHE = {}
_STATUS_TONE_CACHE = {}
_ACCENT_SEEDS = {
    "mint": (166, 245, 191),
    "blue": (123, 201, 211),
    "purple": (205, 176, 221),
    "orange": (241, 183, 126),
    "pink": (255, 156, 156),
}


def _mix_rgb(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _accent_tone(seed):
    return {
        "signal": seed,
        "bright": _mix_rgb(seed, _WHITE, 0.52),
        "deep": _mix_rgb(seed, (24, 40, 34), 0.30),
        "ink": (245, 250, 242),
        "glow": _mix_rgb(seed, (68, 214, 44), 0.25),
    }


_ACCENT_TONES = {name: _accent_tone(seed) for name, seed in _ACCENT_SEEDS.items()}
_TONE_DIM = {
    "signal": (137, 154, 171), "bright": (202, 214, 226), "deep": (92, 106, 122),
    "ink": (189, 200, 212), "glow": (122, 148, 174),
}
_TONE_CHARGE = {
    "signal": (104, 220, 255), "bright": (205, 244, 255), "deep": (46, 166, 236),
    "ink": (232, 248, 255), "glow": (72, 188, 255),
}

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\seguisb.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
)


def level_color(level, charging=False):
    if charging:
        return CHARGING_COLOR
    for floor, color in LEVEL_COLORS:
        if level >= floor:
            return color
    return LEVEL_COLORS[-1][1]


def _font(size):
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


# 新仪表用的字体：数字单独用 Segoe UI Variable 的光学字号（Display）与真实字重，
# 中文标题/正文用微软雅黑 UI 的粗/常规两级。全部按像素尺寸缓存，重画时不重复载入。
_FONT_DIR = _os.path.join(_os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FONT_CACHE = {}
_VARIABLE_FACES = {
    "Semibold Display": ("Semibold Display", ("seguisb.ttf", "segoeuib.ttf", "segoeui.ttf")),
    "Light Display": ("Light Display", ("segoeuil.ttf", "segoeuisl.ttf", "segoeui.ttf", "seguisb.ttf")),
}


def _display_font(px, variation="Semibold Display"):
    px = max(8, int(px))
    key = ("display", px, variation)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    font = None
    variable, fallbacks = _VARIABLE_FACES.get(variation, _VARIABLE_FACES["Semibold Display"])
    try:
        font = ImageFont.truetype(_os.path.join(_FONT_DIR, "SegUIVar.ttf"), px)
        font.set_variation_by_name(variable)
    except Exception:
        font = None
        for name in fallbacks:
            try:
                font = ImageFont.truetype(_os.path.join(_FONT_DIR, name), px)
                break
            except Exception:
                continue
        if font is None:
            font = _font(px)
    _FONT_CACHE[key] = font
    return font


def _cjk_font(px, weight="regular"):
    px = max(8, int(px))
    key = ("cjk", px, weight)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    names = (("msyhbd.ttc", "simhei.ttf", "msyh.ttc") if weight == "bold"
             else ("msyh.ttc", "simhei.ttf", "msyhbd.ttc"))
    font = None
    for name in names:
        path = _os.path.join(_FONT_DIR, name)
        try:
            if name.lower().endswith(".ttc"):
                try:
                    font = ImageFont.truetype(path, px, index=1)   # 微软雅黑 UI
                except Exception:
                    font = ImageFont.truetype(path, px)
            else:
                font = ImageFont.truetype(path, px)
            break
        except Exception:
            continue
    if font is None:
        font = _font(px)
    _FONT_CACHE[key] = font
    return font


def _vgrad(size, stops):
    """竖向多段渐变（RGB）。stops = [(0..1, rgb), ...]。"""
    w, h = size
    strip = Image.new("RGB", (1, max(1, h)))
    px = strip.load()
    for y in range(h):
        t = y / float(max(1, h - 1))
        value = stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if t <= p1 or i == len(stops) - 2:
                f = 0.0 if p1 == p0 else max(0.0, min(1.0, (t - p0) / float(p1 - p0)))
                value = _mix_rgb(c0, c1, f)
                break
        px[0, y] = value
    return strip.resize((w, h), Image.Resampling.BILINEAR)


def _status_default_hexes():
    """theme_palette 的默认偏低/告急 hex；模块不可用时退回同值常量（离屏/精简环境）。"""
    if not _STATUS_DEFAULT_CACHE:
        low, critical = _STATUS_LOW_FALLBACK, _STATUS_CRITICAL_FALLBACK
        try:
            import theme_palette
            low = theme_palette.LOW_COLORS[theme_palette.DEFAULT_LOW]["hex"]
            critical = theme_palette.CRITICAL_COLORS[theme_palette.DEFAULT_CRITICAL]["hex"]
        except Exception:
            pass
        _STATUS_DEFAULT_CACHE["low"] = low
        _STATUS_DEFAULT_CACHE["critical"] = critical
    return _STATUS_DEFAULT_CACHE["low"], _STATUS_DEFAULT_CACHE["critical"]


def _status_rgb(value, fallback_hex):
    """把 host 里的状态色（#rrggbb / rrggbb / 三元组）安全转成 RGB；坏值退回默认 hex。"""
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        try:
            rgb = tuple(max(0, min(255, int(round(float(value[i]))))) for i in range(3))
            return rgb
        except Exception:
            pass
    try:
        s = str(value or "").strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) == 6:
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        pass
    try:
        s = str(fallback_hex).strip().lstrip("#")
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return (137, 154, 171)


def _status_tone(value, fallback_hex):
    """由配置的状态 hex 派生整套仪表色：signal/bright/deep/glow/ink，按 RGB 缓存。"""
    signal = _status_rgb(value, fallback_hex)
    cached = _STATUS_TONE_CACHE.get(signal)
    if cached is not None:
        return cached
    deep = _mix_rgb(signal, (18, 22, 34), 0.42)
    tone = {
        "signal": signal,
        "bright": _mix_rgb(signal, _WHITE, 0.52),
        "deep": deep,
        "glow": _mix_rgb(signal, deep, 0.18),
        "ink": _mix_rgb((250, 250, 252), signal, 0.10),
    }
    _STATUS_TONE_CACHE[signal] = tone
    return tone


def _widget_tone(level, charging, accent):
    if level is None:
        return _TONE_DIM
    if charging:
        return _TONE_CHARGE
    if level >= 50:
        return _ACCENT_TONES.get(str(accent or "mint").lower(), _ACCENT_TONES["mint"])
    default_low, default_critical = _status_default_hexes()
    options = _tray_options()
    if level >= 20:
        return _status_tone(options.get("status_low"), default_low)
    return _status_tone(options.get("status_critical"), default_critical)


# ---------------------------------------------------------------------------
# Win32
# ---------------------------------------------------------------------------

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
ABM_GETSTATE = 0x00000004
ABS_AUTOHIDE = 0x00000001
SHELL_CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW")

_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


def screen_pixel(x, y):
    """取屏幕上某个点的 RGB。用来让半透明边缘混进任务栏的真实底色。

    为什么不直接用固定色号：任务栏是亚克力/壁纸透色，颜色会随壁纸变。
    用固定色号当透明色键时，抗锯齿的边缘像素混的是那个固定色，于是留下
    一圈"脏边"（用户反馈的锯齿感就是这么来的）。
    """
    try:
        hdc = _user32.GetDC(0)
        if not hdc:
            return None
        try:
            value = _gdi32.GetPixel(hdc, int(x), int(y))
        finally:
            _user32.ReleaseDC(0, hdc)
        if value in (-1, 0xFFFFFFFF):
            return None
        return (value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)
    except Exception:
        return None


class APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge", wintypes.UINT),
        ("rc", wintypes.RECT),
        ("lParam", ctypes.c_ssize_t),
    ]


_shell32.SHAppBarMessage.restype = ctypes.c_size_t
_shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(APPBARDATA)]

_user32.FindWindowW.restype = wintypes.HWND
_user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.FindWindowExW.restype = wintypes.HWND
_user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND,
                                  wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_user32.SetWindowPos.restype = wintypes.BOOL
_user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT]
_user32.GetDpiForWindow.restype = wintypes.UINT
_user32.GetDpiForWindow.argtypes = [wintypes.HWND]
_user32.MonitorFromWindow.restype = wintypes.HANDLE
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.GetMonitorInfoW.restype = wintypes.BOOL
# 注意：不要给 GetMonitorInfoW 设 argtypes —— 设成 POINTER(c_void_p) 后传 byref(结构体)
# 会以 ERROR_INVALID_PARAMETER(87) 失败，返回值恒为 0，全屏检测会永远判 False
# （1.5.1 修的就是这个：游戏里小组件一直压在画面上）。
_user32.SetProcessDPIAware.restype = wintypes.BOOL


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def taskbar_rect():
    """任务栏矩形 (left, top, right, bottom)；取不到返回 None。"""
    hwnd = _user32.FindWindowW("Shell_TrayWnd", None)
    if not hwnd:
        return None
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def cursor_pos():
    """光标屏幕坐标 (x, y)；取不到返回 None。"""
    try:
        pt = wintypes.POINT()
        if _user32.GetCursorPos(ctypes.byref(pt)):
            return (pt.x, pt.y)
    except Exception:
        pass
    return None


def taskbar_visible():
    hwnd = _user32.FindWindowW("Shell_TrayWnd", None)
    return bool(hwnd and _user32.IsWindowVisible(hwnd))


def tray_rect():
    """通知区域矩形 (left, top, right, bottom)；取不到返回 None。"""
    taskbar = _user32.FindWindowW("Shell_TrayWnd", None)
    if not taskbar:
        return None
    tray = _user32.FindWindowExW(taskbar, None, "TrayNotifyWnd", None)
    if not tray:
        return None
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(tray, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def _monitor_rect(hwnd):
    """窗口所在显示器的物理矩形 (left, top, right, bottom)；失败返回 None。"""
    monitor = _user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    if not monitor:
        return None
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    m = info.rcMonitor
    return (m.left, m.top, m.right, m.bottom)


def taskbar_autohide():
    """任务栏是不是设成了「自动隐藏」。游戏里任务栏滑走了，但 IsWindowVisible 仍为真。"""
    data = APPBARDATA()
    data.cbSize = ctypes.sizeof(APPBARDATA)
    try:
        state = _shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(data))
    except Exception:
        return False
    return bool(state & ABS_AUTOHIDE)


def _window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    try:
        _user32.GetClassNameW(hwnd, buf, 256)
    except Exception:
        return ""
    return buf.value


def is_fullscreen_window(hwnd):
    """给定窗口是否全屏（独占全屏 / 无边框全屏 / 最大化都算）。

    无边框游戏（Apex 之类）的窗口常常是「宽度铺满、高度差一条任务栏」，
    严格的矩形相等判断会漏掉它，结果小组件就压在游戏画面上了。这里改成：
    ① 宽高都铺满 → 全屏；
    ② 宽度铺满、高度吃掉九成以上，且（任务栏自动隐藏 或 窗口没有标题栏）→ 也算全屏。
    普通最大化的窗口有标题栏、任务栏也在，不会被误判。
    """
    if not hwnd:
        return False
    if _window_class(hwnd) in SHELL_CLASSES:
        return False
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    mon = _monitor_rect(hwnd)
    if mon is None:
        return False
    mw = mon[2] - mon[0]
    mh = mon[3] - mon[1]
    if mw <= 0 or mh <= 0:
        return False
    iw = min(rect.right, mon[2]) - max(rect.left, mon[0])
    ih = min(rect.bottom, mon[3]) - max(rect.top, mon[1])
    if iw <= 0 or ih <= 0:
        return False
    full_w = iw >= mw - 4
    full_h = ih >= mh - 4
    if full_w and full_h:
        return True
    if full_w and ih >= mh * 0.90:
        if taskbar_autohide():
            return True
        style = _user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
        if not (style & WS_CAPTION):
            return True
    return False


def foreground_fullscreen():
    """前台窗口是否全屏（全屏游戏/视频）。"""
    return is_fullscreen_window(_user32.GetForegroundWindow())


# ---------------------------------------------------------------------------
# 绘制
# ---------------------------------------------------------------------------

def _host_module():
    """拿到「正在运行的那个 razer_tray 模块」。

    冻结版（PyInstaller）里入口脚本的模块名是 `__main__`，此时再 `import razer_tray`
    会把这个文件重新执行一遍，得到一份全新的模块级状态（`ICON_OPTIONS` 又变回默认的
    tile/mint）。小组件的样式就是被这个坑住的：改配置一点反应都没有。
    所以优先用 `__main__`，判定标准是它身上有 `ICON_OPTIONS`。
    """
    import sys
    mod = sys.modules.get("__main__")
    if mod is not None and hasattr(mod, "ICON_OPTIONS"):
        return mod
    import razer_tray as _rt
    return _rt


_HOST_MODULE_IMPL = _host_module


def _tray_options() -> dict:
    """无副作用读取当前托盘选项：只认已载入模块，或测试显式替换过的 `_host_module`。

    `_host_module()` 的原始实现找不到宿主时会 `import razer_tray`（会执行整个入口脚本）。
    纯渲染/离屏测试不应被一次取色触发这种导入，所以这里先从 sys.modules 找；若
    调用方 monkeypatch 了 `_host_module`（提供假 ICON_OPTIONS），则直接问它。都没有就返回 {}，
    由调用方退回 mint / theme_palette 默认状态色。
    """
    import sys
    for modname in ("__main__", "razer_tray"):
        mod = sys.modules.get(modname)
        opts = getattr(mod, "ICON_OPTIONS", None)
        if isinstance(opts, dict):
            return opts
    if _host_module is not _HOST_MODULE_IMPL:
        try:
            opts = getattr(_host_module(), "ICON_OPTIONS", None)
            if isinstance(opts, dict):
                return opts
        except Exception:
            pass
    return {}


def _tray_style() -> str:
    """托盘当前用的图标样式（透明底那套）。取不到就当 tile。"""
    try:
        return str(_tray_options().get("style") or "tile")
    except Exception:
        return "tile"


def _peek_tray_accent() -> str:
    """只读已载入的托盘强调色；未载入宿主时不触发导入，回退 mint。"""
    try:
        value = _tray_options().get("accent")
        return str(value or "mint").strip().lower() or "mint"
    except Exception:
        return "mint"


def _tray_accent() -> str:
    """托盘当前强调色名（mint/blue/purple/orange/pink），给曜石仪表与悬停卡片用；取不到当 mint。"""
    return _peek_tray_accent()


def _tooltip_accent(style=None) -> str:
    """悬停卡片的强调色：ring 固定 mint；signature / auto 实时取托盘当前 icon_accent。"""
    if style == "ring":
        return "mint"
    return _tray_accent()


_TOOLTIP_COPY = {
    "zh-CN": {"title": "鼠标", "charging": "充电中", "discharging": "放电中", "waiting": "等待读数"},
    "en-US": {"title": "Mouse", "charging": "Charging", "discharging": "Discharging", "waiting": "Waiting for reading"},
}


def _tooltip_copy() -> dict:
    """悬停卡片内部文案：只读当前托盘 language；缺失/未知值退回 zh-CN（中文输出保持原样）。"""
    try:
        lang = str(_tray_options().get("language") or "zh-CN").strip().lower().replace("_", "-")
    except Exception:
        lang = "zh-cn"
    return _TOOLTIP_COPY["en-US" if lang in ("en-us", "en") else "zh-CN"]


# ---------------------------------------------------------------------------
# 曜石仪表（signature）；auto 另走托盘图标原路径
# ---------------------------------------------------------------------------

_SIG_SS = 4          # 形状层超采样倍数；文字层不参与缩放，直接按目标 DPI 由 FreeType 栅格化
_SIG_H = 36.0        # 胶囊逻辑高度（比旧版更扁一点，@125% 为 45px，贴在 60px 任务栏里不顶格）


def _render_signature(level, charging, scale, hover, accent, width, bg):
    tone = _widget_tone(level, charging, accent)
    sig, bright, deep, ink, glow = (tone["signal"], tone["bright"], tone["deep"],
                                    tone["ink"], tone["glow"])
    ss = _SIG_SS
    h = max(12, int(round(_SIG_H * scale)))
    pad_l = int(round(11.0 * scale))
    glyph_w = int(round(25.0 * scale))
    gap = int(round(7.2 * scale))
    pad_r = int(0.5 + 11.4 * scale)
    fpx = max(10, int(round(22.0 * scale)))
    ppx = max(8, int(round(15.6 * scale)))
    font = _display_font(fpx, "Semibold Display")
    pfont = _display_font(ppx, "Semibold Display")
    label = "--" if level is None else str(int(level))
    db = font.getbbox(label)
    rb = font.getbbox("0")
    pb = pfont.getbbox("%")
    unit_gap = max(1, int(round(1.15 * scale)))
    if level is None:
        unit_gap = max(0, int(round(0.3 * scale)))
    text_w = (db[2] - db[0]) + unit_gap + (pb[2] - pb[0])
    w = int(width) if width is not None else (pad_l + glyph_w + gap + text_w + pad_r)
    w = max(8, w)
    big_w, big_h = w * ss, h * ss
    q = scale * ss

    # 石墨底：顶部受一点环境光，向下沉到近黑；悬停整体抬起一档。
    if hover:
        stops = [(0.0, (46, 54, 64)), (0.48, (29, 35, 43)), (1.0, (17, 21, 27))]
    else:
        stops = [(0.0, (35, 41, 49)), (0.46, (21, 25, 32)), (1.0, (12, 15, 20))]
    mask = Image.new("L", (big_w, big_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, big_w - 1, big_h - 1],
                                           radius=big_h / 2.0, fill=255)
    layer = _vgrad((big_w, big_h), stops).convert("RGBA")
    layer.putalpha(mask)

    # 仪表背后的强调色氛围光 + 右侧很淡的冷色环境反光（保持石墨为主，不染成霓虹底板）。
    gcx = (pad_l + glyph_w * 0.5) * ss + q
    gcy = big_h * 0.52
    amb = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    ad = ImageDraw.Draw(amb)
    rx, ry = big_h * (0.90 if not hover else 1.02), big_h * 0.64
    ad.ellipse([gcx - rx, gcy - ry, gcx + rx, gcy + ry],
               fill=glow + (52 if hover else 36,))
    ad.ellipse([big_w * 0.63, big_h * 0.1, big_w * 1.12, big_h * 0.9],
               fill=(130, 154, 180, 16 if not hover else 22))
    amb = amb.filter(ImageFilter.GaussianBlur(big_h * 0.105))
    amb.putalpha(ImageChops.multiply(amb.getchannel("A"), mask))
    layer = Image.alpha_composite(layer, amb)

    # 发丝描边：上缘亮、下缘隐去，颜色只带一点信号色，避免亚克力任务栏上出现死白亮圈。
    rim_w = max(1, int(round(0.92 * scale))) * ss
    rim_a = Image.new("L", (big_w, big_h), 0)
    ImageDraw.Draw(rim_a).rounded_rectangle([0, 0, big_w - 1, big_h - 1],
                                            radius=big_h / 2.0, outline=255, width=rim_w)
    ramp = Image.new("L", (1, big_h))
    rp = ramp.load()
    top, mid, bot = (86, 44, 24) if hover else (62, 32, 16)
    for y in range(big_h):
        t = y / float(max(1, big_h - 1))
        v = top + (mid - top) * (t / 0.5) if t < 0.5 else mid + (bot - mid) * ((t - 0.5) / 0.5)
        rp[0, y] = int(round(v))
    rim_alpha = ImageChops.multiply(rim_a, ramp.resize((big_w, big_h), Image.Resampling.BILINEAR))
    rim = Image.new("RGBA", (big_w, big_h), _mix_rgb(sig, _WHITE, 0.62) + (0,))
    rim.putalpha(rim_alpha)
    layer = Image.alpha_composite(layer, rim)

    # 电量仪表：圆角电池轮廓 + 内部按比例铺满的渐变能量柱；充电时换成发光闪电。
    fx = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    amount = 0.0 if level is None else max(0.0, min(100.0, float(level))) / 100.0
    fill_rgba = None
    bloom = None
    if level is not None and charging:
        hh = 20.8 * q
        ww = hh * 0.60
        cx = (pad_l + glyph_w * 0.5) * ss + 0.25 * q
        cy = big_h / 2.0 + 0.15 * q
        pts = [(cx + ww * 0.10, cy - hh / 2.0),
               (cx - ww * 0.56, cy + hh * 0.065),
               (cx - ww * 0.055, cy + hh * 0.065),
               (cx - ww * 0.16, cy + hh / 2.0),
               (cx + ww * 0.56, cy - hh * 0.10),
               (cx + ww * 0.035, cy - hh * 0.10)]
        bm = Image.new("L", (big_w, big_h), 0)
        ImageDraw.Draw(bm).polygon(pts, fill=255)
        fill_rgba = _vgrad((big_w, big_h), [(0.0, _mix_rgb(bright, _WHITE, 0.25)),
                                             (0.48, sig), (1.0, _mix_rgb(sig, deep, 0.28))]).convert("RGBA")
        fill_rgba.putalpha(bm)
        halo = bm.filter(ImageFilter.GaussianBlur(q * 1.9)).point(lambda v: min(255, int(v * 1.55)))
        bloom = Image.new("RGBA", (big_w, big_h), glow + (0,))
        bloom.putalpha(ImageChops.multiply(halo, mask))
    else:
        bw, bh = 22.0 * q, 12.6 * q
        total = bw + 3.0 * q
        x0 = pad_l * ss + (glyph_w * ss - total) / 2.0
        cy = big_h / 2.0
        y0, y1 = cy - bh / 2.0, cy + bh / 2.0
        stroke = max(1, int(round(1.36 * q)))
        fx_draw = ImageDraw.Draw(fx)
        fx_draw.rounded_rectangle([x0, y0, x0 + bw, y1], radius=4.3 * q,
                                  fill=sig + (30,), outline=sig + (232,), width=stroke)
        nub_w, nub_h = 1.95 * q, bh * 0.38
        nx0 = x0 + bw + 1.05 * q
        fx_draw.rounded_rectangle([nx0, cy - nub_h / 2.0, nx0 + nub_w, cy + nub_h / 2.0],
                                  radius=nub_w * 0.48, fill=bright + (226,))
        if amount > 0:
            inset = 2.15 * q
            ix0, ix1 = x0 + inset, x0 + bw - inset
            iy0, iy1 = y0 + inset, y1 - inset
            fw = max(1.4 * q, (ix1 - ix0) * amount)
            fillmask = Image.new("L", (big_w, big_h), 0)
            ImageDraw.Draw(fillmask).rounded_rectangle(
                [ix0, iy0, ix0 + fw, iy1],
                radius=min((iy1 - iy0) / 2.0, fw / 2.0), fill=255)
            fill_rgba = _vgrad((big_w, big_h), [(0.0, _mix_rgb(bright, _WHITE, 0.18)),
                                                (0.50, sig),
                                                (1.0, _mix_rgb(sig, deep, 0.55))]).convert("RGBA")
            fill_rgba.putalpha(fillmask)
            bloom_mask = fillmask.filter(ImageFilter.GaussianBlur(q * 1.25)).point(lambda v: int(v * 0.42))
            bloom = Image.new("RGBA", (big_w, big_h), glow + (0,))
            bloom.putalpha(ImageChops.multiply(bloom_mask, mask))
    if bloom is not None:
        layer = Image.alpha_composite(layer, bloom)
    if fill_rgba is not None:
        layer = Image.alpha_composite(layer, fill_rgba)
    layer = Image.alpha_composite(layer, fx)

    # 形状层降采样后与任务栏采样底色合成；透明角精确回到 bg，圆边则是 bg 与石墨的平滑过渡。
    layer = layer.resize((w, h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w, h), tuple(bg) + (255,))
    canvas = Image.alpha_composite(canvas, layer).convert("RGB")

    # 读数：近白大数字 + 小一号、同基线的强调色百分号；位置按字形墨迹而不是行框对齐。
    origin_y = int(round(h / 2.0 - (rb[1] + rb[3]) / 2.0))
    xd = pad_l + glyph_w + gap - db[0]
    draw = ImageDraw.Draw(canvas)
    draw.text((xd, origin_y), label, font=font, fill=ink)
    baseline = origin_y + rb[3]
    xp = pad_l + glyph_w + gap + (db[2] - db[0]) + unit_gap - pb[0]
    pct_col = sig if level is not None else _mix_rgb(sig, (190, 200, 212), 0.45)
    draw.text((xp, baseline - pb[3]), "%", font=pfont, fill=pct_col)
    return canvas, w, h


def render_capsule(level, charging, scale, hover=False, show_icon=True, width=None,
                   icon_style=None, bg=None):
    """画任务栏上的电量胶囊，返回 (PIL.Image, 宽, 高)。

    * `signature`（默认）：曜石仪表——石墨胶囊里一枚随电量注满的电池（充电时换成闪电），
      大号近白读数配小一号的强调色百分号。充足档（>=50%）取 `_tray_accent()` 当前选中的
      强调色，所以切换薄荷/浅蓝/藕紫/杏橙/蜜桃会立刻给仪表换色；偏低（20–49%）取
      ICON_OPTIONS['status_low']、告急（<20%）取 ICON_OPTIONS['status_critical']
      （theme_palette 的默认鸢尾紫/玫红或用户所选替代色，亮/深/辉光/墨色都由该 hex 派生），
      充电用冰蓝闪电，未知用中性灰。
    * `auto`：跟随电量图标——与 2.0.0 相同，直接调用 `rt.make_icon(...)` 把托盘当前选中的
      icon_style 图标画进胶囊（图标自带数字），icon_accent / icon_hide_bg 全部由托盘设置决定；
      透明底与曜石不透明底两种图标都原样复用。任何非 ring/signature 的旧值都别名到此。
    * `ring`：1.5 起的细圆环 + 百分比，保留为经典样式；固定状态色板，不受 icon_accent 影响。
      `show_icon=False` 沿用旧的纯文字回退。

    `bg` 是贴图用的底色（默认 KEY）。Tk 的 -transparentcolor 只认"完全等于这个颜色"的像素。
    曜石仪表把形状层按目标 DPI 超采样后与 bg 合成，文字直接按目标尺寸栅格化；auto/ring 的
    抗锯齿也混向 bg，因此深浅任务栏、亚克力透色和 100%–200% 缩放下边缘都保持干净。

    返回的图片始终是不透明 RGB，宽高为物理像素，和旧接口一致。
    """
    bg = KEY_RGB if bg is None else bg
    style = icon_style or WIDGET_ICON_STYLE
    if show_icon and style == "signature":
        return _render_signature(level, charging, scale, hover, _tray_accent(), width, bg)
    if show_icon and style not in (None, "", "ring"):
        return _render_tray_capsule(level, charging, scale, hover, width, bg)
    return _render_classic_capsule(level, charging, scale, hover, show_icon, width, style, bg)


def _render_tray_capsule(level, charging, scale, hover, width, bg):
    """`auto`「跟随电量图标」：恢复 2.0.0 的 icon-mode 原路径。

    图标由托盘的 `rt.make_icon` 按当前 ICON_OPTIONS（icon_style / icon_accent /
    icon_hide_bg）现场绘制，尺寸为 CAPSULE_H 的 0.98 倍，本身已含百分比数字，不再另写文字。
    透明底图标直接叠在任务栏上；关闭透明底时，icon_styles 的新曜石不透明图标经同一入口
    自动生效，这里不做任何二次改色或替换。返回尺寸/位置/悬停底板都与 2.0.0 一致。
    """
    h = int(round(CAPSULE_H * scale))
    pad = int(round(PAD * scale))
    icon_w = int(round(CAPSULE_H * 0.98 * scale))
    w = width or (pad * 2 + icon_w + int(round(3 * scale)))
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img, "RGBA")
    if hover:
        draw.rounded_rectangle(
            [0, 0, w - 1, h - 1], radius=h // 2,
            fill=HOVER_BG, outline=(255, 255, 255, 40), width=1,
        )
    icon = _widget_icon(level, charging, scale, "auto", box_size=icon_w)
    if icon is not None:
        img.paste(icon, (pad, (h - icon.height) // 2), icon)
    return img, w, h


def _render_classic_capsule(level, charging, scale, hover, show_icon, width, style, bg):
    """`ring` 经典细圆环 / `show_icon=False` 纯文字回退，坐标与固定状态色板保持 1.5 以来原样。"""
    h = int(round(CAPSULE_H * scale))
    font = _font(int(round(FONT_SIZE * scale)))
    text = "--%" if level is None else "%d%%" % int(level)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    box = tmp.textbbox((0, 0), text, font=font)
    text_w = box[2] - box[0]
    text_h = box[3] - box[1]
    pad = int(round(PAD * scale))
    icon_w = int(round(ICON_W * scale)) if show_icon else 0
    gap = int(round(GAP * scale)) if show_icon else 0
    w = width or (pad * 2 + icon_w + gap + text_w + int(round(3 * scale)))

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img, "RGBA")
    if hover:
        draw.rounded_rectangle(
            [0, 0, w - 1, h - 1], radius=h // 2,
            fill=HOVER_BG, outline=(255, 255, 255, 40), width=1,
        )

    color = TEXT_DIM if level is None else level_color(level, charging)
    x = pad
    if show_icon:
        icon = _widget_icon(level, charging, scale, style)
        if icon is not None:
            img.paste(icon, (x, (h - icon.height) // 2), icon)
            x += icon_w + gap

    draw.text(
        (x, (h - text_h) / 2 - box[1]),
        text, font=font, fill=color + (255,),
    )
    return img, w, h


def _widget_icon(level, charging, scale, style=None, box_size=None):
    """小组件方形图标：ring（及无独立方形图标时的兜底）用细圆环；auto 等交给托盘 rt.make_icon。

    box_size 是 auto 图标模式的最终物理像素边长；返回值保留图标自身的透明通道，
    是否带底、什么配色完全由当前 ICON_OPTIONS 决定。绘制失败时沿用旧兜底细圆环。
    """
    style = WIDGET_ICON_STYLE if style is None else style
    if style in (None, "", "ring", "signature"):
        return _ring_icon(level, charging, scale)
    try:
        rt = _host_module()
        d = int(box_size) if box_size else max(12, int(round((ICON_W + 2) * scale)))
        return rt.make_icon(level, charging, d, with_pct=True).convert("RGBA")
    except Exception:
        return _ring_icon(level, charging, scale)


def _ring_icon(level, charging, scale):
    """细圆环，进度按电量铺（1.5 起的老样子）。"""
    d = max(10, int(round(ICON_W * scale)))
    ss = 6
    S = d * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    w = max(1, int(round(1.6 * ss)))
    pad = w / 2.0 + 0.5 * ss
    box = [pad, pad, S - pad, S - pad]
    draw.ellipse(box, outline=RING_TRACK, width=w)
    pct = 0.0 if level is None else max(0.0, min(100.0, float(level))) / 100.0
    color = TEXT_DIM if level is None else level_color(level, charging)
    if pct > 0:
        draw.arc(box, start=-90, end=-90 + 360 * pct, fill=color + (255,), width=w)
    return img.resize((d, d), Image.LANCZOS)


def render_tooltip(name, level, charging, estimate_text, when_text, scale, bg=None, accent=None):
    """悬停卡片：深色石墨玻璃 + 顶部受光描边，返回 (PIL.Image, 宽, 高)。

    版式仍是五件事：设备名、大号电量、状态、预计、数据时间。电量用大号细体衬线数字
    （与 WebView 仪表同一种光学字号）配状态色；状态收进带 LED 的胶囊徽标；预计行用
    较亮的正文色，数据时间降到次级灰。空行自动省略并收高卡片。`bg` 是任务栏采样底色。

    `accent` 指定充足档的状态色名；不传时只读已载入托盘的 icon_accent（不会触发导入）。
    TaskbarWidget 会显式传入：signature / auto 与当前托盘强调色同步，ring 用固定 mint。
    偏低 / 告急档不在这里传色，而是由 `_widget_tone` 读取状态色板（与胶囊同一套）。

    内部回退文案跟随托盘 ICON_OPTIONS['language']：zh-CN 默认「鼠标 / 充电中 / 放电中 /
    等待读数」，en-US 为「Mouse / Charging / Discharging / Waiting for reading」。设备名、
    预计与 when_text 由调用方传入，这里只负责缺省标题与状态；宽度仍按实际文字测量，版式不变。
    """
    bg = KEY_RGB if bg is None else bg
    accent = accent or _peek_tray_accent()
    tone = _widget_tone(level, charging, accent)
    sig, ink, glow = tone["signal"], tone["ink"], tone["glow"]
    copy = _tooltip_copy()
    title_text = (name or copy["title"])[:26]
    digits = "--" if level is None else str(int(level))
    status = copy["charging"] if charging else (copy["discharging"] if level is not None else copy["waiting"])
    estimate_text = estimate_text or ""
    when_text = when_text or ""

    tpx = max(10, int(round(13.4 * scale)))
    bpx = max(16, int(round(31.0 * scale)))
    upx = max(10, int(round(11.0 * scale)))
    cpx = max(10, int(round(11.0 * scale)))
    epx = max(10, int(round(11.3 * scale)))
    wpx = max(9, int(round(10.4 * scale)))
    tfont = _cjk_font(tpx, "bold")
    bfont = _display_font(bpx, "Light Display")
    ufont = _display_font(upx, "Semibold Display")
    cfont = _cjk_font(cpx, "bold")
    efont = _cjk_font(epx, "regular")
    wfont = _cjk_font(wpx, "regular")

    tb = tfont.getbbox(title_text)
    rb = bfont.getbbox("0")
    db = bfont.getbbox(digits)
    ub = ufont.getbbox("%")
    cb = cfont.getbbox(status)
    eb = efont.getbbox(estimate_text) if estimate_text else None
    wb = wfont.getbbox(when_text) if when_text else None

    pad_x = int(round(16.6 * scale))
    pad_top = int(round(15.4 * scale))
    pad_bot = int(round(15.2 * scale))
    radius = int(round(17.0 * scale))
    gap_unit = max(1, int(round(1.6 * scale)))
    if level is None:
        gap_unit = max(0, int(round(0.3 * scale)))
    big_w = (db[2] - db[0]) + gap_unit + (ub[2] - ub[0])

    chip_h = int(round(21.5 * scale))
    chip_padx = int(round(8.6 * scale))
    dot_d = max(4, int(round(4.6 * scale)))
    dot_gap = int(round(5.2 * scale))
    chip_w = chip_padx * 2 + dot_d + dot_gap + (cb[2] - cb[0])
    gap_chip = int(round(11.5 * scale))
    row2_w = big_w + gap_chip + chip_w

    title_w = tb[2] - tb[0]
    line_ws = [((b[2] - b[0]) if b else 0) for b in (eb, wb)]
    content_w = max(title_w, row2_w, max(line_ws))
    w = max(int(round(232.0 * scale)), min(int(round(382.0 * scale)), content_w + 2 * pad_x))

    # 竖向节奏：标题 -> 读数行 -> 发丝分隔线 -> 预计 -> 数据时间。
    y_ink = pad_top
    title_oy = y_ink - tb[1]
    title_bottom = y_ink + (tb[3] - tb[1])
    big_ink_top = title_bottom + int(round(8.4 * scale))
    big_oy = big_ink_top - rb[1]
    big_bottom = big_oy + rb[3]
    row2_center = (big_oy + rb[1] + big_bottom) / 2.0
    chip_top = int(round(row2_center - chip_h / 2.0))
    chip_bottom = chip_top + chip_h
    chip_x = pad_x + big_w + gap_chip

    has_detail = bool(estimate_text or when_text)
    e_oy = w_oy = None
    div_y = None
    if has_detail:
        div_y = big_bottom + int(round(10.6 * scale))
        detail_top = div_y + int(round(10.6 * scale))
        if estimate_text:
            e_oy = detail_top - eb[1]
            e_bottom = detail_top + (eb[3] - eb[1])
        else:
            e_bottom = detail_top
        if when_text:
            wy = (e_bottom + int(round(4.6 * scale))) if estimate_text else detail_top
            w_oy = wy - wb[1]
            last_bottom = wy + (wb[3] - wb[1])
        else:
            last_bottom = e_bottom
        h = last_bottom + pad_bot
    else:
        h = max(big_bottom, chip_bottom) + pad_bot
    w, h = int(w), int(h)

    ss = _SIG_SS
    bw, bh = w * ss, h * ss
    q = scale * ss
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=radius * ss, fill=255)
    layer = _vgrad((bw, bh), [(0.0, (34, 40, 48)), (0.38, (22, 26, 33)), (1.0, (13, 16, 21))]).convert("RGBA")
    layer.putalpha(mask)

    # 读数区背后一汪很淡的状态色辉光，右上角一点冷色玻璃反光。
    amb = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ad = ImageDraw.Draw(amb)
    gx = (pad_x + big_w * 0.42) * ss
    gy = (row2_center - chip_h * 0.05) * ss + q * 3
    ad.ellipse([gx - q * 57, gy - q * 27, gx + q * 57, gy + q * 27], fill=glow + (58,))
    ad.ellipse([bw * 0.63, -bh * 0.42, bw * 1.08, bh * 0.66], fill=(118, 150, 186, 27))
    amb = amb.filter(ImageFilter.GaussianBlur(q * 14))
    amb.putalpha(ImageChops.multiply(amb.getchannel("A"), mask))
    layer = Image.alpha_composite(layer, amb)

    rim_px = max(1, int(round(1.0 * scale))) * ss
    rim_a = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(rim_a).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=radius * ss,
                                            outline=255, width=rim_px)
    ramp = Image.new("L", (1, bh))
    rp = ramp.load()
    top, mid, bot = 92, 40, 22
    for y in range(bh):
        t = y / float(max(1, bh - 1))
        v = top + (mid - top) * (t / 0.42) if t < 0.42 else mid + (bot - mid) * ((t - 0.42) / 0.58)
        rp[0, y] = int(round(v))
    rim_alpha = ImageChops.multiply(rim_a, ramp.resize((bw, bh), Image.Resampling.BILINEAR))
    rim_col = _mix_rgb(sig, (224, 234, 244), 0.78) if level is not None else (198, 211, 224)
    rim = Image.new("RGBA", (bw, bh), rim_col + (0,))
    rim.putalpha(rim_alpha)
    layer = Image.alpha_composite(layer, rim)

    if div_y is not None:
        dl = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dl)
        x0, x1 = pad_x * ss, (w - pad_x) * ss
        yy = int(round(div_y * ss))
        th = max(1, int(round(0.72 * scale))) * ss
        dd.rectangle([x0, yy, x1, yy + th], fill=_mix_rgb(sig, (214, 226, 238), 0.80) + (255,))
        line_ramp = Image.new("L", (bw, 1), 0)
        lp = line_ramp.load()
        for x in range(bw):
            if x0 <= x <= x1:
                lp[x, 0] = int(round(36 + (17 - 36) * ((x - x0) / float(max(1, x1 - x0)))))
        line_ramp = line_ramp.resize((bw, bh), Image.Resampling.BILINEAR)
        dl.putalpha(ImageChops.multiply(dl.getchannel("A"), line_ramp))
        layer = Image.alpha_composite(layer, dl)

    # 状态徽标：信号色只在底板、描边、LED 上轻轻体现，文字稍微提亮保证小字号可读。
    bx0 = chip_x * ss
    bx1 = (chip_x + chip_w) * ss - 1
    by0, by1 = chip_top * ss, chip_bottom * ss - 1
    glowm = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(glowm).ellipse([bx0, by0, bx1, by1], fill=44)
    glowm = glowm.filter(ImageFilter.GaussianBlur(q * 2.2))
    chip_glow = Image.new("RGBA", (bw, bh), glow + (0,))
    chip_glow.putalpha(glowm)
    layer = Image.alpha_composite(layer, chip_glow)
    plate = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle(
        [bx0, by0, bx1, by1], radius=(by1 - by0) / 2.0,
        fill=_mix_rgb((22, 27, 34), sig, 0.13) + (236,),
        outline=_mix_rgb((36, 44, 54), sig, 0.38) + (190,), width=ss)
    layer = Image.alpha_composite(layer, plate)
    dcx = bx0 + (chip_padx + dot_d / 2.0) * ss
    dcy = (by0 + by1) / 2.0
    dr = dot_d / 2.0 * ss
    dg = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(dg).ellipse([dcx - dr * 1.5, dcy - dr * 1.5, dcx + dr * 1.5, dcy + dr * 1.5], fill=200)
    dg = dg.filter(ImageFilter.GaussianBlur(dr * 0.9))
    dot_glow = Image.new("RGBA", (bw, bh), glow + (0,))
    dot_glow.putalpha(dg)
    layer = Image.alpha_composite(layer, dot_glow)
    dot = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(dot).ellipse([dcx - dr, dcy - dr, dcx + dr, dcy + dr],
                                fill=_mix_rgb(sig, _WHITE, 0.12) + (255,))
    layer = Image.alpha_composite(layer, dot)

    layer = layer.resize((w, h), Image.Resampling.LANCZOS)
    canvas = Image.alpha_composite(Image.new("RGBA", (w, h), tuple(bg) + (255,)), layer).convert("RGB")
    draw = ImageDraw.Draw(canvas)

    draw.text((pad_x - tb[0], title_oy), title_text, font=tfont, fill=(238, 243, 248))
    draw.text((pad_x - db[0], big_oy), digits, font=bfont,
              fill=ink if level is not None else _TONE_DIM["ink"])
    draw.text((pad_x + (db[2] - db[0]) + gap_unit - ub[0], big_bottom - ub[3]), "%", font=ufont,
              fill=sig if level is not None else _mix_rgb(sig, (184, 198, 212), 0.5))
    ctext_x = chip_x + chip_padx + dot_d + dot_gap - cb[0]
    c_oy = int(round((chip_top + chip_bottom) / 2.0 - (cb[1] + cb[3]) / 2.0))
    chip_fg = (_mix_rgb(sig, _WHITE, 0.12) if level is not None
               else _mix_rgb(sig, (190, 205, 220), 0.42))
    draw.text((ctext_x, c_oy), status, font=cfont, fill=chip_fg)
    if estimate_text:
        draw.text((pad_x - eb[0], e_oy), estimate_text, font=efont, fill=(207, 217, 228))
    if when_text:
        draw.text((pad_x - wb[0], w_oy), when_text, font=wfont, fill=(146, 159, 173))
    return canvas, w, h


# ---------------------------------------------------------------------------
# 组件
# ---------------------------------------------------------------------------

class TaskbarWidget(object):
    """任务栏左侧电量胶囊。

    :param on_left_click: 左键回调
    :param on_right_click: 右键回调（参数为屏幕坐标 x, y）
    """

    def __init__(self, on_left_click=None, on_right_click=None, margin=MARGIN, logger=None):
        self.on_left_click = on_left_click
        self.on_right_click = on_right_click
        self.margin = margin
        self.logger = logger
        self.root = None
        self.tip = None
        self.canvas = None
        self.tip_canvas = None
        self._photo = None
        self._tip_photo = None
        self._level = None
        self._charging = False
        self._name = ""
        self._estimate = ""
        self._when = ""
        self._hover = False
        self._visible = False
        self._hwnd = None
        self.scale = 1.25
        self._tip_timer = None
        self._started = False
        self._stopping = False
        self._queue = queue.Queue()
        self._last_click = (0, 0)
        self._geom_tick = 0
        self.icon_style = WIDGET_ICON_STYLE

    # -- 生命周期 ----------------------------------------------------------
    def start(self):
        if self._started:
            return
        self._started = True
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.configure(bg=KEY)
        try:
            self.root.wm_attributes("-topmost", True)
            self.root.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.root, bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self.tip = tk.Toplevel(self.root)
        self.tip.overrideredirect(True)
        self.tip.configure(bg=KEY)
        try:
            self.tip.wm_attributes("-topmost", True)
            self.tip.wm_attributes("-transparentcolor", KEY)
        except Exception:
            pass
        self.tip_canvas = tk.Canvas(self.tip, bg=KEY, highlightthickness=0, bd=0)
        self.tip_canvas.pack(fill="both", expand=True)
        self.tip.withdraw()

        self.root.bind("<Button-1>", self._on_left)
        self.root.bind("<Button-3>", self._on_right)

        self._paint()
        self.root.update_idletasks()
        self._decorate()
        self._tick()
        try:
            self.root.mainloop()
        finally:
            self._started = False
            try:
                self.root.destroy()
            except Exception:
                pass
            self.root = None

    def stop(self):
        """请求退出（只能是别的线程调用，所以只置标志，由 Tk 线程自己收尾）。"""
        self._stopping = True

    # -- 队列 --------------------------------------------------------------
    def _drain_queue(self):
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                return
            except Exception:
                return
            if isinstance(item, tuple) and item and item[0] == "__style__":
                self._paint()
                continue
            try:
                level, charging, name, estimate, when = item
            except Exception:
                continue
            self._level = level
            self._charging = bool(charging)
            self._name = name or ""
            self._estimate = estimate or ""
            self._when = when or ""
            self._paint()

    # -- Win32 修饰 --------------------------------------------------------
    def _decorate(self):
        try:
            hwnd = self.root.winfo_id()
            parent = _user32.GetParent(hwnd)
            if parent:
                hwnd = parent
            self._hwnd = hwnd
            style = _user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            _user32.SetWindowLongPtrW(
                hwnd, GWL_EXSTYLE,
                style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
            dpi = _user32.GetDpiForWindow(hwnd) or 96
            self.scale = max(1.0, dpi / 96.0)
            _user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        except Exception as exc:
            self._log("装饰窗口失败: %r" % (exc,))

    def _log(self, message):
        if self.logger:
            try:
                self.logger(message)
            except Exception:
                pass

    # -- 绘制 --------------------------------------------------------------
    def _bg_rgb(self):
        """采样小组件旁边的任务栏底色（取不到就用默认深色）。"""
        if self.root is None:
            return KEY_RGB
        try:
            x = self.root.winfo_rootx()
            y = self.root.winfo_rooty()
            h = max(1, self.root.winfo_height())
        except Exception:
            return KEY_RGB
        for dx in (-4, -10, -18):
            color = screen_pixel(x + dx, y + h // 2)
            if color and max(color) - min(color) < 90:      # 排除采到图标本身的彩色像素
                return color
        return KEY_RGB

    def _apply_bg(self, bg) -> None:
        """把窗口底色和透明色键一起换成任务栏的实际底色（值没变就不折腾）。"""
        color = "#%02x%02x%02x" % tuple(bg)
        if getattr(self, "_bg_hex", None) == color:
            return
        self._bg_hex = color
        try:
            self.root.configure(bg=color)
            self.canvas.configure(bg=color)
            self.root.wm_attributes("-transparentcolor", color)
        except Exception as exc:
            self._log("设置透明色失败: %r" % (exc,))

    def _paint(self):
        if self.root is None:
            return
        self._paint_count = getattr(self, "_paint_count", 0) + 1
        if self._paint_count <= 6 or self._paint_count % 10 == 0:
            self._log("重画 #%d: 小组件=%s 托盘样式=%s" % (
                self._paint_count, self.icon_style, _tray_style()))
        bg = self._bg_rgb()
        self._apply_bg(bg)
        img, w, h = render_capsule(self._level, self._charging, self.scale,
                                   hover=self._hover, icon_style=self.icon_style, bg=bg)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.configure(width=w, height=h)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self._capsule_size = (w, h)
        self._paint_tip()

    def _paint_tip(self):
        if self.tip is None or self._level is None:
            return
        bg = getattr(self, "_bg_hex", None)
        bg_rgb = tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5)) if bg else KEY_RGB
        # 悬停卡片与胶囊同色：signature / auto 实时取当前托盘 icon_accent；
        # ring 是固定状态色板的经典样式，卡片也固定用 mint，不受调色影响。
        tip_accent = _tooltip_accent(getattr(self, "icon_style", WIDGET_ICON_STYLE))
        img, w, h = render_tooltip(self._name, self._level, self._charging,
                                   self._estimate, self._when, self.scale,
                                   bg=bg_rgb, accent=tip_accent)
        try:
            self.tip.configure(bg=bg or KEY)
            self.tip_canvas.configure(bg=bg or KEY)
            self.tip.wm_attributes("-transparentcolor", bg or KEY)
        except Exception:
            pass
        self._tip_photo = ImageTk.PhotoImage(img)
        self.tip_canvas.configure(width=w, height=h)
        self.tip_canvas.delete("all")
        self.tip_canvas.create_image(0, 0, anchor="nw", image=self._tip_photo)
        self._tip_size = (w, h)

    # -- 位置 --------------------------------------------------------------
    def _tick(self):
        """Tk 线程里的心跳：先处理外部推来的数据，再对位置。

        整个函数包一层 try：只要有一轮抛异常，`after` 链就断了，
        小组件会「冻」在最后一帧（改样式没反应、悬停也没反应），
        现场完全看不出来。所以异常只记日志，下一次照样排上。
        """
        if self.root is None:
            return
        if self._stopping:
            self.root.quit()
            return
        try:
            try:
                self._drain_queue()
            except Exception as exc:
                self._log("刷新读数失败: %r" % (exc,))
            self._geom_tick += 1
            if self._geom_tick % 8 == 0:      # 约 2 秒对一次位置
                self._sync_geometry()
            self._poll_hover()
        except Exception as exc:
            self._log("心跳异常: %r" % (exc,))
        finally:
            try:
                self.root.after(250, self._tick)
            except Exception:
                pass

    def _poll_hover(self):
        """用光标位置判断悬停：NOACTIVATE 窗口收不到可靠的 Enter/Leave，轮询更稳。"""
        if self.root is None or not self._visible:
            return
        w, h = getattr(self, "_capsule_size", (0, 0))
        pos = cursor_pos()
        inside = False
        if pos is not None and w > 0:
            x = self.root.winfo_rootx()
            y = self.root.winfo_rooty()
            inside = (x <= pos[0] < x + w) and (y <= pos[1] < y + h)
        if inside == self._hover:
            return
        self._hover = inside
        self._paint()
        if inside:
            self._show_tip()
        else:
            self._schedule_hide_tip()

    def _schedule_hide_tip(self):
        if self.tip is None:
            return
        if self._tip_timer:
            try:
                self.root.after_cancel(self._tip_timer)
            except Exception:
                pass
        self._tip_timer = self.root.after(150, self._hide_tip)

    def _sync_geometry(self):
        if self.root is None:
            return
        try:
            rect = taskbar_rect()
            if rect is None or not taskbar_visible():
                self._hide()
            else:
                left, top, right, bottom = rect
                w, h = getattr(self, "_capsule_size", (0, 0))
                if w <= 0:
                    self.root.after(200, self._sync_geometry)
                    return
                # 参考 OmniHID：贴在通知区域左边（托盘图标那一排的左侧），垂直居中。
                # 取不到托盘矩形时退回任务栏最左侧。
                gap = int(round(self.margin * self.scale))
                tray = tray_rect()
                if tray is not None and tray[0] > left + w + gap:
                    x = tray[0] - gap - w
                else:
                    x = left + gap
                x = max(left + 2, x)
                y = top + max(0, (bottom - top - h) // 2)
                if foreground_fullscreen() and not _os.environ.get("RBT_WIDGET_DEMO"):
                    self._hide()
                else:
                    self._show_at(x, y)
        except Exception as exc:
            self._log("定位失败: %r" % (exc,))

    def _show_at(self, x, y):
        if self.root is None:
            return
        if not self._visible:
            self.root.deiconify()
            self._visible = True
        self.root.geometry("+%d+%d" % (x, y))
        if self._hwnd:
            _user32.SetWindowPos(self._hwnd, HWND_TOPMOST, x, y,
                                 *getattr(self, "_capsule_size", (0, 0)),
                                 SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def _hide(self):
        if self.root is None:
            return
        if self._visible:
            self.root.withdraw()
            self._visible = False
        self._hide_tip()

    # -- 数据 --------------------------------------------------------------
    def set_icon_style(self, style):
        """切换小组件样式（signature=曜石仪表、动态跟随强调色；auto=跟随电量图标；ring=经典细圆环）。"""
        if style != self.icon_style:
            self._log("图标样式 -> %s" % style)
            self.icon_style = style
        # 样式没变也要重画：配色/透明底是托盘那边改的，这里只是被顺带通知
        self._queue.put(("__style__",))

    def refresh(self):
        """外部（外观设置）改了样子，让小组件重画一次。"""
        self._log("外观设置变更，请求重画")
        self._queue.put(("__style__",))

    def update(self, level, charging=False, name="", estimate_text="", when_text=""):
        """外部推数据；只放进队列，由 Tk 线程自己取（不跨线程碰 Tk）。"""
        self._queue.put((level, charging, name, estimate_text, when_text))

    # -- 交互 --------------------------------------------------------------
    def _on_enter(self, _event=None):
        self._hover = True
        self._paint()
        self._show_tip()

    def _on_leave(self, _event=None):
        self._hover = False
        self._paint()
        if self._tip_timer:
            try:
                self.root.after_cancel(self._tip_timer)
            except Exception:
                pass
        self._tip_timer = self.root.after(120, self._hide_tip)

    def _show_tip(self):
        if self.tip is None or self._level is None or not self._visible:
            return
        if self._tip_timer:
            try:
                self.root.after_cancel(self._tip_timer)
            except Exception:
                pass
            self._tip_timer = None
        self._paint_tip()
        x = self.root.winfo_rootx()
        y = self.root.winfo_rooty()
        w, h = getattr(self, "_tip_size", (200, 100))
        sw = self.root.winfo_screenwidth()
        tx = max(4, min(x, sw - w - 4))
        ty = max(4, y - h - int(round(8 * self.scale)))
        self.tip.geometry("+%d+%d" % (tx, ty))
        self.tip.deiconify()
        try:
            self.tip.wm_attributes("-topmost", True)
        except Exception:
            pass

    def _hide_tip(self):
        self._tip_timer = None
        if self.tip is not None:
            try:
                self.tip.withdraw()
            except Exception:
                pass

    def _on_left(self, _event=None):
        if self.on_left_click:
            self.on_left_click()

    def _on_right(self, event=None):
        if event is not None:
            self._last_click = (event.x_root, event.y_root)
        if self.on_right_click and event is not None:
            self.on_right_click(event.x_root, event.y_root)

    def popup_menu(self, builder):
        """在胶囊上弹一个 Tk 菜单；builder(master) 返回 tk.Menu。"""
        x, y = getattr(self, "_last_click", (0, 0))

        def do():
            menu = None
            try:
                menu = builder(self.root)
                menu.tk_popup(x, y)
            except Exception as exc:
                self._log("弹出菜单失败: %r" % (exc,))
            finally:
                if menu is not None:
                    try:
                        menu.grab_release()
                    except Exception:
                        pass
        try:
            self.root.after(0, do)
        except Exception:
            pass

    def rect(self):
        """当前胶囊的屏幕矩形，供测试/截图用。"""
        if self.root is None or not self._visible:
            return None
        try:
            return (self.root.winfo_rootx(), self.root.winfo_rooty(),
                    self.root.winfo_width(), self.root.winfo_height())
        except Exception:
            return None


# ---------------------------------------------------------------------------
# 演示入口（开发/截图用）
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    _user32.SetProcessDPIAware()

    import sys
    import threading

    demo_levels = [int(a) for a in sys.argv[1:]] or [93, 61, 39, 15, 7]
    _os.environ.setdefault("RBT_WIDGET_DEMO", "1")
    widget = TaskbarWidget(logger=lambda m: print("[widget]", m, flush=True))

    def cycle():
        time.sleep(1.2)
        while True:
            for lv in demo_levels:
                widget.update(lv, False, "Razer 炼狱蝰蛇 V4 专业版",
                              "预计可用：约 22 天 7 小时", "数据 07:40 · 放电中")
                print("[demo] level", lv, "rect", widget.rect(), flush=True)
                time.sleep(1.6)
            widget.update(61, True, "Razer 炼狱蝰蛇 V4 专业版",
                          "预计充满：约 43 分钟", "数据 07:40 · 充电中")
            print("[demo] charging rect", widget.rect(), flush=True)
            time.sleep(1.6)

    threading.Thread(target=cycle, daemon=True).start()
    widget.start()
