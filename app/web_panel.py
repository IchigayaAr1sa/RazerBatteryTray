# -*- coding: utf-8 -*-
"""WebView2 设备面板（2.0.0 起）。

展示层是 web/ 里的 HTML/CSS/JS，由 pywebview 宿主在系统的 WebView2 Runtime
里渲染；数据仍然全部来自现有的 BatteryWatcher（只读）和 razer_tray 的纯计算
函数，不联网、不写鼠标设置。这个模块只做三件事：

* 把现有面板用到的同一份数据显示成 JSON，供前端每 1.5 秒取一次；
* 提供窗口拖动 / 最小化 / 最大化 / 关闭，以及「外观 / 刷新 / 打开 Synapse」；
* 升级后第一次打开时把「本次更新」以网页内的卡片弹出并记下已读。

旧的 Tk 版 device_panel.py 原样保留：没有 pywebview / WebView2 Runtime
时由 razer_tray 的 --panel 分支回退到它。
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import os
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timedelta
from typing import Optional

import razer_tray as rt

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLE_DIR = getattr(sys, "_MEIPASS", HERE)
WEB_DIR = os.path.join(BUNDLE_DIR, "web")
if not os.path.isdir(WEB_DIR):
    WEB_DIR = os.path.join(HERE, "web")

# 逻辑尺寸（96 DPI）。窗口在 125% / 150% 缩放的屏幕上按系统 DPI 等比放大。
PANEL_W, PANEL_H = 1000, 912
INFO_MAX_AGE_S = 3.0
_POLL_MS = 1500

# ---- 外观设置 -------------------------------------------------------------- #
# 允许网页改写的配置项（白名单）。其它键一律不碰。
# 外观组：恢复默认只重置这 7 项，语言 / 通用设置 / 设备不受影响。
APPEARANCE_KEYS = ("icon_style", "icon_accent", "icon_hide_bg",
                   "taskbar_widget", "widget_icon_style",
                   "status_low", "status_critical")
GENERAL_BOOL_KEYS = ("notify", "notify_on_full", "quiet_in_fullscreen",
                     "suppress_synapse_wake", "auto_update", "update_auto_apply")
GENERAL_KEYS = GENERAL_BOOL_KEYS + ("device",)
SETTINGS_KEYS = APPEARANCE_KEYS + ("language",) + GENERAL_KEYS
LANGUAGE_OPTIONS = (("zh-CN", "简体中文"), ("en-US", "English"))
ABOUT_INFO = {
    "name": "RazerBatteryTray",
    "author": "IchigayaAr1sa",
    "github": "https://github.com/IchigayaAr1sa/RazerBatteryTray",
    "license": "MIT",
}
GITHUB_URL = ABOUT_INFO["github"]
# 小组件样式 / 能力的兜底表。运行时优先读 taskbar_widget.WIDGET_STYLES（状态栏那边
# 新增的键会自动反映到 get_settings）；2.0.2 起三个内置键的文案与作用范围按发布
# 契约固定在这里，避免状态栏模块尚未同步旧文案时把“跟随电量图标”写成别的意思。
WIDGET_STYLES = (("signature", "曜石仪表"), ("auto", "跟随电量图标"), ("ring", "细圆环（经典）"))
DEFAULT_WIDGET_ICON_STYLE = "signature"
# 任务栏小组件每种样式实际会读取哪些图标外观键（WYSIWYG 能力表）：
#   signature 只读取 icon_accent（胶囊强调色），造型固定；
#   auto      重新按 icon_style + icon_accent + icon_hide_bg 画所选电量图标；
#   ring      固定状态配色，不读取这三项。
# 这里不是权限开关，只是告诉设置页哪些选项真的会作用到当前可见的任务栏小组件。
_WIDGET_EFFECTS_UNKNOWN = {"icon_style": False, "icon_accent": False, "icon_hide_bg": False}
WIDGET_EFFECTS = {
    "signature": {"icon_style": False, "icon_accent": True, "icon_hide_bg": False},
    "auto": {"icon_style": True, "icon_accent": True, "icon_hide_bg": True},
    "ring": {"icon_style": False, "icon_accent": False, "icon_hide_bg": False},
}
# 托盘图标模式（taskbar_widget=False）：可见的托盘图标直接由这三项决定。
TRAY_EFFECTS = {"icon_style": True, "icon_accent": True, "icon_hide_bg": True}
_PREVIEW_LEVEL = 72
_PREVIEW_SIZE = 144          # 页面按 72 CSS 像素显示，2 倍图在 200% 缩放下也清晰
_ACCENT_LABELS = {"mint": "薄荷", "blue": "浅蓝", "purple": "藕紫",
                  "orange": "杏橙", "pink": "蜜桃"}
_FALLBACK_STYLES = (("ring", "环形刻度"), ("tile", "柔角方块"), ("pill", "横向胶囊"),
                    ("battery", "经典电池"), ("digits", "轻量数字"), ("compact", "多电量迷你"))
_FALLBACK_ACCENTS = {"mint": (166, 245, 191), "blue": (123, 201, 211),
                     "purple": (205, 176, 221), "orange": (241, 183, 126),
                     "pink": (255, 156, 156)}


def _log(msg: str) -> None:
    rt.log("Web 面板: " + msg)


def _icon_styles_module():
    """取 icon_styles；冻结包与源码布局都由 razer_tray 的导入路径兜底。"""
    try:
        import icon_styles
        return icon_styles
    except Exception:
        return getattr(rt, "icon_styles", None)


def _style_catalog(mod) -> list:
    rows = getattr(mod, "STYLES", None) if mod is not None else None
    try:
        out = [(str(k), str(v)) for k, v in rows] if rows else []
    except Exception:
        out = []
    return out or list(_FALLBACK_STYLES)


def _theme_palette_module():
    try:
        import theme_palette
        return theme_palette
    except Exception:
        return None


def _accent_catalog(mod=None) -> list:
    """主题强调色目录，来自 theme_palette.ACCENTS（图标预览仍由 icon_styles 绘制）。"""
    tp = _theme_palette_module()
    table = getattr(tp, "ACCENTS", None) if tp is not None else None
    out = []
    if isinstance(table, dict):
        for key, info in table.items():
            if not isinstance(info, dict):
                continue
            out.append({"key": str(key), "label": str(info.get("zh") or key),
                        "label_en": str(info.get("en") or key),
                        "hex": str(info.get("hex") or "#44d62c"),
                        "soft": str(info.get("soft") or info.get("hex") or "#96ef7c")})
    if out:
        return out
    # 兜底：theme_palette 暂不可用时保持旧 UI 能正常读到五个键
    for key, rgb in _FALLBACK_ACCENTS.items():
        hex_color = "#%02x%02x%02x" % tuple(rgb)
        out.append({"key": key, "label": _ACCENT_LABELS.get(key, key), "label_en": key.title(),
                    "hex": hex_color, "soft": hex_color})
    return out


def _status_catalog(group: str) -> list:
    """偏低 / 告急状态色目录。group = 'low' | 'critical'。"""
    tp = _theme_palette_module()
    table = getattr(tp, "LOW_COLORS" if group == "low" else "CRITICAL_COLORS", None)
    out = []
    if isinstance(table, dict):
        for key, info in table.items():
            if not isinstance(info, dict):
                continue
            out.append({"key": str(key), "label": str(info.get("zh") or key),
                        "label_en": str(info.get("en") or key),
                        "hex": str(info.get("hex") or "#8f9bff"), "soft": str(info.get("soft") or ""),
                        "deep": str(info.get("deep") or "")})
    return out


def _palette_for(cfg: dict) -> dict:
    tp = _theme_palette_module()
    if tp is not None:
        try:
            return dict(tp.resolved(cfg))
        except Exception:
            pass
    accents = _accent_catalog(None)
    lows = _status_catalog("low")
    highs = _status_catalog("critical")
    accent = next((a for a in accents if a["key"] == cfg.get("icon_accent")), accents[0])
    low = next((a for a in lows if a["key"] == cfg.get("status_low")), lows[0] if lows else {})
    high = next((a for a in highs if a["key"] == cfg.get("status_critical")), highs[0] if highs else {})
    return {"accent_key": accent["key"], "accent_hex": accent["hex"], "accent_soft": accent["soft"],
            "low_key": low.get("key", "iris"), "low_hex": low.get("hex", "#8f9bff"),
            "low_soft": low.get("soft", "#c4c9ff"), "low_deep": low.get("deep", "#5965e8"),
            "critical_key": high.get("key", "magenta"), "critical_hex": high.get("hex", "#ff5c9e"),
            "critical_soft": high.get("soft", "#ffa6c8"), "critical_deep": high.get("deep", "#d63878")}


def _autostart_state() -> bool:
    """当前是否真的会开机自启：注册表 Run 项或「启动」文件夹入口任一存在。"""
    try:
        if rt.autostart_enabled():
            return True
    except Exception:
        pass
    try:
        path = getattr(rt, "STARTUP_CMD", "")
        return bool(path) and os.path.exists(path)
    except Exception:
        return False


def _devices_payload() -> list:
    """首选设备下拉：auto + 当前可用日志设备。只给 PID / 名称，绝不外传序列号或文件路径。"""
    out = [{"key": "auto", "label": "自动选择（最近使用的设备）", "label_en": "Automatic (most recently used)"}]
    seen = set()
    try:
        rows = rt.log_devices()
    except Exception as exc:  # pragma: no cover - 日志目录暂不可读时仍可用 auto
        _log("枚举可用设备失败: %r" % (exc,))
        rows = []
    for dev in rows or []:
        try:
            pid = str(dev.get("pid") or "").strip()
            if not pid or pid in seen:
                continue
            seen.add(pid)
            zh = str(dev.get("name") or ("雷蛇设备 %s" % pid))
            en = str(dev.get("name_en") or dev.get("name") or ("Razer device %s" % pid))
            out.append({"key": pid, "label": zh, "label_en": en})
        except Exception:
            continue
    return out


def _widget_style_catalog() -> tuple:
    """(选项 [(key,label)], 默认 key)。键以 taskbar_widget 注册表为准，失败用本地兜底。"""
    rows, default = None, DEFAULT_WIDGET_ICON_STYLE
    try:
        import taskbar_widget
        source = getattr(taskbar_widget, "WIDGET_STYLES", None)
        if source:
            canonical = dict(WIDGET_STYLES)
            rows = [(str(k), canonical.get(str(k), str(v))) for k, v in source]
            default = str(getattr(taskbar_widget, "WIDGET_ICON_STYLE", default))
    except Exception:
        rows = None
    if not rows:
        rows = [(str(k), str(v)) for k, v in WIDGET_STYLES]
    keys = [k for k, _ in rows]
    if default not in keys:
        default = keys[0]
    return rows, default


def _bool_effects(source, fallback: dict) -> dict:
    if not isinstance(source, dict):
        return dict(fallback)
    out = {}
    for field in ("icon_style", "icon_accent", "icon_hide_bg"):
        value = source.get(field)
        out[field] = value if type(value) is bool else bool(fallback[field])
    return out


def _widget_style_effects(rows: list) -> dict:
    """{widget_key: {icon_style, icon_accent, icon_hide_bg}}；优先读状态栏导出的能力表。"""
    exported = None
    try:
        import taskbar_widget
        for name in ("WIDGET_EFFECTS", "WIDGET_STYLE_EFFECTS"):
            table = getattr(taskbar_widget, name, None)
            if isinstance(table, dict):
                exported = table
                break
    except Exception:
        exported = None
    out = {}
    for key, _label in rows:
        fallback = WIDGET_EFFECTS.get(key, _WIDGET_EFFECTS_UNKNOWN)
        source = exported.get(key) if isinstance(exported, dict) else None
        out[key] = _bool_effects(source, fallback)
    return out


class _SettingsError(Exception):
    """可以直接展示给用户的外观设置错误（校验失败或写入失败）。"""


def _fmt_span(hours: float) -> str:
    if hours >= 48:
        return "%.1f 天" % (hours / 24.0)
    return "%.0f 小时" % hours


def _split_value(text: str) -> tuple:
    """"1.8 h" → ("1.8", "h")；"—" → ("—", "")，让大数字和单位能分开排。"""
    text = str(text)
    if " " in text:
        num, unit = text.split(" ", 1)
        return num, unit
    return text, ""


def _clean_hint(text: str) -> str:
    return (text or "").replace("＋", " + ").replace("  ", " ").strip()


def _fmt_span_en(hours: float) -> str:
    if hours >= 48:
        return "%.1f days" % (hours / 24.0)
    return "%.0f h" % hours


def _format_remaining_en(est) -> str:
    """English counterpart of razer_tray.format_remaining (same thresholds/rounding)."""
    if est is None:
        return "—"
    hours = getattr(est, "hours", est)
    if hours is None:
        return "—"
    if hours >= 30 * 24:
        return "30+ days"
    if hours >= 72:
        d = int(hours // 24)
        h = int(round(hours - d * 24))
        if h >= 24:
            d, h = d + 1, 0
        return ("~%d days %d hours" % (d, h)) if h else ("~%d days" % d)
    if hours >= 10:
        return "~%d hours" % int(round(hours))
    if hours >= 1:
        h = int(hours)
        m = int(round((hours - h) * 60))
        if m >= 60:
            h, m = h + 1, 0
        return ("~%d h %d min" % (h, m)) if m else ("~%d h" % h)
    return "~%d min" % max(1, int(round(hours * 60)))


def _source_hint_en(est) -> str:
    src = getattr(est, "source", "session")
    if src == "baseline":
        return "based on the historical average"
    if src == "recent":
        return "based on the last 24 hours"
    if src == "recent_blend":
        return "based on the last 24 hours + historical average"
    if src == "blend":
        return "including the historical average"
    if est is not None and not getattr(est, "reliable", True):
        return "small sample"
    return ""


# 2.0.2 English release highlights live here so an English first launch never shows Chinese-only notes.
WHATS_NEW_EN = {
    "2.0.2": [
        ("Settings Center", [
            "Appearance, General, Language and About now live in one in-app Settings Center.",
            "The taskbar style picker only shows options that actually affect the visible widget or tray icon.",
        ]),
        ("Themes and battery colors", [
            "Your accent color now recolors the whole panel, gauge, charts and controls.",
            "Low and critical battery levels use dedicated cool-to-magenta palettes, with text and icon cues as well as color.",
        ]),
        ("Bilingual and more", [
            "Switch between Chinese and English instantly, with no restart.",
            "Manage startup, notifications, updates and preferred device in General; the About page links to the project on GitHub.",
        ]),
    ]
}


class PanelService:
    """只读数据 → 前端状态。所有对 watcher 的读取都走它现有的线程安全接口。"""

    def __init__(self, watcher, on_open_synapse=None, open_appearance=False):
        self.watcher = watcher
        self.on_open_synapse = on_open_synapse
        self._open_appearance = bool(open_appearance)
        self._lock = threading.RLock()
        self._info = None
        self._info_at = 0.0
        self._photo_key = None
        self._photo_uri = None
        self._fetching = set()
        self._closed = False
        self._preview_cache = {}
        self._saved_at = None

    # ---- 设备信息缓存 + 产品图 ------------------------------------------ #
    def _device_info(self) -> Optional[dict]:
        now = time.monotonic()
        if self._info is None or now - self._info_at >= INFO_MAX_AGE_S:
            try:
                self._info = rt.parse_device_info()
            except Exception as exc:  # pragma: no cover - 读日志偶发失败时沿用旧值
                _log("读取设备信息失败: %r" % (exc,))
                if self._info is None:
                    self._info_at = now
            else:
                self._info_at = now
        return self._info

    def invalidate_info(self) -> None:
        with self._lock:
            self._info_at = 0.0

    def _pid(self, dev: dict) -> Optional[str]:
        pid = dev.get("productId")
        if not pid:
            try:
                pid = rt.active_product_id()
            except Exception:
                pid = None
        if not pid:
            r = self.watcher.reading
            raw = getattr(r, "pid", None) if r is not None else None
            pid = raw if raw and str(raw).isdigit() else None
        return str(pid) if pid else None

    def _product_image(self, dev: dict) -> Optional[str]:
        pid = self._pid(dev)
        if not pid:
            return None
        try:
            import device_panel as dp
        except Exception:
            return None
        path = dp.product_image_file(pid)
        if path:
            try:
                st = os.stat(path)
                key = (str(pid), path, st.st_mtime_ns, st.st_size)
                if key != self._photo_key:
                    with open(path, "rb") as fh:
                        data = base64.b64encode(fh.read()).decode("ascii")
                    self._photo_uri = "data:image/png;base64," + data
                    self._photo_key = key
                return self._photo_uri
            except OSError as exc:
                _log("产品图读取失败 %s: %r" % (path, exc))
                return None
        if pid not in self._fetching:
            try:
                missed = dp._missed_recently(pid)  # noqa: SLF001
            except Exception:
                missed = True
            if not missed:
                self._fetching.add(pid)

                def work(p=pid):
                    try:
                        if dp.fetch_product_image(p):
                            _log("已获取产品图: %s" % p)
                    except Exception as exc:  # pragma: no cover
                        _log("获取产品图失败 %s: %r" % (p, exc))

                threading.Thread(target=work, name="web-panel-product-image", daemon=True).start()
        return None

    # ---- 头部 / 电量 / 预计 ---------------------------------------------- #
    @staticmethod
    def _device_copy(info: Optional[dict], lang: str = "zh-CN") -> tuple:
        en = lang == "en-US"
        dev = (info or {}).get("data") or {}
        names = dev.get("name") or {}
        if en:
            name = names.get("en") or names.get("zh-cn") or "Razer Mouse"
        else:
            name = names.get("zh-cn") or names.get("en") or "Razer 鼠标"
        model = (dev.get("productName") or {}).get("en") or ""
        category = (dev.get("category") or "").upper()
        if not info:
            return name, ("Reading device info…" if en else "正在读取设备信息…")
        label = ""
        if category == "MOUSE":
            src = os.path.basename(info.get("path") or "")
            # 有线充电会话的容器 GUID 固定含 1E0B8ED0，和规格表「连接方式」同一口径。
            if dev.get("useBle"):
                label = "Bluetooth wireless mouse" if en else "蓝牙无线鼠标"
            elif "1E0B8ED0" in src:
                label = "Wired gaming mouse" if en else "有线电竞鼠标"
            else:
                label = "Wireless gaming mouse" if en else "无线电竞鼠标"
        elif category == "KEYBOARD":
            label = "Keyboard" if en else "键盘"
        else:
            label = category.title() if category else ""
        bits = [b for b in (model, label) if b]
        return name, " · ".join(bits) or ("Razer device" if en else "Razer 设备")

    def _battery_payload(self, r, lang: str = "zh-CN") -> dict:
        en = lang == "en-US"
        level = None if (r is None or r.off) else int(r.level)
        charging = bool(r is not None and r.charging and not r.off)
        if level is None:
            tone = "dim"
            severity = "unknown"
        elif level >= 50:
            tone = "green"
            severity = "normal"
        elif level >= 20:
            tone = "amber"
            severity = "low"
        else:
            tone = "red"
            severity = "critical"

        if r is None:
            state, when, state_tone = ("Waiting for data", "Synapse is not running", "dim") if en else ("等待数据", "Synapse 未运行", "dim")
        elif r.off:
            state = "Device off / disconnected" if en else "设备已关闭 / 未连接"
            when = ("Last " if en else "最后 ") + r.when.strftime("%m-%d %H:%M")
            state_tone = "amber" if r.stale else "dim"
        else:
            if en:
                if r.charging:
                    state = "Charging"
                elif getattr(r, "plugged", False) and int(r.level) < 100:
                    state = "Plugged in (not charging)"
                elif int(r.level) >= 100:
                    state = "Fully charged (not charging)"
                else:
                    state = "Discharging"
            else:
                state = r.describe()
            when = ("Updated " if en else "数据更新于 ") + r.when.strftime("%H:%M:%S")
            state_tone = "green" if charging else tone
            if r.stale:
                state = (("Stale data (%s)" if en else "数据过时（%s）") % state)
                when = ("Last " if en else "最后 ") + r.when.strftime("%m-%d %H:%M")
                state_tone = "amber"

        if r is None:
            conn_label, conn_tone = ("No data" if en else "无数据"), "idle"
        elif r.off:
            conn_label, conn_tone = ("Disconnected" if en else "未连接"), "warn"
        elif r.stale:
            conn_label, conn_tone = ("Stale data" if en else "数据过时"), "warn"
        else:
            if en:
                conn_label = "Charging" if charging else "Connected"
            else:
                conn_label = "充电中" if charging else "已连接"
            conn_tone = "ok"

        return {
            "level": level,
            "charging": charging,
            "tone": tone,
            "severity": severity,
            "state": state,
            "state_tone": state_tone,
            "when": when,
            "conn_label": conn_label,
            "conn_tone": conn_tone,
        }

    def _estimate_payload(self, r, history: list, lang: str = "zh-CN") -> dict:
        en = lang == "en-US"
        label = "Estimated remaining" if en else "预计可用"
        hint = ""
        muted = False
        main = "—"
        if r is not None and not r.off and r.charging:
            label = "Estimated full charge" if en else "预计充满"
            if r.level is not None and r.level >= 100:
                label = "Charging status" if en else "充电状态"
                main = "Fully charged" if en else "已充满"
                hint = "Connected to power" if en else "已连接电源"
            else:
                # 刚插电时只有一两个采样点，尚不足以外推；明确显示正在估算，
                # 不再把“正在充电”这个状态词放到“预计充满”的数值位置。
                main = "Estimating…" if en else "正在估算…"
                hint = ("Collecting charging readings. An estimate will appear shortly."
                        if en else "正在采集充电数据，稍后显示预计时间。")
                muted = True
                try:
                    charge = rt.estimate_charge(history, r)
                    if charge is not None and charge.reliable:
                        muted = False
                        if en:
                            main = _format_remaining_en(charge.hours) + " to full"
                            hint = _source_hint_en(charge)
                        else:
                            main = rt.format_remaining(charge.hours) + "后充满"
                            hint = _clean_hint(rt.source_hint(charge))
                        if not hint:
                            hint = "estimated from the current charging rate" if en else "按本次充电速度推算"
                except Exception as exc:  # pragma: no cover
                    _log("估算充满时间失败: %r" % (exc,))
                    muted = True
        elif r is not None and not r.off:
            try:
                est = rt.estimate_remaining(history, r, self.watcher.baseline(r.pid))
            except Exception as exc:  # pragma: no cover
                _log("估算可用时间失败: %r" % (exc,))
                est = None
            if est is None:
                main = "Not enough data" if en else "数据不足"
                muted = True
            else:
                if en:
                    main = _format_remaining_en(est)
                    hint = _source_hint_en(est)
                else:
                    main = rt.format_remaining(est)
                    hint = _clean_hint(rt.source_hint(est).strip("（）()"))
        elif r is not None and r.off:
            main = "Device is off" if en else "设备已关闭"
            muted = True
        else:
            muted = True

        approx, rest = "", main
        if en:
            if main.startswith("~"):
                approx, rest = "~", main[1:].lstrip()
            if main in ("—", "Not enough data", "Estimating…", "Device is off"):
                muted = True
        else:
            if main.startswith("约 "):
                approx, rest = "约", main[2:]
            if main in ("—", "数据不足", "正在估算…", "设备已关闭"):
                muted = True
        return {"label": label, "text": main, "approx": approx, "rest": rest,
                "hint": hint, "muted": muted}

    # ---- DPI / 规格 ------------------------------------------------------ #
    def _dpi_payload(self, info: Optional[dict], lang: str = "zh-CN") -> dict:
        en = lang == "en-US"
        dev = (info or {}).get("data") or {}
        dpi_state = (info or {}).get("dpi") or {}
        profiles = dev.get("profiles") or []
        dpi = None
        for p in profiles:
            if p.get("guid") == dev.get("activeProfile"):
                dpi = p.get("dpiStages")
                break
        if dpi is None and profiles:
            dpi = profiles[0].get("dpiStages")
        snap_when = (info or {}).get("when")
        state_when = dpi_state.get("when")
        use_state = (dpi_state.get("active") is not None
                     and (snap_when is None or state_when is None or state_when >= snap_when))
        if use_state:
            active = int(dpi_state["active"])
            stages = dpi_state.get("stages") or (dpi or {}).get("stages") or []
        else:
            active = int((dpi or {}).get("active") or 1)
            stages = (dpi or {}).get("stages") or []
        when = state_when if use_state else snap_when
        if not stages:
            return {"available": False, "note": "", "updated": "", "stages": [], "active": 0}
        out = []
        for i, st in enumerate(stages[:5]):
            gx, gy = st.get("x"), st.get("y")
            value = str(gx) if gx == gy else "%s×%s" % (gx, gy)
            out.append({"value": value, "hidden": not st.get("visible", True),
                        "active": (i + 1) == active})
        updated = ""
        if when is not None:
            try:
                updated = ("Updated " if en else "更新于 ") + when.strftime("%H:%M:%S")
            except Exception:
                updated = ""
        note = ("Stage %d of %d" % (active, len(stages))) if en else ("当前第 %d 档 · 共 %d 档" % (active, len(stages)))
        return {"available": True, "active": active, "note": note, "updated": updated, "stages": out}

    @staticmethod
    def _polling_text(info: Optional[dict], lang: str = "zh-CN") -> str:
        en = lang == "en-US"
        pol = ((info or {}).get("polling") or {})
        rate = pol.get("pollingRateWireless") or pol.get("pollingRate")
        if not rate:
            return "—"
        try:
            text = "%d Hz" % int(rate)
        except (TypeError, ValueError):
            text = "%s Hz" % rate
        extra = pol.get("inGamePollingRate")
        if isinstance(extra, dict) and extra.get("state"):
            more = extra.get("wireless") or extra.get("wired")
            if more:
                try:
                    text += ((" · in-game %d Hz" if en else " · 游戏内 %d Hz") % int(more))
                except (TypeError, ValueError):
                    pass
        return text

    def _specs_payload(self, info: Optional[dict], lang: str = "zh-CN") -> list:
        en = lang == "en-US"
        dev = (info or {}).get("data") or {}
        fw = ((dev.get("firmwareInfo") or {}).get("currentFWVersion") or "—")
        mn, mx = dev.get("minDPI"), dev.get("maxDPI")
        rng = "%s ~ %s" % (mn, mx) if mn and mx else "—"
        step = dev.get("dpiStep")
        if en:
            axes = "X/Y independent" if dev.get("supportXYDPI") else "X/Y linked"
        else:
            axes = "X/Y 独立" if dev.get("supportXYDPI") else "X/Y 联动"
        profiles = dev.get("profiles") or []
        active_name = next((p.get("name") for p in profiles
                            if p.get("guid") == dev.get("activeProfile")), None)
        src = os.path.basename((info or {}).get("path", ""))
        if not info:
            conn = "—"
        elif dev.get("useBle"):
            conn = "Bluetooth" if en else "蓝牙"
        elif "1E0B8ED0" in src:
            conn = "USB wired" if en else "USB 有线"
        else:
            conn = "2.4 GHz wireless receiver" if en else "2.4GHz 无线接收器"
        if en:
            rows = [("Firmware", fw), ("Polling rate", self._polling_text(info, lang)),
                    ("DPI range", rng), ("DPI step", ("%s · %s" % (step, axes)) if step else axes),
                    ("Connection", conn), ("Active profile", active_name or "—")]
        else:
            rows = [("固件版本", fw), ("报告率", self._polling_text(info, lang)),
                    ("DPI 范围", rng), ("DPI 步进", ("%s · %s" % (step, axes)) if step else axes),
                    ("连接方式", conn), ("当前配置", active_name or "—")]
        return [{"k": k, "v": str(v)} for k, v in rows]

    # ---- 使用时间与耗电 -------------------------------------------------- #
    def _usage_payload(self, info: Optional[dict], history: list, pid: Optional[str], lang: str = "zh-CN") -> dict:
        day = self._usage_day(info, history, pid, lang)
        cycle = self._usage_cycle(history, lang)
        return {"day": day, "cycle": cycle}

    def _usage_day(self, info: Optional[dict], history: list, pid: Optional[str], lang: str = "zh-CN") -> dict:
        en = lang == "en-US"
        # 与旧面板 _draw_usage 同一口径：今天 / 昨天 / 前 7 天均值 / 再前 7 天均值。
        try:
            rows = rt.daily_usage(pid, 21)
        except Exception as exc:  # pragma: no cover
            _log("读取使用时长失败: %r" % (exc,))
            rows = []
        by_day = {d: h for d, h, _since, _est in rows}
        today = datetime.now().date()
        today_h = by_day.get(today, 0.0)
        yest_h = by_day.get(today - timedelta(days=1), 0.0)
        last7 = [by_day.get(today - timedelta(days=i), 0.0) for i in range(1, 8)]
        prev7 = [by_day.get(today - timedelta(days=i), 0.0) for i in range(8, 15)]
        avg7 = sum(last7) / 7.0
        avg_prev = sum(prev7) / 7.0
        prev_days = sum(1 for h in prev7 if h > 0.05)

        def short(hours: float) -> str:
            if hours <= 0.05:
                return "—"
            if hours < 10:
                return "%.1f h" % hours
            return "%.0f h" % round(hours)

        if en:
            cells = [("Today", today_h), ("Yesterday", yest_h), ("7-day avg", avg7),
                     ("Last-week avg", avg_prev if prev_days >= 4 else 0.0)]
        else:
            cells = [("今天", today_h), ("昨天", yest_h), ("7 日均", avg7),
                     ("上周均", avg_prev if prev_days >= 4 else 0.0)]
        metrics = []
        for i, (label, hours) in enumerate(cells):
            num, unit = _split_value(short(hours))
            metrics.append({"label": label, "num": num, "unit": unit,
                            "highlight": i == 0 and hours > 0})
        parts = []
        if en:
            if yest_h > 0.05:
                diff = today_h - yest_h
                parts.append("%.1f h %s than yesterday" % (abs(diff), "more" if diff >= 0 else "less"))
            if avg7 > 0.05:
                diff = today_h - avg7
                parts.append("%.1f h %s than the 7-day average" % (abs(diff), "more" if diff >= 0 else "less"))
            elif avg_prev > 0.05:
                parts.append("Last week's average: %.1f h" % avg_prev)
        else:
            if yest_h > 0.05:
                diff = today_h - yest_h
                parts.append("今天比昨天%s %.1f 小时" % ("多" if diff >= 0 else "少", abs(diff)))
            if avg7 > 0.05:
                diff = today_h - avg7
                parts.append("比 7 日均%s %.1f 小时" % ("多" if diff >= 0 else "少", abs(diff)))
            elif avg_prev > 0.05:
                parts.append("上周同期日均 %.1f 小时" % avg_prev)
        note = " · ".join(parts)

        # 最近 7 天每日掉电柱状图 + 与上周对比的说明：直接复用旧面板整理好的 week_rows。
        week, prev = (), ()
        try:
            import device_panel as dp
            week, prev = dp.week_rows(history, pid, 14)
        except Exception as exc:  # pragma: no cover
            _log("统计最近 7 天耗电失败: %r" % (exc,))
        # 2.0.3：旧 Tk 面板悬停某天时末尾会显示当天实际速率（掉电% / 在用小时）。
        # Web 版此前只显示掉电和在用时长，把今天的速率放回默认摘要，并保留在每天/每根柱子的悬浮里。
        today_rate = None
        for day, drop, day_hours, _sampled in week:
            if day == today and drop > 0 and day_hours > 0:
                today_rate = drop / float(day_hours)
                break
        if today_rate is not None:
            if en:
                parts.insert(0, "Today: %.1f %%/h" % today_rate)
            else:
                parts.insert(0, "今日速率 %.1f %%/h" % today_rate)
            note = " · ".join(parts)
        total = sum(d for _, d, _, _ in week)
        prev_total = sum(d for _, d, _, _ in prev)
        hours = sum(h for _, _, h, _ in week)
        prev_hours = sum(h for _, _, h, _ in prev)
        if en:
            week_note = "%d%% total drop" % total
            if hours > 0:
                week_note += " · avg %.1f %%/h" % (total / hours)
            if prev_total > 0 and prev_hours > 0:
                delta = (total - prev_total) / float(prev_total) * 100.0
                week_note += " · %d%% %s than last week" % (abs(int(round(delta))), "faster" if delta >= 0 else "slower")
        else:
            week_note = "共掉 %d%%" % total
            if hours > 0:
                week_note += " · 日均 %.1f %%/h" % (total / hours)
            if prev_total > 0 and prev_hours > 0:
                delta = (total - prev_total) / float(prev_total) * 100.0
                week_note += " · 比上周%s %d%%" % ("快" if delta >= 0 else "慢", abs(int(round(delta))))
        bars = []
        if total > 0:
            for i, (day, drop, day_hours, sampled) in enumerate(week):
                if en:
                    tip = "%s · dropped %d%%" % (day.strftime("%m-%d"), int(drop))
                    if day_hours > 0:
                        tip += " · in use %.1f h" % day_hours
                    if drop > 0 and day_hours > 0:
                        tip += " (%.1f %%/h%s)" % (drop / float(day_hours),
                                                    ", estimated" if not sampled else "")
                else:
                    tip = "%s · 掉电 %d%%" % (day.strftime("%m-%d"), int(drop))
                    if day_hours > 0:
                        tip += " · 在用 %.1f 小时" % day_hours
                    if drop > 0 and day_hours > 0:
                        tip += "（%.1f %%/h%s）" % (drop / float(day_hours),
                                                    "，估算" if not sampled else "")
                bars.append({"label": day.strftime("%d"), "drop": int(drop),
                             "current": i == len(week) - 1, "tip": tip})
        return {"week_note": week_note, "metrics": metrics, "note": note, "bars": bars}

    def _usage_cycle(self, history: list, lang: str = "zh-CN") -> dict:
        en = lang == "en-US"
        try:
            rows = rt.charge_cycles(history, 8)
        except Exception as exc:  # pragma: no cover
            _log("统计充电轮失败: %r" % (exc,))
            rows = []
        norm = []
        for st, ended, drop, low in rows or []:
            if not isinstance(st, datetime):
                st = datetime.fromisoformat(str(st))
            if not isinstance(ended, datetime):
                ended = datetime.fromisoformat(str(ended))
            norm.append((st, ended, int(drop), int(low)))
        fmt_span = _fmt_span_en if en else _fmt_span
        if not norm:
            if en:
                labels = ("Current drop", "Current duration", "Previous drop", "Previous duration")
                empty = "No complete charge cycles yet (available after two full charges)"
            else:
                labels = ("本轮掉电", "本轮时长", "上轮掉电", "上轮时长")
                empty = "还没有完整的充电轮（充满两次之后才有）"
            dash = [{"label": labels[0], "num": "—", "unit": "", "highlight": False},
                    {"label": labels[1], "num": "—", "unit": "", "highlight": False},
                    {"label": labels[2], "num": "—", "unit": "", "highlight": False},
                    {"label": labels[3], "num": "—", "unit": "", "highlight": False}]
            return {"week_note": "", "metrics": dash, "highlight_today": False, "note": empty, "bars": []}

        def span(row):
            return (row[1] - row[0]).total_seconds() / 3600.0

        cur = norm[-1]
        prev = norm[-2] if len(norm) > 1 else None
        labels = ("Current drop", "Current duration", "Previous drop", "Previous duration") if en else ("本轮掉电", "本轮时长", "上轮掉电", "上轮时长")
        metrics = [
            {"label": labels[0], "num": str(cur[2]), "unit": "%", "highlight": False},
            {"label": labels[1], "num": _split_value(fmt_span(span(cur)))[0],
             "unit": _split_value(fmt_span(span(cur)))[1], "highlight": False},
            {"label": labels[2], "num": str(prev[2]) if prev else "—",
             "unit": "%" if prev else "", "highlight": False},
            {"label": labels[3], "num": _split_value(fmt_span(span(prev)))[0] if prev else "—",
             "unit": _split_value(fmt_span(span(prev)))[1] if prev else "", "highlight": False},
        ]
        total_drop = sum(r[2] for r in norm)
        total_hours = sum(span(r) for r in norm) or 1.0
        if en:
            note = "%d cycles · avg %.2f %%/h (wall clock, includes sleep)" % (len(norm), total_drop / total_hours)
        else:
            note = "共 %d 轮 · 平均 %.2f %%/h（墙钟，含休眠）" % (len(norm), total_drop / total_hours)
        spans = [max(1.0, span(r)) for r in norm[-7:]]
        shown = norm[-7:]
        shown_drop = sum(r[2] for r in shown)
        if en:
            week_note = "%d cycles · avg %s/cycle · %d%% total drop" % (
                len(shown), fmt_span(sum(spans) / len(spans)), shown_drop)
        else:
            week_note = "共 %d 轮 · 平均 %s/轮 · 共掉 %d%%" % (
                len(shown), fmt_span(sum(spans) / len(spans)), shown_drop)
        bars = []
        for st, en_time, drop, low in shown:
            if en:
                tip = "%s → %s · dropped %d%% · low %d%% · %s" % (
                    st.strftime("%m-%d %H:%M"), en_time.strftime("%m-%d %H:%M"), drop, low, fmt_span(span((st, en_time, drop, low))))
            else:
                tip = "%s → %s · 掉电 %d%% · 最低 %d%% · %s" % (
                    st.strftime("%m-%d %H:%M"), en_time.strftime("%m-%d %H:%M"), drop, low, fmt_span(span((st, en_time, drop, low))))
            bars.append({"label": st.strftime("%m/%d"), "drop": drop, "current": False, "tip": tip})
        return {"week_note": week_note, "metrics": metrics, "note": note, "bars": bars}

    # ---- 更新说明 -------------------------------------------------------- #
    def _whats_new_payload(self, lang: str = "zh-CN") -> Optional[dict]:
        try:
            import whats_new
            cfg = rt.load_config()
            version = str(rt.APP_VERSION)
            if str(cfg.get("seen_version") or "") == version:
                return None
            if lang == "en-US" and version in WHATS_NEW_EN:
                items = WHATS_NEW_EN[version]
            else:
                items = whats_new.for_version(version)
            if not items:
                whats_new.mark_seen(version)
                return None
            return {"version": version,
                    "items": [{"name": name, "bullets": list(bullets)} for name, bullets in items]}
        except Exception as exc:  # pragma: no cover
            _log("读取更新说明失败: %r" % (exc,))
            return None

    def dismiss_whats_new(self) -> bool:
        try:
            import whats_new
            whats_new.mark_seen(str(rt.APP_VERSION))
            return True
        except Exception as exc:  # pragma: no cover
            _log("记录更新说明已读失败: %r" % (exc,))
            return False

    # ---- 外观设置：读取 / 校验 / 立即保存 --------------------------------- #
    @staticmethod
    def _default_values(styles: list, accents: list, widgets: list,
                        widget_default: str = DEFAULT_WIDGET_ICON_STYLE) -> dict:
        """外观/状态色的出厂默认（恢复默认只重置这一组）。"""
        defaults = getattr(rt, "DEFAULT_CONFIG", None)
        if not isinstance(defaults, dict):
            defaults = {}
        style_keys = [k for k, _ in styles]
        accent_keys = [a["key"] for a in accents]
        widget_keys = [k for k, _ in widgets]
        tp = _theme_palette_module()
        low_keys = [a["key"] for a in _status_catalog("low")] or ["iris", "aqua", "sky"]
        high_keys = [a["key"] for a in _status_catalog("critical")] or ["magenta", "violet", "tangerine"]

        def pick(key, allowed, fallback):
            value = defaults.get(key, fallback)
            if isinstance(value, str) and value in allowed:
                return value
            return fallback if fallback in allowed else allowed[0]

        def flag(key, fallback):
            value = defaults.get(key, fallback)
            return value if type(value) is bool else fallback

        low_default = str(getattr(tp, "DEFAULT_LOW", "iris") or "iris")
        high_default = str(getattr(tp, "DEFAULT_CRITICAL", "magenta") or "magenta")
        return {
            "icon_style": pick("icon_style", style_keys, "tile"),
            "icon_accent": pick("icon_accent", accent_keys, "mint"),
            "icon_hide_bg": flag("icon_hide_bg", True),
            "taskbar_widget": flag("taskbar_widget", True),
            "widget_icon_style": widget_default if widget_default in widget_keys else widget_keys[0],
            # 偏低 / 告急只从冷色→玫红系里取默认，不再回退到黄/红。
            "status_low": low_default if low_default in low_keys else low_keys[0],
            "status_critical": high_default if high_default in high_keys else high_keys[0],
        }

    @staticmethod
    def _general_defaults() -> dict:
        defaults = getattr(rt, "DEFAULT_CONFIG", None)
        if not isinstance(defaults, dict):
            defaults = {}
        out = {}
        for key in GENERAL_BOOL_KEYS:
            value = defaults.get(key, True)
            out[key] = value if type(value) is bool else True
        out["language"] = "zh-CN"
        out["device"] = "auto"
        return out

    @staticmethod
    def _values_from_config(cfg: dict, defaults: dict, allowed: dict) -> dict:
        """只把合法的值交给前端；配置里偶发的脏值按默认值显示，不改文件。"""
        values = {}
        bool_keys = set(GENERAL_BOOL_KEYS) | {"icon_hide_bg", "taskbar_widget"}
        for key in SETTINGS_KEYS:
            raw = cfg.get(key, defaults[key])
            if key in bool_keys:
                values[key] = raw if type(raw) is bool else defaults[key]
            elif key == "device":
                values[key] = raw if (isinstance(raw, str) and raw in allowed["device"]) else "auto"
            elif isinstance(raw, str) and raw in allowed[key]:
                values[key] = raw
            else:
                values[key] = defaults[key]
        return values

    @staticmethod
    def _validate_setting(key, value, mod) -> None:
        if not isinstance(key, str) or key not in SETTINGS_KEYS:
            raise _SettingsError("不支持的设置项")
        if key == "icon_style":
            allowed = [k for k, _ in _style_catalog(mod)]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的图标样式")
        elif key == "icon_accent":
            allowed = [a["key"] for a in _accent_catalog(mod)]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的强调色")
        elif key == "widget_icon_style":
            allowed = [str(k) for k, _ in _widget_style_catalog()[0]]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的小组件图标样式")
        elif key == "status_low":
            allowed = [a["key"] for a in _status_catalog("low")]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的偏低电量状态色")
        elif key == "status_critical":
            allowed = [a["key"] for a in _status_catalog("critical")]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的告急电量状态色")
        elif key == "language":
            allowed = [k for k, _ in LANGUAGE_OPTIONS]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("不支持的语言")
        elif key == "device":
            allowed = [d["key"] for d in _devices_payload()]
            if not isinstance(value, str) or value not in allowed:
                raise _SettingsError("指定的设备当前不可用")
        elif key in (set(GENERAL_BOOL_KEYS) | {"icon_hide_bg", "taskbar_widget"}):
            if type(value) is not bool:
                raise _SettingsError("设置项「%s」只能是开或关" % key)

    def _preview_uri(self, mod, style: str, accent: str, hide_bg: bool) -> str:
        key = (style, accent, hide_bg)
        cached = self._preview_cache.get(key)
        if cached is not None:
            return cached
        if mod is None:
            return ""
        try:
            image = mod.render(style, _PREVIEW_LEVEL, False, _PREVIEW_SIZE,
                               accent, hide_bg, light=False)
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception as exc:  # 预览失败不拖垮整个设置面板
            _log("生成图标预览失败 %s/%s/%s: %r" % (style, accent, hide_bg, exc))
            return ""
        self._preview_cache[key] = uri
        return uri

    def _settings_payload(self, cfg: dict, mod) -> dict:
        styles = _style_catalog(mod)
        accents = _accent_catalog(mod)
        widgets, widget_default = _widget_style_catalog()
        lows = _status_catalog("low")
        highs = _status_catalog("critical")
        defaults = self._default_values(styles, accents, widgets, widget_default)
        defaults.update(self._general_defaults())
        devices = _devices_payload()
        allowed = {
            "icon_style": {k for k, _ in styles},
            "icon_accent": {a["key"] for a in accents},
            "widget_icon_style": {k for k, _ in widgets},
            "status_low": {a["key"] for a in lows},
            "status_critical": {a["key"] for a in highs},
            "language": {k for k, _ in LANGUAGE_OPTIONS},
            "device": {d["key"] for d in devices},
        }
        values = self._values_from_config(cfg, defaults, allowed)
        widget_effects = _widget_style_effects(widgets)
        return {
            "ok": True,
            "locale": values["language"],
            "values": values,
            "styles": [{"key": key, "label": label,
                        "preview": self._preview_uri(mod, key, values["icon_accent"],
                                                     values["icon_hide_bg"])}
                       for key, label in styles],
            # 强调色目录/实际主题色来自 theme_palette；图标预览仍由 icon_styles 绘制。
            "accents": [dict(a) for a in accents],
            "status_low_options": [dict(a) for a in lows],
            "status_critical_options": [dict(a) for a in highs],
            "palette": _palette_for(cfg),
            "languages": [{"key": k, "label": v} for k, v in LANGUAGE_OPTIONS],
            "widget_styles": [{"key": key, "label": label} for key, label in widgets],
            # 2.0.2 WYSIWYG：每种任务栏样式实际读取哪些图标键。widget_effects 是规范名，
            # effects 作为同内容别名，旧前端会忽略这些新增字段。
            "widget_effects": widget_effects,
            "effects": {key: dict(eff) for key, eff in widget_effects.items()},
            "tray_effects": dict(TRAY_EFFECTS),
            "system": {"autostart": _autostart_state()},
            "devices": devices,
            "about": dict(ABOUT_INFO, version=str(rt.APP_VERSION)),
        }

    @staticmethod
    def _preserve_unknown_keys(cfg: dict) -> dict:
        """rt.load_config 只认识内置键；写回前把配置文件里更超前的自定义键带上。

        仅在真正使用 razer_tray 的读写函数时做（测试替换掉这两个函数时不碰磁盘）。
        """
        if (getattr(rt.load_config, "__module__", "") != "razer_tray"
                or getattr(rt.save_config, "__module__", "") != "razer_tray"):
            return cfg
        path = getattr(rt, "CONFIG_FILE", None)
        if not path:
            return cfg
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return cfg
        if isinstance(raw, dict):
            for key, value in raw.items():
                if key not in cfg:
                    cfg[key] = value
        return cfg

    def _write_appearance(self, updates: dict, mod) -> dict:
        cfg = rt.load_config()
        if not isinstance(cfg, dict):
            raise _SettingsError("读取配置失败")
        cfg = self._preserve_unknown_keys(dict(cfg))
        for key, value in updates.items():
            cfg[key] = value
        try:
            result = rt.save_config(cfg)
        except Exception as exc:
            raise _SettingsError("保存失败：无法写入配置文件（%s）" % exc) from exc
        if result is False:
            raise _SettingsError("保存失败：无法写入配置文件")
        # save_config 在真实磁盘错误时只写日志不抛异常，所以回读一遍确认真的落盘。
        fresh = rt.load_config()
        if not isinstance(fresh, dict):
            raise _SettingsError("保存失败：无法重新读取配置")
        payload = self._settings_payload(fresh, mod)
        if any(payload["values"].get(k) != v for k, v in updates.items()):
            raise _SettingsError("保存失败：配置未能写入，请检查数据目录是否可写")
        saved_at = int(time.time() * 1000)
        self._saved_at = saved_at
        payload["saved_at"] = saved_at
        return payload

    def get_settings(self) -> dict:
        try:
            with self._lock:
                mod = _icon_styles_module()
                cfg = rt.load_config()
                if not isinstance(cfg, dict):
                    raise RuntimeError("配置格式不正确")
                payload = self._settings_payload(cfg, mod)
                if self._saved_at is not None:
                    payload["saved_at"] = self._saved_at
                return payload
        except Exception as exc:
            _log("读取外观设置失败: %r" % (exc,))
            return {"ok": False, "error": "读取外观设置失败：%s" % exc}

    def set_setting(self, key, value) -> dict:
        try:
            with self._lock:
                mod = _icon_styles_module()
                self._validate_setting(key, value, mod)
                return self._write_appearance({key: value}, mod)
        except _SettingsError as exc:
            _log("外观设置未保存: %s" % exc)
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # pragma: no cover - 磁盘/权限等意外错误
            _log("保存外观设置失败: %r\n%s" % (exc, traceback.format_exc()))
            return {"ok": False, "error": "保存失败：%s" % exc}

    def reset_settings(self) -> dict:
        """只把 7 个外观/状态色键恢复默认；语言、通用设置、设备与其它配置一律保留。"""
        try:
            with self._lock:
                mod = _icon_styles_module()
                styles = _style_catalog(mod)
                accents = _accent_catalog(mod)
                widgets, widget_default = _widget_style_catalog()
                updates = self._default_values(styles, accents, widgets, widget_default)
                return self._write_appearance(updates, mod)
        except _SettingsError as exc:
            _log("恢复默认外观未保存: %s" % exc)
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # pragma: no cover
            _log("恢复默认外观失败: %r\n%s" % (exc, traceback.format_exc()))
            return {"ok": False, "error": "保存失败：%s" % exc}

    def set_autostart(self, enabled) -> dict:
        """开机自启开关：复用 razer_tray 现有逻辑，校验生效结果；失败返回错误而不假成功。"""
        if type(enabled) is not bool:
            return {"ok": False, "error": "开机自动启动只能是开或关"}
        with self._lock:
            try:
                before = _autostart_state()
                if enabled == before:
                    return {"ok": True, "autostart": before, "changed": False}
                toggle = getattr(rt, "toggle_autostart", None)
                if callable(toggle):
                    toggle()
                else:
                    setter = getattr(rt, "set_autostart", None)
                    if not callable(setter):
                        raise RuntimeError("当前版本不支持修改开机自启")
                    setter(enabled)
                    for name, on in (("clear_startup_block", False), ("clear_startup_folder_block", False),
                                     ("write_startup_cmd", enabled), ("remove_startup_cmd", not enabled)):
                        fn = getattr(rt, name, None)
                        if callable(fn):
                            try:
                                fn()
                            except Exception:
                                pass
                    marker = getattr(rt, "_set_autostart_marker", None)
                    if callable(marker):
                        try:
                            marker("1" if enabled else "0")
                        except Exception:
                            pass
                after = _autostart_state()
                if after != enabled:
                    raise RuntimeError("系统未接受开机自启更改")
                return {"ok": True, "autostart": after, "changed": True}
            except Exception as exc:
                _log("设置开机自启失败: %r" % (exc,))
                return {"ok": False, "error": "设置开机自动启动失败：%s" % exc}

    def open_github(self) -> bool:
        """只打开常量里的项目主页，不接受任意 URL。"""
        url = str(ABOUT_INFO.get("github") or "")
        if url != GITHUB_URL or not url.startswith("https://github.com/IchigayaAr1sa/RazerBatteryTray"):
            _log("拒绝打开非白名单链接")
            return False
        try:
            if webbrowser.open(url, new=2):
                return True
        except Exception as exc:
            _log("默认浏览器打开 GitHub 失败，尝试系统回退: %r" % (exc,))
        try:
            starter = getattr(os, "startfile", None)
            if callable(starter):
                starter(url)
                return True
        except Exception as exc:
            _log("打开 GitHub 失败: %r" % (exc,))
        return False

    # ---- 对外：完整状态 -------------------------------------------------- #
    def snapshot(self) -> dict:
        with self._lock:
            try:
                return self._snapshot()
            except Exception as exc:  # pragma: no cover
                _log("生成界面状态失败: %r\n%s" % (exc, traceback.format_exc()))
                return {"ok": False, "error": str(exc), "version": rt.APP_VERSION}

    def _snapshot(self) -> dict:
        try:
            cfg_now = rt.load_config()
            lang = "en-US" if isinstance(cfg_now, dict) and str(cfg_now.get("language") or "") == "en-US" else "zh-CN"
        except Exception:
            lang = "zh-CN"
        en = lang == "en-US"
        info = self._device_info()
        dev = (info or {}).get("data") or {}
        r = self.watcher.reading
        try:
            history = list(self.watcher.history or [])
        except Exception as exc:  # pragma: no cover
            _log("读取电量历史失败: %r" % (exc,))
            history = []
        try:
            pid = r.pid if (r is not None and r.pid) else None
            if pid is None:
                pid = rt.active_product_id()
            if pid is None:
                pid = dev.get("productId")
            pid = str(pid) if pid else None
        except Exception:
            pid = None

        name, subtitle = self._device_copy(info, lang)
        battery = self._battery_payload(r, lang)
        estimate = self._estimate_payload(r, history, lang)
        raw_history = []
        for when, level in history:
            try:
                raw_history.append([int(when.timestamp() * 1000), int(level)])
            except Exception:
                continue
        photo = self._product_image(dev)
        source_file = os.path.basename((info or {}).get("path") or "")
        if en:
            foot = ("Source: Synapse logs · refreshes every 1.5 s" if info else "No Razer Synapse 4 device logs found")
        else:
            foot = ("数据源 Synapse 日志 · 每 1.5 秒刷新" if info else "未找到 Razer Synapse 4 的设备日志")
        state = {
            "ok": True,
            "version": str(rt.APP_VERSION),
            "locale": lang,
            "generated_at": int(time.time() * 1000),
            "device": {"name": name, "subtitle": subtitle, "pid": pid or ""},
            "battery": battery,
            "estimate": estimate,
            "product_image": photo,
            "history": raw_history,
            "dpi": self._dpi_payload(info, lang),
            "specs": self._specs_payload(info, lang),
            "usage": self._usage_payload(info, history, pid, lang),
            "source_file": source_file,
            "footer": foot,
            "whats_new": self._whats_new_payload(lang) if not self._closed else None,
        }
        # 托盘 --settings 拉起时只请求一次：首帧为 True，之后（含轮询）恒为 False，
        # 用户关掉浮层后不会在下一轮 get_state 又被弹回来。
        state["open_appearance"] = False
        if self._open_appearance and not self._closed:
            self._open_appearance = False
            state["open_appearance"] = True
        return state


class PanelApi:
    """pywebview 暴露给 JS 的桥：状态查询 + 操作 + 外观设置 + 无边框窗口控制。"""

    def __init__(self, service: PanelService):
        # 属性名以下划线开头：pywebview 会把 js_api 的公开属性当 API 递归暴露，
        # 之前 self._service / self._window 让它一路遍历到 pythonnet 的 COM 代理上刷错误日志。
        self._service = service
        self._window = None
        self._hwnd = None

    def bind(self, window) -> None:
        self._window = window
        try:
            self._hwnd = int(window.native.Handle.ToInt64())
        except Exception:
            self._hwnd = None

    def _handle(self):
        if self._hwnd is None and self._window is not None:
            try:
                self._hwnd = int(self._window.native.Handle.ToInt64())
            except Exception:
                pass
        return self._hwnd

    def get_state(self) -> dict:
        return self._service.snapshot()

    def refresh(self) -> bool:
        self._service.invalidate_info()
        try:
            self._service.watcher.refresh()
        except Exception as exc:  # pragma: no cover
            _log("请求刷新失败: %r" % (exc,))
        return True

    # 外观设置：面板里的浮层直接用这几个方法，不再拉起独立的 Tk 窗口。
    def get_settings(self) -> dict:
        return self._service.get_settings()

    def set_setting(self, key, value) -> dict:
        return self._service.set_setting(key, value)

    def reset_settings(self) -> dict:
        return self._service.reset_settings()

    def set_autostart(self, enabled) -> dict:
        return self._service.set_autostart(enabled)

    def open_github(self) -> bool:
        return self._service.open_github()

    def open_synapse(self) -> bool:
        try:
            cb = self._service.on_open_synapse or rt.open_synapse
            threading.Thread(target=cb, name="web-panel-open-synapse", daemon=True).start()
            return True
        except Exception as exc:  # pragma: no cover
            _log("打开 Synapse 失败: %r" % (exc,))
            return False

    def dismiss_whats_new(self) -> bool:
        return self._service.dismiss_whats_new()

    def report_client_error(self, message) -> bool:
        try:
            _log("界面脚本: " + str(message)[:600])
        except Exception:
            pass
        return True

    # ---- 无边框窗口：拖动 / 最小化 / 最大化 / 关闭 ------------------------ #
    def begin_drag(self) -> bool:
        """保留旧桥接方法供兼容；2.0.3 起实际拖动改由前端 mousemove + move_window()。

        旧实现 ReleaseCapture()+SendMessage(WM_NCLBUTTONDOWN,HTCAPTION) 在
        WebView2/pywebview 的跨线程 API 回调里没有鼠标捕获，实机完全不动。
        """
        return bool(self._handle())

    def move_window(self, x, y) -> bool:
        """把窗口移到屏幕逻辑坐标 (x,y)。供前端按住页面拖动时逐帧调用。"""
        win = self._window
        if win is None:
            return False
        try:
            ix, iy = int(round(float(x))), int(round(float(y)))
        except (TypeError, ValueError, OverflowError):
            return False
        if not (-32768 <= ix <= 32767 and -32768 <= iy <= 32767):
            return False
        try:
            win.move(ix, iy)
            return True
        except Exception as exc:  # pragma: no cover
            _log("窗口拖动失败: %r" % (exc,))
            return False

    def minimize_window(self) -> bool:
        try:
            self._window.minimize()
            return True
        except Exception as exc:  # pragma: no cover
            _log("最小化失败: %r" % (exc,))
            return False

    def toggle_maximize(self) -> dict:
        hwnd = self._handle()
        try:
            if hwnd:
                user32 = ctypes.windll.user32
                zoomed = bool(user32.IsZoomed(ctypes.c_void_p(hwnd)))
                user32.ShowWindow(ctypes.c_void_p(hwnd), 9 if zoomed else 3)  # SW_RESTORE / SW_MAXIMIZE
                return {"maximized": not zoomed}
            if getattr(self._window.state, "maximized", False):
                self._window.restore()
                return {"maximized": False}
            self._window.maximize()
            return {"maximized": True}
        except Exception as exc:  # pragma: no cover
            _log("最大化切换失败: %r" % (exc,))
            return {"maximized": False}

    def close_window(self) -> bool:
        try:
            self._service._closed = True  # noqa: SLF001
            self._window.destroy()
            return True
        except Exception as exc:  # pragma: no cover
            _log("关闭面板失败: %r" % (exc,))
            return False


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _place_panel(window) -> None:
    """把无边框窗口放到主屏工作区中央，并按系统 DPI 设成设计尺寸。

    pywebview 在 125% 缩放的机器上创建时的宽高会被 WinForms 自动缩放算两遍；
    这里等窗口显示后用 Win32 再定一次大小和位置，CSS 里的 1000×912 才和设计稿一致。
    """
    try:
        user32 = ctypes.windll.user32
        hwnd = int(window.native.Handle.ToInt64())
        try:
            dpi = int(user32.GetDpiForWindow(ctypes.c_void_p(hwnd))) or 96
        except Exception:
            dpi = 96
        scale = max(1.0, dpi / 96.0)
        want_w, want_h = int(round(PANEL_W * scale)), int(round(PANEL_H * scale))
        work = _RECT()
        if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):  # SPI_GETWORKAREA
            sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
            work.left, work.top, work.right, work.bottom = 0, 0, sw, sh
        ww, wh = work.right - work.left, work.bottom - work.top
        x = work.left + max(0, (ww - want_w) // 2)
        y = work.top + max(0, (wh - want_h) // 2)
        SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
        ok = user32.SetWindowPos(ctypes.c_void_p(hwnd), 0, x, y, want_w, want_h,
                                 SWP_NOZORDER | SWP_NOACTIVATE)
        _log("窗口定位：hwnd=%s dpi=%s scale=%.3f 目标=%dx%d 位置=%d,%d 工作区=%dx%d ok=%s"
             % (hwnd, dpi, scale, want_w, want_h, x, y, ww, wh, bool(ok)))
    except Exception as exc:  # pragma: no cover
        _log("窗口定位失败: %r" % (exc,))


def _runtime_ready() -> bool:
    """装没装 WebView2 Runtime（pywebview 的 EdgeChromium 后端必需）。

    官方检测方式是看 EdgeUpdate 的 pv 值：64 位系统在 WOW6432Node 下，
    32 位系统在 SOFTWARE 下；HKLM 是整机安装，HKCU 是按用户安装。
    """
    try:
        import winreg
        guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        bases = (r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients",
                 r"SOFTWARE\Microsoft\EdgeUpdate\Clients")
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for base in bases:
                try:
                    with winreg.OpenKey(root, base + "\\" + guid) as k:
                        pv, _ = winreg.QueryValueEx(k, "pv")
                    if pv and str(pv) != "0.0.0.0":
                        return True
                except OSError:
                    continue
    except Exception:
        pass
    return False


def run(watcher, on_open_synapse=None, open_appearance=False) -> int:
    """在调用线程启动 WebView2 面板，窗口关闭后返回 0。失败时抛异常交给回退逻辑。

    open_appearance=True（托盘「外观设置」经 --settings 拉起）时，首帧状态带
    open_appearance=True，前端在同一窗口内自动打开外观浮层；普通 --panel 不受影响。
    """
    if os.name != "nt":
        raise RuntimeError("WebView2 面板仅支持 Windows")
    if not _runtime_ready():
        raise RuntimeError("未检测到 WebView2 Runtime")
    index = os.path.join(WEB_DIR, "index.html")
    if not os.path.exists(index):
        raise RuntimeError("缺少界面文件: %s" % index)
    import webview

    service = PanelService(watcher, on_open_synapse=on_open_synapse,
                           open_appearance=open_appearance)
    api = PanelApi(service)

    window = webview.create_window(
        "设备面板", url=index, js_api=api,
        width=PANEL_W, height=PANEL_H, frameless=True, easy_drag=False,
        shadow=True, transparent=False, background_color="#08090b",
        resizable=False, on_top=False, focus=True, confirm_close=False,
        text_select=False, zoomable=False, draggable=False,
        min_size=(PANEL_W, PANEL_H),
    )
    if window is None:
        raise RuntimeError("pywebview 创建窗口失败")
    api._window = window  # noqa: SLF001  (worker 线程里拿到 HWND 后再正式 bind)

    def worker(win):
        try:
            win.events.shown.wait(12)
            time.sleep(0.06)
            api.bind(win)
            _place_panel(win)
            _log("已打开（WebView2 / %s）" % getattr(webview, "renderer", "?"))
        except Exception as exc:  # pragma: no cover
            _log("初始化窗口失败: %r\n%s" % (exc, traceback.format_exc()))

    webview.start(worker, (window,), gui="edgechromium", debug=False, private_mode=True)
    service._closed = True  # noqa: SLF001
    _log("已关闭")
    return 0


if __name__ == "__main__":
    # 开发自检：不启动窗口，只打印一次当前状态的关键字段。
    import json
    w = rt.BatteryWatcher(read_only=True)
    w._scan()  # noqa: SLF001
    s = PanelService(w).snapshot()
    s = {k: (v if k not in ("history", "product_image") else ("<%d 点>" % len(v) if k == "history" else bool(v))) for k, v in s.items()}
    print(json.dumps(s, ensure_ascii=False, indent=2))
