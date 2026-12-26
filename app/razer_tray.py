#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Voltpebble · 雷蛇无线鼠标电量托盘（原名 RazerBatteryTray）
==========================================================

用途：把雷蛇无线鼠标（如 DeathAdder V4 Pro / 炼狱蝰蛇 V4 专业版）的实时电量
      常驻显示在 Windows 任务栏通知区域（状态栏托盘）。

数据来源说明
------------
2024 年之后的新款雷蛇无线鼠标（接收器 PID 如 0x00BF / 0x00BE）已经不再提供
HID feature report（实测 ReportByteLength: feat=0），所以网上常见的
"90 字节 HID 报文读电量" 方案对这些设备无效。

它们的电量由 Razer Synapse 4 引擎（RazerAppEngine）轮询设备后写入本地日志：

    %LOCALAPPDATA%\\Razer\\RazerAppEngine\\User Data\\Logs\\products_<pid>_mw {GUID}.log

日志里会出现形如下面的记录（电量变化时刷新，通常 1 分钟内）：

    "powerStatus":{"chargingStatus":"Charging","level":87}

本程序持续跟踪这些日志文件，解析出最新的电量与充电状态，画成托盘图标，
并在悬浮提示里显示详细信息。无需管理员权限，不修改任何系统设置。

用法
----
    python razer_tray.py            # 启动托盘程序（建议用 pythonw 无窗口运行）
    python razer_tray.py --once     # 只读取一次并打印结果（自检用）
    python razer_tray.py --preview  # 生成不同尺寸的图标预览图
"""

from __future__ import annotations

import collections
import ctypes
import ctypes.wintypes          # 下面的结构体在模块级定义，显式导入才不会看环境碰运气
import json
import os
import re
import shutil
import sys
import time
import threading
import traceback
from datetime import datetime, timedelta
from typing import Optional, Tuple

from tray_i18n import normalize_language, report_rate_summary, tray_t

try:
    import pystray
    from PIL import Image, ImageDraw, ImageFont
    try:
        import icon_styles
    except Exception:  # noqa: BLE001
        icon_styles = None
except ImportError as exc:  # pragma: no cover
    _msg = ("缺少依赖：%s\n\n请先执行：\n    py -3 -m pip install pystray pillow" % exc.name)
    sys.stderr.write(_msg + "\n")
    try:  # pythonw 启动时没有控制台，用弹窗提示
        ctypes.windll.user32.MessageBoxW(None, _msg, "Voltpebble", 0x10)
    except Exception:
        pass
    raise SystemExit(1)

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #

APP_NAME = "Voltpebble"
LEGACY_APP_NAME = "RazerBatteryTray"   # 2.0.5 及以前的安装名/自启项/旧更新桥接
EXE_NAME = APP_NAME + ".exe"
LEGACY_EXE_NAME = LEGACY_APP_NAME + ".exe"
APP_TITLE = "Voltpebble · 雷蛇无线鼠标电量"
APP_VERSION = "2.1.0"
DATA_MIGRATION_MARKER = ".voltpebble_data_migrated"
_MIGRATION = {"copied": 0, "from": "", "marker": ""}
CHANGELOG_NAME = "CHANGELOG.md"          # 更新日志（长期维护用，随发行包一起发）
CHANGELOG_TXT = "更新日志.txt"            # 中文简版更新日志（只列改动，菜单优先打开它）
SCRIPT_PATH = os.path.abspath(__file__)
SCRIPT_DIR = os.path.dirname(SCRIPT_PATH)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APPROVED_KEY = (r"Software\Microsoft\Windows\CurrentVersion"
                        r"\Explorer\StartupApproved\Run")
# 「启动」文件夹里的入口也有单独的"已禁用"记录（任务管理器里关掉会写这里）
STARTUP_APPROVED_FOLDER_KEY = (r"Software\Microsoft\Windows\CurrentVersion"
                               r"\Explorer\StartupApproved\StartupFolder")

LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "") or os.path.expanduser("~")
# 打包成 exe（PyInstaller）时脚本目录是临时解包目录，不能拿来存数据
FROZEN = bool(getattr(sys, "frozen", False))


def _writable(path: str) -> bool:
    """目录是否可写。"""
    probe = os.path.join(path, ".write_probe")
    try:
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("1")
        os.remove(probe)
        return True
    except OSError:
        return False


def _copy_file_atomic(src: str, dst: str) -> bool:
    tmp = dst + ".migrating"
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        return True
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _migrate_legacy_data(target: str) -> int:
    """2.0.5(旧名) → 2.1.0：把旧目录里的用户数据复制到 Voltpebble 新目录。

    只复制白名单里的数据（配置、各设备历史、统计、学习基准、自启选择、缓存图），
    不复制旧 exe/_internal/脚本，也不移动或删除旧目录，保留它作为回滚备份。
    新目录已有的同名文件绝不覆盖；完成后写标记，之后不再重复。
    """
    marker = os.path.join(target, DATA_MIGRATION_MARKER)
    _MIGRATION.update(copied=0, **{"from": ""}, marker=marker)
    if os.path.exists(marker):
        return 0
    old = os.path.join(LOCALAPPDATA, LEGACY_APP_NAME)
    if os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(target)):
        return 0
    copied = 0
    if os.path.isdir(old):
        _MIGRATION["from"] = old
        exact = ("razer_tray_config.json", "razer_tray_rates.json",
                 ".razer_tray_autostart", ".razer_tray_promoted", "razer_tray.log")
        try:
            names = os.listdir(old)
        except OSError:
            names = []
        for name in names:
            if not os.path.isfile(os.path.join(old, name)):
                continue
            wanted = name in exact
            if name.startswith("battery_history_") and name.endswith(".json"):
                wanted = True
            if name.startswith("usage_") and name.endswith(".json"):
                wanted = True
            if not wanted:
                continue
            dst = os.path.join(target, name)
            if not os.path.exists(dst) and _copy_file_atomic(os.path.join(old, name), dst):
                copied += 1
        old_assets = os.path.join(old, "assets")
        if os.path.isdir(old_assets):
            new_assets = os.path.join(target, "assets")
            try:
                os.makedirs(new_assets, exist_ok=True)
                for name in os.listdir(old_assets):
                    if not name.lower().endswith((".png", ".ico", ".jpg", ".jpeg", ".webp")):
                        continue
                    src = os.path.join(old_assets, name)
                    dst = os.path.join(new_assets, name)
                    if os.path.isfile(src) and not os.path.exists(dst) and _copy_file_atomic(src, dst):
                        copied += 1
            except OSError:
                pass
    try:
        with open(marker, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"from": old, "to": target, "copied": copied,
                       "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, fh, ensure_ascii=False)
    except OSError:
        pass
    _MIGRATION["copied"] = copied
    return copied


def _pick_data_dir() -> str:
    """数据目录（电量历史 / 配置 / 运行日志）。

    * 环境变量 VOLTPEBBLE_DATA（兼容旧 RAZER_TRAY_DATA）优先，测试/便携不自动迁移；
    * 脚本目录里已经有老数据就继续用（源码调试不丢历史曲线）；
    * 否则用 %LOCALAPPDATA%\\Voltpebble；首次从旧目录复制用户数据，不删旧备份。
    """
    env = os.environ.get("VOLTPEBBLE_DATA") or os.environ.get("RAZER_TRAY_DATA")
    if env:
        try:
            os.makedirs(env, exist_ok=True)
        except OSError:
            pass
        else:
            return env
    legacy = ("battery_history.json", "razer_tray_config.json", "razer_tray.log")
    if (not FROZEN and _writable(SCRIPT_DIR)
            and any(os.path.exists(os.path.join(SCRIPT_DIR, n)) for n in legacy)):
        return SCRIPT_DIR
    target = os.path.join(LOCALAPPDATA, APP_NAME)
    try:
        os.makedirs(target, exist_ok=True)
    except OSError:
        return SCRIPT_DIR
    if not _writable(target):
        return SCRIPT_DIR
    # 只有冻结的用户程序才迁移真实 LocalAppData；源码调试/打包工具 import 本模块时
    # 不应该动用户旧目录（否则开发机上提前复制会与仍在运行的旧版产生写入时间差）。
    if FROZEN:
        try:
            _migrate_legacy_data(target)
        except Exception:
            pass
    return target


DATA_DIR = _pick_data_dir()
APP_LOG = os.path.join(DATA_DIR, "razer_tray.log")
CONFIG_FILE = os.path.join(DATA_DIR, "razer_tray_config.json")
# 续航学习数据（每只鼠标的基准放电速率），和用户配置分开放：
# 用户会打开 razer_tray_config.json 手动改选项，这张表是程序自己维护的。
RATES_FILE = os.path.join(DATA_DIR, "razer_tray_rates.json")
AUTOSTART_MARKER = os.path.join(DATA_DIR, ".razer_tray_autostart")
PROMOTE_MARKER = os.path.join(DATA_DIR, ".razer_tray_promoted")
TEST_TRIGGER = os.path.join(DATA_DIR, "notify_test.trigger")
LEGACY_HISTORY = os.path.join(SCRIPT_DIR, "battery_history.json")
# 「启动」文件夹：优化软件（联想电脑管家之类）会把 Run 里的自启项搬走，
# 这里放一个 .vbs 当备用自启方式（实测这种能活下来，而且不闪黑窗口）。
STARTUP_DIR = os.path.join(os.environ.get("APPDATA", ""),
                           r"Microsoft\Windows\Start Menu\Programs\Startup")
STARTUP_CMD = os.path.join(STARTUP_DIR, APP_NAME + ".vbs")

# 电量历史的脏数据防线（2026-09-30 修 bug 时加的）：
#   1. 拔线时程序会自动切到另一只鼠标，历史曾经写进"当前设备"的文件里，
#      导致 A 鼠标的曲线跑到 B 鼠标的历史文件里（实测 165 的文件成了 190 的副本）；
#   2. 被切到的那只鼠标可能只有几个月前的旧日志，那条过期读数也被当成"现在"记了下来
#      （实测混进一条 2026-04-13 的点，曲线/估算全被它带偏）。
# 现在按设备分开存、过期读数不记，读写时再顺手清理历史里的孤立远期点。
HISTORY_SPAN_DAYS = 90        # 比该文件最新点还早这么多天的点当作脏数据丢掉
RECORD_MAX_AGE_HOURS = 24.0   # 读数比现在旧这么多小时就不写进历史
STALE_DISPLAY_HOURS = 6.0     # 读数旧到这个程度就在界面上标"数据过时"
DEVICE_ALIVE_SECONDS = 900.0  # 设备日志这么久内还在写，就认为这只鼠标"在用"
DEVICE_MAX_IDLE_DAYS = 30     # 超过这么多天没露面的设备自动从列表里去掉
OFF_GRACE_SECONDS = 1800.0    # "已关闭/未连接"与正常读数并存时，先信正常读数的时限

# Synapse 日志目录（RAZER_LOG_DIR 可覆盖：多设备测试、便携安装）
LOG_DIR = (os.environ.get("RAZER_LOG_DIR")
           or os.path.join(LOCALAPPDATA, "Razer", "RazerAppEngine", "User Data", "Logs"))
FILE_PREFIX = "products_"
FILE_SUFFIX = ".log"
FILE_MARK = "_mw"          # products_190_mw {GUID}.log
# 只认设备页会话日志：products_<productId>_mw {GUID}[序号].log
# （排除 products_3841_mw_manifest.json.log 这类非设备文件、以及 _ui 日志）
LOG_NAME_RE = re.compile(r"^products_(\d+)_mw \{.+\}.*\.log$")
# 除了设备页日志，Synapse 的托盘/桌面小组件日志里也有同一份设备 JSON，
# 而且刷新更及时（实测比设备页日志快 30~60 秒），一并作为电量数据源
AUX_LOG_PATTERNS = ("systray*.log", "dashboard*.log")
AUX_LOG_MAX_AGE = 1800     # 只考虑最近半小时内写过的辅助日志
POLL_SECONDS = 5.0         # 轮询日志间隔
PRUNE_SECONDS = 6 * 3600.0  # 每隔这么久检查一次"长期未使用的设备"

# ---- 「在用时长」计时（面板「最近 7 天耗电」里的「在用约 N 小时」）------------ #
# 为什么不再按电量掉多少倒推：记录点是「电量一变就记、没变最多每 30 分钟补一个」，
# 于是一次 1% 的掉电被切成两段（长的那段 drop=0 被丢掉），统计出来只有实际的一半左右。
# 2026-10-28 实测：09:07–21:50 电量 87%→75%，真实跨度 12.7 小时，旧口径只算出 2.7 小时。
# 现在改成真计时：轮询线程每 5 秒看一眼系统空闲时间，有人在动就按秒累加。
USAGE_IDLE_LIMIT_S = 180.0   # 系统 3 分钟没有任何键鼠输入，就当作"没在用"，这段时间不计
USAGE_FLUSH_SECONDS = 60.0   # 每攒这么多秒落一次盘（崩溃最多丢一分钟）
USAGE_KEEP_DAYS = 400        # 按自然日累加，保留这么多天
MAX_FILES = 8              # 同一设备最多参与解析的会话日志数量

TS_RE = re.compile(r"\[(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2}):(\d{2})\.(\d{3})\]")

# 日志里的 JSON 有时是原样、有时被转义（\"powerStatus\"），两种都要认。
_BS = r"\\?"                      # 可选的反斜杠
_OBJ_RE = re.compile(r"powerStatus" + _BS + r'"?\s*:\s*' + _BS + r"\{([^{}]*)\}")
# 状态必须是字符串（Charging / NoCharge_BatteryFull / off）；
# 数字 0 是页面初始化时的占位记录（{"chargingStatus":0,"level":0}），需要忽略。
_STATUS_RE = re.compile(r"chargingStatus" + _BS + r'"?\s*:\s*' + _BS + r'"?([A-Za-z_]\w*)')
_LEVEL_RE = re.compile(r"(?<![A-Za-z_])level" + _BS + r'"?\s*:\s*(\d+)')
NAME_RE = re.compile(r"zh-cn" + _BS + r'"?\s*:\s*' + _BS + r'"?([^"\\]{2,64})')

# 事件驱动记录：插拔电源线、电量变化时 Synapse 会立刻写一条 BATTERY_CHANGE_EVENT，
# 比"轮询快照"及时得多（快照要等下一次状态落盘）。
#   "eventId":49,"eventIdDesc":"BATTERY_CHANGE_EVENT","eventValue":{
#       "batteryLevel":55,"chargingStatus":0,"chargingStatusDesc":"NO_CHARGE_BATTERY_FULL",
#       "powerSourceStatus":0,"powerSourceStatusDesc":"EXTERNAL_POWER_REMOVED", ...}
_BATT_EVENT_RE = re.compile(r"BATTERY_CHANGE_EVENT")
_EV_VALUE_RE = re.compile(r'"eventValue"\s*:\s*\{([^{}]*)\}')
_EV_LEVEL_RE = re.compile(r'"batteryLevel"\s*:\s*(\d+)')
_EV_CHARGE_RE = re.compile(r'"chargingStatusDesc"\s*:\s*"([^"]*)"')
_EV_POWER_RE = re.compile(r'"powerSourceStatusDesc"\s*:\s*"([^"]*)"')

CHUNK_BYTES = 256 * 1024    # 向前分块回看
MAX_SCAN_BYTES = 8 * 1024 * 1024


COLOR_GOOD = (46, 204, 113)     # >= 50%
COLOR_MID = (243, 156, 18)      # 20% ~ 49%
COLOR_LOW = (231, 76, 60)       # < 20%
COLOR_UNKNOWN = (127, 140, 141)
COLOR_TEXT = (255, 255, 255)
COLOR_BOLT = (255, 235, 59)


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #

def log(msg: str) -> None:
    """写日志文件（pythonw 无控制台时也能排查问题）。"""
    try:
        if os.path.exists(APP_LOG) and os.path.getsize(APP_LOG) > 1024 * 1024:
            os.replace(APP_LOG, APP_LOG + ".old")
        with open(APP_LOG, "a", encoding="utf-8") as fh:
            fh.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


def single_instance() -> bool:
    """同名互斥体，避免开机自启 + 手动启动出现两个托盘图标。"""
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW(None, False, "Global\\" + APP_NAME + "_mutex")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def prepare_runtime() -> None:
    """打包成无控制台 exe 后的收尾工作。

    * ``sys.stdout`` / ``sys.stderr`` 在 windowed 版 exe 里是 None，谁 print 一下就崩，
      所以换成 devnull；
    * 任何没被接住的异常都写进日志 —— 否则托盘点一下没反应，用户和我们都看不到原因。
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name, None) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass

    def hook(exc_type, exc, tb):
        log("未捕获异常:\n%s" % "".join(traceback.format_exception(exc_type, exc, tb)))

    def thread_hook(args):
        log("线程 %s 未捕获异常: %r"
            % (getattr(args.thread, "name", "?"), args.exc_value))

    sys.excepthook = hook
    try:
        threading.excepthook = thread_hook
    except AttributeError:          # Python < 3.8
        pass

    _track_mei_dir()


def _track_mei_dir() -> None:
    """记录本次 onefile 解压出的 _MEIxxxx 目录，只记账、不在这里删别人的。

    面板是另一个进程，用的也是自己的解压目录；启动时顺手清理会让对方 PyInstaller
    收尾失败，弹出「Failed to remove temporary directory」，看起来像程序坏了。
    真正的清理放在托盘菜单「清理临时文件」里，由用户显式触发。
    """
    mei = getattr(sys, "_MEIPASS", "")
    if not (getattr(sys, "frozen", False) and mei):
        return
    # 文件夹版（1.7.4 起）的 _MEIPASS 指向 exe 旁边的 _internal，不是 %TEMP% 里的解压目录。
    # 记进清理列表的话，「清理临时文件」会把它当成残留直接删掉，程序就起不来了。
    if not os.path.basename(os.path.normpath(mei)).upper().startswith("_MEI"):
        return
    try:
        import selfupdate
        selfupdate.record_mei_dir(selfupdate.mei_dirs_file(DATA_DIR), mei)
    except Exception:               # pragma: no cover
        pass


def _started_flag_path() -> str:
    # 冻结后 SCRIPT_DIR 是 PyInstaller 的临时解包目录（启动完就删），
    # 标记必须写在 exe 旁边，更新脚本才等得到。
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(os.path.abspath(sys.executable)),
                            "started.flag")
    return os.path.join(SCRIPT_DIR, "started.flag")


def _write_started_marker() -> None:
    """写「启动标记」，更新脚本靠它确认新版本真的起来了。

    PyInstaller 起不来时进程并没有马上消失——它正弹着「Failed to load Python DLL」
    的错误框，只看进程会被骗过去，所以让程序自己留个记号。
    """
    if not getattr(sys, "frozen", False):
        return
    try:
        with open(_started_flag_path(), "w", encoding="utf-8") as fh:
            fh.write("%s %s\n" % (APP_VERSION, time.strftime("%Y-%m-%d %H:%M:%S")))
    except OSError:
        pass


def _configured_language() -> str:
    """Current tray language for helpers that are not handed the shared cfg dict."""
    try:
        return normalize_language(load_config().get("language"))
    except Exception:
        return "zh-CN"


def _cleanup_temp_dirs(icon=None) -> None:
    """托盘菜单：清理运行残留的解压目录，结束后报告释放了多少空间。

    只碰一小时以前创建的目录：正在运行的实例目录可能是刚解压出来的，
    改名/删除会让它自己报「Failed to load Python DLL」。
    """
    import selfupdate
    import tempfile
    import time
    lang = _configured_language()
    count = 0
    freed = 0
    cutoff = time.time() - 3600
    try:
        mine = os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "") or ""))
        temp = tempfile.gettempdir()
        for name in os.listdir(temp):
            if not name.startswith("_MEI"):
                continue
            path = os.path.join(temp, name)
            if not os.path.isdir(path):
                continue
            if mine and os.path.normcase(os.path.abspath(path)) == mine:
                continue
            try:
                if os.path.getmtime(path) > cutoff:
                    continue
            except OSError:
                continue
            size = selfupdate.dir_size(path)
            if selfupdate.remove_dir_if_idle(path):
                count += 1
                freed += size
    except Exception as exc:        # pragma: no cover
        log("清理临时目录失败: %r" % (exc,))
        if icon is not None:
            icon.notify(tray_t(lang, "cleanup.failed", error=exc),
                        tray_t(lang, "cleanup.title"))
        return
    if icon is not None:
        title = tray_t(lang, "cleanup.title")
        if count:
            key = "cleanup.done_one" if count == 1 else "cleanup.done_many"
            icon.notify(tray_t(lang, key, count=count,
                               size="%.0f" % (freed / 1024.0 / 1024.0)), title)
        else:
            icon.notify(tray_t(lang, "cleanup.none"), title)


# --------------------------------------------------------------------------- #
# 电量数据源：解析 Synapse 日志
# --------------------------------------------------------------------------- #

class Reading:
    """一次电量读数。"""

    __slots__ = ("when", "level", "status", "device", "path", "power", "event", "pid")

    def __init__(self, when: datetime, level: int, status: str, device: str, path: str,
                 power: Optional[str] = None, event: bool = False,
                 pid: Optional[str] = None):
        self.when = when
        self.level = level
        self.status = status
        self.device = device
        self.path = path
        self.power = power        # EXTERNAL_POWER_CONNECTED / REMOVED（来自事件日志）
        self.event = event        # 是否来自事件驱动的记录（插拔线/电量变化）
        self.pid = pid            # 这条读数属于哪只鼠标（文件名里的产品号）

    @property
    def charging(self) -> bool:
        # 状态有两种写法："NoCharge_BatteryFull"（页面）和 "NO_CHARGE_BATTERY_FULL"（事件），
        # 都含 "charge"，所以先去下划线再排除 "nocharge"。
        status = self.status.lower().replace("_", "").replace(" ", "")
        return "charg" in status and "nocharge" not in status

    @property
    def plugged(self) -> Optional[bool]:
        """是否插着电源线；未知返回 None。"""
        if not self.power:
            return None
        return "CONNECTED" in self.power.upper()

    @property
    def off(self) -> bool:
        s = self.status.lower().replace("_", "").replace(" ", "")
        return s == "off" or (self.level <= 0 and "nocharge" not in s)

    @property
    def age_hours(self) -> float:
        """这条读数离现在多久了（小时）。"""
        return (datetime.now() - self.when).total_seconds() / 3600.0

    @property
    def stale(self) -> bool:
        """数据是否已经过时（设备拔了、只剩几个月前的旧日志时会这样）。"""
        return self.age_hours > STALE_DISPLAY_HOURS

    def describe(self, lang: str = "zh-CN") -> str:
        if self.off:
            return tray_t(lang, "state.device_off")
        if self.charging:
            return tray_t(lang, "state.charging")
        if self.plugged and self.level < 100:
            return tray_t(lang, "state.plugged_not_charging")
        if self.level >= 100:
            return tray_t(lang, "state.full_not_charging")
        return tray_t(lang, "state.discharging")


def log_files(pid: Optional[str] = None) -> list:
    """返回"当前选中设备"（或指定 productId）的候选日志 [(path, mtime, size), ...]。

    同一个鼠标会同时存在多个会话文件：无线接收器一个容器 GUID、
    插线充电时是另一个容器 GUID，文件名形如 products_190_mw {GUID}4.log。
    其它雷蛇设备的日志（products_165_…）也会混在同一个目录里，所以按设备分组后再取。
    """
    if pid is None:
        dev = selected_device()
        if dev is None:
            return []
        return list(dev["files"])
    entries = [e for e in _log_entries() if e[3] == pid]
    return [(p, m, s) for p, m, s, _ in entries[:MAX_FILES]]


