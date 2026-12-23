"""生成程序图标（exe / 任务栏 / 窗口标题栏用）。

产物：
    assets/app_icon.ico   多尺寸图标（16/24/32/48/64/128/256）
    assets/app_icon.png   256px PNG（预览、文档用）
    应用图标候选.png       四种方案 × 多种尺寸的对照表（人工挑选用）

设计说明：
    托盘图标（实时电量数字）由 razer_tray.make_icon() 在运行时绘制，这里只做
    "程序自己的图标"——文件、任务栏、窗口标题栏上显示的那个。
    鼠标剪影直接取自 assets/razer_deathadder_v4_pro.png 的 alpha 通道，因此轮廓
    和面板里显示的产品图完全一致，不需要额外素材。

用法：
    py -3 dev/tools/tools_make_app_icon.py       # 生成默认方案 + 候选对照表
    py -3 dev/tools/tools_make_app_icon.py --variant C   # 换默认方案
"""
from __future__ import annotations

import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ASSETS = os.path.join(ROOT, "app", "assets")
MOUSE = os.path.join(ASSETS, "razer_deathadder_v4_pro.png")
OUT_ICO = os.path.join(ASSETS, "app_icon.ico")
OUT_PNG = os.path.join(ASSETS, "app_icon.png")
OUT_SHEET = os.path.join(ROOT, "docs", "screenshots", "应用图标候选.png")

SIZE = 256
RADIUS = 56
BG = (13, 15, 17, 255)
BG_EDGE = (40, 45, 48, 255)
RAZER = (68, 214, 44, 255)          # 雷蛇绿 #44d62c
RAZER_HI = (110, 234, 74, 255)
DARK = (11, 13, 14, 255)
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


# --------------------------------------------------------------------------- #
# 素材
# --------------------------------------------------------------------------- #

def mouse_silhouette(height: int, color=RAZER) -> Image.Image:
    """把产品图的 alpha 通道染成纯色，得到鼠标剪影（高度 = height）。"""
    src = Image.open(MOUSE).convert("RGBA")
    alpha = src.getchannel("A").crop(src.getchannel("A").getbbox())
    w = max(1, int(round(alpha.width * height / alpha.height)))
    alpha = alpha.resize((w, height), Image.LANCZOS)
    shape = Image.new("RGBA", (w, height), color)
    shape.putalpha(alpha)
    return shape


def rounded_base(fill=BG, edge=BG_EDGE) -> Image.Image:
    base = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(base).rounded_rectangle(
        [0, 0, SIZE - 1, SIZE - 1], radius=RADIUS, fill=fill, outline=edge, width=2)
    return base


def glow(level: float = 0.55, color=RAZER) -> Image.Image:
    """中心亮、四周暗的柔光（和面板里产品图背后的光是同一个思路）。"""
    inv = Image.radial_gradient("L").point(lambda v: int((255 - v) * level))
    layer = Image.new("RGBA", (SIZE, SIZE), color)
    layer.putalpha(inv)
    return layer


def clip_to_base(img: Image.Image) -> Image.Image:
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, SIZE - 1, SIZE - 1],
                                           radius=RADIUS, fill=255)
    out = img.copy()
    out.putalpha(Image.composite(out.getchannel("A"),
                                 Image.new("L", (SIZE, SIZE), 0), mask))
    return out


def bolt(height: int, color=(255, 255, 255, 235)) -> Image.Image:
    """闪电（充电标记）。"""
    w = max(3, int(height * 0.55))
    img = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(w * 0.68, 0), (w * 0.06, height * 0.56), (w * 0.40, height * 0.56),
               (w * 0.30, height), (w * 0.94, height * 0.42), (w * 0.58, height * 0.42)],
              fill=color)
    return img


