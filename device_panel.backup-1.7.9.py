# -*- coding: utf-8 -*-
"""
雷云风格设备面板 / Synapse-like device panel
============================================

单击（或双击）托盘图标打开的小窗口，模仿 Razer Synapse 4 设备页的观感：
深色卡片 + 雷蛇绿，左侧电量圆环 + 产品图，右侧设备信息，下方 DPI 阶段与电量曲线。

* 数据全部来自 Synapse 写在本地的日志（见 razer_tray.py 的说明），不联网、不改任何设置。
* 界面用 Tkinter 画布手绘，除 Pillow（用于画产品图）外不需要额外依赖。
* 进程会开启 DPI 感知，布局坐标按屏幕缩放比例放大（文字用磅值，Tk 按 DPI 缩放），
  因此在 125% / 150% 缩放的屏幕上依然清晰，不会被系统位图拉伸糊掉。
* 所有长度会变的文字（设备名、设备信息值、DPI 档位、状态、页脚）都先量宽度：
  放不下就逐磅缩小字号，再放不下才截断加省略号；卡片宽度按内容动态计算。
* `py -3 device_panel.py --check` 会做一次布局自检，列出所有越出卡片边界的文字
  （水平和垂直都查）。
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta
from typing import Optional, Tuple

from PIL import Image, ImageTk

# --------------------------------------------------------------------------- #
# 主题
# --------------------------------------------------------------------------- #

BG = "#101014"
CARD = "#18181d"
CARD_EDGE = "#202027"
CARD_HI = "#1e1e25"
BUTTON_HI = "#26262e"
TEXT = "#eceef3"
DIM = "#9aa1ae"
FAINT = "#5e6572"
GREEN = "#44d62c"
GREEN_HI = "#7cef6b"
GREEN_DARK = "#13210f"
GREEN_SOFT = "#9ff08a"
AMBER = "#f2b33d"
RED = "#f0574a"
TRACK = "#26262f"
GRID = "#1b1b21"
LINE = "#26262e"

FONT_UI = "Microsoft YaHei UI"
FONT_DISPLAY = "Segoe UI Variable Display"
FONT_NUM = "Segoe UI Variable Display"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))
_BUNDLE_DIR = getattr(sys, "_MEIPASS", SCRIPT_DIR)
# 只读资源目录：源码运行时是脚本目录下的 assets/；打包成 exe 后是临时解包目录
ASSET_DIRS = [os.path.join(SCRIPT_DIR, "assets")]
if os.path.abspath(_BUNDLE_DIR) != os.path.abspath(SCRIPT_DIR):
    ASSET_DIRS.append(os.path.join(_BUNDLE_DIR, "assets"))
# 兼容老代码/老脚本里的单数名字（下面函数内部都用 ASSET_DIRS）
ASSET_DIR = ASSET_DIRS[0]
# 产品图按产品号缓存：assets/<productId>.png；没有就找 Razer 官方 CDN 抓一张
CDN_URL = ("https://apps.razer.com/synapse/products/{pid}/ui/{pid}_{layout}"
           "/PluginImages/{pid}_{edition}_0_dashboard3x.avif")
CDN_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RazerBatteryTray/1.7.9"
_MISS_DAYS = 7.0


def asset_write_dir() -> str:
    """产品图的下载/缓存目录（必须可写）。

    打包成 exe 后脚本目录是临时解包目录，写进去下次运行就没了，
    所以优先用数据目录下的 assets/（%LOCALAPPDATA%\\RazerBatteryTray\\assets）。
    """
    try:
        import razer_tray as rt
        base = rt.DATA_DIR
    except Exception:
        base = SCRIPT_DIR
    path = os.path.join(base, "assets")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return SCRIPT_DIR


def app_icon_file() -> Optional[str]:
    """程序图标 assets/app_icon.ico（窗口标题栏、任务栏用）。"""
    for folder in ASSET_DIRS:
        path = os.path.join(folder, "app_icon.ico")
        if os.path.exists(path):
            return path
    return None


def miss_file() -> str:
    return os.path.join(asset_write_dir(), ".missing.json")


def product_image_file(pid) -> Optional[str]:
    """本机已有的产品图：assets/<pid>.png →（190 专用的）老图 → None。"""
    if not pid:
        return None
    for folder in [asset_write_dir()] + ASSET_DIRS:
        path = os.path.join(folder, "%s.png" % pid)
        if os.path.exists(path):
            return path
    if str(pid) == "190":
        for folder in ASSET_DIRS:
            legacy = os.path.join(folder, "razer_deathadder_v4_pro.png")
            if os.path.exists(legacy):
                return legacy
    return None


def _missed_recently(pid) -> bool:
    """最近下载失败过就不再重试（免得每次开面板都卡在网络上）。"""
    try:
        with open(miss_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        when = datetime.fromisoformat(data.get(str(pid), ""))
    except (OSError, ValueError, TypeError):
        return False
    return (datetime.now() - when).total_seconds() < _MISS_DAYS * 86400


def _mark_missing(pid) -> None:
    folder = asset_write_dir()
    path = os.path.join(folder, ".missing.json")
    try:
        os.makedirs(folder, exist_ok=True)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        data[str(pid)] = datetime.now().isoformat(timespec="seconds")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass


def fetch_product_image(pid, timeout: float = 10.0) -> Optional[str]:
    """从 Razer 官方 CDN 抓该产品的产品图，裁边后存成 assets/<pid>.png。"""
    import io
    import urllib.request

    url = CDN_URL.format(pid=pid, layout=0, edition=0)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": CDN_UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        src = Image.open(io.BytesIO(data))
        src.load()
    except Exception:
        _mark_missing(pid)
        return None
    try:
        if src.mode not in ("RGBA", "LA"):
            # 少数产品的图没有 alpha（白底），按亮度抠白底；有 alpha 就千万别重算
            try:
                import tools_prepare_mouse_image as prep
                src = prep.strip_white(src)
            except Exception:
                src = src.convert("RGBA")
        box = src.split()[-1].getbbox()
        if box:
            src = src.crop(box)
        folder = asset_write_dir()
        os.makedirs(folder, exist_ok=True)
        dst = os.path.join(folder, "%s.png" % pid)
        src.save(dst)
    except (OSError, ValueError):
        _mark_missing(pid)
        return None
    _log("已抓取产品 %s 的产品图：%s" % (pid, dst))
    return dst

# 逻辑尺寸（96 DPI 下的像素），实际尺寸会乘以 SCALE
BASE_W, BASE_H = 860, 672
SCALE = 1.0
W, H = BASE_W, BASE_H

# 卡片布局（逻辑坐标）
CARD_BAT = (20, 76, 440, 316)      # 电量圆环 + 产品图
CARD_INFO = (452, 76, 840, 316)    # 设备信息
CARD_DPI = (20, 328, 840, 444)     # DPI 阶段
CARD_CHART = (20, 456, 840, 580)   # 电量曲线
CARD_WEEK = (20, 588, 840, 640)    # 最近 7 天耗电（1.5.2 新增）

RING_SIZE = 150
RING_CX, RING_CY = 125, 196
TILE_BOX = (208, 88, 432, 276)     # 产品图底框
ROW_KEY_W = 76                     # 设备信息左侧标签列宽
ROW_TOP = 44                       # 首行距卡片顶部
ROW_GAP = 25                       # 行距
CARD_MARGIN = 20                   # 卡片内文字距边框


def s(value: float) -> int:
    """逻辑像素 → 物理像素。"""
    return int(round(value * SCALE))


def enable_dpi_awareness() -> None:
    """开启进程 DPI 感知（幂等）。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r=10, **kw):
    r = s(r)
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


def level_color(level: Optional[int], charging: bool):
    """圆环/数字的颜色只看电量。

    充电时不再强制绿色（旧版 `if charging or level >= 50`）——那样 12% 充电和 92%
    充电的圆环一样绿，看不出还剩多少；充电由圆环上的闪电标记表示。
    charging 参数保留是为了不动调用点。
    """
    if level is None:
        return DIM
    if level >= 50:
        return GREEN
    if level >= 20:
        return AMBER
    return RED


def bolt_points(cx: float, cy: float, h: float):
    """以 (cx, cy) 为中心、高度 h 的闪电多边形。"""
    w = h * 0.52
    return [cx + w * 0.18, cy - h / 2,
            cx - w * 0.50, cy + h * 0.06,
            cx - w * 0.04, cy + h * 0.06,
            cx - w * 0.20, cy + h / 2,
            cx + w * 0.50, cy - h * 0.10,
            cx + w * 0.02, cy - h * 0.10]