def _log_entries() -> list:
    """[(path, mtime, size, productId), ...]，按修改时间倒序。"""
    entries = []
    try:
        names = os.listdir(LOG_DIR)
    except OSError:
        return entries
    for name in names:
        m = LOG_NAME_RE.match(name)
        if not m:
            continue
        path = os.path.join(LOG_DIR, name)
        try:
            st = os.stat(path)
        except OSError:
            continue
        entries.append((path, st.st_mtime, st.st_size, m.group(1)))
    entries.sort(key=lambda item: item[1], reverse=True)
    return entries


# --------------------------------------------------------------------------- #
# 多设备：发现所有雷蛇设备 + 选择当前设备
# --------------------------------------------------------------------------- #

_DEV_CACHE = {"key": None, "at": 0.0, "value": []}
DEVICE_CACHE_SECONDS = 15.0


def _tail_text(path: str, budget: int) -> str:
    try:
        size = os.path.getsize(path)
    except OSError:
        return ""
    take = min(size, budget)
    try:
        with open(path, "rb") as fh:
            fh.seek(size - take)
            return fh.read(take).decode("utf-8", "replace")
    except OSError:
        return ""


def _device_meta(path: str, budget: int = 768 * 1024) -> dict:
    """扫设备日志尾部，取名称/序列号/ID 别名/电量读数。"""
    meta = {"name": None, "name_en": None, "serial": None, "category": None,
            "ids": set(), "level": None, "status": None, "when": None}
    text = _tail_text(path, budget)
    if not text:
        return meta
    reading = _scan_block(text, path)
    if reading is not None:
        meta["level"] = reading.level
        meta["status"] = reading.status
        meta["when"] = reading.when
        if reading.device and reading.device != "Razer 鼠标":
            meta["name"] = reading.device
    for line in reversed(text.splitlines()):
        if "serialNumber" not in line or "powerStatus" not in line:
            continue
        dev = _json_from_line(line)
        if not dev:
            continue
        names = dev.get("name") or dev.get("productName") or {}
        if isinstance(names, dict):
            meta["name"] = names.get("zh-cn") or names.get("en") or meta["name"]
            meta["name_en"] = names.get("en")
        elif isinstance(names, str):
            meta["name"] = names
        meta["serial"] = dev.get("serialNumber") or meta["serial"]
        meta["category"] = dev.get("category") or meta["category"]
        for key in ("productId", "realProductId"):
            val = dev.get(key)
            if val is not None:
                meta["ids"].add(str(val))
        break
    return meta


def _is_idle(dev: dict, now: Optional[float] = None) -> bool:
    """这只设备是不是"长期未使用"（日志很久没更新过）。"""
    now = time.time() if now is None else now
    cutoff = now - DEVICE_MAX_IDLE_DAYS * 86400
    when_old = dev["when"] is None or dev["when"].timestamp() < cutoff
    return dev["mtime"] < cutoff and when_old


def log_devices(force: bool = False, include_stale: bool = False) -> list:
    """所有在本机留下过日志的雷蛇设备。

    返回列表，每项：
        {"pid": 文件名里的产品ID, "ids": {别名ID...}, "name", "name_en", "serial",
         "category", "level", "status", "when", "mtime", "files": [(path, mtime, size)]}

    注意：文件名里的 productId 和 JSON 里的 productId 有时不一致
    （实测 products_165_… 文件里写的是 "productId":166），所以两者都收进 "ids"，
    读取辅助日志（systray/dashboard）时按别名或序列号匹配。

    include_stale=False（默认）时，超过 DEVICE_MAX_IDLE_DAYS 天没露面的设备不返回
    —— 用户要求"自动去除长期未使用的设备"，这样拔掉的旧鼠标不会再来抢当前设备。
    """
    entries = _log_entries()
    key = tuple((p, int(m)) for p, m, _s, _pid in entries[:40])
    now = time.time()
    if (not force and _DEV_CACHE["value"] and _DEV_CACHE["key"] == key
            and now - _DEV_CACHE["at"] < DEVICE_CACHE_SECONDS):
        devices = _DEV_CACHE["value"]
    else:
        groups: dict = {}
        for path, mtime, size, pid in entries:
            groups.setdefault(pid, []).append((path, mtime, size))

        devices = []
        for pid, files in groups.items():
            files.sort(key=lambda item: -item[1])
            info = {"name": None, "name_en": None, "serial": None, "category": None,
                    "level": None, "status": None, "when": None}
            ids = {pid}
            # 日志会轮转：新会话文件刚建出来时里面还没有设备名、也没有可解析的读数。
            # 只看最新那一个文件的话，设备名会退化成"雷蛇设备 190"，而且因为"没有读数"
            # 被挤出当前设备（2026-10-02 用户报：正常用着突然切到另一只鼠标）。
            # 所以按字段往前多翻最多 3 个文件，谁有就用谁的。
            for path, mtime, size in files[:3]:
                meta = _device_meta(path)
                ids |= {str(i) for i in meta["ids"]}
                for field in ("name", "name_en", "serial", "category"):
                    if not info[field] and meta[field]:
                        info[field] = meta[field]
                if info["when"] is None and meta["when"] is not None:
                    info["level"] = meta["level"]
                    info["status"] = meta["status"]
                    info["when"] = meta["when"]
                if info["name"] and info["when"] is not None:
                    break
            devices.append({
                "pid": pid,
                "ids": ids,
                "name": info["name"] or ("雷蛇设备 %s" % pid),
                "name_en": info["name_en"] or "",
                "serial": info["serial"],
                "category": info["category"],
                "level": info["level"],
                "status": info["status"],
                "when": info["when"],
                "mtime": max(m for _p, m, _s in files),
                "files": [(p, m, s) for p, m, s in files[:MAX_FILES]],
            })
        devices.sort(key=lambda d: (d["when"] is not None,
                                    d["when"] or datetime.min,
                                    d["mtime"]), reverse=True)
        _DEV_CACHE.update(key=key, at=now, value=devices)
    if include_stale:
        return devices
    return [d for d in devices if not _is_idle(d, now)]


def selected_device(cfg: Optional[dict] = None) -> Optional[dict]:
    """当前要显示的设备：配置里指定了就听配置，否则自动挑"现在真的在用"的那个。

    "在用"的判据有两条，满足其一即可：
      1. 解析得到的最新读数在 STALE_DISPLAY_HOURS 之内；
      2. 它自己的日志在 DEVICE_ALIVE_SECONDS 内还被写过（Synapse 连着鼠标时一直在写）。
    只看第 1 条会出事：日志轮转、新会话文件刚建出来时里面还没有读数，
    "当前设备"会在一瞬间变成"没有读数"而被另一只很久没用的鼠标顶掉
    （2026-10-02 用户报：正常用着突然切到毒蝰 V2，显示的是 4 月的 44%）。
    """
    devices = log_devices()
    if not devices:
        return None
    if cfg is None:
        try:
            cfg = load_config()
        except Exception:
            cfg = {}
    want = str(cfg.get("device", "auto") or "auto")
    if want != "auto":
        for dev in devices:
            if want == dev["pid"] or want in dev["ids"]:
                return dev
        log("配置里指定的设备 %s 没有日志，回退到自动选择" % want)

    now = datetime.now()
    cutoff = now - timedelta(hours=STALE_DISPLAY_HOURS)
    alive_before = time.time() - DEVICE_ALIVE_SECONDS

    def _rank(dev: dict):
        # 有读数的按读数时间排，没有读数的（刚轮转）按文件写入时间排，且排在最后
        return (dev["when"] is not None,
                dev["when"] or datetime.min,
                dev["mtime"])

    live = [d for d in devices
            if (d["when"] is not None and d["when"] >= cutoff) or d["mtime"] >= alive_before]
    if live:
        return max(live, key=_rank)
    with_reading = [d for d in devices if d["when"] is not None]
    if with_reading:
        return max(with_reading, key=lambda d: d["when"])
    return max(devices, key=lambda d: datetime.fromtimestamp(d["mtime"]))


def prune_stale_devices(days: int = DEVICE_MAX_IDLE_DAYS) -> list:
    """自动去除长期未使用的设备：删掉它们的历史文件，并让它们不再出现在列表里。

    判定用设备日志的最后写入时间（`mtime`）——比"最后一次电量读数"可靠，
    因为充满后停在一处不动时 Synapse 也还在写日志。
    返回被清理的设备 [{"pid", "name", "idle_days"}]，供调用方记日志。
    """
    now = time.time()
    cutoff = now - days * 86400
    removed = []
    keep = active_product_id()
    for dev in log_devices(force=True, include_stale=True):
        if not _is_idle(dev, now) or dev["pid"] == keep:
            continue
        path = history_file(dev["pid"])
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError as exc:
            log("清理 %s 的历史文件失败: %r" % (dev["pid"], exc))
            continue
        idle_days = (now - dev["mtime"]) / 86400.0
        removed.append({"pid": dev["pid"], "name": dev["name"], "idle_days": idle_days})
    if removed:
        log("已清理长期未使用的设备: %s"
            % "、".join("%s（%s，%d 天没露面）" % (d["name"], d["pid"], d["idle_days"])
                        for d in removed))
    return removed


def device_aliases() -> set:
    """当前设备的全部 ID 别名（用于过滤 systray/dashboard 日志）。"""
    dev = selected_device()
    return set(dev["ids"]) if dev else set()


def device_label(dev: Optional[dict] = None) -> str:
    """菜单里显示的设备名（中文名 + 英文名/序列号尾巴）。"""
    dev = dev if dev is not None else selected_device()
    if dev is None:
        return "未发现雷蛇设备"
    label = dev["name"] or ""
    en = dev["name_en"] or ""
    if en and en.strip().lower() != label.strip().lower():
        label = "%s（%s）" % (label, en)
    return label or ("雷蛇设备 %s" % dev["pid"])


def active_product_id(cfg: Optional[dict] = None) -> Optional[str]:
    dev = selected_device(cfg)
    return dev["pid"] if dev else None


def aux_log_files(limit: int = 3) -> list:
    """托盘/小组件日志 [(path, mtime, size), ...]，按修改时间倒序。"""
    import glob
    import time as _time
    out = []
    now = _time.time()
    for pattern in AUX_LOG_PATTERNS:
        for path in glob.glob(os.path.join(LOG_DIR, pattern)):
            try:
                st = os.stat(path)
            except OSError:
                continue
            if now - st.st_mtime > AUX_LOG_MAX_AGE:
                continue
            out.append((path, st.st_mtime, st.st_size))
    out.sort(key=lambda item: item[1], reverse=True)
    return out[:limit]


def _pid_from_path(path: str) -> Optional[str]:
    """从设备页日志文件名里取产品号：products_190_mw {GUID}4.log -> 190。"""
    m = LOG_NAME_RE.match(os.path.basename(path))
    return m.group(1) if m else None


def _scan_block(text: str, path: str) -> Optional[Reading]:
    """在文本块里找出时间戳最新的有效读数（没有则返回 None）。

    同时认两种记录：轮询快照里的 powerStatus，以及事件驱动的 BATTERY_CHANGE_EVENT
    （后者带 powerSourceStatusDesc，插拔电源线的瞬间就会写一条）。
    """
    current_ts: Optional[datetime] = None
    best: Optional[Reading] = None
    for line in text.splitlines():
        m = TS_RE.search(line)
        if m:
            try:
                current_ts = datetime(*[int(g) for g in m.groups()[:6]],
                                      int(m.group(7)) * 1000)
            except ValueError:
                current_ts = None
        elif current_ts is None:
            continue           # 分块读取时开头可能是半行，跳过

        reading = None
        when = current_ts or datetime.now()
        device = ""
        nm = NAME_RE.search(line)
        if nm:
            device = nm.group(1)
        device = device or "Razer 鼠标"

        if _BATT_EVENT_RE.search(line):
            ev = _EV_VALUE_RE.search(line)
            if ev:
                body = ev.group(1)
                lv = _EV_LEVEL_RE.search(body)
                st = _EV_CHARGE_RE.search(body)
                pw = _EV_POWER_RE.search(body)
                if lv and st:
                    reading = Reading(when, int(lv.group(1)), st.group(1), device, path,
                                      power=pw.group(1) if pw else None, event=True,
                                      pid=_pid_from_path(path))
        elif "powerStatus" in line:
            obj = _OBJ_RE.search(line)
            if obj:
                body = obj.group(1)
                st = _STATUS_RE.search(body)
                lv = _LEVEL_RE.search(body)
                if st and lv:
                    reading = Reading(when, int(lv.group(1)), st.group(1), device, path,
                                      pid=_pid_from_path(path))
        if reading is not None and (best is None or reading.when >= best.when):
            best = reading
    return best


def parse_aux_reading(path: str, product_id: Optional[str] = None,
                      ids: Optional[set] = None,
                      serial: Optional[str] = None) -> Optional[Reading]:
    """从托盘/小组件日志里读出目标设备的最近电量（只认状态为字符串的记录）。

    同一个文件里可能同时存在多只雷蛇设备的状态，所以按「productId 别名或序列号」过滤：
    文件名里的 productId 和 JSON 里的 productId 可能不一致（实测 165 vs 166），
    序列号又是唯一且稳定的，两个都拿来匹配。
    """
    want_ids = set(str(x) for x in (ids or ()))
    if product_id is not None:
        want_ids.add(str(product_id))
    try:
        size = os.path.getsize(path)
        budget = min(size, MAX_SCAN_BYTES)
        with open(path, "rb") as fh:
            scanned = 0
            while scanned < budget:
                take = min(CHUNK_BYTES, budget - scanned)
                fh.seek(size - scanned - take)
                text = fh.read(take).decode("utf-8", "replace")
                for line in reversed(text.splitlines()):
                    if '"powerStatus"' not in line:
                        continue
                    dev = _json_from_line(line)
                    if not dev:
                        continue
                    if want_ids or serial:
                        dev_ids = set()
                        for key in ("productId", "realProductId"):
                            if dev.get(key) is not None:
                                dev_ids.add(str(dev[key]))
                        dev_serial = (dev.get("serialNumber")
                                      or dev.get("displayedSerialNumber"))
                        hit = bool(want_ids & dev_ids)
                        if not hit and serial and dev_serial:
                            hit = str(dev_serial).strip() == str(serial).strip()
                        if not hit:
                            continue
                    pwr = dev.get("powerStatus") or {}
                    status, level = pwr.get("chargingStatus"), pwr.get("level")
                    if not isinstance(status, str) or not isinstance(level, int):
                        continue        # 占位记录（状态是数字）跳过
                    when = datetime.now()
                    m = TS_RE.search(line)
                    if m:
                        try:
                            when = datetime(*[int(g) for g in m.groups()[:6]],
                                            int(m.group(7)) * 1000)
                        except ValueError:
                            pass
                    name = ((dev.get("name") or {}).get("zh-cn")
                            or (dev.get("productName") or {}).get("en")
                            or "Razer 鼠标")
                    return Reading(when, level, status, name, path, pid=product_id)
                scanned += take
    except OSError:
        return None
    return None


def parse_last_reading(path: str) -> Optional[Reading]:
    """从文件末尾向前分块回看，返回最近一条有效电量记录。

    日志文件会被大量无关内容撑大（单个文件能到 5MB、十几分钟就写满），
    只读最后 512KB 未必能找到电量记录，所以按块向前扫描，
    找到一条就停，最多回看 MAX_SCAN_BYTES。
    """
    try:
        size = os.path.getsize(path)
        budget = min(size, MAX_SCAN_BYTES)
        with open(path, "rb") as fh:
            scanned = 0
            while scanned < budget:
                take = min(CHUNK_BYTES, budget - scanned)
                fh.seek(size - scanned - take)
                text = fh.read(take).decode("utf-8", "replace")
                reading = _scan_block(text, path)
                if reading is not None:
                    return reading
                scanned += take
    except OSError:
        return None
    return None


# --------------------------------------------------------------------------- #
# 设备信息（面板用）：完整设备 JSON
# --------------------------------------------------------------------------- #

def _json_from_line(line: str) -> Optional[dict]:
    """从日志行里抠出设备 JSON 对象（含数组形式 [{...}]），带括号配对。"""
    start = -1
    for pat in ('[{"serialNumber"', '{"serialNumber"',
                '[{"productId"', '{"productId"'):
        i = line.find(pat)
        if i >= 0 and (start < 0 or i < start):
            start = i
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for k in range(start, len(line)):
        ch = line[k]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(line[start:k + 1])
                except ValueError:
                    return None
                if isinstance(obj, list):
                    obj = obj[0] if obj else None
                return obj if isinstance(obj, dict) else None
    return None


def _walk_json(obj, depth=0):
    """深度优先遍历嵌套 JSON，产出 (key, value) 对。"""
    if depth > 8:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            for pair in _walk_json(v, depth + 1):
                yield pair
    elif isinstance(obj, list):
        for item in obj:
            for pair in _walk_json(item, depth + 1):
                yield pair


def _line_when(line: str, fallback: datetime) -> datetime:
    """取日志行首的时间戳，失败就用文件 mtime。"""
    m = TS_RE.search(line)
    if not m:
        return fallback
    try:
        return datetime(*[int(g) for g in m.groups()[:6]], int(m.group(7)) * 1000)
    except ValueError:
        return fallback


# 报告率（轮询率）不写在设备快照里，只出现在这些行：
#   [updateUI] MW_UPDATE_POLLING_RATE_LOCALSTORAGE_ACTION_DEVICE {"value":{"params":{"pollingRate":2000}}}
#   set polling rate result 301 {"compactDeviceData":…,"pollingRate":{"currValue":…}}
# 老会话日志里还有带无线/游戏内的完整设置对象：
#   "pollingRate":2000,"pollingRateWireless":2000,"lowPowerMode":30,
#   "inGamePollingRate":{"state":0,"wired":1000,"wireless":2000}
_POLL_RES = (
    ("pollingRate", re.compile(r'"pollingRate"' + _BS + r'"?\s*:\s*(\d+)')),
    ("pollingRateWireless", re.compile(r'"pollingRateWireless"' + _BS
                                       + r'"?\s*:\s*(\d+)')),
    ("lowPowerMode", re.compile(r'"lowPowerMode"' + _BS + r'"?\s*:\s*(\d+)')),
)
_IN_GAME_RE = re.compile(r'"inGamePollingRate"' + _BS + r'"?\s*:\s*'
                         + _BS + r'?\{([^{}]*)\}')
_IN_GAME_FIELDS = ("state", "wired", "wireless")
_POLLING_CACHE = {"key": None, "value": None, "at": 0.0}


def _scan_polling_file(path: str, mtime: datetime, budget: int = 1024 * 1024):
    """在单个日志文件尾部找报告率设置（由新到旧，每个字段取最新值）。"""
    try:
        size = os.path.getsize(path)
        take = min(size, budget)
        with open(path, "rb") as fh:
            fh.seek(size - take)
            text = fh.read(take).decode("utf-8", "replace")
    except OSError:
        return None
    out: dict = {}
    when = None
    for line in reversed(text.splitlines()):
        hit = False
        for key, rx in _POLL_RES:
            m = rx.search(line)
            if m and key not in out:
                out[key] = int(m.group(1))
                hit = True
        if "inGamePollingRate" not in out:
            m = _IN_GAME_RE.search(line)
            if m:
                vals = {}
                for field in _IN_GAME_FIELDS:
                    mm = re.search(r'"%s"' % field + _BS + r'"?\s*:\s*(-?\d+)',
                                   m.group(1))
                    if mm:
                        vals[field] = int(mm.group(1))
                if vals:
                    out["inGamePollingRate"] = vals
                    hit = True
        if hit and when is None:
            when = _line_when(line, mtime)
        if len(out) >= len(_POLL_RES) + 1:
            break
    if not out:
        return None
    out["when"] = when or mtime
    out["path"] = path
    return out


def scan_polling(max_age: float = 60.0) -> Optional[dict]:
    """最近一次报告率设置（设置值，不是实时测量值）。带 60 秒缓存。

    只翻日志尾部 1MB，而且报告率是设置项、很少改，所以缓存完全够用。
    """
    files = []
    for fn in (log_files, aux_log_files):
        try:
            files.extend(fn())
        except Exception:
            pass
    seen, uniq = set(), []
    for path, mtime, _size in sorted(files, key=lambda x: -x[1]):
        if path in seen:
            continue
        seen.add(path)
        uniq.append((path, mtime))
    key = tuple((p, int(m)) for p, m in uniq[:8])
    now = time.time()
    if (_POLLING_CACHE["value"] is not None
            and _POLLING_CACHE["key"] == key
            and now - _POLLING_CACHE["at"] < max_age):
        return _POLLING_CACHE["value"]
    best = None
    for path, mtime in uniq[:6]:
        got = _scan_polling_file(path, datetime.fromtimestamp(mtime))
        if got and (best is None or got["when"] > best["when"]):
            best = got
    _POLLING_CACHE.update(key=key, value=best, at=now)
    return best


def parse_device_info() -> Optional[dict]:
    """读取当前活跃设备日志里最近一条完整设备信息。

    返回 {"when": datetime, "data": {...}, "path": str, "dpi": {...}|None}；
    读不到返回 None。设备信息行形如：
        [2026/09/23 19:28:16.175] info: [saveRuntimeDataToWindowStorage] {"serialNumber":…}
    """
    files = log_files()
    if not files:
        return None
    path = files[0][0]
    dpi_state = parse_dpi_state(path)
    try:
        size = os.path.getsize(path)
        budget = min(size, MAX_SCAN_BYTES)
        with open(path, "rb") as fh:
            scanned = 0
            while scanned < budget:
                take = min(512 * 1024, budget - scanned)
                fh.seek(size - scanned - take)
                text = fh.read(take).decode("utf-8", "replace")
                for line in reversed(text.splitlines()):
                    if '"powerStatus"' not in line or '"serialNumber"' not in line:
                        continue
                    dev = _json_from_line(line)
                    if dev:
                        when = datetime.now()
                        m = TS_RE.search(line)
                        if m:
                            try:
                                when = datetime(*[int(g) for g in m.groups()[:6]],
                                                int(m.group(7)) * 1000)
                            except ValueError:
                                pass
                        return {"when": when, "data": dev, "path": path,
                                "dpi": dpi_state, "polling": scan_polling()}
                scanned += take
    except OSError:
        return None
    return None


# --------------------------------------------------------------------------- #
# DPI 档位状态：切换档位写的是独立日志行，不在设备快照里
# --------------------------------------------------------------------------- #

_DPI_ACTIVE_RES = (
    # {"result":{"classId":1,"dpiActiveStage":2,...
    re.compile(r"dpiActiveStage" + _BS + r'"?\s*:\s*(\d+)'),
    # "value":{"params":{"activeStage":2,...
    re.compile(r"activeStage" + _BS + r'"?\s*:\s*(\d+)'),
    # [updateUI] MW_SET_PERFORMANCE_TO_UI {"active":1}
    re.compile(r"MW_SET_PERFORMANCE_TO_UI\s*" + _BS + r'?\{\s*' + _BS
               + r'?"active' + _BS + r'"?\s*:\s*(\d+)'),
    # MW_ADD_NEW_DPI_LOCALSTORAGE_ACTION … "new_value":{"Active":1}
    re.compile(r"new_value" + _BS + r'"?\s*:\s*' + _BS + r'?\{\s*' + _BS
               + r'?"Active' + _BS + r'"?\s*:\s*(\d+)'),
)
# dpiStages:[{"x":800,"y":800,…},…]  （只取对象数组，扁平数组 [0,800,800,…] 不是）
_DPI_STAGES_RE = re.compile(
    r"dpiStages" + _BS + r'"?\s*:\s*' + _BS + r"?\[\s*(\{[^\[\]]*\}"
    r"(?:\s*,\s*\{[^\[\]]*\})*)\s*\]")


