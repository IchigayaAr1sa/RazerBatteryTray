# -*- coding: utf-8 -*-
"""2.0.2 主题色与电量状态色板（后端、WebView、任务栏组件共用）。

主题强调色沿用既有 icon_accent 键，默认 mint 对应原来的 Razer 绿。
电量偏低/告急不再使用容易与主题色或彼此混淆的黄/红，默认分别为鸢尾紫、
玫红；另提供同色域的可选替代色。阈值判断始终由电量数值完成，颜色只是显示。
"""

from __future__ import annotations

ACCENTS = {
    "mint": {"zh": "薄荷绿", "en": "Mint", "hex": "#44d62c", "soft": "#96ef7c"},
    "blue": {"zh": "冰川蓝", "en": "Glacier Blue", "hex": "#45b8ff", "soft": "#9bdcff"},
    "purple": {"zh": "藕紫", "en": "Lilac", "hex": "#b18cff", "soft": "#d8c4ff"},
    "orange": {"zh": "杏橙", "en": "Apricot", "hex": "#ffad5c", "soft": "#ffd09a"},
    "pink": {"zh": "蜜桃粉", "en": "Peach Pink", "hex": "#ff7fa8", "soft": "#ffb3cf"},
}

# 偏低（20%–49%）与告急（<20%）分开成两组；键写入配置，hex 为唯一显示来源。
LOW_COLORS = {
    "iris": {"zh": "鸢尾紫", "en": "Iris", "hex": "#8f9bff", "soft": "#c4c9ff", "deep": "#5965e8"},
    "aqua": {"zh": "湖水青", "en": "Aqua", "hex": "#32d6c5", "soft": "#8cefe2", "deep": "#159b99"},
    "sky": {"zh": "烟蓝", "en": "Mist Blue", "hex": "#6bb8ff", "soft": "#a9d5ff", "deep": "#3182d4"},
}
CRITICAL_COLORS = {
    "magenta": {"zh": "玫红", "en": "Magenta", "hex": "#ff5c9e", "soft": "#ffa6c8", "deep": "#d63878"},
    "violet": {"zh": "堇紫", "en": "Violet", "hex": "#c77dff", "soft": "#e2b8ff", "deep": "#8b46c9"},
    "tangerine": {"zh": "珊瑚橙", "en": "Tangerine", "hex": "#ff8a5c", "soft": "#ffc0a3", "deep": "#d95832"},
}

DEFAULT_ACCENT = "mint"
DEFAULT_LOW = "iris"
DEFAULT_CRITICAL = "magenta"


def hex_to_rgb(value, fallback=(255, 255, 255)):
    try:
        s = str(value).strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) != 6:
            return tuple(fallback)
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return tuple(fallback)


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(c)))) for c in rgb[:3])


def accent(key):
    key = str(key or "")
    return ACCENTS.get(key, ACCENTS[DEFAULT_ACCENT])


def accent_key(key):
    key = str(key or "")
    return key if key in ACCENTS else DEFAULT_ACCENT


def low(key):
    key = str(key or "")
    return LOW_COLORS.get(key, LOW_COLORS[DEFAULT_LOW])


def low_key(key):
    key = str(key or "")
    return key if key in LOW_COLORS else DEFAULT_LOW


def critical(key):
    key = str(key or "")
    return CRITICAL_COLORS.get(key, CRITICAL_COLORS[DEFAULT_CRITICAL])


def critical_key(key):
    key = str(key or "")
    return key if key in CRITICAL_COLORS else DEFAULT_CRITICAL


def resolved(cfg: dict) -> dict:
    a = accent(accent_key(cfg.get("icon_accent")))
    lo = low(low_key(cfg.get("status_low")))
    hi = critical(critical_key(cfg.get("status_critical")))
    return {
        "accent_key": accent_key(cfg.get("icon_accent")),
        "accent_hex": a["hex"], "accent_soft": a["soft"],
        "low_key": low_key(cfg.get("status_low")),
        "low_hex": lo["hex"], "low_soft": lo["soft"], "low_deep": lo["deep"],
        "critical_key": critical_key(cfg.get("status_critical")),
        "critical_hex": hi["hex"], "critical_soft": hi["soft"], "critical_deep": hi["deep"],
    }
