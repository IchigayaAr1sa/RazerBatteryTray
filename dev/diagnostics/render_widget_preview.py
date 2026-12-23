# -*- coding: utf-8 -*-
"""离屏渲染任务栏电量小组件 / 悬停卡片的预览与自测（不创建任何窗口）。

用法（只需要 Pillow，不启动 Tk、不导入 razer_tray）：
    py -3 dev/diagnostics/render_widget_preview.py            # 生成 docs/screenshots 下的预览
    py -3 dev/diagnostics/render_widget_preview.py --check    # 只做渲染矩阵与像素不变量自测
    py -3 dev/diagnostics/render_widget_preview.py --temp     # 预览写到系统临时目录

托盘配色在本脚本里用 lambda 模拟，因此 import taskbar_widget 后不会触发对 razer_tray 的导入。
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

import taskbar_widget as tw  # noqa: E402  (只导入定义，不实例化 TaskbarWidget)
from PIL import Image, ImageChops, ImageDraw, ImageFilter  # noqa: E402

SHOTS = os.path.join(ROOT, "docs", "screenshots")
VERSION = "2.0.1"

# 预览里的「任务栏」都取单一底色，这样 RGB 渲染结果的透明角像素能和底色逐像素相同。
TASKBAR_DARK = (32, 37, 46)
TASKBAR_DEEP = (25, 30, 39)
TASKBAR_LIGHT = (243, 243, 245)
TASKBAR_ACRYLIC = (46, 50, 59)
POSTER_BASE = (8, 10, 14)
POSTER_W = 1600


def _use_accent(name):
    """模拟 razer_tray.ICON_OPTIONS['accent']，不加载托盘模块。"""
    tw._tray_accent = lambda: name
    tw._peek_tray_accent = lambda: name


def _rgb_text(draw, xy, text, font, fill):
    draw.text(xy, text, font=font, fill=fill)


def _tracked(draw, x, y, text, font, fill, tracking=1.6):
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += font.getlength(ch) + tracking
    return x


def _tracked_width(text, font, tracking=1.6):
    return sum(font.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


# ---------------------------------------------------------------------------
# 海报底板 / 圆角元件
# ---------------------------------------------------------------------------

def _poster_background(w, h):
    base = Image.new("RGB", (w, h), POSTER_BASE)
    glows = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glows)
    gd.ellipse([-260, -390, 760, 430], fill=(68, 214, 44, 34))
    gd.ellipse([920, -430, 1920, 380], fill=(110, 148, 190, 34))
    gd.ellipse([-180, 60, 430, 360], fill=(96, 239, 156, 12))
    glows = glows.filter(ImageFilter.GaussianBlur(120))
    fade = Image.new("L", (1, h))
    fp = fade.load()
    for y in range(h):
        t = max(0.0, min(1.0, (560.0 - y) / 240.0))
        fp[0, y] = int(round(255 * t))
    glows.putalpha(ImageChops.multiply(glows.getchannel("A"), fade.resize((w, h), Image.Resampling.BILINEAR)))
    return Image.alpha_composite(base.convert("RGBA"), glows).convert("RGB")


def _strip_layer(w, h, fill, radius=16, dark=True):
    """圆角任务栏条：纯色底 + 受光顶缘，与真实组件渲染时的 bg 完全一致。"""
    ss = 4
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * ss, fill=255)
    layer = Image.new("RGBA", (W, H), tuple(fill) + (255,))
    layer.putalpha(mask)
    if dark:
        top, bottom, col = 54, 16, (214, 226, 242)
    else:
        top, bottom, col = 44, 10, (24, 30, 38)
    rim_a = Image.new("L", (W, H), 0)
    ImageDraw.Draw(rim_a).rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * ss,
                                            outline=255, width=ss)
    ramp = Image.new("L", (1, H))
    rp = ramp.load()
    for y in range(H):
        rp[0, y] = int(round(top + (bottom - top) * (y / float(max(1, H - 1)))))
    rim_alpha = ImageChops.multiply(rim_a, ramp.resize((W, H), Image.Resampling.BILINEAR))
    rim = Image.new("RGBA", (W, H), col + (0,))
    rim.putalpha(rim_alpha)
    layer = Image.alpha_composite(layer, rim)
    return layer.resize((w, h), Image.Resampling.LANCZOS)


def _tag(canvas, x, y, text, font, fg, bg, outline=None, padx=13, h=28, tracking=1.25):
    """小型圆角标签；返回外框宽度。"""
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


# ---------------------------------------------------------------------------
# 旧版 2.0.0 真实配置（auto + digits + mint）的离屏复刻，仅用于 before 对照
# ---------------------------------------------------------------------------

def _render_before_auto_digits(level, charging, scale, bg):
    import icon_styles
    pad = int(round(tw.PAD * scale))
    h = int(round(tw.CAPSULE_H * scale))
    icon_w = int(round(tw.CAPSULE_H * 0.98 * scale))
    w = pad * 2 + icon_w + int(round(3 * scale))
    img = Image.new("RGB", (w, h), bg)
    icon = icon_styles.render("digits", level, charging, icon_w, "mint", True, with_pct=True).convert("RGBA")
    img.paste(icon, (pad, (h - icon.height) // 2), icon)
    return img, w, h


def _render_before_tooltip(name, level, charging, estimate_text, when_text, scale, bg):
    """2.0.0 render_tooltip 的原样复刻（只给对照图用）。"""
    pad_x = int(round(12 * scale))
    pad_y = int(round(9 * scale))
    title_font = tw._font(int(round(tw.TIP_TITLE * scale)))
    big_font = tw._font(int(round(tw.TIP_BIG * scale)))
    small_font = tw._font(int(round(tw.TIP_SMALL * scale)))
    title = (name or "鼠标")[:26]
    pct = "--%" if level is None else "%d%%" % int(level)
    status = "充电中" if charging else ("放电中" if level is not None else "等待读数")
    lines = [ln for ln in [estimate_text, when_text] if ln]
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    title_w = probe.textbbox((0, 0), title, font=title_font)[2]
    pct_w = probe.textbbox((0, 0), pct, font=big_font)[2]
    line_ws = [probe.textbbox((0, 0), ln, font=small_font)[2] for ln in lines]
    w = max(title_w, pct_w + int(round(70 * scale)), max(line_ws) if line_ws else 0) + pad_x * 2
    w = max(int(round(170 * scale)), min(int(round(300 * scale)), w))
    h = pad_y * 2 + int(round(16 * scale)) + int(round(28 * scale)) + int(round(16 * scale)) * len(lines)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=int(round(10 * scale)), fill=tw.CARD_BG)
    y = pad_y
    draw.text((pad_x, y), title, font=title_font, fill=(232, 230, 240, 255))
    y += int(round(17 * scale))
    draw.text((pad_x, y - int(round(2 * scale))), pct, font=big_font,
              fill=(tw.TEXT_DIM if level is None else tw.level_color(level, charging)) + (255,))
    draw.text((pad_x + pct_w + int(round(8 * scale)), y + int(round(8 * scale))),
              status, font=small_font, fill=tw.TEXT_DIM + (255,))
    y += int(round(26 * scale))
    for ln in lines:
        draw.text((pad_x, y), ln, font=small_font, fill=tw.TEXT_DIM + (255,))
        y += int(round(16 * scale))
    return img, w, h


# ---------------------------------------------------------------------------
# 主预览海报
# ---------------------------------------------------------------------------

STATES = [
    (86, False, "86% · 充足"),
    (61, False, "61% · 充足"),
    (39, False, "39% · 偏低"),
    (15, False, "15% · 低电"),
    (7, False, "7% · 低电"),
    (61, True, "61% · 充电中"),
    (None, False, "--% · 未知"),
]
HOVER_CAPTION = "61% · 悬停"
TOOLTIP_NAME = "Razer 炼狱蝰蛇 V4 专业版"
TOOLTIP_CASES = [
    (86, False, "预计可用：约 1 天 18 小时", "数据 16:40 · 放电中"),
    (61, True, "预计充满：约 43 分钟", "数据 16:40 · 充电中"),
    (39, False, "预计可用：约 9 小时 12 分钟", "数据 16:40 · 放电中"),
    (15, False, "预计可用：约 1 小时 12 分钟", "数据 16:40 · 放电中"),
]


def _render_row(scale, states, bg, accent="mint", style="auto"):
    _use_accent(accent)
    items = []
    for level, charging, cap in states:
        img, w, h = tw.render_capsule(level, charging, scale, icon_style=style, bg=bg)
        items.append((img, w, h, cap))
    return items


def _place_row(canvas, items, top, area_x=80, area_w=1440, gap=24, caption_y=None,
               cap_font=None, cap_fill=(136, 150, 165)):
    widths = [it[1] for it in items]
    total = sum(widths) + gap * (len(items) - 1)
    x = area_x + (area_w - total) // 2
    draw = ImageDraw.Draw(canvas)
    centers = []
    for img, w, h, cap in items:
        canvas.paste(img, (x, top))
        centers.append(x + w / 2.0)
        x += w + gap
    if caption_y is not None and cap_font is not None:
        for (img, w, h, cap), cx in zip(items, centers):
            cw = draw.textlength(cap, font=cap_font)
            draw.text((int(round(cx - cw / 2.0)), caption_y), cap, font=cap_font, fill=cap_fill)
    return total, centers


def render_poster():
    scale = 1.25
    w, h = POSTER_W, 1184
    poster = _poster_background(w, h)
    draw = ImageDraw.Draw(poster)

    f_kick = tw._display_font(16, "Semibold Display")
    f_title = tw._cjk_font(56, "bold")
    f_title_en = tw._display_font(31, "Semibold Display")
    f_sub = tw._cjk_font(20, "regular")
    f_tag = tw._display_font(15, "Semibold Display")
    f_label = tw._cjk_font(17, "regular")
    f_label_b = tw._cjk_font(17, "bold")
    f_cap = tw._cjk_font(15, "regular")
    f_sec = tw._cjk_font(29, "bold")
    f_note = tw._cjk_font(16, "regular")
    f_foot = tw._cjk_font(15, "regular")

    mint_soft = (154, 243, 184)
    volt = (104, 230, 150)
    text1 = (244, 247, 250)
    text2 = (166, 176, 188)
    text3 = (125, 139, 154)

    # ---- header ----
    draw.ellipse([80, 67, 88, 75], fill=volt)
    _tracked(draw, 100, 62, "RAZERBATTERY TRAY  2.0.1     /     TASKBAR INSTRUMENT", f_kick, mint_soft, 2.0)
    _rgb_text(draw, (78, 93), "曜石仪表", f_title, text1)
    title_w = draw.textlength("曜石仪表", font=f_title)
    dot_x = 80 + title_w + 31
    draw.ellipse([dot_x, 133, dot_x + 7, 140], fill=volt)
    _rgb_text(draw, (dot_x + 24, 108), "Obsidian Instrument", f_title_en, (149, 164, 180))
    _rgb_text(draw, (80, 174), "任务栏电量小组件与悬停卡片   ·   深浅任务栏 / 亚克力实测底色   ·   125% 与 200% DPI 原生渲染",
              f_sub, (144, 158, 174))

    # 右上角样式徽标，与产品内的薄荷强调色呼应
    badge = "NEW DEFAULT   ·   signature"
    bw_ = int(math.ceil(_tracked_width(badge, f_tag, 1.3))) + 26
    # 向右对齐；小 LED 画在标签外左侧
    bx = 1520 - bw_
    draw.ellipse([bx - 22, 106, bx - 12, 116], fill=volt)
    _tag(poster, bx, 95, badge, f_tag, mint_soft, (15, 31, 25, 255), (61, 113, 84, 255), padx=13, h=32, tracking=1.3)

    # ---- before ----
    y_label = 250
    twd = _tag(poster, 80, y_label - 4, "BEFORE", f_tag, (158, 171, 186), (21, 27, 35, 255), (58, 70, 86, 255))
    _rgb_text(draw, (80 + twd + 14, y_label), "2.0.0  ·  auto 直接把托盘的「轻量数字」图标贴到任务栏上", f_label, (137, 151, 167))
    strip_y = y_label + 42
    strip_x, strip_w, strip_h = 80, 1440, 60
    strip = _strip_layer(strip_w, strip_h, TASKBAR_DARK)
    poster.paste(strip, (strip_x, strip_y), strip)
    _use_accent("mint")
    before_items = []
    for level, charging, cap in STATES:
        img, bw, bh = _render_before_auto_digits(level, charging, scale, TASKBAR_DARK)
        before_items.append((img, bw, bh, cap))
    _place_row(poster, before_items, strip_y + (strip_h - 48) // 2, gap=32,
               caption_y=strip_y + strip_h + 13, cap_font=f_cap, cap_fill=(113, 127, 143))

    # ---- after (real user config: auto + icon_style digits + accent mint) ----
    y_label2 = 420
    twd2 = _tag(poster, 80, y_label2 - 4, "AFTER", f_tag, (157, 246, 186), (15, 33, 26, 255), (61, 127, 89, 255))
    _rgb_text(draw, (80 + twd2 + 14, y_label2), "2.0.1  ·  auto 仍是跟随托盘，但改为同款曜石仪表：强调色跟随 icon_accent = mint",
              f_label, (177, 189, 202))
    strip_y2 = y_label2 + 42
    strip2 = _strip_layer(strip_w, strip_h, TASKBAR_DARK)
    poster.paste(strip2, (strip_x, strip_y2), strip2)
    after_items = _render_row(scale, STATES, TASKBAR_DARK, accent="mint", style="auto")
    hover_img, hw, hh = tw.render_capsule(61, False, scale, hover=True, icon_style="auto", bg=TASKBAR_DARK)
    after_items.append((hover_img, hw, hh, HOVER_CAPTION))
    _place_row(poster, after_items, strip_y2 + (strip_h - 45) // 2, gap=23,
               caption_y=strip_y2 + strip_h + 13, cap_font=f_cap, cap_fill=(143, 157, 172))

    # ---- 200% DPI native details ----
    y_sec2 = 612
    draw.ellipse([80, y_sec2 + 7, 87, y_sec2 + 14], fill=volt)
    _tracked(draw, 99, y_sec2 - 1, "CLOSE-UP   /   200% DPI", f_tag, mint_soft, 1.9)
    _rgb_text(draw, (80, y_sec2 + 27), "放大看细节", f_sec, text1)
    wsec = draw.textlength("放大看细节", font=f_sec)
    _rgb_text(draw, (80 + wsec + 20, y_sec2 + 36), "同样是真实尺寸渲染：200% 缩放下的原生像素，不是把小图拉大", f_note, (130, 145, 161))
    strip_y3 = y_sec2 + 82
    strip_h3 = 100
    strip3 = _strip_layer(strip_w, strip_h3, TASKBAR_DEEP, radius=20)
    poster.paste(strip3, (strip_x, strip_y3), strip3)
    detail_items = _render_row(2.0, STATES, TASKBAR_DEEP, accent="mint", style="auto")
    _place_row(poster, detail_items, strip_y3 + (strip_h3 - 72) // 2, gap=22,
               caption_y=strip_y3 + strip_h3 + 12, cap_font=f_cap, cap_fill=(132, 146, 162))

    # ---- tooltip cards (actual size at 125%) ----
    y_tip = 846
    draw.ellipse([80, y_tip + 7, 87, y_tip + 14], fill=volt)
    _tracked(draw, 99, y_tip - 1, "HOVER CARD   /   125% DPI", f_tag, mint_soft, 1.9)
    _rgb_text(draw, (80, y_tip + 27), "悬停详情", f_sec, text1)
    wtip = draw.textlength("悬停详情", font=f_sec)
    _rgb_text(draw, (80 + wtip + 20, y_tip + 36), "石墨玻璃底 · 大号轻体读数 · 状态 LED 徽标 · 发丝分隔线 · 分层辅助信息",
              f_note, (130, 145, 161))
    tip_y = y_tip + 86
    _use_accent("mint")
    tips = [tw.render_tooltip(TOOLTIP_NAME, lv, ch, est, when, scale, bg=POSTER_BASE)
            for lv, ch, est, when in TOOLTIP_CASES]
    gap_tip = 32
    total_tip = sum(t[1] for t in tips) + gap_tip * (len(tips) - 1)
    tx = 80 + (1440 - total_tip) // 2
    for img, tw_, th_ in tips:
        poster.paste(img, (tx, tip_y))
        tx += tw_ + gap_tip

    # ---- footer legend ----
    foot_y = 1120
    line = Image.new("RGBA", (1440, 1), (0, 0, 0, 0))
    lp = line.load()
    for x in range(1440):
        lp[x, 0] = (174, 196, 210, int(round(33 - 18 * (x / 1439.0))))
    poster.paste(Image.new("RGB", (1440, 1), POSTER_BASE), (80, foot_y))
    poster.paste(Image.alpha_composite(poster.crop((80, foot_y, 1520, foot_y + 1)).convert("RGBA"), line).convert("RGB"), (80, foot_y))
    fy = foot_y + 19
    x = 80
    for key, desc, colr in [("signature", "曜石仪表（新默认）", (154, 243, 184)),
                            ("auto", "跟随托盘配色", (136, 210, 224)),
                            ("ring", "细圆环 · 经典样式保持不变", (160, 171, 186))]:
        _tag(poster, x, fy - 2, key, f_tag, colr, (17, 22, 29, 255), (48, 59, 73, 255), padx=11, h=26, tracking=0.8)
        # 标签宽度与中文说明
        kw = int(math.ceil(_tracked_width(key, f_tag, 0.8))) + 22
        _rgb_text(draw, (x + kw + 10, fy + 1), desc, f_foot, (131, 146, 162))
        dw = draw.textlength(desc, font=f_foot)
        x += kw + 10 + int(dw) + 34
    right = "widget_icon_style   ·   Python / Pillow 超采样 · 不创建窗口"
    rw = draw.textlength(right, font=f_foot)
    _rgb_text(draw, (int(1520 - rw), fy + 1), right, f_foot, (104, 119, 135))
    return poster


# ---------------------------------------------------------------------------
# 技术附录：DPI × 任务栏底色矩阵、before/after 悬停卡片
# ---------------------------------------------------------------------------

def render_dpi_matrix():
    """1.0 / 1.25 / 1.5 / 2.0 在深色、亚克力灰、浅色底上的真实像素对照。"""
    W = 1600
    scales = [1.0, 1.25, 1.5, 2.0]
    bands = [("DARK TASKBAR", TASKBAR_DARK, True), ("ACRYLIC GRAY", TASKBAR_ACRYLIC, True),
             ("LIGHT TASKBAR", TASKBAR_LIGHT, False)]
    cases = [(86, False), (61, False), (39, False), (15, False), (7, False), (61, True), (None, False), (0, False), (100, False)]
    rows = []
    # 画布宽 1600：150%/200% 的胶囊更宽，只摆放能完整容纳的状态，绝不截断半枚。
    visible = {1.0: 9, 1.25: 9, 1.5: 8, 2.0: 6}
    for label, bg, dark in bands:
        for sc in scales:
            items = []
            for lv, ch in cases[:visible[sc]]:
                img, w, h = tw.render_capsule(lv, ch, sc, icon_style="auto", bg=bg)
                items.append((img, w, h, ""))
            if sc == 1.25:
                hover, hw, hh = tw.render_capsule(61, False, sc, hover=True, icon_style="auto", bg=bg)
                items.append((hover, hw, hh, ""))
            rows.append((label, bg, dark, sc, items))
    pad = 46
    header_h = 150
    heights = [max(74, max(h for _, _, h, _ in items) + 44) for *_, items in rows]
    H = header_h + sum(heights) + pad + 30
    sheet = Image.new("RGB", (W, H), POSTER_BASE)
    draw = ImageDraw.Draw(sheet)
    _use_accent("mint")
    f_k = tw._display_font(16, "Semibold Display")
    f_t = tw._cjk_font(36, "bold")
    f_s = tw._cjk_font(18, "regular")
    f_row = tw._display_font(16, "Semibold Display")
    f_note = tw._cjk_font(15, "regular")
    _tracked(draw, pad, 44, "RAZERBATTERY TRAY 2.0.1   /   DPI × TASKBAR MATRIX", f_k, (154, 243, 184), 1.9)
    _rgb_text(draw, (pad - 2, 72), "各档 DPI 与任务栏底色 · 真实像素对照", f_t, (244, 247, 250))
    _rgb_text(draw, (pad, 124), "auto 跟随 mint：深色、亚克力灰、浅色任务栏；每格均为该 DPI 下的原生输出（1:1 像素）。",
              f_s, (144, 158, 174))
    y = header_h
    last_band = None
    for (label, bg, dark, sc, items), rh in zip(rows, heights):
        band_first = label != last_band
        if band_first:
            y += 10 if last_band else 0
            last_band = label
        # 纯色色带 = 渲染时传入的 bg；圆角外像素与它逐像素相同，放到真实任务栏上即透明。
        draw.rectangle([pad, y, W - pad, y + rh - 1], fill=bg)
        primary = (235, 240, 245) if dark else (48, 56, 66)
        secondary = (138, 154, 170) if dark else (92, 102, 114)
        if band_first:
            _rgb_text(draw, (pad + 14, y + 8), label, f_row, primary)
        _tracked(draw, pad + 14, y + 30, "%d%% DPI" % int(sc * 100), f_k, secondary, 1.1)
        x = 232
        gap = 24 if sc >= 1.5 else 18
        for img, iw, ih, _ in items:
            assert x + iw <= W - pad - 18, "matrix row overflow"
            sheet.paste(img, (x, y + (rh - ih) // 2))
            x += iw + gap
        y += rh
    _rgb_text(draw, (pad, H - 42), "状态顺序：86 · 61 · 39 · 15 · 7 · 61 充电 · 未知 · 0 · 100；125% 行末另有悬停态。150%/200% 行只摆放能完整容纳的状态，完整组合由 --check 覆盖。",
              f_note, (112, 127, 143))
    return sheet


def render_tooltip_compare():
    """悬停卡片 2.0.0 vs 2.0.1，同底色、同内容、同 125% 尺寸。"""
    W, H = 1200, 660
    bg = POSTER_BASE
    sheet = _poster_background(W, H)
    draw = ImageDraw.Draw(sheet)
    f_k = tw._display_font(16, "Semibold Display")
    f_t = tw._cjk_font(36, "bold")
    f_s = tw._cjk_font(18, "regular")
    f_cap = tw._display_font(15, "Semibold Display")
    f_n = tw._cjk_font(16, "regular")
    mint_soft = (154, 243, 184)
    _tracked(draw, 70, 44, "RAZERBATTERY TRAY 2.0.1   /   HOVER CARD", f_k, mint_soft, 1.9)
    _rgb_text(draw, (68, 73), "悬停卡片 · 改版前后", f_t, (244, 247, 250))
    _rgb_text(draw, (70, 126), "同一设备名、同一读数与文案，125% DPI 实际尺寸（1:1 像素）。", f_s, (144, 158, 174))
    _use_accent("mint")
    old_bg = (25, 27, 36)
    old, ow, oh = _render_before_tooltip(TOOLTIP_NAME, 61, False, "预计可用：约 22 天 7 小时", "数据 16:40 · 放电中", 1.25, old_bg)
    new, nw, nh = tw.render_tooltip(TOOLTIP_NAME, 61, False, "预计可用：约 22 天 7 小时", "数据 16:40 · 放电中", 1.25, bg=bg)
    # before 卡放在取样底色为 old_bg 的样机上（旧实现即按采样底色合成圆角）
    draw.rounded_rectangle([60, 172, W - 60, 312], radius=16, fill=old_bg)
    sheet.paste(old, (82, 172 + (140 - oh) // 2))
    _tag(sheet, 360, 214, "BEFORE", f_cap, (158, 171, 186), (26, 30, 39, 255), (63, 72, 88, 255))
    _rgb_text(draw, (452, 219), "2.0.0 · 单一微软雅黑粗体，状态与正文同色同级", f_n, (143, 157, 173))
    draw.rounded_rectangle([60, 334, W - 60, 512], radius=18, fill=bg, outline=(35, 46, 58), width=1)
    sheet.paste(new, (82, 348))
    _tag(sheet, 402, 374, "AFTER", f_cap, (157, 246, 186), (15, 33, 26, 255), (61, 127, 89, 255))
    notes = ["石墨玻璃渐变 + 顶部受光发丝边", "细体大读数 / 近白，强调色只点在百分号与仪表上", "状态收进 LED 胶囊徽标，充电用冰蓝一眼可辨", "预计行提亮、数据时间降级，分隔线轻轻收束"]
    ny = 374
    for note in notes:
        draw.ellipse([530, ny + 8, 536, ny + 14], fill=mint_soft)
        _rgb_text(draw, (548, ny), note, f_n, (177, 190, 204))
        ny += 29
    _rgb_text(draw, (70, 574), "信息仍是五件事：设备名 · 大号电量 · 状态 · 预计 · 数据时间。空行自动省略并收高卡片。",
              f_s, (131, 146, 162))
    return sheet


# ---------------------------------------------------------------------------
# 非 GUI 自测与入口
# ---------------------------------------------------------------------------

def self_check(verbose=True):
    t0 = time.perf_counter()
    checks = 0
    scales = [1.0, 1.25, 1.5, 2.0]
    accents = ["mint", "blue", "purple", "orange", "pink"]
    states = [(100, False), (86, False), (61, False), (50, False), (49, False), (39, False),
              (20, False), (19, False), (15, False), (7, False), (0, False), (61, True), (None, True), (None, False)]
    sizes = set()
    for acc in accents:
        _use_accent(acc)
        for sc in scales:
            for lv, ch in states:
                for hover in (False, True):
                    img, w, h = tw.render_capsule(lv, ch, sc, hover=hover, icon_style="auto", bg=TASKBAR_DARK)
                    assert img.mode == "RGB" and img.size == (w, h) and isinstance(w, int) and isinstance(h, int)
                    assert img.getpixel((0, 0)) == TASKBAR_DARK and img.getpixel((w - 1, h - 1)) == TASKBAR_DARK
                    sizes.add((sc, w, h))
                    checks += 1
    # signature 固定 mint-volt，不受托盘 accent 影响
    _use_accent("purple")
    a_sig = tw.render_capsule(61, False, 1.25, icon_style="signature", bg=TASKBAR_DARK)[0]
    _use_accent("mint")
    b_sig = tw.render_capsule(61, False, 1.25, icon_style="signature", bg=TASKBAR_DARK)[0]
    assert a_sig.tobytes() == b_sig.tobytes()
    checks += 1
    # auto 跟随 accent：紫色与薄荷的读数/描边像素应有差异
    _use_accent("purple")
    a_auto = tw.render_capsule(61, False, 1.25, icon_style="auto", bg=TASKBAR_DARK)[0]
    _use_accent("mint")
    b_auto = tw.render_capsule(61, False, 1.25, icon_style="auto", bg=TASKBAR_DARK)[0]
    assert a_auto.size == b_auto.size and a_auto.tobytes() != b_auto.tobytes()
    checks += 1
    # 状态色确实随档位切换：61 充足、39 琥珀、15 告急、充电冰蓝
    _use_accent("mint")
    for lv, ch in [(61, False), (39, False), (15, False), (61, True)]:
        img = tw.render_capsule(lv, ch, 1.25, icon_style="auto", bg=TASKBAR_DARK)[0]
        colors = img.getcolors(maxcolors=1 << 20)
        assert colors and len(colors) > 32
        checks += 1
    # 浅色底与深色底：仪表本体保持不透明石墨，仅圆角外回到各自底色
    for bg, light in [(TASKBAR_DARK, False), (TASKBAR_LIGHT, True), (TASKBAR_ACRYLIC, False)]:
        img, w, h = tw.render_capsule(61, False, 1.25, icon_style="auto", bg=bg)
        assert img.getpixel((0, 0)) == bg
        # 胶囊本体是独立的深色石墨：即使底色是浅色任务栏，内部仍有近黑像素
        darkest = min(img.getcolors(maxcolors=1 << 20), key=lambda pair: sum(pair[1]))[1]
        assert max(darkest) < 48, (bg, darkest)
        checks += 1
    # ring 经典样式仍可渲染，回归老尺寸；show_icon=False 仍走纯文字
    ring, rw, rh = tw.render_capsule(61, False, 1.25, icon_style="ring", bg=TASKBAR_DARK)
    assert ring.mode == "RGB" and (rw, rh) != (0, 0) and rw >= int(round((tw.ICON_W + 2 * tw.PAD) * 1.25))
    plain, pw, ph = tw.render_capsule(61, False, 1.25, show_icon=False, icon_style="auto", bg=TASKBAR_DARK)
    assert plain.mode == "RGB" and pw < rw
    checks += 2
    # width 覆盖沿用旧接口
    wide, ww, wh = tw.render_capsule(61, False, 1.25, width=160, icon_style="signature", bg=TASKBAR_DARK)
    assert (ww, wh) == (160, 45) and wide.size == (160, 45)
    checks += 1
    # 文字实际着色像素应存在（读数不是空画）
    ink = tw._widget_tone(61, False, "mint")["ink"]
    present = {c for _, c in b_auto.getcolors(maxcolors=1 << 20)}
    assert ink in present
    checks += 1
    # tooltips：各状态 / 各 DPI / 缺省空行
    for sc in scales:
        for lv, ch, est, when in [(86, False, "预计可用：约 1 天 18 小时", "数据 16:40 · 放电中"),
                                  (61, False, "预计可用：约 22 天 7 小时", "数据 16:40 · 放电中"),
                                  (39, False, "预计可用：约 9 小时 12 分钟", "数据 16:40 · 放电中"),
                                  (15, False, "预计可用：约 1 小时 12 分钟", "数据 16:40 · 放电中"),
                                  (7, False, "预计可用：约 18 分钟", "数据 16:40 · 放电中"),
                                  (61, True, "预计充满：约 43 分钟", "数据 16:40 · 充电中"),
                                  (100, False, "预计可用：很久", "数据 16:40"),
                                  (61, False, "", ""), (61, False, "只有预计行", ""), (61, False, "", "只有更新时间")]:
            img, w, h = tw.render_tooltip(TOOLTIP_NAME, lv, ch, est, when, sc, bg=POSTER_BASE)
            assert img.mode == "RGB" and img.size == (w, h) and w > 0 and h > 0
            assert img.getpixel((0, 0)) == POSTER_BASE and img.getpixel((w - 1, h - 1)) == POSTER_BASE
            checks += 1
    # 空行收高卡片
    full = tw.render_tooltip(TOOLTIP_NAME, 61, False, "预计可用：约 22 天 7 小时", "数据 16:40 · 放电中", 1.25)
    short = tw.render_tooltip(TOOLTIP_NAME, 61, False, "", "", 1.25)
    assert full[2] > short[2]
    checks += 1
    # 典型物理像素尺寸（供文档/回归对照）
    _use_accent("mint")
    if verbose:
        print("[self-check] %d assertions passed in %.0f ms" % (checks, (time.perf_counter() - t0) * 1000))
        for sc in scales:
            wi = tw.render_capsule(61, False, sc, icon_style="signature", bg=TASKBAR_DARK)
            ti = tw.render_tooltip(TOOLTIP_NAME, 61, False, "预计可用：约 22 天 7 小时", "数据 16:40 · 放电中", sc)
            print("  DPI %4d%%  : capsule 61%% = %dx%d px, tooltip = %dx%d px" % (int(sc * 100), wi[1], wi[2], ti[1], ti[2]))
    return checks


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--check" in argv:
        self_check(verbose=True)
        return 0
    to_temp = "--temp" in argv
    out_dir = tempfile.gettempdir() if to_temp else SHOTS
    os.makedirs(out_dir, exist_ok=True)
    self_check(verbose=True)
    t0 = time.perf_counter()
    poster = render_poster()
    p1 = os.path.join(out_dir, "taskbar-widget-%s-preview.png" % VERSION)
    poster.save(p1, optimize=True)
    print("poster   : %s (%dx%d)" % (p1, poster.width, poster.height))
    if "--poster-only" not in argv:
        _use_accent("mint")
        matrix = render_dpi_matrix()
        p2 = os.path.join(out_dir, "taskbar-widget-%s-dpi-matrix.png" % VERSION)
        matrix.save(p2, optimize=True)
        print("dpi      : %s (%dx%d)" % (p2, matrix.width, matrix.height))
        compare = render_tooltip_compare()
        p3 = os.path.join(out_dir, "taskbar-widget-%s-hover-compare.png" % VERSION)
        compare.save(p3, optimize=True)
        print("tooltip  : %s (%dx%d)" % (p3, compare.width, compare.height))
    print("done in %.2fs (offscreen Pillow only; no Tk window created)" % (time.perf_counter() - t0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
