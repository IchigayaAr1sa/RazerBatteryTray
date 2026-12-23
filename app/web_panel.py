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
import os
import sys
import threading
import time
import traceback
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


def _log(msg: str) -> None:
    rt.log("Web 面板: " + msg)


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


class PanelService:
    """只读数据 → 前端状态。所有对 watcher 的读取都走它现有的线程安全接口。"""

    def __init__(self, watcher, on_open_synapse=None):
        self.watcher = watcher
        self.on_open_synapse = on_open_synapse
        self._lock = threading.RLock()
        self._info = None
        self._info_at = 0.0
        self._photo_key = None
        self._photo_uri = None
        self._fetching = set()
        self._closed = False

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
    def _device_copy(info: Optional[dict]) -> tuple:
        dev = (info or {}).get("data") or {}
        names = dev.get("name") or {}
        name = names.get("zh-cn") or names.get("en") or "Razer 鼠标"
        model = (dev.get("productName") or {}).get("en") or ""
        category = (dev.get("category") or "").upper()
        if not info:
            return name, "正在读取设备信息…"
        if category == "MOUSE":
            src = os.path.basename(info.get("path") or "")
            # 有线充电会话的容器 GUID 固定含 1E0B8ED0，和规格表「连接方式」同一口径。
            if dev.get("useBle"):
                label = "蓝牙无线鼠标"
            elif "1E0B8ED0" in src:
                label = "有线电竞鼠标"
            else:
                label = "无线电竞鼠标"
        elif category == "KEYBOARD":
            label = "键盘"
        else:
            label = category.title() if category else ""
        bits = [b for b in (model, label) if b]
        return name, " · ".join(bits) or "Razer 设备"

    def _battery_payload(self, r) -> dict:
        level = None if (r is None or r.off) else int(r.level)
        charging = bool(r is not None and r.charging and not r.off)
        if level is None:
            tone = "dim"
        elif level >= 50:
            tone = "green"
        elif level >= 20:
            tone = "amber"
        else:
            tone = "red"

        if r is None:
            state, when, state_tone = "等待数据", "Synapse 未运行", "dim"
        elif r.off:
            state, when = "设备已关闭 / 未连接", r.when.strftime("最后 %m-%d %H:%M")
            state_tone = "amber" if r.stale else "dim"
        else:
            state = r.describe()
            when = "数据更新于 " + r.when.strftime("%H:%M:%S")
            state_tone = "green" if charging else tone
            if r.stale:
                state = "数据过时（%s）" % state
                when = "最后 " + r.when.strftime("%m-%d %H:%M")
                state_tone = "amber"

        if r is None:
            conn_label, conn_tone = "无数据", "idle"
        elif r.off:
            conn_label, conn_tone = "未连接", "warn"
        elif r.stale:
            conn_label, conn_tone = "数据过时", "warn"
        else:
            conn_label = "充电中" if charging else "已连接"
            conn_tone = "ok"

        return {
            "level": level,
            "charging": charging,
            "tone": tone,
            "state": state,
            "state_tone": state_tone,
            "when": when,
            "conn_label": conn_label,
            "conn_tone": conn_tone,
        }

    def _estimate_payload(self, r, history: list) -> dict:
        label = "预计可用"
        hint = ""
        muted = False
        main = "—"
        if r is not None and not r.off and r.charging:
            label = "预计充满"
            main = "正在充电"
            try:
                charge = rt.estimate_charge(history, r)
                if charge is not None and charge.reliable:
                    main = rt.format_remaining(charge.hours) + "后充满"
                    hint = _clean_hint(rt.source_hint(charge))
                    if not hint:
                        hint = "按本次充电速度推算"
                else:
                    muted = True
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
                main = "数据不足"
                muted = True
            else:
                main = rt.format_remaining(est)
                hint = _clean_hint(rt.source_hint(est).strip("（）()"))
        elif r is not None and r.off:
            main = "设备已关闭"
            muted = True
        else:
            muted = True

        approx, rest = "", main
        if main.startswith("约 "):
            approx, rest = "约", main[2:]
        if main in ("—", "数据不足", "正在充电", "设备已关闭"):
            muted = True
        return {"label": label, "text": main, "approx": approx, "rest": rest,
                "hint": hint, "muted": muted}

    # ---- DPI / 规格 ------------------------------------------------------ #
    def _dpi_payload(self, info: Optional[dict]) -> dict:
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
                updated = "更新于 " + when.strftime("%H:%M:%S")
            except Exception:
                updated = ""
        return {"available": True, "active": active,
                "note": "当前第 %d 档 · 共 %d 档" % (active, len(stages)),
                "updated": updated, "stages": out}

    @staticmethod
    def _polling_text(info: Optional[dict]) -> str:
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
                    text += " · 游戏内 %d Hz" % int(more)
                except (TypeError, ValueError):
                    pass
        return text

    def _specs_payload(self, info: Optional[dict]) -> list:
        dev = (info or {}).get("data") or {}
        fw = ((dev.get("firmwareInfo") or {}).get("currentFWVersion") or "—")
        mn, mx = dev.get("minDPI"), dev.get("maxDPI")
        rng = "%s ~ %s" % (mn, mx) if mn and mx else "—"
        step = dev.get("dpiStep")
        axes = "X/Y 独立" if dev.get("supportXYDPI") else "X/Y 联动"
        profiles = dev.get("profiles") or []
        active_name = next((p.get("name") for p in profiles
                            if p.get("guid") == dev.get("activeProfile")), None)
        src = os.path.basename((info or {}).get("path", ""))
        if not info:
            conn = "—"
        elif dev.get("useBle"):
            conn = "蓝牙"
        elif "1E0B8ED0" in src:
            conn = "USB 有线"
        else:
            conn = "2.4GHz 无线接收器"
        rows = [
            ("固件版本", fw),
            ("报告率", self._polling_text(info)),
            ("DPI 范围", rng),
            ("DPI 步进", ("%s · %s" % (step, axes)) if step else axes),
            ("连接方式", conn),
            ("当前配置", active_name or "—"),
        ]
        return [{"k": k, "v": str(v)} for k, v in rows]

    # ---- 使用时间与耗电 -------------------------------------------------- #
    def _usage_payload(self, info: Optional[dict], history: list, pid: Optional[str]) -> dict:
        day = self._usage_day(info, history, pid)
        cycle = self._usage_cycle(history)
        return {"day": day, "cycle": cycle}

    def _usage_day(self, info: Optional[dict], history: list, pid: Optional[str]) -> dict:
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

        cells = [("今天", today_h), ("昨天", yest_h), ("7 日均", avg7),
                 ("上周均", avg_prev if prev_days >= 4 else 0.0)]
        metrics = []
        for i, (label, hours) in enumerate(cells):
            num, unit = _split_value(short(hours))
            metrics.append({"label": label, "num": num, "unit": unit,
                            "highlight": i == 0 and hours > 0})
        parts = []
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
        total = sum(d for _, d, _, _ in week)
        prev_total = sum(d for _, d, _, _ in prev)
        hours = sum(h for _, _, h, _ in week)
        prev_hours = sum(h for _, _, h, _ in prev)
        week_note = "共掉 %d%%" % total
        if hours > 0:
            week_note += " · 日均 %.1f %%/h" % (total / hours)
        if prev_total > 0 and prev_hours > 0:
            delta = (total - prev_total) / float(prev_total) * 100.0
            week_note += " · 比上周%s %d%%" % ("快" if delta >= 0 else "慢", abs(int(round(delta))))
        bars = []
        if total > 0:
            for i, (day, drop, day_hours, _sampled) in enumerate(week):
                tip = "%s · 掉电 %d%%" % (day.strftime("%m-%d"), int(drop))
                if day_hours > 0:
                    tip += " · 在用 %.1f 小时" % day_hours
                bars.append({"label": day.strftime("%d"), "drop": int(drop),
                             "current": i == len(week) - 1, "tip": tip})
        return {"week_note": week_note, "metrics": metrics, "note": note, "bars": bars}

    def _usage_cycle(self, history: list) -> dict:
        try:
            rows = rt.charge_cycles(history, 8)
        except Exception as exc:  # pragma: no cover
            _log("统计充电轮失败: %r" % (exc,))
            rows = []
        norm = []
        for st, en, drop, low in rows or []:
            if not isinstance(st, datetime):
                st = datetime.fromisoformat(str(st))
            if not isinstance(en, datetime):
                en = datetime.fromisoformat(str(en))
            norm.append((st, en, int(drop), int(low)))
        if not norm:
            dash = [{"label": "本轮掉电", "num": "—", "unit": "", "highlight": False},
                    {"label": "本轮时长", "num": "—", "unit": "", "highlight": False},
                    {"label": "上轮掉电", "num": "—", "unit": "", "highlight": False},
                    {"label": "上轮时长", "num": "—", "unit": "", "highlight": False}]
            return {"week_note": "", "metrics": dash, "highlight_today": False,
                    "note": "还没有完整的充电轮（充满两次之后才有）", "bars": []}

        def span(row):
            return (row[1] - row[0]).total_seconds() / 3600.0

        cur = norm[-1]
        prev = norm[-2] if len(norm) > 1 else None
        metrics = [
            {"label": "本轮掉电", "num": str(cur[2]), "unit": "%", "highlight": False},
            {"label": "本轮时长", "num": _split_value(_fmt_span(span(cur)))[0],
             "unit": _split_value(_fmt_span(span(cur)))[1], "highlight": False},
            {"label": "上轮掉电", "num": str(prev[2]) if prev else "—",
             "unit": "%" if prev else "", "highlight": False},
            {"label": "上轮时长", "num": _split_value(_fmt_span(span(prev)))[0] if prev else "—",
             "unit": _split_value(_fmt_span(span(prev)))[1] if prev else "", "highlight": False},
        ]
        total_drop = sum(r[2] for r in norm)
        total_hours = sum(span(r) for r in norm) or 1.0
        note = "共 %d 轮 · 平均 %.2f %%/h（墙钟，含休眠）" % (len(norm), total_drop / total_hours)
        spans = [max(1.0, span(r)) for r in norm[-7:]]
        shown = norm[-7:]
        shown_drop = sum(r[2] for r in shown)
        week_note = "共 %d 轮 · 平均 %s/轮 · 共掉 %d%%" % (
            len(shown), _fmt_span(sum(spans) / len(spans)), shown_drop)
        bars = []
        for st, en, drop, low in shown:
            bars.append({
                "label": st.strftime("%m/%d"), "drop": drop, "current": False,
                "tip": "%s → %s · 掉电 %d%% · 最低 %d%% · %s"
                       % (st.strftime("%m-%d %H:%M"), en.strftime("%m-%d %H:%M"),
                          drop, low, _fmt_span(span((st, en, drop, low)))),
            })
        return {"week_note": week_note, "metrics": metrics, "note": note, "bars": bars}

    # ---- 更新说明 -------------------------------------------------------- #
    def _whats_new_payload(self) -> Optional[dict]:
        try:
            import whats_new
            cfg = rt.load_config()
            version = str(rt.APP_VERSION)
            if str(cfg.get("seen_version") or "") == version:
                return None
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

    # ---- 对外：完整状态 -------------------------------------------------- #
    def snapshot(self) -> dict:
        with self._lock:
            try:
                return self._snapshot()
            except Exception as exc:  # pragma: no cover
                _log("生成界面状态失败: %r\n%s" % (exc, traceback.format_exc()))
                return {"ok": False, "error": str(exc), "version": rt.APP_VERSION}

    def _snapshot(self) -> dict:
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

        name, subtitle = self._device_copy(info)
        battery = self._battery_payload(r)
        estimate = self._estimate_payload(r, history)
        raw_history = []
        for when, level in history:
            try:
                raw_history.append([int(when.timestamp() * 1000), int(level)])
            except Exception:
                continue
        photo = self._product_image(dev)
        source_file = os.path.basename((info or {}).get("path") or "")
        if info:
            foot = "数据源 Synapse 日志 · 每 1.5 秒刷新"
        else:
            foot = "未找到 Razer Synapse 4 的设备日志"
        return {
            "ok": True,
            "version": str(rt.APP_VERSION),
            "generated_at": int(time.time() * 1000),
            "device": {"name": name, "subtitle": subtitle, "pid": pid or ""},
            "battery": battery,
            "estimate": estimate,
            "product_image": photo,
            "history": raw_history,
            "dpi": self._dpi_payload(info),
            "specs": self._specs_payload(info),
            "usage": self._usage_payload(info, history, pid),
            "source_file": source_file,
            "footer": foot,
            "whats_new": self._whats_new_payload() if not self._closed else None,
        }


class PanelApi:
    """pywebview 暴露给 JS 的桥：状态查询 + 原有操作 + 无边框窗口控制。"""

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

    def open_settings(self) -> bool:
        try:
            rt.open_settings_window()
            return True
        except Exception as exc:  # pragma: no cover
            _log("打开外观设置失败: %r" % (exc,))
            return False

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
        hwnd = self._handle()
        if not hwnd:
            return False
        try:
            user32 = ctypes.windll.user32
            user32.ReleaseCapture()
            user32.SendMessageW(ctypes.c_void_p(hwnd), 0x00A1, 2, 0)  # WM_NCLBUTTONDOWN / HTCAPTION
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


def run(watcher, on_open_synapse=None) -> int:
    """在调用线程启动 WebView2 面板，窗口关闭后返回 0。失败时抛异常交给回退逻辑。"""
    if os.name != "nt":
        raise RuntimeError("WebView2 面板仅支持 Windows")
    if not _runtime_ready():
        raise RuntimeError("未检测到 WebView2 Runtime")
    index = os.path.join(WEB_DIR, "index.html")
    if not os.path.exists(index):
        raise RuntimeError("缺少界面文件: %s" % index)
    import webview

    service = PanelService(watcher, on_open_synapse=on_open_synapse)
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
