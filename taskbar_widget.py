# -*- coding: utf-8 -*-
"""任务栏左侧电量小组件。

思路参考 OmniHID（MIT）：在任务栏最左侧画一个置顶、不抢焦点的小胶囊，
电量数字按状态着色；鼠标移上去显示详情浮窗，左键打开设备面板。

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
from PIL import Image, ImageDraw, ImageFont, ImageTk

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
# 小组件图标：ring=固定细圆环（默认，我们自己的设计）；其余值=跟随托盘图标样式
WIDGET_ICON_STYLE = "ring"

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
CHARGING_COLOR = (86, 204, 242)   # 充电：天蓝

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


def _tray_style() -> str:
    """托盘当前用的图标样式（透明底那套）。取不到就当 tile。"""
    try:
        return str(_host_module().ICON_OPTIONS.get("style") or "tile")
    except Exception:
        return "tile"


def render_capsule(level, charging, scale, hover=False, show_icon=True, width=None,
                   icon_style=None, bg=None):
    """画胶囊，返回 (PIL.Image, 宽, 高)。

    两种形态：
    * `ring`（默认）：细圆环 + 「86%」文字，圆环按电量铺、充电时换色。
    * `auto`：直接画托盘那套样式图标——**图标自己就带数字**，所以不再另外写一遍
      百分比，图标画得更大（1.6 倍），整体宽度也跟着收窄。
      「轻量数字」样式本身就是纯数字，这时候退回纯文字，不重复画图标。

    `bg` 是贴图用的底色（默认 KEY）。Tk 的 -transparentcolor 只认"完全等于这个颜色"
    的像素，抗锯齿边缘是半透明的，混到默认的深色 KEY 上就会留一圈黑边（用户反馈
    "锯齿太严重"）。所以调用方会传任务栏的实际底色进来，边缘混色就等于底色，
    看起来才是平滑的。
    """
    bg = KEY_RGB if bg is None else bg
    style = icon_style or WIDGET_ICON_STYLE
    icon_mode = show_icon and style not in (None, "", "ring")
    h = int(round(CAPSULE_H * scale))
    font = _font(int(round(FONT_SIZE * scale)))
    text = "--%" if level is None else "%d%%" % int(level)
    tmp = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    box = tmp.textbbox((0, 0), text, font=font)
    text_w = box[2] - box[0]
    text_h = box[3] - box[1]
    pad = int(round(PAD * scale))

    if icon_mode:
        icon_w = int(round(CAPSULE_H * 0.98 * scale))
        w = width or (pad * 2 + icon_w + int(round(3 * scale)))
    else:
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
    if icon_mode:
        icon = _widget_icon(level, charging, scale, style, box_size=icon_w)
        if icon is not None:
            img.paste(icon, (x, (h - icon.height) // 2), icon)
        return img, w, h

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
    """小组件图标：ring 用我们自己的细圆环，其他样式复用托盘那套画法。"""
    style = WIDGET_ICON_STYLE if style is None else style
    if style in (None, "", "ring"):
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


def render_tooltip(name, level, charging, estimate_text, when_text, scale, bg=None):
    """悬停卡片：设备名 / 电量 / 预计 / 数据时间。"""
    pad_x = int(round(12 * scale))
    pad_y = int(round(9 * scale))
    title_font = _font(int(round(TIP_TITLE * scale)))
    big_font = _font(int(round(TIP_BIG * scale)))
    small_font = _font(int(round(TIP_SMALL * scale)))

    title = (name or "鼠标")[:26]
    pct = "--%" if level is None else "%d%%" % int(level)
    status = "充电中" if charging else ("放电中" if level is not None else "等待读数")
    lines = [estimate_text, when_text]
    lines = [ln for ln in lines if ln]

    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    title_w = probe.textbbox((0, 0), title, font=title_font)[2]
    pct_w = probe.textbbox((0, 0), pct, font=big_font)[2]
    line_ws = [probe.textbbox((0, 0), ln, font=small_font)[2] for ln in lines]
    w = max(title_w, pct_w + int(round(70 * scale)), max(line_ws) if line_ws else 0) + pad_x * 2
    w = max(int(round(170 * scale)), min(int(round(300 * scale)), w))
    h = pad_y * 2 + int(round(16 * scale)) + int(round(28 * scale)) + int(round(16 * scale)) * len(lines)

    img = Image.new("RGB", (w, h), KEY_RGB if bg is None else bg)
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=int(round(10 * scale)),
                           fill=CARD_BG)

    y = pad_y
    draw.text((pad_x, y), title, font=title_font, fill=(232, 230, 240, 255))
    y += int(round(17 * scale))
    draw.text((pad_x, y - int(round(2 * scale))), pct, font=big_font,
              fill=(TEXT_DIM if level is None else level_color(level, charging)) + (255,))
    draw.text((pad_x + pct_w + int(round(8 * scale)), y + int(round(8 * scale))),
              status, font=small_font, fill=TEXT_DIM + (255,))
    y += int(round(26 * scale))
    for ln in lines:
        draw.text((pad_x, y), ln, font=small_font, fill=TEXT_DIM + (255,))
        y += int(round(16 * scale))
    return img, w, h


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
        img, w, h = render_tooltip(self._name, self._level, self._charging,
                                   self._estimate, self._when, self.scale, bg=bg_rgb)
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
        """切换小组件图标样式（ring=细圆环，其他=跟随托盘图标）。"""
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
