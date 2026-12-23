# -*- coding: utf-8 -*-
"""离屏渲染任务栏电量小组件的 2.0.2 预览与回归自测（不创建任何窗口）。

用法（只需要 Pillow；不启动 Tk、不导入 razer_tray）：
    py -3 -B dev/diagnostics/render_widget_preview.py           # 生成 docs/screenshots 的 2.0.2 预览
    py -3 -B dev/diagnostics/render_widget_preview.py --check   # 只跑 2.0.2 外观契约自测
    py -3 -B dev/diagnostics/render_widget_preview.py --temp    # 预览写到系统临时目录

2.0.2 契约：
  * signature 曜石仪表：充足档与悬停卡片实时跟随托盘 icon_accent（薄荷/浅蓝/藕紫/杏橙/蜜桃）；
  * auto 跟随电量图标：恢复 2.0.0 原路径，直接 rt.make_icon 当前 icon_style，icon_accent /
    icon_hide_bg 原样生效（透明底与 icon_styles 新曜石不透明底都复用同一绘制）；
  * ring 经典细圆环：固定状态色板，不随强调色变化。

托盘颜色/样式用本脚本里的假 host 注入 ICON_OPTIONS + make_icon 模拟，不触发 razer_tray 导入。
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
import time

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
APP_DIR = os.path.join(ROOT, "app")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import taskbar_widget as tw  # noqa: E402  只导入定义，不实例化 TaskbarWidget
import icon_styles as _ist  # noqa: E402  仅用于假 host 的 make_icon
from PIL import Image, ImageChops, ImageDraw, ImageFilter  # noqa: E402

SHOTS = os.path.join(ROOT, "docs", "screenshots")
VERSION = "2.0.2"
PREVIEW_NAME = "taskbar-widget-%s-preview.png" % VERSION

# 预览里的「任务栏」是纯色条，RGB 渲染结果的透明角与这些底色逐像素相同。
TASKBAR_DARK = (32, 37, 46)
POSTER_BASE = (8, 10, 14)
POSTER_W = 1700


class _PreviewHost:
    """假托盘中转：只实现小组件用到的 ICON_OPTIONS 与 make_icon(level, charging, size)."""
    ICON_OPTIONS = {"style": "digits", "accent": "mint", "hide_bg": True}

    @staticmethod
    def make_icon(level, charging, size=64, light=None, with_pct=None):
        o = _PreviewHost.ICON_OPTIONS
        return _ist.render(o["style"], level, charging, size, o["accent"], o["hide_bg"],
                           None, light, with_pct)


tw._host_module = lambda: _PreviewHost
tw._peek_tray_accent = lambda: str(_PreviewHost.ICON_OPTIONS.get("accent") or "mint").lower()


def _use_tray(style=None, accent=None, hide_bg=None):
    """模拟托盘 apply_icon_options 后的当前选择；_tray_accent 仍走真实实现。"""
    if style is not None:
        _PreviewHost.ICON_OPTIONS["style"] = style
    if accent is not None:
        _PreviewHost.ICON_OPTIONS["accent"] = accent
    if hide_bg is not None:
        _PreviewHost.ICON_OPTIONS["hide_bg"] = bool(hide_bg)


def _tracked(draw, x, y, text, font, fill, tracking=1.6):
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += font.getlength(ch) + tracking
    return x


def _tracked_width(text, font, tracking=1.6):
    return sum(font.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def _poster_background(w, h):
    base = Image.new("RGB", (w, h), POSTER_BASE)
    glows = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glows)
    gd.ellipse([-260, -390, 820, 450], fill=(68, 214, 44, 34))
    gd.ellipse([980, -430, 2010, 390], fill=(110, 148, 190, 34))
    gd.ellipse([-180, 60, 470, 370], fill=(96, 239, 156, 12))
    glows = glows.filter(ImageFilter.GaussianBlur(120))
    fade = Image.new("L", (1, h))
    fp = fade.load()
    for y in range(h):
        fp[0, y] = int(round(255 * max(0.0, min(1.0, (560.0 - y) / 240.0))))
    glows.putalpha(ImageChops.multiply(glows.getchannel("A"), fade.resize((w, h), Image.Resampling.BILINEAR)))
    return Image.alpha_composite(base.convert("RGBA"), glows).convert("RGB")


def _strip_layer(w, h, fill, radius=16, dark=True):
    """圆角任务栏条：纯色底 + 受光顶缘；组件渲染时的 bg 与 fill 完全相同。"""
    ss = 4
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * ss, fill=255)
    layer = Image.new("RGBA", (W, H), tuple(fill) + (255,))
    layer.putalpha(mask)
    top, bottom, col = (54, 16, (214, 226, 242)) if dark else (44, 10, (24, 30, 38))
    rim_a = Image.new("L", (W, H), 0)
    ImageDraw.Draw(rim_a).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * ss, outline=255, width=ss)
    ramp = Image.new("L", (1, H))
    rp = ramp.load()
    for y in range(H):
        rp[0, y] = int(round(top + (bottom - top) * (y / float(max(1, H - 1)))))
    rim = Image.new("RGBA", (W, H), col + (0,))
    rim.putalpha(ImageChops.multiply(rim_a, ramp.resize((W, H), Image.Resampling.BILINEAR)))
    layer = Image.alpha_composite(layer, rim)
    return layer.resize((w, h), Image.Resampling.LANCZOS)


def _tag(canvas, x, y, text, font, fg, bg, outline=None, padx=13, h=28, tracking=1.25):
    ss = 4
    tw_ = int(math.ceil(_tracked_width(text, font, tracking)))
    w = tw_ + padx * 2
    W, H = w * ss, h * ss
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle([0, 0, W - 1, H - 1], radius=H / 2.0,
                                            fill=tuple(bg), outline=tuple(outline) if outline else None,
                                            width=ss if outline else 0)
    layer = layer.resize((w, h), Image.Resampling.LANCZOS)
    canvas.paste(layer, (x, y), layer)
    bb = font.getbbox(text)
    ty = int(round(y + (h - (bb[3] - bb[1])) / 2.0 - bb[1]))
    _tracked(ImageDraw.Draw(canvas), x + padx, ty, text, font, tuple(fg), tracking)
    return w


ACCENTS = [
    ("mint", "薄荷", "mint", "#A6F5BF"),
    ("blue", "浅蓝", "blue", "#7BC9D3"),
    ("purple", "藕紫", "purple", "#CDB0DD"),
    ("orange", "杏橙", "orange", "#F1B77E"),
    ("pink", "蜜桃", "pink", "#FF9C9C"),
]
STYLE_ORDER = ["ring", "tile", "pill", "battery", "digits", "compact"]
TOOLTIP_NAME = "Razer 炼狱蝰蛇 V4 专业版"
TOOLTIP_EST = "预计可用：约 22 天 7 小时"
TOOLTIP_WHEN = "数据 16:40 · 放电中"


def render_poster():
    w, h = POSTER_W, 1372
    poster = _poster_background(w, h)
    draw = ImageDraw.Draw(poster)

    f_kick = tw._display_font(16, "Semibold Display")
    f_title = tw._cjk_font(54, "bold")
    f_sub = tw._cjk_font(20, "regular")
    f_sec = tw._cjk_font(30, "bold")
    f_note = tw._cjk_font(16, "regular")
    f_cap = tw._cjk_font(15, "regular")
    f_col = tw._cjk_font(16, "bold")
    f_row = tw._cjk_font(17, "bold")
    f_mono = tw._display_font(13, "Semibold Display")
    f_foot = tw._cjk_font(15, "regular")
    mint_soft, volt = (154, 243, 184), (104, 230, 150)
    text1, text2, text3 = (244, 247, 250), (166, 176, 188), (125, 139, 154)

    # ---------------- header ----------------
    draw.ellipse([80, 67, 88, 75], fill=volt)
    _tracked(draw, 100, 62, "RAZERBATTERY TRAY 2.0.2     /     APPEARANCE HOTFIX", f_kick, mint_soft, 2.0)
    draw.text((78, 90), "所见即所选", font=f_title, fill=text1)
    draw.text((80, 168), "2.0.2 外观热修：曜石仪表实时换色   ·   跟随电量图标恢复原样   ·   细圆环经典不变", font=f_sub, fill=(152, 166, 182))
    badge = "2.0.2   ·   APPEARANCE FIX"
    bw = int(math.ceil(_tracked_width(badge, f_kick, 1.5))) + 28
    bx = 1620 - bw
    draw.ellipse([bx - 22, 106, bx - 12, 116], fill=volt)
    _tag(poster, bx, 95, badge, f_kick, mint_soft, (15, 31, 25, 255), (61, 113, 84, 255), padx=14, h=32, tracking=1.5)
    draw = ImageDraw.Draw(poster)

    # ---------------- 1) signature: five real accent renders ----------------
    y = 234
    draw.ellipse([80, y + 7, 87, y + 14], fill=volt)
    _tracked(draw, 99, y - 1, "SIGNATURE   /   OBSIDIAN INSTRUMENT   /   125% DPI", f_kick, mint_soft, 1.8)
    draw.text((80, y + 26), "强调色实时跟随", font=f_sec, fill=text1)
    _draw_note = "切换薄荷 / 浅蓝 / 藕紫 / 杏橙 / 蜜桃，充足档立即换色；偏低琥珀、告急珊瑚红、充电冰蓝仍按状态固定"
    draw.text((80 + draw.textlength("强调色实时跟随", font=f_sec) + 22, y + 36), _draw_note, font=f_note, fill=text3)
    strip_y, strip_x, strip_w, strip_h = y + 86, 80, 1540, 60
    strip = _strip_layer(strip_w, strip_h, TASKBAR_DARK)
    poster.paste(strip, (strip_x, strip_y), strip)
    sig_items, sig_cols = [], []
    for _key, cn, _en, hx in ACCENTS:
        _use_tray(accent=_key)
        img, iw, ih = tw.render_capsule(61, False, 1.25, icon_style="signature", bg=TASKBAR_DARK)
        sig_items.append((img, iw, ih))
        sig_cols.append((cn, hx, _ist.ACCENTS[_key]))
    gap = 54
    total = sum(it[1] for it in sig_items) + gap * (len(sig_items) - 1)
    sx = strip_x + (strip_w - total) // 2
    draw = ImageDraw.Draw(poster)
    for (img, iw, ih), (cn, hx, col) in zip(sig_items, sig_cols):
        poster.paste(img, (sx, strip_y + (strip_h - ih) // 2))
        label = "%s  %s  %s" % (cn, "·", hx)
        cw = draw.textlength(label, font=f_cap)
        draw.text((int(round(sx + iw / 2.0 - cw / 2.0)), strip_y + strip_h + 12), label, font=f_cap, fill=col)
        sx += iw + gap

    # ---------------- 2) auto: real tray icon follows style / hide_bg ----------------
    y2 = 466
    draw.ellipse([80, y2 + 7, 87, y2 + 14], fill=volt)
    _tracked(draw, 99, y2 - 1, "AUTO   /   FOLLOW BATTERY ICON   /   125% DPI", f_kick, mint_soft, 1.8)
    draw.text((80, y2 + 26), "选中哪个电量图标，就显示哪个", font=f_sec, fill=text1)
    auto_note = "直接复用托盘 rt.make_icon：icon_style / icon_accent / icon_hide_bg 全部原样生效"
    draw.text((80 + draw.textlength("选中哪个电量图标，就显示哪个", font=f_sec) + 22, y2 + 36), auto_note, font=f_note, fill=text3)
    panel_x, panel_y, panel_w, panel_h = 80, y2 + 128, 1540, 132
    panel = _strip_layer(panel_w, panel_h, TASKBAR_DARK, radius=20)
    poster.paste(panel, (panel_x, panel_y), panel)
    draw = ImageDraw.Draw(poster)
    grid_x0, step, cap_w = 450, 190, 75
    row_tops = [panel_y + 14, panel_y + 72]
    centers = [grid_x0 + i * step + cap_w / 2.0 for i in range(len(STYLE_ORDER))]
    for i, style in enumerate(STYLE_ORDER):
        header = "%s · %s" % (_ist.STYLE_LABELS[style], style)
        cw = draw.textlength(header, font=f_col)
        draw.text((int(round(centers[i] - cw / 2.0)), panel_y - 31), header, font=f_col, fill=(184, 197, 212))
    for top, label, sub, on in [(row_tops[0], "透明底  ON", "icon_hide_bg = True", True),
                                 (row_tops[1], "透明底  OFF", "icon_hide_bg = False", False)]:
        draw.text((112, top + 3), label, font=f_row, fill=mint_soft if on else (234, 240, 248))
        _tracked(draw, 112, top + 29, sub, f_mono, (134, 150, 168), 0.9)
        for i, style in enumerate(STYLE_ORDER):
            _use_tray(style=style, accent="mint", hide_bg=on)
            img, iw, ih = tw.render_capsule(86, False, 1.25, icon_style="auto", bg=TASKBAR_DARK)
            poster.paste(img, (grid_x0 + i * step, top + (48 - ih) // 2))
    draw = ImageDraw.Draw(poster)
    draw.text((80, panel_y + panel_h + 15),
              "透明底关闭时由 icon_styles 现场绘制曜石不透明图标：六种造型沿用同一套清晰读数，圆角、对比度与状态色都自动带进 auto。",
              font=f_note, fill=(143, 158, 175))

    # ---------------- 2b) auto also honors icon_accent ----------------
    y3 = 796
    draw.ellipse([80, y3 + 8, 87, y3 + 15], fill=volt)
    draw.text((99, y3 - 2), "跟随电量图标 · 强调色同样即时生效", font=f_row, fill=mint_soft)
    draw.text((470, y3), "任选 icon_style，托盘色板里的薄荷 / 浅蓝 / 藕紫 / 杏橙 / 蜜桃都会作用到 auto 图标上（此处以轻量数字为例）", font=f_note, fill=text3)
    auto_items = []
    for key, cn, _en, hx in ACCENTS:
        _use_tray(style="digits", accent=key, hide_bg=True)
        img, iw, ih = tw.render_capsule(86, False, 1.25, icon_style="auto", bg=TASKBAR_DARK)
        auto_items.append((img, iw, ih, cn, _ist.ACCENTS[key]))
    # 小型独立任务栏条，底色与渲染时相同
    abg_w, abg_h, abg_x, abg_y = 730, 60, 485, y3 + 31
    abg = _strip_layer(abg_w, abg_h, TASKBAR_DARK)
    poster.paste(abg, (abg_x, abg_y), abg)
    total = sum(it[1] for it in auto_items) + 52 * (len(auto_items) - 1)
    ax = abg_x + (abg_w - total) // 2
    draw = ImageDraw.Draw(poster)
    for img, iw, ih, cn, col in auto_items:
        poster.paste(img, (ax, abg_y + (abg_h - ih) // 2))
        cw = draw.textlength(cn, font=f_cap)
        draw.text((int(round(ax + iw / 2.0 - cw / 2.0)), abg_y + abg_h + 9), cn, font=f_cap, fill=col)
        ax += iw + 52

    # ---------------- 3) tooltip follows signature accent ----------------
    y4 = 966
    draw.ellipse([80, y4 + 7, 87, y4 + 14], fill=volt)
    _tracked(draw, 99, y4 - 1, "TOOLTIP   /   SIGNATURE   ·   125% DPI", f_kick, mint_soft, 1.8)
    draw.text((80, y4 + 26), "悬停卡片，也跟着换色", font=f_sec, fill=text1)
    tn = "细体读数、% 号、状态 LED 徽标、分隔线与左下氛围光取同一枚 icon_accent；切换后无需重启"
    draw.text((80 + draw.textlength("悬停卡片，也跟着换色", font=f_sec) + 22, y4 + 36), tn, font=f_note, fill=text3)
    tip_y = y4 + 88
    tips = []
    for key, cn, _en, hx in ACCENTS:
        _use_tray(accent=key)
        img, iw, ih = tw.render_tooltip(TOOLTIP_NAME, 61, False, TOOLTIP_EST, TOOLTIP_WHEN, 1.25, bg=POSTER_BASE)
        tips.append((img, iw, ih, cn, _ist.ACCENTS[key]))
    total = sum(t[1] for t in tips)
    gap_t = (1540 - total) // (len(tips) - 1)
    tx = 80 + (1540 - (total + gap_t * (len(tips) - 1))) // 2
    draw = ImageDraw.Draw(poster)
    for img, iw, ih, cn, col in tips:
        poster.paste(img, (tx, tip_y))
        cw = draw.textlength(cn, font=f_cap)
        draw.text((int(round(tx + iw / 2.0 - cw / 2.0)), tip_y + ih + 12), cn, font=f_cap, fill=col)
        tx += iw + gap_t

    # ---------------- footer ----------------
    foot_y = h - 68
    gradient = Image.new("RGBA", (1540, 1), (0, 0, 0, 0))
    gp = gradient.load()
    for x in range(1540):
        gp[x, 0] = (174, 196, 210, int(round(34 - 19 * (x / 1539.0))))
    strip_foot = Image.alpha_composite(poster.crop((80, foot_y, 1620, foot_y + 1)).convert("RGBA"), gradient).convert("RGB")
    poster.paste(strip_foot, (80, foot_y))
    draw = ImageDraw.Draw(poster)
    fy = foot_y + 19
    x = 80
    for key, desc, colr in [("signature", "曜石仪表（默认）· 薄荷/浅蓝/藕紫/杏橙/蜜桃实时跟随", mint_soft),
                            ("auto", "跟随电量图标 · 恢复 2.0.0 托盘样式", (136, 210, 224)),
                            ("ring", "细圆环 · 经典固定色板", (160, 171, 186))]:
        _tag(poster, x, fy - 2, key, f_kick, colr, (17, 22, 29, 255), (48, 59, 73, 255), padx=11, h=26, tracking=0.8)
        kw = int(math.ceil(_tracked_width(key, f_kick, 0.8))) + 22
        draw = ImageDraw.Draw(poster)
        draw.text((x + kw + 9, fy + 1), desc, font=f_foot, fill=(131, 146, 162))
        x += kw + 9 + int(draw.textlength(desc, font=f_foot)) + 28
    right = "2.0.2  ·  Python / Pillow offscreen preview"
    rw = draw.textlength(right, font=f_foot)
    draw.text((int(1620 - rw), fy + 1), right, font=f_foot, fill=(104, 119, 135))
    return poster


# ---------------------------------------------------------------------------
# 非 GUI 自测：2.0.2 外观契约
# ---------------------------------------------------------------------------

def self_check(verbose=True):
    t0 = time.perf_counter()
    checks = 0
    bg = TASKBAR_DARK
    assert tw.WIDGET_ICON_STYLE == "signature"
    assert dict(tw.WIDGET_STYLES) == {"signature": "曜石仪表", "auto": "跟随电量图标", "ring": "细圆环（经典）"}
    checks += 2
    accents = [row[0] for row in ACCENTS]

    # 1) signature：五种 accent 实际换色，字节两两不同，且各自包含准确的强调色像素与色相
    sig = {}
    for acc in accents:
        _use_tray(style="digits", accent=acc, hide_bg=True)
        assert tw._tray_accent() == acc
        im, w, h = tw.render_capsule(61, False, 1.25, icon_style="signature", bg=bg)
        assert im.mode == "RGB" and im.size == (w, h) == (113, 45)
        colors = {px: n for n, px in im.getcolors(maxcolors=1 << 20)}
        seed = _ist.ACCENTS[acc]
        assert colors.get(seed, 0) > 5
        r, g, b = seed
        if acc == "mint": assert g > r and g > b
        elif acc == "blue": assert b > g > r
        elif acc == "purple": assert b > r > g
        elif acc == "orange": assert r > g > b
        elif acc == "pink": assert r > g and r > b
        hv = tw.render_capsule(61, False, 1.25, hover=True, icon_style="signature", bg=bg)[0]
        assert hv.tobytes() != im.tobytes()
        sig[acc] = im.tobytes()
        checks += 4
    assert len(set(sig.values())) == 5
    checks += 1
    # 默认 mint：缺失/未知 accent 都回到 mint，字节与显式 mint 一致
    ref = sig["mint"]
    _use_tray(accent=None)
    _PreviewHost.ICON_OPTIONS.pop("accent", None)
    assert tw._tray_accent() == "mint"
    assert tw.render_capsule(61, False, 1.25, icon_style="signature", bg=bg)[0].tobytes() == ref
    _use_tray(accent="not-a-real-accent")
    assert tw.render_capsule(61, False, 1.25, icon_style="signature", bg=bg)[0].tobytes() == ref
    checks += 2
    # 低电琥珀 / 告急红 / 充电冰蓝按状态固定，不被 accent 改写
    for lv, ch in [(39, False), (15, False), (61, True)]:
        outs = set()
        for acc in accents:
            _use_tray(accent=acc)
            outs.add(tw.render_capsule(lv, ch, 1.25, icon_style="signature", bg=bg)[0].tobytes())
        assert len(outs) == 1
        checks += 1

    # 1b) tooltip：signature 与 auto 动态取 icon_accent；ring 固定 mint
    tips = {}
    for acc in accents:
        _use_tray(accent=acc)
        assert tw._tooltip_accent("signature") == acc and tw._tooltip_accent("auto") == acc
        im, w, h = tw.render_tooltip(TOOLTIP_NAME, 61, False, TOOLTIP_EST, TOOLTIP_WHEN, 1.25, accent=acc, bg=POSTER_BASE)
        assert (w, h) == (290, 150)
        seed = _ist.ACCENTS[acc]
        colors = {px: n for n, px in im.getcolors(maxcolors=1 << 20)}
        near = sum(n for px, n in colors.items() if sum((px[i] - seed[i]) ** 2 for i in range(3)) <= 18 * 18)
        assert near > 8
        tips[acc] = im.tobytes()
        checks += 4
    assert len(set(tips.values())) == 5
    _use_tray(accent="blue")
    assert tw._tooltip_accent("ring") == "mint"
    assert tw.render_tooltip(TOOLTIP_NAME, 61, False, TOOLTIP_EST, TOOLTIP_WHEN, 1.25, bg=POSTER_BASE)[0].tobytes() == tips["blue"]
    checks += 3

    # 2) auto：逐字节等于 2.0.0 原路径（make_icon 当前选项 -> RGBA -> alpha paste on hover/bg）
    def expected_auto(level, charging, scale, bg_, hover=False):
        h_ = int(round(tw.CAPSULE_H * scale)); pad = int(round(tw.PAD * scale))
        icon_w = int(round(tw.CAPSULE_H * 0.98 * scale))
        w_ = pad * 2 + icon_w + int(round(3 * scale))
        im = Image.new("RGB", (w_, h_), bg_); d = ImageDraw.Draw(im, "RGBA")
        if hover:
            d.rounded_rectangle([0, 0, w_ - 1, h_ - 1], radius=h_ // 2, fill=tw.HOVER_BG, outline=(255, 255, 255, 40), width=1)
        ic = _PreviewHost.make_icon(level, charging, icon_w, with_pct=True).convert("RGBA")
        im.paste(ic, (pad, (h_ - ic.height) // 2), ic)
        return im
    cases = [(86, False), (72, False), (61, True), (15, False), (7, False), (None, False), (0, False), (100, False)]
    for style in STYLE_ORDER:
        for hide in (True, False):
            for acc in accents:
                _use_tray(style=style, accent=acc, hide_bg=hide)
                for lv, ch in cases:
                    got, gw, gh = tw.render_capsule(lv, ch, 1.25, icon_style="auto", bg=bg)
                    exp = expected_auto(lv, ch, 1.25, bg)
                    assert got.mode == "RGB" and (gw, gh) == (75, 48) == (exp.width, exp.height)
                    assert got.tobytes() == exp.tobytes(), (style, hide, acc, lv, ch)
                    checks += 1
                hv = tw.render_capsule(72, False, 1.25, hover=True, icon_style="auto", bg=bg)[0]
                assert hv.tobytes() == expected_auto(72, False, 1.25, bg, True).tobytes()
                checks += 1
    # auto：选中样式/强调色/透明底任一变化，实际胶囊都不同
    _use_tray(accent="mint", hide_bg=True)
    by_style = set()
    for style in STYLE_ORDER:
        _use_tray(style=style)
        by_style.add(tw.render_capsule(86, False, 1.25, icon_style="auto", bg=bg)[0].tobytes())
    assert len(by_style) == 6
    checks += 1
    _use_tray(style="digits", hide_bg=True)
    by_acc = set()
    for acc in accents:
        _use_tray(accent=acc)
        by_acc.add(tw.render_capsule(86, False, 1.25, icon_style="auto", bg=bg)[0].tobytes())
    assert len(by_acc) == 5
    checks += 1
    _use_tray(style="tile", accent="mint")
    opaque = {}
    for hide in (True, False):
        _use_tray(hide_bg=hide)
        opaque[hide] = tw.render_capsule(86, False, 1.25, icon_style="auto", bg=bg)[0]
    assert opaque[True].tobytes() != opaque[False].tobytes()
    # opaque auto on light taskbar still carries graphite tile + blue accent (2.0.1 icon_styles improvement)
    _use_tray(style="digits", accent="blue", hide_bg=False)
    light, _, _ = tw.render_capsule(86, False, 1.25, icon_style="auto", bg=(243, 243, 245))
    colors = light.getcolors(maxcolors=1 << 20)
    dark_px = sum(n for n, c in colors if max(c) < 80)
    blue_px = sum(n for n, c in colors if c[2] > c[0] + 25 and c[1] > c[0] + 20)
    assert dark_px > 300 and blue_px > 20
    checks += 2
    # 非 ring/signature 的旧值/未知值别名 auto
    _use_tray(style="battery", accent="pink", hide_bg=False)
    ref_auto = tw.render_capsule(61, False, 1.25, icon_style="auto", bg=bg)[0].tobytes()
    for val in ("tray", "battery", "follow", "classic", "unknown-value"):
        assert tw.render_capsule(61, False, 1.25, icon_style=val, bg=bg)[0].tobytes() == ref_auto
        checks += 1
    assert tw.render_capsule(61, False, 1.25, width=160, icon_style="auto", bg=bg)[1:] == (160, 48)
    checks += 1

    # 3) ring：各 accent / 透明底开关下都逐字节相同，走旧固定色板
    ring_ref = {}
    for lv, ch in [(86, False), (61, False), (39, False), (15, False), (7, False), (61, True), (None, False)]:
        _use_tray(style="tile", accent="mint", hide_bg=False)
        base, rw, rh = tw.render_capsule(lv, ch, 1.25, icon_style="ring", bg=bg)
        assert base.mode == "RGB" and base.size == (rw, rh) and rh == 48
        ring_ref[(lv, ch)] = base.tobytes()
        for acc in accents + ["unknown"]:
            _use_tray(accent=acc, hide_bg=(acc == "pink"))
            im, w_, h_ = tw.render_capsule(lv, ch, 1.25, icon_style="ring", bg=bg)
            assert (w_, h_) == (rw, rh) and im.tobytes() == ring_ref[(lv, ch)]
            checks += 1
        hv = tw.render_capsule(lv, ch, 1.25, hover=True, icon_style="ring", bg=bg)
        assert hv[1:] == (rw, rh)
        checks += 1
    _use_tray(accent="mint", hide_bg=True)
    ring61 = tw.render_capsule(61, False, 1.25, icon_style="ring", bg=bg)[0]
    ring_pixels = {px for _, px in ring61.getcolors(maxcolors=1 << 20)}
    assert tw.level_color(61, False) in ring_pixels
    checks += 1

    # 4) DPI 形状字节：signature 随 accent 改变；auto 始终沿用旧尺寸；ring 旧尺寸
    for sc in (1.0, 1.25, 1.5, 2.0):
        _use_tray(style="digits", accent="mint", hide_bg=True)
        a = tw.render_capsule(61, False, sc, icon_style="auto", bg=bg)
        _use_tray(hide_bg=False)
        b = tw.render_capsule(61, False, sc, icon_style="auto", bg=bg)
        _use_tray(accent="blue")
        s = tw.render_capsule(61, False, sc, icon_style="signature", bg=bg)
        r = tw.render_capsule(61, False, sc, icon_style="ring", bg=bg)
        assert a[0].size == (a[1], a[2]) and b[0].size == (b[1], b[2]) and r[0].size == (r[1], r[2])
        assert s[2] == int(round(36.0 * sc))
        assert a[1:3] == b[1:3]
        checks += 4
    assert "razer_tray" not in sys.modules
    if verbose:
        print("[self-check 2.0.2] %d assertions passed in %.0f ms (razer_tray never imported)" % (checks, (time.perf_counter() - t0) * 1000))
        for sc in (1.0, 1.25, 1.5, 2.0):
            _use_tray(style="digits", accent="mint", hide_bg=True)
            a = tw.render_capsule(61, False, sc, icon_style="auto", bg=bg)
            _use_tray(accent="mint")
            s = tw.render_capsule(61, False, sc, icon_style="signature", bg=bg)
            r = tw.render_capsule(61, False, sc, icon_style="ring", bg=bg)
            print("  DPI %4d%%: signature %dx%d | auto-follow %dx%d | ring %dx%d" % (int(sc * 100), s[1], s[2], a[1], a[2], r[1], r[2]))
    return checks


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--check" in argv:
        self_check(verbose=True)
        return 0
    out_dir = tempfile.gettempdir() if "--temp" in argv else SHOTS
    os.makedirs(out_dir, exist_ok=True)
    self_check(verbose=True)
    t0 = time.perf_counter()
    poster = render_poster()
    path = os.path.join(out_dir, PREVIEW_NAME)
    poster.save(path, optimize=True)
    print("poster: %s (%dx%d), %.2fs, offscreen Pillow only; no Tk window created" % (path, poster.width, poster.height, time.perf_counter() - t0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
