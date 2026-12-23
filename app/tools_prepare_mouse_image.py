# -*- coding: utf-8 -*-
"""处理 Razer CDN 的产品图，生成面板用的透明 PNG。

用法：py -3 tools_prepare_mouse_image.py <输入图> <输出图>

源图（apps.razer.com 的 dashboard 产品图）本身自带 alpha，白色只是透明像素的 RGB，
所以这里优先使用自带 alpha，只做裁剪 + 少量留白；若源图没有有效 alpha，
再退化为"按亮度抠白底"。
"""
import os
import sys

from PIL import Image

WHITE_HI = 246      # 亮于此值 → 完全透明（仅在源图无 alpha 时使用）
WHITE_LO = 218
FEATHER = WHITE_HI - WHITE_LO


def has_alpha(im: Image.Image) -> bool:
    if im.mode not in ("RGBA", "LA"):
        return False
    alpha = im.split()[-1]
    lo, hi = alpha.getextrema()
    return lo < 250 and hi > 0 and alpha.getbbox() is not None


def strip_white(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            lum = (r * 299 + g * 587 + b * 114) / 1000.0
            if lum >= WHITE_HI:
                px[x, y] = (0, 0, 0, 0)
            elif lum <= WHITE_LO:
                px[x, y] = (r, g, b, a)
            else:
                alpha = int(a * (WHITE_HI - lum) / FEATHER)
                if alpha <= 0:
                    px[x, y] = (0, 0, 0, 0)
                    continue
                k = alpha / 255.0
                nr = int(max(0, min(255, (r - 255 * (1 - k)) / k)))
                ng = int(max(0, min(255, (g - 255 * (1 - k)) / k)))
                nb = int(max(0, min(255, (b - 255 * (1 - k)) / k)))
                px[x, y] = (nr, ng, nb, alpha)
    return im


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    im = Image.open(src)
    im.load()
    if has_alpha(im):
        im = im.convert("RGBA")
        print("源图自带 alpha，直接使用")
    else:
        im = strip_white(im)
        print("源图无 alpha，按亮度抠白底")

    box = im.split()[-1].getbbox()
    if box:
        pad = 4
        box = (max(0, box[0] - pad), max(0, box[1] - pad),
               min(im.width, box[2] + pad), min(im.height, box[3] + pad))
        im = im.crop(box)

    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    im.save(dst)
    print("已生成 %s  尺寸 %dx%d" % (dst, im.width, im.height))

    prev = Image.new("RGB", (im.width + 80, im.height + 80), (23, 28, 34))
    prev.paste(im, (40, 40), im)
    prev.save(os.path.splitext(dst)[0] + "_preview.png")
    print("深色预览：%s" % (os.path.splitext(dst)[0] + "_preview.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