def week_rows(history: list, pid=None, days: int = 14):
    """「最近 7 天耗电」的数据 → (本周, 上周)，每项 `(date, drop, hours, sampled)`。

    掉电量来自 `razer_tray.daily_drops`（相邻两条记录做差分，间隔 ≤6 小时）；
    「在用多久」优先用 1.7.7 起的真实计时 `razer_tray.daily_usage`，
    那天还没有计时数据（升级前的旧记录）、或者只有 1.7.7 升级当天按历史补的估算
    （`daily_usage` 的 `est`）时，标记为估算，`sampled=False`，
    界面上标「估算」——旧口径只有实际的一半左右，不能让用户以为新计时也这么算。
    """
    import razer_tray as rt

    usage = {d: (h, est) for d, h, _since, est in rt.daily_usage(pid, days)}

    def _hours(day, fallback):
        hours, est = usage.get(day) or (0.0, False)
        if hours > 0:
            return (hours, not est)      # 升级当天按历史补的那一段算估算
        return (fallback, False)

    merged = [(d, drop) + _hours(d, h) for d, drop, h in rt.daily_drops(history, days)]
    return tuple(merged[-7:]), tuple(merged[:-7])


def week_used_text(hours: float) -> str:
    """「在用约 X」这一小节（0 时长返回空串）。"""
    if hours >= 1:
        return "%.1f 小时" % hours
    if hours > 0:
        return "%d 分钟" % max(1, int(round(hours * 60)))
    return ""


# --------------------------------------------------------------------------- #
# 面板
# --------------------------------------------------------------------------- #