def parse_dpi_state(path: Optional[str] = None) -> Optional[dict]:
    """从日志里取最近的 DPI 档位状态（切换档位时只有这些独立行会更新）。

    返回 {"when": datetime, "active": int|None, "stages": list|None}。
    """
    files = log_files()
    if not files:
        return None
    path = path or files[0][0]
    active = None
    stages = None
    when = None
    try:
        size = os.path.getsize(path)
        budget = min(size, MAX_SCAN_BYTES)
        with open(path, "rb") as fh:
            scanned = 0
            while scanned < budget and (active is None or stages is None):
                take = min(CHUNK_BYTES, budget - scanned)
                fh.seek(size - scanned - take)
                text = fh.read(take).decode("utf-8", "replace")
                lines = text.splitlines()
                for line in reversed(lines):
                    if active is None:
                        for pattern in _DPI_ACTIVE_RES:
                            found = list(pattern.finditer(line))
                            if found:
                                active = int(found[-1].group(1))   # 行内最后一个是最新值
                                m = TS_RE.search(line)
                                if m:
                                    try:
                                        when = datetime(
                                            *[int(g) for g in m.groups()[:6]],
                                            int(m.group(7)) * 1000)
                                    except ValueError:
                                        when = None
                                when = when or datetime.now()
                                break
                    if stages is None:
                        m = _DPI_STAGES_RE.search(line)
                        if m:
                            try:
                                stages = json.loads("[" + m.group(1) + "]")
                            except ValueError:
                                stages = None
                scanned += take
    except OSError:
        return None
    if active is None and stages is None:
        return None
    return {"when": when, "active": active, "stages": stages}


# --------------------------------------------------------------------------- #
# 电量历史（面板曲线用）
# --------------------------------------------------------------------------- #

def history_file(pid: Optional[str] = None) -> str:
    """电量历史文件：每只鼠标一个，切换设备时曲线不会互相污染。"""
    pid = pid or active_product_id() or "default"
    return os.path.join(DATA_DIR, "battery_history_%s.json" % pid)


def _read_history_raw(path: str) -> list:
    """读一个电量历史文件（[[iso, level], ...]）→ [(datetime, level)]。"""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    for item in raw:
        try:
            out.append((datetime.fromisoformat(item[0]), int(item[1])))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _merge_history(*lists) -> list:
    """按时间戳合并多份历史（同一时刻以靠后的为准）。"""
    seen = {}
    for lst in lists:
        for when, level in lst:
            seen[when] = level
    return sorted(seen.items())


def _migrate_legacy_history() -> None:
    """老版本只有一个 battery_history.json（记录的是当时显示的那只鼠标）。

    升级时把它并进「当前设备」的历史文件，避免已有曲线丢失；
    认不出设备就另存为 .migrated 留着，不删。
    """
    if not os.path.exists(LEGACY_HISTORY):
        return
    pid = active_product_id()
    if pid:
        target = history_file(pid)
        if not os.path.exists(target):
            try:
                os.replace(LEGACY_HISTORY, target)
                log("历史数据迁移: %s -> %s" % (os.path.basename(LEGACY_HISTORY),
                                              os.path.basename(target)))
                return
            except OSError as exc:
                log("历史数据迁移失败: %r" % (exc,))
        else:
            # 目标已存在（新代码先跑过）：把老数据并进去，不要丢曲线
            legacy = _read_history_raw(LEGACY_HISTORY)
            if legacy:
                merged = _merge_history(legacy, _read_history_raw(target))
                try:
                    with open(target, "w", encoding="utf-8") as fh:
                        json.dump([[w.isoformat(timespec="seconds"), lvl]
                                   for w, lvl in merged[-1000:]], fh)
                    log("历史数据合并: %s 并入 %s（老 %d 点 + 新 = %d 点）"
                        % (os.path.basename(LEGACY_HISTORY),
                           os.path.basename(target), len(legacy), len(merged[-1000:])))
                except OSError as exc:
                    log("历史数据合并失败: %r" % (exc,))
            try:
                os.replace(LEGACY_HISTORY, LEGACY_HISTORY + ".migrated")
            except OSError:
                pass
            return
    try:
        os.replace(LEGACY_HISTORY, LEGACY_HISTORY + ".migrated")
        log("历史数据已另存为 %s.migrated" % LEGACY_HISTORY)
    except OSError:
        pass


def _clean_history(points: list) -> "Tuple[list, int]":
    """按时间排序、同一时刻去重，并丢掉离最新点太远的孤立点（脏数据）。

    返回 (干净列表, 丢掉的点数)。丢弃规则只看"离该文件最新点多少天"，
    所以正常的月级曲线（8-28 → 9-30）不会被误伤，而混进来的 2026-04-13
    那种几个月前的孤立点会被清掉。
    """
    if not points:
        return [], 0
    newest = max(w for w, _ in points)
    limit = newest - timedelta(days=HISTORY_SPAN_DAYS)
    keep = {}
    dropped = 0
    for when, level in points:
        if when < limit or when > newest + timedelta(days=1):
            dropped += 1
            continue
        if when in keep and keep[when] == level:
            dropped += 1
            continue
        keep[when] = level        # 同一时刻重复的，以靠后的为准
    return sorted(keep.items()), dropped


def load_history(pid: Optional[str] = None) -> list:
    out = _read_history_raw(history_file(pid))
    out.sort(key=lambda x: x[0])
    out, dropped = _clean_history(out)
    if dropped:
        log("历史数据清理: %s 丢掉 %d 个异常记录点"
            % (os.path.basename(history_file(pid)), dropped))
    return out[-1000:]


def save_history(history, pid: Optional[str] = None) -> None:
    points, _dropped = _clean_history(list(history))
    path = history_file(pid)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump([[w.isoformat(timespec="seconds"), lvl] for w, lvl in points[-1000:]],
                      fh)
        os.replace(tmp, path)          # 原子替换：别的进程（面板子进程）不会读到写了一半的文件
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# 在用时长（面板「最近 7 天耗电」→「在用约 N 小时」的数据源）
# --------------------------------------------------------------------------- #
# 口径：这台电脑「有人在操作」的时长。轮询线程每 5 秒调一次 GetLastInputInfo，
# 距上次键鼠输入不到 USAGE_IDLE_LIMIT_S 就把这 5 秒记到「今天」；鼠标必须在线且
# 没插着线充电（插电那段时间掉电为 0，算进"在用"会把 %/h 稀释掉）。
# 原来那套按掉电段倒推的算法（`daily_drops` 的 hours）只在两处还留着：
# 面板上给旧版本数据做兜底，以及 `_estimate_raw` 的速率拟合。

class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.wintypes.DWORD), ("dwTime", ctypes.wintypes.DWORD)]


def system_idle_seconds() -> "Optional[float]":
    """距上一次键鼠输入过了多少秒（Win32 `GetLastInputInfo`）；取不到返回 None。

    `dwTime` 是 32 位的 tick 计数（49.7 天一轮），所以用 `GetTickCount64` 的低 32 位
    做差再取模，跨过回绕点也不会算出几十天的空闲。
    """
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        info = _LastInputInfo()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        now = kernel32.GetTickCount64()
        return ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:            # pragma: no cover - 只在非 Windows / 受限环境
        return None


def usage_file(pid: Optional[str] = None) -> str:
    """在用时长文件：每只鼠标一个（和电量历史一样按设备分开）。"""
    pid = pid or active_product_id() or "default"
    return os.path.join(DATA_DIR, "usage_%s.json" % pid)


def load_usage(pid: Optional[str] = None) -> dict:
    """读在用时长 → {"days": {"2026-10-28": {"s": 4392.0, "from": "..."}}}。"""
    try:
        with open(usage_file(pid), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {"days": {}}
    raw = data.get("days") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {"days": {}}
    days = {}
    for key, val in raw.items():
        try:
            day = datetime.strptime(str(key), "%Y-%m-%d").date().isoformat()
            if isinstance(val, dict):
                secs, since = float(val.get("s") or 0.0), val.get("from")
            else:               # 兼容只存了秒数的写法
                secs, since = float(val or 0.0), None
            days[day] = {"s": max(0.0, secs), "from": since or None,
                         "est": bool(val.get("est")) if isinstance(val, dict) else False}
        except (TypeError, ValueError):
            continue
    return {"days": days}


def save_usage(pid: Optional[str], days: dict) -> None:
    """原子写回；超过 USAGE_KEEP_DAYS 的旧日子丢掉。"""
    days = dict(days or {})
    if len(days) > USAGE_KEEP_DAYS:
        for key in sorted(days)[: len(days) - USAGE_KEEP_DAYS]:
            days.pop(key, None)
    path = usage_file(pid)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"days": days,
                       "updated": datetime.now().isoformat(timespec="seconds")},
                      fh, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            os.remove(tmp)
        except OSError:
            pass
        log("保存在用时长失败: %r" % (exc,))


def daily_usage(pid: Optional[str] = None, days: int = 14) -> list:
    """最近 days 天每天的在用时长 → [(date, hours, since|None, est), ...]，从旧到新。

    `since` 是这一天第一次开始计时的时刻（当天才用得上：升级当天只从那一刻往后算）。
    `est=True` 表示这一天的数字里有一部分是按历史记录补的估算（1.7.7 升级当天
    由 `_seed_usage_today` 写入），不是全部真计时 —— 面板据此标「估算」。
    """
    store = load_usage(pid)["days"]
    today = datetime.now().date()
    out = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        rec = store.get(day.isoformat()) or {}
        since = rec.get("from")
        if since:
            try:
                since = datetime.fromisoformat(since)
            except (TypeError, ValueError):
                since = None
        out.append((day, float(rec.get("s") or 0.0) / 3600.0, since,
                    bool(rec.get("est"))))
    return out


Estimate = collections.namedtuple(
    "Estimate", "hours rate points span_h drop reliable source", defaults=("session",))

# ---- 续航学习（基准放电速率）相关参数 ------------------------------------- #
# 为什么要有基准：拟合只能用"这次放电"的数据，而刚拔线时只掉了 1~2%，
# 面板只能写"数据不足"。把每段放电的速率按掉电深度加权存下来，跨会话复用，
# 拔线瞬间就能给出估算。
BASELINE_PRIOR_MAX = 10.0      # 融合时，历史基准最多顶 10 个百分点的证据
BASELINE_MIN_DROP = 2.0        # 一段放电至少掉 2% 才值得收进基准
BASELINE_MIN_SPAN_H = 1.0      # 且至少跨 1 小时（更短的段噪声太大）
BASELINE_MIN_RATE = 0.02       # %/小时：比这还慢就当成"测不出来"
BASELINE_WEIGHT_CAP = 150.0    # 权重上限：超过后按比例遗忘，跟得上电池老化

# ---- 「最近 24 小时」优先 -------------------------------------------------- #
# 为什么：整段放电（最长 7 天）的平均速率里掺了夜里待机、白天闲着的时间，
# 连续用的时候实际掉得比这个平均快，用户看到「预计可用」偏乐观，会觉得
# 「怎么没怎么用就掉了这么多」。所以先按最近 24 小时的实际速率算，样本不够
# 再退回整段、最后才用历史基准。
RECENT_WINDOW_H = 24.0         # 最近 24 小时
RECENT_MIN_DROP = 3.0          # 这 24 小时至少掉了 3% 才拿它当主依据


def _baseline_parts(base) -> tuple:
    """基准可以传 (rate, weight) 或记录字典，统一成 (rate, weight)。"""
    if not base:
        return 0.0, 0.0
    if isinstance(base, dict):
        rate, weight = base.get("rate"), base.get("weight", 0.0)
    else:
        try:
            rate, weight = base[0], base[1]
        except (TypeError, IndexError, KeyError):
            return 0.0, 0.0
    try:
        rate = float(rate or 0.0)
        weight = float(weight or 0.0)
    except (TypeError, ValueError):
        return 0.0, 0.0
    if rate <= BASELINE_MIN_RATE:
        return 0.0, 0.0
    return rate, max(0.0, weight)


def _fit_line(seq: list):
    """seq = 从旧到新的 [(when, level)] → (速率 %/小时, 掉电百分点, 跨度小时, 点数)。

    最小二乘拟合。返回 None 表示这段没法用（点太少 / 没掉电 / 时间跨度不足 /
    速率太小）。放电和充电两种段都用它，只是符号相反（放电传降序段、取正值）。
    """
    if len(seq) < 3:
        return None
    span_h = (seq[-1][0] - seq[0][0]).total_seconds() / 3600.0
    drop = seq[0][1] - seq[-1][1]
    if drop < 1 or span_h < 1.0:
        return None
    t0 = seq[0][0]
    xs = [(w - t0).total_seconds() / 3600.0 for w, _ in seq]
    ys = [lv for _, lv in seq]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 1e-12:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    rate = -slope                       # 放电段斜率为负，取正值
    if rate <= BASELINE_MIN_RATE:
        return None
    return rate, drop, span_h, n


def discharge_runs(points: list) -> list:
    """把历史切成若干"只降不升"的放电段（每段至少 3 个点，从旧到新）。

    中间插过电（电量回升）就断开：那说明上一段放电到那里就结束了。
    """
    runs, run = [], []
    for when, level in points:
        if run and level > run[-1][1]:
            if len(run) >= 3:
                runs.append(run)
            run = [(when, level)]
        else:
            run.append((when, level))
    if len(run) >= 3:
        runs.append(run)
    return runs


def load_rates() -> dict:
    """读续航学习数据：{pid: {"rate","weight","segments","updated","last_start"}}。"""
    try:
        with open(RATES_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items() if isinstance(v, dict)}
    except (OSError, ValueError):
        pass
    return {}


def save_rates(rates: dict) -> None:
    try:
        with open(RATES_FILE, "w", encoding="utf-8") as fh:
            json.dump(rates, fh, ensure_ascii=False, indent=2, sort_keys=True)
    except OSError as exc:
        log("保存续航学习数据失败: %r" % (exc,))


def baseline_of(rates: dict, pid) -> "Optional[tuple]":
    """取某只鼠标的基准速率 → (rate, weight)；没学过就 None。"""
    rec = (rates or {}).get(str(pid or "default"))
    if not rec:
        return None
    rate, weight = _baseline_parts(rec)
    return (rate, weight) if rate else None


