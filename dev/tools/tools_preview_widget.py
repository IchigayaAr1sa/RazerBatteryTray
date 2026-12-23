# -*- coding: utf-8 -*-
"""生成任务栏胶囊的外观预览图（开发用，不参与打包）。

运行：py -3 dev/tools/tools_preview_widget.py
输出：docs/screenshots/胶囊配色.png、docs/screenshots/胶囊悬停卡片.png
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_DIR = os.path.join(ROOT, "app")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
SHOTS = os.path.join(ROOT, "docs", "screenshots")

import taskbar_widget as tw
from PIL import Image

SCALE = 1.25
BG = (24, 23, 30)
PAD = 18
GAP = 14

# (电量, 是否充电)：充电和放电的圆环位置一样，只是颜色不同
CASES = [
    (93, False),
    (75, False),
    (55, False),
    (35, False),
    (15, False),
    (7, False),
    (61, True),
    (35, True),
    (7, True),
]

items = []
for level, charging in CASES:
    img, w, h = tw.render_capsule(level, charging, SCALE)
    items.append((img, w, h))

# 悬停态：浅色交互框
img, w, h = tw.render_capsule(61, False, SCALE, hover=True)
items.append((img, w, h))

total_w = PAD * 2 + sum(w for _, w, _ in items) + GAP * (len(items) - 1)
height = max(h for _, _, h in items)
strip = Image.new("RGB", (total_w, height + PAD * 2), BG)

x = PAD
for img, w, h in items:
    strip.paste(img, (x, PAD + (height - h) // 2))
    x += w + GAP
strip.save(os.path.join(SHOTS, "胶囊配色.png"))

# 悬停卡片
tip, tip_w, tip_h = tw.render_tooltip(
    "Razer 炼狱蝰蛇 V4 专业版", 61, True,
    "预计充满：约 43 分钟", "数据 07:40 · 充电中", SCALE)
tip.save(os.path.join(SHOTS, "胶囊悬停卡片.png"))
print("胶囊配色.png %dx%d；胶囊悬停卡片.png %dx%d"
      % (strip.size + (tip_w, tip_h)))
