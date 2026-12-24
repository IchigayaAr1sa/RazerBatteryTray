"""电量图标样式：一套画法，托盘 / 任务栏小组件 / 面板共用。

几何与字号直接照 MouseDock 的实现（从其 `icon_styles.pyc` 反汇编得到，100×100
设计空间，按图标尺寸等比缩放）：

* `ring`     环形刻度  rect(3,3,93,93,r45) + arc(10,10,86,86) 进度弧，数字 48,47.5 字号 29
* `tile`     柔角方块  rect(4,4,92,92,r22) + 底部进度条 (23,72)-(73,75)，数字 48,43 字号 37
* `pill`     横向胶囊  rect(3,24,93,72,r24) + 左侧竖向条 (14,37)-(28,59)，数字 60,48 字号 30
* `battery`  经典电池  rect(4,24,86,72,r10) + 正极 (89,41)-(93,55) + 内部填充，数字 45,48 字号 32
* `digits`   轻量数字  数字 48,44 字号 40 + 下划线 (18,73)-(78,76)
* `compact`  多电量迷你（多台设备，2×2 小格）

配色照 `theme_catalog` 的常量：薄荷 `#a6f5bf`、蓝 `#7bc9d3`、紫 `#cdb0dd`、
橙 `#f1b77e`、粉 `#ff9c9c`、低电 `#ff687d`、深底 `#14201b`。

以上是 `hide_bg=True`（透明底）的输出。`hide_bg=False` 改走独立的曜石仪表图标
渲染：圆角石墨渐变底板、状态色氛围光与描边、近白读数；透明底路径保持逐字节不变。
"""

from __future__ import annotations

import math
import os
from typing import Optional, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ACCENTS = {
    "mint": (166, 245, 191),
    "blue": (123, 201, 211),
    "purple": (205, 176, 221),
    "orange": (241, 183, 126),
    "pink": (255, 156, 156),
}
ACCENT_NAMES = list(ACCENTS)
LOW = (255, 104, 125)
MUTED = (150, 158, 154)
CHARGING = (86, 204, 242)      # 充电时统一用天蓝，和"按电量变色"区分开
INK = (20, 32, 27)
SURFACE = (20, 32, 27)
TRACK = (52, 60, 56)
CARD_EDGE = (72, 94, 82)

STYLES = [
    ("ring", "环形刻度"),
    ("tile", "柔角方块"),
    ("pill", "横向胶囊"),
    ("battery", "经典电池"),
    ("digits", "轻量数字"),
    ("compact", "多电量迷你"),
]
STYLE_KEYS = [k for k, _ in STYLES]
STYLE_LABELS = dict(STYLES)

_font_cache = {}


def _font(px: int, cjk: bool = False):
    px = max(6, int(px))
    if px in _font_cache:
        return _font_cache[px]
    font = None
    names = (("msyhbd.ttc", "simhei.ttf") if cjk
             else ("segoeuib.ttf", "arialbd.ttf", "msyhbd.ttc", "simhei.ttf"))
    for name in names:
        try:
            font = ImageFont.truetype(os.path.join(r"C:\Windows\Fonts", name), px)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    _font_cache[px] = font
    return font


def _shade(level: Optional[int], charging: bool, accent) -> tuple:
    if level is None:
        return MUTED
    if charging:
        return accent
    if level <= 20:
        return LOW
    return accent


def _contrast(color, bg):
    """保证数字在底色上看得清：太接近时翻转成深/浅色。"""
    lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    blum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    if abs(lum - blum) < 40:
        return (255, 255, 255) if blum < 128 else INK
    return color


def _draw_text(img, text, cx, cy, points, max_width, color) -> None:
    """按 100 设计空间换算后的字号画文字，超宽自动缩。"""
    size = img.width
    px = max(6, int(round(points * size / 100.0)))
    font = _font(px)
    box = font.getbbox(text)
    limit = max_width * size / 100.0
    while (box[2] - box[0]) > limit and px > 5:
        px -= 1
        font = _font(px)
        box = font.getbbox(text)
    w = box[2] - box[0]
    h = box[3] - box[1]
    ImageDraw.Draw(img).text(
        (cx * size / 100.0 - w / 2.0 - box[0], cy * size / 100.0 - h / 2.0 - box[1]),
        text, font=font, fill=color)