def fold_baseline(rates: dict, pid, rate: float, drop: float,
                  seg_start: "Optional[str]" = None) -> bool:
    """把一段完成的放电折进基准（按掉电百分点加权平均）→ 变了返回 True。

    同一段重复调用是幂等的：后台每次扫描都会看到"上一段完整的放电"，
    靠 seg_start（该段起点的 iso 时间）避免重复累计。
    """
    if rate is None or rate <= BASELINE_MIN_RATE or drop < BASELINE_MIN_DROP:
        return False
    key = str(pid or "default")
    rec = dict(rates.get(key) or {})
    if seg_start and rec.get("last_start") == seg_start:
        return False
    old_rate = float(rec.get("rate") or 0.0)
    old_weight = float(rec.get("weight") or 0.0)
    if old_rate <= BASELINE_MIN_RATE or old_weight <= 0:
        new_rate, new_weight = rate, drop
    else:
        total = old_weight + drop
        new_rate = (old_rate * old_weight + rate * drop) / total
        new_weight = total
    rec.update({
        "rate": round(new_rate, 4),
        # 权重封顶：再往后每段放电只占 drop/(cap+drop)，旧数据慢慢淡出
        "weight": round(min(new_weight, BASELINE_WEIGHT_CAP), 2),
        "segments": int(rec.get("segments") or 0) + 1,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    if seg_start:
        rec["last_start"] = seg_start
    rates[key] = rec
    return True



def _estimate_raw(history: list, reading: Optional[Reading],
                  window_hours: float = 24.0 * 7) -> "Optional[Estimate]":
    """只用"这次放电"的数据估算还能用多久（不含历史基准，见 estimate_remaining）。

    做法：取最近一次充满以来、等级只降不升的整段记录（最长 7 天），对它做
    最小二乘直线拟合，斜率即平均放电速率（%/小时），再外推当前电量。

    为什么不用"首尾相减"：电量是整数百分比，首尾相减时最新那个点对速率的
    影响是 1/drop 量级 —— 60%→55% 掉一格变成 60%→54%，速率就跳 20%，估出的
    剩余时间跟着跳十几个小时。拟合里新点只轻微改变斜率。

    为什么要取整段而不是只用最近 12/24 小时：鼠标的放电速率和使用强度强相关
    （游戏时快、夜里待机几乎不耗电），窗口短的时候"夜里只掉了 1%"就能把速率
    压到极低、估出几十天，窗口一滑过去数字又暴跌。整段放电的平均速率变化慢，
    估算也随之平滑（掉 1% 大体就少 1/速率 小时）。
    """
    if reading is None or reading.off or reading.charging or reading.level <= 0:
        return None
    now = reading.when
    points = [(w, lv) for w, lv in history
              if -60 <= (now - w).total_seconds() <= window_hours * 3600]
    if len(points) < 2:
        return None
    points.sort(key=lambda x: x[0])

    def _fit(seq: list) -> "Optional[Estimate]":
        """seq 是从旧到新、只降不升的一段放电记录 → 拟合出速率与剩余时间。"""
        span_h = (seq[-1][0] - seq[0][0]).total_seconds() / 3600.0
        drop = seq[0][1] - seq[-1][1]
        if drop < 1 or span_h < 1.0:
            return None
        t0 = seq[0][0]
        xs = [(w - t0).total_seconds() / 3600.0 for w, _ in seq]
        ys = [lv for _, lv in seq]
        n = len(xs)
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        if sxx <= 1e-9:
            return None
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx   # %/小时（负）
        rate = -slope
        if rate <= 0.02:
            return None
        hours = min(reading.level / rate, 30 * 24.0)   # 超过 30 天就没必要精确
        reliable = drop >= 4 and span_h >= 6.0 and n >= 4
        # 用的要是"很久以前那段放电"，只能算参考值（面板会标"仅供参考"）
        if (now - seq[-1][0]).total_seconds() > 24 * 3600:
            reliable = False
        return Estimate(hours, rate, n, span_h, drop, reliable)

    # 首选：从最新点往回的那段（正在放电时就是它）
    seq = [points[-1]]
    for when, level in reversed(points[:-1]):
        if level < seq[-1][1]:
            break                    # 更早的时候电量更低 → 中间插过电，丢弃这段
        seq.append((when, level))
    if len(seq) >= 3:
        est = _fit(list(reversed(seq)))
        if est is not None:
            return est

    # 退回：最近一次完整的放电段。刚充满电时曲线尾巴是充电斜坡，
    # 只用尾巴会算不出东西、面板写"数据不足"（用户 2026-09-30 反馈），
    # 这里退到上一段完整放电，用它的速率外推当前电量。
    runs, run = [], [points[0]]
    for item in points[1:]:
        if item[1] <= run[-1][1]:
            run.append(item)
        else:
            if len(run) >= 3:
                runs.append(run)
            run = [item]
    if len(run) >= 3:
        runs.append(run)
    for run in reversed(runs):
        est = _fit(run)
        if est is not None:
            return est
    return None


def _blended(est: "Estimate", reading: Reading,
             base_rate: float, base_weight: float, source: str) -> "Optional[Estimate]":
    """按掉电百分点把本次拟合和历史基准加权，返回新的 Estimate（算不出就 None）。"""
    if not base_rate:
        return None
    prior = min(base_weight, BASELINE_PRIOR_MAX)
    total = est.drop + prior
    if total <= 0:
        return None
    rate = (est.rate * est.drop + base_rate * prior) / total
    if rate <= BASELINE_MIN_RATE:
        return None
    return est._replace(hours=min(reading.level / rate, 30 * 24.0),
                        rate=rate, source=source)


def estimate_remaining(history: list, reading: Optional[Reading],
                       base: "Optional[tuple]" = None) -> "Optional[Estimate]":
    """预计可用时间：先按最近 24 小时实际速率，再退回整段放电，最后用历史基准。

    优先级（1.5.2 起）：

    1. **最近 24 小时**的放电拟合（掉了 ≥ `RECENT_MIN_DROP` 才算数）——
       这就是用户要的「按最近实际速率」，连续用的时候不再偏乐观；
       有历史基准时按掉电百分点融合（source="recent_blend"）。
    2. 整段放电（最长 7 天，含夜间闲置，`_estimate_raw` 的老逻辑）——
       最近 24 小时没怎么掉电（比如刚充完电、鼠标一直在睡）时用。
    3. 只有历史基准（source="baseline"，界面注明「按历史平均」）。

    base = (rate, weight)：这只鼠标过去学到的基准放电速率（%/小时）与权重。
    """
    if reading is None or reading.off or reading.charging or reading.level <= 0:
        return None
    base_rate, base_weight = _baseline_parts(base)

    # ① 最近 24 小时
    recent = _estimate_raw(history, reading, RECENT_WINDOW_H)
    if recent is not None and recent.drop >= RECENT_MIN_DROP:
        blended = _blended(recent, reading, base_rate, base_weight, "recent_blend")
        if blended is not None:
            return blended
        return recent._replace(source="recent")

    # ② 整段放电（最长 7 天）
    est = _estimate_raw(history, reading)
    if est is not None:
        blended = _blended(est, reading, base_rate, base_weight, "blend")
        if blended is not None:
            return blended
        return est._replace(source="session")

    # ③ 只剩历史基准
    if base_rate:
        return Estimate(min(reading.level / base_rate, 30 * 24.0), base_rate,
                        int(max(1, round(base_weight))), 0.0,
                        int(max(0, round(base_weight))), False, "baseline")
    return None


def source_hint(est, lang: str = "zh-CN") -> str:
    """把估算来源写清楚，免得用户以为都是同一套精度。"""
    src = getattr(est, "source", "session")
    if src == "baseline":
        return tray_t(lang, "hint.baseline")
    if src == "recent":
        return tray_t(lang, "hint.recent")
    if src == "recent_blend":
        return tray_t(lang, "hint.recent_blend")
    if src == "blend":
        return tray_t(lang, "hint.blend")
    if est is not None and not getattr(est, "reliable", True):
        return tray_t(lang, "hint.few_samples")
    return ""


def _duration_unit(lang: str, unit: str, count: int) -> str:
    if unit == "minute_short":
        suffix = "minute_short" if count == 1 else "minutes_short"
    else:
        suffix = unit if count == 1 else unit + "s"
    return tray_t(lang, "duration.unit." + suffix, count=count)


def format_remaining(est, lang: str = "zh-CN") -> str:
    """est 可以是 Estimate，也可以直接是小时数（兼容旧调用）。"""
    if est is None:
        return "—"
    hours = getattr(est, "hours", est)
    if hours is None:
        return "—"
    if hours >= 30 * 24:
        return tray_t(lang, "duration.over_30_days")
    if hours >= 72:                  # 太长的估算没必要精确到分
        d = int(hours // 24)
        h = int(round(hours - d * 24))
        if h >= 24:
            d, h = d + 1, 0
        days = _duration_unit(lang, "day", d)
        if h:
            return tray_t(lang, "duration.days_hours", days=days,
                          hours=_duration_unit(lang, "hour", h))
        return tray_t(lang, "duration.days", days=days)
    if hours >= 10:
        count = int(round(hours))
        return tray_t(lang, "duration.hours",
                      hours=_duration_unit(lang, "hour", count))
    if hours >= 1:
        h = int(hours)
        m = int(round((hours - h) * 60))
        if m >= 60:
            h, m = h + 1, 0
        hours_text = _duration_unit(lang, "hour", h)
        if m:
            return tray_t(lang, "duration.hours_minutes", hours=hours_text,
                          minutes=_duration_unit(lang, "minute_short", m))
        return tray_t(lang, "duration.hours", hours=hours_text)
    count = max(1, int(round(hours * 60)))
    return tray_t(lang, "duration.minutes",
                  minutes=_duration_unit(lang, "minute", count))


def format_estimate_basis(est, lang: str = "zh-CN") -> str:
    """把估算依据摊开给用户看：速率 + 用了多少个点、多长区间。"""
    if est is None or getattr(est, "hours", None) is None:
        return tray_t(lang, "basis.insufficient")
    src = getattr(est, "source", "session")
    if src == "baseline":
        return tray_t(lang, "basis.baseline", rate="%.2f" % est.rate,
                      drop=max(1, est.points))
    if src in ("recent", "recent_blend"):
        text = tray_t(lang, "basis.recent", rate="%.2f" % est.rate,
                      points=est.points, drop=est.drop)
        if src == "recent_blend":
            text += tray_t(lang, "basis.includes_history")
        return text
    text = tray_t(lang, "basis.session", rate="%.2f" % est.rate,
                  span="%.0f" % est.span_h, points=est.points, drop=est.drop)
    if src == "blend":
        text += tray_t(lang, "basis.includes_history")
    elif not est.reliable:
        text += tray_t(lang, "basis.low_samples")
    return text


def charge_cycles(history: list, limit: int = 10) -> list:
    """按"充电轮"切分历史：从充满 100%（拔线那一刻）到下一次充满 100% 算一轮。

    为什么要有这个口径：按自然日统计会把一整轮放电劈成两半（深夜充电前后各一半），
    看不出一轮到底撑了多久、掉了多少。按轮看才和"这次充满撑了几天"对得上
    （2026-11-23 用户提的）。

    返回 [(start, end, drop, min_level), ...]，从旧到新，最后一轮可能还没结束
    （end 取最后一条记录的时间）。
    """
    if len(history) < 2:
        return []
    points = sorted(history, key=lambda p: p[0])
    fulls = []
    for i in range(1, len(points)):
        if points[i][1] >= 100 and points[i - 1][1] < 100:
            fulls.append(points[i][0])
    out = []
    for k, start in enumerate(fulls):
        end = fulls[k + 1] if k + 1 < len(fulls) else points[-1][0]
        seg = [p for t, p in points if start <= t <= end]
        if len(seg) < 2:
            continue
        low = min(seg)
        out.append((start, end, 100 - low, low))
    return out[-limit:]


def daily_drops(history: list, days: int = 14) -> list:
    """按自然日统计掉了多少电、并按旧口径估一个在用时长（面板「最近 7 天耗电」用）。

    掉电量按相邻两条记录做差分：间隔不超过 6 小时（更长的空档是关机/休眠，分不清
    算哪一天）就把 `前一条 - 后一条` 记到后一条所在的日期上。
    旧口径要求「同一段里掉 1–20%、间隔 0.25–6 小时」才算，而记录点是「电量一变就记、
    没变最多每 30 分钟补一个点」，一次掉电经常被切成两段（掉电那半段只有 5 分钟、
    平的那半段 drop=0），结果 2026-10-28 一天实际掉 12%，旧口径只算出 5%。

    `hours` 是**没有真实计时数据时**的兜底（1.7.7 起用 `daily_usage` 计时，
    这里只在升级前的旧日子里被面板用到，界面上标「估算」）。
    返回 [(date, drop, hours), ...]，从旧到新，固定 days 条（没有数据的日子是 0）。
    """
    if not history:
        return []
    points = sorted(history, key=lambda p: p[0])
    per = {}
    prev = None
    for when, lvl in points:
        if prev is not None:
            total = (when - prev[0]).total_seconds()
            dt = total / 3600.0
            drop = prev[1] - lvl
            # 跨零点的一段要拆成两半：整格都记到后一天的话，那一格会被算成
            # "今天用了几分钟就掉了 1%"，速率被放大好几倍（用户 2026-11-15 反馈）。
            # 按两天的时长比例分整数格，保证前后加起来还是原来的掉电量。
            d0, d1 = prev[0].date(), when.date()
            if drop > 0 and dt <= 6.0:
                if d0 == d1 or total <= 0:
                    per.setdefault(d1, [0, 0.0])[0] += drop
                else:
                    midnight = datetime.combine(d1, datetime.min.time())
                    before = max(0.0, min(total, (midnight - prev[0]).total_seconds()))
                    share = before / total
                    cut = int(drop * share + 0.5)
                    if cut:
                        per.setdefault(d0, [0, 0.0])[0] += cut
                    if drop - cut:
                        per.setdefault(d1, [0, 0.0])[0] += drop - cut
            if 0.25 <= dt <= 6.0 and 1 <= drop <= 20:
                if d0 == d1 or total <= 0:
                    per.setdefault(d1, [0, 0.0])[1] += dt
                else:
                    midnight = datetime.combine(d1, datetime.min.time())
                    before = max(0.0, min(total, (midnight - prev[0]).total_seconds()))
                    per.setdefault(d0, [0, 0.0])[1] += before / 3600.0
                    per.setdefault(d1, [0, 0.0])[1] += (total - before) / 3600.0
        prev = (when, lvl)
    last = points[-1][0].date()
    out = []
    for i in range(days - 1, -1, -1):
        d = last - timedelta(days=i)
        drop, hours = per.get(d, (0, 0.0))
        out.append((d, drop, hours))
    return out


def estimate_charge(history: list, reading: Optional[Reading],
                    window_hours: float = 6.0) -> "Optional[Estimate]":
    """估算"还要多久充满"。

    与 estimate_remaining 对称：取最近一段等级**只升不降**的记录（最长 6 小时 ——
    充电时大约 1%/分钟，再长的窗口没意义），最小二乘拟合出充电速率（%/小时），
    再按 (100 - 当前电量) 外推。样本太少时返回 None（界面上只说"充电中"）。
    """
    if reading is None or reading.off or not reading.charging or reading.level >= 100:
        return None
    now = reading.when
    points = [(w, lv) for w, lv in history
              if -60 <= (now - w).total_seconds() <= window_hours * 3600]
    if len(points) < 2:
        return None
    points.sort(key=lambda x: x[0])
    seq = [points[-1]]
    for when, level in reversed(points[:-1]):
        if level > seq[-1][1]:
            break                    # 更早的时候电量更高 → 中间拔过线，丢弃这段
        seq.append((when, level))
    if len(seq) < 3:
        return None
    seq.reverse()                    # 改成从旧到新
    span_h = (seq[-1][0] - seq[0][0]).total_seconds() / 3600.0
    rise = seq[-1][1] - seq[0][1]
    if rise < 1 or span_h <= 0:
        return None
    t0 = seq[0][0]
    xs = [(w - t0).total_seconds() / 3600.0 for w, _ in seq]
    ys = [lv for _, lv in seq]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 1e-12:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx   # %/小时（正）
    if slope <= 0.5:                 # 涨得比 0.5%/小时还慢就当测不出来
        return None
    hours = min((100 - reading.level) / slope, 24.0)
    reliable = rise >= 3 and span_h >= 0.1 and n >= 4
    return Estimate(hours, slope, n, span_h, rise, reliable)


def tray_title(reading: Optional[Reading], history: list,
               base: "Optional[tuple]" = None, lang: str = "zh-CN") -> str:
    """托盘悬停提示。

    抽成独立函数是为了能直接测文案（用户反馈"充电时看不出具体多少电"，
    这里充电分支必须带确切百分比，能估出充电速率时再补一句"约 X 后充满"）。
    base 是这只鼠标的续航学习基准（见 estimate_remaining）。
    """
    title = tray_t(lang, "app_title")
    if reading is None:
        return tray_t(lang, "title.waiting", title=title)
    if reading.off:
        return tray_t(lang, "title.off", title=title)
    when = reading.when.strftime("%H:%M")
    if reading.stale:
        # 设备拔掉后只剩旧日志时，明确告诉用户这条数据不是"现在"的
        when += tray_t(lang, "title.stale")
    if reading.level is None:
        state = tray_t(lang, "state.charging" if reading.charging else "state.waiting")
        return tray_t(lang, "title.waiting_data", title=title, state=state,
                      device=reading.device, when=when)
    if reading.charging:
        est = estimate_charge(history, reading)
        if est is not None and est.reliable:
            left = tray_t(lang, "title.charging_eta",
                          duration=format_remaining(est.hours, lang))
        else:
            left = tray_t(lang, "title.charging")
    else:
        remain = estimate_remaining(history, reading, base)
        left = (tray_t(lang, "title.remaining",
                       duration=format_remaining(remain, lang),
                       hint=source_hint(remain, lang))
                if remain is not None else "")
    return tray_t(lang, "title.main", title=title, level=reading.level, left=left,
                  device=reading.device, when=when)


def scan_history_from_logs(limit_files: int = 4) -> list:
    """从已有日志里补出历史电量点，让面板曲线一开始就有内容。"""
    found = []
    for path, _mtime, _size in log_files()[:limit_files]:
        try:
            with open(path, "rb") as fh:
                data = fh.read().decode("utf-8", "replace")
        except OSError:
            continue
        current_ts = None
        for line in data.splitlines():
            m = TS_RE.search(line)
            if m:
                try:
                    current_ts = datetime(*[int(g) for g in m.groups()[:6]],
                                          int(m.group(7)) * 1000)
                except ValueError:
                    current_ts = None
            elif current_ts is None or "powerStatus" not in line:
                continue
            if "powerStatus" not in line or current_ts is None:
                continue
            obj = _OBJ_RE.search(line)
            if not obj:
                continue
            body = obj.group(1)
            st, lv = _STATUS_RE.search(body), _LEVEL_RE.search(body)
            if not st or not lv:
                continue
            status = st.group(1).lower()
            if status == "off":
                continue
            found.append((current_ts, int(lv.group(1))))
    found.sort(key=lambda x: x[0])
    deduped = []
    for when, level in found:
        if deduped and deduped[-1][0] == when and deduped[-1][1] == level:
            continue
        if deduped and deduped[-1][1] == level \
                and (when - deduped[-1][0]).total_seconds() < 600:
            continue
        deduped.append((when, level))
    return deduped[-500:]


class BatteryWatcher:
    """后台轮询线程：跟踪日志变化，维护最新读数。"""

    def __init__(self, read_only: bool = False) -> None:
        self.lock = threading.Lock()
        # 只读模式：面板子进程用。面板只看数据，不写历史/不学速率，
        # 免得和主进程（托盘/小组件）同时改同一份 json。
        self._read_only = bool(read_only)
        self._reading: Optional[Reading] = None
        self._histories: dict = {}        # pid -> [(when, level)]，每只鼠标一份
        self._hist_pid: Optional[str] = active_product_id()
        self._history = self._history_for(self._hist_pid, load=True)
        self._cache = {}          # path -> (mtime, size, Reading|None)
        self._last_connect = ""   # 上次看到的 CONNECT_EVENT 时间戳（判断设备唤醒）
        self._rates = load_rates()   # pid -> 学到的基准放电速率（改进 A/B 用）
        self._usage_pid: Optional[str] = None   # 在用时长当前记在哪只鼠标名下
        self._usage_days: dict = {}
        self._usage_dirty = False
        self._usage_last_tick = 0.0
        self._usage_last_flush = 0.0
        self._stop = threading.Event()
        self._force = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _history_for(self, pid: Optional[str], load: bool = False) -> list:
        """取某只鼠标的历史列表（内存里有就用内存里的，没有按需读盘）。"""
        key = str(pid or "default")
        hist = self._histories.get(key)
        if hist is None:
            hist = load_history(key) if load else []
            self._histories[key] = hist
        return hist

    # ---- 对外接口 ------------------------------------------------------- #
    @property
    def reading(self) -> Optional[Reading]:
        with self.lock:
            return self._reading

    @property
    def history(self) -> list:
        """当前显示设备的历史曲线（时间, 电量）。

        按设备分开存：拔线时程序会自动切到另一只鼠标，旧代码把内存里那份
        （属于上一只鼠标的）历史写进了新鼠标的文件，两条曲线就串了。
        """
        pid = active_product_id()
        with self.lock:
            hist = self._history_for(pid, load=True)
            if pid != self._hist_pid:
                log("切换历史曲线: %s -> %s" % (self._hist_pid, pid))
                self._hist_pid = pid
                self._history = hist
            return list(hist)

    def baseline(self, pid=None) -> "Optional[tuple]":
        """这只鼠标学到的基准放电速率 → (rate, weight)；没学过给 None。

        pid 为空时用当前读数（拿不到就用选中的设备）——面板和菜单都这么调。
        """
        if pid is None:
            r = self.reading
            if r is not None:
                pid = r.pid
            else:
                pid = (selected_device() or {}).get("pid")
        return baseline_of(self._rates, pid)

    def reset_baseline(self) -> int:
        """清空续航学习数据（菜单里的「重置续航学习数据」）。返回清掉几条。"""
        n = len(self._rates)
        self._rates.clear()
        save_rates(self._rates)
        return n

    def _track_baseline(self, reading: "Optional[Reading]") -> None:
        """把"已经结束的放电段"折进基准速率（改进 A：跨会话记住）。

        充电中 → 最后一段放电已经结束，直接收；
        放电中 → 最后一段还在走，收**上一段**完整的放电。
        同一段靠起点时间戳去重，所以每 5 秒扫一次也不会重复累计。
        """
        if reading is None or reading.off or not reading.pid:
            return
        with self.lock:
            hist = list(self._history_for(reading.pid, load=True))
        if len(hist) < 3:
            return
        runs = discharge_runs(sorted(hist))
        if not runs:
            return
        idx = -1 if reading.charging else -2
        if len(runs) < abs(idx):
            return
        seg = runs[idx]
        fit = _fit_line(seg)
        if fit is None:
            return
        rate, drop, span_h, n = fit
        if drop < BASELINE_MIN_DROP or span_h < BASELINE_MIN_SPAN_H:
            return
        if fold_baseline(self._rates, reading.pid, rate, drop, seg[0][0].isoformat()):
            save_rates(self._rates)
            rec = self._rates.get(str(reading.pid)) or {}
            log("续航学习: %s 本次 %.2f%%/小时（掉 %d%% / %.1f 小时 / %d 点）→ 基准 %.2f%%/小时（累计 %d 段）"
                % (reading.device, rate, round(drop), span_h, n,
                   float(rec.get("rate") or 0.0), int(rec.get("segments") or 0)))

    def start(self) -> None:
        self._usage_last_tick = time.time()      # 从线程真正跑起来那一刻开始计时
        self._thread = threading.Thread(target=self._loop, name="battery-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def refresh(self) -> None:
        self._force.set()

    # ---- 内部实现 ------------------------------------------------------- #
    def _loop(self) -> None:
        first = True
        last_prune = 0.0
        while not self._stop.is_set():
            try:
                if first:
                    first = False
                    # 只读模式（面板子进程）不写盘：补历史留给主进程
                    if not self._read_only:
                        self._seed_history()
                        self._seed_usage_today()
                if not self._read_only:
                    # 长期没用过的鼠标（几个月前的日志）自动清掉历史文件，也不再参与选择
                    now = time.time()
                    if now - last_prune > PRUNE_SECONDS:
                        last_prune = now
                        try:
                            gone = prune_stale_devices()
                        except Exception as exc:  # pragma: no cover
                            log("清理长期未使用的设备出错: %r" % (exc,))
                            gone = []
                        if gone:
                            with self.lock:
                                for dev in gone:
                                    self._histories.pop(str(dev["pid"]), None)
                self._scan()
                if not self._read_only:
                    self._tick_usage()
            except Exception as exc:  # pragma: no cover
                log("扫描日志出错: %r" % (exc,))
            self._force.wait(POLL_SECONDS)
            self._force.clear()
        self._flush_usage()          # 退出前把最后一分钟以内的时长落盘

    def _seed_history(self) -> None:
        """首次运行时用历史日志补出曲线数据（后台线程里做，不拖慢启动）。"""
        pid = active_product_id()
        with self.lock:
            if len(self._history_for(pid, load=True)) >= 2:
                return
        seeded = scan_history_from_logs()
        if len(seeded) < 2:
            return
        with self.lock:
            hist = self._history_for(pid, load=True)
            merged = {w: lvl for w, lvl in seeded}
            merged.update({w: lvl for w, lvl in hist})
            new = sorted(merged.items())[-1000:]
            self._histories[str(pid or "default")] = new
            self._history = new
            snapshot = list(new)
        save_history(snapshot, pid)
        log("已从历史日志补出 %d 个电量记录点" % len(snapshot))

    def _seed_usage_today(self) -> None:
        """升级当天补一次今天已经在用的时间（只补一次，之后全是真计时）。

        老版本没有计时，新版本今天只从启动那一刻起算，面板会突然显示「今天只用了
        几分钟」。这里拿今天的电量记录把「有记录的时间段」加起来估一个数一次性写进去
        —— 有记录就说明电脑醒着、鼠标连着（间隔 ≤6 小时、电量没回升），夜里关机/休眠
        造成的长空档不会被算进来。写入后今天这个日子就有了数据，重启也不会再补。
        """
        pid = active_product_id()
        days = self._usage_store(pid)
        today = datetime.now().date().isoformat()
        if days.get(today):
            return
        hist = sorted(self._history_for(pid, load=True))
        secs, prev, first = 0.0, None, None
        for when, level in hist:
            if prev is not None and (when.date().isoformat() == today
                                     and prev[0].date().isoformat() == today):
                dt = (when - prev[0]).total_seconds()
                if 60.0 <= dt <= 6 * 3600.0 and prev[1] - level >= 0:
                    secs += dt
                    if first is None:
                        first = prev[0]
            prev = (when, level)
        if secs < 60.0:
            return
        days[today] = {"s": secs,
                       "from": (first or datetime.now()).isoformat(timespec="seconds"),
                       "est": True}      # 面板上标「估算」：只有今天这一天的过渡值
        self._usage_dirty = True
        self._flush_usage()
        log("在用时长: 今天按历史记录补 %.1f 小时，之后改为真实计时" % (secs / 3600.0))

    def _scan(self) -> None:
        """在所有数据源里取"读数时间戳最新"的那条。

        数据源有两类：
          1. 设备页日志 products_<pid>_mw*.log（快照最全，但更新偏慢）
          2. 托盘/小组件日志 systray*.log、dashboard*.log（同一份设备 JSON，刷新更快）
        设备页日志仍按「当前活跃会话文件优先」取第一条；辅助日志按 productId 过滤，
        最后统一比 when，谁新用谁 —— 这样既不会翻出旧会话的过期状态，也能拿到最新电量。
        """
        candidates = []
        seen = set()

        for path, mtime, size in log_files():
            seen.add(path)
            reading = self._cached(path, mtime, size, "device")
            if reading is not None:
                candidates.append(reading)
                break                       # 设备页只取第一条有效读数

        dev = selected_device()
        for path, mtime, size in aux_log_files():
            seen.add(path)
            reading = self._cached(path, mtime, size, "aux", dev)
            if reading is not None:
                candidates.append(reading)

        for gone in [p for p in self._cache if p not in seen]:
            self._cache.pop(gone, None)

        newest = max(candidates, key=lambda r: r.when) if candidates else None
        if newest is not None:
            # 同一个设备同时有"已关闭/未连接"和正常读数时，先信正常的那个：Synapse 的
            # 小组件日志偶尔会把设备写成 off（电量还是最后一次的值），而此时设备页日志里
            # 还是正常电量。直接用 off 会让托盘突然变成"读不到"（用户报"无法正常读取"）。
            # 只有正常读数也超过 OFF_GRACE_SECONDS 没更新时，才认这个 off。
            if newest.off:
                alt = [r for r in candidates
                       if not r.off and r.pid == newest.pid
                       and (newest.when - r.when).total_seconds() <= OFF_GRACE_SECONDS]
                if alt:
                    newest = max(alt, key=lambda r: r.when)
            # 兜底：只剩过期读数时（另一只鼠标几个月前的日志，或日志刚轮转、新文件还没
            # 内容而自动选错了设备），不要用它顶掉当前还新鲜的显示，否则界面上会突然
            # 跳到"毒蝰 V2 44%（4 月的数据）"。只有当前读数也没有、或比它还旧才接受。
            if newest.age_hours > STALE_DISPLAY_HOURS and not newest.off:
                with self.lock:
                    cur = self._reading
                if cur is not None and not cur.off and cur.age_hours < newest.age_hours:
                    if cur.pid != newest.pid:
                        log("忽略过期读数: %s %d%%（%.0f 小时前），继续显示 %s"
                            % (newest.device, newest.level, newest.age_hours, cur.device))
                    return
            # 最新的那条可能来自轮询快照（没有电源线状态），
            # 把最近的事件记录里的 powerSourceStatusDesc 补上：
            # 插拔电源线的瞬间就能反映到图标上，不用等下一次轮询落盘。
            if newest.power is None:
                powered = [r for r in candidates if r.power]
                if powered:
                    src = max(powered, key=lambda r: r.when)
                    if (newest.when - src.when).total_seconds() < 6 * 3600:
                        newest.power = src.power
            with self.lock:
                prev = self._reading
                self._reading = newest
            # 设备刚被唤醒：以日志里的 CONNECT_EVENT 为准（休眠会先写 DISCONNECT、
            # 唤醒再写 CONNECT，比"读数时间戳跳变"可靠得多——空闲时日志每半小时
            # 也会补一条，时间戳同样会跳，分不清）。
            # 旧逻辑只认 off→on，实测休眠时读数没变成 off，所以一直没触发。
            if not self._read_only:
                stamp = _active_connect_stamp(getattr(newest, "pid", None)
                                              or active_product_id())
                if stamp and stamp > self._last_connect:
                    first_seen = self._last_connect == ""
                    self._last_connect = stamp
                    if not first_seen:
                        event_time = None
                        try:
                            event_time = datetime.strptime(
                                stamp, "%Y/%m/%d %H:%M:%S").timestamp()
                        except Exception:
                            pass
                        note_device_wake(event_time)
                        log("设备重新连接（%s），已开启雷云弹窗守护" % stamp)
            self._record_history(newest)
            if not self._read_only:
                self._track_baseline(newest)

    def _cached(self, path: str, mtime: float, size: int, kind: str,
                dev: Optional[dict] = None) -> Optional[Reading]:
        pid = (dev or {}).get("pid")
        key = (mtime, size, pid)          # 换设备后缓存自动失效
        cached = self._cache.get(path)
        if cached is not None and cached[0] == key:
            return cached[1]
        if kind == "aux":
            reading = parse_aux_reading(path, pid,
                                        ids=(dev or {}).get("ids"),
                                        serial=(dev or {}).get("serial"))
        else:
            reading = parse_last_reading(path)
        self._cache[path] = (key, reading)
        return reading

    def _record_history(self, reading: Reading, persist: bool = True) -> None:
        """电量变化时记一个点，供面板画曲线（同一次读数不重复记）。

        点记在"这条读数属于哪只鼠标"（reading.pid）的文件里，而不是"当前选中的"
        那只 —— 拔线自动切设备时，旧代码把 A 已经攒下的曲线写进了 B 的历史文件
        （实测 165 的文件变成了 190 的副本）。另外过期读数（设备走了、只剩
        几个月前的旧日志）不记，免得把 4 月的点混进 9 月的曲线里。
        """
        if reading.off or reading.age_hours > RECORD_MAX_AGE_HOURS:
            return
        pid = reading.pid or active_product_id()
        with self.lock:
            hist = self._history_for(pid, load=True)
            if hist:
                last_when, last_level = hist[-1]
                if (last_when == reading.when and last_level == reading.level):
                    return
                # 电量没变的情况下半小时才补一个点，避免曲线全是平线噪声
                if (last_level == reading.level
                        and (reading.when - last_when).total_seconds() < 1800):
                    return
            hist.append((reading.when, reading.level))
            del hist[:-1000]
            snapshot = list(hist)
        # 只读的面板进程也把新点记进内存（否则面板开着时曲线永远停在打开那一刻，
        # 用户反馈「托盘已经 30% 了，曲线还停在 31%，要重开面板」），但不落盘：
        # 历史文件只由主进程写，避免两个进程互相覆盖。
        if persist and not self._read_only:
            save_history(snapshot, pid)

    # ---- 在用时长 ------------------------------------------------------- #
    def _usage_store(self, pid: str) -> dict:
        """取某只鼠标的按天计时表（换设备时从盘上重读）。"""
        key = str(pid or "default")
        if self._usage_pid != key:
            self._flush_usage()          # 换设备前把上一只鼠标的计时写掉，别丢
            self._usage_pid = key
            self._usage_days = load_usage(key)["days"]
            self._usage_dirty = False
        return self._usage_days

    def _tick_usage(self) -> None:
        """累加「人在用」的秒数：每轮扫描调一次（只读的面板进程不计）。

        三个不计的情况：电脑刚休眠/卡住过（间隔远超轮询周期，那段时间没有采样）、
        鼠标不在线、鼠标插着线正在充电（插电的时长算进"在用"会把 %/h 稀释掉）。
        """
        now = time.time()
        last, self._usage_last_tick = self._usage_last_tick, now
        if last <= 0.0:
            return
        elapsed = now - last
        if elapsed <= 0.0 or elapsed > POLL_SECONDS * 4:
            return                       # 休眠/长时间被挂起：这段没有采样，不算
        reading = self.reading
        if reading is None or reading.off or reading.charging:
            return
        idle = system_idle_seconds()
        if idle is None:
            idle = 0.0                   # 取不到就按"在用"算，宁可多算也别一直不记
        if idle >= USAGE_IDLE_LIMIT_S:
            return                       # 三分钟没人碰键鼠 = 挂机
        pid = reading.pid or active_product_id() or "default"
        days = self._usage_store(pid)
        day = datetime.now().date().isoformat()
        rec = days.get(day)
        if not isinstance(rec, dict):
            rec = {"s": 0.0, "from": datetime.now().isoformat(timespec="seconds")}
        rec["s"] = float(rec.get("s") or 0.0) + elapsed
        days[day] = rec
        self._usage_dirty = True
        if now - self._usage_last_flush >= USAGE_FLUSH_SECONDS:
            self._flush_usage()

    def _flush_usage(self) -> None:
        if self._read_only or not self._usage_dirty or self._usage_pid is None:
            return
        save_usage(self._usage_pid, self._usage_days)
        self._usage_dirty = False
        self._usage_last_flush = time.time()


# --------------------------------------------------------------------------- #
# 托盘图标绘制
# --------------------------------------------------------------------------- #

_font_cache = {}


def _font(size: int):
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for name in ("segoeuib.ttf", "arialbd.ttf", "msyhbd.ttc", "simhei.ttf"):
        try:
            font = ImageFont.truetype(os.path.join(r"C:\Windows\Fonts", name), size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def level_color(level: Optional[int], charging: bool) -> tuple:
    """按真实电量给底色。

    注意：**充电时不再一律返回绿色**。旧版 `if charging: return COLOR_GOOD` 会让
    12% 充电和 92% 充电长得一模一样，用户反馈"充电的时候看不出现在具体多少电"
    （2026-09-30）。充电状态由 make_icon 把电池正极染成黄色表示，颜色只反映电量。
    charging 参数保留是为了不动调用点。
    """
    if level is None:
        return COLOR_UNKNOWN
    if level >= 50:
        return COLOR_GOOD
    if level >= 20:
        return COLOR_MID
    return COLOR_LOW


# 3×5 点阵数字：只在较大的图标（面板、窗口图标）上用，托盘那种 20 像素的格子
# 塞不下能看懂的两位数字（实测就是两个白点，2026-11-02 用户反馈"这能看清什么"）。
_PIXEL_GLYPHS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "001", "001"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "-": ("000", "000", "111", "000", "000"),
}


def _pixel_text(draw, text: str, x: int, y: int, scale: int, color, gap: int = 1) -> None:
    """在最终分辨率上画点阵数字（不参与缩放，保证像素锐利）。"""
    cx = x
    for ch in text:
        rows = _PIXEL_GLYPHS.get(ch)
        if rows:
            for ry, row in enumerate(rows):
                for rx, on in enumerate(row):
                    if on == "1":
                        px = cx + rx * scale
                        py = y + ry * scale
                        draw.rectangle([px, py, px + scale - 1, py + scale - 1], fill=color)
        cx += (3 + gap) * scale


def _pixel_text_size(text: str, scale: int, gap: int = 1) -> tuple:
    return (3 * len(text) + (len(text) - 1) * gap) * scale, 5 * scale


def taskbar_is_light() -> bool:
    """任务栏是不是浅色主题（决定电池边框画白还是画深灰）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "SystemUsesLightTheme")[0])
    except Exception:
        return False


def system_dpi() -> int:
    """系统 DPI（96 = 100%，120 = 125%）。

    进程不是 per-monitor DPI aware 时 `GetSystemMetrics(SM_CXSMICON)` 只会报 96dpi
    下的 16，而托盘格子实际按缩放变大（125% 是 20 像素）。拿注册表里的
    `AppliedDPI` 换算，才不会让 Windows 把我们画的 16px 图标拉大成 20px（糊）。
    """
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop\WindowMetrics") as key:
            dpi = int(winreg.QueryValueEx(key, "AppliedDPI")[0])
            if 72 <= dpi <= 480:
                return dpi
    except Exception:
        pass
    return 96


def tray_icon_size() -> int:
    """托盘格子实际的像素尺寸（本机 125% 缩放时是 20，不是 16）。"""
    base = 16
    try:
        base = int(ctypes.windll.user32.GetSystemMetrics(49)) or 16   # SM_CXSMICON
    except Exception:
        pass
    size = int(round(base * system_dpi() / 96.0))
    return max(12, min(64, size))


# 配色照 MouseDock（2026-11-02 用户指定"把他们的设计直接照搬"）：深底卡片、
# 薄荷绿进度、大号数字。数值取自他们打包后的 pyc 常量：
# a6f5bf 薄荷绿、ff687d 低电量、959cab 未知、14201b 深底。
ICON_CARD = (20, 32, 27, 255)
ICON_BORDER = (52, 70, 60, 255)
ICON_TRACK = (52, 60, 56, 255)
ICON_MINT = (166, 245, 191, 255)
ICON_LOW = (255, 104, 125, 255)
ICON_TEXT = (245, 247, 246, 255)
ICON_DIM = (150, 158, 154, 255)


def _icon_bar(size: int) -> list:
    """进度条的像素位置（最终分辨率）。"""
    h = max(1, int(round(size * 0.070)))
    x0 = size * 0.19
    x1 = size * 0.81
    y1 = size * 0.775
    return [x0, y1 - h, x1, y1]


ICON_OPTIONS = {"style": "tile", "accent": "mint", "hide_bg": True,
                "status_low": "#8f9bff", "status_critical": "#ff5c9e",
                "language": "zh-CN"}


def apply_icon_options(cfg: dict) -> None:
    """把配置文件里的图标样式同步到模块级选项（菜单改动后调用）。"""
    style = str(cfg.get("icon_style", "tile"))
    accent = str(cfg.get("icon_accent", "mint"))
    if icon_styles is not None:
        if style not in icon_styles.STYLE_KEYS:
            style = "battery"
        if accent not in icon_styles.ACCENT_NAMES:
            accent = "mint"
    ICON_OPTIONS["style"] = style
    ICON_OPTIONS["accent"] = accent
    ICON_OPTIONS["hide_bg"] = bool(cfg.get("icon_hide_bg", True))
    ICON_OPTIONS["language"] = normalize_language(cfg.get("language"))
    try:
        import theme_palette
        status = theme_palette.resolved(cfg)
        ICON_OPTIONS["status_low"] = status["low_hex"]
        ICON_OPTIONS["status_critical"] = status["critical_hex"]
    except Exception:
        ICON_OPTIONS["status_low"] = "#8f9bff"
        ICON_OPTIONS["status_critical"] = "#ff5c9e"


def make_icon(level: Optional[int], charging: bool, size: int = 64,
              light: Optional[bool] = None,
              with_pct: Optional[bool] = None) -> Image.Image:
    """托盘 / 小组件图标：样式见 icon_styles（照 MouseDock 复刻的六种）。

    样式、配色、是否透明底都由 `ICON_OPTIONS` 决定，菜单里改完立即生效。
    `light` 参数保留兼容旧调用（新版配色自带深底，不再区分任务栏明暗）。
    """
    if icon_styles is not None:
        # 2.0.5：托盘图标与任务栏「跟随电量图标」共用主界面的状态色语义。
        # 以前这里只传 accent，40%偏低仍显示薄荷绿、<20%固定旧红；现在把配置的
        # 偏低/告急 RGB 一并交给 icon_styles 的透明与不透明两条渲染路径。
        try:
            from theme_palette import hex_to_rgb
            low_rgb = hex_to_rgb(ICON_OPTIONS.get("status_low"), (143, 155, 255))
            crit_rgb = hex_to_rgb(ICON_OPTIONS.get("status_critical"), (255, 92, 158))
        except Exception:
            low_rgb, crit_rgb = (143, 155, 255), (255, 92, 158)
        return icon_styles.render(ICON_OPTIONS["style"], level, charging, size,
                                  ICON_OPTIONS["accent"], ICON_OPTIONS["hide_bg"],
                                  light=light, with_pct=with_pct,
                                  status_low=low_rgb, status_critical=crit_rgb)
    return _fallback_icon(level, charging, size)


def _fallback_icon(level: Optional[int], charging: bool, size: int = 64) -> Image.Image:
    """没装 icon_styles 时的兜底：深底圆角方块 + 数字。"""
    ss = 4
    S = size * ss
    canvas = Image.new("RGBA", (S, S), (20, 32, 27, 255))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([S * 0.02, S * 0.02, S * 0.98, S * 0.98],
                        radius=S * 0.30, fill=(20, 32, 27, 255))
    img = canvas.resize((size, size), Image.LANCZOS)
    text = "--" if level is None else str(int(level))
    color = (150, 158, 154) if level is None else (166, 245, 191)
    fs = max(6, int(round(size * 0.56)))
    font = _font(fs)
    box = font.getbbox(text)
    w = box[2] - box[0]
    h = box[3] - box[1]
    ImageDraw.Draw(img).text(((size - w) / 2.0 - box[0], (size - h) / 2.0 - box[1]),
                             text, font=font, fill=color)
    return img


_icon_cache = {}


def tray_image(level: Optional[int], charging: bool, size: Optional[int] = None) -> Image.Image:
    size = size or tray_icon_size()
    key = (level, charging, size,
           ICON_OPTIONS["style"], ICON_OPTIONS["accent"], ICON_OPTIONS["hide_bg"],
           ICON_OPTIONS.get("status_low"), ICON_OPTIONS.get("status_critical"))
    if key not in _icon_cache:
        _icon_cache[key] = make_icon(level, charging, size)
        if len(_icon_cache) > 512:
            for old in list(_icon_cache)[:128]:
                _icon_cache.pop(old, None)
    return _icon_cache[key]


def preview_sheet(path: str) -> None:
    """生成图标预览图：六种样式 × 多种尺寸，按真实像素渲染。"""
    if icon_styles is not None:
        icon_styles.render_sheet(path)
        return
    print("缺少 icon_styles 模块，无法生成预览")


# --------------------------------------------------------------------------- #
# 开机自启
# --------------------------------------------------------------------------- #

def _pythonw() -> str:
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def autostart_command() -> str:
    """写进注册表 Run 项的命令行。

    打包成 exe 后 ``__file__`` 是临时解包目录里的 razer_tray.py（每次运行都变、
    进程退出就没了），所以只写 exe 自己的路径，不能再附脚本参数。
    """
    if FROZEN:
        return '"%s"' % sys.executable
    return '"%s" "%s"' % (_pythonw(), SCRIPT_PATH)


def autostart_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except OSError:
                pass


def _retire_legacy_identity() -> list:
    """改名为 Voltpebble 后，移除旧 RazerBatteryTray 的 Run 项与启动文件夹入口。

    只清理名称/路径明确属于旧版我们的条目；不碰用户数据目录，也不碰其他程序。
    """
    removed = []
    if not FROZEN or os.environ.get("VOLTPEBBLE_TEST_SKIP_REGISTRY"):
        return removed
    import winreg
    legacy_l = LEGACY_APP_NAME.lower()
    old_dir = os.path.join(LOCALAPPDATA, LEGACY_APP_NAME).lower()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                value, _typ = winreg.QueryValueEx(key, LEGACY_APP_NAME)
                text = str(value).lower()
                if old_dir in text or legacy_l in text or "razer_tray.py" in text:
                    winreg.DeleteValue(key, LEGACY_APP_NAME)
                    removed.append("run")
            except OSError:
                pass
    except OSError:
        pass
    for sub in (RUN_KEY + r"\LenovoDisabled", STARTUP_APPROVED_KEY,
                STARTUP_APPROVED_FOLDER_KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0,
                                winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, LEGACY_APP_NAME)
                removed.append(sub.rsplit("\\", 1)[-1])
        except OSError:
            pass
    old_vbs = os.path.join(STARTUP_DIR, LEGACY_APP_NAME + ".vbs")
    try:
        if os.path.isfile(old_vbs):
            os.remove(old_vbs)
            removed.append("startup-vbs")
    except OSError:
        pass
    if removed:
        log("更名迁移: 已停用旧版自启入口 (%s)" % ", ".join(removed))
    return removed


def _relocate_legacy_install_if_needed() -> bool:
    """旧版自更新到 2.1.0 的过渡：新代码此时仍以旧 exe 名运行在旧安装目录。

    把新的 exe + _internal 复制到 %LOCALAPPDATA%\\Voltpebble\\Voltpebble.exe，
    清掉旧自启项，启动规范位置的新进程后本进程退出。旧更新脚本已先看到
    started.flag（由 _write_started_marker 写到旧 exe 旁），所以会判定更新成功。
    只处理仍叫 RazerBatteryTray.exe 的冻结进程；源码运行/便携运行绝不搬动。
    """
    if not FROZEN or os.environ.get("VOLTPEBBLE_NO_RELOCATE"):
        return False
    src_exe = os.path.abspath(sys.executable)
    if os.path.basename(src_exe).lower() != LEGACY_EXE_NAME.lower():
        return False
    src_dir = os.path.dirname(src_exe)
    target_dir = os.path.join(LOCALAPPDATA, APP_NAME)
    if os.path.normcase(src_dir) == os.path.normcase(os.path.abspath(target_dir)):
        return False
    target_exe = os.path.join(target_dir, EXE_NAME)
    try:
        os.makedirs(target_dir, exist_ok=True)
        tmp = target_exe + ".relocating"
        shutil.copy2(src_exe, tmp)
        os.replace(tmp, target_exe)
        src_internal = os.path.join(src_dir, "_internal")
        if os.path.isdir(src_internal):
            shutil.copytree(src_internal, os.path.join(target_dir, "_internal"),
                            dirs_exist_ok=True)
        for name in ("更新日志.txt", "CHANGELOG.md", "README.md", "先读我.txt"):
            src = os.path.join(src_dir, name)
            if os.path.isfile(src):
                _copy_file_atomic(src, os.path.join(target_dir, name))
        src_assets = os.path.join(src_dir, "assets")
        if os.path.isdir(src_assets):
            shutil.copytree(src_assets, os.path.join(target_dir, "assets"),
                            dirs_exist_ok=True)
        _retire_legacy_identity()
        import subprocess
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        subprocess.Popen([target_exe], cwd=target_dir, creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
        log("更名迁移: 新程序已安装到 %s，准备退出旧路径进程" % target_dir)
        return True
    except Exception as exc:
        log("更名迁移: 搬到新目录失败，将继续从当前位置运行: %r" % (exc,))
        return False


# --------------------------------------------------------------------------- #
# 备用自启方式：「启动」文件夹里放一个 .cmd
# --------------------------------------------------------------------------- #

def write_startup_cmd() -> bool:
    """在「启动」文件夹里放一个 .vbs（优化软件常把 Run 项搬走，这个是备用入口）。

    用 vbs 而不是 cmd：vbs 由 wscript 静默执行，登录时不会闪一下黑窗口。

    脚本先检查目标程序还在不在（**必须检查**）：程序被卸载/搬走之后，入口还留在
    「启动」文件夹里，登录时 `WScript.Shell.Run` 找不到文件会弹一个
    「Windows Script Host / 错误: 系统找不到指定的文件。代码 80070002」的模态窗口，
    每次开机都弹一次，用户完全不知道那是什么（实测遇到过：别人电脑上装过初版，
    程序目录被删掉后开机就一直弹）。所以现在的脚本：
    目标不存在 → 静默退出，并把这个失效的入口自己删掉。

    文件内容全部 ASCII、按系统 ANSI 代码页写（`mbcs`）：
    wscript 对无 BOM 的 UTF-8 中文注释/路径会按 ANSI 解析，
    用户名带中文时路径会解析错，所以这里不写中文、也不用 UTF-8。
    """
    try:
        os.makedirs(STARTUP_DIR, exist_ok=True)
        if FROZEN:
            targets = [sys.executable]
            run = '"""%s"""' % sys.executable
        else:
            pys = _pythonw()
            targets = [pys, SCRIPT_PATH]
            run = '"""%s"" ""%s"""' % (pys, SCRIPT_PATH)
        paths = ", ".join('"%s"' % t for t in targets)
        lines = [
            "' Voltpebble - auto start"
            " (generated by the program; delete this file to disable)",
            "Option Explicit",
            "Dim fso, sh, p, missing",
            'Set fso = CreateObject("Scripting.FileSystemObject")',
            'Set sh = CreateObject("WScript.Shell")',
            "missing = False",
            "For Each p In Array(%s)" % paths,
            "  If Not fso.FileExists(p) Then missing = True",
            "Next",
            "If missing Then",
            "  On Error Resume Next",
            "  fso.DeleteFile WScript.ScriptFullName, True",
            "  WScript.Quit 0",
            "End If",
            "sh.Run %s, 0, False" % run,
        ]
        text = "\r\n".join(lines) + "\r\n"
        for enc in ("mbcs", "utf-8"):
            try:
                with open(STARTUP_CMD, "w", encoding=enc, newline="") as fh:
                    fh.write(text)
                return True
            except (OSError, LookupError, UnicodeEncodeError) as exc:
                last = exc
        log("写「启动」文件夹入口失败: %r" % (last,))
        return False
    except OSError as exc:
        log("写「启动」文件夹入口失败: %r" % (exc,))
        return False


def remove_startup_cmd() -> None:
    try:
        if os.path.exists(STARTUP_CMD):
            os.remove(STARTUP_CMD)
    except OSError:
        pass


def _moved_by_optimizer() -> bool:
    """本程序的自启项是不是被"优化软件"搬到了 Run\\LenovoDisabled 里。"""
    import winreg
    try:
        path = RUN_KEY + r"\LenovoDisabled"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def toggle_autostart(icon=None, item=None) -> None:
    try:
        enabled = not (autostart_enabled() or os.path.exists(STARTUP_CMD))
        set_autostart(enabled)
        clear_startup_block()
        clear_startup_folder_block()
        if enabled:
            write_startup_cmd()
        else:
            remove_startup_cmd()
        _set_autostart_marker("1" if enabled else "0")
        log("开机自启：%s" % ("已开启" if enabled else
                              "已关闭（右键托盘菜单里点「开机自动启动」可再开启）"))
    except OSError as exc:
        log("设置开机自启失败: %r" % (exc,))


# --------------------------------------------------------------------------- #
# 通知（低电量 / 充满 / 插拔电源）
# --------------------------------------------------------------------------- #

DEFAULT_CONFIG = {
    "notify": True,
    "warn_level": 20,
    "critical_level": 10,
    "notify_on_full": True,
    "quiet_in_fullscreen": True,     # 全屏游戏 / 勿扰模式时不弹通知
    "suppress_synapse_wake": True,   # 设备唤醒后雷云自己弹窗时把它最小化（1.8.1 起）
    "device": "auto",                # 显示哪只鼠标：auto = 最近有电量读数的那个
    "history_per_device": True,      # 电量历史按设备分开存
    "taskbar_widget": True,          # 在通知区域左侧显示电量胶囊（1.5 起）
    "auto_update": True,             # 启动后最多每 20 小时静默检查一次新版（1.7 起）
    # manifest.json 的完整地址；内置默认值，装完就能自动检查（1.7.1 起）。
    # 换成别的托管地址时只需要改这里，或者改配置文件里的同名项。
    "update_url": ("https://batterytray-update.oss-cn-hangzhou.aliyuncs.com"
                   "/rel-a1cc97d2af3519b68fb9/manifest.json"),
    "update_last_check": "",         # 上次检查时间，自动写入
    "update_auto_apply": True,       # 下载完自动替换 exe 并重启（1.7.1 起；关掉=只下载）
    "icon_style": "tile",            # 图标样式：ring/tile/pill/battery/digits/compact
    "icon_accent": "mint",           # 主色：mint/blue/purple/orange/pink
    "widget_icon_style": "signature",  # 任务栏电量：signature=曜石仪表(默认) / auto=跟随电量图标 / ring=经典细圆环
    "seen_version": "",              # 上次看过更新说明的版本，升版本后重弹一次
    "icon_hide_bg": True,            # 透明底：只画图形和数字，直接叠在任务栏上
    "web_panel": True,               # 设备面板用 WebView2 界面（2.0.0 起）；False 回退旧的 Tk 面板
    # 2.0.2 设置中心：主题强调色沿用 icon_accent；状态色为新语义色（不再默认黄/红）
    "status_low": "iris",            # 偏低(20–49%)：iris/aqua/sky；只影响显示，不改阈值
    "status_critical": "magenta",    # 告急(<20%)：magenta/violet/tangerine
    "language": "zh-CN",             # zh-CN / en-US（界面语言；默认中文）
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            cfg.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
    except OSError as exc:
        log("保存配置失败: %r" % (exc,))


# SHQueryUserNotificationState 的返回值
QUNS_NOT_PRESENT = 1
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4
QUNS_ACCEPTS_NOTIFICATIONS = 5
QUNS_QUIET_TIME = 6
QUNS_APP = 7
QUIET_STATES = (QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN,
                QUNS_PRESENTATION_MODE, QUNS_QUIET_TIME)


def system_is_quiet() -> bool:
    """当前是不是"不该打扰"的状态：**独占**全屏游戏 / 演示 / 勿扰 / 专注助手。"""
    try:
        state = ctypes.c_int(0)
        hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr != 0:
            return False
        return state.value in QUIET_STATES
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# 无边框全屏（窗口化全屏）检测
#
# 系统只会把"独占全屏 D3D"报成游戏状态；无边框全屏在系统眼里就是个铺满屏幕的
# 普通窗口，SHQueryUserNotificationState 返回的仍是"可以通知"。
# 所以这里自己判断：取前台窗口**可见边框**（DWM 扩展边框，已去掉阴影/标题栏），
# 看它是否正好等于所在显示器的完整矩形。
# 普通最大化的窗口会被任务栏和边框挡住，因此不会误判。
# --------------------------------------------------------------------------- #

DWMWA_EXTENDED_FRAME_BOUNDS = 9
MONITOR_DEFAULTTONEAREST = 2
_SHELL_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow", "ApplicationManager_DesktopShellWindow",
    "MultitaskingViewFrame", "ForegroundStaging", "XamlExplorerHostIslandWindow",
}


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.wintypes.DWORD),
                ("rcMonitor", ctypes.wintypes.RECT),
                ("rcWork", ctypes.wintypes.RECT),
                ("dwFlags", ctypes.wintypes.DWORD)]


def _window_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _window_pid(hwnd) -> int:
    pid = ctypes.wintypes.DWORD(0)
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def enable_dpi_awareness() -> None:
    """开启进程 DPI 感知（幂等；必须在创建任何窗口之前调用）。

    不做的话，DWM 返回的是物理像素、GDI 返回的是虚拟像素，两套坐标差一个缩放系数，
    无边框全屏检测就会失效。
    """
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:   # PER_MONITOR_DPI_AWARE
            return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def foreground_is_fullscreen(hwnd=None) -> bool:
    """前台窗口是否"铺满整个显示器"（无边框全屏）。hwnd 仅供测试注入。"""
    user32 = ctypes.windll.user32
    if hwnd is None:
        hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return False
    if hwnd == user32.GetShellWindow() or _window_class(hwnd) in _SHELL_CLASSES:
        return False
    if _window_pid(hwnd) == os.getpid():
        return False                      # 自己的面板不算

    gdi = ctypes.wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(gdi)):
        return False

    # DWM 的"可见边框"（已去掉阴影/边框外沿），用来区分"无边框全屏"和"普通最大化"
    dwm = ctypes.wintypes.RECT()
    has_dwm = False
    try:
        has_dwm = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(dwm),
            ctypes.sizeof(dwm)) == 0
    except Exception:
        has_dwm = False

    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not mon:
        return False
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    m = mi.rcMonitor

    # DWM 用物理像素，DPI 不感知的进程里 GetMonitorInfo 用虚拟像素：
    # 用同一个窗口的两个矩形求出缩放系数，把显示器矩形换算到 DWM 的坐标空间再比。
    k = 1.0
    gdi_w = gdi.right - gdi.left
    if has_dwm and gdi_w > 0:
        k = (dwm.right - dwm.left) / float(gdi_w)
    ml, mt = m.left * k, m.top * k
    mr, mb = m.right * k, m.bottom * k
    tol = max(2.0, (mr - ml) * 0.003)

    def covers(r) -> bool:
        return (abs(r.left - ml) <= tol and abs(r.top - mt) <= tol
                and abs(r.right - mr) <= tol and abs(r.bottom - mb) <= tol)

    if has_dwm and covers(dwm):
        return True
    # 兜底：DPI 不感知的调用者，跨进程窗口的 DWM 矩形并不可靠，
    # 这时改用普通矩形（和 GetMonitorInfo 同一坐标系）判断，
    # 但排除"最大化的普通窗口"（那种窗口的 GetWindowRect 也等于显示器矩形）。
    gdi_tol = max(2.0, (m.right - m.left) * 0.003)
    if (abs(gdi.left - m.left) <= gdi_tol and abs(gdi.top - m.top) <= gdi_tol
            and abs(gdi.right - m.right) <= gdi_tol
            and abs(gdi.bottom - m.bottom) <= gdi_tol):
        return not user32.IsZoomed(hwnd)
    return False


def quiet_reason() -> Optional[str]:
    """返回"不该打扰"的原因，不需要静音时返回 None。"""
    if system_is_quiet():
        try:
            state = ctypes.c_int(0)
            ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
            return {QUNS_BUSY: "系统繁忙",
                    QUNS_RUNNING_D3D_FULL_SCREEN: "独占全屏游戏",
                    QUNS_PRESENTATION_MODE: "演示模式",
                    QUNS_QUIET_TIME: "勿扰/专注助手"}.get(state.value, "系统静音状态")
        except Exception:
            return "系统静音状态"
    if foreground_is_fullscreen():
        return "无边框全屏"
    return None


class Notifier:
    """低电量 / 充满 / 插拔电源提醒。

    * 只在状态"跨过"阈值时提醒一次，不会反复弹；
    * 全屏运行游戏、演示模式或系统勿扰时**完全不弹**（只写日志）；
    * 通知走托盘气泡/toast，不抢焦点、不打断正在运行的程序。
    """

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._warned = set()          # 已经提醒过的阈值
        self._notified_full = False
        self._plugged = None          # 上次的插拔状态

    def _t(self, key: str, **kwargs) -> str:
        return tray_t(self.cfg.get("language", "zh-CN"), key, **kwargs)

    def reset_below(self, level: int) -> None:
        """电量回升到阈值以上时才重新武装提醒，避免边掉电边反复弹。"""
        warn = int(self.cfg["warn_level"])
        crit = int(self.cfg["critical_level"])
        if level > warn + 3:
            self._warned.discard("warn")
            self._warned.discard("crit")
        elif level > crit + 3:
            self._warned.discard("crit")

    def check(self, reading: Optional[Reading], icon) -> None:
        if reading is None or reading.off or icon is None:
            return
        if not self.cfg.get("notify", True):
            return
        level = reading.level
        warn = int(self.cfg["warn_level"])
        crit = int(self.cfg["critical_level"])

        if reading.charging or level >= 100:
            self._warned.clear()
        else:
            self.reset_below(level)

        # 插拔电源
        plugged = reading.plugged
        if plugged is not None and self._plugged is not None and plugged != self._plugged:
            key = ("notifier.power_connected_title" if plugged
                   else "notifier.power_disconnected_title")
            self._say(icon, self._t(key),
                      self._t("notifier.device_level", device=reading.device, level=level))
        if plugged is not None:
            self._plugged = plugged

        # 充满
        if self.cfg.get("notify_on_full", True):
            if level >= 100 and not reading.charging:
                if not self._notified_full:
                    self._say(icon, self._t("notifier.full_title"),
                              self._t("notifier.full_body", device=reading.device))
                    self._notified_full = True
            elif level < 97:
                self._notified_full = False

        # 低电量
        if not reading.charging:
            if level <= crit and "crit" not in self._warned:
                self._warned.add("crit")
                self._warned.add("warn")
                self._say(icon, self._t("notifier.critical_title"),
                          self._t("notifier.critical_body", device=reading.device,
                                  level=level))
            elif level <= warn and "warn" not in self._warned:
                self._warned.add("warn")
                self._say(icon, self._t("notifier.low_title"),
                          self._t("notifier.low_body", device=reading.device, level=level))

    def _say(self, icon, title: str, message: str) -> None:
        if self.cfg.get("quiet_in_fullscreen", True):
            reason = quiet_reason()
            if reason:
                log("通知被抑制（%s）: %s - %s" % (reason, title, message))
                return
        try:
            icon.notify(message, title)
            log("已通知: %s - %s" % (title, message))
        except Exception as exc:      # pragma: no cover
            log("通知失败: %r" % (exc,))

    def test(self, icon) -> None:
        """测试通知：按正常规则走一遍（含静音判断），方便在全屏游戏里验证是否被抑制。"""
        reason = quiet_reason() if self.cfg.get("quiet_in_fullscreen", True) else None
        log("测试通知：静音判断 = %s" % (reason or "不静音，应弹出"))
        self._say(icon, self._t("notifier.test_title"), self._t("notifier.test_body"))


def toggle_notify(cfg: dict):
    def _toggle(icon=None, item=None) -> None:
        cfg["notify"] = not cfg.get("notify", True)
        save_config(cfg)
        log("低电量提醒: %s" % ("开启" if cfg["notify"] else "关闭"))
    return _toggle


def toggle_quiet(cfg: dict):
    def _toggle(icon=None, item=None) -> None:
        cfg["quiet_in_fullscreen"] = not cfg.get("quiet_in_fullscreen", True)
        save_config(cfg)
        log("游戏时静音: %s" % ("开启" if cfg["quiet_in_fullscreen"] else "关闭"))
    return _toggle


def make_notifications_silent(icon) -> None:
    """让托盘通知静音。

    pystray 的 _notify 不设置 dwInfoFlags（默认 0），不同 Windows 版本下是否出声不一致；
    这里改成带上 NIIF_NOSOUND，保证游戏/全屏时就算弹出来也不会响。
    """
    NIM_MODIFY = 0x00000001
    NIF_INFO = 0x00000010
    NIIF_NOSOUND = 0x00000080

    def _notify(message, title=None):
        icon._message(NIM_MODIFY, NIF_INFO, szInfo=message,
                      szInfoTitle=title or icon.title or '',
                      dwInfoFlags=NIIF_NOSOUND)

    try:
        icon._notify = _notify
        log("通知已设为静音（NIIF_NOSOUND）")
    except Exception as exc:      # pragma: no cover
        log("设置静音通知失败: %r" % (exc,))


def _set_autostart_marker(value: str) -> None:
    """把"用户的选择"写进标记文件：'1' 开着，'0' 关掉了。"""
    try:
        with open(AUTOSTART_MARKER, "w", encoding="utf-8") as fh:
            fh.write(value)
    except OSError:
        pass


def _autostart_choice():
    """读出用户的选择：'1' / '0' / None（没记录过）。

    旧版本的标记文件里写的是时间戳（开、关都写），分不出来 —— 这时按"默认开着"
    处理（本程序就是常驻托盘的用途，而且旧版默认也是开），只有明确写着 '0'
    才表示用户手动关掉了，之后不再自动开启。
    """
    try:
        with open(AUTOSTART_MARKER, encoding="utf-8") as fh:
            text = fh.read().strip()
    except OSError:
        return None
    if text in ("0", "1"):
        return text
    return "1" if text else None


def clear_startup_block() -> None:
    """如果本项被任务管理器「禁用」过，清掉禁用标记（等价于手动启用）。"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_APPROVED_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                winreg.QueryValueEx(key, APP_NAME)
            except OSError:
                return                       # 没有禁用记录
            winreg.DeleteValue(key, APP_NAME)
            log("已清除开机自启的禁用标记")
    except OSError:
        pass


def clear_startup_folder_block() -> None:
    """「启动」文件夹入口被任务管理器禁用过的话，清掉那条禁用记录。

    记录是 REG_BINARY，首字节 2（或 6/0x0A）表示"已禁用"；直接删掉整条即恢复启用。
    """
    import winreg
    name = os.path.basename(STARTUP_CMD)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_APPROVED_FOLDER_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                winreg.QueryValueEx(key, name)
            except OSError:
                return                       # 没有禁用记录
            winreg.DeleteValue(key, name)
            log("已清除「启动」文件夹入口的禁用标记")
    except OSError:
        pass


def _startup_cmd_ok() -> bool:
    """「启动」文件夹里的入口是否指向当前这个程序（换了安装目录后要重写）。"""
    try:
        with open(STARTUP_CMD, encoding="mbcs", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return False
    target = sys.executable if FROZEN else SCRIPT_PATH
    return target.lower() in text.lower()


def repair_autostart(icon=None, item=None) -> None:
    """手动修一次开机自启：标记写回 '1'，Run 项与「启动」文件夹入口都重写。"""
    _set_autostart_marker("1")
    _enable_autostart("手动修复开机自启")
    if icon is not None:
        lang = _configured_language()
        try:
            icon.notify(tray_t(lang, "autostart.repaired"), tray_t(lang, "autostart.title"))
        except Exception:                    # pragma: no cover  通知失败不影响功能
            pass


def _enable_autostart(why: str) -> None:
    """把开机自启配上：Run 项 + 「启动」文件夹 vbs 都放上（双保险）。

    Run 项是常规做法，但联想电脑管家之类的"启动项优化"会把它搬到
    Run\\LenovoDisabled 并加 rem| 前缀（实测：写完不到几秒就没了）；
    「启动」文件夹那个则能活下来，所以两个都放，反正程序有单实例互斥。
    """
    want = autostart_command()
    ok = False
    try:
        set_autostart(True)
        clear_startup_block()
        clear_startup_folder_block()
        ok = autostart_enabled()
    except OSError as exc:
        log("设置开机自启失败: %r" % (exc,))
    made = write_startup_cmd()
    if ok and made:
        log("%s -> %s（同时放了「启动」文件夹入口）" % (why, want))
    elif made and _moved_by_optimizer():
        log("%s，但 Run 项被启动项优化软件搬到了 LenovoDisabled，"
            "靠「启动」文件夹自启 -> %s" % (why, STARTUP_CMD))
    elif made:
        log("%s，Run 项没写进去，靠「启动」文件夹自启 -> %s" % (why, STARTUP_CMD))
    elif ok:
        log("%s -> %s" % (why, want))


def ensure_autostart() -> None:
    """开机自启：首次运行默认打开，之后只在"用户没关过"的前提下自我校正。

    默认打开是因为这个程序本来就是"常驻状态栏"的用途；
    用户在托盘菜单里手动关掉后会留下标记文件（内容 '0'），之后不再自动开启。

    选择是"开"的时候每次都核对：卸载脚本、手动清理、换安装目录、被优化软件
    搬走之后，入口可能没了或指错地方，这里会补回来 —— 否则程序照常在跑，
    但重启后就不见了（踩过的坑：卸载测试删掉 Run 项、联想电脑管家搬走 Run 项，
    程序因为标记文件存在而不肯补）。
    """
    import winreg
    want = autostart_command()
    choice = _autostart_choice()
    if choice is None:                       # 第一次运行：默认打开
        _set_autostart_marker("1")
        _enable_autostart("首次运行：已默认开启开机自启")
        return
    if choice == "0":
        # 尊重用户的选择，但至少留个可见的痕迹：否则"重启后没自启"完全查不出来
        log("开机自启：已关闭（标记文件 %s = 0）" % AUTOSTART_MARKER)
        return

    have_run = autostart_enabled()
    have_vbs = os.path.exists(STARTUP_CMD)
    if have_vbs and FROZEN and not _startup_cmd_ok():
        if write_startup_cmd():              # 换了安装目录 → 入口还指着老位置
            log("「启动」文件夹入口指向的不是当前程序，已更新 -> %s" % STARTUP_CMD)
            have_vbs = True
    if not have_run and not have_vbs:
        _enable_autostart("开机自启入口缺失，已重新写入")
        return
    if not have_vbs:
        if write_startup_cmd():
            log("已补上「启动」文件夹入口 -> %s" % STARTUP_CMD)
    if not have_run:
        if _moved_by_optimizer():
            log("Run 项被启动项优化软件搬走了（LenovoDisabled），"
                "现在靠「启动」文件夹自启")
        else:
            log("Run 项不见了，已靠「启动」文件夹自启")
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            current = winreg.QueryValueEx(key, APP_NAME)[0]
    except OSError:
        return
    if current != want:                      # 程序被移动/改名 → 校正路径
        try:
            set_autostart(True)
            log("开机自启路径已更新 -> %s" % want)
        except OSError as exc:
            log("更新开机自启失败: %r" % (exc,))


# --------------------------------------------------------------------------- #
# 托盘程序
# --------------------------------------------------------------------------- #

def _synapse_window() -> int:
    """雷云（Synapse）主窗口句柄；没打开就返回 0。

    雷云 4 的界面是 Chromium 窗口，标题是 "Razer Synapse"（各语言版本可能带后缀），
    所以只认标题里的 synapse。

    注意**不能只看可见窗口**：用户点了关闭之后，雷云不是退出而是把主窗口
    `ShowWindow(SW_HIDE)` 藏起来（进程和引擎都还在）。只找可见窗口就会误判成
    「没打开」，于是又去启动引擎——引擎已在跑，这次启动什么也不会发生，
    最后落到协议兜底，Windows 还会弹「没有可打开此链接的应用」。
    所以隐藏的窗口也要认，调用方用 `ShowWindow(SW_RESTORE)` 把它放出来即可。
    """
    import ctypes.wintypes as wt
    user32 = ctypes.windll.user32
    visible, hidden = [], []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def _visit(hwnd, _param):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if "synapse" in buf.value.lower():
                (visible if user32.IsWindowVisible(hwnd) else hidden).append(int(hwnd))
        return True

    user32.EnumWindows(proc(_visit), 0)
    if visible:
        return visible[0]
    return hidden[0] if hidden else 0


def _bring_to_front(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)              # SW_RESTORE（最小化了也能还原）
    user32.SetForegroundWindow(hwnd)


def _window_alive(hwnd: int, timeout_ms: int = 800) -> bool:
    """窗口是否还活着（能在 timeout 内回一个 WM_NULL）。"""
    user32 = ctypes.windll.user32
    res = ctypes.c_size_t()
    try:
        ok = user32.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x0002, timeout_ms,
                                        ctypes.byref(res))
    except Exception:                        # pragma: no cover
        return False
    return bool(ok)


def _healthy_synapse_window() -> int:
    """可见、而且能响应的雷云主窗口；没有就返回 0。

    光看 `IsWindowVisible` 不够：用户点了关闭之后雷云把窗口藏起来，Chromium
    界面会被 hibernate，`ShowWindow` 出来是黑屏、连它自己的 X 都点不动
    （2026-10-25 用户反馈「雷云卡住」）。所以先探一次 WM_NULL，探不到就不碰。
    """
    hwnd = _synapse_window()
    if not hwnd:
        return 0
    if not ctypes.windll.user32.IsWindowVisible(hwnd):
        return 0
    return hwnd if _window_alive(hwnd, 300) else 0


SYNAPSE_SHORTCUT = os.path.join(
    os.environ.get("ProgramData", r"C:\ProgramData"),
    "Microsoft", "Windows", "Start Menu", "Programs", "Razer", "Razer Synapse.lnk")


def _launch_synapse_shortcut() -> bool:
    """双击开始菜单里的「Razer Synapse」快捷方式；找不到就返回 False。

    这就是最朴素的「打开雷云」：快捷方式的目标是
    `RazerAppEngine.exe --url-params=apps=synapse`，和用户手点一次完全一样。
    """
    import subprocess
    if not os.path.isfile(SYNAPSE_SHORTCUT):
        return False
    try:
        subprocess.Popen(["explorer.exe", SYNAPSE_SHORTCUT])
        return True
    except OSError as exc:
        log("通过快捷方式启动雷云失败: %r" % (exc,))
        return False


def _launch_synapse_launcher() -> None:
    """快捷方式缺失时的兜底：直接启动启动器（同样带 `--url-params=apps=synapse`）。"""
    import subprocess
    launcher = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                            "Razer", "RazerAppEngine", "RazerAppEngine.exe")
    if not os.path.isfile(launcher):
        return
    try:
        subprocess.Popen([launcher, "--url-params=apps=synapse"],
                         cwd=os.path.dirname(launcher))
    except OSError as exc:
        log("启动 Synapse 启动器失败: %r" % (exc,))


# ---------------------------------------------------------------------------
# 休眠唤醒后雷云自动弹窗的守护（2026-11-15 用户反馈）
#
# 现象：鼠标歇 3 分钟休眠，再动一下就自己把雷云界面弹到前台（引擎一直在跑，
# 弹的是 Chromium 主窗口）。Synapse 没有"设备唤醒不要弹窗"的开关，所以这里做
# 一个事后处理：只在我们判定"刚发生设备唤醒"的那段时间里，把**新出现**的雷云
# 窗口最小化；用户自己点「打开 Razer Synapse」或从开始菜单打开的不碰。
# ---------------------------------------------------------------------------
WAKE_GUARD_SECONDS = 90.0     # 发现重连后盯这么久（日志有 30–60 秒写入延迟，留足余量）
SYNAPSE_ASK_GRACE = 30.0      # 我们自己请求打开雷云后的宽限期，期间不动手
POPUP_MAX_AGE = 150.0         # 窗口最多"早于重连事件"这么多秒出现，再早就是本来就开着的

_SYNAPSE_GUARD = {"wake": 0.0, "until": 0.0, "asked": 0.0, "stop": False,
                  "on": True, "armed": False}


def note_device_wake(event_time=None) -> None:
    """设备重新连上了：开一个时间窗，让守护线程去收拾自动弹出来的雷云窗口。

    `event_time` 是日志里那条 CONNECT_EVENT 自己的时间戳（不是我们发现它的时刻）——
    设备页日志有 30–60 秒写入延迟，用"发现时刻"判断窗口"新不新"会永远判成太旧。
    """
    now = time.time()
    _SYNAPSE_GUARD["wake"] = event_time if event_time else now
    _SYNAPSE_GUARD["until"] = now + WAKE_GUARD_SECONDS
    _SYNAPSE_GUARD["armed"] = True
    _SYNAPSE_GUARD["reported"] = False


_CONNECT_RE = re.compile(
    r"^\[(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)\.\d+\].*?CONNECT_EVENT", re.M)
_connect_cache = {}


def _last_connect_stamp(path: str) -> str:
    """日志里最后一条 CONNECT_EVENT 的时间戳（判断"设备刚重新连上"用）。

    为什么不用读数时间戳：鼠标空闲时 Synapse 每半小时也会补一条电量记录，
    时间戳一样会跳，和"睡了 3 分钟后唤醒"分不开。而 CONNECT/DISCONNECT 是
    设备自己发的状态事件，休眠-唤醒一定成对出现，最可靠。
    只读文件末尾 256 KB：够覆盖最近几次唤醒，也不用每次扫 5 MB。
    """
    try:
        stat = os.stat(path)
    except OSError:
        return ""
    key = (path, stat.st_mtime, stat.st_size)
    hit = _connect_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    try:
        with open(path, "rb") as fh:
            if stat.st_size > 262144:
                fh.seek(stat.st_size - 262144)
                fh.readline()          # 丢掉可能半截的一行
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return ""
    last = ""
    for match in _CONNECT_RE.finditer(text):
        last = match.group(1)
    _connect_cache[path] = (key, last)
    return last


def _active_connect_stamp(pid) -> str:
    """某只设备最近一条 CONNECT_EVENT 的时间戳（跨它所有的容器日志取最新）。

    不能拿 `reading.path` 去读：那个 path 经常是 `systray_*.log` 之类的辅助日志
    （里面根本没有 CONNECT_EVENT），早期版本就是这么写的，结果永远读到空字符串、
    守护一次都没触发（2026-11-15 第二次返工的原因）。
    所以这里直接按产品号找 `products_<pid>_mw {GUID}*.log`，只看最近两个文件。
    """
    newest = ""
    count = 0
    for path, _mtime, _size, prod in _log_entries():
        if pid and str(prod) != str(pid):
            continue
        stamp = _last_connect_stamp(path)
        if stamp > newest:
            newest = stamp
        count += 1
        if count >= 2:
            break
    return newest


def _visible_synapse_window():
    """当前可见的雷云主窗口；没有返回 0。"""
    try:
        hwnd = _synapse_window()
        if not hwnd:
            return 0
        return int(hwnd) if ctypes.windll.user32.IsWindowVisible(hwnd) else 0
    except Exception:
        return 0


def _synapse_popup_guard() -> None:
    """后台线程：唤醒窗口期内把自动弹出的雷云窗口最小化。

    判定用"窗口第一次出现的时刻"而不是"从未可见变成可见"：唤醒事件是靠 5 秒一次的
    轮询发现的，雷云很可能在发现之前就已经弹出来了，如果只认"状态翻转"就会漏掉
    （2026-11-15 第一次修就有这个问题，用户复现）。所以记下窗口可见的起始时间，
    只要它在唤醒前后 10 秒以内出现，就算它自己弹的；本来就开着的（可见好几分钟）
    不动，免得把用户正在看的界面最小化。
    """
    visible_since = 0.0
    while not _SYNAPSE_GUARD["stop"]:
        time.sleep(0.8)
        try:
            hwnd = _visible_synapse_window()
            now = time.time()
            if not hwnd:
                visible_since = 0.0
                continue
            if not visible_since:
                visible_since = now
            wake = _SYNAPSE_GUARD["wake"]
            fresh = now <= _SYNAPSE_GUARD["until"]
            asked = (now - _SYNAPSE_GUARD["asked"]) <= SYNAPSE_ASK_GRACE
            young = visible_since >= (wake - POPUP_MAX_AGE)
            if (_SYNAPSE_GUARD["on"] and _SYNAPSE_GUARD["armed"]
                    and fresh and not asked and young):
                ctypes.windll.user32.ShowWindow(hwnd, 6)      # SW_MINIMIZE
                _SYNAPSE_GUARD["armed"] = False
                log("雷云被设备唤醒事件弹到前台，已最小化")
            elif (fresh and not _SYNAPSE_GUARD.get("reported")
                  and _SYNAPSE_GUARD["armed"]):
                # 诊断：窗口在守护期里可见但没动手，把判定值记一次，方便下次定位
                _SYNAPSE_GUARD["reported"] = True
                log("守护期内看到雷云窗口但未处理：on=%s asked=%s young=%s "
                    "可见起始 %s / 唤醒 %s" % (
                        _SYNAPSE_GUARD["on"], asked, young,
                        time.strftime("%H:%M:%S", time.localtime(visible_since)),
                        time.strftime("%H:%M:%S", time.localtime(wake))))
        except Exception as exc:      # pragma: no cover
            log("雷云弹窗守护出错: %r" % (exc,))


def start_synapse_guard(cfg: Optional[dict] = None) -> None:
    """启动守护线程（幂等）。cfg 里 `suppress_synapse_wake` 控制是否启用。"""
    if cfg is not None:
        _SYNAPSE_GUARD["on"] = bool(cfg.get("suppress_synapse_wake", True))
    if _SYNAPSE_GUARD.get("thread") is not None:
        return
    _SYNAPSE_GUARD["stop"] = False
    thread = threading.Thread(target=_synapse_popup_guard, name="synapse-guard",
                              daemon=True)
    _SYNAPSE_GUARD["thread"] = thread
    thread.start()


def toggle_synapse_guard(cfg: dict):
    """菜单项：开/关"休眠唤醒后不自动弹雷云"。"""
    def _toggle(icon=None, item=None) -> None:
        cfg["suppress_synapse_wake"] = not bool(cfg.get("suppress_synapse_wake", True))
        _SYNAPSE_GUARD["on"] = cfg["suppress_synapse_wake"]
        save_config(cfg)
        log("休眠唤醒不弹雷云: %s" % ("开启" if cfg["suppress_synapse_wake"] else "关闭"))
        if icon is not None:
            try:
                icon.update_menu()
            except Exception:
                pass
    return _toggle


def open_synapse(icon=None) -> None:
    """打开雷云（Synapse）界面：已经开着就切到前面，没开就照开始菜单快捷方式启动。

    2026-10-25 的几次反馈说明前面的「聪明」做法都会坏事：
      * 把藏在后台的窗口 `ShowWindow(SW_RESTORE)` 拉出来——雷云点关闭只是把窗口藏起来，
        Chromium 界面会被 hibernate，拉出来是黑屏、连它自己的 X 都点不动；
      * 结束进程再重启雷云——重启后它会回到上次停留的「设备设置」页，那一页在引擎刚起来
        时加载不完整，同样卡死、没有任何反应（用户原话：「直接弹到设备具体设置就是会卡住」）。
    所以这里只做两件最朴素的事（用户建议的「类快捷方式」）：窗口可见且能响应就前置
    （等于点任务栏图标），否则原样启动开始菜单里的快捷方式——不还原隐藏窗口、不杀进程、
    不深链接。全程不等待，界面线程不会被挡住。
    """
    _SYNAPSE_GUARD["asked"] = time.time()      # 自己要求的：守护线程别插手
    hwnd = _healthy_synapse_window()
    if hwnd:
        _bring_to_front(hwnd)
        log("打开 Synapse：窗口已经开着，已切到前面")
        return
    if _launch_synapse_shortcut():
        log("打开 Synapse：已按开始菜单快捷方式启动")
    else:
        _launch_synapse_launcher()
        log("打开 Synapse：找不到雷云快捷方式，改为直接启动启动器")


def _is_our_icon(path: str, tip: str) -> bool:
    """这条通知区域设置是不是本程序的。

    exe 版要连路径一起比：换过安装目录之后注册表里会同时留着旧路径那条
    （它通常还是 promoted=1），只比文件名就会误判成"已经钉好了"，
    结果新路径的图标一直躲在 ^ 溢出区里（踩过的坑）。
    源码版的进程映像就是 pythonw.exe，注册表里也只有它，所以只比文件名。
    """
    # The notification-area entry remembers whichever localized title it first saw.
    if tip not in (APP_TITLE, tray_t("zh-CN", "app_title"), tray_t("en-US", "app_title")):
        return False
    if FROZEN:
        return (os.path.normcase(os.path.abspath(path))
                == os.path.normcase(os.path.abspath(sys.executable)))
    return os.path.basename(path).lower() == os.path.basename(_pythonw()).lower()


def _notify_entries():
    """枚举通知区域设置里属于本程序的条目：(已打开的注册表键, 路径, 是否已提升)。"""
    import winreg
    base = r"Control Panel\NotifyIconSettings"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as root:
            index = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root, sub, 0,
                                        winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                        vals = {}
                        for name, default in (("ExecutablePath", ""),
                                              ("InitialTooltip", ""),
                                              ("IsPromoted", 0)):
                            try:
                                vals[name] = winreg.QueryValueEx(key, name)[0]
                            except OSError:
                                vals[name] = default
                        if _is_our_icon(vals["ExecutablePath"], vals["InitialTooltip"]):
                            yield key, vals["ExecutablePath"], vals["IsPromoted"]
                except OSError:
                    continue
    except OSError as exc:
        log("读取通知区域设置失败: %r" % (exc,))


def tray_icon_promoted() -> bool:
    """图标现在是不是已经钉在任务栏上了（没钉 = 只藏在 ^ 溢出区里）。"""
    return any(promoted for _key, _path, promoted in _notify_entries())


def promote_tray_icon() -> int:
    """把本程序的托盘图标从「隐藏的图标」移到任务栏常驻（等价于手动拖拽）。

    Windows 11 把通知区域设置存在 HKCU\\Control Panel\\NotifyIconSettings\\<hash>，
    其中 IsPromoted=1 表示图标直接显示在任务栏上。这里按「可执行文件 + 提示文字」
    定位到我们自己的那一条，只改自己，不碰其它程序。
    """
    import winreg
    changed = 0
    for key, _path, promoted in _notify_entries():
        if promoted:
            continue
        try:
            winreg.SetValueEx(key, "IsPromoted", 0, winreg.REG_DWORD, 1)
            changed += 1
        except OSError:
            continue
    if changed:
        log("已把托盘图标固定到任务栏（%d 项）" % changed)
    return changed


def _promote_identity() -> str:
    """当前这一次运行的身份（换安装路径 / 换成 exe 时要重新钉一次图标）。"""
    return sys.executable if FROZEN else "%s|%s" % (sys.executable, SCRIPT_PATH)


def _write_promote_marker(text: str) -> None:
    try:
        with open(PROMOTE_MARKER, "w", encoding="utf-8") as fh:
            fh.write(text)
    except OSError:
        pass


def _promote_later(ident: str) -> None:
    """过几秒再钉一次：刚启动时通知区域设置里可能还没有我们这一条。"""
    for _ in range(6):
        time.sleep(5.0)
        if promote_tray_icon() or tray_icon_promoted():
            _write_promote_marker(ident)
            return
    log("托盘图标没固定成功：可以在任务栏设置里把它拖出来，"
        "或用右键菜单的「固定到任务栏（取消隐藏）」")


def promote_once() -> None:
    """首次运行时自动固定到任务栏；之后尊重用户自己的选择。

    标记文件里记的是"哪一次运行成功钉过"：换目录、从 Python 版换成 exe 版之后
    这个身份就变了，于是会重新钉一次（否则新程序运行了但图标藏在溢出区里，
    用户会以为程序没启动）。没钉成功就只记 ``ident|pending``，下次启动接着试。

    踩过的坑：本函数在图标创建之前跑，那时 Windows 还没登记我们这条通知区域
    设置，旧代码却不管成败都写下标记 —— 结果以后每次启动都直接跳过，
    图标永远躲在 ^ 溢出区里。
    """
    ident = _promote_identity()
    try:
        with open(PROMOTE_MARKER, encoding="utf-8") as fh:
            saved = fh.read().strip()
    except OSError:
        saved = ""
    if saved == ident:                       # 以前钉成功过（之后用户自己取消也随他）
        return
    if tray_icon_promoted():                 # 已经钉住了，只补记身份
        _write_promote_marker(ident)
        return
    if promote_tray_icon():                  # 这次就钉上了
        _write_promote_marker(ident)
        return
    _write_promote_marker(ident + "|pending")
    threading.Thread(target=_promote_later, args=(ident,), name="promote-retry",
                     daemon=True).start()


def open_path(path: str) -> None:
    if os.path.exists(path):
        try:
            os.startfile(path)
        except OSError as exc:
            log("打开 %s 失败: %r" % (path, exc))


def changelog_file() -> str:
    """更新日志的位置：优先中文简版 txt（用户看的），其次详细的 CHANGELOG.md。

    每一档都是"安装目录（exe 旁边）优先，其次源码目录"。
    """
    roots = []
    if FROZEN:
        roots.append(os.path.dirname(os.path.abspath(sys.executable)))
    roots.append(SCRIPT_DIR)
    if not FROZEN:
        # 仓库布局：运行时源码在 app/，README/CHANGELOG/更新日志在上一级仓库根。
        roots.append(os.path.dirname(SCRIPT_DIR))
    for name in (CHANGELOG_TXT, CHANGELOG_NAME):
        for root in roots:
            path = os.path.join(root, name)
            if os.path.exists(path):
                return path
    return os.path.join(roots[0], CHANGELOG_TXT)


def open_changelog() -> None:
    """打开更新日志（中文简版 txt，找不到就退到 CHANGELOG.md，再找不到就打开所在目录）。"""
    path = changelog_file()
    if os.path.exists(path):
        log("打开更新日志 %s" % path)
        open_path(path)
    else:
        log("没找到更新日志（%s / %s），改为打开目录 %s"
            % (CHANGELOG_TXT, CHANGELOG_NAME, os.path.dirname(path)))
        open_path(os.path.dirname(path))


def open_settings_window() -> None:
    """拉起外观设置进程：默认是停在设置浮层的 WebView2 主界面，失败回退 Tk。"""
    log("打开外观设置…")
    try:
        import subprocess
        if FROZEN:
            cmd = [sys.executable, "--settings"]
        else:
            cmd = [sys.executable, SCRIPT_PATH, "--settings"]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000       # CREATE_NO_WINDOW
        subprocess.Popen(cmd, **kwargs)
    except Exception as exc:      # pragma: no cover
        log("打开外观设置失败: %r" % (exc,))


def _find_panel_window(title: str = "设备面板"):
    """找本程序已经打开的面板窗口；找不到返回 None。

    不能直接 FindWindowW(None, title)：Windows 任务栏/Alt-Tab 的
    Windows.Internal.Shell.TabProxyWindow 也会叫「设备面板」，旧逻辑会误以为
    面板已经开着，反复去恢复/前置那个系统外壳窗口，结果新面板永远不启动
    （实机 2026-12-23 复现：FindWindowW 返回 pid 属于 shell 的 TabProxyWindow）。
    这里枚举顶层窗口，只接受标题相同且拥有者 exe 路径与本进程相同的窗口。
    """
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        target = os.path.normcase(os.path.abspath(sys.executable))
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _callback(hwnd, _lparam):
            text = ctypes.create_unicode_buffer(len(title) + 2)
            user32.GetWindowTextW(hwnd, text, len(text))
            if text.value != title:
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return True
            # PROCESS_QUERY_LIMITED_INFORMATION：普通权限就能读取自身/同用户子进程路径。
            handle = kernel32.OpenProcess(0x1000, False, pid.value)
            if not handle:
                return True
            try:
                buf = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(buf))
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    if os.path.normcase(os.path.abspath(buf.value)) == target:
                        found.append(hwnd)
                        return False
            finally:
                kernel32.CloseHandle(handle)
            return True

        user32.EnumWindows(_callback, 0)
        return found[0] if found else None
    except Exception as exc:      # pragma: no cover - 查询失败时宁可新开面板
        log("查找已有面板窗口失败: %r" % (exc,))
        return None


def open_device_panel(watcher: "BatteryWatcher") -> None:
    """双击/单击托盘图标 → 雷云风格的设备面板。

    面板放在独立进程里跑：面板自己也用一个 Tk，而任务栏小组件在另一个
    后台线程里也有一个 Tk，两个解释器挤在同一个进程里会互相干扰（面板
    只画得出骨架、一直停在「正在读取设备信息…」）。分进程后各用各的。
    """
    log("打开设备面板…")
    try:
        # 已经开着就把它提到前面，别每次点都再开一个进程（用户会看到两个一样的窗口）。
        # 只认本程序 exe 拥有的窗口，不能把 Windows 的同名 TabProxyWindow 当面板。
        if os.name == "nt":
            try:
                hwnd = _find_panel_window("设备面板")
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 9)       # SW_RESTORE
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
                    return
            except Exception:
                pass
        import subprocess
        if FROZEN:
            cmd = [sys.executable, "--panel"]
        else:
            cmd = [sys.executable, SCRIPT_PATH, "--panel"]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000       # CREATE_NO_WINDOW
        subprocess.Popen(cmd, **kwargs)
    except Exception as exc:      # pragma: no cover
        log("打开设备面板失败: %r" % (exc,))
        log(traceback.format_exc())


# ---------------------------------------------------------------------------
# 任务栏电量小组件（1.5 起）：贴在通知区域左侧，样式参考 OmniHID
# ---------------------------------------------------------------------------

_WIDGET = {"obj": None, "icon": None, "menu": None}


def estimate_text(watcher: "BatteryWatcher", lang: str = "zh-CN") -> str:
    """「预计充满 / 预计可用」那一行：右键菜单和任务栏组件共用。"""
    r = watcher.reading
    if r is None:
        return tray_t(lang, "estimate.remaining_empty")
    if r.charging:
        charge = estimate_charge(watcher.history, r)
        if charge is not None and charge.reliable:
            return tray_t(lang, "estimate.full",
                          duration=format_remaining(charge.hours, lang))
        state = ("estimate.charging_full" if (r.level or 0) >= 100
                 else "estimate.measuring")
        return tray_t(lang, "estimate.charging", status=tray_t(lang, state))
    est = estimate_remaining(watcher.history, r, watcher.baseline(r.pid))
    return tray_t(lang, "estimate.remaining",
                  duration=format_remaining(est, lang), hint=source_hint(est, lang))


def _tk_menu(master, menu, icon):
    """把 pystray 的菜单翻译成 Tk 菜单，让任务栏组件右键和托盘菜单完全一致。"""
    import tkinter as tk
    out = tk.Menu(master, tearoff=0)
    for item in menu.items:
        if item is pystray.Menu.SEPARATOR:
            out.add_separator()
            continue
        if item.submenu is not None:
            out.add_cascade(label=item.text,
                            menu=_tk_menu(master, item.submenu, icon))
            continue
        checked = item.checked
        label = item.text
        if checked is not None:
            label = ("✓ " if checked else "   ") + label
        out.add_command(label=label,
                        state="normal" if item.enabled else "disabled",
                        command=(lambda it=item: it(icon)))
    return out


def start_taskbar_widget(watcher: "BatteryWatcher", on_panel) -> bool:
    """启动任务栏电量组件；失败只记日志，不影响托盘本体。"""
    if _WIDGET.get("obj") is not None:
        return True
    try:
        import taskbar_widget
    except Exception as exc:      # pragma: no cover
        log("任务栏组件导入失败: %r" % (exc,))
        return False

    def right_click(_x, _y):
        try:
            obj = _WIDGET.get("obj")
            builder = _WIDGET.get("menu")
            icon = _WIDGET.get("icon")
            if obj is None or builder is None or icon is None:
                return
            obj.popup_menu(lambda master: _tk_menu(master, builder(), icon))
        except Exception as exc:      # pragma: no cover
            log("任务栏组件右键菜单失败: %r" % (exc,))

    def open_from_widget():
        # 小组件的点击回调跑在它自己的 Tk 线程里；面板必须另起线程建自己的
        # Tk 实例，否则会在已有解释器的线程里再建一个，窗口能画出来但
        # after() 刷新链不会跑（表现为面板一直「等待数据」）。
        try:
            threading.Thread(target=on_panel, name="panel-from-widget",
                             daemon=True).start()
        except Exception as exc:      # pragma: no cover
            log("任务栏组件打开面板失败: %r" % (exc,))

    widget = taskbar_widget.TaskbarWidget(
        on_left_click=open_from_widget,
        on_right_click=right_click,
        logger=lambda m: log("任务栏组件: %s" % m),
    )
    _WIDGET["obj"] = widget
    try:
        widget.icon_style = str(load_config().get("widget_icon_style", "signature"))
    except Exception:
        pass
    threading.Thread(target=widget.start, name="taskbar-widget", daemon=True).start()
    log("任务栏组件: 已启动")
    return True


def stop_taskbar_widget() -> None:
    widget = _WIDGET.get("obj")
    _WIDGET["obj"] = None
    if widget is not None:
        widget.stop()
        log("任务栏组件: 已关闭")


def push_taskbar_widget(watcher: "BatteryWatcher") -> None:
    widget = _WIDGET.get("obj")
    if widget is None:
        return
    r = watcher.reading
    if r is None or r.off:
        widget.update(None, False, "", "", "")
        return
    lang = normalize_language(load_config().get("language"))
    state = tray_t(lang, "state.charging" if r.charging else "state.discharging")
    when = ("Data %s · %s" if lang == "en-US" else "数据 %s · %s") % (
        r.when.strftime("%H:%M"), state)
    widget.update(r.level, r.charging, r.device, estimate_text(watcher), when)


# --------------------------------------------------------------------------
# 自动更新（1.7 起）：取 manifest → 验签 → 比版本 → 下载到「下载」文件夹。
# 只做「检查 + 下载」，安装仍走 安装.cmd（Windows 不能在程序运行时覆盖自己的 exe）。
# --------------------------------------------------------------------------
_UPDATE = {"info": None, "busy": False}


def _notify(icon, text: str, lang: Optional[str] = None) -> None:
    if icon is None:
        return
    try:
        if lang is None:
            lang = _configured_language()
        icon.notify(text, tray_t(lang, "app_title"))
    except Exception:
        pass


def update_summary(info: Optional[dict]) -> str:
    notes = str((info or {}).get("notes") or "").strip().replace("\n", " ")
    return notes[:120]


def check_updates(icon=None, silent: bool = False) -> None:
    """检查更新（后台线程里跑，避免菜单卡住）。"""
    cfg = load_config()
    lang = normalize_language(cfg.get("language"))
    url = str(cfg.get("update_url") or "").strip()
    if not url:
        log("检查更新: 还没填 update_url（更多 → 打开配置文件）")
        if not silent:
            _notify(icon, tray_t(lang, "update.no_url"), lang)
        return
    if _UPDATE["busy"]:
        return
    _UPDATE["busy"] = True

    def work() -> None:
        info = None
        error = None
        try:
            import updater
            info = updater.check_for_update(url, APP_VERSION)
        except Exception as exc:          # pragma: no cover
            error = exc
        finally:
            _UPDATE["busy"] = False
            try:
                cur = load_config()
                cur["update_last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_config(cur)
            except Exception:
                pass
        if error is not None:
            log("检查更新失败: %r" % (error,))
            if not silent:
                _notify(icon, tray_t(lang, "update.check_failed", error=error), lang)
            return
        if info is None:
            log("检查更新: 已是最新版本（%s）" % APP_VERSION)
            _UPDATE["info"] = None
            if not silent:
                _notify(icon, tray_t(lang, "update.latest", version=APP_VERSION), lang)
            return
        _UPDATE["info"] = info
        log("检查更新: 发现新版本 %s（当前 %s），%s 字节" % (
            info.get("version"), APP_VERSION, info.get("size")))
        _notify(icon, tray_t(lang, "update.found", version=info.get("version"),
                             notes=update_summary(info) or tray_t(lang, "update.see_changelog")), lang)
        if icon is not None:
            try:
                icon.update_menu()
            except Exception:
                pass

    threading.Thread(target=work, daemon=True, name="check-update").start()


def _report_update_failure(icon=None) -> None:
    """上次自更新失败时 applier 会留一个标记文件，启动时把原因告诉用户。"""
    if not getattr(sys, "frozen", False):
        return
    flag = os.path.join(os.path.dirname(os.path.abspath(sys.executable)),
                        "update_failed.flag")
    if not os.path.isfile(flag):
        return
    lang = _configured_language()
    try:
        with open(flag, "r", encoding="utf-8-sig") as fh:
            reason = fh.read().strip() or tray_t(lang, "update.unknown_reason")
    except OSError:
        reason = tray_t(lang, "update.unknown_reason")
    log("自更新: %s" % reason)
    _notify(icon, tray_t(lang, "update.failure_flag", reason=reason), lang)
    try:
        os.remove(flag)
    except OSError:
        pass


def download_update(icon=None, _item=None) -> None:
    """菜单入口：后台线程里下载并安装。"""
    if not _UPDATE.get("info"):
        check_updates(icon, silent=False)
        return
    threading.Thread(target=_download_and_install, args=(icon,),
                     daemon=True, name="download-update").start()


def _download_and_install(icon=None) -> None:
    """下载新版本；装好的版本（frozen）默认下载完直接替换并重启。"""
    info = _UPDATE.get("info")
    if not info:
        return
    lang = _configured_language()

    try:
        import updater
        path = updater.download(info)
    except Exception as exc:          # pragma: no cover
        log("下载更新失败: %r" % (exc,))
        _notify(icon, tray_t(lang, "update.download_failed", error=exc), lang)
        return
    log("下载更新: %s" % path)

    cfg = load_config()
    lang = normalize_language(cfg.get("language"))
    auto = bool(cfg.get("update_auto_apply", True))
    selfupdate = None
    if auto:
        try:
            import selfupdate as _su
            selfupdate = _su
            auto = _su.can_self_update()
        except Exception as exc:      # pragma: no cover
            log("自更新模块不可用: %r" % (exc,))
            auto = False
    if not auto:
        _notify(icon, tray_t(lang, "update.downloaded_manual",
                             package=os.path.basename(path)), lang)
        try:
            open_path(os.path.dirname(path))
        except Exception:
            pass
        return
    try:
        staged = selfupdate.stage(path)
        ok, detail = selfupdate.probe_staged(staged["exe"])
        if not ok:
            # 装上去起不来，比不装更糟：宁可留在旧版本，明摆着告诉用户
            log("自更新: 预检没通过（%s），保留当前版本 %s" % (detail, APP_VERSION))
            _notify(icon, tray_t(lang, "update.probe_failed",
                                 version=info.get("version"), current=APP_VERSION,
                                 package=os.path.basename(path)), lang)
            try:
                open_path(os.path.dirname(path))
            except Exception:
                pass
            return
        log("自更新: 预检通过（%s）" % detail)
        install_dir = selfupdate.install_dir_for_running_app()
        script = selfupdate.write_applier(staged, install_dir,
                                          os.path.basename(sys.executable),
                                          data_dir=DATA_DIR)
        selfupdate.launch_applier(script)
    except Exception as exc:          # pragma: no cover
        log("自动安装失败，退回手动: %r" % (exc,))
        _notify(icon, tray_t(lang, "update.auto_install_failed", error=exc), lang)
        try:
            open_path(os.path.dirname(path))
        except Exception:
            pass
        return
    log("自更新: 替换脚本已启动，版本 %s，准备退出" % info.get("version"))
    _notify(icon, tray_t(lang, "update.installing", version=info.get("version")), lang)
    time.sleep(1.2)
    if icon is not None:
        try:
            icon.stop()
        except Exception:
            pass
    time.sleep(0.4)
    os._exit(0)


def build_menu(watcher: BatteryWatcher, cfg: Optional[dict] = None,
               notifier: Optional["Notifier"] = None):
    cfg = cfg if cfg is not None else load_config()
    if notifier is None:
        notifier = Notifier(cfg)

    def _lang() -> str:
        return normalize_language(cfg.get("language"))

    def _t(key: str, **kwargs) -> str:
        return tray_t(_lang(), key, **kwargs)

    def _label(key: str):
        # 文本保持为 callable：配置切换语言后，update_menu() 会重新取文案。
        return lambda item=None: _t(key)

    def info_text(_item=None) -> str:
        r = watcher.reading
        if r is None:
            return _t("menu.info.waiting")
        if r.off:
            return _t("menu.info.off")
        tail = _t("menu.info.charging_suffix") if r.charging else ""
        return _t("menu.info.level", level=r.level, charging=tail)

    def detail_text(_item=None) -> str:
        r = watcher.reading
        if r is None:
            return _t("menu.detail.waiting")
        left = _t("menu.detail.plugged") if r.plugged else ""
        return _t("menu.detail.format", device=r.device, state=r.describe(_lang()),
                  plugged=left, time=r.when.strftime("%H:%M:%S"))

    def remain_text(_item=None) -> str:
        return estimate_text(watcher, _lang())

    def measure_rate(icon=None, _item=None) -> None:
        """测 3 秒实时上报率（要在测量期间移动鼠标）。"""
        def work():
            lang = _lang()
            try:
                import report_rate
                res = report_rate.measure(3.0)
                text = report_rate_summary(lang, res)
            except Exception as exc:      # pragma: no cover
                text = tray_t(lang, "rate.failed", error=repr(exc))
            log("报告率测量：%s" % text)
            if icon is not None:
                try:
                    icon.notify(text, tray_t(lang, "app_title"))
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def more_menu():
        """二级菜单：只放工具、诊断和关于信息；可配置项都在设置中心。"""

        def reset_learning(icon=None, item=None) -> None:
            """清空续航学习数据（A/B 存下来的基准速率），之后重新学。"""
            n = watcher.reset_baseline()
            lang = _lang()
            msg = (tray_t(lang, "reset.done", count=n) if n
                   else tray_t(lang, "reset.empty"))
            log("续航学习: %s" % msg)
            if icon is not None:
                try:
                    icon.notify(msg, tray_t(lang, "app_title"))
                except Exception:
                    pass

        yield pystray.MenuItem(_label("menu.more.send_test"),
                               lambda icon, item: notifier.test(icon))
        yield pystray.MenuItem(_label("menu.more.measure_rate"), measure_rate)
        yield pystray.MenuItem(_label("menu.more.pin"),
                               lambda icon, item: promote_tray_icon())
        yield pystray.MenuItem(_label("menu.more.repair_autostart"), repair_autostart)
        yield pystray.MenuItem(_label("menu.more.reset_learning"), reset_learning)
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem(_label("menu.more.check_updates"),
                               lambda icon, item: check_updates(icon, silent=False))
        if _UPDATE.get("info"):
            yield pystray.MenuItem(
                _t("menu.more.download_update", version=_UPDATE["info"].get("version")),
                download_update)
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem(_label("menu.more.open_synapse"),
                               lambda icon, item: open_synapse(icon))
        yield pystray.MenuItem(_label("menu.more.open_data_dir"),
                               lambda icon, item: open_path(LOG_DIR))
        yield pystray.MenuItem(_label("menu.more.view_log"),
                               lambda icon, item: open_path(APP_LOG))
        yield pystray.MenuItem(_label("menu.more.open_config"),
                               lambda icon, item: open_path(CONFIG_FILE))
        yield pystray.MenuItem(_label("menu.more.clean_temp"), _cleanup_temp_dirs)
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem(_label("menu.more.view_changelog"),
                               lambda icon, item: open_changelog())
        yield pystray.MenuItem(_t("menu.more.version", version=APP_VERSION), None, enabled=False)

    # 一级菜单：打开面板/设置、当前电量、刷新、更多工具、退出。
    # 可配置项（低电量提醒、自启、设备、游戏静音、休眠守护、状态栏样式等）已移入设置中心。
    return pystray.Menu(
        pystray.MenuItem(_label("menu.open_panel"), lambda: open_device_panel(watcher), default=True),
        pystray.MenuItem(_label("menu.open_settings"), lambda icon, item: open_settings_window()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(info_text, None, enabled=False),
        pystray.MenuItem(detail_text, None, enabled=False),
        pystray.MenuItem(remain_text, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(_label("menu.refresh"), lambda: watcher.refresh()),
        pystray.MenuItem(_label("menu.more"), pystray.Menu(more_menu)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(_label("menu.exit"), lambda icon, item: icon.stop()),
    )


def _sync_live_preferences(prev: dict, cfg: dict, ic, watcher) -> bool:
    """Apply a reloaded shared config to consumers that cache state.

    Must run on the tray update thread (tick), which owns rebuilds of ic's menu.
    Returns True when the menu language changed and the icon should redraw too.
    """
    lang_before = normalize_language(prev.get("language"))
    lang_after = normalize_language(cfg.get("language"))
    language_changed = lang_before != lang_after
    device_before = str(prev.get("device", "auto") or "auto")
    device_changed = str(cfg.get("device", "auto") or "auto") != device_before
    # The wake guard caches its switch; notifications/updates read cfg directly.
    _SYNAPSE_GUARD["on"] = bool(cfg.get("suppress_synapse_wake", True))
    if device_changed:
        try:
            watcher.refresh()
            log("显示设备切换: %s" % cfg.get("device", "auto"))
        except Exception as exc:
            log("刷新显示设备失败: %r" % (exc,))
    if language_changed:
        log("界面语言切换: %s" % lang_after)
    if language_changed or device_changed:
        try:
            ic.update_menu()
        except Exception as exc:          # pragma: no cover
            log("刷新托盘菜单失败: %r" % (exc,))
    return language_changed


def main() -> int:
    prepare_runtime()
    argv = sys.argv[1:]
    if "--probe" in argv:
        # 自更新预检用：只要能把 Python 跑起来就说明这个 exe 在本机可用。
        # 会在替换安装目录之前由 selfupdate.probe_staged() 调一次。
        print("probe %s" % APP_VERSION)
        return 0
    if "--preview" in argv:
        preview = os.path.join(os.path.dirname(SCRIPT_DIR), "docs", "screenshots", "preview_icons.png")
        if not os.path.exists(preview):
            preview = os.path.join(SCRIPT_DIR, "preview_icons.png")
        preview_sheet(preview)
        return 0

    if "--data-dir" in argv:
        print(DATA_DIR)
        return 0

    if "--enable-autostart" in argv:
        # 安装脚本用它把自启确实配上（安装 = 明确要用，所以这里把标记写回 '1'）
        _set_autostart_marker("1")
        _retire_legacy_identity()
        _enable_autostart("安装/命令行：--enable-autostart")
        print("开机自启命令: %s" % autostart_command())
        print("「启动」文件夹入口: %s（存在=%s）"
              % (STARTUP_CMD, os.path.exists(STARTUP_CMD)))
        print("Run 项已写入=%s，被优化软件搬走=%s"
              % (autostart_enabled(), _moved_by_optimizer()))
        return 0

    if "--disable-autostart" in argv:
        _set_autostart_marker("0")
        try:
            set_autostart(False)
        except OSError as exc:
            print("删除 Run 项失败: %r" % (exc,))
        remove_startup_cmd()
        print("已关闭开机自启（Run 项 + 「启动」文件夹入口都已删除）")
        return 0

    if "--rates" in argv:
        # 看"续航学习"学到了什么（改进 A/B 的依据）
        rates = load_rates()
        devices = log_devices(force=True, include_stale=True)
        if not rates:
            print("还没有学到续航数据（插电用几天、掉几格电后才有）")
        for pid, rec in sorted(rates.items()):
            dev = next((d for d in devices if str(d["pid"]) == str(pid)), None)
            label = (dev or {}).get("name") or (dev or {}).get("id") or pid
            print("%s (%s): 基准 %.2f%%/小时 · 累计 %s%% · %d 段 · 更新 %s"
                  % (label, pid, float(rec.get("rate") or 0.0),
                     rec.get("weight"), int(rec.get("segments") or 0),
                     rec.get("updated")))
        print("文件: %s" % RATES_FILE)
        return 0

    if "--reset-rates" in argv:
        n = len(load_rates())
        save_rates({})
        print("已清空续航学习数据（%d 条）: %s" % (n, RATES_FILE))
        return 0

    if "--usage" in argv:
        # 看在用时长计时器记了什么（面板「最近 7 天耗电」的「在用约 N 小时」）
        pid = active_product_id()
        days = daily_usage(pid, 14)
        total = sum(h for _d, h, _s, _e in days)
        print("当前设备: %s（在用时长文件: %s）" % (pid or "default", usage_file(pid)))
        for day, hours, since, est in days:
            if hours <= 0:
                print("%s  ——" % day.isoformat())
                continue
            note = ""
            if since:
                note = "（%s 起计时%s）" % (since.strftime("%H:%M"),
                                          "，估算" if est else "")
            elif est:
                note = "（估算）"
            print("%s  %5.2f 小时%s" % (day.isoformat(), hours, note))
        print("近 14 天合计 %.2f 小时；空闲 %d 秒以上不计时" % (total, int(USAGE_IDLE_LIMIT_S)))
        return 0

    _write_started_marker()       # 让更新脚本能确认这次真起来了（旧更新器下写到旧 exe 旁）
    if not argv and _relocate_legacy_install_if_needed():
        return 0                  # 旧版自更新过渡进程：规范位置的新进程已拉起
    _retire_legacy_identity()     # 正常/安装运行：停用旧名自启入口（保留旧数据备份）
    _migrate_legacy_history()     # 老版本的单文件历史 → 按设备分文件（所有模式都先做）

    if "--devices" in argv:
        devices = log_devices(force=True)
        hidden = [d for d in log_devices(force=True, include_stale=True)
                  if _is_idle(d) and all(d["pid"] != v["pid"] for v in devices)]
        if not devices:
            print("未发现雷蛇设备日志。日志目录：%s" % LOG_DIR)
            return 2
        cur = selected_device()
        print("日志目录: %s" % LOG_DIR)
        print("共发现 %d 只雷蛇设备（* = 当前显示）:" % len(devices))
        for dev in devices:
            mark = "*" if cur and dev["pid"] == cur["pid"] else " "
            when = (dev["when"].strftime("%Y-%m-%d %H:%M:%S")
                    if dev["when"] else "无读数")
            print("%s [%-5s] %-36s 电量=%-6s 序列号=%-16s 最后读数=%s" % (
                mark, dev["pid"], dev["name"],
                ("%d%%" % dev["level"]) if dev["level"] is not None else "—",
                dev["serial"] or "—", when))
        if hidden:
            print("（已隐藏 %d 只长期未使用的设备：%s）" % (
                len(hidden), "、".join("%s %s" % (d["pid"], d["name"]) for d in hidden)))
        return 0

    if "--update-now" in argv:
        # 无人值守更新：和托盘菜单「下载并安装」走同一条路径，方便自检或脚本调用。
        cfg = load_config()
        url = (cfg.get("update_url") or "").strip()
        if not url:
            print("尚未配置 update_url，无法检查更新")
            return 2
        import updater
        try:
            info = updater.check_for_update(url, APP_VERSION)
        except Exception as exc:
            print("检查更新失败: %r" % (exc,))
            return 3
        if not info:
            print("已是最新版本（%s）" % APP_VERSION)
            return 0
        print("发现新版本 %s，开始下载安装…" % info.get("version"))
        _UPDATE["info"] = info
        _download_and_install(None)
        return 0

    if "--once" in argv:
        watcher = BatteryWatcher()
        watcher._scan()  # noqa: SLF001  (自检模式)
        r = watcher.reading
        if r is None:
            print("未找到电量数据。请确认已安装并运行 Razer Synapse 4，"
                  "日志目录：%s" % LOG_DIR)
            return 2
        print("设备    : %s" % r.device)
        print("电量    : %d%%" % r.level)
        print("状态    : %s (%s)" % (r.describe(), r.status))
        print("数据时间: %s" % r.when.strftime("%Y-%m-%d %H:%M:%S"))
        print("来源    : %s" % r.path)
        dev = selected_device()
        if dev is not None:
            print("设备ID  : %s（共发现 %d 只雷蛇设备）"
                  % (dev["pid"], len(log_devices())))
        return 0

    if "--settings" in argv:
        # 外观设置（托盘菜单拉起；面板内的「外观」按钮直接在同一个 WebView 窗口里开浮层）。
        # 2.0.1 起优先复用主界面的 WebView2 外观页（窗口直接停在设置浮层）；
        # 没有 pywebview / WebView2 时回退旧的独立 Tk 设置窗，改完都写配置，
        # 托盘主进程靠轮询配置文件 mtime 自动生效。
        enable_dpi_awareness()
        cfg = load_config()
        if bool(cfg.get("web_panel", True)):
            watcher = None
            try:
                import web_panel
                watcher = BatteryWatcher(read_only=True)
                watcher._scan()  # noqa: SLF001
                watcher.start()
                rc = web_panel.run(watcher, on_open_synapse=open_synapse, open_appearance=True)
                watcher.stop()
                return rc
            except Exception as exc:
                log("WebView2 外观设置不可用，回退旧 Tk 设置: %r" % (exc,))
                log(traceback.format_exc())
                if watcher is not None:
                    try:
                        watcher.stop()
                    except Exception:
                        pass

        def _save(c):
            save_config(c)
            apply_icon_options(c)

        import settings_window
        settings_window.open_settings(_save, cfg)
        return 0

    if "--panel" in argv or "--panel-tk" in argv:
        # 面板专属进程（由 open_device_panel 拉起）。2.0.0 起默认是 WebView2 界面
        # （web_panel.py + web/），旧的 Tk 面板原样保留作回退；--panel-tk 可强制旧界面。
        enable_dpi_awareness()
        watcher = BatteryWatcher(read_only=True)
        watcher._scan()  # noqa: SLF001
        # 面板进程也要自己轮询：只 _scan() 一次的话，电量和状态会永远停在打开那一刻
        # （用户反馈：65% 打开面板，充到 73% 窗口还显示 65）。只读模式只更新读数，不写历史。
        watcher.start()
        cfg = load_config()
        want_web = bool(cfg.get("web_panel", True)) and "--panel-tk" not in argv
        if want_web:
            try:
                import web_panel
                rc = web_panel.run(watcher, on_open_synapse=open_synapse)
                watcher.stop()
                return rc
            except Exception as exc:
                log("WebView2 面板不可用，回退旧界面: %r" % (exc,))
                log(traceback.format_exc())
        try:
            import device_panel
            device_panel.open_panel(watcher, on_open_synapse=open_synapse)
            while True:
                with device_panel._lock:
                    if device_panel._panel is None:
                        break
                time.sleep(0.5)
        except Exception as exc:      # pragma: no cover
            log("打开设备面板失败: %r" % (exc,))
            log(traceback.format_exc())
            watcher.stop()
            return 1
        watcher.stop()
        return 0

    if not single_instance():
        print("程序已在运行。")
        return 0

    enable_dpi_awareness()        # 必须在创建任何窗口之前（托盘图标/面板都算）
    watcher = BatteryWatcher()
    watcher._scan()  # noqa: SLF001
    reading = watcher.reading
    cfg = load_config()
    if not os.path.exists(CONFIG_FILE):
        save_config(cfg)
    apply_icon_options(cfg)
    devices = log_devices(force=True)
    log("数据目录: %s" % DATA_DIR)
    if _MIGRATION.get("copied"):
        log("更名迁移: 已从旧目录复制 %d 个数据文件，旧目录保留为备份" % _MIGRATION["copied"])
    log("发现 %d 只雷蛇设备: %s" % (
        len(devices),
        "; ".join("%s(id=%s)" % (d["name"], d["pid"]) for d in devices) or "无"))
    log("当前显示设备: %s" % device_label())
    notifier = Notifier(cfg)
    icon = pystray.Icon(
        APP_NAME,
        tray_image(reading.level if reading else None,
                   reading.charging if reading else False),
        title=tray_t(normalize_language(cfg.get("language")), "app_title"),
        menu=build_menu(watcher, cfg, notifier),
    )
    make_notifications_silent(icon)
    _WIDGET["icon"] = icon
    _WIDGET["menu"] = lambda: build_menu(watcher, cfg, notifier)
    if cfg.get("taskbar_widget", True):
        start_taskbar_widget(watcher, lambda: open_device_panel(watcher))
    ensure_autostart()

    def setup(ic) -> None:
        _report_update_failure(ic)
        # 新版（任务栏小组件）在跑就把托盘图标收起来，两种样式不同时占任务栏
        ic.visible = not (cfg.get("taskbar_widget", True) and _WIDGET.get("obj") is not None)
        watcher.start()
        start_synapse_guard(cfg)          # 休眠唤醒后别让雷云自己弹出来
        push_taskbar_widget(watcher)

        def update_loop() -> None:
            # 启动 15 秒后看一眼：开着自动更新且配了地址、距上次检查超过 20 小时才查
            time.sleep(15)
            while True:
                try:
                    c = load_config()
                    if c.get("auto_update", True) and str(c.get("update_url") or "").strip():
                        last = str(c.get("update_last_check") or "")
                        due = True
                        try:
                            due = (datetime.now() - datetime.strptime(
                                last, "%Y-%m-%d %H:%M:%S")).total_seconds() > 20 * 3600
                        except ValueError:
                            due = True
                        if due:
                            check_updates(ic, silent=True)
                except Exception as exc:      # pragma: no cover
                    log("自动检查更新异常: %r" % (exc,))
                time.sleep(6 * 3600)

        threading.Thread(target=update_loop, daemon=True, name="update-loop").start()
        last = [None]
        cfg_mtime = [os.path.getmtime(CONFIG_FILE) if os.path.exists(CONFIG_FILE) else 0.0]

        def reload_cfg_if_changed() -> bool:
            """外观设置窗口是独立进程改的配置，靠文件时间戳发现变化。"""
            try:
                mtime = os.path.getmtime(CONFIG_FILE)
            except OSError:
                return False
            if mtime <= cfg_mtime[0]:
                return False
            cfg_mtime[0] = mtime
            try:
                fresh = load_config()
            except Exception:
                return False
            prev_mode = bool(cfg.get("taskbar_widget", True))
            prev_prefs = {"language": cfg.get("language"), "device": cfg.get("device", "auto")}
            changed = (fresh.get("icon_style"), fresh.get("icon_accent"),
                       fresh.get("icon_hide_bg"), fresh.get("status_low"),
                       fresh.get("status_critical")) != (
                           cfg.get("icon_style"), cfg.get("icon_accent"),
                           cfg.get("icon_hide_bg"), cfg.get("status_low"),
                           cfg.get("status_critical"))
            mode_changed = bool(fresh.get("taskbar_widget", True)) != prev_mode
            cfg.clear()
            cfg.update(fresh)
            apply_icon_options(cfg)
            language_changed = _sync_live_preferences(prev_prefs, cfg, ic, watcher)
            if changed:
                _icon_cache.clear()
                log("外观设置已更新: %s / %s / 透明底=%s / 偏低=%s / 告急=%s" % (
                    cfg.get("icon_style"), cfg.get("icon_accent"),
                    "开" if cfg.get("icon_hide_bg", True) else "关",
                    cfg.get("status_low"), cfg.get("status_critical")))
            if mode_changed:
                want_widget = bool(cfg.get("taskbar_widget", True))
                try:
                    if want_widget:
                        start_taskbar_widget(watcher, lambda: open_device_panel(watcher))
                    else:
                        stop_taskbar_widget()
                    ic.visible = not (want_widget and _WIDGET.get("obj") is not None)
                    log("显示位置切换: %s" % ("任务栏小组件" if want_widget else "托盘图标"))
                except Exception as exc:      # pragma: no cover
                    log("切换显示位置失败: %r" % (exc,))
            obj = _WIDGET.get("obj")
            if obj is not None:
                try:
                    obj.set_icon_style(str(cfg.get("widget_icon_style", "signature")))
                except Exception:
                    pass
                if changed or language_changed:
                    # 小组件正开着时托盘图标是隐藏的，样式/配色/状态色只能体现在小组件上
                    try:
                        obj.refresh()
                    except Exception:
                        pass
            return changed or mode_changed or language_changed

        def tick() -> None:
            while True:
                reloaded = reload_cfg_if_changed()
                if reloaded:
                    last[0] = None      # 强制重画一次托盘图标（含语言切换后的悬停提示）
                # 测试提醒：外部（例如双击 测试提醒.cmd）创建这个文件即可触发一次
                if os.path.exists(TEST_TRIGGER):
                    try:
                        os.remove(TEST_TRIGGER)
                    except OSError:
                        pass
                    notifier.test(ic)
                r = watcher.reading
                key = None if r is None else (r.device, r.level, r.charging, r.off)
                if reloaded or key != last[0]:
                    last[0] = key
                    level = None if (r is None or r.off) else r.level
                    charging = bool(r and r.charging and not r.off)
                    ic.icon = tray_image(level, charging)
                    ic.title = tray_title(r, watcher.history,
                                          watcher.baseline(r.pid) if r is not None else None,
                                          lang=normalize_language(cfg.get("language")))
                    log("更新: %s  时间=%s 状态=%s%s" % (
                        key, r.when.strftime("%Y-%m-%d %H:%M:%S") if r else "-",
                        r.status if r else "-",
                        "" if not r else " 插电=%s" % r.plugged))
                    notifier.check(r, ic)
                    push_taskbar_widget(watcher)
                time.sleep(2.0)

        threading.Thread(target=tick, name="tray-update", daemon=True).start()

    log("程序启动，日志目录: %s" % LOG_DIR)
    promote_once()
    icon.run(setup=setup)
    stop_taskbar_widget()
    watcher.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
