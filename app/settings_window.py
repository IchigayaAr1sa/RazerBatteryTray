"""外观设置窗口：图标样式 / 配色 / 透明底 / 小组件图标。

从托盘菜单或设备面板打开，独立进程运行（和面板一样，避免和任务栏小组件
的 Tk 抢解释器）。改任何一项都立刻写配置，托盘那边靠轮询配置文件的时间戳
自动生效。
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import font as tkfont
from typing import Optional

from PIL import Image, ImageTk

import icon_styles

BG = "#141517"
CARD = "#1c1e21"
CARD_HI = "#262a2e"
LINE = "#2e3236"
TEXT = "#eef2f0"
DIM = "#9aa3a0"
ACCENT = "#a6f5bf"

FONT_UI = "Microsoft YaHei UI"

ACCENT_LABELS = {
    "mint": "薄荷",
    "blue": "浅蓝",
    "purple": "藕紫",
    "orange": "杏橙",
    "pink": "蜜桃",
}


class SettingsWindow:
    def __init__(self, cfg: dict, on_change=None):
        self.cfg = cfg
        self.on_change = on_change
        self._photos = {}
        self._previews = {}
        self.root = tk.Tk()
        self.root.title("外观设置")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        try:                              # 标题栏也刷成深色（和面板一致）
            from device_panel import dark_title_bar
            dark_title_bar(self.root, BG, TEXT)
        except Exception:
            pass
        try:
            self.root.attributes("-alpha", 0.99)
        except tk.TclError:
            pass
        self._build()

    # ------------------------------------------------------------------ 布局
    def _build(self) -> None:
        f_title = tkfont.Font(family=FONT_UI, size=15, weight="bold")
        f_head = tkfont.Font(family=FONT_UI, size=10, weight="bold")
        f_small = tkfont.Font(family=FONT_UI, size=9)
        self._fonts = (f_title, f_head, f_small)

        top = tk.Frame(self.root, bg=BG, padx=18, pady=14)
        top.pack(fill="both", expand=True)
        tk.Label(top, text="外观设置", bg=BG, fg=TEXT, font=f_title).pack(anchor="w")
        tk.Label(top, text="改完立即生效，不用重启", bg=BG, fg=DIM,
                 font=f_small).pack(anchor="w", pady=(2, 12))

        self._section(top, "图标样式", f_head, f_small)
        grid = tk.Frame(top, bg=BG)
        grid.pack(anchor="w", pady=(6, 14))
        self._tiles = {}
        for i, (key, label) in enumerate(icon_styles.STYLES):
            cell = tk.Frame(grid, bg=CARD, padx=8, pady=6,
                            highlightthickness=2,
                            highlightbackground=CARD, highlightcolor=CARD)
            cell.grid(row=i // 3, column=i % 3, padx=5, pady=5, sticky="nsew")
            img_label = tk.Label(cell, bg=CARD, bd=0)
            img_label.pack()
            name = tk.Label(cell, text=label, bg=CARD, fg=DIM, font=f_small)
            name.pack(pady=(4, 0))
            for w in (cell, img_label, name):
                w.bind("<Button-1>", lambda e, k=key: self._set("icon_style", k))
            self._tiles[key] = (cell, img_label, name)

        self._section(top, "配色", f_head, f_small)
        row = tk.Frame(top, bg=BG)
        row.pack(anchor="w", pady=(6, 14))
        self._swatches = {}
        for key, label in ACCENT_LABELS.items():
            holder = tk.Frame(row, bg=BG, padx=4)
            holder.pack(side="left")
            dot = tk.Canvas(holder, width=34, height=34, bg=BG, highlightthickness=0)
            dot.pack()
            r = 12
            dot.create_oval(5, 5, 5 + 2 * r, 5 + 2 * r, fill="#%02x%02x%02x" % icon_styles.ACCENTS[key],
                            outline="#3a3f44", width=2, tags="dot")
            dot.bind("<Button-1>", lambda e, k=key: self._set("icon_accent", k))
            tk.Label(holder, text=label, bg=BG, fg=DIM, font=f_small).pack()
            self._swatches[key] = dot

        opts = tk.Frame(top, bg=BG)
        opts.pack(anchor="w", pady=(2, 12))
        self._var_bg = tk.BooleanVar(value=bool(self.cfg.get("icon_hide_bg", True)))
        cb = tk.Checkbutton(opts, text="透明底（只画图形和数字）", variable=self._var_bg,
                            command=self._toggle_bg, bg=BG, fg=TEXT,
                            activebackground=BG, activeforeground=TEXT,
                            selectcolor=CARD, font=f_small, bd=0, highlightthickness=0)
        cb.pack(anchor="w")

        self._section(top, "显示位置", f_head, f_small)
        self._var_mode = tk.StringVar(
            value="widget" if bool(self.cfg.get("taskbar_widget", True)) else "tray")
        mrow = tk.Frame(top, bg=BG)
        mrow.pack(anchor="w", pady=(6, 4))
        for value, label in (("widget", "任务栏小组件"), ("tray", "托盘图标")):
            tk.Radiobutton(mrow, text=label, value=value, variable=self._var_mode,
                           command=self._set_mode, bg=BG, fg=TEXT,
                           activebackground=BG, activeforeground=TEXT,
                           selectcolor=CARD, font=f_small, bd=0,
                           highlightthickness=0).pack(side="left", padx=(0, 16))
        tk.Label(top, text="两者选其一：小组件会把托盘图标收起来", bg=BG, fg=DIM,
                 font=f_small).pack(anchor="w", pady=(0, 12))

        self._section(top, "任务栏小组件图标", f_head, f_small)
        self._var_widget = tk.StringVar(value=str(self.cfg.get("widget_icon_style", "signature")))
        wrow = tk.Frame(top, bg=BG)
        wrow.pack(anchor="w", pady=(6, 12))
        for value, label in (("signature", "曜石仪表"), ("auto", "跟随托盘配色"), ("ring", "细圆环（经典）")):
            tk.Radiobutton(wrow, text=label, value=value, variable=self._var_widget,
                           command=self._set_widget_style, bg=BG, fg=TEXT,
                           activebackground=BG, activeforeground=TEXT,
                           selectcolor=CARD, font=f_small, bd=0,
                           highlightthickness=0).pack(side="left", padx=(0, 16))

        tk.Button(top, text="完成", command=self.root.destroy, bg=CARD_HI, fg=TEXT,
                  activebackground=CARD, activeforeground=TEXT, font=f_small,
                  bd=0, padx=18, pady=5, highlightthickness=0).pack(anchor="e")

        self._refresh()

    def _section(self, parent, text, f_head, f_small) -> None:
        tk.Label(parent, text=text, bg=BG, fg=TEXT, font=f_head).pack(anchor="w")
        tk.Frame(parent, bg=LINE, height=1).pack(fill="x", pady=(4, 2))

    # ------------------------------------------------------------------ 预览
    def _preview(self, key: str, accent: str, hide_bg: bool) -> ImageTk.PhotoImage:
        cache_key = (key, accent, hide_bg)
        if cache_key not in self._previews:
            big = icon_styles.render(key, 72, False, 44, accent, hide_bg)
            small = icon_styles.render(key, 72, False, 22, accent, hide_bg)
            tile = Image.new("RGBA", (52, 84), (0, 0, 0, 0))
            tile.paste(small, (15, 6), small)
            tile.paste(big, (4, 34), big)
            self._previews[cache_key] = ImageTk.PhotoImage(tile)
        return self._previews[cache_key]

    def _refresh(self) -> None:
        accent = str(self.cfg.get("icon_accent", "mint"))
        hide_bg = bool(self.cfg.get("icon_hide_bg", True))
        current = str(self.cfg.get("icon_style", "tile"))
        for key, (cell, img_label, name) in self._tiles.items():
            img_label.configure(image=self._preview(key, accent, hide_bg))
            on = (key == current)
            cell.configure(highlightbackground=ACCENT if on else CARD,
                           highlightcolor=ACCENT if on else CARD)
            name.configure(fg=TEXT if on else DIM)
        for key, dot in self._swatches.items():
            on = (key == accent)
            dot.itemconfigure("dot", outline=ACCENT if on else "#3a3f44",
                              width=3 if on else 2)

    # ------------------------------------------------------------------ 写配置
    def _set(self, key: str, value) -> None:
        self.cfg[key] = value
        self._save()
        self._refresh()

    def _toggle_bg(self) -> None:
        self.cfg["icon_hide_bg"] = bool(self._var_bg.get())
        self._save()
        self._refresh()

    def _set_widget_style(self) -> None:
        self.cfg["widget_icon_style"] = self._var_widget.get()
        self._save()

    def _set_mode(self) -> None:
        self.cfg["taskbar_widget"] = (self._var_mode.get() == "widget")
        self._save()

    def _save(self) -> None:
        if self.on_change is not None:
            self.on_change(self.cfg)

    def run(self) -> None:
        self.root.mainloop()


def open_settings(on_change=None, cfg: Optional[dict] = None) -> None:
    if cfg is None:
        try:
            import razer_tray as rt
            cfg = rt.load_config()
        except Exception:
            cfg = {}
    win = SettingsWindow(cfg, on_change=on_change)
    win.run()


if __name__ == "__main__":
    open_settings()