def battery_glyph(level: float = 0.72) -> Image.Image:
    """电池剪影：粗描边 + 内部填充 + 顶部正极，小尺寸下最清楚的画法。"""
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x1, y1, x2, y2 = 78, 62, 178, 208
    d.rounded_rectangle([x1 + 26, y1 - 20, x2 - 26, y1 + 8], radius=6, fill=RAZER)
    d.rounded_rectangle([x1, y1, x2, y2], radius=26, fill=(255, 255, 255, 14),
                        outline=RAZER, width=12)
    inner_top, inner_bottom = y1 + 20, y2 - 20
    h = int((inner_bottom - inner_top) * level)
    d.rounded_rectangle([x1 + 20, inner_bottom - h, x2 - 20, inner_bottom],
                        radius=12, fill=RAZER)
    b = bolt(52, (255, 255, 255, 240))
    layer.alpha_composite(b, (SIZE // 2 - b.width // 2, SIZE // 2 - 6))
    return layer


def battery_bar(level: float = 0.72) -> Image.Image:
    """底部一条电量条（配鼠标剪影用）。"""
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x1, y1, x2, y2 = 70, 208, 178, 228
    d.rounded_rectangle([x1, y1, x2, y2], radius=10, fill=(255, 255, 255, 40))
    d.rounded_rectangle([x1 + 4, y1 + 4, x1 + 4 + int((x2 - x1 - 8) * level), y2 - 4],
                        radius=7, fill=RAZER)
    d.rounded_rectangle([x2 + 3, y1 + 7, x2 + 9, y2 - 7], radius=3,
                        fill=(255, 255, 255, 70))
    return layer


def ring_gauge(level: float = 0.72, width: int = 20) -> Image.Image:
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    box = [34, 34, SIZE - 34, SIZE - 34]
    d.arc(box, start=0, end=360, fill=(255, 255, 255, 34), width=width)
    d.arc(box, start=-90, end=-90 + int(360 * level) - 2, fill=RAZER, width=width)
    return layer


# --------------------------------------------------------------------------- #
# 方案
# --------------------------------------------------------------------------- #

VARIANTS = {
    "A": "A 电池剪影（默认）",
    "B": "B 绿底鼠标",
    "C": "C 鼠标+电量条",
    "D": "D 圆环+鼠标",
}


def build(variant: str) -> Image.Image:
    v = variant.upper()
    if v == "A":                                    # 深底 + 绿电池（小尺寸最清楚）
        base = rounded_base()
        base = Image.alpha_composite(base, clip_to_base(glow(0.40)))
        base = Image.alpha_composite(base, battery_glyph(0.72))
    elif v == "B":                                  # 绿底 + 深色鼠标（高对比）
        base = rounded_base(fill=RAZER, edge=RAZER_HI)
        sil = mouse_silhouette(176, DARK)
        base.alpha_composite(sil, (SIZE // 2 - sil.width // 2, 40))
    elif v == "C":                                  # 深底 + 绿鼠标 + 电量条
        base = rounded_base()
        base = Image.alpha_composite(base, clip_to_base(glow(0.50)))
        sil = mouse_silhouette(150)
        base.alpha_composite(sil, (SIZE // 2 - sil.width // 2, 36))
        base = Image.alpha_composite(base, battery_bar(0.72))
    elif v == "D":                                  # 深底 + 圆环 + 鼠标
        base = rounded_base()
        base = Image.alpha_composite(base, ring_gauge(0.72))
        sil = mouse_silhouette(104)
        base.alpha_composite(sil, (SIZE // 2 - sil.width // 2, SIZE // 2 - 52))
    else:
        raise SystemExit("未知方案：%s（可选 A/B/C/D）" % variant)
    return base


# --------------------------------------------------------------------------- #
# 对照表
# --------------------------------------------------------------------------- #

def font(size: int, bold: bool = False):
    for name in (("msyhbd.ttc" if bold else "msyh.ttc"), "simhei.ttf", "segoeui.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sheet(variants=("A", "B", "C", "D"), out=OUT_SHEET) -> str:
    sizes = [16, 24, 32, 48, 64, 128]
    col_w = 168                       # 每列固定宽，图标居中
    label_w = 170
    strip_h = 146
    gap = 8
    row_h = strip_h * 2 + gap + 18
    width = label_w + col_w * len(sizes) + 16
    height = 64 + row_h * len(variants) + 10
    img = Image.new("RGB", (width, height), (248, 249, 250))
    d = ImageDraw.Draw(img)
    d.text((16, 12), "程序图标候选（上排浅色背景 / 下排深色背景）", fill=(28, 30, 32),
           font=font(15, True))
    for j, sz in enumerate(sizes):
        d.text((label_w + j * col_w + col_w // 2 - 16, 40), "%dpx" % sz,
               fill=(120, 124, 128), font=font(11))
    for i, v in enumerate(variants):
        icon = build(v)
        top = 64 + i * row_h
        d.rectangle([8, top, width - 8, top + strip_h], fill=(255, 255, 255))
        d.rectangle([8, top + strip_h + gap, width - 8, top + strip_h * 2 + gap],
                    fill=(23, 25, 27))
        d.text((16, top + strip_h - 10), VARIANTS[v], fill=(28, 30, 32),
               font=font(13, True))
        for j, sz in enumerate(sizes):
            cx = label_w + j * col_w + col_w // 2
            small = icon.resize((sz, sz), Image.LANCZOS)
            img.paste(small, (cx - sz // 2, top + (strip_h - sz) // 2), small)
            img.paste(small, (cx - sz // 2,
                              top + strip_h + gap + (strip_h - sz) // 2), small)
    img.save(out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成程序图标")
    ap.add_argument("--variant", default="A", help="默认导出的方案 A/B/C/D")
    ap.add_argument("--no-sheet", action="store_true", help="不生成候选对照表")
    args = ap.parse_args(argv)

    icon = build(args.variant)
    icon.save(OUT_PNG)
    icon.save(OUT_ICO, sizes=ICO_SIZES)
    print("variant %s -> %s (%d bytes), %s" % (
        args.variant.upper(), OUT_ICO, os.path.getsize(OUT_ICO), OUT_PNG))
    if not args.no_sheet:
        print("sheet -> %s" % sheet().encode("ascii", "replace").decode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