def _bolt(draw, p, cx, cy, h, color) -> None:
    """在 (cx, cy)（100 设计空间）画一个高 h 的闪电，用于表示"正在充电"。"""
    w = h * 0.58
    pts = [(cx + w * 0.12, cy - h / 2),
           (cx - w * 0.55, cy + h * 0.08),
           (cx - w * 0.06, cy + h * 0.08),
           (cx - w * 0.18, cy + h / 2),
           (cx + w * 0.55, cy - h * 0.12),
           (cx + w * 0.04, cy - h * 0.12)]
    draw.polygon([(x * p, y * p) for x, y in pts], fill=color + (255,))


def _label(level: Optional[int], with_pct: bool) -> str:
    if level is None:
        return "--"
    return ("%d%%" % int(level)) if with_pct else str(int(level))


def _amt(level: Optional[int]) -> float:
    return 0.0 if level is None else max(0.0, min(100.0, float(level))) / 100.0


def taskbar_light() -> bool:
    """任务栏是不是浅色主题（决定透明图标的墨色）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "SystemUsesLightTheme")[0])
    except OSError:
        return False


def _mix(a, b, f):
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))


# ---------------------------------------------------------------------------
# 不透明模式：曜石仪表图标（hide_bg=False）
#
# 透明底那套几何与像素输出保持不变；这里只在关闭透明底时启用，用一块自绘的
# 石墨/曜石圆角底板承托原来的六种造型。读数统一提亮为带状态色温的近白，颜色
# 留给轮廓、能量柱、弧线和电池填充去表达；电池的数字额外加深色描边，因此在
# 亮色填充与深色空腔上方都保持清晰。
# ---------------------------------------------------------------------------

_OB_TOP = (40, 47, 58)
_OB_MID = (23, 29, 38)
_OB_BOTTOM = (13, 17, 24)
_OB_RIM = (218, 230, 244)
_OB_MUTED = (150, 166, 184)
_OB_INK = (247, 250, 250)

# 电池填充用的深色宝石色阶（上→下）。刻意压住亮度：近白读数压在最亮的填充顶部仍有
# 约 4.5:1 以上的对比度，不再需要描边，数字在亮区与暗区上方都保持干净利落。
_OB_FILLS = {
    "mint": ((24, 128, 92), (16, 88, 72)),
    "blue": ((22, 116, 144), (16, 84, 112)),
    "purple": ((126, 94, 175), (84, 58, 126)),
    "orange": ((170, 94, 44), (122, 62, 32)),
    "pink": ((173, 69, 97), (126, 44, 70)),
}


def _status_fills(signal):
    """把可配置状态色压成电池填充用的深色宝石渐变，保证近白读数对比度。"""
    return (_mix(signal, (12, 18, 30), 0.42), _mix(signal, (10, 16, 28), 0.62))


def _ob_tone(level: Optional[int], charging: bool, accent: str,
             status_low=None, status_critical=None) -> dict:
    """不透明模式的状态色：不受浅色任务栏降饱和影响（石墨底本身恒为深色）。

    传入 status_low / status_critical（0–255 RGB）时采用与主界面一致的语义阈值：
    >=50 正常用强调色，20–49 偏低用偏低色，<20 告急用告急色，充电仍冰蓝。
    不传时保留旧行为，供 2.0.0 兼容渲染/历史测试使用。
    """
    semantic = status_low is not None or status_critical is not None
    low_signal = tuple(status_low or (143, 155, 255))[:3]
    crit_signal = tuple(status_critical or (255, 92, 158))[:3]
    accent_rgb = ACCENTS.get(accent, ACCENTS["mint"])
    fill_top = fill_bottom = None
    if level is None:
        signal = _OB_MUTED
        ink = (190, 202, 216)
        glow_alpha = 22
    elif charging:
        signal = CHARGING
        ink = _mix((240, 250, 255), signal, 0.16)
        glow_alpha = 48
        fill_top, fill_bottom = (24, 116, 168), (18, 88, 132)
    elif semantic and level < 20:
        signal = crit_signal
        ink = _mix((255, 246, 250), signal, 0.10)
        glow_alpha = 46
        fill_top, fill_bottom = _status_fills(signal)
    elif semantic and level < 50:
        signal = low_signal
        ink = _mix((248, 248, 255), signal, 0.10)
        glow_alpha = 42
        fill_top, fill_bottom = _status_fills(signal)
    elif not semantic and level <= 20:
        signal = LOW
        ink = _mix((255, 244, 244), signal, 0.15)
        glow_alpha = 46
        fill_top, fill_bottom = (193, 58, 79), (138, 38, 58)
    else:
        key = accent if accent in _OB_FILLS else "mint"
        signal = accent_rgb
        ink = _mix(_OB_INK, signal, 0.10)
        glow_alpha = 42
        fill_top, fill_bottom = _OB_FILLS[key]
    return {
        "signal": signal,
        "fill_top": fill_top,
        "fill_bottom": fill_bottom,
        "ink": ink,
        "glow_alpha": glow_alpha,
        "semantic": semantic,
        "low": low_signal,
        "critical": crit_signal,
        "accent": accent_rgb,
    }


def _vgrad_rgb(w: int, h: int, stops) -> Image.Image:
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
                value = _mix(c0, c1, f)
                break
        px[0, y] = value
    return strip.resize((w, h), Image.Resampling.BILINEAR)


def _ob_tile(S: int, p: float, ss: int, tone: dict, *, glow_box, rim_units: float,
             rim_top: int, rim_mid: int, rim_bot: int, rim_color=None, glow_alpha=None) -> Image.Image:
    """曜石底板：顶受光的石墨渐变 + 状态色氛围光 + 上亮下隐的发丝边。"""
    W = H = S
    radius = 24.0 * p
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius, fill=255)
    layer = _vgrad_rgb(W, H, [(0.0, _OB_TOP), (0.46, _OB_MID), (1.0, _OB_BOTTOM)]).convert("RGBA")
    layer.putalpha(mask)

    gx, gy, rx, ry = [v * p for v in glow_box]
    amb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(amb)
    ad.ellipse([gx - rx, gy - ry, gx + rx, gy + ry], fill=tone["signal"] + (tone["glow_alpha"] if glow_alpha is None else glow_alpha,))
    # 右上角一点偏冷的环境反光，让石墨不至于是一块死黑
    ad.ellipse([W * 0.56, -H * 0.34, W * 1.10, H * 0.62], fill=(118, 152, 190, 20))
    amb = amb.filter(ImageFilter.GaussianBlur(max(1.0, p * 8.2)))
    amb.putalpha(ImageChops.multiply(amb.getchannel("A"), mask))
    layer = Image.alpha_composite(layer, amb)

    rim_w = max(ss, int(round(max(0.6, rim_units) * p)))
    rim_a = Image.new("L", (W, H), 0)
    ImageDraw.Draw(rim_a).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius, outline=255, width=rim_w)
    ramp = Image.new("L", (1, H))
    rp = ramp.load()
    for y in range(H):
        t = y / float(max(1, H - 1))
        if t < 0.44:
            v = rim_top + (rim_mid - rim_top) * (t / 0.44)
        else:
            v = rim_mid + (rim_bot - rim_mid) * ((t - 0.44) / 0.56)
        rp[0, y] = int(round(v))
    rim_alpha = ImageChops.multiply(rim_a, ramp.resize((W, H), Image.Resampling.BILINEAR))
    col = _mix(_OB_RIM, tone["signal"], 0.30) if rim_color is None else tuple(rim_color)
    rim = Image.new("RGBA", (W, H), col + (0,))
    rim.putalpha(rim_alpha)
    return Image.alpha_composite(layer, rim)


def _ob_text(img: Image.Image, text: str, cx: float, cy: float, points: float,
             max_width: float, color) -> None:
    """在最终分辨率上直接栅格化文字（FreeType 抗锯齿），比整图超采样再缩小更利落。"""
    size = img.width
    px = max(6, int(round(points * size / 100.0)))
    font = _font(px)
    box = font.getbbox(text)
    limit = max_width * size / 100.0
    while (box[2] - box[0]) > limit and px > 5:
        px -= 1
        font = _font(px)
        box = font.getbbox(text)
    w = box[2] - box[0]
    h = box[3] - box[1]
    x = int(round(cx * size / 100.0 - w / 2.0 - box[0]))
    y = int(round(cy * size / 100.0 - h / 2.0 - box[1]))
    ImageDraw.Draw(img).text((x, y), text, font=font, fill=tuple(color) + (255,))


def _ob_ring_arc(draw, box, start: float, end: float, width: int, fill) -> None:
    """粗圆弧 + 圆头端帽（Pillow 自带 arc 是平头，且 width 向内生长）。"""
    x0, y0, x1, y1 = box
    sweep = end - start
    if sweep >= 359.6:
        draw.ellipse(box, outline=fill, width=width)
        return
    draw.arc(box, start=start, end=end, fill=fill, width=width)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    rx = (x1 - x0) / 2.0 - width / 2.0
    ry = (y1 - y0) / 2.0 - width / 2.0
    r = width / 2.0
    for ang in (start, end):
        a = math.radians(ang)
        px = cx + rx * math.cos(a)
        py = cy + ry * math.sin(a)
        draw.ellipse([px - r, py - r, px + r, py + r], fill=fill)


def _render_opaque(style: str, level: Optional[int], charging: bool, size: int,
                   accent: str, others: Optional[Sequence[int]], with_pct: Optional[bool],
                   status_low=None, status_critical=None) -> Image.Image:
    tone = _ob_tone(level, charging, accent, status_low, status_critical)
    signal, ink = tone["signal"], tone["ink"]

    def cell_tone(lv):
        if tone["semantic"]:
            if lv < 20:
                return tone["critical"]
            if lv < 50:
                return tone["low"]
        elif lv <= 20:
            return LOW
        return tone["accent"]
    amount = _amt(level)
    tight = size < 30
    label_pct = (not tight) if with_pct is None else bool(with_pct)
    ss = 8 if size <= 40 else (6 if size <= 72 else 4)
    S = max(8, int(size)) * ss
    p = S / 100.0
    def RGBA(c, a=255):
        return tuple(c) + (a,)

    def rr(draw, x0, y0, x1, y1, radius, **kw):
        draw.rounded_rectangle([x0 * p, y0 * p, x1 * p, y1 * p], radius=radius * p, **kw)

    # ---- 各造型的底板气质与状态光位置 ----
    if style == "ring":
        layer = _ob_tile(S, p, ss, tone, glow_box=(50, 50, 47, 45), rim_units=1.0,
                         rim_top=98, rim_mid=46, rim_bot=22)
    elif style == "tile":
        layer = _ob_tile(S, p, ss, tone, glow_box=(50, 57, 52, 45), rim_units=1.7,
                         rim_top=188, rim_mid=144, rim_bot=108,
                         rim_color=_mix(signal, (255, 255, 255), 0.24), glow_alpha=tone["glow_alpha"] + 12)
    elif style == "pill":
        layer = _ob_tile(S, p, ss, tone, glow_box=(34, 51, 46, 37), rim_units=1.0,
                         rim_top=98, rim_mid=46, rim_bot=22)
    elif style == "battery":
        layer = _ob_tile(S, p, ss, tone, glow_box=(45, 51, 48, 39), rim_units=1.0,
                         rim_top=98, rim_mid=46, rim_bot=22)
    elif style == "digits":
        layer = _ob_tile(S, p, ss, tone, glow_box=(50, 39, 53, 41), rim_units=1.0,
                         rim_top=98, rim_mid=46, rim_bot=22)
    else:  # compact
        layer = _ob_tile(S, p, ss, tone, glow_box=(50, 50, 49, 45), rim_units=1.0,
                         rim_top=98, rim_mid=46, rim_bot=22)
    draw = ImageDraw.Draw(layer)
    text_job = None
    cells = []

    # ---- 各造型的矢量层（全部在超采样分辨率画，最后统一缩小）----
    if style == "ring":
        box = [12.0 * p, 12.0 * p, 88.0 * p, 88.0 * p]
        band = max(ss * 2, int(round((8.4 if tight else 4.6) * p)))
        track_col = _mix((98, 116, 138), signal, 0.22)
        draw.ellipse(box, outline=RGBA(track_col), width=band)
        if amount > 0:
            _ob_ring_arc(draw, box, -90.0, -90.0 + 360.0 * amount, band, RGBA(signal))
        text_job = (_label(level, label_pct), 50, 50, 35 if tight else 29.5, 56 if tight else 54, ink)

    elif style == "tile":
        track_col = _mix((55, 67, 82), signal, 0.12)
        rr(draw, 22, 76, 78, 84, 3.2, fill=RGBA(track_col))
        if amount > 0:
            rr(draw, 22, 76, 22 + 56 * amount, 84, 3.2, fill=RGBA(signal))
        text_job = (_label(level, label_pct), 50, 40.5, 56 if tight else 37, 84, ink)

    elif style == "pill":
        rr(draw, 8, 26, 92, 74, 24, fill=RGBA(_mix((22, 29, 39), signal, 0.085)),
           outline=RGBA(_mix(signal, (255, 255, 255), 0.08)), width=max(ss, int(round(1.55 * p))))
        track_col = _mix((54, 65, 80), signal, 0.15)
        rr(draw, 16, 37, 26, 63, 5, fill=RGBA(track_col))
        if amount > 0:
            top = 63 - 26 * amount
            rr(draw, 16, top, 26, 63, min(5.0, (63 - top) / 2.0), fill=RGBA(signal))
        text_job = (_label(level, label_pct), 60.5, 50, 45 if tight else 30, 59, ink)

    elif style == "battery":
        body_x0, body_x1, body_y0, body_y1 = 8.0, 86.0, 29.0, 71.0
        cavity = _mix((7, 11, 17), signal, 0.025)
        rr(draw, body_x0, body_y0, body_x1, body_y1, 12.5, fill=RGBA(cavity))
        # 正极在填充之前画，电池轮廓最后压边
        rr(draw, 89.0, 42.0, 95.0, 58.0, 3.0, fill=RGBA(_mix(signal, (255, 255, 255), 0.18)))
        if amount > 0:
            ix0, ix1, iy0, iy1 = 11.5, 82.5, 32.5, 67.5
            fw = (ix1 - ix0) * amount
            rad = min((iy1 - iy0) / 2.0, fw / 2.0)
            mask = Image.new("L", (S, S), 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                [ix0 * p, iy0 * p, (ix0 + fw) * p, iy1 * p], radius=rad * p, fill=255)
            fill_rgba = _vgrad_rgb(S, S, [(iy0 / 100.0, tone["fill_top"]),
                                          (iy1 / 100.0, tone["fill_bottom"])]).convert("RGBA")
            fill_rgba.putalpha(mask)
            layer = Image.alpha_composite(layer, fill_rgba)
            draw = ImageDraw.Draw(layer)
        rr(draw, body_x0, body_y0, body_x1, body_y1, 12.5,
           outline=RGBA(_mix(signal, (255, 255, 255), 0.10)), width=max(ss, int(round(2.05 * p))))
        # 深色宝石填充上的近白读数：不再描边，保留粗体的完整字重与清晰边缘。
        text_job = (_label(level, label_pct), 46.5, 50, 44 if tight else 31.5, 62, _OB_INK)

    elif style == "digits":
        track_col = _mix((55, 67, 82), signal, 0.12)
        if charging:
            # 与透明版一样，充电时底部进度条位置换成闪电
            _bolt(draw, p, 50, 79, 26 if tight else 21, _mix(signal, (255, 255, 255), 0.12))
        else:
            rr(draw, 14, 74, 86, 82, 4, fill=RGBA(track_col))
            if amount > 0:
                rr(draw, 14, 74, 14 + 72 * amount, 82, 4, fill=RGBA(signal))
        # 18–24px 的托盘实寸下，把百分号让位给两位大数字，保证一眼能读清；显式 with_pct 仍尊重调用方。
        digits_pct = (not tight) if with_pct is None else bool(with_pct)
        text_job = (_label(level, digits_pct), 50, 38 if tight else 37,
                    56 if tight else 40, 86 if tight else 92, ink)

    else:  # compact：2×2 小电池格，嵌在同一块曜石底板上
        values = ([level] + list(others or []) + [None] * 4)[:4]
        for i, lv in enumerate(values):
            x = 8.0 + (i % 2) * 45.0
            y = 8.0 + (i // 2) * 45.0
            cells.append((lv, x, y))
            col = _OB_MUTED if lv is None else cell_tone(lv)
            cell_fill = _mix((15, 21, 30), col, 0.105 if lv is not None else 0.045)
            cell_edge = _mix(signal if lv is None else col, (255, 255, 255), 0.06)
            rr(draw, x, y, x + 39.0, y + 39.0, 11.5, fill=RGBA(cell_fill), outline=RGBA(cell_edge),
               width=max(ss, int(round(1.55 * p))))
        for lv, x, y in cells:
            if lv is None:
                continue
            col = cell_tone(lv)
            # 进度槽 + 填充
            track_col = _mix((31, 40, 53), col, 0.18)
            rr(draw, x + 8.5, y + 28.0, x + 30.5, y + 32.6, 2.3, fill=RGBA(track_col))
            amt = _amt(lv)
            if amt > 0:
                rr(draw, x + 8.5, y + 28.0, x + 8.5 + 22.0 * amt, y + 32.6, 2.3, fill=RGBA(col))

    # 超采样形状层缩到最终尺寸（RGBA 预乘缩放，圆角干净）。
    # Lanczos 会在圆角外留下 2–3/255 的负瓣/正瓣残响，清掉极低 alpha，避免浅色底上出现灰点。
    icon = layer.resize((size, size), Image.Resampling.LANCZOS)
    rr_, gg_, bb_, aa_ = icon.split()
    icon = Image.merge("RGBA", (rr_, gg_, bb_, aa_.point(lambda v: 0 if v < 6 else v)))

    # 读数在最终像素上栅格化：字重、指定墨色与抗锯齿都不经过缩放，边缘更利落、色彩不发漂。
    if text_job is not None:
        _ob_text(icon, *text_job)
    elif style == "compact" and not tight:
        for lv, x, y in cells:
            if lv is None:
                continue
            col = cell_tone(lv)
            _ob_text(icon, str(int(lv)), x + 19.5, y + 16.6, 19.5, 32, _mix(_OB_INK, col, 0.10))
    return icon


def render(style: str, level: Optional[int], charging: bool, size: int,
           accent: str = "mint", hide_bg: bool = True,
           others: Optional[Sequence[int]] = None,
           light: Optional[bool] = None,
           with_pct: Optional[bool] = None,
           status_low=None, status_critical=None) -> Image.Image:
    """画一个正方形图标。

    默认 `hide_bg=True`：透明底，只画线条和数字，直接叠在任务栏上；不传状态色时
    输出与 2.0.0 兼容路径一致。`hide_bg=False`：曜石仪表图标。
    传入 `status_low` / `status_critical`（RGB 0–255）时，透明与不透明两条路径
    都按主界面口径着色：>=50 强调色、20–49 偏低色、<20 告急色，充电始终冰蓝。
    """
    style = style if style in STYLE_KEYS else "tile"
    if not hide_bg:
        return _render_opaque(style, level, charging, size, accent if accent in ACCENTS else "mint",
                              others, with_pct, status_low, status_critical)
    acc = ACCENTS.get(accent, ACCENTS["mint"])
    semantic = status_low is not None or status_critical is not None
    is_light = taskbar_light() if light is None else light
    low_src = tuple(status_low or (143, 155, 255))[:3] if semantic else LOW
    crit_src = tuple(status_critical or (255, 92, 158))[:3] if semantic else LOW
    if is_light:                       # 浅色任务栏上把主色调深，否则飘
        acc = _mix(acc, (24, 30, 28), 0.42)
        low = _mix(low_src, (24, 30, 28), 0.32 if semantic else 0.28)
        critical = _mix(crit_src, (24, 30, 28), 0.32 if semantic else 0.28)
    else:
        low = low_src
        critical = crit_src

    if level is None:
        shade = acc
    elif semantic:
        shade = critical if level < 20 else (low if level < 50 else acc)
    else:
        shade = low if level <= 20 else acc
    if charging and level is not None:
        # 充电不只是"颜色跟着电量"——换成统一的天蓝，一眼能看出在充
        shade = CHARGING
    amount = _amt(level)
    track = (255, 255, 255, 64) if not is_light else (0, 0, 0, 58)
    muted = (170, 178, 174) if not is_light else (96, 104, 100)

    ss = 8 if size <= 40 else 4
    S = size * ss
    p = S / 100.0
    bg = (255, 255, 255, 0) if hide_bg else SURFACE + (255,)
    canvas = Image.new("RGBA", (S, S), bg)
    d = ImageDraw.Draw(canvas)
    ink = shade if hide_bg else _contrast(shade, SURFACE)
    tight = size < 30
    label_pct = (not tight) if with_pct is None else bool(with_pct)

    def R(x0, y0, x1, y1, radius, **kw):
        d.rounded_rectangle([x0 * p, y0 * p, x1 * p, y1 * p], radius=radius * p, **kw)

    def bar(x0, y0, x1, y1, radius, horizontal=True):
        R(x0, y0, x1, y1, radius, fill=track)
        if amount > 0:
            if horizontal:
                R(x0, y0, x0 + (x1 - x0) * amount, y1, radius, fill=shade + (255,))
            else:
                R(x0, y1 - (y1 - y0) * amount, x1, y1, radius, fill=shade + (255,))

    def outline(color):
        return color + (255,) if hide_bg else TRACK + (255,)

    def surface():
        return None if hide_bg else SURFACE + (255,)

    if style == "ring":
        R(3, 3, 97, 97, 47, fill=surface(), outline=outline(muted),
          width=max(1, int(round((2.2 if tight else 1.2) * p))))
        box = [9 * p, 9 * p, 91 * p, 91 * p]
        band = max(1, int(round((9 if tight else 3) * p)))
        if amount > 0:
            d.arc(box, start=-90, end=-90 + 360 * amount, fill=shade + (255,), width=band)
        _draw_text(canvas, _label(level, label_pct), 48, 48,
                   30 if tight else 29, 42, ink)

    elif style == "tile":
        R(3, 3, 97, 97, 26, fill=surface(), outline=outline(shade),
          width=max(1, int(round((2.4 if tight else 1.4) * p))))
        _draw_text(canvas, _label(level, label_pct), 48, 40,
                   56 if tight else 37, 84, ink)
        bar(22, 76, 78, 84, 3)

    elif style == "pill":
        R(3, 20, 97, 80, 30, fill=surface(), outline=outline(shade),
          width=max(1, int(round((2.4 if tight else 1.4) * p))))
        bar(9, 34, 21, 66, 5, horizontal=False)
        _draw_text(canvas, _label(level, label_pct), 63, 50,
                   46 if tight else 30, 60, ink)

    elif style == "battery":
        R(3, 21, 87, 79, 13, fill=surface(), outline=outline(shade),
          width=max(1, int(round((2.2 if tight else 1.6) * p))))
        R(90, 40, 97, 60, 4, fill=shade + (255,))
        if amount > 0:
            R(9, 27, 9 + 72 * amount, 73, 7, fill=shade + (110 if hide_bg else 255,))
        _draw_text(canvas, _label(level, label_pct), 45, 50,
                   40 if tight else 32, 58, ink)

    elif style == "digits":
        _draw_text(canvas, _label(level, True if with_pct is None else bool(with_pct)), 48, 36,
                   58 if tight else 40, 92, ink)
        if charging:
            # 充电时把底部进度条换成闪电：位置不变、一眼可辨，也不会挤到数字
            _bolt(d, p, 50, 80, 26 if tight else 20, shade)
        else:
            bar(14, 74, 86, 82, 4)

    else:  # compact：多设备 2×2
        values = ([level] + list(others or []) + [None] * 4)[:4]
        for i, lv in enumerate(values):
            cx = 3 + (i % 2) * 48
            cy = 3 + (i // 2) * 48
            if lv is None:
                cell = muted
            elif semantic:
                cell = critical if lv < 20 else (low if lv < 50 else acc)
            else:
                cell = low if lv <= 20 else acc
            R(cx, cy, cx + 46, cy + 46, 15, fill=surface(), outline=outline(cell),
              width=max(1, int(round((2.2 if tight else 1.2) * p))))
            if lv is not None:
                if not tight:
                    _draw_text(canvas, str(int(lv)), cx + 23, cy + 17, 20, 40,
                               cell + (255,) if hide_bg else _contrast(cell, SURFACE))
                R(cx + 9, cy + 33, cx + 9 + 28 * _amt(lv), cy + 38, 2.5,
                  fill=cell + (255,))

    return canvas.resize((size, size), Image.LANCZOS)


def render_sheet(path: str, sizes: Sequence[int] = (16, 20, 24, 32, 64)) -> None:
    """六种样式在深/浅两种任务栏上的真实尺寸预览（透明底）。"""
    cases = [(100, False), (76, False), (45, False), (12, False), (76, True), (None, False)]
    label_w, cell = 132, 76
    width = label_w + cell * len(cases) + 16
    bands = [("深色任务栏", (32, 32, 34), False), ("浅色任务栏", (243, 243, 245), True)]
    height = 34 + len(STYLE_KEYS) * (5 * 46 + 8) * 1 + 40
    height = 34 + sum(len(bands) * (len(sizes) * 46 + 10) for _ in STYLE_KEYS) + 10
    sheet = Image.new("RGB", (width, height), (28, 28, 30))
    d = ImageDraw.Draw(sheet)
    d.text((10, 8), "图标样式 · 真实尺寸（透明底，叠在深浅两种任务栏上）",
           font=_font(14, cjk=True), fill=(232, 232, 232))
    y = 34
    for key in STYLE_KEYS:
        for bname, bg, light in bands:
            d.rectangle([0, y, width, y + len(sizes) * 46 + 6], fill=bg)
            fg = (40, 44, 42) if light else (210, 210, 210)
            d.text((8, y + 4), "%s · %s" % (STYLE_LABELS[key], bname),
                   font=_font(11, cjk=True), fill=fg)
            for r, size in enumerate(sizes):
                x = label_w
                d.text((label_w - 30, y + 8 + r * 46), "%d" % size,
                       font=_font(10, cjk=True), fill=fg)
                for level, charging in cases:
                    icon = render(key, level, charging, size, "mint", True, None, light)
                    sheet.paste(icon, (x + (cell - size) // 2, y + 6 + r * 46 + (34 - size) // 2), icon)
                    x += cell
            y += len(sizes) * 46 + 8
    sheet.save(path)
    print("已生成预览图：%s" % path)




if __name__ == "__main__":
    import sys
    render_sheet(sys.argv[1] if len(sys.argv) > 1 else "preview_styles.png")
