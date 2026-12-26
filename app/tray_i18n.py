# -*- coding: utf-8 -*-
"""Tray-only localization catalog. Standard library only; UI code lives elsewhere."""

from __future__ import annotations

DEFAULT_LANGUAGE = "zh-CN"
ENGLISH = "en-US"


def normalize_language(value) -> str:
    """Map UI language tags to the two catalogs, defaulting to Simplified Chinese."""
    if isinstance(value, str):
        tag = value.strip().replace("_", "-").lower()
        if tag == "en" or tag.startswith("en-"):
            return ENGLISH
    return DEFAULT_LANGUAGE


_ZH_CN = {
    "app_title": "Voltpebble · 雷蛇无线鼠标电量",

    # Tray menu labels
    "menu.open_panel": "打开设备面板",
    "menu.open_settings": "打开设置…",
    "menu.refresh": "立即刷新",
    "menu.more": "更多",
    "menu.exit": "退出",
    "menu.info.waiting": "尚未读取到电量",
    "menu.info.off": "设备已关闭 / 未连接",
    "menu.info.charging_suffix": "  ⚡充电中",
    "menu.info.level": "电量 {level}%{charging}",
    "menu.detail.waiting": "（等待 Synapse 日志…）",
    "menu.detail.plugged": " · 已插电",
    "menu.detail.format": "{device} · {state}{plugged} · {time}",
    "menu.more.send_test": "发送测试提醒",
    "menu.more.measure_rate": "测量实时上报率（移动鼠标 3 秒）",
    "menu.more.pin": "固定到任务栏（取消隐藏）",
    "menu.more.repair_autostart": "修复开机自启（重写两个入口）",
    "menu.more.reset_learning": "重置续航学习数据",
    "menu.more.check_updates": "检查更新",
    "menu.more.download_update": "下载并安装 {version}",
    "menu.more.open_synapse": "打开 Razer Synapse",
    "menu.more.open_data_dir": "打开数据目录",
    "menu.more.view_log": "查看运行日志",
    "menu.more.open_config": "打开配置文件",
    "menu.more.clean_temp": "清理临时文件",
    "menu.more.view_changelog": "查看更新日志",
    "menu.more.version": "版本 {version}",

    # Reading state / tooltip
    "state.device_off": "设备已关闭 / 未连接",
    "state.charging": "充电中",
    "state.plugged_not_charging": "已插电（未充电）",
    "state.full_not_charging": "已充满（未充电）",
    "state.discharging": "放电中",
    "state.waiting": "等待数据",
    "title.waiting": "{title}：等待数据（Synapse 未运行？）",
    "title.off": "{title}：设备已关闭 / 未连接",
    "title.waiting_data": "{title}：{state}（{device} · 数据 {when}）",
    "title.charging_eta": " · 充电中（{duration}后充满）",
    "title.charging": " · 充电中",
    "title.remaining": " · {duration}{hint}",
    "title.main": "{title}：{level}%{left}（{device} · 数据 {when}）",
    "title.stale": "，已过时",

    # Estimates shown in the menu and tooltip
    "estimate.remaining_empty": "预计可用：—",
    "estimate.full": "预计充满：{duration}",
    "estimate.charging": "充电中：{status}",
    "estimate.charging_full": "已满 100%",
    "estimate.measuring": "测速中…",
    "estimate.remaining": "预计可用：{duration}{hint}",
    "hint.baseline": "（按历史平均）",
    "hint.recent": "（按最近 24 小时）",
    "hint.recent_blend": "（按最近 24 小时＋历史平均）",
    "hint.blend": "（含历史平均）",
    "hint.few_samples": "（样本少）",
    "duration.over_30_days": "30 天以上",
    "duration.days_hours": "约 {days} {hours}",
    "duration.days": "约 {days}",
    "duration.hours_minutes": "约 {hours} {minutes}",
    "duration.hours": "约 {hours}",
    "duration.minutes": "约 {minutes}",
    "duration.unit.day": "{count} 天",
    "duration.unit.days": "{count} 天",
    "duration.unit.hour": "{count} 小时",
    "duration.unit.hours": "{count} 小时",
    "duration.unit.minute": "{count} 分钟",
    "duration.unit.minutes": "{count} 分钟",
    "duration.unit.minute_short": "{count} 分",
    "duration.unit.minutes_short": "{count} 分",
    "basis.insufficient": "数据不足（插电用几天、掉几格电后才有）",
    "basis.baseline": "按历史平均 {rate}%/小时（累计约 {drop}% 放电样本）",
    "basis.recent": "按最近 24 小时 {rate}%/小时（{points} 个点、共掉 {drop}%）",
    "basis.session": "按 {rate}%/小时平均（近 {span} 小时 {points} 个点、共掉 {drop}%）",
    "basis.includes_history": " · 含历史平均",
    "basis.low_samples": " · 样本少，仅供参考",

    # Tray notifications: power, battery, test
    "notifier.power_connected_title": "已插上电源线",
    "notifier.power_disconnected_title": "已拔掉电源线",
    "notifier.device_level": "{device}：{level}%",
    "notifier.full_title": "鼠标已充满",
    "notifier.full_body": "{device}：100%，可以拔线了",
    "notifier.critical_title": "鼠标电量严重不足",
    "notifier.critical_body": "{device} 只剩 {level}%，建议现在充电",
    "notifier.low_title": "鼠标电量偏低",
    "notifier.low_body": "{device} 剩余 {level}%",
    "notifier.test_title": "测试提醒",
    "notifier.test_body": "如果你在全屏游戏里看到这条，说明没被抑制",

    # Tray tools: reset learning, clean temp, repair startup
    "reset.done": "已清空续航学习数据（{count} 条），接下来会重新学习",
    "reset.empty": "还没有学到任何续航数据",
    "cleanup.title": "清理临时文件",
    "cleanup.failed": "清理失败：{error}",
    "cleanup.done_one": "已清理 {count} 个临时目录，释放约 {size} MB",
    "cleanup.done_many": "已清理 {count} 个临时目录，释放约 {size} MB",
    "cleanup.none": "没有需要清理的临时目录",
    "autostart.title": "开机自启",
    "autostart.repaired": "已重新写入开机自启（Run 项 + 「启动」文件夹）",

    # Tray tool: live polling-rate measurement
    "rate.failed": "报告率测量失败：{error}",
    "rate.static": "鼠标没动 —— 静止时设备不发报文，测量期间要持续快速移动",
    "rate.result_main": "实测回报率 ≈ {hz} Hz（光标更新中位间隔 {median} ms",
    "rate.result_peak": "，最快 {peak} Hz",
    "rate.result_close": "）",
    "rate.wminput_count": "；系统合并后 WM_INPUT 只数到 {count} 条/秒",
    "rate.wminput_none": "；WM_INPUT 一条都没收到（全被合并）",

    # Tray notifications: update checks, download and install
    "update.no_url": "还没设置更新地址：请先在 更多 → 打开配置文件 里填 update_url",
    "update.check_failed": "检查更新失败：{error}",
    "update.latest": "已经是最新版本（{version}）",
    "update.found": "发现新版本 {version}：{notes}",
    "update.see_changelog": "详见更新日志",
    "update.failure_flag": "{reason}\n更新包已留在下载目录，可以手动安装",
    "update.unknown_reason": "原因未知",
    "update.download_failed": "下载更新失败：{error}",
    "update.downloaded_manual": "新版本已下载：{package}\n解压后运行 安装.cmd 即可",
    "update.probe_failed": "新版本 {version} 在这台电脑上启动失败，已保留 {current}。\n更新包：{package}",
    "update.auto_install_failed": "自动安装失败：{error}\n更新包已下载，可手动运行 安装.cmd",
    "update.installing": "正在安装 {version}，程序会重启一下…",
}

