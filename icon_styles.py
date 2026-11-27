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
"""

from __future__ import annotations

import os
from typing import Optional, Sequence

from PIL import Image, ImageDraw, ImageFont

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


def render(style: str, level: Optional[int], charging: bool, size: int,
           accent: str = "mint", hide_bg: bool = True,
           others: Optional[Sequence[int]] = None,
           light: Optional[bool] = None,
           with_pct: Optional[bool] = None) -> Image.Image:
    """画一个正方形图标。默认透明底——只画线条和数字，直接叠在任务栏上。"""
    style = style if style in STYLE_KEYS else "tile"
    acc = ACCENTS.get(accent, ACCENTS["mint"])
    is_light = taskbar_light() if light is None else light
    if is_light:                       # 浅色任务栏上把主色调深，否则飘
        acc = _mix(acc, (24, 30, 28), 0.42)
        low = _mix(LOW, (24, 30, 28), 0.28)
    else:
        low = LOW

    shade = acc if level is None else (MUTED if False else (low if level <= 20 else acc))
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
            cell = muted if lv is None else (low if lv <= 20 else acc)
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
