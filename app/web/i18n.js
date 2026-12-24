/* RazerBatteryTray · 2.0.2 real zh-CN / en-US UI dictionary.
 * Static DOM is translated through data-i18n* attributes; dynamic renderers call RBTI18N.t / tr. */
(function () {
  "use strict";
  var zh = {
    "app.aria": "RazerBatteryTray 设备面板",
    "doc.title": "设备面板",
    "tb.panel": "设备面板",
    "win.minimize": "最小化", "win.maximize": "最大化", "win.restore": "还原", "win.close": "关闭",
    "actions.aria": "面板操作", "panel.aria": "RazerBatteryTray 设备面板",
    "nav.settings": "设置", "nav.settingsTitle": "打开设置中心",
    "nav.refresh": "刷新", "nav.refreshTitle": "刷新数据（F5）", "nav.synapse": "打开 Synapse", "nav.synapseTitle": "打开 Razer Synapse 4",
    "hero.aria": "电量概览", "hero.caption": "当前电量", "hero.charging": "正在充电",
    "device.fallback": "Razer 鼠标", "device.loading": "正在读取设备信息…", "conn.connecting": "正在连接",
    "est.waiting": "预计可用", "live.waiting": "等待数据",
    "chart.title": "电量趋势", "chart.range24": "24 小时", "chart.range7": "7 天", "chart.rangeAll": "全部", "chart.rangeAria": "时间范围",
    "usage.title": "使用时间与耗电", "usage.day": "按天", "usage.cycle": "按轮", "usage.groupAria": "统计方式",
    "dpi.title": "DPI 灵敏度", "dpi.current": "Synapse 当前档位",
    "specs.title": "设备规格",
    "foot.source": "数据源 Synapse 日志 · 每 1.5 秒刷新",
    "whats.title": "本次更新", "whats.kicker": "这一版改了什么，写在下面；下次升级才会再弹。", "whats.ok": "知道了",
    "whats.more": "……完整内容见安装目录下的 更新日志.txt",
    "whats.enMore": "…Full notes are available in the bundled release notes.",
    "chart.empty.waiting": "正在等待电量记录…", "chart.empty.record": "电量变化后会自动记录，逐渐形成曲线", "chart.empty.range": "这个时间范围内还没有足够的记录点",
    "chart.points": "{n} 个记录点", "chart.meta": "最高 {max}% · 最低 {min}% · {n} 个记录点",
    "chart.zoomHint": "滚轮缩放", "chart.zoomMeta": "{from} – {to} · {n} 个记录点", "chart.reset": "重置视野",
    "chart.zoomTitle": "滚轮缩放 · 放大后按住拖动平移 · 双击重置视野", "chart.resetTitle": "回到所选时间范围的全览",
    "chart.aria": "电量历史折线图：暂无数据",
    "chart.ariaData": "电量历史折线图：{from} 至 {to}，从 {first}% 到 {last}%，最高 {max}%，最低 {min}%，共 {n} 个记录点",
    "usage.dayAria": "最近 7 天每日掉电量柱状图", "usage.cycleAria": "最近各充电轮掉电量柱状图",
    "usage.emptyDay": "最近 7 天没有有效放电记录", "usage.emptyCycle": "还没有完整的充电轮",
    "dpi.empty": "未读取到 DPI 档位（在 Synapse 里改过设置后点「刷新」）", "dpi.emptyAria": "未读取到 DPI 档位",
    "dpi.hiddenTip": "当前配置里未启用的档位", "dpi.stageTip": "Synapse 当前配置的 DPI 档位",
    "status.unknownAria": "当前电量未知", "status.aria": "当前电量 {level}%{charging}",
    "status.chargingSuffix": "，正在充电",
    "sev.low": "偏低", "sev.critical": "告急", "sev.lowAria": "电量偏低", "sev.criticalAria": "电量告急",
    "err.save": "保存失败，请重试", "err.unknown": "未知错误", "err.load": "读取设置失败", "err.generic": "操作失败，请重试",
    "saved.on": "已保存 · 立即生效 · {label}", "saving.on": "正在应用到{label}…", "idle.on": "更改会立即应用到{label}", "reset.on": "已恢复默认 · 立即生效 · {label}",
    "target.widget": "任务栏小组件", "target.tray": "托盘图标", "target.current": "当前显示位置",
    "err.networkSave": "保存失败，请重试", "err.reset": "恢复默认失败，请重试", "err.unsupported": "当前界面不支持此操作",
    "trial.source": "更改会立即保存并生效", "saved.generic": "已保存 · 立即生效 · {label}", "saving.generic": "正在保存「{label}」…",
    "reset.arm": "再点一次确认", "reset.idle": "再次点击即可恢复默认外观", "saving.reset": "正在恢复默认…",
    "reset.tip": "只重置图标、强调色、状态色与显示位置，不影响语言、通知和更新设置", "reset.label": "恢复默认",
    "done": "完成", "close": "关闭设置中心", "closeTitle": "关闭（Esc）", "dialog.desc": "只显示会真正作用于当前电量显示的选项，所见即所得。",
    "chip.target": "作用于 {target}", "chip.current": "当前显示位置", "loading.settings": "正在读取当前设置…", "loading.failed": "无法载入设置", "retry": "重试", "loading.unknown": "请稍后重试。",
    "saved.language": "语言已切换为 {label}", "saving.language": "正在切换界面语言…",
    "tab.aria": "设置分类", "tab.appearance": "外观", "tab.general": "通用", "tab.language": "语言", "tab.about": "关于",
    "appearance.aria": "外观设置", "general.aria": "通用设置", "language.aria": "界面语言", "about.aria": "关于 RazerBatteryTray",
    "settings.title": "设置中心",
    "status.section": "电量状态色", "status.hint": "偏低与告急各有专属色板；只改显示，不改电量阈值",
    "status.lowTitle": "偏低电量", "status.criticalTitle": "告急电量", "status.lowAria": "偏低电量配色", "status.criticalAria": "告急电量配色",
    "status.previewAria": "电量状态配色预览：60% 正常、35% 偏低、12% 告急、充电中",
    "status.normal": "正常", "status.low": "偏低", "status.critical": "告急", "status.charging": "充电中",
    "gen.startup": "启动与更新", "gen.autostart": "开机自动启动", "gen.autostartDesc": "登录 Windows 后在后台静默启动，不弹出窗口",
    "gen.autoUpdate": "自动检查更新", "gen.autoUpdateDesc": "启动后静默检查新版本，大约每 20 小时最多一次",
    "gen.autoApply": "自动应用更新", "gen.autoApplyDesc": "下载完成后自动替换并重启；关闭后仅下载，由你决定何时安装",
    "gen.noticeGroup": "通知与游戏", "gen.notify": "低电量提醒", "gen.notifyDesc": "电量进入告急或偏低区间时发送系统通知",
    "gen.notifyFull": "电量充满提醒", "gen.notifyFullDesc": "充满到 100% 时提醒，方便及时拔线",
    "gen.quiet": "全屏或游戏时静音", "gen.quietDesc": "独占全屏游戏、勿扰或演示时暂不弹出提醒",
    "gen.suppress": "休眠唤醒后不自动弹出雷云", "gen.suppressDesc": "设备醒来时若 Synapse 自己弹窗，自动把它收回后台",
    "gen.deviceGroup": "设备", "gen.device": "首选设备", "gen.deviceDesc": "选择要显示电量的设备；自动会跟随最近正在使用的那一只",
    "lang.title": "界面语言", "lang.desc": "选择后立即切换主面板、设置中心和提示文案；托盘菜单与后续通知也会跟随，无需重启。",
    "lang.zhSub": "中文界面 · Chinese (Simplified)", "lang.enSub": "英文界面 · English (US)",
    "lang.note": "语言偏好会写入本机配置，下次启动继续沿用。电量数值、阈值与估算逻辑不会因语言改变。",
    "about.tagline": "安静地守在任务栏，告诉你雷蛇鼠标还剩多少电。", "about.unofficial": "非官方 · 业余项目", "about.unaffiliated": "与雷蛇公司无关联",
    "about.desc": "RazerBatteryTray 读取本机 Razer Synapse 日志里的电量与充电状态，用托盘图标、任务栏小组件和设备面板呈现；它不修改鼠标设置，也不代替 Synapse。",
    "about.author": "作者", "about.license": "开源许可", "about.licenseNote": " · 可自由使用、修改与分发", "about.source": "项目主页",
    "about.github": "在 GitHub 上查看项目", "about.note": "Razer、Synapse 及相关名称是其各自所有者的商标。本项目与 Razer Inc. 没有隶属、赞助或认可关系。"
  };
  var en = {
    "app.aria": "RazerBatteryTray device panel",
    "doc.title": "Device Panel",
    "tb.panel": "Device Panel",
    "win.minimize": "Minimize", "win.maximize": "Maximize", "win.restore": "Restore", "win.close": "Close",
    "actions.aria": "Panel actions", "panel.aria": "RazerBatteryTray device panel",
    "nav.settings": "Settings", "nav.settingsTitle": "Open Settings Center",
    "nav.refresh": "Refresh", "nav.refreshTitle": "Refresh data (F5)", "nav.synapse": "Open Synapse", "nav.synapseTitle": "Open Razer Synapse 4",
    "hero.aria": "Battery overview", "hero.caption": "Current charge", "hero.charging": "Charging",
    "device.fallback": "Razer Mouse", "device.loading": "Reading device info…", "conn.connecting": "Connecting",
    "est.waiting": "Estimated remaining", "live.waiting": "Waiting for data",
    "chart.title": "Battery Trend", "chart.range24": "24 hours", "chart.range7": "7 days", "chart.rangeAll": "All", "chart.rangeAria": "Time range",
    "usage.title": "Usage & Drain", "usage.day": "By day", "usage.cycle": "By cycle", "usage.groupAria": "Group statistics by",
    "dpi.title": "DPI Sensitivity", "dpi.current": "Active Synapse stage",
    "specs.title": "Device Specs",
    "foot.source": "Source: Synapse logs · refreshes every 1.5 s",
    "whats.title": "What's New", "whats.kicker": "What changed in this release. It won't show again until the next update.", "whats.ok": "Got it",
    "whats.more": "…Full notes are available in the bundled release notes.", "whats.enMore": "…Full notes are available in the bundled release notes.",
    "chart.empty.waiting": "Waiting for battery records…", "chart.empty.record": "Readings will be recorded automatically as your battery changes, gradually forming a curve.", "chart.empty.range": "Not enough readings in this time range yet",
    "chart.points": "{n} readings", "chart.meta": "High {max}% · Low {min}% · {n} readings",
    "chart.zoomHint": "wheel to zoom", "chart.zoomMeta": "{from} – {to} · {n} readings", "chart.reset": "Reset view",
    "chart.zoomTitle": "Scroll to zoom · drag to pan while zoomed · double-click to reset", "chart.resetTitle": "Return to the full selected time range",
    "chart.aria": "Battery history chart: no data yet",
    "chart.ariaData": "Battery history chart: {from} to {to}, from {first}% to {last}%, high {max}%, low {min}%, {n} readings",
    "usage.dayAria": "Daily battery drop over the last 7 days", "usage.cycleAria": "Battery drop per recent charge cycle",
    "usage.emptyDay": "No valid discharge records in the last 7 days", "usage.emptyCycle": "No complete charge cycles yet",
    "dpi.empty": "No DPI stages found — change a setting in Synapse, then click Refresh.", "dpi.emptyAria": "No DPI stages available",
    "dpi.hiddenTip": "Stage disabled in the current profile", "dpi.stageTip": "DPI stage in the current Synapse profile",
    "status.unknownAria": "Battery level unknown", "status.aria": "Battery at {level}%{charging}",
    "status.chargingSuffix": ", charging",
    "sev.low": "Low", "sev.critical": "Critical", "sev.lowAria": "Low battery", "sev.criticalAria": "Critically low battery",
    "err.save": "Couldn't save. Please try again.", "err.unknown": "Unknown error", "err.load": "Couldn't load settings", "err.generic": "Something went wrong. Please try again.",
    "saved.on": "Saved · Applied live · {label}", "saving.on": "Applying to {label}…", "idle.on": "Changes apply immediately to {label}", "reset.on": "Defaults restored · Applied live · {label}",
    "target.widget": "Taskbar widget", "target.tray": "Tray icon", "target.current": "current display location",
    "err.networkSave": "Couldn't save. Please try again.", "err.reset": "Couldn't restore defaults. Please try again.", "err.unsupported": "This action isn't supported by the current interface",
    "trial.source": "Changes are saved and applied immediately", "saved.generic": "Saved · Applied live · {label}", "saving.generic": "Saving “{label}”…",
    "reset.arm": "Click again to confirm", "reset.idle": "Click again to restore default appearance", "saving.reset": "Restoring defaults…",
    "reset.tip": "Resets appearance, accent, status colors and display location only. Language, notifications and updates are kept.", "reset.label": "Restore Defaults",
    "done": "Done", "close": "Close Settings Center", "closeTitle": "Close (Esc)", "dialog.desc": "Only options that truly affect the visible battery readout are shown.",
    "chip.target": "Affects {target}", "chip.current": "current display", "loading.settings": "Loading your settings…", "loading.failed": "Couldn't load settings", "retry": "Retry", "loading.unknown": "Please try again in a moment.",
    "saved.language": "Language switched to {label}", "saving.language": "Switching interface language…",
    "tab.aria": "Settings sections", "tab.appearance": "Appearance", "tab.general": "General", "tab.language": "Language", "tab.about": "About",
    "appearance.aria": "Appearance settings", "general.aria": "General settings", "language.aria": "Interface language", "about.aria": "About RazerBatteryTray",
    "settings.title": "Settings Center",
    "status.section": "Battery status colors", "status.hint": "Low and critical each get their own palette. Display only — thresholds never change.",
    "status.lowTitle": "Low battery", "status.criticalTitle": "Critical battery", "status.lowAria": "Low battery colors", "status.criticalAria": "Critical battery colors",
    "status.previewAria": "Battery status color preview: 60% Normal, 35% Low, 12% Critical, Charging",
    "status.normal": "Normal", "status.low": "Low", "status.critical": "Critical", "status.charging": "Charging",
    "gen.startup": "Startup & updates", "gen.autostart": "Launch at sign-in", "gen.autostartDesc": "Starts quietly in the background when you sign in to Windows, with no window.",
    "gen.autoUpdate": "Check for updates automatically", "gen.autoUpdateDesc": "Checks quietly for a new version after launch, at most about once every 20 hours.",
    "gen.autoApply": "Install updates automatically", "gen.autoApplyDesc": "Replaces the app and restarts when a download finishes. Turn off to download only and install when you choose.",
    "gen.noticeGroup": "Notifications & gaming", "gen.notify": "Low battery alerts", "gen.notifyDesc": "Send a system notification when the battery enters the Low or Critical range.",
    "gen.notifyFull": "Full-charge alert", "gen.notifyFullDesc": "Alerts you at 100% so you can unplug in good time.",
    "gen.quiet": "Mute alerts in fullscreen or games", "gen.quietDesc": "Holds alerts during exclusive fullscreen games, presentations, or Do Not Disturb.",
    "gen.suppress": "Hide Synapse pop-ups after wake", "gen.suppressDesc": "If Synapse opens its own window when the device wakes, quietly send it back to the background.",
    "gen.deviceGroup": "Device", "gen.device": "Preferred device", "gen.deviceDesc": "Choose which device to show. Automatic follows whichever one you are using most recently.",
    "lang.title": "Interface language", "lang.desc": "Switches the dashboard, Settings Center and messages immediately. The tray menu and future notifications follow too — no restart needed.",
    "lang.zhSub": "Chinese interface · Simplified Chinese", "lang.enSub": "English interface · English (US)",
    "lang.note": "Your language choice is saved on this PC and remembered next launch. Battery readings, thresholds and estimates stay the same in every language.",
    "about.tagline": "Quietly keeping watch in your taskbar, telling you how much charge your Razer mouse has left.", "about.unofficial": "Unofficial · Hobby project", "about.unaffiliated": "Not affiliated with Razer",
    "about.desc": "RazerBatteryTray reads battery level and charging state from your local Razer Synapse logs and presents them through a tray icon, a taskbar widget and a device panel. It never changes mouse settings and does not replace Synapse.",
    "about.author": "Author", "about.license": "License", "about.licenseNote": " · Free to use, modify and share", "about.source": "Project home",
    "about.github": "View project on GitHub", "about.note": "Razer, Synapse and related names are trademarks of their respective owners. This project is not affiliated with, sponsored or endorsed by Razer Inc."
  };
  var current = "zh-CN";
  function t(key, vars) {
    var table = current === "en-US" ? en : zh;
    var text = Object.prototype.hasOwnProperty.call(table, key) ? table[key] : (Object.prototype.hasOwnProperty.call(zh, key) ? zh[key] : key);
    if (vars) text = text.replace(/\{(\w+)\}/g, function (m, k) { return Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : m; });
    return text;
  }
  function tr(zhText, enText) { return current === "en-US" ? enText : zhText; }
  function setLang(code) {
    current = code === "en-US" ? "en-US" : "zh-CN";
    var root = document.documentElement;
    root.lang = current;
    root.setAttribute("data-locale", current);
    document.title = t("doc.title");
  }
  function apply(root) {
    var scope = root || document;
    Array.prototype.forEach.call(scope.querySelectorAll("[data-i18n]"), function (el) { el.textContent = t(el.getAttribute("data-i18n")); });
    Array.prototype.forEach.call(scope.querySelectorAll("[data-i18n-title]"), function (el) { el.title = t(el.getAttribute("data-i18n-title")); });
    Array.prototype.forEach.call(scope.querySelectorAll("[data-i18n-aria-label]"), function (el) { el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria-label"))); });
  }
  window.RBTI18N = {
    t: t, tr: tr, apply: apply, setLang: setLang,
    get lang() { return current; },
    get isEnglish() { return current === "en-US"; }
  };
})();