_EN_US = {
    "app_title": "Voltpebble · Razer Wireless Mouse Battery",

    # Tray menu labels
    "menu.open_panel": "Open device panel",
    "menu.open_settings": "Open settings…",
    "menu.refresh": "Refresh now",
    "menu.more": "More",
    "menu.exit": "Exit",
    "menu.info.waiting": "No battery reading yet",
    "menu.info.off": "Device off / disconnected",
    "menu.info.charging_suffix": "  ⚡Charging",
    "menu.info.level": "Battery {level}%{charging}",
    "menu.detail.waiting": "(Waiting for Synapse logs…)",
    "menu.detail.plugged": " · Plugged in",
    "menu.detail.format": "{device} · {state}{plugged} · {time}",
    "menu.more.send_test": "Send test notification",
    "menu.more.measure_rate": "Measure live polling rate (move the mouse for 3 seconds)",
    "menu.more.pin": "Pin to taskbar (unhide)",
    "menu.more.repair_autostart": "Repair startup (rewrite both entries)",
    "menu.more.reset_learning": "Reset battery learning data",
    "menu.more.check_updates": "Check for updates",
    "menu.more.download_update": "Download and install {version}",
    "menu.more.open_synapse": "Open Razer Synapse",
    "menu.more.open_data_dir": "Open data folder",
    "menu.more.view_log": "View app log",
    "menu.more.open_config": "Open config file",
    "menu.more.clean_temp": "Clean temporary files",
    "menu.more.view_changelog": "View changelog",
    "menu.more.version": "Version {version}",

    # Reading state / tooltip
    "state.device_off": "Device off / disconnected",
    "state.charging": "Charging",
    "state.plugged_not_charging": "Plugged in (not charging)",
    "state.full_not_charging": "Fully charged (not charging)",
    "state.discharging": "Discharging",
    "state.waiting": "Waiting for data",
    "title.waiting": "{title}: Waiting for data (Synapse not running?)",
    "title.off": "{title}: Device off / disconnected",
    "title.waiting_data": "{title}: {state} ({device} · data {when})",
    "title.charging_eta": " · Charging ({duration} to full)",
    "title.charging": " · Charging",
    "title.remaining": " · {duration}{hint}",
    "title.main": "{title}: {level}%{left} ({device} · data {when})",
    "title.stale": ", stale",

    # Estimates shown in the menu and tooltip
    "estimate.remaining_empty": "Estimated runtime: —",
    "estimate.full": "Estimated full charge: {duration}",
    "estimate.charging": "Charging: {status}",
    "estimate.charging_full": "Fully charged (100%)",
    "estimate.measuring": "Measuring rate…",
    "estimate.remaining": "Estimated runtime: {duration}{hint}",
    "hint.baseline": " (historical average)",
    "hint.recent": " (last 24 hours)",
    "hint.recent_blend": " (last 24 hours + historical average)",
    "hint.blend": " (includes historical average)",
    "hint.few_samples": " (small sample)",
    "duration.over_30_days": "over 30 days",
    "duration.days_hours": "about {days} {hours}",
    "duration.days": "about {days}",
    "duration.hours_minutes": "about {hours} {minutes}",
    "duration.hours": "about {hours}",
    "duration.minutes": "about {minutes}",
    "duration.unit.day": "{count} day",
    "duration.unit.days": "{count} days",
    "duration.unit.hour": "{count} hour",
    "duration.unit.hours": "{count} hours",
    "duration.unit.minute": "{count} minute",
    "duration.unit.minutes": "{count} minutes",
    "duration.unit.minute_short": "{count} minute",
    "duration.unit.minutes_short": "{count} minutes",
    "basis.insufficient": "Not enough data yet (use it on battery for a few days first)",
    "basis.baseline": "Historical average {rate}%/h (about {drop}% cumulative discharge sample)",
    "basis.recent": "Last 24 hours: {rate}%/h ({points} samples, {drop}% total drop)",
    "basis.session": "Average {rate}%/h (last {span} hours: {points} samples, {drop}% total drop)",
    "basis.includes_history": " · includes historical average",
    "basis.low_samples": " · small sample; rough estimate only",

    # Tray notifications: power, battery, test
    "notifier.power_connected_title": "Power cable connected",
    "notifier.power_disconnected_title": "Power cable disconnected",
    "notifier.device_level": "{device}: {level}%",
    "notifier.full_title": "Mouse fully charged",
    "notifier.full_body": "{device}: 100% — ready to unplug",
    "notifier.critical_title": "Mouse battery critically low",
    "notifier.critical_body": "{device} is at {level}% — charge now",
    "notifier.low_title": "Mouse battery low",
    "notifier.low_body": "{device} has {level}% remaining",
    "notifier.test_title": "Test notification",
    "notifier.test_body": "If you see this during full-screen gaming, notifications are not being suppressed",

    # Tray tools: reset learning, clean temp, repair startup
    "reset.done": "Battery learning data cleared ({count} records). The app will start learning again",
    "reset.empty": "No battery learning data has been collected yet",
    "cleanup.title": "Clean temporary files",
    "cleanup.failed": "Cleanup failed: {error}",
    "cleanup.done_one": "Cleaned {count} temporary folder, freeing about {size} MB",
    "cleanup.done_many": "Cleaned {count} temporary folders, freeing about {size} MB",
    "cleanup.none": "There are no temporary folders to clean",
    "autostart.title": "Startup",
    "autostart.repaired": "Startup entries rewritten (Run key + Startup folder)",

    # Tray tool: live polling-rate measurement
    "rate.failed": "Polling rate measurement failed: {error}",
    "rate.static": "Mouse didn't move — the device sends no reports while stationary. Keep moving it quickly during the measurement",
    "rate.result_main": "Measured polling rate ≈ {hz} Hz (median cursor update interval {median} ms",
    "rate.result_peak": ", peak {peak} Hz",
    "rate.result_close": ")",
    "rate.wminput_count": "; after OS coalescing, WM_INPUT counted only {count} reports/s",
    "rate.wminput_none": "; no WM_INPUT reports were received (all were coalesced)",

    # Tray notifications: update checks, download and install
    "update.no_url": "Update URL isn't set yet. Add update_url under More → Open config file",
    "update.check_failed": "Update check failed: {error}",
    "update.latest": "You're on the latest version ({version})",
    "update.found": "New version {version} available: {notes}",
    "update.see_changelog": "see the changelog for details",
    "update.failure_flag": "{reason}\nThe update package is still in the downloads folder for manual installation",
    "update.unknown_reason": "Unknown reason",
    "update.download_failed": "Update download failed: {error}",
    "update.downloaded_manual": "New version downloaded: {package}\nExtract it and run 安装.cmd to install",
    "update.probe_failed": "New version {version} failed to start on this PC; {current} was kept.\nUpdate package: {package}",
    "update.auto_install_failed": "Automatic installation failed: {error}\nThe update package was downloaded; run 安装.cmd manually",
    "update.installing": "Installing {version} — the app will restart briefly…",
}