class Panel:
    def __init__(self, watcher, on_open_synapse=None):
        global SCALE, W, H
        self.watcher = watcher
        self.on_open_synapse = on_open_synapse
        self.info: Optional[dict] = None
        self._info_tick = 0
        self._closed = False
        self._focus_req = threading.Event()
        self._ring_items = []
        self._dpi_items = []
        self._chart_items = []
        self._pill_items = []
        self._fonts = {}
        self._img_cache = {}
        self._mouse_photo = None
        self._mouse_glow = None
        self._mouse_size = None
        self._mouse_item = None
        self._glow_item = None
        self._sil_items = []
        self._image_tried = False
        self._new_image = False
        self._hover_items = []
        self._chart_map = None
        self._zoom = None            # 曲线缩放窗口 (起, 止)；None = 全览
        self._pan = None             # 拖动平移时的锚点
        self._week_bars = []
        self._week_note = ""
        self._week_hover_day = None
        self._range = "24h"          # 电量曲线时间范围：24h / 7d / all

        enable_dpi_awareness()
        self.root = tk.Tk()
        dpi = float(self.root.winfo_fpixels("1i")) or 96.0
        SCALE = max(1.0, dpi / 96.0)
        W, H = s(BASE_W), s(BASE_H)
        self.root.tk.call("tk", "scaling", dpi / 72.0)   # 磅值字号随 DPI 放大
        _log("面板 DPI=%.1f scale=%.2f 画布=%dx%d 屏幕=%dx%d" % (
            dpi, SCALE, W, H, self.root.winfo_screenwidth(),
            self.root.winfo_screenheight()))
        self.root.title("设备面板")
        ico = app_icon_file()
        if ico:
            try:
                self.root.iconbitmap(ico)     # 标题栏/任务栏用程序图标
            except Exception:
                pass
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self._center()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.c = tk.Canvas(self.root, width=W, height=H, bg=BG,
                           highlightthickness=0, bd=0)
        self.c.pack(fill="both", expand=True)

        self._build_static()
        self._btn("外观", 630, 22, 56, 26, self._open_settings_clicked)
        self._btn("刷新", 696, 22, 68, 26, self.refresh_now)
        self._btn("打开 Synapse", 772, 22, 68, 26, self._open_synapse_clicked)
        self.refresh()

    # ---- 文字自适应 ---------------------------------------------------- #
    def _font(self, family: str, size: int, bold: bool = False) -> tkfont.Font:
        key = (family, size, bold)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(
                root=self.root, family=family, size=size,
                weight="bold" if bold else "normal")
        return self._fonts[key]

    def _fit(self, text: str, family: str, size: int, max_width: float,
             bold: bool = False, min_size: int = 7) -> Tuple[str, int]:
        """把文字塞进 max_width：先逐磅缩字号，仍不行才截断加省略号。"""
        if max_width <= 0:
            return "", size
        if self._font(family, size, bold).measure(text) <= max_width:
            return text, size
        for small in range(size - 1, min_size - 1, -1):
            if self._font(family, small, bold).measure(text) <= max_width:
                return text, small
        cut = text
        while cut and self._font(family, min_size, bold).measure(cut + "…") > max_width:
            cut = cut[:-1]
        return (cut + "…") if cut != text else text, min_size

    # ---- 窗口 ---------------------------------------------------------- #
    def _center(self):
        self.root.geometry("%dx%d" % (W, H))
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry("%dx%d+%d+%d" % (W, H, (sw - W) // 2, max(0, (sh - H) // 2 - s(40))))

    def focus(self):
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(400, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        except tk.TclError:
            pass

    def request_focus(self):
        """任意线程可调用：只置标志，真正的 Tk 操作交给面板线程。"""
        self._focus_req.set()

    def close(self):
        self._closed = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _open_settings_clicked(self):
        """按钮回调：拉起外观设置窗口（独立进程，和面板自己一样）。"""
        try:
            import subprocess
            import sys
            frozen = bool(getattr(sys, "frozen", False))
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "razer_tray.py")
            cmd = [sys.executable, "--settings"] if frozen else [sys.executable, script, "--settings"]
            kwargs = {}
            if os.name == "nt":
                kwargs["creationflags"] = 0x08000000
            subprocess.Popen(cmd, **kwargs)
            _log("面板：打开外观设置")
        except Exception as exc:           # pragma: no cover
            _log("面板：打开外观设置失败 %r" % (exc,))

    def _open_synapse_clicked(self):
        """按钮回调：量一下这次调用实际花了多久（卡住时日志里能看到）。"""
        if not self.on_open_synapse:
            return
        t0 = time.time()
        try:
            self.on_open_synapse()
        except Exception as exc:           # pragma: no cover
            _log("面板：打开 Synapse 失败 %r" % (exc,))
        finally:
            dt = time.time() - t0
            if dt > 0.3:
                _log("面板：打开 Synapse 调用耗时 %.2fs" % dt)

    # ---- 静态组件 ------------------------------------------------------ #
    def _btn(self, text, x, y, w, h, command):
        x, y, w, h = s(x), s(y), s(w), s(h)
        tag = "btn%d" % id(command)
        rect = round_rect(self.c, x, y, x + w, y + h, 8, fill=CARD_HI,
                          outline=LINE, tags=(tag,))
        self.c.create_text(x + w / 2, y + h / 2 + s(1), text=text, fill=TEXT,
                           font=(FONT_UI, 9), tags=(tag,))
        self.c.tag_bind(tag, "<Button-1>", lambda e: command())
        self.c.tag_bind(tag, "<Enter>", lambda e: (self.c.itemconfig(rect, fill=BUTTON_HI),
                                                   self.c.config(cursor="hand2")))
        self.c.tag_bind(tag, "<Leave>", lambda e: (self.c.itemconfig(rect, fill=CARD_HI),
                                                   self.c.config(cursor="")))

    def _build_static(self):
        c = self.c
        pad = s(20)
        self.t_name = c.create_text(pad, s(26), anchor="w", text="Razer 鼠标",
                                    fill=TEXT, font=(FONT_UI, 17))
        self.t_sub = c.create_text(pad, s(52), anchor="w", text="正在读取设备信息…",
                                   fill=DIM, font=(FONT_UI, 9))

        self.card_bat = tuple(s(v) for v in CARD_BAT)
        self.card_info = tuple(s(v) for v in CARD_INFO)
        self.card_dpi = tuple(s(v) for v in CARD_DPI)
        self.card_chart = tuple(s(v) for v in CARD_CHART)
        self.card_week = tuple(s(v) for v in CARD_WEEK)
        for box in (self.card_bat, self.card_info, self.card_dpi, self.card_chart,
                    self.card_week):
            round_rect(c, box[0], box[1], box[2], box[3], 10, fill=CARD, outline="")

        c.create_text(self.card_week[0] + s(18), self.card_week[1] + s(16), anchor="w",
                      text="最近 7 天耗电", fill=DIM, font=(FONT_UI, 10))
        self.t_week_note = c.create_text(self.card_week[2] - s(18),
                                         self.card_week[1] + s(16), anchor="e", text="",
                                         fill=FAINT, font=(FONT_UI, 9))
        self._week_items = []

        c.create_text(self.card_info[0] + s(18), self.card_info[1] + s(20), anchor="w",
                      text="设备信息", fill=DIM, font=(FONT_UI, 10))
        c.create_text(self.card_dpi[0] + s(18), self.card_dpi[1] + s(18), anchor="w",
                      text="DPI 灵敏度阶段", fill=DIM, font=(FONT_UI, 10))
        self.t_dpi_note = c.create_text(self.card_dpi[2] - s(18), self.card_dpi[1] + s(18),
                                        anchor="e", text="", fill=FAINT,
                                        font=(FONT_UI, 9))
        c.create_text(self.card_chart[0] + s(18), self.card_chart[1] + s(18), anchor="w",
                      text="电量记录", fill=DIM, font=(FONT_UI, 10))
        self.t_chart_note = c.create_text(self.card_chart[2] - s(18),
                                          self.card_chart[1] + s(18), anchor="e", text="",
                                          fill=FAINT, font=(FONT_UI, 9))

        # 电量圆环（全部在电量卡片内）
        size = s(RING_SIZE)
        cx, cy = s(RING_CX), s(RING_CY)
        self.ring_box = (cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2)
        self.t_pct = c.create_text(cx, cy - s(6), text="--", fill=TEXT,
                                   font=(FONT_NUM, 36))
        self.t_pct_unit = c.create_text(cx, cy + s(14), text="%", fill=DIM, anchor="sw",
                                        font=(FONT_NUM, 12))
        self.t_state = c.create_text(cx, self.card_bat[3] - s(30), text="等待数据",
                                     fill=DIM, font=(FONT_UI, 10))
        self.t_when = c.create_text(self.card_bat[2] - s(18), self.card_bat[3] - s(28),
                                    anchor="e", text="", fill=FAINT,
                                    font=(FONT_UI, 8))

        # 产品图（不画边框，只在后面垫一层柔光，让它融进深色背景）
        self.tile = tuple(s(v) for v in TILE_BOX)
        self._mouse_item = None
        self._glow_item = None
        self._sil_items = []

        # 设备信息行
        self.info_items = []
        for i in range(8):
            y = self.card_info[1] + s(ROW_TOP) + s(ROW_GAP) * i
            key = c.create_text(self.card_info[0] + s(18), y, anchor="w", text="",
                                fill=DIM, font=(FONT_UI, 9))
            val = c.create_text(self.card_info[2] - s(CARD_MARGIN), y, anchor="e", text="",
                                fill=TEXT, font=(FONT_UI, 10))
            self.info_items.append((key, val))
            if i:
                # 扁平化：行与行之间只用一条 1px 暗线分隔，不再靠卡片描边
                c.create_line(self.card_info[0] + s(18), y - s(ROW_GAP / 2),
                              self.card_info[2] - s(18), y - s(ROW_GAP / 2), fill=LINE)

        self.t_footer = c.create_text(s(20), H - s(18), anchor="w", text="", fill=FAINT,
                                      font=(FONT_UI, 8))

        # 电量曲线的时间范围切换按钮
        self._range_buttons = {}
        for i, (key, label) in enumerate((("24h", "24 小时"), ("7d", "7 天"),
                                          ("all", "全部"))):
            bx = self.card_chart[0] + s(108) + i * s(62)
            by = self.card_chart[1] + s(12)
            self._range_buttons[key] = self._chip(bx, by, s(56), s(20), label,
                                                  lambda k=key: self._set_range(k))
        # 鼠标悬停查看某个点的数值
        c.bind("<Motion>", self._on_hover)
        c.bind("<Leave>", lambda e: self._on_leave())
        # 滚轮缩放曲线、拖动平移、双击回到全览
        c.bind("<MouseWheel>", self._on_wheel)
        c.bind("<Button-4>", lambda e: self._on_wheel(e, 1))
        c.bind("<Button-5>", lambda e: self._on_wheel(e, -1))
        c.bind("<Button-1>", self._on_chart_press)
        c.bind("<B1-Motion>", self._on_chart_drag)
        c.bind("<ButtonRelease-1>", self._on_chart_release)
        c.bind("<Double-Button-1>", self._on_chart_double)
        self._update_range_buttons()

    def _chip(self, x, y, w, h, label, command):
        """小胶囊按钮（用于时间范围切换）。"""
        c = self.c
        tag = "chip%d" % id(command)
        rect = round_rect(c, x, y, x + w, y + h, 6, fill=CARD_HI,
                          outline=CARD_EDGE, tags=(tag,))
        text = c.create_text(x + w / 2, y + h / 2, text=label, fill=FAINT,
                             font=(FONT_UI, 8), tags=(tag,))
        c.tag_bind(tag, "<Button-1>", lambda e: command())
        c.tag_bind(tag, "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind(tag, "<Leave>", lambda e: c.config(cursor=""))
        return {"rect": rect, "text": text}

    def _set_range(self, key: str) -> None:
        _log("曲线范围 -> %s" % key)
        self._range = key
        self._zoom = None
        self._pan = None
        self._update_range_buttons()
        self._clear_hover()
        self._draw_chart()

    def _update_range_buttons(self):
        for key, items in self._range_buttons.items():
            active = key == self._range
            self.c.itemconfig(items["rect"], fill=GREEN_DARK if active else CARD_HI,
                              outline=GREEN if active else CARD_EDGE)
            self.c.itemconfig(items["text"], fill=GREEN if active else FAINT)

    # ---- 产品图 -------------------------------------------------------- #
    def _device_pid(self) -> Optional[str]:
        """当前设备的产品号（用日志文件名里的那个，Razer CDN 认它）。

        注意 Reading.device 是给人看的设备名，不是产品号。
        """
        try:
            import razer_tray as rt
            pid = rt.active_product_id()
        except Exception:
            pid = None
        if not pid:
            r = getattr(self.watcher, "reading", None)
            dev = getattr(r, "device", None) if r is not None else None
            if dev and str(dev).isdigit():
                pid = dev
        return str(pid) if pid else None

    def _start_image_fetch(self, pid: str):
        """后台抓产品图，抓到了让主循环重画（Tk 不能在别的线程里碰）。"""
        if self._image_tried:
            return
        self._image_tried = True

        def work():
            path = fetch_product_image(pid)
            if path:
                self._new_image = True
        threading.Thread(target=work, name="fetch-product-image", daemon=True).start()

    def _mouse_images(self):
        """按框大小生成（柔光, 产品图）两张 Tk 图片，物理像素缩放，HiDPI 下也清晰。"""
        inner_w = (self.tile[2] - self.tile[0]) - s(8)
        inner_h = (self.tile[3] - self.tile[1]) - s(8)
        pid = self._device_pid()
        key = (inner_w, inner_h, pid)
        if self._mouse_size == key:
            return self._mouse_glow, self._mouse_photo
        self._mouse_size = key
        self._mouse_glow = self._mouse_photo = None

        # 扁平化改版后不再垫柔光：产品图直接放在干净的深色卡片上
        self._mouse_glow = None

        path = product_image_file(pid)
        if path is None and pid and not _missed_recently(pid):
            self._start_image_fetch(pid)
        src = None
        if path:
            try:
                src = Image.open(path).convert("RGBA")
            except (OSError, ValueError) as exc:
                _log("产品图打不开 %s: %r" % (path, exc))
        if src is not None:
            ratio = min(inner_w / src.width, inner_h / src.height)
            size = (max(1, int(src.width * ratio)), max(1, int(src.height * ratio)))
            self._mouse_photo = ImageTk.PhotoImage(src.resize(size, Image.LANCZOS))
        return self._mouse_glow, self._mouse_photo

    def _draw_silhouette(self, cx, cy, w, h):
        """没有产品图时画一个通用鼠标剪影，别让那块空着。"""
        c = self.c
        for item in self._sil_items:
            c.delete(item)
        self._sil_items = []
        h = min(h, h)
        w = min(w, h * 0.62)
        h = min(h, w / 0.62)
        x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        body = round_rect(c, x0, y0, x1, y1, r=min(w, h) * 0.32,
                          fill=CARD_HI, outline=CARD_EDGE)
        seam = c.create_line(cx, y0 + h * 0.06, cx, y0 + h * 0.34, fill=CARD_EDGE)
        # 左右键的分缝 + 滚轮
        left = c.create_line(cx - w * 0.30, y0 + h * 0.10, cx - w * 0.30, y0 + h * 0.33,
                             fill=CARD_EDGE)
        right = c.create_line(cx + w * 0.30, y0 + h * 0.10, cx + w * 0.30, y0 + h * 0.33,
                              fill=CARD_EDGE)
        wheel = round_rect(c, cx - w * 0.09, y0 + h * 0.13, cx + w * 0.09, y0 + h * 0.25,
                           r=w * 0.08, fill=TRACK, outline=CARD_EDGE)
        self._sil_items = [body, seam, left, right, wheel]

    def _draw_mouse(self):
        c = self.c
        glow, photo = self._mouse_images()
        cx = (self.tile[0] + self.tile[2]) / 2
        cy = (self.tile[1] + self.tile[3]) / 2
        if glow is None:
            if self._glow_item is not None:
                c.delete(self._glow_item)
                self._glow_item = None
        elif self._glow_item is None:
            self._glow_item = c.create_image(cx, cy + s(8), image=glow)
        else:
            c.coords(self._glow_item, cx, cy + s(8))
            c.itemconfig(self._glow_item, image=glow)
        # 文字要被柔光/图片压住的话会变绿，这里把文字重新提到最上层
        for item in (self.t_state, self.t_when, self.t_pct, self.t_pct_unit):
            c.tag_raise(item)
        if photo is None:
            if self._mouse_item is not None:
                c.delete(self._mouse_item)
                self._mouse_item = None
            self._draw_silhouette(cx, cy, (self.tile[2] - self.tile[0]) - s(40),
                                  (self.tile[3] - self.tile[1]) - s(40))
            for item in (self.t_state, self.t_when, self.t_pct, self.t_pct_unit):
                c.tag_raise(item)
            return
        for item in self._sil_items:
            c.delete(item)
        self._sil_items = []
        if self._mouse_item is None:
            self._mouse_item = c.create_image(cx, cy, image=photo)
        else:
            c.coords(self._mouse_item, cx, cy)
            c.itemconfig(self._mouse_item, image=photo)

    # ---- 刷新 ---------------------------------------------------------- #
    def refresh_now(self):
        self._info_tick = 99
        self.refresh()

    def _tick(self):
        if self._closed:
            return
        try:
            if self._focus_req.is_set():
                self._focus_req.clear()
                self.focus()
            if self._new_image:
                self._new_image = False
                self._mouse_size = None      # 产品图抓到了，按新图重新缩放
            self._info_tick += 1
            t0 = time.time()
            self.refresh()
            dt = time.time() - t0
            if dt > 1.0:
                _log("面板：一次刷新耗时 %.2fs" % dt)
            self.root.after(1500, self._tick)
        except tk.TclError:
            self._closed = True

    def refresh(self):
        if self._closed:
            return
        if self.info is None or self._info_tick >= 2:
            self._info_tick = 0
            try:
                import razer_tray as rt
                self.info = rt.parse_device_info()
            except Exception as exc:      # pragma: no cover
                self.info = None
                _log("面板读取设备信息失败: %r" % (exc,))
        try:
            self._draw_mouse()
            self._draw_header()
            self._draw_battery()
            self._draw_info()
            self._draw_dpi()
            self._draw_chart()
            self._draw_week(list(getattr(self.watcher, "history", []) or []))
        except tk.TclError:
            self._closed = True

    # -- 头部 / 状态胶囊
    def _draw_header(self):
        c = self.c
        dev = (self.info or {}).get("data") or {}
        name = ((dev.get("name") or {}).get("zh-cn")
                or (dev.get("name") or {}).get("en") or "Razer 鼠标")
        model = (dev.get("productName") or {}).get("en") or ""
        serial = dev.get("displayedSerialNumber") or dev.get("serialNumber") or ""
        bits = [b for b in (model, (dev.get("category") or "").title(),
                            ("序列号 " + serial) if serial else "") if b]

        r = self.watcher.reading
        if r is None:
            label, color = "无数据", DIM
        elif r.off:
            label, color = "未连接", AMBER
        elif r.stale:
            label, color = "数据过时", AMBER
        else:
            label, color = ("充电中" if r.charging else "已连接"), GREEN

        pill_w = s(24) + self._font(FONT_UI, 8).measure(label) + s(14)
        name_max = s(660) - s(20) - pill_w - s(16)
        name, size = self._fit(name, FONT_UI, 17, name_max, min_size=10)
        c.itemconfig(self.t_name, text=name, font=(FONT_UI, size))
        sub, ssize = self._fit(" · ".join(bits) or "正在读取设备信息…", FONT_UI, 9,
                               s(760) - s(20) - pill_w)
        c.itemconfig(self.t_sub, text=sub, font=(FONT_UI, ssize))

        bbox = c.bbox(self.t_name)
        x = min((bbox[2] + s(12)) if bbox else s(240), s(700) - pill_w)
        y = s(26)
        for item in self._pill_items:
            c.delete(item)
        self._pill_items = []
        self._pill_items.append(round_rect(c, x, y - s(11), x + pill_w, y + s(11), 9,
                                           fill=CARD_HI, outline=color, width=1))
        self._pill_items.append(c.create_oval(x + s(9), y - s(4), x + s(17), y + s(4),
                                              fill=color, outline=""))
        self._pill_items.append(c.create_text(x + s(24), y, anchor="w", text=label,
                                              fill=color, font=(FONT_UI, 8)))

    # -- 电量圆环
    def _place_unit(self, cx, cy):
        """把百分号贴在数字右边，并让「数字 + %」整体在圆心居中。

        原来百分号固定在圆心 +34 处，画到 100% 时三位数字压上来就叠在一起（用户反馈）。
        """
        c = self.c
        try:
            nb = c.bbox(self.t_pct)
            ub = c.bbox(self.t_pct_unit)
            px, py = c.coords(self.t_pct)
        except Exception:
            return
        if not nb or not ub:
            return
        gap = max(2, s(3))
        num_w = nb[2] - nb[0]
        unit_w = ub[2] - ub[0]
        left = cx - (num_w + gap + unit_w) / 2.0
        c.coords(self.t_pct, left + num_w / 2.0, py)
        c.coords(self.t_pct_unit, left + num_w + gap, nb[3])

    def _draw_battery(self):
        c = self.c
        for item in self._ring_items:
            c.delete(item)
        self._ring_items = []
        r = self.watcher.reading
        level = None if (r is None or r.off) else r.level
        charging = bool(r and r.charging and not r.off)
        color = level_color(level, charging)
        x1, y1, x2, y2 = self.ring_box
        width = s(11)
        self._ring_items.append(c.create_arc(x1, y1, x2, y2, start=90, extent=359.99,
                                             style="arc", outline=TRACK, width=width))
        if level:
            # 100% 时 Tk 对 extent=-360 的弧会画不出来（整圈消失），压到 359.99 保证看得见
            self._ring_items.append(c.create_arc(x1, y1, x2, y2, start=90,
                                                 extent=-min(359.99, 3.6 * max(1, level)),
                                                 style="arc", outline=color, width=width))
        c.itemconfig(self.t_pct, text="--" if level is None else str(level), fill=color)
        self._place_unit((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        if charging:
            # 闪电放在数字下面（用户反馈原来压在圆环右上角，抢眼又看不清数字）
            self._ring_items.append(c.create_polygon(
                bolt_points((x1 + x2) / 2, (y1 + y2) / 2 + s(46), s(26)),
                fill=color, outline=""))

        if r is None:
            state, when = "等待数据", "请确认 Synapse 4 正在运行"
        elif r.off:
            state, when = "设备已关闭 / 未连接", r.when.strftime("最后数据 %m-%d %H:%M")
        else:
            state = r.describe()
            when = r.when.strftime("数据时间 %m-%d %H:%M:%S")
            if r.stale:
                # 设备拔掉/没在刷新时只剩旧日志，别把几个月前的读数当成"现在的电量"
                state = "数据过时（%s）" % r.describe()
                when = r.when.strftime("最后数据 %m-%d %H:%M")
        state, ssize = self._fit(state, FONT_UI, 10, s(190), min_size=8)
        when, wsize = self._fit(when, FONT_UI, 8, s(200), min_size=7)
        c.itemconfig(self.t_state, text=state, font=(FONT_UI, ssize),
                     fill=AMBER if (r is not None and r.stale)
                     else (color if level is not None else DIM))
        c.itemconfig(self.t_when, text=when, font=(FONT_UI, wsize))

    # -- 设备信息
    def _remaining_text(self) -> str:
        """预计可用时间：用放电速率拟合外推（数据不足显示原因）。"""
        try:
            import razer_tray as rt
        except Exception:
            return "—"
        r = self.watcher.reading
        if r is None:
            return "—"
        if r.off:
            return "设备已关闭"
        if r.charging:
            # 充电时"预计可用"没意义，改成"充满还需多久"（用户反馈充电时看不出确切电量）
            charge = rt.estimate_charge(self.watcher.history, r)
            if charge is not None and charge.reliable:
                return "%s后充满" % rt.format_remaining(charge.hours)
            return "正在充电"
        est = rt.estimate_remaining(self.watcher.history, r,
                                    self.watcher.baseline(r.pid))
        if est is None:
            return "数据不足"
        # 来源写清楚：本次放电拟合 / 含历史平均 / 纯历史平均 / 样本少
        return rt.format_remaining(est) + rt.source_hint(est)

    def _polling_text(self) -> str:
        """报告率：雷云里的设置值（实时实测值要用 report_rate.py 测）。"""
        pol = (self.info or {}).get("polling") or {}
        rate = pol.get("pollingRateWireless") or pol.get("pollingRate")
        if not rate:
            return "—"
        text = "%d Hz" % rate
        ig = pol.get("inGamePollingRate")
        if isinstance(ig, dict) and ig.get("state"):
            extra = ig.get("wireless") or ig.get("wired")
            if extra:
                text += " · 游戏内 %d Hz" % extra
        return text

    def _draw_info(self):
        c = self.c
        dev = (self.info or {}).get("data") or {}
        fw = (dev.get("firmwareInfo") or {}).get("currentFWVersion") or "-"
        mn, mx = dev.get("minDPI"), dev.get("maxDPI")
        rng = "%s ~ %s" % (mn, mx) if mn and mx else "-"
        step = dev.get("dpiStep")
        axes = "X/Y 独立" if dev.get("supportXYDPI") else "X/Y 联动"
        profiles = dev.get("profiles") or []
        active_name = next((p.get("name") for p in profiles
                            if p.get("guid") == dev.get("activeProfile")), None)
        src = os.path.basename((self.info or {}).get("path", ""))
        if dev.get("useBle"):
            conn = "蓝牙"
        elif "1E0B8ED0" in src:
            conn = "USB 有线"
        else:
            conn = "2.4GHz 无线接收器"
        rows = [("型号", (dev.get("productName") or {}).get("en") or "-"),
                ("固件版本", fw),
                ("DPI 范围", rng),
                ("DPI 步进", "%s · %s" % (step, axes) if step else axes),
                ("当前配置", active_name or "-"),
                ("连接方式", conn),
                ("报告率", self._polling_text()),
                ("预计充满" if (self.watcher.reading is not None
                                and self.watcher.reading.charging) else "预计可用",
                 self._remaining_text())]
        avail = (self.card_info[2] - s(CARD_MARGIN)) \
            - (self.card_info[0] + s(18) + s(ROW_KEY_W))
        for (key_item, val_item), (k, v) in zip(self.info_items, rows):
            c.itemconfig(key_item, text=k)
            text, size = self._fit(str(v), FONT_UI, 10, avail)
            c.itemconfig(val_item, text=text, font=(FONT_UI, size))

        if self.info:
            try:
                import razer_tray as rt          # 延迟导入：device_panel 是被 razer_tray 反向导入的
                ver = rt.APP_VERSION
            except Exception:                    # pragma: no cover
                ver = ""
            footer = ("数据源 %s · 每 1.5 秒刷新 · 单击托盘图标可再次打开 · v%s"
                      % (src, ver))
        else:
            footer = "未找到 Razer Synapse 4 的设备日志"
        footer, fsize = self._fit(footer, FONT_UI, 8, W - s(40))
        c.itemconfig(self.t_footer, text=footer, font=(FONT_UI, fsize))

    # -- DPI 阶段
    def _draw_dpi(self):
        c = self.c
        for item in self._dpi_items:
            c.delete(item)
        self._dpi_items = []
        dev = (self.info or {}).get("data") or {}
        dpi_state = (self.info or {}).get("dpi") or {}
        profiles = dev.get("profiles") or []
        dpi = None
        for p in profiles:
            if p.get("guid") == dev.get("activeProfile"):
                dpi = p.get("dpiStages")
                break
        if dpi is None and profiles:
            dpi = profiles[0].get("dpiStages")
        # 切换档位只写独立日志行、不重写设备快照：状态行比快照新就用状态行的
        snap_when = (self.info or {}).get("when")
        state_when = dpi_state.get("when")
        use_state = (dpi_state.get("active") is not None
                     and (snap_when is None or state_when is None
                          or state_when >= snap_when))
        if use_state:
            active = int(dpi_state["active"])
            stages = dpi_state.get("stages") or (dpi or {}).get("stages") or []
        else:
            active = int((dpi or {}).get("active") or 1)
            stages = (dpi or {}).get("stages") or []
        dpi_when = state_when if use_state else snap_when
        if not stages:
            self._dpi_items.append(c.create_text(self.card_dpi[0] + s(18),
                                                 self.card_dpi[1] + s(60), anchor="w",
                                                 text="未读取到 DPI 阶段（在 Synapse 里改过设置后点「刷新」）",
                                                 fill=FAINT, font=(FONT_UI, 9)))
            c.itemconfig(self.t_dpi_note, text="")
            return
        note_text = "当前第 %d 档 · 共 %d 档" % (active, len(stages))
        if dpi_when:
            note_text += " · 档位更新 %s" % dpi_when.strftime("%H:%M:%S")
        note, nsize = self._fit(note_text, FONT_UI, 9, s(320))
        c.itemconfig(self.t_dpi_note, text=note, font=(FONT_UI, nsize))
        gap = s(6)
        inner = (self.card_dpi[2] - s(18)) - (self.card_dpi[0] + s(18))
        cw = int((inner - gap * 4) / 5)
        ch = s(60)
        x0, y0 = self.card_dpi[0] + s(18), self.card_dpi[1] + s(36)
        for i, st in enumerate(stages[:5]):
            x = x0 + i * (cw + gap)
            hidden = not st.get("visible", True)
            is_active = (i + 1) == active
            self._dpi_items.append(round_rect(
                c, x, y0, x + cw, y0 + ch, 8,
                fill=CARD_HI,
                outline=GREEN if is_active else LINE,
                width=max(1, s(1))))
            if is_active:
                # 扁平化：激活档用左侧 3px 绿色竖条标识，不再整块染绿
                self._dpi_items.append(c.create_rectangle(
                    x + 1, y0 + s(10), x + 1 + max(2, s(3)), y0 + ch - s(10),
                    fill=GREEN, outline=""))
            gx, gy = st.get("x"), st.get("y")
            value = str(gx) if gx == gy else "%s×%s" % (gx, gy)
            label, lsize = self._fit("第 %d 档" % (i + 1), FONT_UI, 8, cw - s(24))
            self._dpi_items.append(c.create_text(x + s(12), y0 + s(17), anchor="w",
                                                 text=label, font=(FONT_UI, lsize),
                                                 fill=GREEN if is_active else FAINT))
            value, vsize = self._fit(value, FONT_NUM, 15, cw - s(46),
                                     min_size=10)
            self._dpi_items.append(c.create_text(x + s(12), y0 + s(38), anchor="w",
                                                 text=value,
                                                 font=(FONT_NUM, vsize),
                                                 fill=TEXT if not hidden else FAINT))
            self._dpi_items.append(c.create_text(x + cw - s(12), y0 + s(41), anchor="e",
                                                 text="DPI", fill=FAINT,
                                                 font=(FONT_NUM, 8)))
            if hidden:
                badge, bsize = self._fit("未启用", FONT_UI, 8, cw - s(24))
                self._dpi_items.append(c.create_text(x + cw - s(12), y0 + s(17),
                                                     anchor="e", text=badge,
                                                     font=(FONT_UI, bsize), fill=FAINT))

    # -- 电量曲线
    def _range_points(self, history: list) -> list:
        """按当前时间范围（24h / 7d / all）过滤记录点。"""
        if not history:
            return []
        now = history[-1][0]
        if self._range == "24h":
            cutoff = now - timedelta(hours=24)
        elif self._range == "7d":
            cutoff = now - timedelta(days=7)
        else:
            cutoff = None
        return [p for p in history if cutoff is None or p[0] >= cutoff]

    def _chart_points(self, history: list) -> list:
        """范围过滤 + 缩放裁剪 + 抽稀。"""
        points = self._range_points(history)
        if self._zoom:
            z0, z1 = self._zoom
            points = [p for p in points if z0 <= p[0] <= z1]
        # 点太多就抽稀，避免画布元素过多
        if len(points) > 240:
            step = len(points) // 240 + 1
            points = points[::step] + [points[-1]]
        return points

    def _draw_chart(self):
        c = self.c
        for item in self._chart_items:
            c.delete(item)
        self._chart_items = []
        self._clear_hover()
        history = list(getattr(self.watcher, "history", []) or [])
        x1, y1, x2, y2 = self.card_chart
        left, right = x1 + s(44), x2 - s(18)
        top, bottom = y1 + s(34), y2 - s(24)
        for lvl in (0, 25, 50, 75, 100):
            yy = bottom - (bottom - top) * lvl / 100.0
            self._chart_items.append(c.create_line(left, yy, right, yy, fill=GRID))
            self._chart_items.append(c.create_text(left - s(8), yy, anchor="e", text=str(lvl),
                                                   fill=FAINT, font=(FONT_NUM, 8)))
        points = self._chart_points(history)
        if not points or (len(points) < 2 and not self._zoom):
            tip = ("电量变化后会自动记录，逐渐形成曲线" if len(history) < 2
                   else "这个时间范围内还没有足够的记录点")
            self._chart_items.append(c.create_text((left + right) / 2, (top + bottom) / 2,
                                                   text=tip, fill=FAINT,
                                                   font=(FONT_UI, 9)))
            if self._zoom:
                c.itemconfig(self.t_chart_note, text="缩放中 · 双击回到全览")
            else:
                c.itemconfig(self.t_chart_note, text="%d 个记录点" % len(points))
            self._chart_map = None
            return
        view0, view1 = self._zoom if self._zoom else (points[0][0], points[-1][0])
        span = max(60.0, (view1 - view0).total_seconds())
        coords = []
        for when, lvl in points:
            x = left + (right - left) * ((when - view0).total_seconds() / span)
            y = bottom - (bottom - top) * max(0, min(100, lvl)) / 100.0
            coords.extend([x, y])
        if len(coords) >= 4:
            self._chart_items.append(c.create_polygon(
                [left, bottom] + coords + [right, bottom], fill="#141d15", outline=""))
            self._chart_items.append(c.create_line(*coords, fill=GREEN, width=max(1, s(2)),
                                                   smooth=True))
            if len(points) <= 40:
                for i in range(0, len(coords), 2):
                    self._chart_items.append(c.create_oval(
                        coords[i] - s(2), coords[i + 1] - s(2),
                        coords[i] + s(2), coords[i + 1] + s(2),
                        fill=GREEN, outline=""))
        else:
            # 缩放窗口里只剩一个点：画个点 + 数值，方便核对
            x, y = coords
            self._chart_items.append(c.create_oval(x - s(5), y - s(5), x + s(5), y + s(5),
                                                   fill=GREEN, outline=""))
            self._chart_items.append(c.create_text(x, y - s(16), text="%d%%" % points[0][1],
                                                   fill=GREEN, font=(FONT_NUM, 9)))
        self._chart_items.append(c.create_text(left, bottom + s(12), anchor="w",
                                               text=self._fmt_time(view0, span),
                                               fill=FAINT, font=(FONT_NUM, 8)))
        self._chart_items.append(c.create_text(right, bottom + s(12), anchor="e",
                                               text=self._fmt_time(view1, span),
                                               fill=FAINT, font=(FONT_NUM, 8)))
        # 记下坐标映射，供悬停查询与缩放定位用
        self._chart_map = {"points": points, "left": left, "right": right,
                           "top": top, "bottom": bottom, "t0": view0, "t1": view1}
        if self._zoom:
            same_day = view0.date() == view1.date()
            note, nsize = self._fit("%s – %s · %d 点" % (
                view0.strftime("%m-%d %H:%M"),
                view1.strftime("%H:%M") if same_day else view1.strftime("%m-%d %H:%M"),
                len(points)), FONT_UI, 9, s(300))
        else:
            note, nsize = self._fit("%d 个记录点 · 最高 %d%% · 最低 %d%%" % (
                len(points), max(p[1] for p in points), min(p[1] for p in points)),
                FONT_UI, 9, s(260))
        c.itemconfig(self.t_chart_note, text=note, font=(FONT_UI, nsize))

    @staticmethod
    def _fmt_time(when, span: float) -> str:
        """时间轴标签：范围长就写到日，范围短就只写时分。"""
        if span >= 86400 * 2:
            return when.strftime("%m-%d")
        if span >= 21600:
            return when.strftime("%m-%d %H:%M")
        return when.strftime("%H:%M")

    # -- 曲线交互：滚轮缩放、拖动平移、双击回到全览
    def _chart_plot_box(self):
        x1, y1, x2, y2 = self.card_chart
        return x1 + s(44), y1 + s(34), x2 - s(18), y2 - s(24)

    def _chart_full_span(self):
        pts = self._range_points(list(getattr(self.watcher, "history", []) or []))
        if len(pts) < 2:
            return None
        return pts[0][0], pts[-1][0]

    def _snap_view(self, n0, n1):
        """把窗口两端对齐到真实记录点。

        鼠标缩放锚点常常落在两条记录之间，窗口右端比最后一个采样点还晚的时候，
        曲线画到那段就断了，右半边空着，看着像「显示不全」。
        """
        pts = self._range_points(list(getattr(self.watcher, "history", []) or []))
        if not pts:
            return n0, n1
        t0, t1 = pts[0][0], pts[-1][0]
        n0, n1 = max(n0, t0), min(n1, t1)
        if n1 <= n0:
            return t0, t1
        inside = [p[0] for p in pts if n0 <= p[0] <= n1]
        if len(inside) >= 2:
            return inside[0], inside[-1]
        if len(inside) == 1:
            half = timedelta(seconds=900)
            t = inside[0]
            return max(t0, t - half), min(t1, t + half)
        return n0, n1

    def _on_wheel(self, event, step=None) -> None:
        # 换算成画布坐标（bind_all 与画布绑定都适用）
        try:
            x = event.x_root - self.c.winfo_rootx()
            y = event.y_root - self.c.winfo_rooty()
        except Exception:
            x, y = event.x, event.y
        left, top, right, bottom = self._chart_plot_box()
        if not (left - s(6) <= x <= right + s(6)
                and top - s(10) <= y <= bottom + s(14)):
            return
        full = self._chart_full_span()
        if not full:
            return
        full0, full1 = full
        full_span = max(60.0, (full1 - full0).total_seconds())
        c0, c1 = self._zoom or (full0, full1)
        span = max(60.0, (c1 - c0).total_seconds())
        frac = min(1.0, max(0.0, (x - left) / max(1.0, right - left)))
        anchor = c0 + timedelta(seconds=frac * span)
        if step is None:
            step = 1 if getattr(event, "delta", 0) > 0 else -1
        if step > 0:
            # 缩放下限只保证别无限逼近（2 分钟），不再用「至少 4 个采样点」卡住：
            # 采样本来就稀疏，一旦窗口里的点变少，那个下限会比当前窗口还大，
            # 滚轮反而把窗口撑回去，看着像「划不动」。
            new_span = max(120.0, span * 0.75)
            if new_span >= span:
                return
        else:
            new_span = min(full_span, span * 1.33)
        if new_span >= full_span * 0.98:
            if self._zoom is not None:
                self._zoom = None
                self._draw_chart()
            return
        n0 = anchor - timedelta(seconds=frac * new_span)
        n1 = n0 + timedelta(seconds=new_span)
        if n0 < full0:
            n0, n1 = full0, full0 + timedelta(seconds=new_span)
        if n1 > full1:
            n1, n0 = full1, full1 - timedelta(seconds=new_span)
        n0, n1 = self._snap_view(n0, n1)
        self._zoom = (n0, n1)
        self._draw_chart()

    def _on_chart_press(self, event) -> None:
        self._pan = None
        if not self._zoom:
            return
        left, top, right, bottom = self._chart_plot_box()
        if not (left <= event.x <= right and top <= event.y <= bottom):
            return
        self._pan = (event.x, self._zoom[0], self._zoom[1])

    def _on_chart_drag(self, event) -> None:
        if not self._zoom or not self._pan:
            return
        left, _, right, _ = self._chart_plot_box()
        px, t0, t1 = self._pan
        span = (t1 - t0).total_seconds()
        if span <= 0 or right <= left:
            return
        full = self._chart_full_span()
        if not full:
            return
        full0, full1 = full
        shift = -(event.x - px) / (right - left) * span
        n0 = t0 + timedelta(seconds=shift)
        n1 = t1 + timedelta(seconds=shift)
        if n0 < full0:
            n1 += full0 - n0
            n0 = full0
        if n1 > full1:
            n0 -= n1 - full1
            n1 = full1
        self._zoom = (n0, n1)
        self._pan = (event.x, n0, n1)
        self._draw_chart()

    def _on_chart_release(self, event) -> None:
        self._pan = None
        # 拖动时窗口是跟手走的，松手后再对齐到真实记录点，免得两端停在空档里
        if self._zoom:
            n0, n1 = self._snap_view(*self._zoom)
            if (n0, n1) != self._zoom:
                self._zoom = (n0, n1)
                self._draw_chart()

    def _on_chart_double(self, event) -> None:
        if not self._zoom:
            return
        left, top, right, bottom = self._chart_plot_box()
        if not (left - s(6) <= event.x <= right + s(6)
                and top - s(10) <= event.y <= bottom + s(14)):
            return
        self._zoom = None
        self._pan = None
        self._draw_chart()

    # -- 最近 7 天耗电
    def _draw_week(self, history: list) -> None:
        """最近 7 天每天的放电量柱状图 + 与上一周的对比。

        掉电量与「在用多久」都来自 `week_rows()`：掉电按相邻记录差分，时长优先用
        1.7.7 起的真实计时，升级前的旧日子才退回掉电段估算并标「估算」。
        """
        c = self.c
        for item in self._week_items:
            try:
                c.delete(item)
            except tk.TclError:
                pass
        self._week_items = []
        self._week_bars = []
        x1, y1, x2, y2 = self.card_week
        try:
            reading = getattr(self.watcher, "reading", None)
            week, prev = week_rows(history, getattr(reading, "pid", None), 14)
        except Exception as exc:      # pragma: no cover
            _log("面板统计最近 7 天耗电失败: %r" % (exc,))
            week, prev = (), ()
        total = sum(d for _, d, _, _ in week)
        prev_total = sum(d for _, d, _, _ in prev)
        week = list(week)
        hours = sum(h for _, _, h, _ in week)
        prev_hours = sum(h for _, _, h, _ in prev)
        note = "共掉 %d%%" % total
        if hours > 0:
            note += " · 日均 %.1f %%/h" % (total / hours)
        if prev_total > 0 and prev_hours > 0:
            delta = (total - prev_total) / float(prev_total) * 100.0
            note += " · 比上周%s %d%%" % ("快" if delta >= 0 else "慢", abs(int(round(delta))))
        self._week_note = note
        c.itemconfig(self.t_week_note, text=note)

        base_y = y2 - s(22)
        bar_w, gap = s(26), s(20)
        left = x1 + s(140)
        if total == 0:
            self._week_items.append(c.create_text(
                left + s(180), (y1 + y2) / 2 + s(2),
                text="最近 7 天没有有效放电记录（插着电或一直待机）",
                fill=FAINT, font=(FONT_UI, 8)))
            return
        top_drop = max([d for _, d, _, _ in week] + [1])
        max_h = s(20)
        for i, (day, drop, day_hours, sampled) in enumerate(week):
            bx = left + i * (bar_w + gap)
            if drop > 0:
                h = max(2, int(max_h * drop / float(top_drop)))
                rect = c.create_rectangle(
                    bx, base_y - h, bx + bar_w, base_y, fill=GREEN, outline="")
                color = GREEN
            else:
                rect = c.create_rectangle(
                    bx, base_y - s(1), bx + bar_w, base_y,
                    fill=CARD_EDGE, outline="")
                color = CARD_EDGE
            self._week_items.append(rect)
            self._week_bars.append({
                "rect": rect, "x1": bx, "x2": bx + bar_w, "day": day,
                "drop": drop, "hours": day_hours, "sampled": sampled,
                "color": color})
            self._week_items.append(c.create_text(
                bx + bar_w / 2, base_y + s(5), anchor="n", text=day.strftime("%m-%d"),
                fill=FAINT, font=(FONT_NUM, 7)))
        for bar in self._week_bars:      # 面板每 1.5 秒重画一次，悬停状态要跟着保留
            if bar["day"] == self._week_hover_day:
                self._week_apply(bar)
                break

    # -- 悬停查看某点的数值
    def _clear_hover(self):
        for item in self._hover_items:
            try:
                self.c.delete(item)
            except tk.TclError:
                pass
        self._hover_items = []
        self._week_restore()

    def _on_leave(self, event=None):
        self._week_hover_day = None
        self._clear_hover()

    def _week_apply(self, bar) -> None:
        """把某天的掉电量与在用时长写到「最近 7 天耗电」右侧。"""
        day, drop, hours = bar["day"], bar["drop"], bar["hours"]
        used = week_used_text(hours)
        estimate = "" if bar.get("sampled", True) else "估算"
        if drop <= 0 and not used:
            text = "%s · 没有有效放电记录" % day.strftime("%m-%d")
        else:
            text = "%s · 掉电 %d%%" % (day.strftime("%m-%d"), int(drop))
            if used:
                text += " · 在用约 %s" % used
            if drop > 0 and hours > 0:
                text += "（%.1f %%/h%s）" % (drop / hours, "，" + estimate if estimate else "")
            elif estimate:
                text += "（%s）" % estimate
        try:
            self.c.itemconfig(self.t_week_note, text=text)
            self.c.itemconfig(bar["rect"], fill=GREEN_HI)
        except tk.TclError:
            pass

    def _week_restore(self) -> None:
        """把「最近 7 天耗电」的汇总文字和柱子颜色恢复原样。"""
        for bar in getattr(self, "_week_bars", None) or []:
            try:
                self.c.itemconfig(bar["rect"], fill=bar["color"])
            except tk.TclError:
                pass
        note = getattr(self, "_week_note", "")
        if note:
            try:
                self.c.itemconfig(self.t_week_note, text=note)
            except tk.TclError:
                pass

    def _week_hover(self, event) -> bool:
        """悬停到某一天：把汇总文字换成那天的掉电量与在用时长。"""
        bars = getattr(self, "_week_bars", None)
        if not bars:
            return False
        x1, y1, x2, y2 = self.card_week
        if not (y1 <= event.y <= y2):
            self._week_hover_day = None
            return False
        for bar in bars:
            if not (bar["x1"] - s(4) <= event.x <= bar["x2"] + s(4)):
                continue
            self._week_hover_day = bar["day"]
            self._week_apply(bar)
            return True
        self._week_hover_day = None
        return False

    def _on_hover(self, event) -> None:
        self._clear_hover()
        if self._week_hover(event):
            return
        m = self._chart_map
        if not m:
            return
        if not (m["left"] - s(6) <= event.x <= m["right"] + s(6)
                and m["top"] - s(10) <= event.y <= m["bottom"] + s(14)):
            return
        points = m["points"]
        t0, t1 = m["t0"], m["t1"]
        span = max(60.0, (t1 - t0).total_seconds())
        frac = min(1.0, max(0.0, (event.x - m["left"]) / max(1.0, m["right"] - m["left"])))
        target = t0.timestamp() + frac * span
        when, lvl = min(points, key=lambda p: abs(p[0].timestamp() - target))
        x = m["left"] + (m["right"] - m["left"]) * (
            (when - t0).total_seconds() / span)
        y = m["bottom"] - (m["bottom"] - m["top"]) * max(0, min(100, lvl)) / 100.0
        c = self.c
        self._hover_items.append(c.create_line(x, m["top"], x, m["bottom"],
                                               fill="#3a4652", dash=(3, 3)))
        self._hover_items.append(c.create_oval(x - s(4), y - s(4), x + s(4), y + s(4),
                                               fill=GREEN, outline=BG, width=max(1, s(2))))
        label = "%s · %d%%" % (when.strftime("%m-%d %H:%M"), lvl)
        lx = min(max(x, m["left"] + s(52)), m["right"] - s(52))
        ly = m["top"] + s(11)          # 画在绘图区内，避免压到上方的范围按钮
        lw = self._font(FONT_UI, 8).measure(label) / 2 + s(8)
        self._hover_items.append(round_rect(c, lx - lw, ly - s(9), lx + lw, ly + s(9), 5,
                                            fill=CARD, outline=CARD_EDGE))
        self._hover_items.append(c.create_text(lx, ly, text=label, fill=TEXT,
                                               font=(FONT_UI, 8)))
        for item in self._hover_items:
            c.tag_raise(item)

    # -- 开发自检：文字有没有越出卡片（水平 + 垂直都查）
    def overflow_report(self) -> list:
        issues = []
        cards = [("电量卡", self.card_bat), ("信息卡", self.card_info),
                 ("DPI卡", self.card_dpi), ("曲线卡", self.card_chart)]
        for item in self.c.find_all():
            if self.c.type(item) != "text":
                continue
            bb = self.c.bbox(item)
            if not bb:
                continue
            text = self.c.itemcget(item, "text")
            if bb[0] < s(6) or bb[2] > W - s(6) or bb[1] < s(6) or bb[3] > H - s(6):
                issues.append(("画布", text, bb))
                continue
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            for name, (x1, y1, x2, y2) in cards:
                if x1 < cx < x2 and y1 < cy < y2:
                    if (bb[0] < x1 + s(4) or bb[2] > x2 - s(4)
                            or bb[1] < y1 + s(4) or bb[3] > y2 - s(4)):
                        issues.append((name, text, bb))
                    break
        # 头部：状态胶囊不能压到右上角按钮
        if self._pill_items:
            bb = self.c.bbox(self._pill_items[0])
            if bb and bb[2] > s(696) - s(8):
                issues.append(("头部", "状态胶囊越界/压到按钮", bb))
        return issues

    # ---- 更新说明 ------------------------------------------------------ #
    def _maybe_show_whats_new(self):
        """升级后第一次打开面板时，弹一张「这次更新了什么」的卡片。"""
        try:
            import whats_new
            import razer_tray as rt
        except Exception:
            return
        try:
            cfg = rt.load_config()
        except Exception:
            cfg = {}
        version = str(rt.APP_VERSION)
        if str(cfg.get("seen_version") or "") == version:
            return
        items = whats_new.for_version(version)
        if not items:
            whats_new.mark_seen(version)
            return
        try:
            self._draw_whats_new(version, items, whats_new)
        except Exception as exc:           # pragma: no cover
            _log("面板：更新说明绘制失败: %r" % (exc,))

    def _draw_whats_new(self, version, items, whats_new):
        """用独立的 Toplevel 弹「本次更新」。

        一开始想直接画在面板画布上（遮罩 + 圆角卡片），但 Canvas 里没有文本换行布局，
        高度全靠 bbox 连乘，压到 125% DPI 上就错位；而 Tk 的 Label + wraplength 天生会排版。
        所以这里改成子窗口：内容、按钮都由 Tk 自己算尺寸，只负责摆到面板中间。
        """
        top = tk.Toplevel(self.root)
        top.withdraw()
        top.title("本次更新")
        top.configure(bg=CARD)
        top.transient(self.root)
        top.resizable(False, False)

        wrap = s(440)
        body = tk.Frame(top, bg=CARD, padx=s(26), pady=s(20))
        body.pack(fill="both", expand=True)
        tk.Label(body, text="本次更新 · %s" % version, bg=CARD, fg=TEXT,
                 font=(FONT_UI, 15, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="这一版改了什么，写在下面；下次升级才会再弹。", bg=CARD,
                 fg=FAINT, font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(s(2), s(10)))

        shown = 0
        for name, bullets in items:
            if shown >= 9:
                break
            tk.Label(body, text=name, bg=CARD, fg=GREEN_SOFT,
                     font=(FONT_UI, 10, "bold"), anchor="w").pack(fill="x", pady=(s(8), s(2)))
            for b in bullets:
                if shown >= 9:
                    break
                shown += 1
                # 「·」后面用不换行空格：用普通空格时 Tk 会把「·」单独扔到一行
                tk.Label(body, text="· " + b, bg=CARD, fg=DIM, font=(FONT_UI, 9),
                         justify="left", anchor="w", wraplength=wrap).pack(
                    fill="x", padx=(s(10), 0), pady=(0, s(4)))
        if shown >= 9:
            tk.Label(body, text="……完整内容见安装目录下的 更新日志.txt", bg=CARD,
                     fg=FAINT, font=(FONT_UI, 9), anchor="w").pack(fill="x", pady=(s(2), 0))

        def dismiss():
            try:
                top.grab_release()
                top.destroy()
            except tk.TclError:
                pass
            whats_new.mark_seen(version)

        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(s(12), 0))
        tk.Button(row, text="知道了", command=dismiss, bg=GREEN_DARK, fg=GREEN_SOFT,
                  activebackground=BUTTON_HI, activeforeground=TEXT, font=(FONT_UI, 9),
                  bd=0, padx=s(18), pady=s(6), highlightthickness=0).pack(side="right")
        top.protocol("WM_DELETE_WINDOW", dismiss)
        top.bind("<Escape>", lambda e: dismiss())

        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        rx = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        ry = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 3
        top.geometry("%dx%d+%d+%d" % (w, h, max(0, rx), max(0, ry)))
        top.deiconify()
        top.lift()
        try:
            top.grab_set()
        except tk.TclError:
            pass
        _log("面板：更新说明窗口 %dx%d" % (w, h))

    def run(self):
        self.root.after(1500, self._tick)
        self.root.after(700, self._maybe_show_whats_new)
        self.root.mainloop()


# --------------------------------------------------------------------------- #
# 线程管理：面板只开一个，重复点击就置顶
#
# Tk 的解释器必须和 mainloop 在同一个线程里创建（否则报
# "Calling Tcl from different apartment"），所以整个 Panel 都在面板线程里构造。
# 外部线程只能碰 Panel.request_focus() 这种纯 Python 标志。
# --------------------------------------------------------------------------- #

_lock = threading.Lock()
_panel: Optional[Panel] = None
_thread: Optional[threading.Thread] = None


def _log(msg: str) -> None:
    try:
        import razer_tray as rt
        rt.log(msg)
    except Exception:
        pass


def _run(watcher, on_open_synapse) -> None:
    global _panel
    try:
        panel = Panel(watcher, on_open_synapse)
    except Exception as exc:      # pragma: no cover
        _log("创建设备面板失败: %r" % (exc,))
        return
    with _lock:
        _panel = panel
    try:
        panel.run()
    except Exception as exc:      # pragma: no cover
        _log("设备面板异常退出: %r" % (exc,))
    finally:
        with _lock:
            _panel = None


def open_panel(watcher, on_open_synapse=None) -> None:
    """打开设备面板（已打开则置顶）。可安全地在任意线程调用。"""
    global _thread
    with _lock:
        if _panel is not None and _thread is not None and _thread.is_alive():
            _panel.request_focus()
            return
        _thread = threading.Thread(target=_run, args=(watcher, on_open_synapse),
                                   name="device-panel", daemon=True)
        _thread.start()
    for _ in range(50):           # 等窗口创建完成，最多 5 秒
        with _lock:
            if _panel is not None:
                break
        threading.Event().wait(0.1)


if __name__ == "__main__":
    import sys
    import time as _time
    import razer_tray as _rt

    _w = _rt.BatteryWatcher()
    _w._scan()                    # noqa: SLF001

    if "--check" in sys.argv:     # 布局自检
        _p = Panel(_w)
        _p.refresh()
        _p.root.update_idletasks()
        _issues = _p.overflow_report()
        print("越界文字项：%d" % len(_issues))
        for where, text, bb in _issues:
            print("  [%s] %r bbox=%s" % (where, text, bb))
        _p.root.destroy()
        raise SystemExit(0)

    open_panel(_w, on_open_synapse=_rt.open_synapse)
    while True:
        _time.sleep(1)