CATALOGS = {DEFAULT_LANGUAGE: _ZH_CN, ENGLISH: _EN_US}


def tray_t(lang, key: str, **kwargs) -> str:
    """Return a tray string in the requested language, filling named placeholders."""
    catalog = CATALOGS[normalize_language(lang)]
    template = catalog.get(key)
    if template is None:
        template = _ZH_CN.get(key, key)
    if not kwargs:
        return template
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return template


def report_rate_summary(lang, result: dict) -> str:
    """Localized equivalent of report_rate.summarize for tray notifications."""
    if not result.get("cursor_moves"):
        return tray_t(lang, "rate.static")
    text = tray_t(lang, "rate.result_main",
                  hz="%d" % result.get("move_hz", 0.0),
                  median="%.2f" % result.get("move_median_ms", 0.0))
    if result.get("peak_move_hz"):
        text += tray_t(lang, "rate.result_peak", peak="%.0f" % result["peak_move_hz"])
    text += tray_t(lang, "rate.result_close")
    if result.get("reports"):
        text += tray_t(lang, "rate.wminput_count", count="%.0f" % result.get("hz", 0.0))
    else:
        text += tray_t(lang, "rate.wminput_none")
    return text


__all__ = ["CATALOGS", "DEFAULT_LANGUAGE", "ENGLISH", "normalize_language",
           "report_rate_summary", "tray_t"]
